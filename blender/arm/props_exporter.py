import os

import bpy
from bpy.types import Menu, UIList
from bpy.props import *

import arm
import arm.player
import arm.utils

if arm.is_reload(__name__):
    arm.player = arm.reload_module(arm.player)
    arm.utils = arm.reload_module(arm.utils)
else:
    arm.enable_reload(__name__)


class ArmExporterListItem(bpy.types.PropertyGroup):
    name: StringProperty(
        name="Name",
        description="A name for this preset",
        default="Preset")

    arm_project_scene: PointerProperty(
        name="Scene",
        description="Scene to load when launching",
        type=bpy.types.Scene)

    arm_project_platform: EnumProperty(
        items=[('native', 'This Platform', 'The ArmorBlend player of this platform, with the game next to it'),
               ('web', 'Web', 'The ArmorBlend web player, wasm + WebGPU')],
        name="Platform", default='native', description='Platform of the published player')


class ARM_UL_ExporterList(UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        custom_icon = 'DOT'
        if self.layout_type in {'DEFAULT', 'COMPACT'}:
            row = layout.row()
            row.prop(item, "name", text="", emboss=False, icon=custom_icon)
            col = row.column()
            col.alignment = 'RIGHT'
            col.label(text='Web' if item.arm_project_platform == 'web' else 'ArmorBlend')
        elif self.layout_type in {'GRID'}:
            layout.alignment = 'CENTER'
            layout.label(text="", icon=custom_icon)


class ArmExporterListNewItem(bpy.types.Operator):
    bl_idname = "arm_exporterlist.new_item"
    bl_label = "Add a new preset"

    def execute(self, context):
        wrd = bpy.data.worlds['Arm']
        wrd.arm_exporterlist.add()
        wrd.arm_exporterlist_index = len(wrd.arm_exporterlist) - 1
        wrd.arm_exporterlist[-1].arm_project_scene = context.scene
        return {'FINISHED'}


class ArmExporterListDeleteItem(bpy.types.Operator):
    bl_idname = "arm_exporterlist.delete_item"
    bl_label = "Delete selected preset"

    @classmethod
    def poll(cls, context):
        wrd = bpy.data.worlds['Arm']
        return len(wrd.arm_exporterlist) > 0

    def execute(self, context):
        wrd = bpy.data.worlds['Arm']
        index = wrd.arm_exporterlist_index
        wrd.arm_exporterlist.remove(index)
        if index > 0:
            index -= 1
        wrd.arm_exporterlist_index = index
        return {'FINISHED'}


class ArmExporterListMoveItem(bpy.types.Operator):
    bl_idname = "arm_exporterlist.move_item"
    bl_label = "Move preset in the list"
    direction: EnumProperty(
        items=(('UP', 'Up', ""),
               ('DOWN', 'Down', "")))

    def execute(self, context):
        wrd = bpy.data.worlds['Arm']
        index = wrd.arm_exporterlist_index
        list_length = len(wrd.arm_exporterlist) - 1
        if self.direction == 'UP':
            new_index = max(0, index - 1)
        elif self.direction == 'DOWN':
            new_index = min(list_length, index + 1)
        else:
            return {'CANCELLED'}
        wrd.arm_exporterlist.move(index, new_index)
        wrd.arm_exporterlist_index = new_index
        return {'FINISHED'}


class ArmExporterSpecialsMenu(Menu):
    bl_label = "More"
    bl_idname = "ARM_MT_ExporterListSpecials"

    def draw(self, context):
        self.layout.operator("arm.exporter_open_folder")


class ArmoryExporterOpenFolderButton(bpy.types.Operator):
    """Open published folder"""
    bl_idname = 'arm.exporter_open_folder'
    bl_label = 'Open Folder'

    def execute(self, context):
        wrd = bpy.data.worlds['Arm']
        if len(wrd.arm_exporterlist) == 0:
            return {'CANCELLED'}
        item = wrd.arm_exporterlist[wrd.arm_exporterlist_index]
        p = arm.player.publish_dir(item)
        if os.path.exists(p):
            arm.utils.open_folder(p)
        return {'FINISHED'}


__REG_CLASSES = (
    ArmExporterListItem,
    ARM_UL_ExporterList,
    ArmExporterListNewItem,
    ArmExporterListDeleteItem,
    ArmExporterListMoveItem,
    ArmExporterSpecialsMenu,
    ArmoryExporterOpenFolderButton,
)
__reg_classes, __unreg_classes = bpy.utils.register_classes_factory(__REG_CLASSES)


def register():
    __reg_classes()
    bpy.types.World.arm_exporterlist = CollectionProperty(type=ArmExporterListItem)
    bpy.types.World.arm_exporterlist_index = IntProperty(name="Index for arm_exporterlist", default=0)


def unregister():
    del bpy.types.World.arm_exporterlist
    del bpy.types.World.arm_exporterlist_index
    __unreg_classes()
