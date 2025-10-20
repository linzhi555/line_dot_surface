"""
执行点线面操作插件
使用方法：
1. 触发操作：快捷键 shift+crtl+l 或者 侧边栏 -> MyAddons -> 点线面操作按钮
2. 鼠标左键点击一个面的一个点作为基础点, 会创建一个基础线段
   , 此时进入挤出线段状态，使用鼠标滚轮调整线段长度
3. 再次点击鼠标左键，进入挤出面状态，鼠标滚轮调整挤出面的宽度
4. 再次点击 鼠标左键，进入挤出体状态，鼠标滚轮调整挤出体的高度
5. 在上述挤出线段，挤出面状态，挤出体状态三个状态下，按下Esc则放弃该操作
6. 在上述挤出线段，挤出面状态，挤出体状态三个状态下，按下鼠标右键则在该阶段提前结束
"""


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
from mathutils.geometry import intersect_line_plane
class MYADDONS_OT_dot_line_surface(bpy.types.Operator):
    """执行点线面操作"""
    bl_idname = "myaddons.dot_line_surface"
    bl_label = "Dot Line Surface Operator"
    bl_description = "创建垂直于射线表面的线段并设置长度"
    bl_options = {'REGISTER', 'UNDO'}
    bl_category = 'View'

    # 内部变量
    line_object = None
    hit_location = Vector()

    length = 5.0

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
        """ 管理operator的模态切换 """
        if event.type in {'LEFTMOUSE'} and event.value == 'PRESS':
            if self.state == self.STATE_CHOOSE_POINT:
                hit_location = self.raycast_surface(context, event)
                self.hit_location = hit_location

                if hit_location == None:
                    self.report({'INFO'},f"选取点失败请重新选取")
                    return {'RUNNING_MODAL'}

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
            elif self.state == self.STATE_EXTRUDE_CUBE:
                self.finish_operation(context)
                return {'FINISHED'}
            else:
                return {'FINISHED'}


        # 处理取消操作
        elif event.type in {'ESC'} and event.value == 'PRESS':
            self.cancel_operation(context)
            return {'CANCELLED'}

        # 处理中途结束的指令
        elif event.type in {'RIGHTMOUSE'} and event.value == 'PRESS':
            if self.state in {self.STATE_EXTRUDE_CUBE,self.STATE_EXTRUDE_LINE,self.STATE_EXTRUDE_SURFACE}:
                self.finish_operation(context)
                return {'FINISHED'}
            else:
                return {'RUNNING_MODAL'}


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
        """根据viewport获取当前和屏幕正交平行或垂直的三个方向向量（右，上，前）"""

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


        #self.report({"INFO"},f"viewport dirction right_dir: {right_dir}, up_dir: {up_dir}, forward_dir: {forward_dir}")

        self.line_direction = right_dir
        self.surface_direction = up_dir
        self.cube_direction = forward_dir


    def raycast_surface(self, context, event):
        """
        执行射线检测获取基准点
        如果射线被物体的面阻挡则选择阻挡点，否则选取与xy平面的交点
        """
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

        if result:
            return location


        # 没有物体被射中，使用 xy地面作为基准点选取面
        plane_point = Vector((0.0, 0.0, 0.0))
        plane_normal = Vector((0.0, 0.0, 1.0))

        hit_location = intersect_line_plane(
            ray_origin,
            ray_origin + ray_vector,  # 射线上的另一点
            plane_point,
            plane_normal
        )

        return hit_location

    def create_line(self, context):
        """创建基准线段对象"""
        direction = self.line_direction
        end_point = self.hit_location + direction * self.length

        mesh = bpy.data.meshes.new("MyObjectMesh")
        mesh.from_pydata([self.hit_location, end_point], [(0, 1)], [])

        self.line_object = bpy.data.objects.new("MyObject", mesh)

        context.collection.objects.link(self.line_object)

        context.view_layer.objects.active = self.line_object
        self.line_object.select_set(True)

        self.line_object.display_type = 'WIRE'
        self.line_object.show_in_front = True

    def line_to_surface(self):
        """将线对象转换为面"""
        direction = self.surface_direction
        mesh = self.line_object.data

        bm = bmesh.new()
        bm.from_mesh(mesh)
        bm.verts.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()


        target_edge = bm.edges[0]

        v_a = target_edge.verts[0]
        v_b = target_edge.verts[1]

        new_co_c = v_a.co + self.surface_direction * self.length
        v_c = bm.verts.new(new_co_c)

        new_co_d = v_b.co + self.surface_direction * self.length
        v_d = bm.verts.new(new_co_d)

        e_c = bm.edges.new((v_c, v_d))
        e_ac = bm.edges.new((v_a, v_c))
        e_bd = bm.edges.new((v_b, v_d))

        new_face = bm.faces.new((v_a, v_b, v_d, v_c))

        bm.to_mesh(mesh)
        bm.free()
        mesh.update()

    def surface_to_cube(self):
        """将面对象转换为体"""
        direction = self.cube_direction
        mesh = self.line_object.data

        bm = bmesh.new()
        bm.from_mesh(mesh)
        bm.verts.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

        ret = bmesh.ops.extrude_face_region(
            bm,
            geom=[bm.faces[0]]
        )

        new_geom = ret['geom'] # 获取所有新创建的元素
        new_verts = [e for e in new_geom if isinstance(e, bmesh.types.BMVert)]

        bm.verts.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

        move_vector = self.cube_direction * self.length

        bmesh.ops.translate(
                bm,
                verts = new_verts,
                vec = move_vector
        )

        bm.to_mesh(mesh)
        bm.free()
        mesh.update()

    def update_object(self):
        """ 根据self.length在不同状态下改变挤出的数值 """
        if not self.line_object or not self.line_object.data:
            return

        mesh = self.line_object.data

        bm = bmesh.new()
        bm.from_mesh(mesh)
        bm.verts.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()


        if self.state == self.STATE_EXTRUDE_LINE:
            delta_length = self.length - (bm.verts[1].co-bm.verts[0].co).length
            verts = [bm.verts[1]]
            move_vector = self.line_direction * delta_length
            bmesh.ops.translate(
                bm,
                verts = verts,
                vec = move_vector
            )
            self.report({"INFO"},f"当前线挤出数值: {self.length}")


        elif self.state == self.STATE_EXTRUDE_SURFACE:
            delta_length = self.length - (bm.verts[2].co-bm.verts[0].co).length
            verts = [bm.verts[2], bm.verts[3]]
            move_vector = self.surface_direction * delta_length
            bmesh.ops.translate(
                bm,
                verts = verts,
                vec = move_vector
            )
            self.report({"INFO"},f"当前面挤出数值: {self.length}")


        elif self.state == self.STATE_EXTRUDE_CUBE:

            delta_length = self.length - (bm.verts[4].co-bm.verts[0].co).length
            verts = [bm.verts[4], bm.verts[5] , bm.verts[6] , bm.verts[7]]
            move_vector = self.cube_direction * delta_length
            bmesh.ops.translate(
                bm,
                verts = verts,
                vec = move_vector
            )
            self.report({"INFO"},f"当前体挤出数值: {self.length}")

        bm.to_mesh(mesh)
        bm.free()
        mesh.update()


    def finish_operation(self, context):
        """完成操作，设置最终属性"""

        self.report({'INFO'},f"操作完成")
        self.state = self.STATE_NONE
        if self.line_object:

            self.line_object.show_in_front = False
            self.line_object.display_type = "SOLID"

            bpy.ops.object.select_all(action='DESELECT')
            self.line_object.select_set(True)
            context.view_layer.objects.active = self.line_object

    def cancel_operation(self, context):
        """取消操作，清理资源"""
        if self.line_object:
            bpy.data.objects.remove(self.line_object)

        bpy.ops.object.select_all(action='DESELECT')


class MYADDONS_PT_modal_ui(bpy.types.Panel):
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
        layout.operator("myaddons.dot_line_surface", text="点线面操作")

def register_keymaps():
    wm = bpy.context.window_manager
    kc = wm.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name='3D View', space_type='VIEW_3D')
        kmi = km.keymap_items.new(
            MYADDONS_OT_dot_line_surface.bl_idname,
            'L', 'PRESS', ctrl=True, shift=True
        )

def unregister_keymaps():
    wm = bpy.context.window_manager
    kc = wm.keyconfigs.addon
    if kc:
        km = kc.keymaps.get('3D View')
        if km:
            for kmi in km.keymap_items:
                if kmi.idname == MYADDONS_OT_dot_line_surface.bl_idname:
                    km.keymap_items.remove(kmi)

classes = (
    MYADDONS_OT_dot_line_surface,
    MYADDONS_PT_modal_ui,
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
