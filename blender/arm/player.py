"""Runs Armory scenes in the ArmorBlend player.

The active scene is exported into `<build>/player`: the meshes as `scene.arm`,
written by arm/lib/io_export_arm.py (adapted from ArmorPaint's mesh exporter),
and `build.c`, which packs the scene and scripts into `game.arm` to be played
with `ArmorBlend --player game.arm` (or in the browser).
"""
import math
import os
import time
import traceback
from typing import Optional

import bpy

import arm
from arm.lib import io_export_arm
import arm.log as log
import arm.make_state as state
import arm.material.make_shader as make_shader
import arm.utils
import arm.world as arm_world

if arm.is_reload(__name__):
    io_export_arm = arm.reload_module(io_export_arm)
    log = arm.reload_module(log)
    state = arm.reload_module(state)
    make_shader = arm.reload_module(make_shader)
    arm.utils = arm.reload_module(arm.utils)
    arm_world = arm.reload_module(arm_world)
else:
    arm.enable_reload(__name__)

# Physics shapes of the ArmorBlend script api
PHYSICS_SHAPE_BOX = 0
PHYSICS_SHAPE_SPHERE = 1
PHYSICS_SHAPE_MESH = 3


def player_dir() -> str:
    return os.path.join(arm.utils.get_fp_build(), 'player')


def game_path() -> str:
    return os.path.join(player_dir(), 'game.arm')


def scene_path() -> str:
    return os.path.join(player_dir(), 'scene.arm')


def c_str(s: str) -> str:
    """Returns s as a C string literal."""
    s = s.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n')
    return f'"{s}"'


def c_float(f: float) -> str:
    return repr(float(f)) if f == f else '0.0'


def c_path(path: str) -> str:
    return c_str(os.path.normpath(path))


def scene_depsgraph(scene: bpy.types.Scene) -> bpy.types.Depsgraph:
    """Evaluated depsgraph of scene, the played scene is not always the active one."""
    if scene == bpy.context.scene:
        return bpy.context.evaluated_depsgraph_get()
    depsgraph = scene.view_layers[0].depsgraph
    depsgraph.update()
    return depsgraph


def get_viewport_region_3d() -> Optional[bpy.types.RegionView3D]:
    """Returns the active 3D viewport RegionView3D, or None if unavailable."""
    region_data = getattr(bpy.context, 'region_data', None)
    if isinstance(region_data, bpy.types.RegionView3D):
        return region_data
    area = getattr(bpy.context, 'area', None)
    if area is None or area.type != 'VIEW_3D':
        window = getattr(bpy.context, 'window', None)
        if window is None or window.screen is None:
            return None
        area = None
        for a in window.screen.areas:
            if a.type == 'VIEW_3D':
                area = a
                break
    if area is None:
        return None
    for space in area.spaces:
        if space.type == 'VIEW_3D':
            return space.region_3d
    return None


def extract_ortho(proj) -> tuple[float, float, float, float, float, float]:
    """Extracts (left, right, bottom, top, near, far) from an OpenGL ortho projection matrix."""
    left = -(1.0 + proj[0][3]) / proj[0][0]
    right = (1.0 - proj[0][3]) / proj[0][0]
    bottom = -(1.0 + proj[1][3]) / proj[1][1]
    top = (1.0 - proj[1][3]) / proj[1][1]
    near = (1.0 + proj[2][3]) / proj[2][2]
    far = -(1.0 - proj[2][3]) / proj[2][2]
    return left, right, bottom, top, near, far


class SceneExporter:
    """Writes the meshes and the build script of a scene."""

    def __init__(self, scene: bpy.types.Scene, out_dir: str, web: Optional[bool] = None):
        self.scene = scene
        self.out_dir = out_dir
        self.shaders_dir = os.path.join(out_dir, 'shaders')
        self.shader_target = arm.utils.get_shader_target(web=web)
        self.depsgraph = scene_depsgraph(scene)
        wrd = bpy.data.worlds['Arm']
        self.use_viewport_camera = not state.is_export and wrd.arm_play_camera != 'Scene'
        self.renderer = getattr(wrd, 'arm_renderer', 'Rasterized')
        self.aa_mode = getattr(wrd, 'arm_aa', 'SMAA')
        self.supersample = float(getattr(wrd, 'arm_supersample', '1.0'))
        self.shadowmap_size = int(getattr(wrd, 'arm_shadowmap_size', '2048'))
        self.filter_textures = getattr(wrd, 'arm_filter_textures', True)
        self.frustum_culling = getattr(wrd, 'arm_frustum_culling', True)
        self.ssao = getattr(wrd, 'arm_ssao', True)
        self.ssao_strength = float(getattr(wrd, 'arm_ssao_strength', 1.0))
        self.bloom = getattr(wrd, 'arm_bloom', False)
        self.bloom_strength = float(getattr(wrd, 'arm_bloom_strength', 1.0))
        self.vignette = float(getattr(wrd, 'arm_vignette', 0.0))
        self.grain = float(getattr(wrd, 'arm_grain', 0.0))
        self.camera_name: Optional[str] = None
        self.camera_ortho: Optional[tuple[float, float, float, float]] = None
        self.camera_parents: list[tuple[str, str, tuple[float, ...]]] = []  # (child, parent, local tr) involving the camera
        self.world_state: Optional[tuple[float, float, int, int, int]] = None  # (strength, angle, r, g, b)
        self.materials: list[Optional[bpy.types.Material]] = []
        self.material_users: dict[bpy.types.Material, list[bpy.types.Object]] = {}
        for bobject in scene.objects:
            if bobject.type == 'MESH' and getattr(bobject, 'arm_export', True):
                for slot in bobject.material_slots:
                    if slot.material is not None:
                        self.material_users.setdefault(slot.material, []).append(bobject)
        self.default_material = -1
        self.mat_shaders: dict[int, str] = {}  # material_index -> shader name
        self.shader_files: list[tuple[str, str]] = []  # (script_key, path) of packed Kong .shader files
        self.shader_defs: list[str] = []  # armory_shader_add() / _const / _tex / _elem calls
        self.shader_assigns: list[tuple[str, str]] = []  # (object_name, shader_name) pairs
        self.imported_assets: set[str] = set()
        self.start_sounds: list[tuple[str, bool]] = []  # (filename, loop)
        self.scripts: list[tuple[str, str]] = []  # (name, path) of included trait scripts
        self.traits: list[str] = []  # trait_add() / trait_add_scene() calls
        self.anims: list[str] = []  # armory_anim_add() / armory_anim_add_key() calls
        self.clips: list[tuple[str, float]] = []  # (object_name, fps) for skinned clips
        self.skin_actions: dict[str, list[tuple[str, int, int]]] = {}  # object_name -> [(action_name, start, end), ...]
        self.bone_attachments: list[str] = []  # armory_attach_bone() calls for BONE-parented objects
        self.lights: list[str] = []  # armory_light_add() calls
        self.submeshes: list[tuple[str, str]] = []  # (parent_name, submesh_name) pairs
        self.used_names: set[str] = {o.name for o in scene.objects}
        self.skinned_objects: set[str] = {
            o.name for o in scene.objects
            if o.type == 'MESH' and getattr(o, 'arm_export', True) and io_export_arm.is_animated_skinned(o)
        }
        self.armature_meshes: dict[str, bpy.types.Object] = {}
        for o in scene.objects:
            if o.name in self.skinned_objects:
                arm_obj = o.find_armature()
                if arm_obj is not None and arm_obj.name not in self.armature_meshes:
                    self.armature_meshes[arm_obj.name] = o
        self.lines: list[str] = []  # main() body of build.c

    # Assets (images, envmaps, sounds)

    def resolve_image(self, image: bpy.types.Image) -> Optional[tuple[str, str]]:
        """Returns (abs_path, filename) for image, unpacking to out_dir/textures if needed."""
        if image is None:
            return None
        filepath = bpy.path.abspath(image.filepath, library=image.library)
        if image.packed_file is None and filepath != '' and os.path.isfile(filepath):
            return os.path.normpath(filepath), os.path.basename(filepath)
        tex_dir = os.path.join(self.out_dir, 'textures')
        os.makedirs(tex_dir, exist_ok=True)
        filename = os.path.basename(filepath) if filepath != '' else arm.utils.safestr(image.name) + '.png'
        if '.' not in filename:
            filename += '.png'
        dest = os.path.join(tex_dir, filename)
        if image.packed_file is not None:
            with open(dest, 'wb') as f:
                f.write(image.packed_file.data)
            return dest, filename
        try:
            image.save_render(dest, scene=self.scene)
            return dest, filename
        except Exception as e:
            log.warn(f'Image "{image.name}": could not export ({e})')
            return None

    def import_image_asset(self, image: bpy.types.Image, hdr_as_envmap: bool = False) -> Optional[str]:
        resolved = self.resolve_image(image)
        if resolved is None:
            return None
        path, filename = resolved
        key = ('env:' if hdr_as_envmap else 'tex:') + path
        if key not in self.imported_assets:
            self.imported_assets.add(key)
            self.lines.append(f'\tscript_import_asset({c_path(path)}, {1 if hdr_as_envmap else 0});')
        return filename

    def resolve_sound(self, sound: bpy.types.Sound) -> Optional[tuple[str, str]]:
        """Returns (abs_path, filename) for sound, unpacking to out_dir/sounds if needed."""
        if sound is None:
            return None
        filepath = bpy.path.abspath(sound.filepath, library=sound.library)
        if sound.packed_file is None and filepath != '' and os.path.isfile(filepath):
            return os.path.normpath(filepath), os.path.basename(filepath)
        if sound.packed_file is not None:
            snd_dir = os.path.join(self.out_dir, 'sounds')
            os.makedirs(snd_dir, exist_ok=True)
            filename = os.path.basename(filepath) if filepath != '' else arm.utils.safestr(sound.name) + '.wav'
            dest = os.path.join(snd_dir, filename)
            with open(dest, 'wb') as f:
                f.write(sound.packed_file.data)
            return dest, filename
        log.warn(f'Sound "{sound.name}": file "{filepath}" not found')
        return None

    # Meshes

    def export_meshes(self) -> dict[str, list[tuple[str, int]]]:
        """Writes the meshes of the scene into scene.arm, returns `(mesh_data_name, mat_slot)` parts per object."""
        return io_export_arm.export_meshes(self.scene, self.depsgraph, scene_path(), self.skin_actions)

    # World

    def export_world(self):
        exported = arm_world.export_world(self.scene.world, self.out_dir)
        if exported is None:
            return
        key = 'env:' + exported.hdr_path
        if key not in self.imported_assets:
            self.imported_assets.add(key)
            self.lines.append(f'\tscript_import_asset({c_path(exported.hdr_path)}, 1);')
        r, g, b = (arm_world.linear_to_srgb_u8(c) for c in exported.color)
        self.world_state = (exported.strength, 0.0, r, g, b)
        self.lines.append(
            f'\tset_world({c_float(exported.strength)}, 0.0, ui_color({r}, {g}, {b}, 255), 1);'
        )

    # Materials

    def material_index(self, bobject: bpy.types.Object, slot_idx: int = 0) -> int:
        mat = None
        if 0 <= slot_idx < len(bobject.material_slots):
            mat = bobject.material_slots[slot_idx].material
        if mat is None:
            for slot in bobject.material_slots:
                if slot.material is not None:
                    mat = slot.material
                    break
        if mat is None:
            # Blender's default surface, instead of the paint layers of the project
            if self.default_material < 0:
                self.default_material = len(self.materials)
                self.materials.append(None)
                self.lines.append('\tbegin_material("Default", 0.8, 0.8, 0.8, 1.0, 0.5, 0.0, 0.0);')
                self.lines.append('\tend_material();')
            return self.default_material
        if mat not in self.materials:
            mat_idx = len(self.materials)
            self.materials.append(mat)
            self.export_material(mat, mat_idx)
            return mat_idx
        return self.materials.index(mat)

    def find_linked_image(self, inp: bpy.types.NodeSocket) -> Optional[tuple[bpy.types.Image, int, int, float, float]]:
        """Traces a Principled BSDF socket to an image texture node.

        Returns (image, tex_output_socket, color_space, scale_x, scale_y) or None.
        color_space matches TEX_IMAGE button 1: 0 Auto, 1 Linear, 2 sRGB.
        """
        if inp is None or not inp.is_linked:
            return None
        link = inp.links[0]
        node = link.from_node
        from_socket = link.from_socket
        if node.type == 'NORMAL_MAP':
            col_in = node.inputs.get('Color')
            if col_in is not None and col_in.is_linked:
                link = col_in.links[0]
                node = link.from_node
                from_socket = link.from_socket
        if node.type == 'TEX_IMAGE' and node.image is not None:
            tex_out = 1 if from_socket.name == 'Alpha' else 0
            cs = node.image.colorspace_settings.name.lower()
            color_space = 1 if ('non-color' in cs or 'linear' in cs or 'raw' in cs) else 0
            sx, sy = 1.0, 1.0
            vec_in = node.inputs.get('Vector')
            if vec_in is not None and vec_in.is_linked and vec_in.links[0].from_node.type == 'MAPPING':
                map_node = vec_in.links[0].from_node
                scl_in = map_node.inputs.get('Scale')
                if scl_in is not None and not scl_in.is_linked:
                    sx, sy = float(scl_in.default_value[0]), float(scl_in.default_value[1])
            return node.image, tex_out, color_space, sx, sy
        return None

    def export_material(self, mat: bpy.types.Material, mat_idx: int):
        # Parse Blender material node tree into Kong .shader, validate with amake, and pack into game.arm
        if mat.node_tree is not None:
            mat_users = {mat: self.material_users.get(mat, [])}
            _, sdata, _, bind_textures, shader_paths = make_shader.build(
                mat, mat_users,
                out_dir=self.shaders_dir,
                target=self.shader_target,
                rpasses=['mesh'],
            )
            shader_path = shader_paths.get('mesh')
            if shader_path is not None:
                contexts = sdata.get().get('shader_datas', [{}])[0].get('contexts', [])
                if contexts:
                    con = contexts[0]
                    shader_name = arm.utils.safesrc(arm.utils.asset_name(mat))
                    script_key = f'shaders/{os.path.basename(shader_path)}'
                    if (script_key, shader_path) not in self.shader_files:
                        self.shader_files.append((script_key, shader_path))
                    self.mat_shaders[mat_idx] = shader_name
                    self.shader_defs.append(f'\tms = armory_shader_add({c_str(shader_name)}, {c_str(script_key)});')
                    for c in con.get('constants', []):
                        if c.get('link') is not None:
                            self.shader_defs.append(
                                f'\tarmory_shader_add_const(ms, {c_str(c["name"])}, {c_str(c["type"])}, {c_str(c["link"])});'
                            )
                    tex_by_name = {t['name']: t for t in bind_textures.get('mesh', [])}
                    for tu in con.get('texture_units', []):
                        tname = tu['name']
                        tentry = tex_by_name.get(tname)
                        asset_name = ''
                        if tentry is not None:
                            tpath = tentry.get('filepath')
                            if tpath and os.path.isfile(tpath):
                                tpath = os.path.normpath(tpath)
                                key = 'tex:' + tpath
                                if key not in self.imported_assets:
                                    self.imported_assets.add(key)
                                    self.lines.append(f'\tscript_import_asset({c_path(tpath)}, 0);')
                                asset_name = tentry.get('asset_name', os.path.basename(tpath))
                        self.shader_defs.append(f'\tarmory_shader_add_tex(ms, {c_str(tname)}, {c_str(asset_name)});')
                    for elem in con.get('vertex_elements', []):
                        self.shader_defs.append(f'\tarmory_shader_add_elem(ms, {c_str(elem["name"])});')

        base = list(mat.diffuse_color)
        roughness = mat.roughness
        metallic = mat.metallic
        emission = 0.0
        tex_links: list[tuple[str, int, int, int, float, float]] = []  # (filename, out_socket, tex_out, color_space, sx, sy)
        if mat.node_tree is not None:
            bsdf = None
            for node in mat.node_tree.nodes:
                if node.type == 'BSDF_PRINCIPLED':
                    bsdf = node
                    break
            if bsdf is not None:
                # Map Principled BSDF inputs to OUTPUT_MATERIAL_PBR sockets
                socket_map = [
                    ('Base Color', 0, False),
                    ('Alpha', 1, True),
                    ('Roughness', 3, True),
                    ('Metallic', 4, True),
                    ('Normal', 5, True),
                    ('Emission Color', 6, False),
                ]
                linked_names: set[str] = set()
                for bsdf_name, out_idx, force_linear in socket_map:
                    inp = bsdf.inputs.get(bsdf_name)
                    if inp is None or not inp.is_linked:
                        continue
                    found = self.find_linked_image(inp)
                    if found is not None:
                        img, tex_out, color_space, sx, sy = found
                        filename = self.import_image_asset(img, hdr_as_envmap=False)
                        if filename is not None:
                            if force_linear and color_space == 0:
                                color_space = 1
                            tex_links.append((filename, out_idx, tex_out, color_space, sx, sy))
                            linked_names.add(bsdf_name)

                def value(name, default):
                    inp = bsdf.inputs.get(name)
                    if inp is None or inp.is_linked:
                        return default
                    return inp.default_value

                base = list(value('Base Color', base))
                base[3] = value('Alpha', 1.0)
                roughness = value('Roughness', roughness)
                metallic = value('Metallic', metallic)
                emission_color = value('Emission Color', (0, 0, 0, 1))
                emission_strength = value('Emission Strength', 0.0)
                if 'Emission Color' in linked_names:
                    emission = emission_strength
                else:
                    emission = emission_strength * max(emission_color[0], emission_color[1], emission_color[2])
            else:
                for node in mat.node_tree.nodes:
                    if node.type == 'BSDF_DIFFUSE':
                        col_in = node.inputs.get('Color')
                        if col_in is not None:
                            if col_in.is_linked:
                                found = self.find_linked_image(col_in)
                                if found is not None:
                                    img, tex_out, color_space, sx, sy = found
                                    filename = self.import_image_asset(img, hdr_as_envmap=False)
                                    if filename is not None:
                                        tex_links.append((filename, 0, tex_out, color_space, sx, sy))
                            else:
                                base = list(col_in.default_value)
                        rough_in = node.inputs.get('Roughness')
                        if rough_in is not None and not rough_in.is_linked:
                            roughness = max(0.85, float(rough_in.default_value))
                        else:
                            roughness = 0.85
                        metallic = 0.0
                        break
                    elif node.type == 'EMISSION':
                        col_in = node.inputs.get('Color')
                        if col_in is not None and not col_in.is_linked:
                            base = list(col_in.default_value)
                        str_in = node.inputs.get('Strength')
                        strength = float(str_in.default_value) if (str_in is not None and not str_in.is_linked) else 1.0
                        emission = strength * max(base[0], base[1], base[2])
                        roughness = 0.5
                        metallic = 0.0
                        break
        args = ', '.join(c_float(f) for f in (base[0], base[1], base[2], base[3], roughness, metallic, emission))
        self.lines.append(f'\tbegin_material({c_str(arm.utils.asset_name(mat))}, {args});')
        for idx, (filename, out_idx, tex_out, color_space, sx, sy) in enumerate(tex_links):
            self.lines.append(f'\tadd_material_tex({c_str(filename)}, {out_idx}, {tex_out}, {color_space}, {c_float(idx * 220.0)}, {c_float(sx)}, {c_float(sy)});')
        self.lines.append('\tend_material();')

    # Objects

    def local_transform(self, bobject: bpy.types.Object, parent: Optional[str]):
        # Relative to the exported parent (uses world-space delta when an Armature parent was skipped)
        if parent is not None:
            if bobject.parent is not None and bobject.parent.name == parent and bobject.parent_type == 'OBJECT':
                matrix = bobject.matrix_local
            else:
                parent_obj = self.scene.objects.get(parent)
                matrix = parent_obj.matrix_world.inverted_safe() @ bobject.matrix_world if parent_obj is not None else bobject.matrix_world
        else:
            matrix = bobject.matrix_world
        return matrix.decompose()

    def record_camera_parent(self, child: str, parent: str, bobject: bpy.types.Object, unit_scale: bool = False):
        loc, rot, scale = self.local_transform(bobject, parent)
        sx, sy, sz = (1.0, 1.0, 1.0) if unit_scale else (scale.x, scale.y, scale.z)
        self.camera_parents.append((child, parent, (loc.x, loc.y, loc.z, rot.x, rot.y, rot.z, rot.w, sx, sy, sz)))

    def export_transform(self, bobject: bpy.types.Object, target: str, parent: Optional[str]):
        loc, rot, scale = self.local_transform(bobject, parent)
        args = ', '.join(c_float(f) for f in (loc.x, loc.y, loc.z, rot.x, rot.y, rot.z, rot.w, scale.x, scale.y, scale.z))
        self.lines.append(f'\tset_transform({target}, {args});')

    def unique_object_name(self, base: str) -> str:
        name = base
        idx = 1
        while name in self.used_names:
            name = f'{base}_{idx}'
            idx += 1
        self.used_names.add(name)
        return name

    def export_mesh_object(self, bobject: bpy.types.Object, parent: Optional[str]) -> Optional[list[str]]:
        """Exports a mesh object (splitting multi-material meshes into primary + sub-mesh children).

        Returns the list of child sub-mesh names (empty for single-material meshes), or None if skipped.
        """
        name = bobject.name
        parts = self.mesh_parts.get(name)
        if not parts:
            log.warn(f'Object "{name}" has no faces, skipped')
            return None

        primary_mesh, primary_slot = parts[0]
        mat = self.material_index(bobject, primary_slot)
        self.lines.append(f'\tadd_mesh({c_str(name)}, {c_str(primary_mesh)}, {mat});')
        if mat in self.mat_shaders:
            self.shader_assigns.append((name, self.mat_shaders[mat]))
        target = f'armory_get_object({c_str(name)})'
        if parent is not None and parent == self.camera_name:
            self.record_camera_parent(name, parent, bobject)
            self.export_transform(bobject, target, None)
        else:
            if parent is not None:
                self.lines.append(f'\tobject_set_parent({target}, armory_get_object({c_str(parent)}));')
            self.export_transform(bobject, target, parent)

        hidden = not bobject.visible_get() or bobject.hide_render or not getattr(bobject, 'arm_spawn', True)
        if hidden:
            self.lines.append(f'\t{target}->visible = 0;')

        sub_names: list[str] = []
        if len(parts) > 1:
            # Preserve the full unsplit local bounding box on the primary object for box/sphere physics
            dx = abs(bobject.bound_box[6][0] - bobject.bound_box[0][0])
            dy = abs(bobject.bound_box[6][1] - bobject.bound_box[0][1])
            dz = abs(bobject.bound_box[6][2] - bobject.bound_box[0][2])
            self.lines.append(f'\tset_dim({target}, {c_float(dx)}, {c_float(dy)}, {c_float(dz)});')

            for sub_mesh, sub_slot in parts[1:]:
                sub_name = self.unique_object_name(f'{name}__mat{sub_slot}')
                sub_mat = self.material_index(bobject, sub_slot)
                self.lines.append(f'\tadd_mesh({c_str(sub_name)}, {c_str(sub_mesh)}, {sub_mat});')
                if sub_mat in self.mat_shaders:
                    self.shader_assigns.append((sub_name, self.mat_shaders[sub_mat]))
                sub_target = f'armory_get_object({c_str(sub_name)})'
                self.lines.append(f'\tobject_set_parent({sub_target}, {target});')
                self.lines.append(f'\tset_transform({sub_target}, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0, 1.0);')
                if hidden:
                    self.lines.append(f'\t{sub_target}->visible = 0;')
                self.submeshes.append((name, sub_name))
                sub_names.append(sub_name)
        if name in self.skinned_objects:
            fps = float(self.scene.render.fps) / float(self.scene.render.fps_base or 1.0)
            self.clips.append((name, fps))
            for sub_name in sub_names:
                self.clips.append((sub_name, fps))
        return sub_names

    def export_camera(self, bobject: bpy.types.Object, parent: Optional[str]):
        render = self.scene.render
        proj = bobject.calc_matrix_camera(
            self.depsgraph,
            x=render.resolution_x,
            y=render.resolution_y,
            scale_x=render.pixel_aspect_x,
            scale_y=render.pixel_aspect_y)
        cam = bobject.data
        if cam.type == 'ORTHO' and proj[0][0] != 0.0 and proj[1][1] != 0.0 and proj[2][2] != 0.0:
            left, right, bottom, top, _, _ = extract_ortho(proj)
            self.camera_ortho = (left, right, bottom, top)
            fov = 0.85
        else:
            fov = 2.0 * math.atan(1.0 / proj[1][1])
        if parent is not None:
            self.record_camera_parent(bobject.name, parent, bobject, unit_scale=True)
        loc, rot, _ = bobject.matrix_world.decompose()
        culling = 1 if (self.frustum_culling and getattr(cam, 'arm_frustum_culling', True)) else 0
        args = ', '.join(c_float(f) for f in (loc.x, loc.y, loc.z, rot.x, rot.y, rot.z, rot.w, fov, cam.clip_start, cam.clip_end))
        self.lines.append(f'\tset_camera({args}, {culling});')

    def export_viewport_camera(self):
        """Sets the player camera from Blender's 3D viewport and attaches WalkNavigation."""
        fov = 0.85
        near = 0.1
        far = 100.0
        loc = (0.0, 0.0, 0.0)
        rot = (0.0, 0.0, 0.0, 1.0)
        region_3d = get_viewport_region_3d()
        if region_3d is not None:
            matrix = region_3d.view_matrix.inverted_safe()
            l, r, _ = matrix.decompose()
            loc = (l.x, l.y, l.z)
            rot = (r.x, r.y, r.z, r.w)
            proj = region_3d.window_matrix
            if region_3d.is_perspective:
                if proj[1][1] != 0.0:
                    fov = 2.0 * math.atan(1.0 / proj[1][1])
            elif proj[0][0] != 0.0 and proj[1][1] != 0.0 and proj[2][2] != 0.0:
                left, right, bottom, top, near, far = extract_ortho(proj)
                self.camera_ortho = (left, right, bottom, top)
        culling = 1 if self.frustum_culling else 0
        args = ', '.join(c_float(f) for f in (*loc, *rot, fov, near, far))
        self.lines.append(f'\tset_camera({args}, {culling});')
        self.lines.append('\tarmory_set_camera_name("DefaultCamera");')
        self.camera_name = 'DefaultCamera'

        script = 'trait/WalkNavigation.c'
        path = os.path.join(arm.utils.get_sdk_path(), 'sources', 'trait', 'WalkNavigation.c')
        if os.path.isfile(path):
            if (script, path) not in self.scripts:
                self.scripts.append((script, path))
            self.traits.append('\tt = trait_add("DefaultCamera", "WalkNavigation", WalkNavigation_init);')
        else:
            log.warn(f'Viewport camera: trait script "{path}" not found')

    def export_light(self, bobject: bpy.types.Object, parent: Optional[str]) -> Optional[str]:
        light = bobject.data
        if light is None:
            return None
        type_map = {'POINT': 0, 'SUN': 1, 'SPOT': 2, 'AREA': 3}
        ltype = type_map.get(light.type)
        if ltype is None:
            log.warn(f'Light "{bobject.name}" of type {light.type} is not supported')
            return None

        name = bobject.name
        target = f'armory_get_object({c_str(name)})'
        self.lines.append(f'\tadd_empty({c_str(name)});')
        if parent is not None and parent == self.camera_name:
            self.record_camera_parent(name, parent, bobject)
            self.export_transform(bobject, target, None)
        else:
            if parent is not None:
                self.lines.append(f'\tobject_set_parent({target}, armory_get_object({c_str(parent)}));')
            self.export_transform(bobject, target, parent)

        hidden = not bobject.visible_get() or bobject.hide_render or not getattr(bobject, 'arm_spawn', True)
        if hidden:
            self.lines.append(f'\t{target}->visible = 0;')

        r, g, b = float(light.color[0]), float(light.color[1]), float(light.color[2])
        if getattr(light, 'use_temperature', False):
            tc = getattr(light, 'temperature_color', None)
            if tc is not None:
                r *= float(tc[0])
                g *= float(tc[1])
                b *= float(tc[2])
        exposure = float(getattr(light, 'exposure', 0.0))
        energy = max(0.0, float(light.energy)) * (2.0 ** exposure)
        radius = float(getattr(light, 'angle', 0.00918)) if ltype == 1 else max(0.01, float(getattr(light, 'shadow_soft_size', 0.1)))
        spot_size = float(getattr(light, 'spot_size', math.pi * 0.25))
        spot_blend = float(getattr(light, 'spot_blend', 0.15))
        cutoff = float(light.cutoff_distance) if getattr(light, 'use_custom_distance', False) else 0.0
        size_x = float(getattr(light, 'size', 1.0))
        shape = getattr(light, 'shape', 'SQUARE')
        size_y = float(getattr(light, 'size_y', size_x)) if shape in ('RECTANGLE', 'ELLIPSE') else size_x
        use_shadow = 1 if getattr(light, 'use_shadow', True) else 0

        args = ', '.join(c_float(v) for v in (r, g, b, energy, radius, spot_size, spot_blend, cutoff, size_x, size_y))
        self.lights.append(f'\tarmory_light_add({c_str(name)}, {ltype}, {args}, {use_shadow});')
        return name

    def export_speaker(self, bobject: bpy.types.Object):
        speaker = bobject.data
        if speaker is None or speaker.sound is None:
            return
        resolved = self.resolve_sound(speaker.sound)
        if resolved is None:
            return
        path, filename = resolved
        key = 'snd:' + path
        if key not in self.imported_assets:
            self.imported_assets.add(key)
            self.lines.append(f'\tscript_import_asset({c_path(path)}, 0);')
        if getattr(speaker, 'arm_play_on_start', False):
            self.start_sounds.append((filename, getattr(speaker, 'arm_loop', False)))

    def export_physics(self, bobject: bpy.types.Object, sub_names: Optional[list[str]] = None):
        rb = bobject.rigid_body
        if rb is None:
            return
        mass = rb.mass if (rb.type == 'ACTIVE' and rb.enabled and not rb.kinematic) else 0.0
        if rb.collision_shape == 'SPHERE':
            shape = PHYSICS_SHAPE_SPHERE
        elif mass == 0.0 and (rb.collision_shape in ('MESH', 'CONVEX_HULL') or min(bobject.dimensions) < 1e-4):
            shape = PHYSICS_SHAPE_MESH  # Static only (and flat planes)
        else:
            shape = PHYSICS_SHAPE_BOX
        self.lines.append(f'\tset_physics({c_str(bobject.name)}, {shape}, {c_float(mass)});')
        if shape == PHYSICS_SHAPE_MESH and sub_names:
            for sub_name in sub_names:
                self.lines.append(f'\tset_physics({c_str(sub_name)}, {PHYSICS_SHAPE_MESH}, 0.0);')

    def export_animation(self, bobject: bpy.types.Object):
        anim = bobject.animation_data
        if anim is None or anim.action is None:
            return
        action = anim.action
        fcurves = []
        if hasattr(action, 'fcurves'):
            fcurves = list(action.fcurves)
        elif hasattr(action, 'layers'):
            for layer in action.layers:
                for strip in layer.strips:
                    for bag in strip.channelbags:
                        fcurves.extend(bag.fcurves)
        tracks: dict[tuple[str, int], object] = {}
        frames_set: set[float] = set()
        for fc in fcurves:
            if fc.data_path in ('location', 'rotation_euler', 'scale') and len(fc.keyframe_points) >= 2:
                tracks[(fc.data_path, fc.array_index)] = fc
                for kp in fc.keyframe_points:
                    frames_set.add(float(kp.co[0]))
        if not tracks or len(frames_set) < 2:
            return
        f_start = min(frames_set)
        f_end = max(frames_set)
        if f_end <= f_start:
            return
        fps = float(self.scene.render.fps) / float(self.scene.render.fps_base or 1.0)
        # Sample curve uniformly + explicit keyframes to preserve Bezier easing and >180deg rotations
        steps = min(60, max(2, int(round((f_end - f_start) / 4.0))))
        for i in range(steps + 1):
            frames_set.add(f_start + (f_end - f_start) * (i / steps))
        sample_frames = sorted(frames_set)
        base_loc = list(bobject.location)
        base_rot = list(bobject.rotation_euler)
        base_scl = list(bobject.scale)
        self.anims.append(
            f'\ta = armory_anim_add({c_str(bobject.name)}, {c_float(fps)}, {c_float(f_start)}, {c_float(f_end)});'
        )
        for f in sample_frames:
            loc = [tracks[('location', i)].evaluate(f) if ('location', i) in tracks else base_loc[i] for i in range(3)]
            rot = [tracks[('rotation_euler', i)].evaluate(f) if ('rotation_euler', i) in tracks else base_rot[i] for i in range(3)]
            scl = [tracks[('scale', i)].evaluate(f) if ('scale', i) in tracks else base_scl[i] for i in range(3)]
            args = ', '.join(c_float(v) for v in (f, loc[0], loc[1], loc[2], rot[0], rot[1], rot[2], scl[0], scl[1], scl[2]))
            self.anims.append(f'\tarmory_anim_add_key(a, {args});')

    def export_traits(self, owner, object_name: Optional[str]):
        wrd = bpy.data.worlds['Arm']
        owner_label = f'Scene "{owner.name}"' if object_name is None else f'Object "{owner.name}"'
        for item in owner.arm_traitlist:
            if not item.enabled_prop or item.class_name_prop == '':
                continue
            if item.type_prop == 'Bundled Script':
                script = 'trait/' + item.class_name_prop + '.c'
                path = os.path.join(arm.utils.get_sdk_path(), 'sources', 'trait', item.class_name_prop + '.c')
            elif item.type_prop == 'C Script':
                package = arm.utils.safestr(wrd.arm_project_package)
                script = (package + '.' + item.class_name_prop).replace('.', '/') + '.c'
                path = os.path.join(arm.utils.get_fp(), 'Sources', *script.split('/'))
            else:
                log.warn(f'{owner_label}: {item.type_prop} traits are not supported')
                continue
            if not os.path.isfile(path):
                log.warn(f'{owner_label}: trait script "{path}" not found, the trait is not ported to C yet')
                continue
            name = item.class_name_prop.split('.')[-1]
            if (script, path) not in self.scripts:
                self.scripts.append((script, path))
            if object_name is None:
                self.traits.append(f'\tt = trait_add_scene({c_str(name)}, {name}_init);')
            else:
                self.traits.append(f'\tt = trait_add({c_str(object_name)}, {c_str(name)}, {name}_init);')
            for prop in item.arm_traitpropslist:
                value = prop.get_value()
                if isinstance(value, list):
                    value = ','.join(str(v) for v in value)
                elif isinstance(value, bool):
                    value = 'true' if value else 'false'
                self.traits.append(f'\ttrait_set_prop(t, {c_str(prop.name)}, {c_str(str(value))});')

    def export_bone_attachment(self, bobject: bpy.types.Object) -> Optional[str]:
        """If bobject is bone-parented to an animated armature, binds it to that armature's skinned mesh."""
        arm_obj = bobject.parent
        if arm_obj is None or arm_obj.type != 'ARMATURE' or bobject.parent_type != 'BONE' or bobject.parent_bone == '':
            return None
        skin_obj = self.armature_meshes.get(arm_obj.name)
        if skin_obj is None:
            return None
        bone = arm_obj.data.bones.get(bobject.parent_bone)
        if bone is None:
            return None
        ad = arm_obj.animation_data
        arm_actions = io_export_arm.collect_armature_actions(arm_obj)
        prev_frame = self.scene.frame_current
        prev_action = ad.action if ad is not None else None
        prev_slot = getattr(ad, 'action_slot', None) if ad is not None else None
        prev_use_nla = ad.use_nla if ad is not None else True
        try:
            if arm_actions and ad is not None:
                first_act, first_slot = arm_actions[0]
                f_start = int(round(first_act.frame_range[0]))
                ad.use_nla = False
                ad.action = first_act
                if hasattr(ad, 'action_slot'):
                    if first_slot is not None:
                        ad.action_slot = first_slot
                    elif ad.action_slot is None and hasattr(first_act, 'slots') and len(first_act.slots) > 0:
                        ad.action_slot = first_act.slots[0]
            else:
                f_start = int(self.scene.frame_start)
            self.scene.frame_set(f_start)
            pb = arm_obj.pose.bones.get(bobject.parent_bone)
            m_mesh_to_arm = arm_obj.matrix_world.inverted_safe() @ skin_obj.matrix_world
            m_arm_to_mesh = m_mesh_to_arm.inverted_safe()
            m_bone_f0 = m_arm_to_mesh @ (pb.matrix @ bone.matrix_local.inverted_safe()) @ m_mesh_to_arm
            m_child_f0 = skin_obj.matrix_world.inverted_safe() @ bobject.matrix_world
            m_rest = m_bone_f0.inverted_safe() @ m_child_f0
        finally:
            if ad is not None:
                ad.action = prev_action
                if prev_action is not None and hasattr(ad, 'action_slot'):
                    ad.action_slot = prev_slot
                ad.use_nla = prev_use_nla
            self.scene.frame_set(prev_frame)
        loc, rot, scale = m_rest.decompose()
        args = ', '.join(c_float(f) for f in (loc.x, loc.y, loc.z, rot.x, rot.y, rot.z, rot.w, scale.x, scale.y, scale.z))
        self.bone_attachments.append(
            f'\tarmory_attach_bone({c_str(bobject.name)}, {c_str(skin_obj.name)}, {c_str(bobject.parent_bone)}, {args});'
        )
        return skin_obj.name

    def export_object(self, bobject: bpy.types.Object, parent: Optional[str]):
        if not getattr(bobject, 'arm_export', True):
            return
        bone_parent = self.export_bone_attachment(bobject)
        if bone_parent is not None:
            parent = bone_parent
        exported = None
        if bobject.type == 'MESH':
            sub_names = self.export_mesh_object(bobject, parent)
            if sub_names is not None:
                exported = bobject.name
                if getattr(bobject, 'arm_spawn', True):
                    self.export_physics(bobject, sub_names)
        elif bobject.type == 'EMPTY':
            exported = bobject.name
            target = f'armory_get_object({c_str(bobject.name)})'
            self.lines.append(f'\tadd_empty({c_str(bobject.name)});')
            if parent is not None and parent == self.camera_name:
                self.record_camera_parent(bobject.name, parent, bobject)
                self.export_transform(bobject, target, None)
            else:
                if parent is not None:
                    self.lines.append(f'\tobject_set_parent({target}, armory_get_object({c_str(parent)}));')
                self.export_transform(bobject, target, parent)
        elif bobject.type == 'CAMERA' and bobject == self.scene.camera and not self.use_viewport_camera:
            self.export_camera(bobject, parent)
            self.lines.append(f'\tarmory_set_camera_name({c_str(bobject.name)});')
            self.camera_name = bobject.name
            exported = bobject.name
        elif bobject.type == 'LIGHT':
            exported = self.export_light(bobject, parent)
        elif bobject.type == 'SPEAKER':
            self.export_speaker(bobject)
        elif bobject.type == 'ARMATURE':
            pass  # Skinned children export with their armature via scene.arm SKIN blobs
        elif bobject.type != 'CAMERA':
            log.warn(f'Object "{bobject.name}" of type {bobject.type} is not supported by the ArmorBlend player yet')
        if exported is not None:
            if bobject.name not in self.skinned_objects:
                self.export_animation(bobject)
            self.export_traits(bobject, exported)
        child_parent = exported if exported is not None and bobject.type in ('MESH', 'EMPTY', 'CAMERA', 'LIGHT') else (parent if bobject.type == 'ARMATURE' else None)
        children = [c for c in bobject.children if c.name in self.scene.objects]
        if bobject.type == 'ARMATURE':
            # Export skinned meshes before BONE-parented children so the parent mesh exists first
            children.sort(key=lambda c: 0 if c.name in self.skinned_objects else 1)
        for child in children:
            self.export_object(child, child_parent)

    # Build / play scripts

    def export_scene(self):
        self.mesh_parts = self.export_meshes()
        if self.skinned_objects:
            self.lines.append('\tscene_skins = any_map_get(armpack_decode_to_map(data_get_blob(scene_path)), "mesh_skins");')
        self.export_world()
        for bobject in self.scene.objects:
            if bobject.parent is None:
                self.export_object(bobject, None)
        if self.use_viewport_camera:
            self.export_viewport_camera()
        elif self.scene.camera is None:
            log.warn(f'Scene "{self.scene.name}" has no camera')
        self.export_traits(self.scene, None)
        if self.renderer == 'Rasterized' and self.aa_mode == 'SMAA':
            sdk_assets = os.path.join(arm.utils.get_sdk_path(), 'assets')
            for lut in ('smaa_area.png', 'smaa_search.png'):
                lut_path = os.path.join(sdk_assets, lut)
                if os.path.isfile(lut_path):
                    key = 'tex:' + lut_path
                    if key not in self.imported_assets:
                        self.imported_assets.add(key)
                        self.lines.append(f'\tscript_import_asset({c_path(lut_path)}, 0);')
                else:
                    log.warn(f'SMAA lookup texture "{lut_path}" not found')

    def game_body(self) -> str:
        renderer_map = {'Rasterized': 0, 'Path-Traced': 1}
        aa_map = {'None': 0, 'SMAA': 1, 'TAA': 2}
        body = [
            '\tarmory_init();',
            f'\tarmory_set_renderer({renderer_map.get(self.renderer, 0)});',
            f'\tarmory_set_aa({aa_map.get(self.aa_mode, 1)});',
            f'\tarmory_set_supersample({c_float(self.supersample)});',
            f'\tarmory_set_shadow_size({self.shadowmap_size});',
            f'\tarmory_set_filter_textures({1 if self.filter_textures else 0});',
            f'\tarmory_set_frustum_culling({1 if self.frustum_culling else 0});',
            f'\tarmory_set_ssao({1 if self.ssao else 0}, {c_float(self.ssao_strength)});',
            f'\tarmory_set_bloom({1 if self.bloom else 0}, {c_float(self.bloom_strength)});',
            f'\tarmory_set_vignette({c_float(self.vignette)});',
            f'\tarmory_set_grain({c_float(self.grain)});',
        ]
        if self.world_state is not None:
            strength, angle, r, g, b = self.world_state
            body.append(f'\tarmory_set_world({c_float(strength)}, {c_float(angle)}, ui_color({r}, {g}, {b}, 255));')
        if self.camera_name is not None:
            body.append(f'\tarmory_set_camera_name({c_str(self.camera_name)});')
        for child_name, parent_name, tr in self.camera_parents:
            args = ', '.join(c_float(v) for v in tr)
            body.append(f'\tarmory_set_parent({c_str(child_name)}, {c_str(parent_name)}, {args});')
        if self.camera_ortho is not None:
            args = ', '.join(c_float(v) for v in self.camera_ortho)
            body.append(f'\tarmory_set_camera_ortho({args});')
        for parent_name, sub_name in self.submeshes:
            body.append(f'\tarmory_register_submesh({c_str(parent_name)}, {c_str(sub_name)});')
        if len(self.anims) > 0:
            body.append('\tint a;')
            body.extend(self.anims)
        for clip_obj, clip_fps in self.clips:
            body.append(f'\tarmory_clip_add({c_str(clip_obj)}, {c_float(clip_fps)});')
        for skin_obj, actions in self.skin_actions.items():
            for act_name, s, e in actions:
                body.append(f'\tarmory_clip_add_action({c_str(skin_obj)}, {c_str(act_name)}, {s}, {e});')
            if len(actions) > 1:
                _, s0, e0 = actions[0]
                body.append(f'\tarmory_clip_play(armory_get_object({c_str(skin_obj)}), {s0}, {e0}, 1.0);')
        body.extend(self.bone_attachments)
        body.extend(self.lights)
        if len(self.shader_defs) > 0:
            body.append('\tint ms;')
            body.extend(self.shader_defs)
        for obj_name, sh_name in self.shader_assigns:
            body.append(f'\tarmory_shader_assign({c_str(obj_name)}, {c_str(sh_name)});')
        if len(self.traits) > 0:
            body.append('\ttrait_t *t;')
            body.extend(self.traits)
        body.append('\tarmory_start();')
        if len(self.start_sounds) > 0:
            body.append('\tvoid *snd;')
            for filename, loop in self.start_sounds:
                body.append(f'\tsnd = script_get_sound({c_str(filename)});')
                body.append(f'\tif (snd != NULL) {{ audio_play(snd, {1 if loop else 0}); }}')
        return '\n'.join(body)

    def export(self) -> str:
        self.export_scene()
        sdk_sources = os.path.join(arm.utils.get_sdk_path(), 'sources')

        main_path = os.path.join(self.out_dir, 'main.c')
        self.write_main(main_path)
        self.lines.append(f'\tadd_script("main.c", {c_path(main_path)});')
        self.lines.append(f'\tadd_script("armory.c", {c_path(os.path.join(sdk_sources, "armory.c"))});')
        for script, path in self.scripts:
            self.lines.append(f'\tadd_script({c_str(script)}, {c_path(path)});')
        for script_key, shader_path in self.shader_files:
            self.lines.append(f'\tadd_script({c_str(script_key)}, {c_path(shader_path)});')

        build_path = os.path.join(self.out_dir, 'build.c')
        with open(build_path, 'w', encoding='utf-8') as f:
            f.write(
                BUILD_SCRIPT
                .replace('$HELPERS', SCENE_HELPERS)
                .replace('$OUT_PATH', c_path(game_path()))
                .replace('$SCENE_PATH', c_path(scene_path()))
                .replace('$MAIN', '\n'.join(self.lines))
            )
        return build_path

    def write_main(self, path: str):
        includes = ['#include "armory.c"'] + [f'#include "{script}"' for script, _ in self.scripts]
        with open(path, 'w', encoding='utf-8') as f:
            f.write('// Generated by Armory, starts the game\n\n')
            f.write('\n'.join(includes) + '\n\n')
            f.write('void main() {\n')
            f.write(self.game_body() + '\n')
            f.write('}\n')


SCENE_HELPERS = '''char        *scene_path  = $SCENE_PATH;
any_array_t *materials   = NULL;
any_map_t   *scene_skins = NULL;
char        *import_name = NULL;
char        *import_mesh = NULL;

// Leading fields of raw_mesh_t, the importer fills the ones script_make_raw_mesh() leaves out
typedef struct armory_raw_mesh {
	i16_array_t *posa;
	i16_array_t *nora;
	i16_array_t *texa;
	i16_array_t *texa1;
	i16_array_t *cola;
	u32_array_t *inda;
	int          vertex_count;
	int          index_count;
	float        scale_pos;
	float        scale_tex;
	char        *name;
} armory_raw_mesh_t;

i16_array_t *copy_values(mesh_data_t *md, char *attrib) {
	vertex_array_t *va = mesh_data_get_vertex_array(md, attrib);
	return va != NULL ? i16_array_create_from_array(va->values) : NULL;
}

// Mesh importer for .arm files, imports mesh data import_mesh of scene.arm as object import_name
void *import_arm(char *path) {
	if (scene_skins != NULL) {
		buffer_t *skin = any_map_get(scene_skins, import_mesh);
		if (skin != NULL) {
			armory_raw_mesh_t *raw = ops_skin_raw_mesh(u8_array_create_from_array(skin));
			if (raw != NULL) {
				raw->name = import_name;
			}
			return raw;
		}
	}
	mesh_data_t *md = data_get_mesh(path, import_mesh);
	if (md == NULL) {
		return NULL;
	}
	// Copied, the imported object owns its arrays
	armory_raw_mesh_t *raw = script_make_raw_mesh(import_name, copy_values(md, "pos"), copy_values(md, "nor"), u32_array_create_from_array(md->index_array), md->scale_pos);
	raw->texa              = copy_values(md, "tex");
	raw->texa1             = copy_values(md, "tex1");
	raw->cola              = copy_values(md, "col");
	raw->scale_tex         = md->scale_tex;
	return raw;
}

void set_transform(object_t *o, float lx, float ly, float lz, float rx, float ry, float rz, float rw, float sx, float sy, float sz) {
	if (o == NULL) {
		return;
	}
	transform_t *t = o->transform;
	t->loc.x       = lx;
	t->loc.y       = ly;
	t->loc.z       = lz;
	t->rot.x       = rx;
	t->rot.y       = ry;
	t->rot.z       = rz;
	t->rot.w       = rw;
	t->scale.x     = sx;
	t->scale.y     = sy;
	t->scale.z     = sz;
	transform_build_matrix(t);
}

void set_dim(object_t *o, float dx, float dy, float dz) {
	if (o == NULL) {
		return;
	}
	transform_t *t = o->transform;
	t->dim.x       = dx;
	t->dim.y       = dy;
	t->dim.z       = dz;
	t->has_dim     = 1;
	t->measured    = 1;
}

void set_camera(float lx, float ly, float lz, float rx, float ry, float rz, float rw, float fov, float near, float far, int frustum_culling) {
	camera_object_t *cam = script_get_camera();
	set_transform(cam->base, lx, ly, lz, rx, ry, rz, rw, 1.0, 1.0, 1.0);
	cam->data->fov             = fov;
	cam->data->near_plane      = near;
	cam->data->far_plane       = far;
	cam->data->frustum_culling = frustum_culling != 0;
	camera_object_build_proj(cam, -1.0);
	camera_object_build_mat(cam);
}

float world_strength = 1.0;
float world_angle    = 0.0;
int   world_color    = 0;
int   world_has_env  = 0;

void apply_world() {
	world_data_t *w = script_get_world();
	if (w != NULL) {
		w->color    = world_color;
		w->strength = world_strength;
	}
	context_t *ctx = script_get_context();
	if (ctx != NULL) {
		ctx->envmap_angle = world_angle;
		ctx->ddirty       = 2;
	}
}

void set_world(float strength, float angle, int color, int has_env) {
	world_strength = strength;
	world_angle    = angle;
	world_color    = color;
	world_has_env  = has_env;
	apply_world();
}

void begin_material(char *name, float r, float g, float b, float a, float roughness, float metallic, float emission) {
	slot_material_t *m = script_material_create(name);
	script_material_set(m);
	ui_node_t *out = script_material_get_node("OUTPUT_MATERIAL_PBR");
	script_material_set_color(out, 1, 0, r, g, b, 1.0);
	script_material_set_float(out, 1, 1, a);
	script_material_set_float(out, 1, 3, roughness);
	script_material_set_float(out, 1, 4, metallic);
	script_material_set_float(out, 1, 6, emission);
	any_array_push(materials, m);
}

void add_material_tex(char *asset_name, int out_socket, int tex_out_socket, int color_space, float y, float sx, float sy) {
	int idx = script_asset_index(asset_name);
	if (idx < 0) {
		printf("Armory: texture asset '%s' not found", asset_name);
		return;
	}
	ui_node_t *out = script_material_get_node("OUTPUT_MATERIAL_PBR");
	ui_node_t *tex = script_material_create_node_at("TEX_IMAGE", -320.0, y);
	script_material_set_button(tex, 0, idx);
	script_material_set_button(tex, 1, color_space);
	if (sx != 1.0 || sy != 1.0) {
		ui_node_t *tc  = script_material_create_node_at("TEX_COORD", -760.0, y);
		ui_node_t *map = script_material_create_node_at("MAPPING", -540.0, y);
		script_material_set_vector(map, 1, 3, sx, sy, 1.0);
		script_material_connect(tc, 2, map, 0);
		script_material_connect(map, 0, tex, 0);
	}
	script_material_connect(tex, tex_out_socket, out, out_socket);
}

void end_material() {
	script_material_update();
}

void add_empty(char *name) {
	object_t *o = script_shape_add("empty");
	if (o == NULL) {
		printf("Armory: could not add empty %s", name);
		return;
	}
	script_object_set_name(o, name);
}

void add_mesh(char *name, char *mesh, int material) {
	import_name = name;
	import_mesh = mesh;
	script_append_mesh(scene_path);
	object_t *o = script_get_object(name);
	if (o == NULL) {
		printf("Armory: could not import %s", name);
		return;
	}
	if (material >= 0) {
		script_object_set_material(o, materials->buffer[material]);
	}
}

void set_physics(char *name, int shape, float mass) {
	object_t *o = script_get_object(name);
	if (o != NULL) {
		script_physics_set_shape(o, shape);
		script_physics_set_mass(o, mass);
	}
}'''


BUILD_SCRIPT = '''// Generated by Armory, builds the project played by `ArmorBlend --player`
// ArmorBlend --background --nowindow --player --script build.c

char *out_path = $OUT_PATH;

$HELPERS

void add_script(char *name, char *path) {
	buffer_t *b = script_load_blob(path);
	if (b == NULL) {
		printf("Armory: could not read %s", path);
		return;
	}
	project_t *p = script_get_project();
	string_array_push(p->script_names, name);
	string_array_push(p->script_datas, sys_buffer_to_string(b));
}

// Same lookup as armory.c, the camera is not a project object while building
char *armory_camera_name = "";
void armory_set_camera_name(char *name) {
	armory_camera_name = name;
}
object_t *armory_get_object(char *name) {
	if (string_equals(name, armory_camera_name)) {
		return script_get_camera()->base;
	}
	return script_get_object(name);
}

void wait_saved() {
	if (iron_file_exists(out_path)) {
		script_quit();
	}
}

void main() {
	script_project_new();
	object_t *placeholder = script_get_object("Tessellated");
	materials             = any_array_create(0);
	project_t *p          = script_get_project();
	p->script_names       = string_array_create(0);
	p->script_datas       = string_array_create(0);
	script_register_mesh("arm", import_arm);

$MAIN

	// Drop the default mesh of a new project
	if (script_get_mesh_objects()->length > 1) {
		script_object_remove(placeholder);
	}
	else {
		placeholder->visible = 0;
	}

	script_unregister_mesh("arm");
	if (world_has_env) {
		script_notify_on_next_frame(apply_world);
	}
	// Textures and other assets go into the project, the browser player only gets this file
	script_set_pack_assets(1);
	project_filepath_set(out_path);
	project_save(0);
	script_notify_on_update(wait_saved);
}
'''


def armorblend_path() -> str:
    return arm.utils.get_armorblend_path()


def web_runtime_dir() -> str:
    """Pre-built wasm + WebGPU player of ArmorBlend in the SDK."""
    return os.path.join(arm.utils.get_sdk_path(), 'bin', 'web')


WEB_RUNTIME_FILES = ['start.js', 'start.wasm', 'worker.js', 'audio_worklet.js']


def build_cmd(build_path: str) -> list[str]:
    return [armorblend_path(), '--background', '--nowindow', '--player', '--script', build_path]


def play_cmd() -> list[str]:
    return [armorblend_path(), '--player', game_path()]


def export(web: Optional[bool] = None) -> Optional[str]:
    """Exports the active scene, returns the path of the generated build script."""
    scene = arm.utils.get_active_scene()
    out_dir = player_dir()
    os.makedirs(out_dir, exist_ok=True)
    for path in (game_path(), scene_path()):
        if os.path.isfile(path):
            os.remove(path)
    try:
        return SceneExporter(scene, out_dir, web=web).export()
    except Exception as e:
        log.error(f'Export failed: {e}')
        traceback.print_exc()
        return None


def build(done, web: Optional[bool] = None):
    """Exports the active scene and builds game.arm, then calls done()."""
    from arm import make

    if not os.path.isfile(armorblend_path()):
        log.error(f'ArmorBlend not found at "{armorblend_path()}"')
        return

    profile_time = time.time()
    log.clear(clear_warnings=True, clear_errors=True)

    build_path = export(web=web)
    if build_path is None:
        return

    def build_done():
        # In background mode run_proc() blocks and calls this before proc_build is set
        stopped = state.proc_build is None and not bpy.app.background
        state.proc_build = None
        state.redraw_ui = True
        if stopped:
            return
        # The build script quits once the project is saved, errors leave no project behind
        if not os.path.isfile(game_path()):
            log.error('Build failed, check console')
            return
        log.info('Finished in {:0.3f}s'.format(time.time() - profile_time))
        done()

    state.proc_build = None
    proc = make.run_proc(build_cmd(build_path), build_done)
    if not bpy.app.background:
        state.proc_build = proc


def play(web: bool = False):
    """Builds the active scene into game.arm and starts the player."""
    state.is_export = False
    build(lambda: run(web), web=web)


def run(web: bool = False):
    """Starts the player with the last built project."""
    from arm import make

    if not os.path.isfile(game_path()):
        log.error('Nothing to play, build the project first')
        return
    log.clear()
    if web:
        run_web()
    else:
        state.proc_play = make.run_proc(play_cmd(), make.play_done)


# Browser

WEB_INDEX = '''<!DOCTYPE html>
<html lang="en">
<head>
	<meta charset="UTF-8">
	<meta name="viewport" content="width=device-width, initial-scale=1">
	<title>$TITLE</title>
	<style>
		body, html {
			margin: 0;
			padding: 0;
			width: 100%;
			height: 100%;
			overflow: hidden;
			background-color: #000;
			font-family: system-ui, sans-serif;
		}
		#iron {
			display: block;
			width: 100vw;
			height: 100vh;
		}
		#message {
			display: none;
			position: fixed;
			inset: 0;
			align-items: center;
			justify-content: center;
			color: #fff;
			text-align: center;
		}
	</style>
</head>
<body>
	<canvas id="iron" tabindex="0"></canvas>
	<div id="message"></div>
	<script>
		// ArmorBlend plays start.arm in the player mode
		window.iron_before_start = (async () => {
			let message = null;
			if (!navigator.gpu || !(await navigator.gpu.requestAdapter())) {
				message = "This browser does not support WebGPU or it is disabled.";
			}
			else if (!window.crossOriginIsolated) {
				message = "The page has to be served with the Cross-Origin-Opener-Policy: same-origin and Cross-Origin-Embedder-Policy: require-corp headers.";
			}
			if (message) {
				let el = document.getElementById("message");
				el.textContent = message;
				el.style.display = "flex";
				return new Promise(() => {}); // Do not start
			}
		})();
	</script>
	<script src="start.js"></script>
</body>
</html>
'''

WEB_README = '''Built with Armory, plays in the ArmorBlend player (wasm + WebGPU).

The page needs a server which sends these headers, required for the shared wasm memory:
  Cross-Origin-Opener-Policy: same-origin
  Cross-Origin-Embedder-Policy: require-corp
'''

# Headers files of static hosts (Netlify, Cloudflare Pages)
WEB_HEADERS = '''/*
  Cross-Origin-Opener-Policy: same-origin
  Cross-Origin-Embedder-Policy: require-corp
'''


def write_web(dest: str) -> bool:
    """Writes the browser player with the built game into dest."""
    import shutil

    runtime = web_runtime_dir()
    missing = [f for f in WEB_RUNTIME_FILES if not os.path.isfile(os.path.join(runtime, f))]
    if len(missing) > 0:
        log.error(f'Web player files {", ".join(missing)} not found in "{runtime}"')
        return False
    os.makedirs(dest, exist_ok=True)
    for f in WEB_RUNTIME_FILES:
        shutil.copyfile(os.path.join(runtime, f), os.path.join(dest, f))
    shutil.copyfile(game_path(), os.path.join(dest, 'start.arm'))
    wrd = bpy.data.worlds['Arm']
    title = wrd.arm_project_name if wrd.arm_project_name != '' else arm.utils.blend_name()
    title = title.replace('&', '&amp;').replace('<', '&lt;')
    with open(os.path.join(dest, 'index.html'), 'w', encoding='utf-8') as f:
        f.write(WEB_INDEX.replace('$TITLE', title))
    with open(os.path.join(dest, 'readme.txt'), 'w', encoding='utf-8') as f:
        f.write(WEB_README)
    with open(os.path.join(dest, '_headers'), 'w', encoding='utf-8') as f:
        f.write(WEB_HEADERS)
    return True


def web_dir() -> str:
    return os.path.join(player_dir(), 'web')


WEB_SERVER_PORT = 8040
web_server = None  # (server, directory)


def serve_web(directory: str, port: int, do_log: bool):
    """Serves directory on localhost with the headers the wasm player needs."""
    import functools
    import http.server
    import threading

    global web_server
    if web_server is not None:
        if web_server[1] == directory:
            return
        web_server[0].shutdown()
        web_server[0].server_close()
        web_server = None

    class Handler(http.server.SimpleHTTPRequestHandler):
        extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, '.wasm': 'application/wasm', '.js': 'text/javascript'}

        def end_headers(self):
            self.send_header('Cross-Origin-Opener-Policy', 'same-origin')
            self.send_header('Cross-Origin-Embedder-Policy', 'require-corp')
            self.send_header('Cache-Control', 'no-store')
            super().end_headers()

        def log_message(self, format, *args):
            if do_log:
                print(format % args)

    class Server(http.server.ThreadingHTTPServer):
        allow_reuse_address = True
        daemon_threads = True

    server = Server(('localhost', port), functools.partial(Handler, directory=directory))
    threading.Thread(target=server.serve_forever, name='armory_web_server', daemon=True).start()
    web_server = (server, directory)


def run_web():
    """Opens the built game in the browser."""
    import re
    import webbrowser
    from string import Template

    dest = web_dir()
    if not write_web(dest):
        return
    port = WEB_SERVER_PORT
    try:
        serve_web(dest, port, True)
    except OSError as e:
        log.error(f'Could not serve the game on port {port}: {e}')
        return
    url = f'http://localhost:{port}/index.html'
    log.info(f'Playing at {url}')

    # Custom browser command, as for the previous html5 runtime
    envcmd = os.environ.get('ARMORY_PLAY_HTML5', '')
    if envcmd != '':
        from arm import make
        cmd = re.split(' +', Template(envcmd).safe_substitute({'host': 'localhost', 'port': port, 'url': url, 'path': dest, 'dir': dest}))
        state.proc_play = make.run_proc(cmd, make.play_done)
    else:
        webbrowser.open(url)


def publish_dir(item) -> str:
    """Folder the exporter item publishes to."""
    platform = 'web' if item.arm_project_platform == 'web' else arm.utils.get_os()
    return os.path.join(arm.utils.get_fp_build(), 'publish', platform)


def write_native(dest: str) -> bool:
    """Writes the ArmorBlend player of this platform into dest, it plays the start.arm next to it."""
    import shutil

    wrd = bpy.data.worlds['Arm']
    name = arm.utils.safestr(wrd.arm_project_name if wrd.arm_project_name != '' else arm.utils.blend_name())
    os.makedirs(dest, exist_ok=True)
    if arm.utils.get_os() == 'mac':
        import plistlib
        import re
        import subprocess

        app_src = arm.utils.get_armorblend_app_path()
        if not os.path.isdir(app_src):
            log.error(f'ArmorBlend.app not found at "{app_src}"')
            return False
        app_dst = os.path.join(dest, name + '.app')
        shutil.copytree(app_src, app_dst, symlinks=True)

        plist_path = os.path.join(app_dst, 'Contents', 'Info.plist')
        if os.path.isfile(plist_path):
            with open(plist_path, 'rb') as f:
                plist = plistlib.load(f)
            plist['CFBundleName'] = name
            plist['CFBundleDisplayName'] = name
            pkg = arm.utils.safestr(wrd.arm_project_package)
            bundle_pkg = re.sub(r'[^A-Za-z0-9.-]', '-', pkg) or 'com.armory3d'
            bundle_name = re.sub(r'[^A-Za-z0-9.-]', '-', name) or 'ArmorBlend'
            plist['CFBundleIdentifier'] = f'{bundle_pkg}.{bundle_name}'
            with open(plist_path, 'wb') as f:
                plistlib.dump(plist, f)

        exe_path = os.path.join(app_dst, 'Contents', 'MacOS', 'ArmorBlend')
        if os.path.isfile(exe_path):
            os.chmod(exe_path, 0o755)

        out_dir = os.path.join(app_dst, 'Contents', 'Resources', 'out')
        os.makedirs(out_dir, exist_ok=True)
        shutil.copyfile(game_path(), os.path.join(out_dir, 'start.arm'))

        res = subprocess.run(['codesign', '--force', '--deep', '--sign', '-', app_dst], capture_output=True, text=True)
        if res.returncode != 0:
            log.warn(f'codesign failed for "{app_dst}": {(res.stdout + res.stderr).strip()}')
        return True

    if arm.utils.get_os() == 'win':
        name += '.exe'
    binary = os.path.join(dest, name)
    shutil.copyfile(armorblend_path(), binary)
    if arm.utils.get_os() != 'win':
        os.chmod(binary, 0o755)
    shutil.copyfile(game_path(), os.path.join(dest, 'start.arm'))
    return True


def publish(item, package: bool = True):
    """Builds the scene of the exporter item, with package also writes the player into publish_dir()."""
    from arm import make

    def done():
        if not package:
            log.info(f'Built {game_path()}')
            return
        dest = publish_dir(item)
        if os.path.isdir(dest):
            import shutil
            shutil.rmtree(dest, onerror=make.remove_readonly)
        written = write_web(dest) if item.arm_project_platform == 'web' else write_native(dest)
        if written:
            log.info(f'Published to {dest}')

    state.is_export = True
    build(done, web=(item.arm_project_platform == 'web'))
