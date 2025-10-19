bl_info = {
    "name": "点线面操作",
    "author": "LinZhiqiang",
    "version": (1, 0),
    "blender": (3, 0, 0),
    "location": "View3D > 快捷键: Ctrl+Shift+L",
    "description": "执行点线面操作",
    "category": "Object",
}



import bpy
import bmesh
from mathutils import Vector
from bpy_extras.view3d_utils import region_2d_to_origin_3d, region_2d_to_vector_3d
from bpy.props import FloatProperty, BoolProperty, EnumProperty

class LINE_OT_extrude_perpendicular(bpy.types.Operator):
    """执行点线面操作"""
    bl_idname = "view3d.line_operator"
    bl_label = "Tool Operator"
    bl_description = "创建垂直于射线表面的线段并设置长度"
    bl_options = {'REGISTER', 'UNDO'}
    bl_category = 'View'

    # 内部变量

    line_object = None
    hit_location = Vector()
    length = 1.0
    line_direction = Vector()

    STATE_NONE = "STATE_NONE"
    STATE_CHOOSE_POINT = "STATE_CHOOSE_POINT"
    STATE_EXTRUDE_LINE = "STATE_EXTRUDE_LINE"
    STATE_EXTRUDE_SURFACE = "STATE_EXTRUDE_SURFACE"
    state = STATE_NONE

    def modal(self, context, event):
        if event.type in {'LEFTMOUSE'} and event.value == 'PRESS':
            if self.state == self.STATE_CHOOSE_POINT:
                result, hit_location, hit_normal = self.raycast_surface(context, event)
                self.hit_location = hit_location
                self.report({'INFO'},f"hit_location is {hit_location}")
                self.state = self.STATE_EXTRUDE_LINE
                self.create_line(context)
                return {'RUNNING_MODAL'}

            elif self.state == self.STATE_EXTRUDE_LINE:
                self.state = self.STATE_EXTRUDE_SURFACE
                self.report({'INFO'},f"line is confirmed, extrude surface now")
                self.update_object()

            elif self.state == self.STATE_EXTRUDE_SURFACE:
                self.report({'INFO'},f"line is confirmed")
                return {'FINISHED'}


        # 处理取消操作
        elif event.type in {'RIGHTMOUSE', 'ESC'}:
            if event.value == 'PRESS':
                self.cancel_operation(context)
                return {'CANCELLED'}

        # 处理属性调整
        elif event.type in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            if self.line_object:
                # 鼠标滚轮调整长度
                factor = 1.1 if event.type == 'WHEELUPMOUSE' else 0.9
                self.length *= factor
                self.update_object()
                return {'RUNNING_MODAL'}

        return {'RUNNING_MODAL'}

    def invoke(self, context, event):
        self.state = self.STATE_CHOOSE_POINT

        # 进入模态模式
        context.window_manager.modal_handler_add(self)
        self.report({"INFO"},"执行点线面操作，鼠标左键点击选择初始点")
        return {'RUNNING_MODAL'}

    def raycast_surface(self, context, event):
        """执行射线检测获取表面信息"""
        # 获取鼠标位置
        mouse_pos = Vector((event.mouse_region_x, event.mouse_region_y))

        # 获取射线起点和方向
        region = context.region
        rv3d = context.region_data
        ray_origin = region_2d_to_origin_3d(region, rv3d, mouse_pos)
        ray_vector = region_2d_to_vector_3d(region, rv3d, mouse_pos)
        # 执行射线检测
        depsgraph = context.evaluated_depsgraph_get()
        result, location, normal, index, object, matrix = context.scene.ray_cast(
            depsgraph, ray_origin, ray_vector
        )
        return result, location, normal

    def create_line(self, context):
        """创建线段对象"""
        direction = Vector((0, 0, 1))

        self.line_direction = direction
        end_point = self.hit_location + direction * self.length

        # 创建网格数据
        mesh = bpy.data.meshes.new("MyObjectMesh")
        mesh.from_pydata([self.hit_location, end_point], [(0, 1)], [])

        # 创建对象
        self.line_object = bpy.data.objects.new("MyObject", mesh)


        # 链接到场景
        context.collection.objects.link(self.line_object)

        # 设置为活动对象
        context.view_layer.objects.active = self.line_object
        self.line_object.select_set(True)

        # 设置显示属性
        self.line_object.display_type = 'WIRE'
        self.line_object.show_in_front = True

    def update_object(self):
        if not self.line_object or not self.line_object.data:
            return


        if self.state == self.STATE_EXTRUDE_LINE:
            direction = self.line_direction
            end_point = self.hit_location + direction * self.length

            # 更新顶点位置
            mesh = self.line_object.data
            if len(mesh.vertices) >= 2:
                mesh.vertices[0].co = self.hit_location
                mesh.vertices[1].co = end_point
                mesh.update()

        elif self.state == self.STATE_EXTRUDE_SURFACE:
            print("new surface")
            mesh = self.line_object.data


            new_vert_1 = mesh.vertices[0].co.copy()
            new_vert_1.x += 10
            new_vert_2 = mesh.vertices[1].co.copy()
            new_vert_2.x += 10

            mesh.vertices.add(2)
            mesh.vertices[-2].co = new_vert_1
            mesh.vertices[-1].co = new_vert_2

            mesh.edges.add(3)
            mesh.edges[-1].vertices = [2,3]
            mesh.edges[-2].vertices = [0,2]
            mesh.edges[-3].vertices = [1,3]
            mesh.update()

    def finish_operation(self, context):
        """完成操作，设置最终属性"""
        if self.line_object:
            # 恢复正常显示
            self.line_object.display_type = 'TEXTURED'
            self.line_object.show_in_front = False

            # 选择新创建的线段
            bpy.ops.object.select_all(action='DESELECT')
            self.line_object.select_set(True)
            context.view_layer.objects.active = self.line_object

    def cancel_operation(self, context):
        """取消操作，清理资源"""
        if self.line_object:
            bpy.data.objects.remove(self.line_object)

        bpy.ops.object.select_all(action='DESELECT')


class MODAL_PT_modal_ui(bpy.types.Panel):
    bl_label = "我的插件"
    bl_idname = "MODAL_PT_modal_ui"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "MyAddons"

    @classmethod
    def poll(cls,context):
        return True

    def draw(self, context):
        layout = self.layout
        layout.label(text="基础操作:")
        layout.operator("view3d.line_operator", text="点线面操作")

def register_keymaps():
    wm = bpy.context.window_manager
    kc = wm.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name='3D View', space_type='VIEW_3D')
        kmi = km.keymap_items.new(
            LINE_OT_extrude_perpendicular.bl_idname,
            'L', 'PRESS', ctrl=True, shift=True
        )

def unregister_keymaps():
    wm = bpy.context.window_manager
    kc = wm.keyconfigs.addon
    if kc:
        km = kc.keymaps.get('3D View')
        if km:
            for kmi in km.keymap_items:
                if kmi.idname == LINE_OT_extrude_perpendicular.bl_idname:
                    km.keymap_items.remove(kmi)

classes = (
    LINE_OT_extrude_perpendicular,
    MODAL_PT_modal_ui,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    register_keymaps()

def unregister():
    unregister_keymaps()
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

if __name__ == "__main__":
    register()
