import bpy
from bpy.props import *

import arm
import arm.utils

if arm.is_reload(__name__):
    arm.utils = arm.reload_module(arm.utils)
else:
    arm.enable_reload(__name__)

# Armory version
arm_version = '2026.12'
arm_commit = '$Id: 6b2644d47db169cedd95593497cc283207d23a74 $'


def set_project_name(self, value):
    value = arm.utils.safestr(value)
    if len(value) > 0:
        self['arm_project_name'] = value
    else:
        self['arm_project_name'] = arm.utils.blend_name()


def get_project_name(self):
    return self.get('arm_project_name', arm.utils.blend_name())


def set_project_package(self, value):
    value = arm.utils.safestr(value).replace('.', '_')
    if (len(value) > 0) and (not value.isdigit()) and (not value[0].isdigit()):
        self['arm_project_package'] = value


def get_project_package(self):
    return self.get('arm_project_package', 'arm')


class ArmScriptNameItem(bpy.types.PropertyGroup):
    """Item of the script name lists. Collections can't use the bare
    PropertyGroup type, its name is read-only since Blender 5.3."""
    pass


def init_properties():
    # Project & player settings (stored on the 'Arm' world)
    bpy.types.World.arm_version = StringProperty(name="Version", description="Armory SDK version", default="")
    bpy.types.World.arm_commit = StringProperty(name="Version Commit", description="Armory SDK version commit", default="")
    bpy.types.World.arm_project_name = StringProperty(name="Name", description="Exported project name", default="", set=set_project_name, get=get_project_name)
    bpy.types.World.arm_project_package = StringProperty(name="Package", description="Package name for scripts", default="arm", set=set_project_package, get=get_project_package)
    bpy.types.World.arm_runtime = EnumProperty(
        items=[('ArmorBlend', 'ArmorBlend', 'Play in the ArmorBlend player'),
               ('Browser', 'Browser', 'Play in the ArmorBlend web player (wasm + WebGPU)')],
        name="Runtime", description="Runtime to use when launching the game", default='ArmorBlend')
    bpy.types.World.arm_play_camera = EnumProperty(
        items=[('Scene', 'Scene', 'Scene'),
               ('Viewport', 'Viewport', 'Viewport')],
        name="Camera", description="Camera to use when playing", default='Scene')
    bpy.types.World.arm_play_scene = PointerProperty(name="Scene", description="Scene to launch", type=bpy.types.Scene)
    bpy.types.World.arm_renderer = EnumProperty(
        items=[('Rasterized', 'Rasterized', 'Deferred rasterized renderer'),
               ('Path-Traced', 'Path-Traced', 'Hardware ray-traced path tracer')],
        name="Renderer", description="Rendering backend", default='Rasterized')
    bpy.types.World.arm_aa = EnumProperty(
        items=[('None', 'None', 'No anti-aliasing'),
               ('SMAA', 'SMAA', 'Subpixel Morphological Anti-Aliasing'),
               ('TAA', 'TAA', 'Temporal Anti-Aliasing')],
        name="Anti-Aliasing", description="Anti-aliasing mode", default='SMAA')
    bpy.types.World.arm_supersample = EnumProperty(
        items=[('0.25', '0.25x', '0.25x render resolution'),
               ('0.5', '0.5x', '0.5x render resolution'),
               ('1.0', '1.0x', '1.0x native resolution'),
               ('1.5', '1.5x', '1.5x supersampling'),
               ('2.0', '2.0x', '2.0x supersampling'),
               ('4.0', '4.0x', '4.0x supersampling')],
        name="Super Sample", description="Render resolution multiplier", default='1.0')
    bpy.types.World.arm_shadowmap_size = EnumProperty(
        items=[('512', '512', '512x512 shadowmap'),
               ('1024', '1024', '1024x1024 shadowmap'),
               ('2048', '2048', '2048x2048 shadowmap'),
               ('4096', '4096', '4096x4096 shadowmap')],
        name="Shadowmap Resolution", description="Shadowmap texture resolution", default='2048')
    bpy.types.World.arm_filter_textures = BoolProperty(
        name="Filter Textures", description="Use linear filtering for textures", default=True)
    bpy.types.World.arm_frustum_culling = BoolProperty(
        name="Frustum Culling", description="Perform camera frustum culling", default=True)
    bpy.types.World.arm_ssao = BoolProperty(
        name="SSAO", description="Screen-Space Ambient Occlusion", default=True)
    bpy.types.World.arm_ssao_strength = FloatProperty(
        name="SSAO Strength", description="Strength of Screen-Space Ambient Occlusion", default=1.0, min=0.0, max=4.0, soft_max=2.0)
    bpy.types.World.arm_bloom = BoolProperty(
        name="Bloom", description="Enable bloom post-processing effect", default=False)
    bpy.types.World.arm_bloom_strength = FloatProperty(
        name="Bloom Strength", description="Strength of bloom effect", default=1.0, min=0.0, max=4.0, soft_max=2.0)
    bpy.types.World.arm_vignette = FloatProperty(
        name="Vignette", description="Strength of vignette darkening around screen edges", default=0.0, min=0.0, max=2.0, soft_max=1.0)
    bpy.types.World.arm_grain = FloatProperty(
        name="Noise Grain", description="Strength of film noise grain effect", default=0.0, min=0.0, max=1.0, soft_max=0.5)
    bpy.types.World.arm_scripts_list = CollectionProperty(type=ArmScriptNameItem)
    bpy.types.World.arm_bundled_scripts_list = CollectionProperty(type=ArmScriptNameItem)

    # Object settings
    bpy.types.Object.arm_export = BoolProperty(name="Export", description="Export object data", default=True, override={'LIBRARY_OVERRIDABLE'})
    bpy.types.Object.arm_spawn = BoolProperty(name="Spawn", description="Visible when the scene starts", default=True, override={'LIBRARY_OVERRIDABLE'})

    # Camera settings
    bpy.types.Camera.arm_frustum_culling = BoolProperty(name="Frustum Culling", description="Perform frustum culling for this camera", default=True)

    # Speaker settings
    bpy.types.Speaker.arm_play_on_start = BoolProperty(name="Play on Start", description="Play this sound automatically", default=False)
    bpy.types.Speaker.arm_loop = BoolProperty(name="Loop", description="Loop this sound", default=False)

    create_wrd()


def create_wrd():
    if 'Arm' not in bpy.data.worlds:
        wrd = bpy.data.worlds.new('Arm')
        wrd.use_fake_user = True  # Store data world object, add fake user to keep it alive
        wrd.arm_version = arm_version
        wrd.arm_commit = arm_commit


def init_properties_on_load():
    if 'Arm' not in bpy.data.worlds:
        init_properties()
    arm.utils.fetch_script_names()


def register():
    bpy.utils.register_class(ArmScriptNameItem)
    init_properties()
    arm.utils.fetch_bundled_script_names()


def unregister():
    del bpy.types.World.arm_scripts_list
    del bpy.types.World.arm_bundled_scripts_list
    bpy.utils.unregister_class(ArmScriptNameItem)
