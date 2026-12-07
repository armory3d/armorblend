import bpy

import arm

if not arm.is_reload(__name__):
    arm.enable_reload(__name__)


def equals_color_socket(socket: bpy.types.NodeSocketColor, value: tuple[float, ...], *, comp_alpha=True) -> bool:
    # NodeSocketColor.default_value is of bpy_prop_array type that doesn't
    # support direct comparison
    return (
        socket.default_value[0] == value[0]
        and socket.default_value[1] == value[1]
        and socket.default_value[2] == value[2]
        and (socket.default_value[3] == value[3] if comp_alpha else True)
    )
