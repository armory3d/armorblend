import os

import bpy

import arm
import arm.log as log
import arm.make as make
import arm.make_state as state
import arm.player as player
import arm.utils

if arm.is_reload(__name__):
    log = arm.reload_module(log)
    make = arm.reload_module(make)
    state = arm.reload_module(state)
    player = arm.reload_module(player)
    arm.utils = arm.reload_module(arm.utils)
else:
    arm.enable_reload(__name__)


class ARM_PT_ObjectPropsPanel(bpy.types.Panel):
    bl_label = "Armory Props"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "object"

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False

        obj = bpy.context.object
        if obj is None:
            return

        col = layout.column()
        col.prop(obj, 'arm_export')
        if not obj.arm_export:
            return
        col.prop(obj, 'arm_spawn')


class ARM_PT_DataPropsPanel(bpy.types.Panel):
    bl_label = "Armory Props"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "data"
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        obj = context.object
        return obj is not None and obj.type in ('CAMERA', 'SPEAKER')

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        obj = bpy.context.object
        if obj is None:
            return

        if obj.type == 'CAMERA':
            layout.prop(obj.data, 'arm_frustum_culling')
        elif obj.type == 'SPEAKER':
            layout.prop(obj.data, 'arm_play_on_start')
            layout.prop(obj.data, 'arm_loop')


class ARM_PT_ArmoryPlayerPanel(bpy.types.Panel):
    bl_label = "Armory Player"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "render"

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        wrd = bpy.data.worlds['Arm']

        row = layout.row(align=True)
        row.alignment = 'EXPAND'
        row.scale_y = 1.3
        if state.proc_play is None and state.proc_build is None:
            row.operator("arm.play", icon="PLAY")
        else:
            row.operator("arm.stop", icon="STRIP_COLOR_01")

        col = layout.box().column()
        col.prop(wrd, 'arm_runtime')
        col.prop(wrd, 'arm_play_camera')
        col.prop(wrd, 'arm_play_scene')

        if log.num_warnings > 0:
            box = layout.box()
            box.alert = True
            col = box.column(align=True)
            warnings = 'warnings' if log.num_warnings > 1 else 'warning'
            col.label(text=f'{log.num_warnings} {warnings} occurred during export!', icon='ERROR')
            if log.num_errors == 0:
                col.label(text='Please open the console to get more information.', icon='BLANK1')

        if log.num_errors > 0:
            box = layout.box()
            box.alert = True
            col = box.column(align=True)
            errors = 'errors' if log.num_errors > 1 else 'error'
            col.label(text=f'{log.num_errors} {errors} occurred during export!', icon='CANCEL')
            col.label(text='Please open the console to get more information.', icon='BLANK1')


class ARM_PT_ArmoryExporterPanel(bpy.types.Panel):
    bl_label = "Armory Exporter"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "render"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        wrd = bpy.data.worlds['Arm']

        row = layout.row(align=True)
        row.alignment = 'EXPAND'
        row.scale_y = 1.3
        row.operator("arm.build_project", icon="MOD_BUILD")
        row.operator("arm.publish_project", icon="EXPORT")

        rows = 4 if len(wrd.arm_exporterlist) > 1 else 2
        row = layout.row()
        row.template_list("ARM_UL_ExporterList", "The_List", wrd, "arm_exporterlist", wrd, "arm_exporterlist_index", rows=rows)
        col = row.column(align=True)
        col.operator("arm_exporterlist.new_item", icon='ADD', text="")
        col.operator("arm_exporterlist.delete_item", icon='REMOVE', text="")
        col.menu("ARM_MT_ExporterListSpecials", icon='DOWNARROW_HLT', text="")

        if len(wrd.arm_exporterlist) > 1:
            col.separator()
            op = col.operator("arm_exporterlist.move_item", icon='TRIA_UP', text="")
            op.direction = 'UP'
            op = col.operator("arm_exporterlist.move_item", icon='TRIA_DOWN', text="")
            op.direction = 'DOWN'

        if wrd.arm_exporterlist_index >= 0 and len(wrd.arm_exporterlist) > 0:
            item = wrd.arm_exporterlist[wrd.arm_exporterlist_index]
            box = layout.box().column()
            box.prop(item, 'arm_project_platform')
            box.prop_search(item, 'arm_project_scene', bpy.data, 'scenes', text='Scene')
            layout.separator()

        col = layout.column(align=True)
        col.prop(wrd, 'arm_project_name')
        col.prop(wrd, 'arm_project_package')


class ARM_PT_ArmoryProjectPanel(bpy.types.Panel):
    bl_label = "Armory Project"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "render"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        wrd = bpy.data.worlds['Arm']

        row = layout.row(align=True)
        row.operator("arm.open_editor", icon="DESKTOP")
        row.operator("arm.open_project_folder", icon="FILE_FOLDER")

        layout.prop(wrd, 'arm_renderer')
        if wrd.arm_renderer == 'Rasterized':
            layout.prop(wrd, 'arm_aa')
        layout.prop(wrd, 'arm_supersample')
        if wrd.arm_renderer == 'Rasterized':
            layout.prop(wrd, 'arm_shadowmap_size')
            layout.prop(wrd, 'arm_filter_textures')
            layout.prop(wrd, 'arm_frustum_culling')

        layout.separator()
        if wrd.arm_renderer == 'Rasterized':
            layout.prop(wrd, 'arm_ssao')
            if wrd.arm_ssao:
                layout.prop(wrd, 'arm_ssao_strength')
        layout.prop(wrd, 'arm_bloom')
        if wrd.arm_bloom:
            layout.prop(wrd, 'arm_bloom_strength')
        layout.prop(wrd, 'arm_vignette')
        layout.prop(wrd, 'arm_grain')


class ArmoryPlayButton(bpy.types.Operator):
    """Launch player in new window"""
    bl_idname = 'arm.play'
    bl_label = 'Play'

    def invoke(self, context, event):
        if event.shift:
            make.build_success()
            return {'FINISHED'}
        return self.execute(context)

    def execute(self, context):
        if state.proc_build is not None:
            return {'CANCELLED'}

        arm.utils.check_blender_version(self)
        if not arm.utils.check_saved(self):
            return {'CANCELLED'}
        if not arm.utils.check_sdkpath(self):
            return {'CANCELLED'}

        arm.utils.check_projectpath(None)
        arm.utils.check_default_props()

        if getattr(arm.utils.get_arm_preferences(), 'clear_on_compile', False):
            os.system("cls" if arm.utils.get_os() == 'win' else "clear")
        make.play()
        return {'FINISHED'}


class ArmoryStopButton(bpy.types.Operator):
    """Stop currently running player"""
    bl_idname = 'arm.stop'
    bl_label = 'Stop'

    def execute(self, context):
        if state.proc_play is not None:
            state.proc_play.terminate()
            state.proc_play = None
        elif state.proc_build is not None:
            state.proc_build.terminate()
            state.proc_build = None
        return {'FINISHED'}


class ArmoryBuildProjectButton(bpy.types.Operator):
    """Build project into game.arm"""
    bl_idname = 'arm.build_project'
    bl_label = 'Build'

    @classmethod
    def poll(cls, context):
        wrd = bpy.data.worlds['Arm']
        return wrd.arm_exporterlist_index >= 0 and len(wrd.arm_exporterlist) > 0

    def execute(self, context):
        arm.utils.check_blender_version(self)
        if not arm.utils.check_saved(self):
            return {'CANCELLED'}
        if not arm.utils.check_sdkpath(self):
            return {'CANCELLED'}

        arm.utils.check_projectpath(self)
        arm.utils.check_default_props()

        wrd = bpy.data.worlds['Arm']
        item = wrd.arm_exporterlist[wrd.arm_exporterlist_index]
        if item.arm_project_scene is None:
            item.arm_project_scene = context.scene
        if getattr(arm.utils.get_arm_preferences(), 'clear_on_compile', False):
            os.system("cls" if arm.utils.get_os() == 'win' else "clear")
        player.publish(item, package=False)
        return {'FINISHED'}


class ArmoryPublishProjectButton(bpy.types.Operator):
    """Build and package project ready for publishing"""
    bl_idname = 'arm.publish_project'
    bl_label = 'Publish'

    @classmethod
    def poll(cls, context):
        wrd = bpy.data.worlds['Arm']
        return wrd.arm_exporterlist_index >= 0 and len(wrd.arm_exporterlist) > 0

    def execute(self, context):
        arm.utils.check_blender_version(self)
        if not arm.utils.check_saved(self):
            return {'CANCELLED'}
        if not arm.utils.check_sdkpath(self):
            return {'CANCELLED'}

        self.report({'INFO'}, 'Publishing project, check console for details.')
        arm.utils.check_projectpath(self)
        arm.utils.check_default_props()

        wrd = bpy.data.worlds['Arm']
        item = wrd.arm_exporterlist[wrd.arm_exporterlist_index]
        if item.arm_project_scene is None:
            item.arm_project_scene = context.scene
        if getattr(arm.utils.get_arm_preferences(), 'clear_on_compile', False):
            os.system("cls" if arm.utils.get_os() == 'win' else "clear")
        player.publish(item)
        return {'FINISHED'}


class ArmoryOpenProjectFolderButton(bpy.types.Operator):
    """Open project folder"""
    bl_idname = 'arm.open_project_folder'
    bl_label = 'Project Folder'

    def execute(self, context):
        if not arm.utils.check_saved(self):
            return {'CANCELLED'}
        arm.utils.open_folder(arm.utils.get_fp())
        return {'FINISHED'}


class ArmoryOpenEditorButton(bpy.types.Operator):
    """Launch this project in the code editor"""
    bl_idname = 'arm.open_editor'
    bl_label = 'Code Editor'
    bl_description = 'Open project in code editor'

    def execute(self, context):
        if not arm.utils.check_saved(self):
            return {'CANCELLED'}
        arm.utils.check_default_props()
        arm.utils.open_editor()
        return {'FINISHED'}


class ArmoryCleanProjectButton(bpy.types.Operator):
    """Delete build folder"""
    bl_idname = 'arm.clean_project'
    bl_label = 'Armory: Clean Project'

    def execute(self, context):
        if not arm.utils.check_saved(self):
            return {'CANCELLED'}
        make.clean()
        return {'FINISHED'}


def draw_file_cleanup_menu(self, context):
    self.layout.separator()
    self.layout.operator('arm.clean_project')


def draw_view3d_header(self, context):
    if state.proc_build is not None:
        self.layout.label(text='Building..')
    elif log.info_text != '':
        self.layout.label(text=log.info_text)


def draw_view3d_object_menu(self, context):
    self.layout.separator()
    self.layout.operator_context = 'INVOKE_DEFAULT'
    self.layout.operator('arm.copy_traits_to_active')


class ARM_PT_TopbarPanel(bpy.types.Panel):
    bl_label = "Armory Player"
    bl_space_type = "VIEW_3D"
    bl_region_type = "WINDOW"
    bl_options = {'INSTANCED'}

    def draw_header(self, context):
        row = self.layout.row(align=True)
        if state.proc_play is None and state.proc_build is None:
            row.operator("arm.play", icon="PLAY", text="")
        else:
            row.operator("arm.stop", icon="STRIP_COLOR_01", text="")
        row.operator("arm.open_editor", icon="DESKTOP", text="")
        row.operator("arm.open_project_folder", icon="FILE_FOLDER", text="")

    def draw(self, context):
        col = self.layout.column()
        wrd = bpy.data.worlds['Arm']
        col.label(text="Armory Launch")
        col.separator()
        col.prop(wrd, 'arm_runtime')
        col.prop(wrd, 'arm_play_camera')
        col.prop(wrd, 'arm_play_scene')


def draw_space_topbar(self, context):
    if context.region.alignment == 'RIGHT':
        self.layout.popover(panel="ARM_PT_TopbarPanel", text="")


class ArmPrintTraitsButton(bpy.types.Operator):
    bl_idname = 'arm.print_traits'
    bl_label = 'Print All Traits'
    bl_description = 'Prints all active traits in the current blend file'

    def execute(self, context):
        for s in bpy.data.scenes:
            print(f'Scene: {s.name}')
            for t in s.arm_traitlist:
                if t.enabled_prop:
                    print(f'Scene Trait: {s.name} ("{t.class_name_prop}")')
            for o in s.objects:
                for t in o.arm_traitlist:
                    if t.enabled_prop:
                        print(f' Object Trait: {o.name} ("{t.class_name_prop}")')
        return {'FINISHED'}


class ARM_OT_DiscardPopup(bpy.types.Operator):
    """Empty operator for discarding dialogs."""
    bl_idname = 'arm.discard_popup'
    bl_label = 'OK'
    bl_description = 'Discard'
    bl_options = {'INTERNAL'}

    def execute(self, context):
        return {'FINISHED'}


__REG_CLASSES = (
    ARM_PT_ObjectPropsPanel,
    ARM_PT_DataPropsPanel,
    ARM_PT_ArmoryPlayerPanel,
    ARM_PT_TopbarPanel,
    ARM_PT_ArmoryExporterPanel,
    ARM_PT_ArmoryProjectPanel,
    ArmoryPlayButton,
    ArmoryStopButton,
    ArmoryBuildProjectButton,
    ArmoryPublishProjectButton,
    ArmoryOpenProjectFolderButton,
    ArmoryOpenEditorButton,
    ArmoryCleanProjectButton,
    ArmPrintTraitsButton,
    ARM_OT_DiscardPopup,
)
__reg_classes, __unreg_classes = bpy.utils.register_classes_factory(__REG_CLASSES)


def register():
    __reg_classes()
    bpy.types.VIEW3D_HT_header.append(draw_view3d_header)
    bpy.types.VIEW3D_MT_object.append(draw_view3d_object_menu)
    bpy.types.TOPBAR_HT_upper_bar.prepend(draw_space_topbar)
    if hasattr(bpy.types, 'TOPBAR_MT_file_cleanup'):
        bpy.types.TOPBAR_MT_file_cleanup.append(draw_file_cleanup_menu)


def unregister():
    if hasattr(bpy.types, 'TOPBAR_MT_file_cleanup'):
        bpy.types.TOPBAR_MT_file_cleanup.remove(draw_file_cleanup_menu)
    bpy.types.VIEW3D_MT_object.remove(draw_view3d_object_menu)
    bpy.types.VIEW3D_HT_header.remove(draw_view3d_header)
    bpy.types.TOPBAR_HT_upper_bar.remove(draw_space_topbar)
    __unreg_classes()
