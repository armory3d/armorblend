import os
from typing import Dict, List, Optional, Tuple

from bpy.types import Material, Object

import arm.lib.armpack
import arm.material.cycles as cycles
import arm.material.make_mesh as make_mesh
import arm.material.mat_state as mat_state
from arm.material.shader import ShaderContext, ShaderData
import arm.utils

if arm.is_reload(__name__):
    cycles = arm.reload_module(cycles)
    make_mesh = arm.reload_module(make_mesh)
    mat_state = arm.reload_module(mat_state)
    arm.material.shader = arm.reload_module(arm.material.shader)
    from arm.material.shader import ShaderContext, ShaderData
    arm.utils = arm.reload_module(arm.utils)
else:
    arm.enable_reload(__name__)


def build(material: Material, mat_users: Dict[Material, List[Object]],
          out_dir: Optional[str] = None, target: Optional[str] = None,
          rpasses: Optional[List[str]] = None) -> Tuple:
    mat_state.mat_users = mat_users
    mat_state.material = material
    mat_state.nodes = material.node_tree.nodes
    mat_state.data = ShaderData(material)
    mat_state.output_node = cycles.node_by_type(mat_state.nodes, 'OUTPUT_MATERIAL')
    if mat_state.output_node is None:
        # Place empty material output to keep compiler happy
        mat_state.output_node = mat_state.nodes.new('ShaderNodeOutputMaterial')

    if rpasses is None:
        rpasses = ['mesh']
    matname = arm.utils.safesrc(arm.utils.asset_name(material))
    full_path = out_dir if out_dir is not None else os.path.join(arm.utils.get_fp_build(), 'player', 'shaders')
    os.makedirs(full_path, exist_ok=True)

    bind_textures = dict()
    shader_paths = dict()
    users = mat_users.get(material, []) if mat_users is not None else []
    has_uv0 = any(hasattr(u.data, 'uv_layers') and len(u.data.uv_layers) > 0 for u in users)
    has_uv1 = any(hasattr(u.data, 'uv_layers') and len(u.data.uv_layers) > 1 for u in users)

    for rp in rpasses:
        tar = []
        bind_textures[rp] = tar
        mat_state.bind_textures = tar

        con = None
        if rp == 'mesh':
            con = make_mesh.make(rp)

        if con is not None:
            # Keep vert_in attribute locations aligned with io_export_arm's [pos, nor, tex?, tex1?, col?] layout
            if con.is_elem('col') or con.is_elem('tex1'):
                if has_uv0 and not con.is_elem('tex'):
                    con.add_elem('tex', 'short2norm')
            if con.is_elem('col'):
                if has_uv1 and not con.is_elem('tex1'):
                    con.add_elem('tex1', 'short2norm')
            sp = write_shaders(full_path, con, rp, matname, out_dir=full_path, target=target)
            if sp is not None:
                shader_paths[rp] = sp

    shader_data_name = matname + '_data'
    with open(os.path.join(full_path, shader_data_name + '.arm'), 'wb') as f:
        f.write(arm.lib.armpack.packb(mat_state.data.get()))

    return rpasses, mat_state.data, shader_data_name, bind_textures, shader_paths


def write_shaders(rel_path: str, con: ShaderContext, rpass: str, matname: str,
                  out_dir: Optional[str] = None, target: Optional[str] = None) -> Optional[str]:
    """Writes a unified Kong .shader file for con and compiles it with amake --ashader."""
    if con is None or (con.vert is None and con.frag is None):
        return None

    base = matname + '_' + rpass
    full_dir = out_dir if out_dir is not None else os.path.join(arm.utils.get_fp(), rel_path)
    os.makedirs(full_dir, exist_ok=True)

    shader_path = os.path.join(full_dir, base + '.shader')
    out_base = os.path.join(full_dir, base)
    if target is None:
        target = arm.utils.get_shader_target()

    source = con.get_shader()
    vert_out = f'{out_base}.vert.{target}'
    frag_out = f'{out_base}.frag.{target}'

    need_write = not os.path.isfile(shader_path)
    if not need_write:
        try:
            with open(shader_path, 'r', encoding='utf-8') as f:
                if f.read() != source:
                    need_write = True
        except OSError:
            need_write = True

    if need_write:
        with open(shader_path, 'w', encoding='utf-8') as f:
            f.write(source)

    if need_write or not os.path.isfile(vert_out) or not os.path.isfile(frag_out):
        if not arm.utils.compile_shader(shader_path, out_base, target=target):
            return None

    return shader_path
