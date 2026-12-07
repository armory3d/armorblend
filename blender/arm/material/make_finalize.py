import arm
from arm.material.shader import ShaderContext

if arm.is_reload(__name__):
    arm.material.shader = arm.reload_module(arm.material.shader)
    from arm.material.shader import ShaderContext
else:
    arm.enable_reload(__name__)


def make(con_mesh: ShaderContext):
    vert = con_mesh.vert
    frag = con_mesh.frag

    # Additional values referenced in cycles
    if frag.contains('dotNV') and not frag.contains('float dotNV'):
        frag.write_init('float dotNV = max(dot(n, vVec), 0.0);')

        # n is not always defined yet (in some shadowmap shaders e.g.)
        if not frag.contains('float3 n'):
            vert.add_out('float3 wnormal')
            vert.add_uniform('float3x3 N', '_normal_matrix')
            vert.write_attrib('output.wnormal = normalize(constants.N * float3(input.nor.xy, input.pos.w));')
            frag.write_attrib('float3 n = normalize(wnormal);')

            vertex_elems = con_mesh.data['vertex_elements']
            has_normals = any(elem['name'] == 'nor' for elem in vertex_elems)
            if not has_normals:
                con_mesh.add_elem('nor', 'short2norm')

    write_wpos = False
    if frag.contains('vVec') and not frag.contains('float3 vVec'):
        if not vert.contains('wposition'):
            write_wpos = True
        vert.add_out('float3 eyeDir')
        vert.add_uniform('float3 eye', '_camera_pos')
        vert.write('output.eyeDir = constants.eye - wposition;')
        frag.write_attrib('float3 vVec = normalize(eyeDir);')

    export_wpos = False
    if frag.contains('wposition') and not frag.contains('float3 wposition'):
        export_wpos = True
    if vert.contains('wposition'):
        write_wpos = True

    if export_wpos or write_wpos:
        vert.add_uniform('float4x4 W', '_world_matrix')
        if not vert.contains('float3 wposition'):
            vert.write_attrib('float3 wposition = (constants.W * spos).xyz;')
        if export_wpos:
            vert.add_out('float3 wposition')
            vert.write('output.wposition = wposition;')

    frag_mpos = (frag.contains('mposition') and not frag.contains('float3 mposition')) or vert.contains('mposition')
    if frag_mpos:
        vert.add_out('float3 mposition')
        vert.add_uniform('float posUnpack', link='_pos_unpack')
        vert.write_attrib('output.mposition = spos.xyz * constants.posUnpack;')

    frag_bpos = (frag.contains('bposition') and not frag.contains('float3 bposition')) or vert.contains('bposition')
    if frag_bpos:
        vert.add_out('float3 bposition')
        vert.add_uniform('float3 dim', link='_dim')
        vert.add_uniform('float3 hdim', link='_half_dim')
        vert.add_uniform('float posUnpack', link='_pos_unpack')
        vert.write_attrib('float3 bpos_tmp = (spos.xyz * constants.posUnpack + constants.hdim) / max(constants.dim, float3(0.00001, 0.00001, 0.00001));')
        vert.write_attrib('if (constants.dim.z == 0.0) { bpos_tmp.z = 0.0; }')
        vert.write_attrib('if (constants.dim.y == 0.0) { bpos_tmp.y = 0.0; }')
        vert.write_attrib('if (constants.dim.x == 0.0) { bpos_tmp.x = 0.0; }')
        vert.write_attrib('output.bposition = bpos_tmp;')

    frag_wtan = (frag.contains('wtangent') and not frag.contains('float3 wtangent')) or vert.contains('wtangent')
    if frag_wtan and not con_mesh.is_elem('tang'):
        con_mesh.add_elem('tex', 'short2norm')
        con_mesh.add_elem('tang', 'short4norm')
        vert.add_out('float3 wtangent')
        vert.add_uniform('float3x3 N', '_normal_matrix')
        vert.write_attrib('output.wtangent = normalize(constants.N * input.tang.xyz);')

    if frag.contains('vVecCam'):
        vert.add_out('float3 eyeDirCam')
        vert.add_uniform('float4x4 WV', '_world_view_matrix')
        vert.write('float3 edc = (constants.WV * spos).xyz;')
        vert.write('edc.z *= -1.0;')
        vert.write('output.eyeDirCam = edc;')
        frag.write_attrib('float3 vVecCam = normalize(eyeDirCam);')

    if frag.contains('nAttr'):
        vert.add_out('float3 nAttr')
        vert.write_attrib('output.nAttr = float3(input.nor.xy, input.pos.w);')
