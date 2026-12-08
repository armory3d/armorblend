"""Mesh exporter for the ArmorBlend player.

Writes the meshes of a scene into an .arm file in the mesh format of ArmorBlend,
the build script imports them from there. Based on armorpaint/base/tools/io_export_arm.py:
- Usable as a module, export_meshes() instead of an export operator
- Reaches meshes below any object, not only below other meshes
- Splits multi-material meshes by material slot so the player renders each material
- Objects with modifiers get their own mesh, objects without share theirs
- Vertex data is packed with numpy
- Fields are always written in the order ArmorBlend decodes them

Based on Open Game Engine Exchange
https://opengex.org/
Export plugin for Blender by Eric Lengyel
Copyright 2015, Terathon Software LLC

This software is licensed under the Creative Commons
Attribution-ShareAlike 3.0 Unported License:
http://creativecommons.org/licenses/by-sa/3.0/deed.en_US
"""
import io
import struct

import bpy
import numpy as np


OPS_SKIN_MAGIC = 0x4E494B53  # "SKIN"
OPS_SKIN_VERSION = 1
OPS_SKIN_BONES = 0x454E4F42  # "BONE"
OPS_SKIN_NAMES = 0x454D414E  # "NAME"


def is_animated_skinned(bobject: bpy.types.Object) -> bool:
    arm_obj = bobject.find_armature()
    if arm_obj is None or arm_obj.animation_data is None:
        return False
    return arm_obj.animation_data.action is not None or len(arm_obj.animation_data.nla_tracks) > 0


def collect_armature_actions(arm_obj: bpy.types.Object) -> list[tuple[bpy.types.Action, object]]:
    """Returns `[(action, action_slot), ...]` for an armature: active action first, then unique NLA strip actions."""
    ad = arm_obj.animation_data
    if ad is None:
        return []
    actions: list[tuple[bpy.types.Action, object]] = []
    seen: set[int] = set()
    if ad.action is not None:
        seen.add(ad.action.as_pointer())
        actions.append((ad.action, getattr(ad, 'action_slot', None)))
    for track in ad.nla_tracks:
        for strip in track.strips:
            act = strip.action
            if act is not None and act.as_pointer() not in seen:
                seen.add(act.as_pointer())
                actions.append((act, getattr(strip, 'action_slot', None)))
    return actions


def export_meshes(scene: bpy.types.Scene, depsgraph: bpy.types.Depsgraph, filepath: str,
                  skin_actions: dict[str, list[tuple[str, int, int]]] | None = None) -> dict[str, list[tuple[str, int]]]:
    """Writes the mesh objects of scene into filepath.

    Returns a list of `(mesh_data_name, material_slot_index)` parts for each
    exported object (sorted with the largest material group first). Objects
    without faces are left out. Animated skinned meshes are stored in
    `mesh_skins` as ArmorBlend `SKIN` blobs.
    """
    mesh_parts: dict[str, list[tuple[str, int]]] = {}
    exported: dict[object, list[tuple[str, int]]] = {}  # Mesh data or object -> [(mesh_name, mat_slot), ...]
    exported_actions: dict[object, list[tuple[str, int, int]]] = {}
    mesh_datas = []
    mesh_skins: dict[str, np.ndarray] = {}

    for bobject in scene.objects:
        if bobject.type != 'MESH' or not getattr(bobject, 'arm_export', True):
            continue
        # Evaluated geometry differs between objects sharing a mesh once modifiers are involved
        key = bobject if len(bobject.modifiers) > 0 else bobject.data
        if key not in exported:
            name = bobject.data.name if key == bobject.data else bobject.data.name + '_' + bobject.name
            if is_animated_skinned(bobject):
                parts, clip_actions = export_skinned_mesh(bobject, scene, name)
                exported[key] = [(part_name, slot) for slot, part_name, _ in parts]
                exported_actions[key] = clip_actions
                for _, part_name, blob in parts:
                    mesh_skins[part_name] = blob
            else:
                parts = export_mesh(bobject, depsgraph, name)
                exported[key] = [(md['name'], slot) for slot, md in parts]
                for _, md in parts:
                    mesh_datas.append(md)
        if len(exported[key]) > 0:
            mesh_parts[bobject.name] = exported[key]
            if skin_actions is not None and key in exported_actions and exported_actions[key]:
                skin_actions[bobject.name] = exported_actions[key]

    # Field order of scene_t
    output = {
        'name': scene.name,
        'objects': [],
        'mesh_datas': mesh_datas,
        'camera_datas': None,
        'camera_ref': None,
        'material_datas': None,
        'shader_datas': None,
        'world_datas': None,
        'world_ref': None,
    }
    if mesh_skins:
        output['mesh_skins'] = mesh_skins
    with open(filepath, 'wb') as f:
        f.write(packb(output))
    return mesh_parts


def calc_aabb(bobject: bpy.types.Object) -> list[float]:
    aabb_center = 0.125 * sum((np.array(b) for b in bobject.bound_box), np.zeros(3))
    return [
        abs((bobject.bound_box[6][i] - bobject.bound_box[0][i]) / 2 + abs(aabb_center[i])) * 2
        for i in range(3)
    ]


def _pack_skin_blob(name: str, pos: np.ndarray, nor: np.ndarray, tex: np.ndarray,
                    ind: np.ndarray, joints: np.ndarray, weights: np.ndarray,
                    mats: np.ndarray, parents: np.ndarray, heads: np.ndarray,
                    tails: np.ndarray, bone_names: list[str]) -> np.ndarray:
    vc = len(pos)
    ic = len(ind)
    fc, jc, _ = mats.shape
    name_bytes = name.encode('utf-8')
    pad_len = (len(name_bytes) + 3) & ~3
    # Compute posed bounds across frame 0 and rest pose; ops_skin_pack auto-grows if exceeded
    scale_pos = max(1e-6, float(np.abs(pos).max()) * 1.5) if vc > 0 else 1.0
    buf = io.BytesIO()
    buf.write(struct.pack('<6IfI', OPS_SKIN_MAGIC, OPS_SKIN_VERSION, vc, ic, jc, fc, scale_pos, len(name_bytes)))
    buf.write(name_bytes + b'\x00' * (pad_len - len(name_bytes)))
    buf.write(np.ascontiguousarray(pos, dtype='<f4').tobytes())
    buf.write(np.ascontiguousarray(nor, dtype='<f4').tobytes())
    buf.write(np.ascontiguousarray(np.clip(tex, -1.0, 1.0), dtype='<f4').tobytes())
    buf.write(np.ascontiguousarray(ind, dtype='<u4').tobytes())
    buf.write(np.ascontiguousarray(joints, dtype='<u2').tobytes())
    buf.write(np.ascontiguousarray(weights, dtype='<f4').tobytes())
    buf.write(np.ascontiguousarray(mats, dtype='<f4').tobytes())
    # Trailing BONE section (parents, rest heads, rest tails in mesh local space)
    buf.write(struct.pack('<I', OPS_SKIN_BONES))
    buf.write(np.ascontiguousarray(parents, dtype='<i4').tobytes())
    buf.write(np.ascontiguousarray(heads, dtype='<f4').tobytes())
    buf.write(np.ascontiguousarray(tails, dtype='<f4').tobytes())
    # Trailing NAME section (null-separated bone names)
    names_raw = b''.join(bn.encode('utf-8') + b'\x00' for bn in bone_names)
    names_pad = (len(names_raw) + 3) & ~3
    buf.write(struct.pack('<2I', OPS_SKIN_NAMES, names_pad))
    buf.write(names_raw + b'\x00' * (names_pad - len(names_raw)))
    return np.frombuffer(buf.getvalue(), dtype=np.uint8)


def export_skinned_mesh(bobject: bpy.types.Object, scene: bpy.types.Scene, name: str) -> tuple[list[tuple[int, str, np.ndarray]], list[tuple[str, int, int]]]:
    """Exports an animated skinned mesh into ArmorBlend `SKIN` blobs, split per material slot."""
    arm_obj = bobject.find_armature()
    mesh = bobject.to_mesh()
    try:
        mesh.calc_loop_triangles()
        num_tris = len(mesh.loop_triangles)
        if num_tris == 0 or arm_obj is None:
            return [], []

        num_verts = len(mesh.vertices)
        num_loops = len(mesh.loops)

        co = np.empty(num_verts * 3, dtype=np.float32)
        mesh.vertices.foreach_get('co', co)
        loop_verts = np.empty(num_loops, dtype=np.int32)
        mesh.loops.foreach_get('vertex_index', loop_verts)
        normals = np.empty(num_loops * 3, dtype=np.float32)
        mesh.corner_normals.foreach_get('vector', normals)
        pos_loop = co.reshape(-1, 3)[loop_verts]
        nor_loop = normals.reshape(-1, 3)

        uv_layers = list(mesh.uv_layers)
        uv_layers.sort(key=lambda layer: not layer.active_render)
        if uv_layers:
            uv = np.empty(num_loops * 2, dtype=np.float32)
            uv_layers[0].data.foreach_get('uv', uv)
            tex_loop = uv.reshape(-1, 2)
            tex_loop[:, 1] = 1.0 - tex_loop[:, 1]
        else:
            tex_loop = np.zeros((num_loops, 2), dtype=np.float32)

        bones = list(arm_obj.data.bones)
        jc = len(bones)
        bone_index = {b.name: i for i, b in enumerate(bones)}
        vg_to_bone = {vg.index: bone_index[vg.name] for vg in bobject.vertex_groups if vg.name in bone_index}

        v_joints = np.zeros((num_verts, 4), dtype=np.uint16)
        v_weights = np.zeros((num_verts, 4), dtype=np.float32)
        for vi, vert in enumerate(mesh.vertices):
            inf = [(vg_to_bone[g.group], g.weight) for g in vert.groups if g.group in vg_to_bone and g.weight > 0.0]
            if not inf:
                continue
            if len(inf) > 4:
                inf.sort(key=lambda x: -x[1])
                inf = inf[:4]
            total = sum(w for _, w in inf)
            if total > 0.0:
                for k, (bi, w) in enumerate(inf):
                    v_joints[vi, k] = bi
                    v_weights[vi, k] = w / total

        joints_loop = v_joints[loop_verts]
        weights_loop = v_weights[loop_verts]

        # Bake bone skinning matrices in mesh local space for each animation frame.
        # Packs the active action plus all unique NLA-stashed actions sequentially without modifying the blend.
        m_mesh_to_arm = arm_obj.matrix_world.inverted_safe() @ bobject.matrix_world
        m_arm_to_mesh = m_mesh_to_arm.inverted_safe()
        rest_inv = [b.matrix_local.inverted_safe() for b in bones]
        parents = np.array([bone_index[b.parent.name] if b.parent is not None else -1 for b in bones], dtype=np.int32)
        heads = np.array([tuple(m_arm_to_mesh @ b.head_local) for b in bones], dtype=np.float32)
        tails = np.array([tuple(m_arm_to_mesh @ b.tail_local) for b in bones], dtype=np.float32)
        bone_names = [b.name for b in bones]

        ad = arm_obj.animation_data
        arm_actions = collect_armature_actions(arm_obj)
        clip_actions: list[tuple[str, int, int]] = []
        prev_frame = scene.frame_current
        prev_action = ad.action if ad is not None else None
        prev_slot = getattr(ad, 'action_slot', None) if ad is not None else None
        prev_use_nla = ad.use_nla if ad is not None else True

        def sample_range(out_mats: np.ndarray, offset: int, f_start: int, count: int):
            for fi in range(count):
                scene.frame_set(f_start + fi)
                pb_map = arm_obj.pose.bones
                row = offset + fi
                for j, bone in enumerate(bones):
                    s = m_arm_to_mesh @ (pb_map[bone.name].matrix @ rest_inv[j]) @ m_mesh_to_arm
                    out_mats[row, j, 0:4] = (s[0][0], s[0][1], s[0][2], s[0][3])
                    out_mats[row, j, 4:8] = (s[1][0], s[1][1], s[1][2], s[1][3])
                    out_mats[row, j, 8:12] = (s[2][0], s[2][1], s[2][2], s[2][3])

        try:
            if arm_actions:
                ranges = []
                total_fc = 0
                for act, slot in arm_actions:
                    f0 = int(round(act.frame_range[0]))
                    f1 = int(round(act.frame_range[1]))
                    length = max(1, f1 - f0 + 1)
                    ranges.append((act, slot, f0, length))
                    clip_actions.append((act.name, total_fc, total_fc + length - 1))
                    total_fc += length
                mats = np.empty((total_fc, jc, 12), dtype=np.float32)
                ad.use_nla = False
                offset = 0
                for act, slot, f0, length in ranges:
                    ad.action = act
                    if hasattr(ad, 'action_slot'):
                        if slot is not None:
                            ad.action_slot = slot
                        elif ad.action_slot is None and hasattr(act, 'slots') and len(act.slots) > 0:
                            ad.action_slot = act.slots[0]
                    sample_range(mats, offset, f0, length)
                    offset += length
            else:
                f_start = int(scene.frame_start)
                f_end = int(scene.frame_end)
                fc = max(1, f_end - f_start + 1)
                mats = np.empty((fc, jc, 12), dtype=np.float32)
                sample_range(mats, 0, f_start, fc)
        finally:
            if ad is not None:
                ad.action = prev_action
                if prev_action is not None and hasattr(ad, 'action_slot'):
                    ad.action_slot = prev_slot
                ad.use_nla = prev_use_nla
            scene.frame_set(prev_frame)

        tris = np.empty(num_tris * 3, dtype=np.int32)
        mesh.loop_triangles.foreach_get('loops', tris)
        tris = tris.reshape(-1, 3)
        materials = np.empty(num_tris, dtype=np.int32)
        mesh.loop_triangles.foreach_get('material_index', materials)

        unique_mats, counts = np.unique(materials, return_counts=True)
        if len(unique_mats) == 1:
            blob = _pack_skin_blob(
                name, pos_loop, nor_loop, tex_loop,
                tris.reshape(-1), joints_loop, weights_loop, mats,
                parents, heads, tails, bone_names,
            )
            return [(int(unique_mats[0]), name, blob)], clip_actions

        order = np.argsort(-counts, kind='stable')
        parts: list[tuple[int, str, np.ndarray]] = []
        for mat_idx in unique_mats[order]:
            slot = int(mat_idx)
            sub_tris = tris[materials == mat_idx]
            used_loops, inv = np.unique(sub_tris, return_inverse=True)
            sub_name = f'{name}__mat{slot}'
            blob = _pack_skin_blob(
                sub_name,
                pos_loop[used_loops], nor_loop[used_loops], tex_loop[used_loops],
                inv.reshape(-1), joints_loop[used_loops], weights_loop[used_loops], mats,
                parents, heads, tails, bone_names,
            )
            parts.append((slot, sub_name, blob))
        return parts, clip_actions
    finally:
        bobject.to_mesh_clear()


def export_mesh(bobject: bpy.types.Object, depsgraph: bpy.types.Depsgraph, name: str) -> list[tuple[int, dict]]:
    """Returns `[(material_slot, mesh_data), ...]` for bobject, empty if it has no faces."""
    # Skinned meshes are exported in rest pose
    apply_modifiers = bobject.find_armature() is None
    bobject_eval = bobject.evaluated_get(depsgraph) if apply_modifiers else bobject
    mesh = bobject_eval.to_mesh()
    try:
        return export_mesh_data(mesh, bobject, name)
    finally:
        bobject_eval.to_mesh_clear()


def _build_mesh_dict(name: str, scale_pos: float, scale_tex: float,
                     pdata: np.ndarray, ndata: np.ndarray,
                     uvs: list[np.ndarray], cdata: np.ndarray,
                     index_array: np.ndarray) -> dict:
    vertex_arrays = [
        {'attrib': 'pos', 'data': 'short4norm', 'values': pack_i16(pdata)},
        {'attrib': 'nor', 'data': 'short2norm', 'values': pack_i16(ndata)},
    ]
    for i, uv in enumerate(uvs):
        vertex_arrays.append({'attrib': 'tex' if i == 0 else 'tex1', 'data': 'short2norm', 'values': pack_i16(uv * (32767 / scale_tex))})
    if cdata is not None:
        vertex_arrays.append({'attrib': 'col', 'data': 'short4norm', 'values': pack_i16(cdata * 32767)})

    # Field order of mesh_data_t
    return {
        'name': name,
        'scale_pos': float(scale_pos),
        'scale_tex': float(scale_tex),
        'vertex_arrays': vertex_arrays,
        'index_array': index_array,
    }


def export_mesh_data(mesh: bpy.types.Mesh, bobject: bpy.types.Object, name: str) -> list[tuple[int, dict]]:
    mesh.calc_loop_triangles()
    num_tris = len(mesh.loop_triangles)
    if num_tris == 0:
        return []
    num_verts = len(mesh.vertices)
    num_loops = len(mesh.loops)

    # Scale for packed coords
    aabb = calc_aabb(bobject)
    maxdim = max(aabb[0], aabb[1], aabb[2])
    scale_pos = maxdim / 2 if maxdim > 2 else 1.0

    co = np.empty(num_verts * 3, dtype=np.float32)
    mesh.vertices.foreach_get('co', co)
    loop_verts = np.empty(num_loops, dtype=np.int32)
    mesh.loops.foreach_get('vertex_index', loop_verts)
    normals = np.empty(num_loops * 3, dtype=np.float32)
    mesh.corner_normals.foreach_get('vector', normals)
    co = co.reshape(-1, 3)[loop_verts]
    normals = normals.reshape(-1, 3)

    # Vertex per loop: p.xyz, n.z
    pdata = np.empty((num_loops, 4), dtype=np.float32)
    pdata[:, :3] = co * (32767 / scale_pos)
    pdata[:, 3] = normals[:, 2] * 32767
    ndata = normals[:, :2] * 32767

    # Active render uv map first
    uv_layers = list(mesh.uv_layers)
    uv_layers.sort(key=lambda layer: not layer.active_render)
    uvs = []
    for layer in uv_layers[:2]:
        uv = np.empty(num_loops * 2, dtype=np.float32)
        layer.data.foreach_get('uv', uv)
        uv = uv.reshape(-1, 2)
        uv[:, 1] = 1.0 - uv[:, 1]  # Reverse Y
        uvs.append(uv)
    scale_tex = 1.0
    if len(uvs) > 0:
        maxdim = max(1.0, max(float(np.abs(uv).max()) for uv in uvs))
        scale_tex = maxdim

    cdata = None
    colors = mesh.color_attributes.active_color
    if colors is not None and colors.domain in ('CORNER', 'POINT'):
        cdata = np.empty(len(colors.data) * 4, dtype=np.float32)
        colors.data.foreach_get('color', cdata)
        cdata = cdata.reshape(-1, 4)
        if colors.domain == 'POINT':
            cdata = cdata[loop_verts]

    tris = np.empty(num_tris * 3, dtype=np.int32)
    mesh.loop_triangles.foreach_get('loops', tris)
    tris = tris.reshape(-1, 3)
    materials = np.empty(num_tris, dtype=np.int32)
    mesh.loop_triangles.foreach_get('material_index', materials)

    unique_mats, counts = np.unique(materials, return_counts=True)
    if len(unique_mats) == 1:
        md = _build_mesh_dict(name, scale_pos, scale_tex, pdata, ndata, uvs, cdata, tris.reshape(-1).astype('<i4'))
        return [(int(unique_mats[0]), md)]

    # Split into one compact mesh per used material slot, largest group first
    order = np.argsort(-counts, kind='stable')
    parts: list[tuple[int, dict]] = []
    for mat_idx in unique_mats[order]:
        slot = int(mat_idx)
        sub_tris = tris[materials == mat_idx]
        used_loops, inv = np.unique(sub_tris, return_inverse=True)
        sub_uvs = [uv[used_loops] for uv in uvs]
        sub_cdata = cdata[used_loops] if cdata is not None else None
        sub_name = f'{name}__mat{slot}'
        md = _build_mesh_dict(
            sub_name, scale_pos, scale_tex,
            pdata[used_loops], ndata[used_loops], sub_uvs, sub_cdata,
            inv.reshape(-1).astype('<i4'),
        )
        parts.append((slot, md))
    return parts


def pack_i16(values: np.ndarray) -> np.ndarray:
    return values.reshape(-1).astype('<i2')


# Msgpack parser with typed arrays
# Based on u-msgpack-python v2.4.1 - v at sergeev.io
# https://github.com/vsergeev/u-msgpack-python
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in
# all copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
# THE SOFTWARE.

def _pack_integer(obj, fp):
    fp.write(b"\xd2" + struct.pack("<i", obj))

def _pack_nil(fp):
    fp.write(b"\xc0")

def _pack_boolean(obj, fp):
    fp.write(b"\xc3" if obj else b"\xc2")

def _pack_float(obj, fp):
    fp.write(b"\xca" + struct.pack("<f", obj))

def _pack_string(obj, fp):
    obj = obj.encode("utf-8")
    fp.write(b"\xdb" + struct.pack("<I", len(obj)) + obj)

def _pack_binary(obj, fp):
    fp.write(b"\xc6" + struct.pack("<I", len(obj)) + obj)

def _pack_array(obj, fp):
    fp.write(b"\xdd" + struct.pack("<I", len(obj)))

    if len(obj) > 0 and isinstance(obj[0], float):
        fp.write(b"\xca")
        for e in obj:
            fp.write(struct.pack("<f", e))
    elif len(obj) > 0 and isinstance(obj[0], bool):
        for e in obj:
            pack(e, fp)
    elif len(obj) > 0 and isinstance(obj[0], int):
        fp.write(b"\xd2")
        for e in obj:
            fp.write(struct.pack("<i", e))
    # Float32
    elif len(obj) > 0 and isinstance(obj[0], np.float32):
        fp.write(b"\xca")
        fp.write(obj.tobytes())
    # Int32
    elif len(obj) > 0 and isinstance(obj[0], np.int32):
        fp.write(b"\xd2")
        fp.write(obj.tobytes())
    # Int16
    elif len(obj) > 0 and isinstance(obj[0], np.int16):
        fp.write(b"\xd1")
        fp.write(obj.tobytes())
    # Uint8
    elif len(obj) > 0 and isinstance(obj[0], np.uint8):
        fp.write(b"\xc4")
        fp.write(obj.tobytes())
    # Regular
    else:
        for e in obj:
            pack(e, fp)

def _pack_map(obj, fp):
    fp.write(b"\xdf" + struct.pack("<I", len(obj)))
    for k, v in obj.items():
        pack(k, fp)
        pack(v, fp)

def pack(obj, fp):
    if obj is None:
        _pack_nil(fp)
    elif isinstance(obj, bool):
        _pack_boolean(obj, fp)
    elif isinstance(obj, int):
        _pack_integer(obj, fp)
    elif isinstance(obj, float):
        _pack_float(obj, fp)
    elif isinstance(obj, str):
        _pack_string(obj, fp)
    elif isinstance(obj, bytes):
        _pack_binary(obj, fp)
    elif isinstance(obj, (list, np.ndarray, tuple)):
        _pack_array(obj, fp)
    elif isinstance(obj, dict):
        _pack_map(obj, fp)

def packb(obj):
    fp = io.BytesIO()
    pack(obj, fp)
    return fp.getvalue()
