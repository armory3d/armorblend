import arm
import arm.material.cycles as cycles
import arm.material.cycles_functions as cycles_functions
import arm.material.make_attrib as make_attrib
import arm.material.make_finalize as make_finalize
import arm.material.mat_state as mat_state
import arm.material.shader as shader

if arm.is_reload(__name__):
    cycles = arm.reload_module(cycles)
    cycles_functions = arm.reload_module(cycles_functions)
    make_attrib = arm.reload_module(make_attrib)
    make_finalize = arm.reload_module(make_finalize)
    mat_state = arm.reload_module(mat_state)
    shader = arm.reload_module(shader)
else:
    arm.enable_reload(__name__)


def make(context_id):
    con = {
        'name': context_id,
        'depth_write': True,
        'compare_mode': 'less',
        'cull_mode': 'clockwise',
        'color_attachments': ['RGBA64', 'RGBA64', 'RGBA64'],
    }
    con_mesh = mat_state.data.add_context(con)

    make_deferred(con_mesh)
    make_finalize.make(con_mesh)
    return con_mesh


def make_base(con_mesh, parse_opacity):
    vert = con_mesh.make_vert()
    frag = con_mesh.make_frag()

    vert.add_uniform('float3x3 N', '_normal_matrix')
    vert.write_attrib('float4 spos = float4(input.pos.xyz, 1.0);')
    frag.ins = vert.outs

    _write_material_attribs_default(frag, parse_opacity)
    cycles.parse(mat_state.nodes, con_mesh, vert, frag, parse_opacity=parse_opacity)

    vert.add_out('float3 wnormal')
    make_attrib.write_norpos(vert)
    frag.write_attrib('float3 n = normalize(wnormal);')

    make_attrib.write_vertpos(vert)
    make_attrib.write_tex_coords(con_mesh, vert)

    if con_mesh.is_elem('col'):
        vert.add_out('float3 vcolor')
        vert.write_attrib('output.vcolor = input.col.rgb;')

    if con_mesh.is_elem('tang'):
        vert.add_out('float3 wtangent')
        vert.add_out('float3 wbitangent')
        vert.write_attrib('float3 tangent_v = normalize(constants.N * input.tang.xyz);')
        vert.write_attrib('output.wtangent = tangent_v;')
        vert.write_attrib('output.wbitangent = normalize(cross(output.wnormal, tangent_v));')


def make_deferred(con_mesh):
    make_base(con_mesh, parse_opacity=False)

    frag = con_mesh.frag
    frag.frag_out_count = 3
    frag.add_function(cycles_functions.str_gbuffer)

    # Pack ArmorBlend/Iron G-buffer (matches mesh_posnortex / deferred_light)
    frag.write('n = n / max(abs(n.x) + abs(n.y) + abs(n.z), 0.00001);')
    frag.write('if (n.z < 0.0) { n.xy = octahedron_wrap(n.xy); }')

    is_shadeless = mat_state.emission_type == mat_state.EmissionType.SHADELESS
    is_shaded_emission = mat_state.emission_type == mat_state.EmissionType.SHADED
    frag.write('uint matid = uint(0);')
    if is_shadeless:
        frag.write('matid = uint(1);')
        frag.write('basecol = emissionCol;')
    elif is_shaded_emission:
        frag.write('basecol += emissionCol;')

    frag.write('output[0] = float4(n.xy, roughness, pack_f32_i16(metallic, matid));')
    frag.write('output[1] = float4(basecol, occlusion);')
    frag.write('output[2] = float4(0.0, 0.0, 0.0, 0.0);')
    return con_mesh


def _write_material_attribs_default(frag: shader.Shader, parse_opacity: bool):
    frag.write('float3 basecol = float3(0.8, 0.8, 0.8);')
    frag.write('float roughness = 0.0;')
    frag.write('float metallic = 0.0;')
    frag.write('float occlusion = 1.0;')
    frag.write('float specular = 1.0;')
    frag.write('float3 emissionCol = float3(0.0, 0.0, 0.0);')
    if parse_opacity:
        frag.write('float opacity = 1.0;')
        frag.write('float ior = 1.45;')
