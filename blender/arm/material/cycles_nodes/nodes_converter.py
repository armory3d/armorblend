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


def parse_maprange(node: bpy.types.ShaderNodeMapRange, out_socket: bpy.types.NodeSocket, state: ParserState) -> floatstr:
    interp = node.interpolation_type

    value: str = c.parse_value_input(node.inputs[0]) if node.inputs[0].is_linked else c.to_vec1(node.inputs[0].default_value)
    fromMin = c.parse_value_input(node.inputs[1])
    fromMax = c.parse_value_input(node.inputs[2])
    toMin = c.parse_value_input(node.inputs[3])
    toMax = c.parse_value_input(node.inputs[4])

    if interp == "LINEAR":
        state.curshader.add_function(c_functions.str_map_range_linear)
        out = f'map_range_linear({value}, {fromMin}, {fromMax}, {toMin}, {toMax})'

    elif interp == "STEPPED":
        steps = c.parse_value_input(node.inputs[5])
        state.curshader.add_function(c_functions.str_map_range_stepped)
        out = f'map_range_stepped({value}, {fromMin}, {fromMax}, {toMin}, {toMax}, {steps})'

    elif interp == "SMOOTHSTEP":
        state.curshader.add_function(c_functions.str_map_range_smoothstep)
        out = f'map_range_smoothstep({value}, {fromMin}, {fromMax}, {toMin}, {toMax})'

    elif interp == "SMOOTHERSTEP":
        state.curshader.add_function(c_functions.str_map_range_smootherstep)
        out = f'map_range_smootherstep({value}, {fromMin}, {fromMax}, {toMin}, {toMax})'

    else:
        log.warn(f'Interpolation mode {interp} not supported for Map Range node')
        return '0.0'

    if node.clamp:
        out = f'clamp({out}, {toMin}, {toMax})'

    return out


def parse_blackbody(node: bpy.types.ShaderNodeBlackbody, out_socket: bpy.types.NodeSocket, state: ParserState) -> vec3str:
    t = c.parse_value_input(node.inputs[0])
    state.curshader.add_function(c_functions.str_blackbody)
    return f'blackbody({t})'


def parse_clamp(node: bpy.types.ShaderNodeClamp, out_socket: bpy.types.NodeSocket, state: ParserState) -> floatstr:
    value = c.parse_value_input(node.inputs['Value'])
    minVal = c.parse_value_input(node.inputs['Min'])
    maxVal = c.parse_value_input(node.inputs['Max'])

    if node.clamp_type == 'MINMAX':
        return f'clamp({value}, {minVal}, {maxVal})'

    elif node.clamp_type == 'RANGE':
        vname = c.node_name(node.name) + '_clamp' + state.get_parser_pass_suffix()
        state.curshader.write(f'float {vname} = clamp({value}, {minVal}, {maxVal});')
        state.curshader.write(f'if ({minVal} >= {maxVal}) {{ {vname} = clamp({value}, {maxVal}, {minVal}); }}')
        return vname

    else:
        log.warn(f'Clamp node: unsupported clamp type {node.clamp_type}.')
        return value


def parse_valtorgb(node: bpy.types.ShaderNodeValToRGB, out_socket: bpy.types.NodeSocket, state: ParserState) -> Union[floatstr, vec3str]:
    if out_socket == node.outputs[1]:
        return '1.0'

    input_fac: bpy.types.NodeSocket = node.inputs[0]
    fac: str = c.parse_value_input(input_fac) if input_fac.is_linked else c.to_vec1(input_fac.default_value)
    interp = node.color_ramp.interpolation
    elems = node.color_ramp.elements

    if len(elems) == 0:
        return 'float3(0.0, 0.0, 0.0)'
    if len(elems) == 1:
        return c.to_vec3(elems[0].color)

    suffix = state.get_parser_pass_suffix()
    base = c.node_name(node.name)
    cols_var = base + '_cols' + suffix
    arr_len = len(elems) + 1

    state.curshader.write(f'float3 {cols_var}[{arr_len}];')
    for i, elem in enumerate(elems):
        state.curshader.write(f'{cols_var}[{i}] = float3({kong_float(elem.color[0])}, {kong_float(elem.color[1])}, {kong_float(elem.color[2])});')
    last_el = elems[len(elems) - 1]
    state.curshader.write(f'{cols_var}[{len(elems)}] = float3({kong_float(last_el.color[0])}, {kong_float(last_el.color[1])}, {kong_float(last_el.color[2])});')

    fac_var = base + '_fac' + suffix
    state.curshader.write(f'float {fac_var} = {fac};')

    index_var = base + '_i' + suffix
    state.curshader.write(f'int {index_var} = 0;')
    for i in range(1, len(elems)):
        state.curshader.write(f'if ({fac_var} > {kong_float(elems[i].position)}) {{ {index_var} += 1; }}')

    if interp == 'CONSTANT':
        return f'{cols_var}[{index_var}]'

    facs_var = base + '_facs' + suffix
    state.curshader.write(f'float {facs_var}[{arr_len}];')
    for i, elem in enumerate(elems):
        state.curshader.write(f'{facs_var}[{i}] = {kong_float(elem.position)};')
    state.curshader.write(f'{facs_var}[{len(elems)}] = 1.0;')

    prev_stop_fac = f'{facs_var}[{index_var}]'
    next_stop_fac = f'{facs_var}[{index_var} + 1]'
    prev_stop_col = f'{cols_var}[{index_var}]'
    next_stop_col = f'{cols_var}[{index_var} + 1]'
    rel_pos = f'clamp(({fac_var} - {prev_stop_fac}) / max({next_stop_fac} - {prev_stop_fac}, 0.00001), 0.0, 1.0)'
    return f'lerp({prev_stop_col}, {next_stop_col}, {rel_pos})'


def parse_combine_color(node: bpy.types.ShaderNodeCombineColor, out_socket: bpy.types.NodeSocket, state: ParserState) -> floatstr:
    if node.mode == 'RGB':
        return parse_combrgb(node, out_socket, state)
    elif node.mode == 'HSV':
        return parse_combhsv(node, out_socket, state)
    elif node.mode == 'HSL':
        log.warn('Combine Color node: HSL mode is not supported, using default value')
        return c.to_vec3((0.0, 0.0, 0.0))


def parse_combhsv(node: bpy.types.ShaderNodeCombineColor, out_socket: bpy.types.NodeSocket, state: ParserState) -> vec3str:
    state.curshader.add_function(c_functions.str_hue_sat)
    h = c.parse_value_input(node.inputs[0])
    s = c.parse_value_input(node.inputs[1])
    v = c.parse_value_input(node.inputs[2])
    return f'hsv_to_rgb(float3({h}, {s}, {v}))'


def parse_combrgb(node: bpy.types.ShaderNodeCombineColor, out_socket: bpy.types.NodeSocket, state: ParserState) -> vec3str:
    r = c.parse_value_input(node.inputs[0])
    g = c.parse_value_input(node.inputs[1])
    b = c.parse_value_input(node.inputs[2])
    return f'float3({r}, {g}, {b})'


def parse_combxyz(node: bpy.types.ShaderNodeCombineXYZ, out_socket: bpy.types.NodeSocket, state: ParserState) -> vec3str:
    x = c.parse_value_input(node.inputs[0])
    y = c.parse_value_input(node.inputs[1])
    z = c.parse_value_input(node.inputs[2])
    return f'float3({x}, {y}, {z})'


def parse_wavelength(node: bpy.types.ShaderNodeWavelength, out_socket: bpy.types.NodeSocket, state: ParserState) -> vec3str:
    state.curshader.add_function(c_functions.str_wavelength_to_rgb)
    wl = c.parse_value_input(node.inputs[0])
    return f'wavelength_to_rgb(({wl} - 450.0) / 150.0)'


def parse_vectormath(node: bpy.types.ShaderNodeVectorMath, out_socket: bpy.types.NodeSocket, state: ParserState) -> Union[floatstr, vec3str]:
    op = node.operation

    vec1 = c.parse_vector_input(node.inputs[0])
    vec2 = c.parse_vector_input(node.inputs[1])

    if out_socket.type == 'VECTOR':
        if op == 'ADD':
            return f'({vec1} + {vec2})'
        elif op == 'SUBTRACT':
            return f'({vec1} - {vec2})'
        elif op == 'MULTIPLY':
            return f'({vec1} * {vec2})'
        elif op == 'DIVIDE':
            state.curshader.add_function(c_functions.str_safe_divide)
            return f'safe_divide({vec1}, {vec2})'

        elif op == 'NORMALIZE':
            return f'normalize({vec1})'
        elif op == 'SCALE':
            scale = c.parse_value_input(node.inputs[3])
            return f'({vec1} * {scale})'

        elif op == 'REFLECT':
            return f'reflect({vec1}, normalize({vec2}))'
        elif op == 'PROJECT':
            state.curshader.add_function(c_functions.str_project)
            return f'project({vec1}, {vec2})'
        elif op == 'CROSS_PRODUCT':
            return f'cross({vec1}, {vec2})'

        elif op == 'SINE':
            return f'sin({vec1})'
        elif op == 'COSINE':
            return f'cos({vec1})'
        elif op == 'TANGENT':
            return f'tan({vec1})'

        elif op == 'MODULO':
            state.curshader.add_function(c_functions.str_fmod)
            return f'fmod_glsl3({vec1}, {vec2})'
        elif op == 'FRACTION':
            return f'frac({vec1})'

        elif op == 'SNAP':
            state.curshader.add_function(c_functions.str_safe_divide)
            return f'(floor(safe_divide({vec1}, {vec2})) * {vec2})'
        elif op == 'WRAP':
            vec3 = c.parse_vector_input(node.inputs[2])
            state.curshader.add_function(c_functions.str_wrap)
            return f'wrap({vec1}, {vec2}, {vec3})'
        elif op == 'CEIL':
            return f'ceil({vec1})'
        elif op == 'FLOOR':
            return f'floor({vec1})'
        elif op == 'MAXIMUM':
            return f'max({vec1}, {vec2})'
        elif op == 'MINIMUM':
            return f'min({vec1}, {vec2})'
        elif op == 'ABSOLUTE':
            return f'abs({vec1})'

        log.warn(f'Vectormath node: unsupported operation {node.operation}.')
        return vec1

    # Float output
    if op == 'DOT_PRODUCT':
        return f'dot({vec1}, {vec2})'
    elif op == 'DISTANCE':
        return f'distance({vec1}, {vec2})'
    elif op == 'LENGTH':
        return f'length({vec1})'

    log.warn(f'Vectormath node: unsupported operation {node.operation}.')
    return '0.0'


def parse_math(node: bpy.types.ShaderNodeMath, out_socket: bpy.types.NodeSocket, state: ParserState) -> floatstr:
    val1 = c.parse_value_input(node.inputs[0])
    val2 = c.parse_value_input(node.inputs[1])
    op = node.operation
    vname = c.node_name(node.name) + '_math' + state.get_parser_pass_suffix()

    if op == 'ADD':
        out_val = f'({val1} + {val2})'
    elif op == 'SUBTRACT':
        out_val = f'({val1} - {val2})'
    elif op == 'MULTIPLY':
        out_val = f'({val1} * {val2})'
    elif op == 'DIVIDE':
        out_val = f'({val1} / {val2})'
    elif op == 'MULTIPLY_ADD':
        val3 = c.parse_value_input(node.inputs[2])
        out_val = f'({val1} * {val2} + {val3})'
    elif op == 'POWER':
        out_val = f'pow({val1}, {val2})'
    elif op == 'LOGARITHM':
        out_val = f'log({val1})'
    elif op == 'SQRT':
        out_val = f'sqrt({val1})'
    elif op == 'INVERSE_SQRT':
        out_val = f'rsqrt({val1})'
    elif op == 'ABSOLUTE':
        out_val = f'abs({val1})'
    elif op == 'EXPONENT':
        out_val = f'exp({val1})'
    elif op == 'MINIMUM':
        out_val = f'min({val1}, {val2})'
    elif op == 'MAXIMUM':
        out_val = f'max({val1}, {val2})'
    elif op == 'LESS_THAN':
        out_val = f'float({val1} < {val2})'
    elif op == 'GREATER_THAN':
        out_val = f'float({val1} > {val2})'
    elif op == 'SIGN':
        out_val = f'sign({val1})'
    elif op == 'COMPARE':
        val3 = c.parse_value_input(node.inputs[2])
        state.curshader.write(f'float {vname} = 0.0;')
        state.curshader.write(f'if (abs({val1} - {val2}) <= max({val3}, 0.00001)) {{ {vname} = 1.0; }}')
        out_val = vname
    elif op == 'SMOOTH_MIN':
        val3 = c.parse_value_input(node.inputs[2])
        state.curshader.write(f'float {vname} = min({val1}, {val2});')
        state.curshader.write(f'if ({val3} != 0.0) {{ float {vname}_h = max({val3} - abs({val1} - {val2}), 0.0) / {val3}; {vname} = min({val1}, {val2}) - {vname}_h * {vname}_h * {vname}_h * {val3} * (1.0 / 6.0); }}')
        out_val = vname
    elif op == 'SMOOTH_MAX':
        val3 = c.parse_value_input(node.inputs[2])
        state.curshader.write(f'float {vname} = -min(-({val1}), -({val2}));')
        state.curshader.write(f'if ({val3} != 0.0) {{ float {vname}_h = max({val3} - abs(-({val1}) - (-({val2}))), 0.0) / {val3}; {vname} = -(min(-({val1}), -({val2})) - {vname}_h * {vname}_h * {vname}_h * {val3} * (1.0 / 6.0)); }}')
        out_val = vname
    elif op == 'ROUND':
        out_val = f'floor({val1} + 0.5)'
    elif op == 'FLOOR':
        out_val = f'floor({val1})'
    elif op == 'CEIL':
        out_val = f'ceil({val1})'
    elif op == 'TRUNC':
        out_val = f'trunc({val1})'
    elif op == 'FRACT':
        out_val = f'frac({val1})'
    elif op == 'MODULO':
        state.curshader.add_function(c_functions.str_fmod)
        out_val = f'fmod_glsl({val1}, {val2})'
    elif op == 'WRAP':
        val3 = c.parse_value_input(node.inputs[2])
        state.curshader.add_function(c_functions.str_wrap)
        out_val = f'wrap_f({val1}, {val2}, {val3})'
    elif op == 'SNAP':
        state.curshader.write(f'float {vname} = 0.0;')
        state.curshader.write(f'if ({val2} != 0.0) {{ {vname} = floor({val1} / {val2}) * {val2}; }}')
        out_val = vname
    elif op == 'PINGPONG':
        state.curshader.write(f'float {vname} = 0.0;')
        state.curshader.write(f'if ({val2} != 0.0) {{ {vname} = abs(frac(({val1} - {val2}) / ({val2} * 2.0)) * {val2} * 2.0 - {val2}); }}')
        out_val = vname
    elif op == 'SINE':
        out_val = f'sin({val1})'
    elif op == 'COSINE':
        out_val = f'cos({val1})'
    elif op == 'TANGENT':
        out_val = f'tan({val1})'
    elif op == 'ARCSINE':
        out_val = f'asin({val1})'
    elif op == 'ARCCOSINE':
        out_val = f'acos({val1})'
    elif op == 'ARCTANGENT':
        out_val = f'atan({val1})'
    elif op == 'ARCTAN2':
        out_val = f'atan2({val1}, {val2})'
    elif op == 'SINH':
        out_val = f'sinh({val1})'
    elif op == 'COSH':
        out_val = f'cosh({val1})'
    elif op == 'TANH':
        out_val = f'tanh({val1})'
    elif op == 'RADIANS':
        out_val = f'radians({val1})'
    elif op == 'DEGREES':
        out_val = f'degrees({val1})'
    else:
        log.warn(f'Math node: unsupported operation {op}.')
        out_val = '0.0'

    if node.use_clamp:
        return f'clamp({out_val}, 0.0, 1.0)'
    else:
        return out_val


def parse_rgbtobw(node: bpy.types.ShaderNodeRGBToBW, out_socket: bpy.types.NodeSocket, state: ParserState) -> floatstr:
    return c.rgb_to_bw(c.parse_vector_input(node.inputs[0]))


def parse_separate_color(node: bpy.types.ShaderNodeSeparateColor, out_socket: bpy.types.NodeSocket, state: ParserState) -> floatstr:
    if node.mode == 'RGB':
        return parse_seprgb(node, out_socket, state)
    elif node.mode == 'HSV':
        return parse_sephsv(node, out_socket, state)
    elif node.mode == 'HSL':
        log.warn('Separate Color node: HSL mode is not supported, using default value')
        return '0.0'


def parse_sephsv(node: bpy.types.ShaderNodeSeparateColor, out_socket: bpy.types.NodeSocket, state: ParserState) -> floatstr:
    state.curshader.add_function(c_functions.str_hue_sat)

    hsv_var = c.node_name(node.name) + '_hsv' + state.get_parser_pass_suffix()
    if not state.curshader.contains(hsv_var):
        state.curshader.write(f'float3 {hsv_var} = rgb_to_hsv({c.parse_vector_input(node.inputs["Color"])}.rgb);')

    if out_socket == node.outputs[0]:
        return f'{hsv_var}.x'
    elif out_socket == node.outputs[1]:
        return f'{hsv_var}.y'
    elif out_socket == node.outputs[2]:
        return f'{hsv_var}.z'


def parse_seprgb(node: bpy.types.ShaderNodeSeparateColor, out_socket: bpy.types.NodeSocket, state: ParserState) -> floatstr:
    col = c.parse_vector_input(node.inputs[0])
    if out_socket == node.outputs[0]:
        return '{0}.r'.format(col)
    elif out_socket == node.outputs[1]:
        return '{0}.g'.format(col)
    elif out_socket == node.outputs[2]:
        return '{0}.b'.format(col)


def parse_sepxyz(node: bpy.types.ShaderNodeSeparateXYZ, out_socket: bpy.types.NodeSocket, state: ParserState) -> floatstr:
    vec = c.parse_vector_input(node.inputs[0])
    if out_socket == node.outputs[0]:
        return '{0}.x'.format(vec)
    elif out_socket == node.outputs[1]:
        return '{0}.y'.format(vec)
    elif out_socket == node.outputs[2]:
        return '{0}.z'.format(vec)
