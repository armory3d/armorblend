import os
import shutil
from typing import Union

import bpy
from bpy.types import Menu
from bpy.props import *

import arm
from arm.props_traits_props import *
import arm.ui_icons as ui_icons
import arm.utils
import arm.write_data as write_data

if arm.is_reload(__name__):
    arm.props_traits_props = arm.reload_module(arm.props_traits_props)
    from arm.props_traits_props import *
    ui_icons = arm.reload_module(ui_icons)
    arm.utils = arm.reload_module(arm.utils)
    arm.write_data = arm.reload_module(arm.write_data)
else:
    arm.enable_reload(__name__)

ICON_SCRIPT = 'FILE_TEXT'
ICON_BUNDLED = ui_icons.get_id('bundle')

# Keep integer IDs (0 and 3) stable so existing .blend files continue to load
PROP_TYPES_ENUM = [
    ('C Script', 'Script', 'C script, played by the ArmorBlend player', ICON_SCRIPT, 0),
    ('Bundled Script', 'Bundled', 'Premade script with common functionality', ICON_BUNDLED, 3),
]


def update_trait_group(self, context):
    o = context.object if self.is_object else context.scene
    if o is None:
        return
    i = o.arm_traitlist_index
    if 0 <= i < len(o.arm_traitlist):
        t = o.arm_traitlist[i]
        t.name = t.class_name_prop
        # Fetch props from C script
        if t.name != '':
            if t.type_prop == 'Bundled Script':
                file_path = os.path.join(arm.utils.get_sdk_path(), 'sources', 'trait', t.name + '.c')
            else:
                wrd = bpy.data.worlds['Arm']
                pkg = arm.utils.safestr(wrd.arm_project_package)
                file_path = os.path.join(arm.utils.get_fp(), 'Sources', pkg, t.name.replace('.', os.sep) + '.c')
            if os.path.isfile(file_path):
                arm.utils.fetch_script_props(file_path)
                arm.utils.fetch_prop(o)
        # Show trait users as collections
        if self.is_object:
            for col in bpy.data.collections:
                if col.name.startswith('Trait|') and o.name in col.objects:
                    col.objects.unlink(o)
            for t in o.arm_traitlist:
                if t.name == '':
                    continue
                if 'Trait|' + t.name not in bpy.data.collections:
                    col = bpy.data.collections.new('Trait|' + t.name)
                else:
                    col = bpy.data.collections['Trait|' + t.name]
                try:
                    col.objects.link(o)
                except RuntimeError:
                    pass


class ArmTraitListItem(bpy.types.PropertyGroup):
    name: StringProperty(name="Name", description="The name of the trait", default="", override={"LIBRARY_OVERRIDABLE"})
    enabled_prop: BoolProperty(name="", description="Whether this trait is enabled", default=True, override={"LIBRARY_OVERRIDABLE"})
    is_object: BoolProperty(name="", default=True)
    type_prop: EnumProperty(name="Type", items=PROP_TYPES_ENUM)
    class_name_prop: StringProperty(name="Class", description="Trait script name", default="", update=update_trait_group, override={"LIBRARY_OVERRIDABLE"})

    arm_traitpropslist: CollectionProperty(type=ArmTraitPropListItem)
    arm_traitpropslist_index: IntProperty(name="Index for arm_traitpropslist", default=0, options={"LIBRARY_EDITABLE"}, override={"LIBRARY_OVERRIDABLE"})
    arm_traitpropswarnings: CollectionProperty(type=ArmTraitPropWarning)


class ARM_UL_TraitList(bpy.types.UIList):
    """List of traits."""
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        layout.use_property_split = False

        custom_icon = "NONE"
        custom_icon_value = 0
        if item.type_prop == "Bundled Script":
            custom_icon_value = ICON_BUNDLED
        else:
            custom_icon = ICON_SCRIPT

        if self.layout_type in {'DEFAULT', 'COMPACT'}:
            row = layout.row()
            row.separator(factor=0.1)
            row.prop(item, "enabled_prop")
            row.label(text=item.name if item.name != "" else " ", icon=custom_icon, icon_value=custom_icon_value)
        elif self.layout_type in {'GRID'}:
            layout.alignment = 'CENTER'
            layout.label(text="", icon=custom_icon, icon_value=custom_icon_value)


class ArmTraitListNewItem(bpy.types.Operator):
    bl_idname = "arm_traitlist.new_item"
    bl_label = "Add Trait"
    bl_description = "Add a new trait item to the list"

    is_object: BoolProperty(name="Is Object Trait", description="Whether this trait belongs to an object or a scene", default=False)
    type_prop: EnumProperty(name="Type", items=PROP_TYPES_ENUM)
    invoked_by_search: BoolProperty(name="", default=True)

    def invoke(self, context, event):
        wm = context.window_manager
        return wm.invoke_props_dialog(self, width=300)

    def draw(self, context):
        layout = self.layout
        if self.invoked_by_search:
            row = layout.row()
            row.prop(self, "is_object")
        row = layout.row()
        row.scale_y = 1.3
        row.prop(self, "type_prop", expand=True)

    def execute(self, context):
        obj = bpy.context.object if self.is_object else bpy.context.scene
        trait = obj.arm_traitlist.add()
        trait.is_object = self.is_object
        trait.type_prop = self.type_prop
        obj.arm_traitlist_index = len(obj.arm_traitlist) - 1
        return {'FINISHED'}


class ArmTraitListDeleteItem(bpy.types.Operator):
    """Delete the selected item from the list"""
    bl_idname = "arm_traitlist.delete_item"
    bl_label = "Remove Trait"
    bl_options = {'INTERNAL'}

    is_object: BoolProperty(name="", default=False)

    @classmethod
    def poll(cls, context):
        obj = bpy.context.object
        return obj is not None and len(obj.arm_traitlist) > 0

    def execute(self, context):
        obj = bpy.context.object
        lst = obj.arm_traitlist
        index = obj.arm_traitlist_index
        if len(lst) <= index:
            return {'FINISHED'}
        try:
            lst.remove(index)
        except TypeError as e:
            if obj.override_library is not None:
                return {'CANCELLED'}
            raise e
        update_trait_group(self, context)
        if index > 0:
            index -= 1
        obj.arm_traitlist_index = index
        return {'FINISHED'}


class ArmTraitListDeleteItemScene(bpy.types.Operator):
    """Delete the selected item from the list"""
    bl_idname = "arm_traitlist.delete_item_scene"
    bl_label = "Remove Scene Trait"
    bl_options = {'INTERNAL'}

    is_object: BoolProperty(name="", default=False)

    @classmethod
    def poll(cls, context):
        obj = bpy.context.scene
        return obj is not None and len(obj.arm_traitlist) > 0

    def execute(self, context):
        obj = bpy.context.scene
        lst = obj.arm_traitlist
        index = obj.arm_traitlist_index
        if len(lst) <= index:
            return {'FINISHED'}
        lst.remove(index)
        if index > 0:
            index -= 1
        obj.arm_traitlist_index = index
        return {'FINISHED'}


class ArmTraitListMoveItem(bpy.types.Operator):
    """Move an item in the list"""
    bl_idname = "arm_traitlist.move_item"
    bl_label = "Move Trait"
    bl_options = {'INTERNAL'}

    direction: EnumProperty(
        items=(('UP', 'Up', ""),
               ('DOWN', 'Down', "")))
    is_object: BoolProperty(name="", default=False)

    def execute(self, context):
        obj = bpy.context.object if self.is_object else bpy.context.scene
        index = obj.arm_traitlist_index
        list_length = len(obj.arm_traitlist) - 1
        if self.direction == 'UP':
            new_index = max(0, index - 1)
        elif self.direction == 'DOWN':
            new_index = min(list_length, index + 1)
        else:
            return {'CANCELLED'}
        obj.arm_traitlist.move(index, new_index)
        obj.arm_traitlist_index = new_index
        return {'FINISHED'}


class ArmEditScriptButton(bpy.types.Operator):
    bl_idname = 'arm.edit_script'
    bl_label = 'Edit Script'
    bl_description = 'Edit script in the code editor'
    bl_options = {'INTERNAL'}

    is_object: BoolProperty(name="", default=False)

    def execute(self, context):
        arm.utils.check_default_props()
        obj = bpy.context.object if self.is_object else bpy.context.scene
        item = obj.arm_traitlist[obj.arm_traitlist_index]
        pkg = arm.utils.safestr(bpy.data.worlds['Arm'].arm_project_package)
        script_path = os.path.join(arm.utils.get_fp(), 'Sources', pkg, item.class_name_prop.replace('.', os.sep) + '.c')
        arm.utils.open_editor(script_path)
        return {'FINISHED'}


class ArmEditBundledScriptButton(bpy.types.Operator):
    bl_idname = 'arm.edit_bundled_script'
    bl_label = 'Edit Script'
    bl_description = 'Copy script to project and edit in the code editor'
    bl_options = {'INTERNAL'}

    is_object: BoolProperty(default=False)

    def execute(self, context):
        if not arm.utils.check_saved(self):
            return {'CANCELLED'}

        obj = bpy.context.object if self.is_object else bpy.context.scene
        sdk_path = arm.utils.get_sdk_path()
        project_path = arm.utils.get_fp()
        item = obj.arm_traitlist[obj.arm_traitlist_index]

        pkg = arm.utils.safestr(bpy.data.worlds['Arm'].arm_project_package)
        source_path = os.path.join(sdk_path, 'sources', 'trait', item.class_name_prop + '.c')
        target_dir = os.path.join(project_path, 'Sources', pkg)
        target_path = os.path.join(target_dir, item.class_name_prop + '.c')

        if not os.path.isfile(target_path):
            os.makedirs(target_dir, exist_ok=True)
            shutil.copyfile(source_path, target_path)
            arm.utils.fetch_script_names()

        item.type_prop = 'C Script'
        bpy.ops.arm.edit_script('EXEC_DEFAULT', is_object=self.is_object)
        return {'FINISHED'}


class ArmNewScriptDialog(bpy.types.Operator):
    bl_idname = "arm.new_script"
    bl_label = "New Script"
    bl_description = 'Create a blank C trait script'
    bl_options = {'INTERNAL'}

    is_object: BoolProperty(name="Object trait", default=False)
    class_name: StringProperty(name="Name", description="The trait name")

    def execute(self, context):
        obj = bpy.context.object if self.is_object else bpy.context.scene
        self.class_name = self.class_name.replace(' ', '')
        write_data.write_trait_c(self.class_name)
        arm.utils.fetch_script_names()
        item = obj.arm_traitlist[obj.arm_traitlist_index]
        item.class_name_prop = self.class_name
        return {'FINISHED'}

    def invoke(self, context, event):
        if not arm.utils.check_saved(self):
            return {'CANCELLED'}
        self.class_name = 'MyTrait'
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        self.layout.prop(self, "class_name")


class ArmRefreshScriptsButton(bpy.types.Operator):
    """Fetch all script names and trait properties."""
    bl_idname = 'arm.refresh_scripts'
    bl_label = 'Refresh Traits'

    poll_msg = (
        "Cannot refresh scripts for overrides at the moment due to"
        " Blender limitations. Please use the 'Refresh' operator in"
        " the linked file."
    )

    def execute(self, context):
        arm.utils.fetch_bundled_script_names()
        arm.utils.fetch_bundled_trait_props()
        arm.utils.fetch_script_names()
        arm.utils.fetch_trait_props()
        return {'FINISHED'}


class ArmRefreshObjectScriptsButton(bpy.types.Operator):
    """Fetch all script names and trait properties."""
    bl_idname = 'arm.refresh_object_scripts'
    bl_label = 'Refresh Traits'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        cls.poll_message_set(ArmRefreshScriptsButton.poll_msg)
        return context.object is not None and context.object.override_library is None

    def execute(self, context):
        return ArmRefreshScriptsButton.execute(self, context)


class ARM_PT_TraitPanel(bpy.types.Panel):
    bl_label = "Armory Traits"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "object"

    def draw(self, context):
        obj = bpy.context.object
        if obj is not None:
            draw_traits_panel(self.layout, obj, is_object=True)


class ARM_PT_SceneTraitPanel(bpy.types.Panel):
    bl_label = "Armory Scene Traits"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "scene"

    def draw(self, context):
        obj = bpy.context.scene
        if obj is not None:
            draw_traits_panel(self.layout, obj, is_object=False)


class ARM_OT_RemoveTraitsFromActiveObjects(bpy.types.Operator):
    bl_label = 'Remove Traits From Selected Objects'
    bl_idname = 'arm.remove_traits_from_active_objects'
    bl_description = 'Removes all traits from all selected objects'

    @classmethod
    def poll(cls, context):
        return context.mode != 'SCENE' and len(context.selected_objects) > 0

    def execute(self, context):
        for obj in bpy.context.selected_objects:
            obj.arm_traitlist.clear()
            obj.arm_traitlist_index = 0
        return {'FINISHED'}


class ARM_OT_CopyTraitsFromActive(bpy.types.Operator):
    bl_label = 'Copy Traits from Active Object'
    bl_idname = 'arm.copy_traits_to_active'
    bl_description = 'Copies the traits of the active object to all other selected objects'

    overwrite: BoolProperty(name="Overwrite", default=True)

    @classmethod
    def poll(cls, context):
        return context.active_object is not None and len(context.selected_objects) > 1

    def draw_message_box(self, context):
        layout = self.layout.column(align=True)
        layout.alignment = 'EXPAND'
        layout.label(text='Warning: At least one target object already has', icon='ERROR')
        layout.label(text='traits assigned to it!', icon='BLANK1')
        layout.separator()
        layout.label(text='Do you want to overwrite the already existing traits', icon='BLANK1')
        layout.label(text='or append to them?', icon='BLANK1')
        layout.separator()

        row = layout.row(align=True)
        row.active_default = True
        row.operator('arm.copy_traits_to_active', text='Overwrite').overwrite = True
        row.active_default = False
        row.operator('arm.copy_traits_to_active', text='Append').overwrite = False
        row.operator('arm.discard_popup', text='Cancel')

    def execute(self, context):
        source_obj = bpy.context.active_object
        for target_obj in bpy.context.selected_objects:
            if source_obj == target_obj:
                continue
            offset = 0 if self.overwrite else len(target_obj.arm_traitlist)
            arm.utils.merge_into_collection(
                source_obj.arm_traitlist, target_obj.arm_traitlist, clear_dst=self.overwrite)
            for i in range(len(source_obj.arm_traitlist)):
                arm.utils.merge_into_collection(
                    source_obj.arm_traitlist[i].arm_traitpropslist,
                    target_obj.arm_traitlist[i + offset].arm_traitpropslist
                )
        return {'FINISHED'}

    def invoke(self, context, event):
        show_dialog = False
        source_obj = bpy.context.active_object
        for target_object in bpy.context.selected_objects:
            if source_obj != target_object and target_object.arm_traitlist:
                show_dialog = True
                break
        if show_dialog:
            context.window_manager.popover(self.__class__.draw_message_box, ui_units_x=16)
        else:
            bpy.ops.arm.copy_traits_to_active()
        return {'INTERFACE'}


class ARM_MT_context_menu(Menu):
    bl_label = "Trait Specials"

    def draw(self, _context):
        layout = self.layout
        layout.operator("arm.copy_traits_to_active", icon='PASTEDOWN')
        layout.operator("arm.remove_traits_from_active_objects", icon='REMOVE')
        layout.operator("arm.print_traits", icon='CONSOLE')


def draw_traits_panel(layout: bpy.types.UILayout, obj: Union[bpy.types.Object, bpy.types.Scene], is_object: bool) -> None:
    layout.use_property_split = True
    layout.use_property_decorate = False

    num_rows = 4 if len(obj.arm_traitlist) > 1 else 2

    row = layout.row()
    row.template_list("ARM_UL_TraitList", "The_List", obj, "arm_traitlist", obj, "arm_traitlist_index", rows=num_rows)

    col = row.column(align=True)
    op = col.operator("arm_traitlist.new_item", icon='ADD', text="")
    op.invoked_by_search = False
    op.is_object = is_object
    op = col.operator("arm_traitlist.delete_item" if is_object else "arm_traitlist.delete_item_scene", icon='REMOVE', text="")
    op.is_object = is_object

    col.separator()
    col.menu("ARM_MT_context_menu", icon='DOWNARROW_HLT', text="")

    if len(obj.arm_traitlist) > 1:
        col.separator()
        op = col.operator("arm_traitlist.move_item", icon='TRIA_UP', text="")
        op.direction = 'UP'
        op.is_object = is_object
        op = col.operator("arm_traitlist.move_item", icon='TRIA_DOWN', text="")
        op.direction = 'DOWN'
        op.is_object = is_object

    if obj.arm_traitlist_index >= 0 and len(obj.arm_traitlist) > 0:
        item = obj.arm_traitlist[obj.arm_traitlist_index]

        row = layout.row(align=True)
        row.alignment = 'EXPAND'
        row.scale_y = 1.2

        if item.type_prop == 'Bundled Script':
            column = row.column(align=True)
            column.enabled = item.class_name_prop != ''
            column.operator("arm.edit_bundled_script", icon=ICON_SCRIPT).is_object = is_object
        else:
            row.operator("arm.new_script", icon="FILE_NEW").is_object = is_object
            column = row.column(align=True)
            column.enabled = item.class_name_prop != ''
            column.operator("arm.edit_script", icon=ICON_SCRIPT).is_object = is_object

        refresh_op = "arm.refresh_object_scripts" if is_object else "arm.refresh_scripts"
        row.operator(refresh_op, text="Refresh", icon="FILE_REFRESH")

        row = layout.row()
        if item.type_prop == 'Bundled Script':
            row.prop_search(item, "class_name_prop", bpy.data.worlds['Arm'], "arm_bundled_scripts_list", text="Class")
        else:
            row.prop_search(item, "class_name_prop", bpy.data.worlds['Arm'], "arm_scripts_list", text="Class")

        # Draw trait properties
        if item.class_name_prop != '' and item.arm_traitpropslist:
            layout.label(text="Trait Properties:")
            if item.arm_traitpropswarnings:
                box = layout.box()
                box.label(text=f"Warnings ({len(item.arm_traitpropswarnings)}):", icon="ERROR")
                col = box.column(align=True)
                for warning in item.arm_traitpropswarnings:
                    col.label(text=f'"{warning.propName}": {warning.warning}')

            propsrows = max(len(item.arm_traitpropslist), 6)
            row = layout.row()
            row.template_list("ARM_UL_PropList", "The_List", item, "arm_traitpropslist", item, "arm_traitpropslist_index", rows=propsrows)


__REG_CLASSES = (
    ArmTraitListItem,
    ARM_UL_TraitList,
    ArmTraitListNewItem,
    ArmTraitListDeleteItem,
    ArmTraitListDeleteItemScene,
    ArmTraitListMoveItem,
    ArmEditScriptButton,
    ArmEditBundledScriptButton,
    ArmNewScriptDialog,
    ArmRefreshScriptsButton,
    ArmRefreshObjectScriptsButton,
    ARM_PT_TraitPanel,
    ARM_PT_SceneTraitPanel,
    ARM_OT_CopyTraitsFromActive,
    ARM_MT_context_menu,
    ARM_OT_RemoveTraitsFromActiveObjects,
)
__reg_classes, __unreg_classes = bpy.utils.register_classes_factory(__REG_CLASSES)


def register():
    __reg_classes()
    bpy.types.Object.arm_traitlist = CollectionProperty(type=ArmTraitListItem, override={"LIBRARY_OVERRIDABLE", "USE_INSERTION"})
    bpy.types.Object.arm_traitlist_index = IntProperty(name="Index for arm_traitlist", default=0, options={"LIBRARY_EDITABLE"}, override={"LIBRARY_OVERRIDABLE"})
    bpy.types.Scene.arm_traitlist = CollectionProperty(type=ArmTraitListItem, override={"LIBRARY_OVERRIDABLE", "USE_INSERTION"})
    bpy.types.Scene.arm_traitlist_index = IntProperty(name="Index for arm_traitlist", default=0, options={"LIBRARY_EDITABLE"}, override={"LIBRARY_OVERRIDABLE"})


def unregister():
    del bpy.types.Object.arm_traitlist
    del bpy.types.Object.arm_traitlist_index
    del bpy.types.Scene.arm_traitlist
    del bpy.types.Scene.arm_traitlist_index
    __unreg_classes()
