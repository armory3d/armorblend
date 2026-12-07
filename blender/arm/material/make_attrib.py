import arm
from arm.material.shader import Shader, ShaderContext

if arm.is_reload(__name__):
    arm.material.shader = arm.reload_module(arm.material.shader)
    from arm.material.shader import Shader, ShaderContext
else:
    arm.enable_reload(__name__)


def write_vertpos(vert: Shader):
    vert.add_uniform('float4x4 WVP', '_world_view_proj_matrix')
    vert.write('output.pos = constants.WVP * spos;')


def write_norpos(vert: Shader):
    vert.write_attrib('output.wnormal = normalize(constants.N * float3(input.nor.xy, input.pos.w));')


def write_tex_coords(con_mesh: ShaderContext, vert: Shader):
    if con_mesh.is_elem('tex'):
        vert.add_out('float2 texCoord')
        vert.add_uniform('float texUnpack', link='_tex_unpack')
        vert.write_attrib('output.texCoord = input.tex * constants.texUnpack;')

    if con_mesh.is_elem('tex1'):
        vert.add_out('float2 texCoord1')
        vert.add_uniform('float texUnpack', link='_tex_unpack')
        vert.write_attrib('output.texCoord1 = input.tex1 * constants.texUnpack;')
