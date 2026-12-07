from typing import Union

import bpy
import mathutils

import arm
import arm.log as log
import arm.material.cycles as c
import arm.material.cycles_functions as c_functions
from arm.material.parser_state import ParserState
from arm.material.shader import floatstr, vec3str

if arm.is_reload(__name__):
    log = arm.reload_module(log)
    c = arm.reload_module(c)
    c_functions = arm.reload_module(c_functions)
    arm.material.parser_state = arm.reload_module(arm.material.parser_state)
    from arm.material.parser_state import ParserState
    arm.material.shader = arm.reload_module(arm.material.shader)
    from arm.material.shader import floatstr, vec3str
else:
    arm.enable_reload(__name__)


def parse_attribute(node: bpy.types.ShaderNodeAttribute, out_socket: bpy.types.NodeSocket, state: ParserState) -> Union[floatstr, vec3str]:
    out_type = 'float' if out_socket.type == 'VALUE' else 'float3'

    if node.attribute_name == 'time':
        state.curshader.add_uniform('float time', link='_time')

        if out_socket == node.outputs[3]:
            return '1.0'
        return c.cast_value('constants.time', from_type='float', to_type=out_type)

    # UV maps (higher priority) and vertex colors
    if node.attribute_type == 'GEOMETRY':
        if out_socket == node.outputs[3]:
            return '1.0'

        mat = c.mat_get_material()
        mat_users = c.mat_get_material_users()

        if mat_users is not None and mat in mat_users:
            mat_user = mat_users[mat][0]

            if hasattr(mat_user.data, 'uv_layers'):
                lays = mat_user.data.uv_layers

                if len(lays) > 0 and node.attribute_name == lays[0].name:
                    state.con.add_elem('tex', 'short2norm')
                    state.dxdy_varying_input_value = True
                    return c.cast_value('float3(texCoord.x, 1.0 - texCoord.y, 0.0)', from_type='float3', to_type=out_type)

                elif len(lays) > 1 and node.attribute_name == lays[1].name:
                    state.con.add_elem('tex1', 'short2norm')
                    state.dxdy_varying_input_value = True
                    return c.cast_value('float3(texCoord1.x, 1.0 - texCoord1.y, 0.0)', from_type='float3', to_type=out_type)

        # Vertex colors
        state.con.add_elem('col', 'short4norm')
        state.dxdy_varying_input_value = True
        return c.cast_value('vcolor', from_type='float3', to_type=out_type)

    # Check object properties
    mat = c.mat_get_material()
    mat_users = c.mat_get_material_users()
    if mat_users is not None and mat in mat_users:
        mat_user = mat_users[mat][0]

        val = None
        if node.attribute_name in mat_user:
            val = mat_user[node.attribute_name]
        elif hasattr(mat_user, node.attribute_name):
            val = getattr(mat_user, node.attribute_name)

        if val is not None:
            if isinstance(val, float):
                return c.cast_value(c.to_vec1(val), from_type='float', to_type=out_type)
            elif isinstance(val, int):
                return c.cast_value(c.to_vec1(val), from_type='float', to_type=out_type)
            elif isinstance(val, mathutils.Vector) and len(val) <= 4:
                out = val.to_4d()
                if out_socket == node.outputs[3]:
                    return c.to_vec1(out[3])
                return c.cast_value(c.to_vec3(out), from_type='float3', to_type=out_type)

    if out_socket == node.outputs[3]:
        return '1.0'
    return c.cast_value('0.0', from_type='float', to_type=out_type)


def parse_rgb(node: bpy.types.ShaderNodeRGB, out_socket: bpy.types.NodeSocket, state: ParserState) -> vec3str:
    return c.to_vec3(out_socket.default_value)


def parse_vertex_color(node: bpy.types.ShaderNodeVertexColor, out_socket: bpy.types.NodeSocket, state: ParserState) -> vec3str:
    state.con.add_elem('col', 'short4norm')
    return 'vcolor'


def parse_camera(node: bpy.types.ShaderNodeCameraData, out_socket: bpy.types.NodeSocket, state: ParserState) -> Union[floatstr, vec3str]:
    # View Vector in camera space
    if out_socket == node.outputs[0]:
        state.dxdy_varying_input_value = True
        return 'vVecCam'

    # View Z Depth
    elif out_socket == node.outputs[1]:
        state.curshader.add_function(c_functions.str_linearize)
        state.curshader.add_uniform('float2 cameraProj', link='_camera_plane_proj')
        state.dxdy_varying_input_value = True
        return 'linearize(input.pos.z, constants.cameraProj)'

    # View Distance
    else:
        state.curshader.add_uniform('float3 eye', link='_camera_pos')
        state.dxdy_varying_input_value = True
        return 'distance(constants.eye, wposition)'


def parse_geometry(node: bpy.types.ShaderNodeNewGeometry, out_socket: bpy.types.NodeSocket, state: ParserState) -> Union[floatstr, vec3str]:
    # Position
    if out_socket == node.outputs[0]:
        state.dxdy_varying_input_value = True
        return 'wposition'
    # Normal
    elif out_socket == node.outputs[1]:
        state.dxdy_varying_input_value = True
        return 'n' if state.curshader.shader_type == 'frag' else 'wnormal'
    # Tangent
    elif out_socket == node.outputs[2]:
        state.dxdy_varying_input_value = True
        return 'wtangent'
    # True Normal
    elif out_socket == node.outputs[3]:
        state.dxdy_varying_input_value = True
        return 'n' if state.curshader.shader_type == 'frag' else 'wnormal'
    # Incoming
    elif out_socket == node.outputs[4]:
        state.dxdy_varying_input_value = True
        return 'vVec'
    # Parametric
    elif out_socket == node.outputs[5]:
        state.dxdy_varying_input_value = True
        return 'mposition'
    # Backfacing
    elif out_socket == node.outputs[6]:
        return '0.0'
    # Pointiness
    elif out_socket == node.outputs[7]:
        return '0.0'
    # Random Per Island
    elif out_socket == node.outputs[8]:
        return '0.0'


def parse_hairinfo(node: bpy.types.ShaderNodeHairInfo, out_socket: bpy.types.NodeSocket, state: ParserState) -> Union[floatstr, vec3str]:
    if out_socket == node.outputs[3]:
        return 'float3(0.0, 0.0, 0.0)'
    else:
        return '0.5'


def parse_objectinfo(node: bpy.types.ShaderNodeObjectInfo, out_socket: bpy.types.NodeSocket, state: ParserState) -> Union[floatstr, vec3str]:
    # Location
    if out_socket == node.outputs[0]:
        return 'wposition'

    # Color
    elif out_socket == node.outputs[1]:
        return c.to_vec3((1.0, 1.0, 1.0))

    # Alpha
    elif out_socket == node.outputs[2]:
        return '0.0'

    # Object Index
    elif out_socket == node.outputs[3]:
        state.curshader.add_uniform('float objectInfoIndex', link='_object_info_index')
        return 'constants.objectInfoIndex'

    # Material Index
    elif out_socket == node.outputs[4]:
        state.curshader.add_uniform('float objectInfoMaterialIndex', link='_object_info_material_index')
        return 'constants.objectInfoMaterialIndex'

    # Random
    elif out_socket == node.outputs[5]:
        state.curshader.add_uniform('float objectInfoRandom', link='_object_info_random')
        return 'constants.objectInfoRandom'


def parse_particleinfo(node: bpy.types.ShaderNodeParticleInfo, out_socket: bpy.types.NodeSocket, state: ParserState) -> Union[floatstr, vec3str]:
    if out_socket in (node.outputs[4], node.outputs[6], node.outputs[7]):
        return 'float3(0.0, 0.0, 0.0)'
    if out_socket == node.outputs[5]:
        return '1.0'
    return '0.0'


def parse_tangent(node: bpy.types.ShaderNodeTangent, out_socket: bpy.types.NodeSocket, state: ParserState) -> vec3str:
    state.dxdy_varying_input_value = True
    return 'wtangent'


def parse_texcoord(node: bpy.types.ShaderNodeTexCoord, out_socket: bpy.types.NodeSocket, state: ParserState) -> vec3str:
    if out_socket == node.outputs[0]:  # Generated - bounds
        state.dxdy_varying_input_value = True
        return 'bposition'
    elif out_socket == node.outputs[1]:  # Normal
        state.dxdy_varying_input_value = True
        return 'n'
    elif out_socket == node.outputs[2]:  # UV
        state.con.add_elem('tex', 'short2norm')
        state.dxdy_varying_input_value = True
        return 'float3(texCoord.x, 1.0 - texCoord.y, 0.0)'
    elif out_socket == node.outputs[3]:  # Object
        state.dxdy_varying_input_value = True
        return 'mposition'
    elif out_socket == node.outputs[4]:  # Camera
        return 'float3(0.0, 0.0, 0.0)'
    elif out_socket == node.outputs[5]:  # Window
        state.frag.add_uniform('float2 screenSize', link='_screen_size')
        state.dxdy_varying_input_value = True
        return 'float3(input.pos.xy / constants.screenSize, 0.0)'
    elif out_socket == node.outputs[6]:  # Reflection
        return 'float3(0.0, 0.0, 0.0)'


def parse_uvmap(node: bpy.types.ShaderNodeUVMap, out_socket: bpy.types.NodeSocket, state: ParserState) -> vec3str:
    state.con.add_elem('tex', 'short2norm')
    mat = c.mat_get_material()
    mat_users = c.mat_get_material_users()

    state.dxdy_varying_input_value = True

    if mat_users is not None and mat in mat_users:
        mat_user = mat_users[mat][0]
        if hasattr(mat_user.data, 'uv_layers'):
            layers = mat_user.data.uv_layers
            if len(layers) > 1 and node.uv_map == layers[1].name:
                state.con.add_elem('tex1', 'short2norm')
                return 'float3(texCoord1.x, 1.0 - texCoord1.y, 0.0)'

    return 'float3(texCoord.x, 1.0 - texCoord.y, 0.0)'


def parse_fresnel(node: bpy.types.ShaderNodeFresnel, out_socket: bpy.types.NodeSocket, state: ParserState) -> floatstr:
    state.curshader.add_function(c_functions.str_fresnel)
    ior = c.parse_value_input(node.inputs[0])
    if node.inputs[1].is_linked:
        dotnv = 'dot({0}, vVec)'.format(c.parse_vector_input(node.inputs[1]))
    else:
        dotnv = 'dotNV'

    state.dxdy_varying_input_value = True
    return 'fresnel({0}, {1})'.format(ior, dotnv)


def parse_layerweight(node: bpy.types.ShaderNodeLayerWeight, out_socket: bpy.types.NodeSocket, state: ParserState) -> floatstr:
    blend = c.parse_value_input(node.inputs[0])
    if node.inputs[1].is_linked:
        dotnv = 'dot({0}, vVec)'.format(c.parse_vector_input(node.inputs[1]))
    else:
        dotnv = 'dotNV'

    state.dxdy_varying_input_value = True

    # Fresnel
    if out_socket == node.outputs[0]:
        state.curshader.add_function(c_functions.str_fresnel)
        return 'fresnel(1.0 / max(1.0 - {0}, 0.00001), {1})'.format(blend, dotnv)
    # Facing
    elif out_socket == node.outputs[1]:
        vname = c.node_name(node.name) + '_lw' + state.get_parser_pass_suffix()
        state.curshader.write(f'float {vname}_exp = 0.5 / max(1.0 - ({blend}), 0.00001);')
        state.curshader.write(f'if ({blend} < 0.5) {{ {vname}_exp = 2.0 * ({blend}); }}')
        return f'(1.0 - pow(max({dotnv}, 0.0), {vname}_exp))'


def parse_lightpath(node: bpy.types.ShaderNodeLightPath, out_socket: bpy.types.NodeSocket, state: ParserState) -> floatstr:
    if out_socket == node.outputs['Is Camera Ray']:
        return '1.0'
    elif out_socket == node.outputs['Is Shadow Ray']:
        return '0.0'
    elif out_socket == node.outputs['Is Diffuse Ray']:
        return '1.0'
    elif out_socket == node.outputs['Is Glossy Ray']:
        return '1.0'
    elif out_socket == node.outputs['Is Singular Ray']:
        return '0.0'
    elif out_socket == node.outputs['Is Reflection Ray']:
        return '0.0'
    elif out_socket == node.outputs['Is Transmission Ray']:
        return '0.0'
    elif out_socket == node.outputs['Ray Length']:
        return '1.0'
    elif out_socket == node.outputs['Ray Depth']:
        return '0.0'
    elif out_socket == node.outputs['Diffuse Depth']:
        return '0.0'
    elif out_socket == node.outputs['Glossy Depth']:
        return '0.0'
    elif out_socket == node.outputs['Transparent Depth']:
        return '0.0'
    elif out_socket == node.outputs['Transmission Depth']:
        return '0.0'

    log.warn(f'Light Path node: unsupported output {out_socket.identifier}.')
    return '0.0'


def parse_value(node: bpy.types.ShaderNodeValue, out_socket: bpy.types.NodeSocket, state: ParserState) -> floatstr:
    return c.to_vec1(node.outputs[0].default_value)


def parse_wireframe(node: bpy.types.ShaderNodeWireframe, out_socket: bpy.types.NodeSocket, state: ParserState) -> floatstr:
    return '0.0'
