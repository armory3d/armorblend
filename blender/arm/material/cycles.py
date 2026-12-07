#
# This module builds upon Cycles nodes work licensed as
# Copyright 2011-2013 Blender Foundation
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
# http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
import os
import shutil
from typing import Any, Dict, Optional, Tuple

import bpy

import arm.log as log
import arm.material.cycles_functions as c_functions
import arm.material.node_meta as node_meta
import arm.material.mat_state as mat_state
from arm.material.parser_state import ParserState, ParserPass
from arm.material.shader import Shader, ShaderContext, floatstr, vec3str, kong_float
import arm.utils

if arm.is_reload(__name__):
    log = arm.reload_module(log)
    c_functions = arm.reload_module(c_functions)
    node_meta = arm.reload_module(node_meta)
    mat_state = arm.reload_module(mat_state)
    arm.material.parser_state = arm.reload_module(arm.material.parser_state)
    from arm.material.parser_state import ParserState, ParserPass
    arm.material.shader = arm.reload_module(arm.material.shader)
    from arm.material.shader import Shader, ShaderContext, floatstr, vec3str, kong_float
    arm.utils = arm.reload_module(arm.utils)
else:
    arm.enable_reload(__name__)


state: Optional[ParserState]


def parse(nodes, con: ShaderContext, vert: Shader, frag: Shader,
          parse_surface=True, parse_opacity=True, basecol_only=False):
    global state

    state = ParserState(mat_state.material.name)

    state.parse_surface = parse_surface
    state.parse_opacity = parse_opacity
    state.basecol_only = basecol_only

    state.con = con

    state.vert = vert
    state.frag = frag

    output_node = node_by_type(nodes, 'OUTPUT_MATERIAL')
    if output_node is not None:
        parse_material_output(output_node)

    # Make sure that individual functions in this module aren't called with an incorrect/old parser state, set it to
    # None so that it will raise exceptions when not set
    state = None


def parse_material_output(node: bpy.types.Node):
    parse_surface = state.parse_surface
    parse_opacity = state.parse_opacity

    mat_state.emission_type = mat_state.EmissionType.NO_EMISSION

    # Surface
    if parse_surface or parse_opacity:
        state.parents = []
        state.parsed = set()
        state.normal_parsed = False
        curshader = state.frag
        state.curshader = curshader

        out_basecol, out_roughness, out_metallic, out_occlusion, out_specular, out_opacity, out_ior, out_emission_col = parse_shader_input(node.inputs[0])
        if parse_surface:
            curshader.write(f'basecol = {out_basecol};')
            curshader.write(f'roughness = {out_roughness};')
            curshader.write(f'metallic = {out_metallic};')
            curshader.write(f'occlusion = {out_occlusion};')
            curshader.write(f'specular = {out_specular};')
            curshader.write(f'emissionCol = {out_emission_col};')

        if parse_opacity:
            curshader.write('opacity = {0};'.format(out_opacity))
            curshader.write('ior = {0};'.format(out_ior))


def parse_group(node, socket): # Entering group
    index = socket_index(node, socket)
    output_node = node_by_type(node.node_tree.nodes, 'GROUP_OUTPUT')
    if output_node is None:
        return
    inp = output_node.inputs[index]
    state.parents.append(node)
    out_group = parse_input(inp)
    state.parents.pop()
    return out_group


def parse_group_input(node: bpy.types.Node, socket: bpy.types.NodeSocket):
    index = socket_index(node, socket)
    parent = state.parents.pop() # Leaving group
    inp = parent.inputs[index]
    res = parse_input(inp)
    state.parents.append(parent) # Return to group
    return res


def parse_input(inp: bpy.types.NodeSocket):
    if inp.type == 'SHADER':
        return parse_shader_input(inp)
    elif inp.type in ('RGB', 'RGBA', 'VECTOR'):
        return parse_vector_input(inp)
    elif inp.type == 'VALUE':
        return parse_value_input(inp)


def parse_shader_input(inp: bpy.types.NodeSocket) -> Tuple[str, ...]:
    # Follow input
    if inp.is_linked:
        link = inp.links[0]
        if link.from_node.type == 'REROUTE':
            return parse_shader_input(link.from_node.inputs[0])

        if link.from_socket.type != 'SHADER':
            log.warn(f'Node tree "{tree_name()}": socket "{link.from_socket.name}" of node "{link.from_node.name}" cannot be connected to a shader socket')
            state.reset_outs()
            return state.get_outs()

        return parse_shader(link.from_node, link.from_socket)

    else:
        # Return default shader values
        state.reset_outs()
        return state.get_outs()


def parse_shader(node: bpy.types.Node, socket: bpy.types.NodeSocket) -> Tuple[str, ...]:
    supported_node_types = (
        'MIX_SHADER',
        'ADD_SHADER',
        'BSDF_PRINCIPLED',
        'BSDF_DIFFUSE',
        'BSDF_GLOSSY',
        'BSDF_SHEEN',
        'AMBIENT_OCCLUSION',
        'EMISSION',
        'BSDF_GLASS',
        'HOLDOUT',
        'SUBSURFACE_SCATTERING',
        'BSDF_TRANSLUCENT',
        'BSDF_TRANSPARENT',
    )

    state.reset_outs()

    if node.type in supported_node_types:
        node_meta.get_node_meta(node).parse_func(node, socket, state)

    elif node.type == 'GROUP':
        return parse_group(node, socket)

    elif node.type == 'GROUP_INPUT':
        return parse_group_input(node, socket)

    else:
        log.warn(f'Node tree "{tree_name()}": material node type {node.type} not supported')

    return state.get_outs()


def get_socket(sockets: bpy.types.bpy_prop_collection, name: str) -> Optional[bpy.types.NodeSocket]:
    """Returns the socket with the given name, or None. Unlike sockets[name]
    this also finds sockets that are unavailable in the node's current mode
    (e.g. the 'Rotation' input of a Vector Rotate node in Axis Angle mode).
    """
    socket = sockets.get(name)
    if socket is None:
        socket = next((s for s in sockets if s.name == name), None)
    return socket


def get_vector_input(node: bpy.types.Node, socket_names: Tuple[str, ...]) -> vec3str:
    for name in socket_names:
        inp = get_socket(node.inputs, name)
        if inp is not None:
            try:
                return parse_vector_input(inp)
            except Exception:
                log.warn(f'Failed to parse input "{name}" on node "{node.name}"')
        else:
            # FIXME: Fallback to default value if the node isn't found
            log.warn(f'Input "{name}" not found on node "{node.name}", returning default None')
            return None


def parse_vector_input(inp: bpy.types.NodeSocket) -> vec3str:
    """Return the parsed result of the given input socket."""
    # Follow input
    if inp.is_linked:
        link = inp.links[0]
        if link.from_node.type == 'REROUTE':
            return parse_vector_input(link.from_node.inputs[0])
        res_var = write_result(link)
        st = link.from_socket.type
        if st in ('RGB', 'RGBA', 'VECTOR'):
            return res_var
        elif st in ('VALUE', 'INT'):
            return f'float3({res_var}, {res_var}, {res_var})'
        else:
            log.warn(f'Node tree "{tree_name()}": socket "{link.from_socket.name}" of node "{link.from_node.name}" cannot be connected to a vector-like socket')
            return to_vec3([0.0, 0.0, 0.0])

    # Unlinked reroute
    elif inp.type == 'VALUE':
        return to_vec3([0.0, 0.0, 0.0])

    # Use direct socket value
    else:
        return to_vec3(inp.default_value)


def parse_vector(node: bpy.types.Node, socket: bpy.types.NodeSocket) -> str:
    """Parses the vector/color output value from the given node and socket."""
    supported_node_types = (
        'ATTRIBUTE',

        # RGB outputs
        'RGB',
        'TEX_BRICK',
        'TEX_CHECKER',
        'TEX_ENVIRONMENT',
        'TEX_GRADIENT',
        'TEX_IMAGE',
        'TEX_MAGIC',
        'TEX_NOISE',
        'TEX_SKY',
        'TEX_VORONOI',
        'TEX_WAVE',
        'VERTEX_COLOR',
        'BRIGHTCONTRAST',
        'GAMMA',
        'HUE_SAT',
        'INVERT',
        'MIX',
        'BLACKBODY',
        'VALTORGB',
        'CURVE_VEC',
        'CURVE_RGB',
        'COMBINE_COLOR',
        'WAVELENGTH',

        # Vector outputs
        'CAMERA',
        'NEW_GEOMETRY',
        'HAIR_INFO',
        'OBJECT_INFO',
        'PARTICLE_INFO',
        'TANGENT',
        'TEX_COORD',
        'UVMAP',
        'BUMP',
        'MAPPING',
        'NORMAL',
        'NORMAL_MAP',
        'VECT_TRANSFORM',
        'COMBXYZ',
        'VECT_MATH',
        'DISPLACEMENT',
        'VECTOR_ROTATE',
    )

    if node.type in supported_node_types:
        return node_meta.get_node_meta(node).parse_func(node, socket, state)

    elif node.type == 'GROUP':
        return parse_group(node, socket)

    elif node.type == 'GROUP_INPUT':
        return parse_group_input(node, socket)

    log.warn(f'Node tree "{tree_name()}": material node type {node.type} not supported')
    return "float3(0.0, 0.0, 0.0)"


def parse_normal_map_color_input(inp, strength_input=None):
    frag = state.frag

    if state.basecol_only or not inp.is_linked or state.normal_parsed:
        return

    state.normal_parsed = True
    frag.write_normal += 1
    frag.write('float3 texn = ({0}) * 2.0 - 1.0;'.format(parse_vector_input(inp)))
    frag.write('texn.y = -texn.y;')
    if strength_input is not None:
        strength = parse_value_input(strength_input)
        if strength != '1.0':
            frag.write('texn.xy = texn.xy * {0};'.format(strength))
    frag.add_function(c_functions.str_cotangent_frame)
    state.con.add_elem('tex', 'short2norm')
    frag.write('float3x3 TBN = cotangent_frame(n, -vVec, texCoord);')
    frag.write('n = normalize(TBN * normalize(texn));')
    frag.write_normal -= 1


def get_value_input(node: bpy.types.Node, socket_names: Tuple[str, ...]) -> floatstr:
    for name in socket_names:
        inp = get_socket(node.inputs, name)
        if inp is not None:
            try:
                return parse_value_input(inp)
            except Exception:
                log.warn(f'Failed to parse input "{name}" on node "{node.name}"')
        else:
            # FIXME: Fallback to default value if the node isn't found
            log.warn(f'Input "{name}" not found on node "{node.name}", returning default 1.0')
            return '1.0'


def parse_value_input(inp: bpy.types.NodeSocket) -> floatstr:
    # Follow input
    if inp.is_linked:
        link = inp.links[0]

        if link.from_node.type == 'REROUTE':
            return parse_value_input(link.from_node.inputs[0])

        res_var = write_result(link)
        socket_type = link.from_socket.type
        if socket_type in ('RGB', 'RGBA', 'VECTOR'):
            # RGB to BW
            return rgb_to_bw(res_var)
        elif socket_type in ('VALUE', 'INT'):
            return res_var
        else:
            log.warn(f'Node tree "{tree_name()}": socket "{link.from_socket.name}" of node "{link.from_node.name}" cannot be connected to a scalar value socket')
            return '0.0'

    # Use value from socket
    else:
        return to_vec1(inp.default_value)


def parse_value(node, socket):
    supported_node_types = (
        'ATTRIBUTE',
        'CAMERA',
        'FRESNEL',
        'NEW_GEOMETRY',
        'HAIR_INFO',
        'LAYER_WEIGHT',
        'LIGHT_PATH',
        'OBJECT_INFO',
        'PARTICLE_INFO',
        'VALUE',
        'WIREFRAME',
        'TEX_BRICK',
        'TEX_CHECKER',
        'TEX_GRADIENT',
        'TEX_IMAGE',
        'TEX_MAGIC',
        'TEX_NOISE',
        'TEX_VORONOI',
        'TEX_WAVE',
        'LIGHT_FALLOFF',
        'NORMAL',
        'CLAMP',
        'VALTORGB',
        'MATH',
        'MIX',
        'RGBTOBW',
        'SEPARATE_COLOR',
        'SEPXYZ',
        'VECT_MATH',
        'MAP_RANGE',
    )

    if node.type in supported_node_types:
        return node_meta.get_node_meta(node).parse_func(node, socket, state)

    elif node.type == 'GROUP':
        return parse_group(node, socket)

    elif node.type == 'GROUP_INPUT':
        return parse_group_input(node, socket)

    log.warn(f'Node tree "{tree_name()}": material node type {node.type} not supported')
    return '0.0'


def vector_curve(name, fac, points):
    curshader = state.curshader

    if len(points) == 0:
        return '0.0'
    if len(points) == 1:
        return kong_float(points[0].location[1])

    # Write Ys array
    ys_var = name + '_ys' + state.get_parser_pass_suffix()
    curshader.write('float {0}[{1}];'.format(ys_var, len(points)))
    for i in range(0, len(points)):
        curshader.write('{0}[{1}] = {2};'.format(ys_var, i, kong_float(points[i].location[1])))
    # Get index
    fac_var = name + '_fac' + state.get_parser_pass_suffix()
    curshader.write('float {0} = {1};'.format(fac_var, fac))
    index_var = name + '_i' + state.get_parser_pass_suffix()
    curshader.write('int {0} = 0;'.format(index_var))
    for i in range(1, len(points) - 1):
        curshader.write('if ({0} > {1}) {{ {2} += 1; }}'.format(fac_var, kong_float(points[i].location[0]), index_var))
    # Write Xs array
    facs_var = name + '_xs' + state.get_parser_pass_suffix()
    curshader.write('float {0}[{1}];'.format(facs_var, len(points)))
    for i in range(0, len(points)):
        curshader.write('{0}[{1}] = {2};'.format(facs_var, i, kong_float(points[i].location[0])))
    # Map vector
    return 'lerp({0}[{1}], {0}[{1} + 1], clamp(({2} - {3}[{1}]) / max({3}[{1} + 1] - {3}[{1}], 0.00001), 0.0, 1.0))'.format(ys_var, index_var, fac_var, facs_var)

def write_normal(inp):
    if inp.is_linked and inp.links[0].from_node.type != 'GROUP_INPUT':
        normal_res = parse_vector_input(inp)
        if normal_res != None:
            state.curshader.write('n = {0};'.format(normal_res))


def is_parsed(node_store_name: str):
    return node_store_name in state.parsed


def res_var_name(node: bpy.types.Node, socket: bpy.types.NodeSocket) -> str:
    """Return the name of the variable that stores the parsed result
    from the given node and socket."""
    name = node_name(node.name) + '_' + safesrc(socket.name) + '_res'
    if '__' in name:  # Consecutive _ are reserved
        name = name.replace('_', '_x')
    return name


def write_result(link: bpy.types.NodeLink) -> Optional[str]:
    """Write the parsed result of the given node link to the shader."""
    res_var = res_var_name(link.from_node, link.from_socket)

    need_dxdy_offset = node_need_reevaluation_for_screenspace_derivative(link.from_node)
    if need_dxdy_offset:
        res_var += state.get_parser_pass_suffix()

    # Unparsed node
    if not is_parsed(res_var):
        state.parsed.add(res_var)
        st = link.from_socket.type

        if st in ('RGB', 'RGBA', 'VECTOR'):
            res = parse_vector(link.from_node, link.from_socket)
            if res is None:
                log.error(f'{link.from_node.name} returned `None` while parsing!')
                return None
            state.curshader.write(f'float3 {res_var} = {res};')

        elif st == 'VALUE':
            res = parse_value(link.from_node, link.from_socket)
            if res is None:
                log.error(f'{link.from_node.name} returned `None` while parsing!')
                return None
            if link.from_node.type == "VALUE":
                state.curshader.add_const('float', res_var, res)
            else:
                state.curshader.write(f'float {res_var} = {res};')

        if state.dxdy_varying_input_value:
            state.curshader.write(f'{res_var} = {apply_screenspace_derivative_offset_if_required(res_var)};')
            state.dxdy_varying_input_value = False

    # Normal map already parsed, return
    elif link.from_node.type == 'NORMAL_MAP':
        return None

    return res_var


def write_procedurals():
    if state.curshader not in state.procedurals_written:
        state.curshader.add_function(c_functions.str_tex_proc)
        state.procedurals_written.add(state.curshader)


def store_var_name(node: bpy.types.Node) -> str:
    name = node_name(node.name)
    if name[-1] == "_":
        return name + '_x_store'  # Prevent consecutive __
    return name + '_store'


def texture_store(node, tex, tex_name, to_linear=False, unpremultiply=False):
    curshader = state.curshader

    tex_store = store_var_name(node)

    if node_need_reevaluation_for_screenspace_derivative(node):
        tex_store += state.get_parser_pass_suffix()

    if is_parsed(tex_store):
        return tex_store
    state.parsed.add(tex_store)

    mat_bind_texture(tex)
    state.con.add_elem('tex', 'short2norm')
    curshader.add_uniform('tex2d {0}'.format(tex_name))
    triplanar = node.projection == 'BOX'
    if node.inputs[0].is_linked:
        uv_name = parse_vector_input(node.inputs[0])
        if triplanar:
            uv_name = 'float3({0}.x, 1.0 - {0}.y, {0}.z)'.format(uv_name)
        else:
            uv_name = 'float2({0}.x, 1.0 - {0}.y)'.format(uv_name)
    else:
        uv_name = 'float3(texCoord.xy, 0.0)' if triplanar else 'texCoord'
    if triplanar:
        nor = 'normalize(wnormal)' if state.normal_parsed else 'n'
        blend_var = tex_store + '_blend'
        uv_var = tex_store + '_uv'
        curshader.write(f'float3 {uv_var} = {uv_name};')
        curshader.write(f'float3 {blend_var} = abs({nor});')
        curshader.write(f'{blend_var} = normalize(max({blend_var}, float3(0.00001, 0.00001, 0.00001)));')
        curshader.write(f'{blend_var} /= ({blend_var}.x + {blend_var}.y + {blend_var}.z);')
        curshader.write(
            f'float4 {tex_store} = float4('
            f'sample({tex_name}, sampler_linear, {uv_var}.yz).rgb * {blend_var}.x + '
            f'sample({tex_name}, sampler_linear, {uv_var}.xz).rgb * {blend_var}.y + '
            f'sample({tex_name}, sampler_linear, {uv_var}.xy).rgb * {blend_var}.z, 1.0);'
        )
    else:
        curshader.write('float4 {0} = sample({1}, sampler_linear, {2}.xy);'.format(tex_store, tex_name, uv_name))

    if unpremultiply:
        curshader.write('if ({0}.a > 0.0) {{ {0}.rgb = {0}.rgb / {0}.a; }}'.format(tex_store))

    if to_linear:
        curshader.write('{0}.rgb = pow({0}.rgb, float3(2.2, 2.2, 2.2));'.format(tex_store))

    return tex_store


def apply_screenspace_derivative_offset_if_required(coords: str) -> str:
    """Apply screen-space derivative offsets to the given coordinates,
    if required by the current ParserPass.
    """
    # Derivative functions are only available in fragment shaders
    if state.curshader.shader_type == 'frag':
        if state.current_pass == ParserPass.DX_SCREEN_SPACE:
            coords = f'({coords}) + {dfdx_fine(coords)}'
        elif state.current_pass == ParserPass.DY_SCREEN_SPACE:
            coords = f'({coords}) + {dfdy_fine(coords)}'

    return '(' + coords + ')'


def _input_get_connected_node(input_socket: bpy.types.NodeSocket) -> Optional[bpy.types.Node]:
    if not input_socket.is_linked or len(input_socket.links) == 0:
        return None
    from_node = input_socket.links[0].from_node
    if from_node.type == 'REROUTE':
        return _input_get_connected_node(from_node.inputs[0])
    return from_node


def node_need_reevaluation_for_screenspace_derivative(node: bpy.types.Node) -> bool:
    if state.current_pass not in (ParserPass.DX_SCREEN_SPACE, ParserPass.DY_SCREEN_SPACE):
        return False

    should_compute_offset = node_meta.get_node_meta(node).compute_dxdy_variants

    if should_compute_offset == node_meta.ComputeDXDYVariant.ALWAYS:
        return True
    elif should_compute_offset == node_meta.ComputeDXDYVariant.NEVER:
        return False

    # ComputeDXDYVariant.DYNAMIC
    for inp in node.inputs:
        c_node = _input_get_connected_node(inp)
        if c_node is None:
            continue

        if node_need_reevaluation_for_screenspace_derivative(c_node):
            return True

    return False


def dfdx_fine(val: str) -> str:
    return f'ddx({val})'


def dfdy_fine(val: str) -> str:
    return f'ddy({val})'


def to_vec1(v):
    return kong_float(v)


def to_vec3(v):
    return f'float3({kong_float(v[0])}, {kong_float(v[1])}, {kong_float(v[2])})'


def cast_value(val: str, from_type: str, to_type: str) -> str:
    """Casts a value that is already parsed in a Kong string to another
    value in a string.
    """
    type_aliases = {'vec2': 'float2', 'vec3': 'float3', 'vec4': 'float4'}
    from_type = type_aliases.get(from_type, from_type)
    to_type = type_aliases.get(to_type, to_type)

    if from_type == to_type:
        return val

    if from_type in ('int', 'float'):
        if to_type in ('int', 'float'):
            return val
        elif to_type == 'float2':
            return f'float2({val}, {val})'
        elif to_type == 'float3':
            return f'float3({val}, {val}, {val})'
        elif to_type == 'float4':
            return f'float4({val}, {val}, {val}, {val})'

    elif from_type == 'float3':
        if to_type == 'float':
            return rgb_to_bw(val)
        elif to_type == 'float4':
            return f'float4({val}, 1.0)'

    elif from_type == 'float4':
        if to_type == 'float':
            return rgb_to_bw(val)
        elif to_type == 'float3':
            return f'{val}.xyz'

    raise TypeError("Invalid type cast in shader!")


def rgb_to_bw(res_var: vec3str) -> floatstr:
    # Blender uses the default OpenColorIO luma coefficients which
    # originally come from the Rec. 709 standard (see ITU-R BT.709-6 Item 3.3)
    return f'dot({res_var}, float3(0.2126, 0.7152, 0.0722))'


def node_by_type(nodes, ntype: str) -> bpy.types.Node:
    for n in nodes:
        if n.type == ntype:
            return n

def socket_index(node: bpy.types.Node, socket: bpy.types.NodeSocket) -> int:
    for i in range(0, len(node.outputs)):
        if node.outputs[i] == socket:
            return i


def node_name(s: str) -> str:
    """Return a unique and safe name for a node for shader code usage."""
    for p in state.parents:
        s = p.name + '_' + s
    if state.curshader.write_textures > 0:
        s += '_texread'
    s = safesrc(s)
    if '__' in s:  # Consecutive _ are reserved
        s = s.replace('_', '_x')
    return s

##


def make_texture(
        image: bpy.types.Image, tex_name: str, matname: str,
        extension: str,
) -> Optional[Dict[str, Any]]:
    """Creates a texture binding entry for the scene's export data
    ('bind_textures') for a given texture image.
    """
    tex = {'name': tex_name}

    if image is None:
        return None

    if matname is None:
        matname = mat_state.material.name

    unpack_path = os.path.join(arm.utils.get_fp_build(), 'player', 'textures')

    # Get filepath
    filepath = image.filepath
    if filepath == '':
        if image.packed_file is not None:
            filepath = './' + image.name
            has_ext = filepath.endswith(('.jpg', '.png', '.hdr'))
            if not has_ext:
                # Raw bytes, write converted .jpg to player/textures
                filepath += '.raw'

        elif image.source == "GENERATED":
            os.makedirs(unpack_path, exist_ok=True)
            filepath = os.path.join(unpack_path, image.name + ".jpg")
            arm.utils.convert_image(image, filepath, "JPEG")

        else:
            log.warn(matname + '/' + image.name + ' - invalid file path')
            return None
    else:
        filepath = arm.utils.to_absolute_path(filepath, image.library)

    # Reference image name
    texpath = arm.utils.asset_path(filepath)
    texfile = arm.utils.extract_filename(filepath)
    tex['file'] = arm.utils.safestr(texfile)
    s = tex['file'].rsplit('.', 1)

    if len(s) == 1:
        log.warn(matname + '/' + image.name + ' - file extension required for image name')
        return None

    ext = s[1].lower()
    do_convert = ext not in ('jpg', 'png', 'hdr', 'mp4') # Convert image
    if do_convert:
        new_ext = 'png' if (ext in ('tga', 'dds')) else 'jpg'
        tex['file'] = tex['file'].rsplit('.', 1)[0] + '.' + new_ext

    resolved_path = os.path.normpath(texpath)
    if image.packed_file is not None or not is_ascii(texfile):
        # Extract packed data / copy non-ascii texture
        os.makedirs(unpack_path, exist_ok=True)
        unpack_filepath = os.path.join(unpack_path, tex['file'])

        if do_convert:
            if not os.path.isfile(unpack_filepath):
                fmt = 'PNG' if new_ext == 'png' else 'JPEG'
                arm.utils.convert_image(image, unpack_filepath, file_format=fmt)
        else:
            # Write bytes if size is different or file does not exist yet
            if image.packed_file is not None:
                if not os.path.isfile(unpack_filepath) or os.path.getsize(unpack_filepath) != image.packed_file.size:
                    with open(unpack_filepath, 'wb') as f:
                        f.write(image.packed_file.data)
            # Copy non-ascii texture
            else:
                if not os.path.isfile(unpack_filepath) or os.path.getsize(unpack_filepath) != os.path.getsize(texpath):
                    shutil.copy(texpath, unpack_filepath)
        resolved_path = unpack_filepath

    else:
        if not os.path.isfile(texpath):
            log.warn('Material ' + matname + '/' + image.name + ' - file not found(' + filepath + ')')
            return None

        if do_convert:
            os.makedirs(unpack_path, exist_ok=True)
            converted_path = os.path.join(unpack_path, tex['file'])
            if not os.path.isfile(converted_path):
                fmt = 'PNG' if new_ext == 'png' else 'JPEG'
                arm.utils.convert_image(image, converted_path, file_format=fmt)
            resolved_path = converted_path

    tex['filepath'] = resolved_path
    tex['asset_name'] = os.path.basename(resolved_path)

    wrd = bpy.data.worlds.get('Arm')
    if wrd is not None and not getattr(wrd, 'arm_filter_textures', True):
        tex['min_filter'] = 'point'
        tex['mag_filter'] = 'point'

    if extension != 'REPEAT': # Extend or clip
        tex['u_addressing'] = 'clamp'
        tex['v_addressing'] = 'clamp'

    if image.source == 'MOVIE':
        tex['source'] = 'movie'
        tex['min_filter'] = 'linear'
        tex['mag_filter'] = 'linear'
        tex['mipmap_filter'] = 'no'
        tex['generate_mipmaps'] = False

    return tex


def make_texture_from_image_node(image_node: bpy.types.ShaderNodeTexImage, tex_name: str, matname: str = None) -> Optional[Dict[str, Any]]:
    if matname is None:
        matname = mat_state.material.name

    return make_texture(image_node.image, tex_name, matname, image_node.extension)


def is_ascii(s):
    return len(s) == len(s.encode())

##

def safesrc(name):
    return arm.utils.safesrc(name)

def tree_name() -> str:
    return state.tree_name

def mat_bind_texture(tex):
    mat_state.bind_textures.append(tex)

def mat_get_material():
    return mat_state.material

def mat_get_material_users():
    return mat_state.mat_users
