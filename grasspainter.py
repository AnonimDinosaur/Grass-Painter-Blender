bl_info = {
    "name": "Grass Painter v2",
    "blender": (2, 90, 0),
    "category": "Object",
    "author": "AnonimDinosaur",
    "description": "Paint grass in groups with multiple models, ground detection and variation",
}

import bpy
from bpy_extras import view3d_utils
import random
import math
from mathutils import Vector

class GrassModelItem(bpy.types.PropertyGroup):
    obj: bpy.props.PointerProperty(
        name="Object",
        type=bpy.types.Object,
        description="Grass model"
    )

class GrassPainterProperties(bpy.types.PropertyGroup):
    grass_models: bpy.props.CollectionProperty(type=GrassModelItem)
    active_model_index: bpy.props.IntProperty(name="Active Index", default=0)

    brush_radius: bpy.props.FloatProperty(
        name="Brush Radius", default=1.0, min=0.01, max=50.0,
        description="Brush radius in Blender units"
    )

    grass_count: bpy.props.IntProperty(
        name="Density (NxN)", default=2, min=2, max=10,
        description="Number of grass instances per click (NxN grid)"
    )

    grass_spacing: bpy.props.FloatProperty(
        name="Spacing", default=0.3, min=0.005, max=5.0,
        description="Distance between each grass instance in the group"
    )

    position_randomness: bpy.props.FloatProperty(
        name="Position Randomness", default=0.5, min=0.0, max=1.0,
        description="Position randomness factor (0=perfect grid, 1=fully random)"
    )

    # Rotation variation as percentage of the original rotation value (+/-)
    var_rot_x_pct: bpy.props.FloatProperty(
        name="+/- X (%)", default=5.0, min=0.0, max=100.0, subtype='PERCENTAGE',
        description="Variation in % relative to the original X rotation"
    )
    var_rot_y_pct: bpy.props.FloatProperty(
        name="+/- Y (%)", default=5.0, min=0.0, max=100.0, subtype='PERCENTAGE',
        description="Variation in % relative to the original Y rotation"
    )
    # Z uses full 360° as base to produce crossing/overlapping grass effect
    var_rot_z_pct: bpy.props.FloatProperty(
        name="+/- Z (%)", default=100.0, min=0.0, max=100.0, subtype='PERCENTAGE',
        description="Variation in % relative to 360° (full rotation) — creates crossing effect"
    )

    var_scale_pct: bpy.props.FloatProperty(
        name="+/- Scale (%)", default=20.0, min=0.0, max=200.0, subtype='PERCENTAGE',
        description="Variation in % relative to the original scale"
    )

    offset_z: bpy.props.FloatProperty(
        name="Z Offset", default=0.0, min=-10.0, max=10.0,
        description="Additional height added to the Z position (Blender units)"
    )

    detect_ground: bpy.props.BoolProperty(
        name="Detect Ground", default=True,
        description="Raycast per grass instance to conform to the terrain surface"
    )


class GRASSPAINTER_OT_AddModel(bpy.types.Operator):
    bl_idname = "grass_painter.add_model"
    bl_label = "Add Model"
    bl_description = "Add the active object to the grass model list"

    def execute(self, context):
        props = context.scene.grass_painter_props
        selected = context.active_object

        if not selected:
            self.report({'WARNING'}, "Select an object first!")
            return {'CANCELLED'}

        for item in props.grass_models:
            if item.obj == selected:
                self.report({'WARNING'}, f"'{selected.name}' is already in the list!")
                return {'CANCELLED'}

        new_item = props.grass_models.add()
        new_item.obj = selected
        props.active_model_index = len(props.grass_models) - 1

        self.report({'INFO'}, f"Added: {selected.name}")
        return {'FINISHED'}


class GRASSPAINTER_OT_RemoveModel(bpy.types.Operator):
    bl_idname = "grass_painter.remove_model"
    bl_label = "Remove Model"
    bl_description = "Remove the selected model from the list"

    def execute(self, context):
        props = context.scene.grass_painter_props

        if len(props.grass_models) == 0:
            return {'CANCELLED'}

        props.grass_models.remove(props.active_model_index)
        props.active_model_index = max(0, props.active_model_index - 1)

        return {'FINISHED'}


class GRASSPAINTER_OT_ClearModels(bpy.types.Operator):
    bl_idname = "grass_painter.clear_models"
    bl_label = "Clear List"
    bl_description = "Remove all models from the list"

    def execute(self, context):
        props = context.scene.grass_painter_props
        props.grass_models.clear()
        props.active_model_index = 0
        return {'FINISHED'}


class GRASSPAINTER_UL_ModelList(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        if item.obj:
            layout.label(text=item.obj.name, icon='OUTLINER_OB_MESH')
        else:
            layout.label(text="(Deleted object)", icon='ERROR')


class OBJECT_OT_PaintGrass(bpy.types.Operator):
    bl_idname = "object.paint_grass"
    bl_label = "Paint Grass"
    bl_options = {'REGISTER', 'UNDO'}

    def modal(self, context, event):
        if event.type in {'ESC', 'RIGHTMOUSE'}:
            context.window.cursor_modal_restore()
            context.area.tag_redraw()
            return {'FINISHED'}

        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            self.paint_grass_group(context, event)
            return {'RUNNING_MODAL'}

        # Adjust radius with Shift+Scroll
        if event.type == 'WHEELUPMOUSE' and event.shift:
            props = context.scene.grass_painter_props
            props.brush_radius = min(props.brush_radius + 0.2, 50.0)
            context.area.tag_redraw()
            return {'RUNNING_MODAL'}

        if event.type == 'WHEELDOWNMOUSE' and event.shift:
            props = context.scene.grass_painter_props
            props.brush_radius = max(props.brush_radius - 0.2, 0.1)
            context.area.tag_redraw()
            return {'RUNNING_MODAL'}

        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            return {'PASS_THROUGH'}

        return {'RUNNING_MODAL'}

    def invoke(self, context, event):
        props = context.scene.grass_painter_props

        valid_models = [item for item in props.grass_models if item.obj]
        if not valid_models:
            self.report({'ERROR'}, "Add at least one grass model to the list!")
            return {'CANCELLED'}

        context.window.cursor_modal_set('PAINT_BRUSH')
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def get_random_grass_model(self, props):
        """Returns a random grass model from the list."""
        valid_models = [item.obj for item in props.grass_models if item.obj]
        if valid_models:
            return random.choice(valid_models)
        return None

    def get_ground_z(self, context, x, y, origin_z, direction):
        """Raycasts downward to find the ground Z at a given XY position."""
        depsgraph = context.evaluated_depsgraph_get()

        origin = Vector((x, y, origin_z + 100))
        direction = Vector((0, 0, -1))

        result, location, normal, index, obj, matrix = context.scene.ray_cast(depsgraph, origin, direction)

        if result:
            return location.z
        return None

    def paint_grass_group(self, context, event):
        props = context.scene.grass_painter_props

        region = context.region
        rv3d = context.region_data
        coord = event.mouse_region_x, event.mouse_region_y

        direction = view3d_utils.region_2d_to_vector_3d(region, rv3d, coord)
        origin = view3d_utils.region_2d_to_origin_3d(region, rv3d, coord)

        depsgraph = context.evaluated_depsgraph_get()
        result, center_location, normal, index, obj, matrix = context.scene.ray_cast(depsgraph, origin, direction)

        if not result:
            return

        count = props.grass_count
        half_size = (count - 1) * props.grass_spacing / 2

        for i in range(count):
            for j in range(count):
                offset_x = -half_size + i * props.grass_spacing
                offset_y = -half_size + j * props.grass_spacing

                if props.position_randomness > 0:
                    rand_offset = props.position_randomness * props.grass_spacing
                    offset_x += random.uniform(-rand_offset, rand_offset)
                    offset_y += random.uniform(-rand_offset, rand_offset)

                grass_x = center_location.x + offset_x
                grass_y = center_location.y + offset_y

                if props.detect_ground:
                    ground_z = self.get_ground_z(context, grass_x, grass_y, center_location.z, direction)
                    if ground_z is None:
                        continue
                    grass_z = ground_z + props.offset_z
                else:
                    grass_z = center_location.z + props.offset_z

                source_obj = self.get_random_grass_model(props)
                if source_obj:
                    self.create_grass_instance(context, props, source_obj, grass_x, grass_y, grass_z)

        context.view_layer.update()

    def create_grass_instance(self, context, props, source_obj, x, y, z):
        """Creates a single grass instance with randomized rotation and scale."""

        new_mesh = source_obj.data.copy()
        new_mesh.name = source_obj.data.name + "_grass"
        new_obj = bpy.data.objects.new(source_obj.name + "_grass", new_mesh)
        context.collection.objects.link(new_obj)

        new_obj.location = (x, y, z)
        new_obj.rotation_mode = source_obj.rotation_mode

        orig_x = source_obj.rotation_euler.x
        orig_y = source_obj.rotation_euler.y
        orig_z = source_obj.rotation_euler.z

        pct_x = props.var_rot_x_pct / 100.0
        pct_y = props.var_rot_y_pct / 100.0
        pct_z = props.var_rot_z_pct / 100.0

        # Fall back to 5° if the original rotation on an axis is effectively zero
        base_x = abs(orig_x) if abs(orig_x) > 0.01 else math.radians(5)
        base_y = abs(orig_y) if abs(orig_y) > 0.01 else math.radians(5)
        base_z = 2 * math.pi

        var_x = random.uniform(-pct_x, pct_x) * base_x
        var_y = random.uniform(-pct_y, pct_y) * base_y
        var_z = random.uniform(-pct_z, pct_z) * base_z

        new_obj.rotation_euler.x = orig_x + var_x
        new_obj.rotation_euler.y = orig_y + var_y
        new_obj.rotation_euler.z = orig_z + var_z

        orig_scale_x = source_obj.scale.x
        orig_scale_y = source_obj.scale.y
        orig_scale_z = source_obj.scale.z

        pct_scale = props.var_scale_pct / 100.0
        scale_factor = 1.0 + random.uniform(-pct_scale, pct_scale)

        new_obj.scale = (
            orig_scale_x * scale_factor,
            orig_scale_y * scale_factor,
            orig_scale_z * scale_factor
        )

        new_obj.update_tag()


class VIEW3D_PT_GrassPainter(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Grass Painter"
    bl_label = "Grass Painter"

    def draw(self, context):
        layout = self.layout
        props = context.scene.grass_painter_props

        box = layout.box()
        box.label(text="Grass Models:", icon='OUTLINER_OB_MESH')

        row = box.row()
        row.template_list("GRASSPAINTER_UL_ModelList", "", props, "grass_models", props, "active_model_index", rows=3)

        col = row.column(align=True)
        col.operator("grass_painter.add_model", icon='ADD', text="")
        col.operator("grass_painter.remove_model", icon='REMOVE', text="")
        col.separator()
        col.operator("grass_painter.clear_models", icon='X', text="")

        if len(props.grass_models) > 0 and props.active_model_index < len(props.grass_models):
            active_item = props.grass_models[props.active_model_index]
            if active_item.obj:
                source = active_item.obj
                info_box = layout.box()
                info_box.label(text=f"{source.name}:", icon='INFO')
                col = info_box.column(align=True)
                col.label(text=f"Scale: X={source.scale.x:.2f}  Y={source.scale.y:.2f}  Z={source.scale.z:.2f}")
                rot_x = math.degrees(source.rotation_euler.x)
                rot_y = math.degrees(source.rotation_euler.y)
                rot_z = math.degrees(source.rotation_euler.z)
                col.label(text=f"Rotation: X={rot_x:.1f}  Y={rot_y:.1f}  Z={rot_z:.1f}")

        valid_count = len([item for item in props.grass_models if item.obj])
        if valid_count > 0:
            box.label(text=f"{valid_count} model(s) available", icon='CHECKMARK')
        else:
            box.label(text="Add models by selecting them and clicking +", icon='ERROR')

        box = layout.box()
        box.label(text="Brush:", icon='BRUSH_DATA')
        col = box.column(align=True)
        col.prop(props, "brush_radius", text="Radius")
        col.prop(props, "grass_count", text="Density (NxN)")
        col.prop(props, "grass_spacing", text="Spacing")
        col.prop(props, "position_randomness", text="Randomness")

        row = box.row()
        row.label(text="Shift+Scroll to adjust radius", icon='INFO')

        box = layout.box()
        box.label(text="Rotation Variation (+/- %):", icon='DRIVER_ROTATIONAL_DIFFERENCE')
        col = box.column(align=True)
        col.prop(props, "var_rot_x_pct", text="X", slider=True)
        col.prop(props, "var_rot_y_pct", text="Y", slider=True)
        col.prop(props, "var_rot_z_pct", text="Z (crossing)", slider=True)

        box = layout.box()
        box.label(text="Scale Variation (+/- %):", icon='FULLSCREEN_ENTER')
        box.prop(props, "var_scale_pct", text="Scale", slider=True)

        box = layout.box()
        box.label(text="Ground:", icon='WORLD')
        col = box.column(align=True)
        col.prop(props, "detect_ground", text="Detect ground per instance")
        col.prop(props, "offset_z", text="Z Offset")

        col = layout.column()
        col.scale_y = 2.0
        if valid_count > 0:
            col.operator("object.paint_grass", icon='BRUSH_DATA', text="PAINT GRASS")
        else:
            col.enabled = False
            col.operator("object.paint_grass", icon='ERROR', text="Add models first!")


classes = (
    GrassModelItem,
    GrassPainterProperties,
    GRASSPAINTER_OT_AddModel,
    GRASSPAINTER_OT_RemoveModel,
    GRASSPAINTER_OT_ClearModels,
    GRASSPAINTER_UL_ModelList,
    OBJECT_OT_PaintGrass,
    VIEW3D_PT_GrassPainter,
)

def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.grass_painter_props = bpy.props.PointerProperty(type=GrassPainterProperties)

def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    del bpy.types.Scene.grass_painter_props

if __name__ == "__main__":
    register()
