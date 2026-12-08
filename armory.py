# Armory 3D Engine
# https://github.com/armory3d/armorblend
bl_info = {
    "name": "Armory",
    "category": "Game Engine",
    "location": "Properties -> Render -> Armory Player",
    "description": "3D Game Engine for Blender",
    "author": "Armory3D.com",
    "version": (2026, 12, 0),
    "blender": (5, 3, 0),
    "doc_url": "https://github.com/armory3d/armorblend",
    "tracker_url": "https://github.com/armory3d/armorblend/issues"
}

from enum import IntEnum
import filecmp
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import sys
import textwrap
import threading
import traceback
from typing import Callable, Optional
import webbrowser

import bpy
from bpy.app.handlers import persistent
from bpy.props import *
from bpy.types import AddonPreferences


class SDKSource(IntEnum):
    PREFS = 0
    LOCAL = 1
    ENV_VAR = 2


# Keep the value of these globals after addon reload
if "is_running" not in locals():
    is_running = False
    last_sdk_path = ""
    last_scripts_path = ""
    sdk_source = SDKSource.PREFS

update_error_msg = ''
installing_file = ""  # Set by register() when called during installation


def get_os():
    s = platform.system()
    if s == 'Windows':
        return 'win'
    elif s == 'Darwin':
        return 'mac'
    else:
        return 'linux'


def find_installing_file() -> str:
    """Returns the armory.py file that is being installed right now, or
    an empty string. Must be called from register().

    When the add-on is enabled on install, Blender registers it from
    within the install operator, whose execute() holds the source file
    in its 'pyfile' variable. This covers "Install from Disk" and drag &
    drop (which forward add-ons that are a single .py file to the legacy
    installer) as well as the legacy installer itself.
    """
    frame = sys._getframe(1)
    while frame is not None:
        if frame.f_code.co_name == "execute":
            pyfile = frame.f_locals.get("pyfile")
            if isinstance(pyfile, str) and os.path.basename(pyfile) == "armory.py":
                return pyfile
        frame = frame.f_back
    return ""


def get_recent_folders() -> list[str]:
    """Returns the folders recently used in Blender's file browser, most
    recent first, as stored in the [Recent] section of bookmarks.txt.
    """
    path = bpy.utils.user_resource('CONFIG', path="bookmarks.txt")
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return []

    folders = []
    in_recent = False
    for line in lines:
        line = line.strip()
        if line.startswith("["):
            in_recent = line == "[Recent]"
        elif in_recent and line != "":
            folders.append(line)
    return folders


def is_sdk(path: str) -> bool:
    return path != "" and os.path.isdir(os.path.join(path, "blender"))


def find_sdk_of_installed_file() -> str:
    """Returns the SDK the installed armory.py comes from, or an empty
    string. Used when the add-on was not enabled during installation
    (e.g. installed over an existing installation, enabled later or
    Blender was restarted since).
    """
    module_file = Path(__file__)
    if module_file.is_symlink():
        sdk_path = str(module_file.resolve().parent)
        return sdk_path if is_sdk(sdk_path) else ""

    # The installer copies armory.py, look for an identical file in
    # the folders the file browser was recently used in
    for folder in get_recent_folders():
        source_file = os.path.join(folder, "armory.py")
        if is_sdk(folder) and os.path.isfile(source_file) and filecmp.cmp(source_file, module_file, shallow=False):
            return folder
    return ""


def detect_sdk_path():
    """Set the SDK path to the folder armory.py was installed from."""
    addon_prefs = bpy.context.preferences.addons["armory"].preferences

    # Installed and enabled right now: always use the installed SDK
    if installing_file != "":
        sdk_path = os.path.dirname(os.path.realpath(installing_file))
        if is_sdk(sdk_path) or addon_prefs.sdk_path == "":
            addon_prefs.sdk_path = sdk_path
        return

    # Otherwise only fill in a missing or invalid SDK path, so that a
    # manually set SDK path is never overwritten
    if is_sdk(bpy.path.abspath(addon_prefs.sdk_path)):
        return
    sdk_path = find_sdk_of_installed_file()
    if sdk_path != "":
        addon_prefs.sdk_path = sdk_path


class ArmoryAddonPreferences(AddonPreferences):
    bl_idname = __name__

    def sdk_path_update(self, context):
        if self.skip_update:
            return
        self.skip_update = True
        sdk_path = os.path.normpath(bpy.path.reduce_dirs([bpy.path.abspath(self.sdk_path)])[0])
        self.sdk_path = sdk_path if sdk_path.endswith(os.sep) else sdk_path + os.sep
        restart_armory(context)

    sdk_path: StringProperty(name="SDK Path", subtype="FILE_PATH", update=sdk_path_update, default="")
    clear_on_compile: BoolProperty(
        name="Clear Console",
        description="Clears the system console before playing or building",
        default=False
    )

    skip_update: BoolProperty(name="", default=False)

    def draw(self, context):
        self.skip_update = False
        layout = self.layout
        layout.label(text="Welcome to Armory!")

        if bpy.app.version[:2] != (5, 3):
            box = layout.box().column()
            box.label(text="Warning: For Armory to work correctly use Blender 5.3.")

        layout.prop(self, "sdk_path")
        sdk_path = get_sdk_path(context)
        if os.path.exists(os.path.join(sdk_path, 'blender')):
            sdk_exists = True
        else:
            sdk_exists = False
        if not sdk_exists:
            layout.label(text="The directory will be created.")
        elif sdk_source != SDKSource.PREFS:
            row = layout.row()
            row.alert = True
            if sdk_source == SDKSource.LOCAL:
                row.label(text=f'Using local SDK from {sdk_path}')
            elif sdk_source == SDKSource.ENV_VAR:
                row.label(text=f'Using SDK from "ARMSDK" environment variable: {sdk_path}')

        box = layout.box().column()

        row = box.row(align=True)
        row.label(text="Armory SDK Manager")
        col = row.column()
        col.alignment = "RIGHT"
        col.operator("arm_addon.help", icon="URL")

        box.label(text="Note: Development version may run unstable!")
        box.separator()

        row = box.row(align=True)
        row.alignment = 'EXPAND'
        row.operator("arm_addon.print_version_info", icon="INFO")
        if sdk_exists:
            row.operator("arm_addon.update", icon="FILE_REFRESH")
        else:
            row.operator("arm_addon.install", icon="IMPORT")
        row.operator("arm_addon.restore", icon="LOOP_BACK")

        if update_error_msg != '':
            col = box.column(align=True)
            col.scale_y = 0.8
            col.alignment = 'EXPAND'
            col.alert = True

            # Roughly estimate how much text fits in the current region's
            # width (approximation of box width)
            textwrap_width = int(bpy.context.region.width / 6)

            col.label(text='An error occurred:')
            lines = textwrap.wrap(update_error_msg, width=textwrap_width, break_long_words=True, initial_indent='  ', subsequent_indent='  ')
            for line in lines:
                col.label(text=line)

        box.label(text="Check console for download progress. Please restart Blender after successful SDK update.")

        layout.prop(self, "clear_on_compile")


def get_fp():
    if bpy.data.filepath == '':
        return ''
    return os.path.dirname(os.path.normpath(bpy.data.filepath))


def same_path(path1: str, path2: str) -> bool:
    """Compare whether two paths point to the same location."""
    if os.path.exists(path1) and os.path.exists(path2):
        return os.path.samefile(path1, path2)

    p1 = os.path.realpath(os.path.normpath(os.path.normcase(path1)))
    p2 = os.path.realpath(os.path.normpath(os.path.normcase(path2)))
    return p1 == p2


def get_sdk_path(context: bpy.context) -> str:
    """Returns the absolute path of the currently set Armory SDK.

    The path is read from the following sources in that priority (the
    topmost source is used if valid):
        1. Environment variable 'ARMSDK' (must be an absolute path).
           Useful to temporarily override the SDK path, e.g. when
           running from the command line.
        2. Local SDK in /armsdk relative to the current file.
        3. The SDK path specified in the add-on preferences.
    """
    global sdk_source

    sdk_envvar = os.environ.get('ARMSDK')
    if sdk_envvar is not None and os.path.isabs(sdk_envvar) and os.path.isdir(sdk_envvar) and os.path.exists(sdk_envvar):
        sdk_source = SDKSource.ENV_VAR
        return sdk_envvar

    fp = get_fp()
    if fp != '':  # blend file is not saved
        local_sdk = os.path.join(fp, 'armsdk')
        if os.path.exists(local_sdk):
            sdk_source = SDKSource.LOCAL
            return local_sdk

    sdk_source = SDKSource.PREFS
    preferences = context.preferences
    addon_prefs = preferences.addons["armory"].preferences
    return addon_prefs.sdk_path

def apply_unix_permissions(sdk):
    """Apply permissions to executable files in Linux and macOS

    The .zip format does not preserve file permissions and will
    cause every subprocess of Armory3D to not work at all. This
    workaround fixes the issue so Armory releases will work.
    """
    if get_os() == 'linux':
        paths = [
            os.path.join(sdk, "bin/ArmorBlend"),
            os.path.join(sdk, "bin/ArmorPad"),
            os.path.join(sdk, "bin/amake"),
        ]
    elif get_os() == 'mac':
        paths = [
            os.path.join(sdk, "bin/ArmorBlend.app/Contents/MacOS/ArmorBlend"),
            os.path.join(sdk, "bin/ArmorPad.app/Contents/MacOS/ArmorPad"),
            os.path.join(sdk, "bin/amake_mac"),
        ]
    else:
        return
    for path in paths:
        if os.path.isfile(path):
            os.chmod(path, 0o755)

def remove_readonly(func, path, excinfo):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def run_proc(cmd: list[str], done: Optional[Callable[[bool], None]] = None):
    def fn(p, done):
        p.wait()
        if done is not None:
            done(False)
    p = None

    try:
        p = subprocess.Popen(cmd)
    except OSError as err:
        if done is not None:
            done(True)
        print("Running command:", *cmd, "\n")
        if err.errno == 12:
            print("Make sure there is enough space for the SDK (at least 500mb)")
        elif err.errno == 13:
            print("Permission denied, try modifying the permission of the sdk folder")
        else:
            print("error: " + str(err))
    except Exception as err:
        if done is not None:
            done(True)
        print("Running command:", *cmd, "\n")
        print("error:", str(err), "\n")
    else:
        threading.Thread(target=fn, args=(p, done)).start()

    return p


def set_update_error(msg: str, err: Exception):
    traceback.print_exception(type(err), err, err.__traceback__)

    global update_error_msg
    update_error_msg = msg + ' The full error message has been printed to the console.'


def try_os_call(func: Callable, *args, **kwargs) -> bool:
    try:
        func(*args, **kwargs)
    except OSError as err:
        if hasattr(err, 'winerror'):
            if err.winerror == 32:  # file is used by another process (ERROR_SHARING_VIOLATION)
                set_update_error((
                    f'The file/path {err.filename} is used by at least one other process (ERROR_SHARING_VIOLATION).'
                    ' Please close all processes that reference it and try again.'
                ), err)
                return False

        set_update_error('There was an unknown error while updating/restoring the Armory SDK.', err)
        return False
    except Exception as err:
        set_update_error('There was an unknown error while updating/restoring the Armory SDK.', err)
        return False

    return True


def git_clone(done: Callable[[bool], None], rootdir: str, gitn: str, subdir: str):
    rootdir = os.path.normpath(rootdir)
    path = os.path.join(rootdir, subdir) if subdir != '' else rootdir

    if os.path.exists(path) and not os.path.exists(path + '_backup'):
        if not try_os_call(os.rename, path, path + '_backup'):
            return
    if os.path.exists(path):
        shutil.rmtree(path, onerror=remove_readonly)

    run_proc(['git', 'clone', 'https://github.com/' + gitn, path, '--depth', '1'], done)


def git_test(self: bpy.types.Operator):
    print('Testing if git is working...')
    try:
        p = subprocess.Popen(['git', '--version'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        output, _ = p.communicate()
    except (OSError, Exception) as exception:
        print(str(exception))
    else:
        if re.match("git version ([0-9]+).([0-9]+).([0-9]+)", output.decode('utf-8')):
            print('Git test succeeded.')
            return True

    msg = "Git test failed. Make sure git is installed (https://git-scm.com/downloads) or is working correctly."
    print(msg)
    self.report({"ERROR"}, msg)
    return False


def restore_repo(rootdir: str, subdir: str):
    rootdir = os.path.normpath(rootdir)
    path = os.path.join(rootdir, subdir) if subdir != '' else rootdir
    if os.path.exists(path + '_backup'):
        if os.path.exists(path):
            if not try_os_call(shutil.rmtree, path, onerror=remove_readonly):
                return
        if not try_os_call(os.rename, path + '_backup', path):
            # TODO: if rmtree() succeeds but rename fails the SDK needs
            #   manual cleanup by the user, add message to UI
            return


class ArmAddonPrintVersionInfoButton(bpy.types.Operator):
    bl_idname = "arm_addon.print_version_info"
    bl_label = "Print Version Info"
    bl_description = "Print detailed information about the used SDK version to the console. This requires Git"

    def execute(self, context):
        sdk_path = get_sdk_path(context)
        if sdk_path == "":
            self.report({"ERROR"}, "Configure Armory SDK path first")
            return {"CANCELLED"}

        if not git_test(self):
            return {"CANCELLED"}

        git_dir = os.path.join(sdk_path, '.git')
        if not os.path.exists(git_dir):
            msg = f"{git_dir} not found"
            self.report({"ERROR"}, msg)
            return {"CANCELLED"}

        def print_version_info():
            print("==============================")
            print("| SDK: Current commit        |")
            print("==============================")
            subprocess.check_call(["git", "branch", "-v"], cwd=sdk_path)

            print("==============================")
            print("| SDK: Modified files        |")
            print("==============================")
            subprocess.check_call(["git", "status", "--short"], cwd=sdk_path)

            print("Done.")

        # Don't block UI
        threading.Thread(target=print_version_info).start()

        return {"FINISHED"}


class ArmAddonInstallButton(bpy.types.Operator):
    """Download and set up Armory SDK"""
    bl_idname = "arm_addon.install"
    bl_label = "Download and set up SDK"
    bl_description = "Download and set up the latest development version"

    def execute(self, context):
        download_sdk(self, context)
        return {"FINISHED"}


class ArmAddonUpdateButton(bpy.types.Operator):
    """Update Armory SDK"""
    bl_idname = "arm_addon.update"
    bl_label = "Update SDK"
    bl_description = "Update to the latest development version"

    def execute(self, context):
        download_sdk(self, context)
        return {"FINISHED"}


def download_sdk(self: bpy.types.Operator, context):
    global update_error_msg
    update_error_msg = ''

    sdk_path = get_sdk_path(context)
    if sdk_path == "":
        self.report({"ERROR"}, "Configure Armory SDK path first")
        return {"CANCELLED"}

    self.report({'INFO'}, 'Downloading Armory SDK, check console for details.')
    print('Armory (current add-on version' + str(bl_info['version']) + '): Cloning SDK repository')
    if not os.path.exists(sdk_path):
        os.makedirs(sdk_path)
    if not git_test(self):
        return {"CANCELLED"}

    def done(failed: bool):
        if failed:
            self.report({"ERROR"}, "Failed downloading Armory SDK, check console for details.")
        else:
            update_armory_py(sdk_path)
            print('Armory SDK download completed, please restart Blender..')

    git_clone(done, sdk_path, 'armory3d/armorblend', '')


class ArmAddonRestoreButton(bpy.types.Operator):
    """Update Armory SDK"""
    bl_idname = "arm_addon.restore"
    bl_label = "Restore SDK"
    bl_description = "Restore stable version"

    def execute(self, context):
        sdk_path = get_sdk_path(context)
        if sdk_path == "":
            self.report({"ERROR"}, "Configure Armory SDK path first")
            return {"CANCELLED"}
        restore_repo(sdk_path, '')
        self.report({'INFO'}, 'Restored stable version')
        return {"FINISHED"}


class ArmAddonHelpButton(bpy.types.Operator):
    """Updater help"""
    bl_idname = "arm_addon.help"
    bl_label = "Help"
    bl_description = "Git is required for Armory Updater to work"

    def execute(self, context):
        webbrowser.open('https://github.com/armory3d/armorblend')
        return {"FINISHED"}


def update_armory_py(sdk_path: str):
    """Ensure that armory.py is up to date by copying it from the
    current SDK path. Note that because the current version of armory.py
    is already loaded as a Python module, this change lags one add-on
    reload behind.
    """
    arm_module_file = Path(sys.modules['armory'].__file__)
    sdk_armory_py = Path(sdk_path) / 'armory.py'

    # Nothing to do if armory.py is the SDK file itself (e.g. symlinked)
    if same_path(str(arm_module_file), str(sdk_armory_py)):
        return

    arm_module_file.unlink(missing_ok=True)
    shutil.copy(sdk_armory_py, arm_module_file)


def start_armory(sdk_path: str):
    global is_running
    global last_scripts_path
    global last_sdk_path

    if sdk_path == "":
        return

    scripts_path = os.path.join(sdk_path, "blender")
    if not os.path.exists(scripts_path):
        print("Armory load error: 'blender' folder not found in SDK path."
              " Please make sure the SDK path is correct or that the SDK"
              " was downloaded correctly.")
        return

    apply_unix_permissions(sdk_path)

    sys.path.append(scripts_path)
    last_scripts_path = scripts_path

    update_armory_py(sdk_path)

    import start
    if last_sdk_path != "":
        import importlib
        start = importlib.reload(start)

    use_local_sdk = (sdk_source == SDKSource.LOCAL)
    start.register(local_sdk=use_local_sdk)

    last_sdk_path = sdk_path
    is_running = True

    print(f'Running Armory SDK from {sdk_path}')


def stop_armory():
    global is_running

    if not is_running:
        return

    import start
    start.unregister()

    sys.path.remove(last_scripts_path)
    is_running = False


def restart_armory(context):
    old_sdk_source = sdk_source
    sdk_path = get_sdk_path(context)

    if sdk_path == "":
        if not is_running:
            print("Configure Armory SDK path first")
        stop_armory()
        return

    # Only restart Armory when the SDK path changed or it isn't running,
    # otherwise we can keep the currently running instance
    if not same_path(last_sdk_path, sdk_path) or sdk_source != old_sdk_source or not is_running:
        stop_armory()
        assert not is_running
        start_armory(sdk_path)


@persistent
def on_load_post(context):
    restart_armory(bpy.context)  # context is None, use bpy.context instead


def on_register_post():
    detect_sdk_path()
    restart_armory(bpy.context)


def register():
    global installing_file
    installing_file = find_installing_file()

    bpy.utils.register_class(ArmoryAddonPreferences)
    bpy.utils.register_class(ArmAddonPrintVersionInfoButton)
    bpy.utils.register_class(ArmAddonInstallButton)
    bpy.utils.register_class(ArmAddonUpdateButton)
    bpy.utils.register_class(ArmAddonRestoreButton)
    bpy.utils.register_class(ArmAddonHelpButton)
    bpy.app.handlers.load_post.append(on_load_post)

    # Hack to avoid _RestrictContext
    bpy.app.timers.register(on_register_post, first_interval=0.01)


def unregister():
    stop_armory()
    bpy.utils.unregister_class(ArmoryAddonPreferences)
    bpy.utils.unregister_class(ArmAddonInstallButton)
    bpy.utils.unregister_class(ArmAddonPrintVersionInfoButton)
    bpy.utils.unregister_class(ArmAddonUpdateButton)
    bpy.utils.unregister_class(ArmAddonRestoreButton)
    bpy.utils.unregister_class(ArmAddonHelpButton)
    bpy.app.handlers.load_post.remove(on_load_post)


if __name__ == "__main__":
    register()
