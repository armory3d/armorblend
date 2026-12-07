from typing import Union

import bpy
from mathutils import Euler, Vector

import arm.log
import arm.material.cycles as c
import arm.material.cycles_functions as c_functions
from arm.material.parser_state import ParserState, ParserPass
from arm.material.shader import floatstr, vec3str

if arm.is_reload(__name__):
    arm.log = arm.reload_module(arm.log)
    c = arm.reload_module(c)
    c_functions = arm.reload_module(c_functions)
    arm.material.parser_state = arm.reload_module(arm.material.parser_state)
    from arm.material.parser_state import ParserState, ParserPass
    arm.material.shader = arm.reload_module(arm.material.shader)
    from arm.material.shader import floatstr, vec3str
else:
    arm.enable_reload(__name__)


def parse_curvevec(node: bpy.types.ShaderNodeVectorCurve, out_socket: bpy.types.NodeSocket, state: ParserState) -> vec3str:
    fac = c.get_value_input(node, ['Fac'])
    vec = c.get_vector_input(node, ['Vector'])
    curves = node.mapping.curves
    name = c.node_name(node.name)
    return '(float3({0}, {1}, {2}) * {3})'.format(
        c.vector_curve(name + '0', vec + '.x', curves[0].points),
        c.vector_curve(name + '1', vec + '.y', curves[1].points),
        c.vector_curve(name + '2', vec + '.z', curves[2].points), fac)


def parse_bump(node: bpy.types.ShaderNodeBump, out_socket: bpy.types.NodeSocket, state: ParserState) -> vec3str:
    if state.curshader.shader_type != 'frag':
        arm.log.warn("Bump node not supported outside of fragment shaders")
        return 'float3(0.0, 0.0, 0.0)'

    strength = c.get_value_input(node, ['Strength'])
    height = c.get_value_input(node, ['Height'])

    state.current_pass = ParserPass.DX_SCREEN_SPACE
    height_dx = c.get_value_input(node, ['Height'])
    state.current_pass = ParserPass.DY_SCREEN_SPACE
    height_dy = c.get_value_input(node, ['Height'])
    state.current_pass = ParserPass.REGULAR

    if height_dx != height or height_dy != height:
        tangent = f'{c.dfdx_fine("wposition")} + n * ({height_dx} - {height})'
        bitangent = f'{c.dfdy_fine("wposition")} + n * ({height_dy} - {height})'

        bitangent_first = node.invert
        if bitangent_first:
            res = f'normalize(lerp(n, normalize(cross({bitangent}, {tangent})), {strength}))'
        else:
            res = f'normalize(lerp(n, normalize(cross({tangent}, {bitangent})), {strength}))'
    else:
        res = 'n'

    return res


def parse_mapping(node: bpy.types.ShaderNodeMapping, out_socket: bpy.types.NodeSocket, state: ParserState) -> vec3str:
    input_vector: bpy.types.NodeSocket = c.get_socket(node.inputs, 'Vector')
    input_location: bpy.types.NodeSocket = c.get_socket(node.inputs, 'Location')
    input_rotation: bpy.types.NodeSocket = c.get_socket(node.inputs, 'Rotation')
    input_scale: bpy.types.NodeSocket = c.get_socket(node.inputs, 'Scale')
    out = c.parse_vector_input(input_vector) if input_vector.is_linked else c.to_vec3(input_vector.default_value)
    location = c.parse_vector_input(input_location) if input_location.is_linked else c.to_vec3(input_location.default_value)
    rotation = c.parse_vector_input(input_rotation) if input_rotation.is_linked else c.to_vec3(input_rotation.default_value)
    scale = c.parse_vector_input(input_scale) if input_scale.is_linked else c.to_vec3(input_scale.default_value)

    def calc_scale(output: str) -> str:
        if input_scale.is_linked or input_scale.default_value != Vector((1, 1, 1)):
            if node.vector_type == 'TEXTURE':
                output = f'({output} / {scale})'
            else:
                output = f'({output} * {scale})'
        return output

    def calc_location(output: str) -> str:
        if input_location.is_linked or input_location.default_value != Vector((0, 0, 0)):
            if node.vector_type == 'TEXTURE':
                output = f'({output} - {location})'
            else:
                output = f'({output} + {location})'
        return output

    out = calc_location(out) if node.vector_type == 'TEXTURE' else calc_scale(out)

    if input_rotation.is_linked or input_rotation.default_value != Euler((0, 0, 0)):
        var_name = c.node_name(node.name) + "_rotation" + state.get_parser_pass_suffix()
        sign = '' if node.vector_type == 'TEXTURE' else '-'
        state.curshader.write(f'float3 {var_name}_r = {sign}({rotation});')
        state.curshader.write(f'float {var_name}_cx = cos({var_name}_r.x); float {var_name}_sx = sin({var_name}_r.x);')
        state.curshader.write(f'float {var_name}_cy = cos({var_name}_r.y); float {var_name}_sy = sin({var_name}_r.y);')
        state.curshader.write(f'float {var_name}_cz = cos({var_name}_r.z); float {var_name}_sz = sin({var_name}_r.z);')
        # Construct 3-column float3x3 matrices (Kong requires mat * vec, not vec * mat)
        state.curshader.write(f'float3x3 {var_name}X = float3x3(float3(1.0, 0.0, 0.0), float3(0.0, {var_name}_cx, -{var_name}_sx), float3(0.0, {var_name}_sx, {var_name}_cx));')
        state.curshader.write(f'float3x3 {var_name}Y = float3x3(float3({var_name}_cy, 0.0, {var_name}_sy), float3(0.0, 1.0, 0.0), float3(-{var_name}_sy, 0.0, {var_name}_cy));')
        state.curshader.write(f'float3x3 {var_name}Z = float3x3(float3({var_name}_cz, -{var_name}_sz, 0.0), float3({var_name}_sz, {var_name}_cz, 0.0), float3(0.0, 0.0, 1.0));')
        out = f'({var_name}Z * ({var_name}Y * ({var_name}X * ({out}))))'

    out = calc_scale(out) if node.vector_type == 'TEXTURE' else calc_location(out)

    return out


def parse_normal(node: bpy.types.ShaderNodeNormal, out_socket: bpy.types.NodeSocket, state: ParserState) -> Union[floatstr, vec3str]:
    nor1 = c.to_vec3(node.outputs['Normal'].default_value)

    if out_socket == node.outputs['Normal']:
        return nor1

    elif out_socket == node.outputs['Dot']:
        nor2 = c.get_vector_input(node, ["Normal"])
        return f'dot({nor1}, {nor2})'


def parse_normalmap(node: bpy.types.ShaderNodeNormalMap, out_socket: bpy.types.NodeSocket, state: ParserState) -> vec3str:
    c.parse_normal_map_color_input(node.inputs['Color'], node.inputs['Strength'])
    return 'n'


def parse_vectortransform(node: bpy.types.ShaderNodeVectorTransform, out_socket: bpy.types.NodeSocket, state: ParserState) -> vec3str:
    return c.get_vector_input(node, ['Vector'])


def parse_displacement(node: bpy.types.ShaderNodeDisplacement, out_socket: bpy.types.NodeSocket, state: ParserState) -> vec3str:
    height = c.get_value_input(node, ['Height'])
    scale = c.get_value_input(node, ['Scale'])
    return f'(float3({height}, {height}, {height}) * {scale})'


def parse_vectorrotate(node: bpy.types.ShaderNodeVectorRotate, out_socket: bpy.types.NodeSocket, state: ParserState) -> vec3str:
    rtype = node.rotation_type
    input_vector = c.get_vector_input(node, ['Vector'])
    input_center = c.get_vector_input(node, ['Center'])
    input_axis = c.get_vector_input(node, ['Axis'])
    input_angle = c.get_value_input(node, ['Angle'])
    input_rotation = c.get_vector_input(node, ['Rotation'])

    inv_mul = '-1.0' if node.invert else '1.0'
    state.curshader.add_function(c_functions.str_rotate_around_axis)

    if rtype == 'AXIS_ANGLE':
        vname = c.node_name(node.name) + '_vrot' + state.get_parser_pass_suffix()
        state.curshader.write(f'float3 {vname} = {input_vector};')
        state.curshader.write(f'if (length({input_axis}) != 0.0) {{ {vname} = rotate_around_axis({input_vector} - {input_center}, normalize({input_axis}), ({input_angle}) * ({inv_mul})) + {input_center}; }}')
        return vname
    elif rtype == 'X_AXIS':
        return f'(rotate_around_axis({input_vector} - {input_center}, float3(1.0, 0.0, 0.0), ({input_angle}) * ({inv_mul})) + {input_center})'
    elif rtype == 'Y_AXIS':
        return f'(rotate_around_axis({input_vector} - {input_center}, float3(0.0, 1.0, 0.0), ({input_angle}) * ({inv_mul})) + {input_center})'
    elif rtype == 'Z_AXIS':
        return f'(rotate_around_axis({input_vector} - {input_center}, float3(0.0, 0.0, 1.0), ({input_angle}) * ({inv_mul})) + {input_center})'
    elif rtype == 'EULER_XYZ':
        state.curshader.add_function(c_functions.str_euler_to_mat3)
        mat_expr = f'transpose(euler_to_mat3({input_rotation}))' if node.invert else f'euler_to_mat3({input_rotation})'
        return f'(({mat_expr}) * ({input_vector} - {input_center}) + {input_center})'

    return 'float3(1.0, 0.0, 0.0)'
