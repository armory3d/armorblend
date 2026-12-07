import time

import arm
import arm.log
import arm.props_traits_props
import arm.props_traits
import arm.props_exporter
import arm.props
import arm.props_ui
import arm.handlers
import arm.utils
import arm.keymap

reload_started = 0

if arm.is_reload(__name__):
    arm.log.debug('Reloading Armory SDK...')
    reload_started = time.time()

    import importlib
    arm = importlib.reload(arm)  # type: ignore

    arm.props_traits_props = arm.reload_module(arm.props_traits_props)
    arm.props_traits = arm.reload_module(arm.props_traits)
    arm.props_exporter = arm.reload_module(arm.props_exporter)
    arm.props = arm.reload_module(arm.props)
    arm.props_ui = arm.reload_module(arm.props_ui)
    arm.handlers = arm.reload_module(arm.handlers)
    arm.utils = arm.reload_module(arm.utils)
    arm.keymap = arm.reload_module(arm.keymap)
else:
    arm.enable_reload(__name__)

def register(local_sdk=False):
    arm.utils.register(local_sdk=local_sdk)
    arm.props_traits_props.register()
    arm.props_traits.register()
    arm.props_exporter.register()
    arm.props.register()
    arm.props_ui.register()
    arm.keymap.register()
    arm.handlers.register()

    if reload_started != 0:
        arm.log.debug(f'Armory SDK: Reloading finished in {time.time() - reload_started:.3f}s')


def unregister():
    arm.handlers.unregister()
    arm.keymap.unregister()
    arm.props_ui.unregister()
    arm.props.unregister()
    arm.props_exporter.unregister()
    arm.props_traits.unregister()
    arm.props_traits_props.unregister()
    arm.utils.unregister()
