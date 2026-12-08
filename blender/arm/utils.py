import glob
import itertools
import os
import platform
import re
import subprocess
from typing import Any, Dict, List, Optional, Tuple, Union
import webbrowser

import bpy

import arm
import arm.log as log
import arm.make_state as state

if arm.is_reload(__name__):
    log = arm.reload_module(log)
    state = arm.reload_module(state)
else:
    arm.enable_reload(__name__)

# Passed by load_post handler when armsdk is found in project folder
use_local_sdk = False


class WorkingDir:
    """Context manager for safely changing the current working directory."""
    def __init__(self, cwd: str):
        self.cwd = cwd
        self.prev_cwd = os.getcwd()

    def __enter__(self):
        os.chdir(self.cwd)

    def __exit__(self, exc_type, exc_val, exc_tb):
        os.chdir(self.prev_cwd)


def convert_image(image, path, file_format='JPEG'):
    """Convert image to compatible format."""
    ren = bpy.context.scene.render
    orig_quality = ren.image_settings.quality
    orig_file_format = ren.image_settings.file_format
    orig_color_mode = ren.image_settings.color_mode
    ren.image_settings.quality = 100
    ren.image_settings.file_format = file_format
    if file_format == 'PNG':
        ren.image_settings.color_mode = 'RGBA'
    orig_image_colorspace = image.colorspace_settings.name
    image.colorspace_settings.name = 'Non-Color'
    image.save_render(path, scene=bpy.context.scene)
    image.colorspace_settings.name = orig_image_colorspace
    ren.image_settings.quality = orig_quality
    ren.image_settings.file_format = orig_file_format
    ren.image_settings.color_mode = orig_color_mode


def blend_name() -> str:
    return bpy.path.basename(bpy.context.blend_data.filepath).rsplit('.', 1)[0]


def build_dir() -> str:
    return 'build_' + safestr(blend_name())


def get_fp() -> str:
    if use_local_sdk and bpy.data.filepath == '':
        return os.getcwd()
    if bpy.data.filepath == '':
        return ''
    return os.path.dirname(os.path.normpath(bpy.data.filepath))


def get_fp_build() -> str:
    return os.path.join(get_fp(), build_dir())


def to_absolute_path(path: str, from_library: Optional[bpy.types.Library] = None) -> str:
    return os.path.normpath(bpy.path.abspath(path, start=get_fp(), library=from_library))


def get_os() -> str:
    s = platform.system()
    if s == 'Windows':
        return 'win'
    elif s == 'Darwin':
        return 'mac'
    else:
        return 'linux'


def get_os_is_windows() -> bool:
    return get_os() == 'win'


def get_sdk_path() -> str:
    sdk_envvar = os.environ.get('ARMSDK')
    if sdk_envvar is not None and os.path.isabs(sdk_envvar) and os.path.isdir(sdk_envvar):
        return os.path.normpath(sdk_envvar)
    addon_prefs = get_arm_preferences()
    if use_local_sdk:
        return os.path.normpath(get_fp() + '/armsdk/')
    return os.path.normpath(addon_prefs.sdk_path)


def get_arm_preferences():
    preferences = bpy.context.preferences
    return preferences.addons["armory"].preferences


def get_armorblend_app_path() -> str:
    """Path of the ArmorBlend.app bundle in the SDK on macOS."""
    return os.path.join(get_sdk_path(), 'bin', 'ArmorBlend.app')


def get_armorblend_path() -> str:
    """Path of the ArmorBlend binary in the SDK, used as the game player."""
    bin_path = os.path.join(get_sdk_path(), 'bin')
    if get_os() == 'win':
        names = ['ArmorBlend.exe', 'armorblend.exe']
    elif get_os() == 'mac':
        names = ['ArmorBlend.app/Contents/MacOS/ArmorBlend']
    else:
        names = ['ArmorBlend', 'armorblend']
    for name in names:
        path = os.path.join(bin_path, name)
        if os.path.isfile(path):
            return path
    return os.path.join(bin_path, names[0])


def get_armorpad_path() -> str:
    """Path of the ArmorPad binary in the SDK, used as the code editor."""
    if get_os() == 'win':
        names = ['ArmorPad.exe', 'armorpad.exe']
    elif get_os() == 'mac':
        names = ['ArmorPad.app/Contents/MacOS/ArmorPad']
    else:
        names = ['ArmorPad', 'armorpad']
    bin_dirs = []
    try:
        sdk = get_sdk_path()
    except Exception:
        sdk = ''
    if sdk != '':
        bin_dirs.append(os.path.join(sdk, 'bin'))
    bin_dirs.append(os.path.normpath(os.path.join(os.path.dirname(__file__), '..', '..', 'bin')))
    for bin_path in bin_dirs:
        for name in names:
            path = os.path.join(bin_path, name)
            if os.path.isfile(path):
                return path
    return os.path.join(bin_dirs[0], names[0])


def get_amake_path() -> str:
    """Path of the amake binary in the SDK, used to compile .shader files."""
    os_name = get_os()
    if os_name == 'win':
        name = 'amake.exe'
    elif os_name == 'mac':
        name = 'amake_mac'
    else:
        name = 'amake'
    try:
        sdk = get_sdk_path()
    except Exception:
        sdk = ''
    if sdk != '':
        path = os.path.join(sdk, 'bin', name)
        if os.path.isfile(path):
            return path
    fallback = os.path.normpath(os.path.join(os.path.dirname(__file__), '..', '..', 'bin', name))
    if os.path.isfile(fallback):
        return fallback
    return os.path.join(sdk, 'bin', name) if sdk != '' else fallback


def get_shader_target(web: Optional[bool] = None) -> str:
    """Returns the amake --ashader target ('spirv', 'metal', or 'wgsl') for the active runtime/platform."""
    if web is None:
        if state.is_export and 'Arm' in bpy.data.worlds:
            wrd = bpy.data.worlds['Arm']
            if len(wrd.arm_exporterlist) > wrd.arm_exporterlist_index:
                item = wrd.arm_exporterlist[wrd.arm_exporterlist_index]
                if getattr(item, 'arm_project_platform', '') == 'web':
                    return 'wgsl'
        if 'Arm' in bpy.data.worlds and bpy.data.worlds['Arm'].arm_runtime == 'Browser':
            return 'wgsl'
    elif web:
        return 'wgsl'
    if get_os() == 'mac':
        return 'metal'
    return 'spirv'


def compile_shader(shader_path: str, out_base_path: str, target: Optional[str] = None, defines: Optional[List[str]] = None) -> bool:
    """Compiles a Kong .shader file with amake --ashader into .vert.<ext> and .frag.<ext>."""
    if target is None:
        target = get_shader_target()
    amake = get_amake_path()
    if not os.path.isfile(amake):
        log.error(f'amake not found at "{amake}"')
        return False
    out_path = f'{out_base_path}.{target}'
    cmd = [amake, '--ashader', target, shader_path, out_path]
    if defines:
        for d in defines:
            cmd.append(d if d.startswith('-D') else f'-D{d}')
    kwargs: Dict[str, Any] = {'capture_output': True, 'text': True}
    if get_os_is_windows():
        kwargs['creationflags'] = subprocess.CREATE_NO_WINDOW
    res = subprocess.run(cmd, **kwargs)
    err = (res.stdout + res.stderr).strip()
    if res.returncode != 0 or 'assertion failed' in err.lower():
        log.error(f'amake failed to compile "{shader_path}" ({target}): {err}')
        return False
    return True


def fetch_bundled_script_names():
    wrd = bpy.data.worlds['Arm']
    wrd.arm_bundled_scripts_list.clear()

    trait_dir = os.path.join(get_sdk_path(), 'sources', 'trait')
    if os.path.isdir(trait_dir):
        with WorkingDir(trait_dir):
            for file in sorted(glob.glob('*.c')):
                wrd.arm_bundled_scripts_list.add().name = file.rsplit('.', 1)[0]


script_props: Dict[str, List[Tuple[str, str]]] = {}
script_props_defaults: Dict[str, List[Any]] = {}
script_warnings: Dict[str, List[Tuple[str, str]]] = {}

# Trait properties are declared in comments of the C scripts:
# // @prop float speed = 0.01
# // @prop vec4 axis = 0,0,1
PROP_REGEX = re.compile(
    r'^\s*//\s*@prop\s+(?P<type>[a-z0-9_]+)\s+(?P<identifier>[_a-z][_a-z0-9]*)(?:\s*=\s*(?P<value>.*?))?\s*$',
    re.IGNORECASE | re.MULTILINE
)
PROP_TYPES = {
    'float': 'Float', 'int': 'Int', 'bool': 'Bool', 'string': 'String',
    'vec2': 'Vec2', 'vec3': 'Vec3', 'vec4': 'Vec4',
    'object': 'Object', 'camera': 'CameraObject', 'light': 'LightObject', 'mesh': 'MeshObject', 'speaker': 'SpeakerObject',
}


def fetch_script_props(filename: str):
    """Parses the `// @prop <type> <name> = <value>` declarations of the given trait script."""
    with open(filename, 'r', encoding='utf-8') as sourcefile:
        source = sourcefile.read()

    if source == '':
        return

    name = filename.rsplit('.', 1)[0]
    for marker in ('/sources/', '\\sources\\', '/Sources/', '\\Sources\\'):
        if marker in name:
            name = name[name.rfind(marker) + len(marker):]
            break
    name = name.replace('/', '.').replace('\\', '.')

    # Strip project package prefix for user scripts under Sources/<pkg>/...
    wrd = bpy.data.worlds.get('Arm')
    if wrd is not None and not name.startswith('trait.'):
        pkg_prefix = safestr(wrd.arm_project_package) + '.'
        if name.startswith(pkg_prefix):
            name = name[len(pkg_prefix):]

    script_props[name] = []
    script_props_defaults[name] = []
    script_warnings[name] = []

    for match in re.finditer(PROP_REGEX, source):
        p_identifier: str = match.group('identifier')
        p_type = PROP_TYPES.get(match.group('type').lower())
        p_value: Optional[str] = match.group('value')
        if p_type is None:
            script_warnings[name].append((p_identifier, f'unsupported type `{match.group("type")}`!'))
            continue

        default_val = get_type_default_value(p_type)
        if p_value is not None and p_value != '':
            p_value = p_value.strip()
            if p_type.startswith('Vec'):
                values = [float(v) for v in p_value.split(',') if v.strip() != '']
                dimensions = int(p_type[-1])
                default_val = (values + [0.0] * dimensions)[:dimensions]
            elif p_type == 'String':
                default_val = p_value.strip('"\'')
            elif p_type == 'Bool':
                default_val = 'true' if p_value.lower() in ('true', '1') else 'false'
            else:
                default_val = p_value

        script_props[name].append((p_identifier, p_type))
        script_props_defaults[name].append(default_val)


def get_type_default_value(prop_type: str):
    if prop_type == "Int":
        return 0
    if prop_type == "Float":
        return 0.0
    if prop_type == "String" or prop_type in (
            "Object", "CameraObject", "LightObject", "MeshObject", "SpeakerObject"):
        return ""
    if prop_type == "Bool":
        return False
    if prop_type == "Vec2":
        return [0.0, 0.0]
    if prop_type == "Vec3":
        return [0.0, 0.0, 0.0]
    if prop_type == "Vec4":
        return [0.0, 0.0, 0.0, 0.0]
    return None


def fetch_script_names():
    if bpy.data.filepath == "":
        return
    wrd = bpy.data.worlds['Arm']
    wrd.arm_scripts_list.clear()
    sources_path = os.path.join(get_fp(), 'Sources', safestr(wrd.arm_project_package))
    if os.path.isdir(sources_path):
        with WorkingDir(sources_path):
            for file in sorted(glob.glob('**/*.c', recursive=True)):
                mod = file.rsplit('.', 1)[0].replace('\\', '/')
                mod_parts = mod.rsplit('/')
                if re.match('^[A-Z][A-Za-z0-9_]*$', mod_parts[-1]):
                    wrd.arm_scripts_list.add().name = mod.replace('/', '.')
                    fetch_script_props(file)


def fetch_trait_props():
    for o in bpy.data.objects:
        if o.override_library is None:
            fetch_prop(o)
    for s in bpy.data.scenes:
        fetch_prop(s)


def fetch_prop(o: Union[bpy.types.Object, bpy.types.Scene]):
    for item in o.arm_traitlist:
        name = 'trait.' + item.name if item.type_prop == 'Bundled Script' else item.name
        if name not in script_props:
            continue
        props = script_props[name]
        defaults = script_props_defaults[name]
        warnings = script_warnings[name]

        for i in range(len(item.arm_traitpropslist) - 1, -1, -1):
            ip = item.arm_traitpropslist[i]
            if ip.name not in [p[0] for p in props]:
                item.arm_traitpropslist.remove(i)

        for index, p in enumerate(props):
            found_prop = False
            for i_prop in item.arm_traitpropslist:
                if i_prop.name == p[0]:
                    if i_prop.type == p[1]:
                        found_prop = i_prop
                    else:
                        item.arm_traitpropslist.remove(item.arm_traitpropslist.find(i_prop.name))
                    break

            if not found_prop:
                prop = item.arm_traitpropslist.add()
                prop.name = p[0]
                prop.type = p[1]
                prop.set_value(defaults[index])
            else:
                prop = item.arm_traitpropslist[found_prop.name]
                if (found_prop.get_value() is None or found_prop.get_value() == "") and defaults[index]:
                    prop.set_value(defaults[index])

        item.arm_traitpropswarnings.clear()
        for warning in warnings:
            entry = item.arm_traitpropswarnings.add()
            entry.propName = warning[0]
            entry.warning = warning[1]


def fetch_bundled_trait_props():
    for owner in itertools.chain(bpy.data.objects, bpy.data.scenes):
        for t in owner.arm_traitlist:
            if t.type_prop == 'Bundled Script' and t.name != '':
                file_path = os.path.join(get_sdk_path(), 'sources', 'trait', t.name + '.c')
                if os.path.isfile(file_path):
                    fetch_script_props(file_path)
                    fetch_prop(owner)


def update_trait_collections():
    for col in list(bpy.data.collections):
        if col.name.startswith('Trait|'):
            bpy.data.collections.remove(col)
    for o in bpy.data.objects:
        for t in o.arm_traitlist:
            if t.name == '':
                continue
            if 'Trait|' + t.name not in bpy.data.collections:
                col = bpy.data.collections.new('Trait|' + t.name)
            else:
                col = bpy.data.collections['Trait|' + t.name]
            try:
                col.objects.link(o)
            except RuntimeError:
                pass


def merge_into_collection(col_src, col_dst, clear_dst=True):
    if clear_dst:
        col_dst.clear()
    for item_src in col_src:
        item_dst = col_dst.add()
        prop_names = [p.identifier for p in item_src.bl_rna.properties if not p.is_readonly]
        for prop_name in prop_names:
            setattr(item_dst, prop_name, getattr(item_src, prop_name))


def safesrc(s: str) -> str:
    s = safestr(s).replace('.', '_').replace('-', '_').replace(' ', '')
    if len(s) > 0 and s[0].isdigit():
        s = '_' + s
    return s


def safestr(s: str) -> str:
    for c in r'''[]/\;,><&*:§$%=+@!#^()|?^'"''':
        s = s.replace(c, '_')
    return ''.join([i if ord(i) < 128 else '_' for i in s])


def asset_name(bdata) -> Optional[str]:
    if bdata is None:
        return None
    name = bdata.name
    if getattr(bdata, 'library', None) is not None:
        lib_path = os.path.normpath(bpy.path.abspath(bdata.library.filepath))
        try:
            rel_path = os.path.relpath(lib_path, get_fp())
        except ValueError:
            rel_path = os.path.basename(lib_path)
        if rel_path.startswith(os.pardir):
            rel_path = os.path.basename(lib_path)
        name += '_' + safestr(os.path.splitext(rel_path)[0].replace(os.sep, '_'))
    return name


def asset_path(s: str) -> str:
    return s[2:] if s[:2] == '//' else s


def extract_filename(s: str) -> str:
    return os.path.basename(asset_path(s))


def get_active_scene() -> bpy.types.Scene:
    wrd = bpy.data.worlds['Arm']
    if not state.is_export:
        return bpy.context.scene if wrd.arm_play_scene is None else wrd.arm_play_scene
    item = wrd.arm_exporterlist[wrd.arm_exporterlist_index]
    return item.arm_project_scene if item.arm_project_scene is not None else bpy.context.scene


def check_blender_version(op: bpy.types.Operator):
    if bpy.app.version[:2] != (5, 3):
        op.report({'INFO'}, 'INFO: For Armory to work correctly use Blender 5.3.')


def check_saved(self) -> bool:
    if bpy.data.filepath == "":
        msg = "Save blend file first"
        self.report({"ERROR"}, msg) if self is not None else log.warn(msg)
        return False
    return True


def check_path(s: str) -> bool:
    for c in r'[];><&*%=+@!#^()|?^':
        if c in s:
            return False
    for c in s:
        if ord(c) > 127:
            return False
    return True


def check_sdkpath(self) -> bool:
    s = get_sdk_path()
    if not check_path(s):
        msg = f"SDK path '{s}' contains special characters. Please move SDK to different path for now."
        self.report({"ERROR"}, msg) if self is not None else log.warn(msg)
        return False
    return True


def check_projectpath(self) -> bool:
    s = get_fp()
    if not check_path(s):
        msg = f"Project path '{s}' contains special characters, build process may fail."
        self.report({"ERROR"}, msg) if self is not None else log.warn(msg)
        return False
    return True


def open_editor(script_path=None):
    """Opens the project folder (and script_path if given) in ArmorPad."""
    pad_bin = get_armorpad_path()
    if not os.path.isfile(pad_bin):
        raise FileNotFoundError(f'ArmorPad executable not found: {pad_bin}')

    project_path = os.path.normpath(get_fp())
    args = [pad_bin, project_path]
    if script_path is not None:
        script_path = os.path.normpath(script_path)
        if script_path != project_path:
            args.append(script_path)
    subprocess.Popen(args)


def open_folder(folder_path: str):
    if get_os() == 'win':
        os.startfile(os.path.normpath(folder_path))
    elif get_os() == 'mac':
        subprocess.run(['open', folder_path])
    elif get_os() == 'linux':
        subprocess.run(['xdg-open', folder_path])
    else:
        webbrowser.open('file://' + folder_path)


def check_default_props():
    wrd = bpy.data.worlds['Arm']
    if wrd.arm_project_name == '':
        wrd.arm_project_name = blend_name()


def register(local_sdk=False):
    global use_local_sdk
    use_local_sdk = local_sdk


def unregister():
    pass
