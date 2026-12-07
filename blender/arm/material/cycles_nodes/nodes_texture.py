from typing import Union

import bpy

import arm
import arm.log as log
import arm.material.cycles as c
import arm.material.cycles_functions as c_functions
from arm.material.parser_state import ParserState
from arm.material.shader import floatstr, vec3str, kong_float

if arm.is_reload(__name__):
    log = arm.reload_module(log)
    c = arm.reload_module(c)
    c_functions = arm.reload_module(c_functions)
    arm.material.parser_state = arm.reload_module(arm.material.parser_state)
    from arm.material.parser_state import ParserState
    arm.material.shader = arm.reload_module(arm.material.shader)
    from arm.material.shader import floatstr, vec3str, kong_float
else:
    arm.enable_reload(__name__)


def parse_tex_brick(node: bpy.types.ShaderNodeTexBrick, out_socket: bpy.types.NodeSocket, state: ParserState) -> Union[floatstr, vec3str]:
    state.curshader.add_function(c_functions.str_tex_brick_blender)

    if c.get_socket(node.inputs, 'Vector').is_linked:
        co = c.get_vector_input(node, ['Vector'])
    else:
        co = 'bposition'

    offset_amount = kong_float(node.offset)
    offset_frequency = kong_float(node.offset_frequency)
    squash_amount = kong_float(node.squash)
    squash_frequency = kong_float(node.squash_frequency)

    col1 = c.get_vector_input(node, ['Color1'])
    col2 = c.get_vector_input(node, ['Color2'])
    mortar = c.get_vector_input(node, ['Mortar'])
    scale = c.get_value_input(node, ['Scale'])
    mortar_size = c.get_value_input(node, ['Mortar Size'])
    mortar_smooth = c.get_value_input(node, ['Mortar Smooth'])
    bias = c.get_value_input(node, ['Bias'])
    brick_width = c.get_value_input(node, ['Brick Width'])
    row_height = c.get_value_input(node, ['Row Height'])

    # Color
    if out_socket == node.outputs['Color']:
        res = f'tex_brick_blender({co}, {col1}, {col2}, {mortar}, {scale}, {mortar_size}, {mortar_smooth}, {bias}, {brick_width}, {row_height}, {offset_amount}, {offset_frequency}, {squash_amount}, {squash_frequency})'
    # Fac
    else:
        res = f'tex_brick_blender_f({co}, {col1}, {col2}, {mortar}, {scale}, {mortar_size}, {mortar_smooth}, {bias}, {brick_width}, {row_height}, {offset_amount}, {offset_frequency}, {squash_amount}, {squash_frequency})'

    return res


def parse_tex_checker(node: bpy.types.ShaderNodeTexChecker, out_socket: bpy.types.NodeSocket, state: ParserState) -> Union[floatstr, vec3str]:
    state.curshader.add_function(c_functions.str_tex_checker)

    if c.get_socket(node.inputs, 'Vector').is_linked:
        co = c.get_vector_input(node, ['Vector'])
    else:
        co = 'bposition'

    # Color
    scale = c.get_value_input(node, ['Scale'])
    if out_socket == node.outputs['Color']:
        col1 = c.get_vector_input(node, ['Color1'])
        col2 = c.get_vector_input(node, ['Color2'])
        res = f'tex_checker({co}, {col1}, {col2}, {scale})'
    # Fac
    else:
        res = 'tex_checker_f({0}, {1})'.format(co, scale)

    return res


def parse_tex_gradient(node: bpy.types.ShaderNodeTexGradient, out_socket: bpy.types.NodeSocket, state: ParserState) -> Union[floatstr, vec3str]:
    if c.get_socket(node.inputs, 'Vector').is_linked:
        co = c.get_vector_input(node, ['Vector'])
    else:
        co = 'bposition'

    grad = node.gradient_type
    if grad == 'LINEAR':
        f = f'{co}.x'
    elif grad == 'QUADRATIC':
        f = '0.0'
    elif grad == 'EASING':
        f = '0.0'
    elif grad == 'DIAGONAL':
        f = f'({co}.x + {co}.y) * 0.5'
    elif grad == 'RADIAL':
        f = f'atan2({co}.y, {co}.x) / PI2 + 0.5'
    elif grad == 'QUADRATIC_SPHERE':
        f = '0.0'
    else:  # SPHERICAL
        f = f'max(1.0 - sqrt({co}.x * {co}.x + {co}.y * {co}.y + {co}.z * {co}.z), 0.0)'

    # Color
    if out_socket == node.outputs['Color']:
        vname = c.node_name(node.name) + '_grad' + state.get_parser_pass_suffix()
        state.curshader.write(f'float {vname} = clamp({f}, 0.0, 1.0);')
        res = f'float3({vname}, {vname}, {vname})'
    # Fac
    else:
        res = f'(clamp({f}, 0.0, 1.0))'

    return res


def parse_tex_image(node: bpy.types.ShaderNodeTexImage, out_socket: bpy.types.NodeSocket, state: ParserState) -> Union[floatstr, vec3str]:
    # Color or Alpha output
    use_color_out = out_socket == node.outputs['Color']

    tex_store = c.store_var_name(node)

    if c.node_need_reevaluation_for_screenspace_derivative(node):
        tex_store += state.get_parser_pass_suffix()

    # Already fetched
    if c.is_parsed(tex_store):
        if use_color_out:
            return f'{tex_store}.rgb'
        else:
            return f'{tex_store}.a'

    tex_name = c.node_name(node.name)
    tex = c.make_texture_from_image_node(node, tex_name)

    if tex is not None:
        state.curshader.write_textures += 1
        unpremultiply = node.image is not None and node.image.alpha_mode != 'CHANNEL_PACKED'
        if use_color_out:
            to_linear = node.image is not None and node.image.colorspace_settings.name == 'sRGB'
            res = f'{c.texture_store(node, tex, tex_name, to_linear, unpremultiply=unpremultiply)}.rgb'
        else:
            res = f'{c.texture_store(node, tex, tex_name, unpremultiply=unpremultiply)}.a'
        state.curshader.write_textures -= 1
        return res

    # Empty texture
    elif node.image is None:
        tex = {
            'name': tex_name,
            'file': ''
        }
        if use_color_out:
            return '{0}.rgb'.format(c.texture_store(node, tex, tex_name, to_linear=False))
        return '{0}.a'.format(c.texture_store(node, tex, tex_name, to_linear=True))

    # Pink color for missing texture
    else:
        if use_color_out:
            state.parsed.add(tex_store)
            state.curshader.write_textures += 1
            state.curshader.write(f'float4 {tex_store} = float4(1.0, 0.0, 1.0, 1.0);')
            state.curshader.write_textures -= 1
            return f'{tex_store}.rgb'
        else:
            state.curshader.write(f'float4 {tex_store} = float4(1.0, 0.0, 1.0, 1.0);')
            return f'{tex_store}.a'


def parse_tex_magic(node: bpy.types.ShaderNodeTexMagic, out_socket: bpy.types.NodeSocket, state: ParserState) -> Union[floatstr, vec3str]:
    state.curshader.add_function(c_functions.str_tex_magic)

    if c.get_socket(node.inputs, 'Vector').is_linked:
        co = c.get_vector_input(node, ['Vector'])
    else:
        co = 'bposition'

    scale = c.get_value_input(node, ['Scale'])

    # Color
    if out_socket == node.outputs['Color']:
        res = f'tex_magic({co} * {scale} * 4.0)'
    # Fac
    else:
        res = f'tex_magic_f({co} * {scale} * 4.0)'

    return res


def parse_tex_noise(node: bpy.types.ShaderNodeTexNoise, out_socket: bpy.types.NodeSocket, state: ParserState) -> Union[floatstr, vec3str]:
    c.write_procedurals()
    state.curshader.add_function(c_functions.str_tex_noise)
    if c.get_socket(node.inputs, 'Vector').is_linked:
        co = c.get_vector_input(node, ['Vector'])
    else:
        co = 'bposition'

    scale = c.get_value_input(node, ['Scale'])
    detail = c.get_value_input(node, ['Detail'])
    distortion = c.get_value_input(node, ['Distortion'])

    if node.noise_type == "FBM":
        state.curshader.add_function(c_functions.str_tex_musgrave)
        if out_socket == node.outputs['Color']:
            res = 'float3(tex_musgrave_f({0} * {1}, {2}, {3}), tex_musgrave_f({0} * {1} + 120.0, {2}, {3}), tex_musgrave_f({0} * {1} + 168.0, {2}, {3}))'.format(co, scale, detail, distortion)
        else:
            res = f'tex_musgrave_f({co} * {scale} * 1.0, {detail}, {distortion})'
    else:
        if out_socket == node.outputs['Color']:
            res = 'float3(tex_noise({0} * {1}, {2}, {3}), tex_noise({0} * {1} + 120.0, {2}, {3}), tex_noise({0} * {1} + 168.0, {2}, {3}))'.format(co, scale, detail, distortion)
        else:
            res = 'tex_noise({0} * {1}, {2}, {3})'.format(co, scale, detail, distortion)

    if node.normalize:
        res = f'(1.0 - ({res}))'
    return res


def parse_tex_sky(node: bpy.types.ShaderNodeTexSky, out_socket: bpy.types.NodeSocket, state: ParserState) -> vec3str:
    return c.to_vec3([0.0, 0.0, 0.0])


def parse_tex_environment(node: bpy.types.ShaderNodeTexEnvironment, out_socket: bpy.types.NodeSocket, state: ParserState) -> vec3str:
    log.warn('Environment Texture node is not supported for object node trees, using default value')
    return c.to_vec3([0.0, 0.0, 0.0])


def parse_tex_voronoi(node: bpy.types.ShaderNodeTexVoronoi, out_socket: bpy.types.NodeSocket, state: ParserState) -> Union[floatstr, vec3str]:
    outp = 0
    if out_socket.type == 'RGBA':
        outp = 1
    elif out_socket.type == 'VECTOR':
        outp = 2
    m = 0
    if node.distance == 'MANHATTAN':
        m = 1
    elif node.distance == 'CHEBYCHEV':
        m = 2
    elif node.distance == 'MINKOWSKI':
        m = 3
    # TODO: Add node.distance == 'MANHATHAN'
    #       Add node.feature
    #       Add node.voronoi_dimensions

    c.write_procedurals()
    state.curshader.add_function(c_functions.str_tex_voronoi)

    if c.get_socket(node.inputs, 'Vector').is_linked:
        co = c.get_vector_input(node, ['Vector'])
    else:
        co = 'bposition'

    # TODO: Add Blender 4.0+ values
    scale = c.get_value_input(node, ['Scale'])
    exp = c.get_value_input(node, ['Exponent'])
    randomness = c.get_value_input(node, ['Randomness'])

    # Color or Position
    if out_socket.name in ('Color', 'Position'):
        res = 'tex_voronoi({0}, {1}, {2}, {3}, {4}, {5})'.format(co, randomness, m, outp, scale, exp)
    # Distance
    else:
        res = 'tex_voronoi({0}, {1}, {2}, {3}, {4}, {5}).x'.format(co, randomness, m, outp, scale, exp)

    return res


def parse_tex_wave(node: bpy.types.ShaderNodeTexWave, out_socket: bpy.types.NodeSocket, state: ParserState) -> Union[floatstr, vec3str]:
    c.write_procedurals()
    state.curshader.add_function(c_functions.str_tex_wave)
    if c.get_socket(node.inputs, 'Vector').is_linked:
        co = c.get_vector_input(node, ['Vector'])
    else:
        co = 'bposition'
    # TODO: Add Blender 4.0+ values
    scale = c.get_value_input(node, ['Scale'])
    distortion = c.get_value_input(node, ['Distortion'])
    detail = c.get_value_input(node, ['Detail'])
    detail_scale = c.get_value_input(node, ['Detail Scale'])
    phase_offset = c.get_value_input(node, ['Phase Offset'])

    if node.wave_profile == 'SIN':
        wave_profile = 0
    else:
        wave_profile = 1
    if node.wave_type == 'BANDS':
        wave_type = 0
    else:
        wave_type = 1

    # Color
    if out_socket == node.outputs['Color']:
        vname = c.node_name(node.name) + '_wave' + state.get_parser_pass_suffix()
        state.curshader.write('float {0} = tex_wave_f({1} * {2}, {3}, {4}, {5}, {6}, {7}, {8});'.format(vname, co, scale, wave_type, wave_profile, distortion, detail, detail_scale, phase_offset))
        res = f'float3({vname}, {vname}, {vname})'
    # Fac
    else:
        res = 'tex_wave_f({0} * {1}, {2}, {3}, {4}, {5}, {6}, {7})'.format(co, scale, wave_type, wave_profile, distortion, detail, detail_scale, phase_offset)

    return res
