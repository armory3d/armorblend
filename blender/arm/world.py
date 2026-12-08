"""World envmap baking and fast-path export for the ArmorBlend player.

ArmorBlend renders the world background and image-based lighting through its
world envmap pipeline (`world_pass` + prefiltered radiance/irradiance), which
takes an equirectangular Radiance `.hdr` texture via `script_import_asset(path, 1)`.

Export strategy:
- Fast path: if the world is a plain equirectangular `.hdr` Environment Texture
  connected directly to Background (no Vector transform or color nodes), pass
  the `.hdr` straight through with its Background Strength (zero bake time,
  preserves full source resolution).
- General path: render the Blender World in a temporary empty Cycles scene
  using an equirectangular panoramic camera (2048x1024 by default) into a
  cached `.hdr` file, only re-baking when the world is marked dirty or the
  cached file is missing. Every Blender world node setup (Sky Texture,
  procedural worlds, Mapping, color grading, non-HDR envmaps, solid colors,
  Mix Shader, node groups, etc.) works out of the box.
"""
from dataclasses import dataclass
import math
import os
from typing import Optional

import bpy
import numpy as np

import arm
import arm.log as log
import arm.utils

if arm.is_reload(__name__):
    log = arm.reload_module(log)
    arm.utils = arm.reload_module(arm.utils)
else:
    arm.enable_reload(__name__)

DEFAULT_ENV_WIDTH = 2048
DEFAULT_ENV_HEIGHT = 1024

# Names of worlds modified since their last bake
_dirty_worlds: set[str] = set()
_is_baking: bool = False


@dataclass
class WorldExport:
    hdr_path: str
    strength: float = 1.0
    color: tuple[float, float, float] = (0.050876, 0.050876, 0.050876)


# Dirty tracking

def mark_world_dirty(world_name: Optional[str] = None):
    """Marks a specific world (or all worlds when None) as needing a re-bake."""
    if world_name is None:
        for w in bpy.data.worlds:
            if w.name != 'Arm':
                _dirty_worlds.add(w.name)
    else:
        _dirty_worlds.add(world_name)


def is_world_dirty(world_name: str) -> bool:
    return world_name in _dirty_worlds


def clear_world_dirty(world_name: str):
    _dirty_worlds.discard(world_name)


def _node_tree_contains(tree, target_tree, visited=None) -> bool:
    if tree is None:
        return False
    if tree == target_tree:
        return True
    if visited is None:
        visited = set()
    if tree in visited:
        return False
    visited.add(tree)
    for node in tree.nodes:
        if node.type == 'GROUP' and getattr(node, 'node_tree', None) is not None:
            if _node_tree_contains(node.node_tree, target_tree, visited):
                return True
    return False


def _node_tree_uses_image(tree, target_image, visited=None) -> bool:
    if tree is None:
        return False
    if visited is None:
        visited = set()
    if tree in visited:
        return False
    visited.add(tree)
    for node in tree.nodes:
        if getattr(node, 'image', None) == target_image:
            return True
        if node.type == 'GROUP' and getattr(node, 'node_tree', None) is not None:
            if _node_tree_uses_image(node.node_tree, target_image, visited):
                return True
    return False


def on_depsgraph_update(depsgraph):
    """Marks worlds dirty when a World, its shader node tree, or a used Image changes."""
    if _is_baking:
        return
    for update in depsgraph.updates:
        id_data = getattr(update.id, 'original', update.id)
        if isinstance(id_data, bpy.types.World):
            if id_data.name != 'Arm':
                _dirty_worlds.add(id_data.name)
        elif isinstance(id_data, bpy.types.ShaderNodeTree):
            for w in bpy.data.worlds:
                if w.name != 'Arm' and _node_tree_contains(w.node_tree, id_data):
                    _dirty_worlds.add(w.name)
        elif isinstance(id_data, bpy.types.Image):
            for w in bpy.data.worlds:
                if w.name != 'Arm' and _node_tree_uses_image(w.node_tree, id_data):
                    _dirty_worlds.add(w.name)


def on_load_post():
    """Invalidates cached bakes that are older than the loaded .blend file."""
    _dirty_worlds.clear()
    blend_path = getattr(bpy.data, 'filepath', '')
    if not blend_path or not os.path.isfile(blend_path):
        return
    try:
        blend_mtime = os.path.getmtime(blend_path)
        tex_dir = os.path.join(arm.utils.get_fp_build(), 'player', 'textures')
    except Exception:
        return
    for w in bpy.data.worlds:
        if w.name == 'Arm':
            continue
        cached = baked_hdr_path(w.name, os.path.dirname(tex_dir))
        if os.path.isfile(cached):
            try:
                if blend_mtime > os.path.getmtime(cached):
                    _dirty_worlds.add(w.name)
            except OSError:
                _dirty_worlds.add(w.name)


# Plain .hdr fast path

def _follow_socket(inp: Optional[bpy.types.NodeSocket]):
    """Returns (from_node, from_socket) skipping REROUTE nodes, or (None, None)."""
    visited = set()
    while inp is not None and inp.is_linked and len(inp.links) > 0:
        link = inp.links[0]
        node = link.from_node
        if node in visited:
            return None, None
        visited.add(node)
        if node.type == 'REROUTE':
            inp = node.inputs[0] if len(node.inputs) > 0 else None
            continue
        return node, link.from_socket
    return None, None


def _find_world_output(nodes) -> Optional[bpy.types.Node]:
    fallback = None
    for node in nodes:
        if node.type == 'OUTPUT_WORLD':
            if getattr(node, 'is_active_output', True):
                return node
            if fallback is None:
                fallback = node
    return fallback


def _is_hdr_image(image: bpy.types.Image) -> tuple[bool, Optional[str]]:
    """Checks if image is a native Radiance .hdr (external file or packed bytes)."""
    filepath = bpy.path.abspath(image.filepath, library=image.library)
    if image.packed_file is None:
        if filepath != '' and os.path.isfile(filepath) and filepath.lower().endswith('.hdr'):
            return True, os.path.normpath(filepath)
        return False, None
    data = image.packed_file.data
    if filepath.lower().endswith('.hdr') or image.name.lower().endswith('.hdr') or data[:2] == b'#?':
        return True, None
    return False, None


def _try_plain_hdr_fast_path(world: bpy.types.World, out_dir: str) -> Optional[WorldExport]:
    """Fast path for `World Output <- Background <- Environment Texture (.hdr)`."""
    if world.node_tree is None:
        return None
    out_node = _find_world_output(world.node_tree.nodes)
    if out_node is None:
        return None
    surface = out_node.inputs.get('Surface')
    if surface is None and len(out_node.inputs) > 0:
        surface = out_node.inputs[0]
    bg, _ = _follow_socket(surface)
    if bg is None or bg.type != 'BACKGROUND':
        return None

    # Strength must be a plain constant (unlinked or Value node)
    str_in = bg.inputs.get('Strength')
    if str_in is None:
        strength = 1.0
    else:
        str_node, _ = _follow_socket(str_in)
        if str_node is None:
            strength = max(0.0, float(str_in.default_value))
        elif str_node.type == 'VALUE':
            strength = max(0.0, float(str_node.outputs[0].default_value))
        else:
            return None

    # Color must come directly from an equirectangular .hdr Environment Texture with default Vector
    col_in = bg.inputs.get('Color')
    tex, _ = _follow_socket(col_in)
    if tex is None or tex.type != 'TEX_ENVIRONMENT' or tex.image is None:
        return None
    if getattr(tex, 'projection', 'EQUIRECTANGULAR') != 'EQUIRECTANGULAR':
        return None
    vec_in = tex.inputs.get('Vector')
    if vec_in is not None and vec_in.is_linked:
        return None

    is_hdr, ext_path = _is_hdr_image(tex.image)
    if not is_hdr:
        return None

    if ext_path is not None:
        hdr_path = ext_path
    else:
        tex_dir = os.path.join(out_dir, 'textures')
        os.makedirs(tex_dir, exist_ok=True)
        filepath = bpy.path.abspath(tex.image.filepath, library=tex.image.library)
        base = os.path.basename(filepath) if filepath != '' else arm.utils.safestr(tex.image.name)
        stem = os.path.splitext(base)[0] if '.' in base else base
        hdr_path = os.path.join(tex_dir, (stem or 'envmap') + '.hdr')
        with open(hdr_path, 'wb') as f:
            f.write(tex.image.packed_file.data)

    return WorldExport(hdr_path=hdr_path, strength=strength, color=(1.0, 1.0, 1.0))


# Cycles equirectangular .hdr bake & solid-color fallback

def linear_to_srgb_u8(c: float) -> int:
    c = max(0.0, min(1.0, float(c)))
    s = c * 12.92 if c <= 0.0031308 else 1.055 * math.pow(c, 1.0 / 2.4) - 0.055
    return max(0, min(255, int(round(s * 255.0))))


def encode_rgbe(rgb: np.ndarray) -> np.ndarray:
    """Encodes an (H, W, 3) linear float32 RGB array into (H, W, 4) uint8 Radiance RGBE."""
    rgb = np.maximum(np.asarray(rgb, dtype=np.float32), 0.0)
    h, w, _ = rgb.shape
    rgbe = np.zeros((h, w, 4), dtype=np.uint8)
    max_c = np.max(rgb, axis=2)
    mask = max_c > 1e-32
    if np.any(mask):
        m, e = np.frexp(max_c[mask])
        scale = (m * 256.0) / max_c[mask]
        rgbe[mask, 0] = np.clip(rgb[mask, 0] * scale, 0.0, 255.0).astype(np.uint8)
        rgbe[mask, 1] = np.clip(rgb[mask, 1] * scale, 0.0, 255.0).astype(np.uint8)
        rgbe[mask, 2] = np.clip(rgb[mask, 2] * scale, 0.0, 255.0).astype(np.uint8)
        rgbe[mask, 3] = np.clip(e + 128, 0, 255).astype(np.uint8)
    return rgbe


def write_solid_hdr(filepath: str, color: tuple[float, float, float], width: int = 4, height: int = 2) -> str:
    """Fallback solid-color Radiance .hdr writer when Cycles is unavailable."""
    rgb = np.empty((height, width, 3), dtype=np.float32)
    rgb[:, :, 0] = max(0.0, float(color[0]))
    rgb[:, :, 1] = max(0.0, float(color[1]))
    rgb[:, :, 2] = max(0.0, float(color[2]))
    header = f'#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y {height} +X {width}\n'.encode('ascii')
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, 'wb') as f:
        f.write(header)
        f.write(encode_rgbe(rgb).tobytes())
    return filepath


def baked_hdr_path(world_name: str, out_dir: str) -> str:
    name = arm.utils.safestr(world_name) or 'World'
    return os.path.join(out_dir, 'textures', f'_arm_world_{name}.hdr')


def _cycles_available() -> bool:
    try:
        for cls in bpy.types.RenderEngine.__subclasses__():
            if getattr(cls, 'bl_idname', None) == 'CYCLES':
                return True
        engines = bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items
        return 'CYCLES' in engines
    except Exception:
        return True


def bake_world_hdr(world: bpy.types.World, dest: str,
                   width: int = DEFAULT_ENV_WIDTH,
                   height: int = DEFAULT_ENV_HEIGHT) -> bool:
    """Renders world into an equirectangular Radiance .hdr using Cycles."""
    global _is_baking
    if not _cycles_available():
        log.warn(f'World "{world.name}": Cycles is not available, falling back to world color')
        return False

    os.makedirs(os.path.dirname(dest), exist_ok=True)
    temp_scene = None
    cam_obj = None
    cam_data = None
    _is_baking = True
    try:
        temp_scene = bpy.data.scenes.new('_arm_world_bake')
        temp_scene.world = world

        cam_data = bpy.data.cameras.new('_arm_world_bake_cam')
        cam_data.type = 'PANO'
        pano_target = cam_data if hasattr(cam_data, 'panorama_type') else cam_data.cycles
        pano_target.panorama_type = 'EQUIRECTANGULAR'
        pano_target.latitude_min = -math.pi * 0.5
        pano_target.latitude_max = math.pi * 0.5
        pano_target.longitude_min = -math.pi
        pano_target.longitude_max = math.pi

        cam_obj = bpy.data.objects.new('_arm_world_bake_cam', cam_data)
        cam_obj.location = (0.0, 0.0, 0.0)
        cam_obj.rotation_mode = 'XYZ'
        # Aligns Cycles equirectangular projection with ArmorBlend's envmap_equirect (+X center, +Z up)
        cam_obj.rotation_euler = (math.pi * 0.5, 0.0, -math.pi * 0.5)
        temp_scene.collection.objects.link(cam_obj)
        temp_scene.camera = cam_obj

        render = temp_scene.render
        render.engine = 'CYCLES'
        render.resolution_x = width
        render.resolution_y = height
        render.resolution_percentage = 100
        render.film_transparent = False
        render.use_sequencer = False
        render.use_stamp = False
        render.use_file_extension = False
        render.image_settings.file_format = 'HDR'
        render.image_settings.color_mode = 'RGB'
        render.filepath = dest

        cycles = temp_scene.cycles
        cycles.device = 'CPU'
        cycles.samples = 1
        cycles.use_adaptive_sampling = False
        cycles.use_denoising = False
        cycles.max_bounces = 0
        cycles.diffuse_bounces = 0
        cycles.glossy_bounces = 0
        cycles.transmission_bounces = 0
        cycles.volume_bounces = 0
        cycles.transparent_max_bounces = 0

        bpy.ops.render.render(write_still=True, scene=temp_scene.name)
        return os.path.isfile(dest)
    except Exception as e:
        log.warn(f'World "{world.name}": Cycles envmap bake failed ({e}), falling back to world color')
        return False
    finally:
        if temp_scene is not None:
            bpy.data.scenes.remove(temp_scene, do_unlink=True)
        if cam_obj is not None:
            bpy.data.objects.remove(cam_obj, do_unlink=True)
        if cam_data is not None:
            bpy.data.cameras.remove(cam_data, do_unlink=True)
        _is_baking = False


def export_world(world: Optional[bpy.types.World], out_dir: str,
                 width: int = DEFAULT_ENV_WIDTH,
                 height: int = DEFAULT_ENV_HEIGHT) -> Optional[WorldExport]:
    """Exports world as a Radiance `.hdr` envmap (fast path for plain .hdr, Cycles bake otherwise)."""
    if world is None:
        return None

    fast = _try_plain_hdr_fast_path(world, out_dir)
    if fast is not None:
        clear_world_dirty(world.name)
        return fast

    dest = baked_hdr_path(world.name, out_dir)
    color = (float(world.color[0]), float(world.color[1]), float(world.color[2]))

    if is_world_dirty(world.name) or not os.path.isfile(dest):
        if not bake_world_hdr(world, dest, width=width, height=height):
            write_solid_hdr(dest, color)
        clear_world_dirty(world.name)

    return WorldExport(hdr_path=dest, strength=1.0, color=color)
