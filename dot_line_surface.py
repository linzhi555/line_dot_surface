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

    # 挤出点线面的方向
    line_direction = Vector()
    surface_direction = Vector()
    cube_direction = Vector()

    STATE_NONE = "STATE_NONE"                           # 非处理状态
    STATE_CHOOSE_POINT = "STATE_CHOOSE_POINT"           # 等待选取初始点
    STATE_EXTRUDE_LINE = "STATE_EXTRUDE_LINE"           # 挤出线
    STATE_EXTRUDE_SURFACE = "STATE_EXTRUDE_SURFACE"     # 挤出面
    STATE_EXTRUDE_CUBE = "STATE_EXTRUDE_CUBE"           # 挤出立方体

    state = STATE_NONE

    def modal(self, context, event):

        # 管理模态的转换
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
                self.report({'INFO'},f"开始挤出面")
                self.line_to_surface()
                return {'RUNNING_MODAL'}

            elif self.state == self.STATE_EXTRUDE_SURFACE:
                self.state = self.STATE_EXTRUDE_CUBE
                self.report({'INFO'},f"开始挤出立方体")
                self.surface_to_cube()
                return {'RUNNING_MODAL'}
            elif self.state == self.STATE_EXTRUDE_SURFACE:
                self.report({'INFO'},f"操作完成")
                self.state = self.STATE_NONE
                return {'FINISHED'}
            else:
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
        self.get_viewport_direction(context)
        return {'RUNNING_MODAL'}


    def get_viewport_direction(self,context):
        # 检查是否有有效的3D视图空间数据
        if not hasattr(context, 'space_data') or not context.space_data:
            return None

        space_data = context.space_data

        # 确保是3D视图
        if space_data.type != 'VIEW_3D':
            return None

        # 获取区域3D数据
        rv3d = space_data.region_3d
        if not rv3d:
            return None

        # 从视图矩阵的逆矩阵中提取方向向量
        view_matrix_inv = rv3d.view_matrix.inverted()

        # 提取方向向量并归一化
        right_dir = Vector((view_matrix_inv[0][0], view_matrix_inv[1][0], view_matrix_inv[2][0])).normalized()
        up_dir = Vector((view_matrix_inv[0][1], view_matrix_inv[1][1], view_matrix_inv[2][1])).normalized()
        forward_dir = Vector((view_matrix_inv[0][2], view_matrix_inv[1][2], view_matrix_inv[2][2])).normalized()

        self.report({"INFO"},f"viewport dirction right_dir: {right_dir}, up_dir: {up_dir}, forward_dir: {forward_dir}")

        self.line_direction = right_dir
        self.surface_direction = up_dir
        self.cube_direction = forward_dir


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
        direction = self.line_direction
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

    def line_to_surface(self):
        direction = self.surface_direction
        mesh = self.line_object.data
        new_vert_0 = mesh.vertices[0].co.copy()
        new_vert_0 += direction * self.length
        new_vert_1 = mesh.vertices[1].co.copy()
        new_vert_1 += direction * self.length

        mesh.vertices.add(2)
        mesh.vertices[-2].co = new_vert_0
        mesh.vertices[-1].co = new_vert_1

        mesh.edges.add(3)
        mesh.edges[-1].vertices = [2,3]
        mesh.edges[-2].vertices = [0,2]
        mesh.edges[-3].vertices = [1,3]
        mesh.update()

    def surface_to_cube(self):
        direction = self.cube_direction
        mesh = self.line_object.data

        for i in range(0,4):
            new_vert = mesh.vertices[i].co.copy()
            new_vert += direction * self.length
            mesh.vertices.add(1)
            mesh.vertices[-1].co = new_vert

        mesh.edges.add(8)
        mesh.edges[-1].vertices = [6,7]
        mesh.edges[-2].vertices = [4,6]
        mesh.edges[-3].vertices = [5,7]
        mesh.edges[-4].vertices = [4,5]

        mesh.edges[-5].vertices = [0,4]
        mesh.edges[-6].vertices = [1,5]
        mesh.edges[-7].vertices = [2,6]
        mesh.edges[-8].vertices = [3,7]

        mesh.update()


    def update_object(self):
        if not self.line_object or not self.line_object.data:
            return

        # 更新顶点位置
        mesh = self.line_object.data

        if self.state == self.STATE_EXTRUDE_LINE:
            direction = self.line_direction
            end_point = self.hit_location + direction * self.length

            if len(mesh.vertices) >= 2:
                mesh.vertices[0].co = self.hit_location
                mesh.vertices[1].co = end_point
                mesh.update()

        elif self.state == self.STATE_EXTRUDE_SURFACE:
            direction = self.surface_direction
            new_vert_1 = mesh.vertices[0].co.copy()
            new_vert_1 += direction * self.length
            new_vert_2 = mesh.vertices[1].co.copy()
            new_vert_2 += direction * self.length
            if len(mesh.vertices) >= 4:
                mesh.vertices[2].co = new_vert_1
                mesh.vertices[3].co = new_vert_2
                mesh.update()

        elif self.state == self.STATE_EXTRUDE_CUBE:
            direction = self.cube_direction
            for i in range(0,4):
                new_vert = mesh.vertices[i].co.copy()
                new_vert += direction * self.length
                mesh.vertices[4+i].co = new_vert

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
