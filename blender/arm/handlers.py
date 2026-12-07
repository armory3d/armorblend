import queue

import bpy
from bpy.app.handlers import persistent

import arm
import arm.make_state as state
import arm.utils
import arm.world
from arm import log, make, props

if arm.is_reload(__name__):
    log = arm.reload_module(log)
    make = arm.reload_module(make)
    state = arm.reload_module(state)
    props = arm.reload_module(props)
    arm.utils = arm.reload_module(arm.utils)
    arm.world = arm.reload_module(arm.world)
else:
    arm.enable_reload(__name__)


def always() -> float:
    if state.redraw_ui:
        for area in bpy.context.screen.areas:
            if area.type in ('NODE_EDITOR', 'PROPERTIES', 'VIEW_3D'):
                area.tag_redraw()
        state.redraw_ui = False
    return 0.5


def poll_threads() -> float:
    """Polls the thread callback queue and executes finished callbacks on the main thread."""
    try:
        thread, callback = make.thread_callback_queue.get(block=False)
    except queue.Empty:
        return 0.25

    thread.join()

    try:
        callback()
    except Exception as e:
        bpy.app.timers.unregister(poll_threads)
        bpy.app.timers.register(poll_threads, first_interval=0.01, persistent=True)
        raise e

    return 0.01


@persistent
def on_save_pre(context):
    wrd = bpy.data.worlds.get('Arm')
    if wrd is not None:
        wrd.arm_version = props.arm_version
        wrd.arm_commit = props.arm_commit


@persistent
def on_load_pre(context):
    log.clear(clear_warnings=True, clear_errors=True)


@persistent
def on_load_post(context):
    props.init_properties_on_load()
    arm.utils.fetch_bundled_script_names()
    arm.utils.update_trait_collections()
    arm.world.on_load_post()


@persistent
def on_depsgraph_update_post(scene, depsgraph=None):
    if depsgraph is not None:
        arm.world.on_depsgraph_update(depsgraph)


@persistent
def on_undo_redo_post(*_args):
    arm.world.mark_world_dirty()


def register():
    bpy.app.handlers.save_pre.append(on_save_pre)
    bpy.app.handlers.load_pre.append(on_load_pre)
    bpy.app.handlers.load_post.append(on_load_post)
    bpy.app.handlers.depsgraph_update_post.append(on_depsgraph_update_post)
    bpy.app.handlers.undo_post.append(on_undo_redo_post)
    bpy.app.handlers.redo_post.append(on_undo_redo_post)

    bpy.app.timers.register(always, persistent=True)
    bpy.app.timers.register(poll_threads, persistent=True)

    if arm.utils.get_fp() != '' and arm.utils.get_os() == 'win':
        on_load_post(None)


def unregister():
    bpy.app.timers.unregister(poll_threads)
    bpy.app.timers.unregister(always)

    bpy.app.handlers.redo_post.remove(on_undo_redo_post)
    bpy.app.handlers.undo_post.remove(on_undo_redo_post)
    bpy.app.handlers.depsgraph_update_post.remove(on_depsgraph_update_post)
    bpy.app.handlers.load_post.remove(on_load_post)
    bpy.app.handlers.load_pre.remove(on_load_pre)
    bpy.app.handlers.save_pre.remove(on_save_pre)
