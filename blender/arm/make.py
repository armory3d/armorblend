"""Builds and plays the project, games run in the ArmorPaint player (see player.py)."""
import os
from queue import Queue
import shutil
import stat
import subprocess
import threading
from typing import Callable

import bpy

import arm
import arm.log as log
import arm.make_state as state
import arm.player as player
import arm.utils

if arm.is_reload(__name__):
    log = arm.reload_module(log)
    state = arm.reload_module(state)
    player = arm.reload_module(player)
    arm.utils = arm.reload_module(arm.utils)
else:
    arm.enable_reload(__name__)

# Queue of threads and their done callbacks. Item format: [thread, done]
thread_callback_queue = Queue(maxsize=0)


def run_proc(cmd, done: Callable) -> subprocess.Popen:
    """Creates a subprocess with the given command and returns it.

    If Blender is not running in background mode, a thread is spawned
    that waits until the subprocess has finished executing to not freeze
    the UI, otherwise (in background mode) execution is blocked until
    the subprocess has finished.

    If `done` is not `None`, it is called afterwards in the main thread.
    """
    use_thread = not bpy.app.background

    def wait_for_proc(proc: subprocess.Popen):
        proc.wait()

        if use_thread:
            thread_callback_queue.put([threading.current_thread(), done], block=True)
        else:
            done()

    print(*cmd)
    p = subprocess.Popen(cmd)

    if use_thread:
        threading.Thread(target=wait_for_proc, args=(p,)).start()
    else:
        wait_for_proc(p)

    return p


def remove_readonly(func, path, excinfo):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def play():
    """Builds the active scene and plays it, in the browser with the Browser runtime."""
    wrd = bpy.data.worlds['Arm']
    player.play(web=wrd.arm_runtime == 'Browser')


def build_success():
    """Plays the last build again."""
    wrd = bpy.data.worlds['Arm']
    player.run(web=wrd.arm_runtime == 'Browser')


def play_done():
    """Called if the player was stopped/terminated."""
    if state.proc_play is not None:
        if state.proc_play.returncode != 0:
            log.warn(f'Player exited code {state.proc_play.returncode}')
    state.proc_play = None
    state.redraw_ui = True
    log.clear()


def clean():
    os.chdir(arm.utils.get_fp())
    try:
        if os.path.isdir(arm.utils.build_dir()):
            shutil.rmtree(arm.utils.build_dir(), onerror=remove_readonly)
    except Exception:
        print('Armory Warning: Some files in the build folder are locked')
