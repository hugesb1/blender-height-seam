# SPDX-License-Identifier: GPL-3.0-or-later
"""Height Seam Lab. Preview and export scalar height gutters without touching the source."""
from pathlib import Path
import math

import bpy
from bpy.props import BoolProperty, PointerProperty, StringProperty
from bpy_extras.io_utils import ImportHelper, ExportHelper
from mathutils import Vector
import numpy as np

from .core import solve
from .surface import join
from . import shading

MODES = ("ORIGINAL", "SECOND", "BOTH", "FIRST")
LABELS = (("Original", "原补边"), ("Second ring only", "只换第二圈"),
          ("Both rings", "两圈都换"), ("First ring only", "只换第一圈"))
NODE = "HSL Height"
MAX_PIXELS = 2048 * 2048


def tr(en, zh):
    return zh if bpy.app.translations.locale.startswith("zh") else en


def _pixels(image):
    w, h = image.size
    if not w or not h or w*h > MAX_PIXELS:
        raise ValueError(tr("Use at most 4,194,304 pixels (2K square)", "请用不超过 4194304 像素的高度图，例如 2K 正方形"))
    if image.channels != 4:
        raise ValueError("Expected Blender's RGBA pixel buffer")
    rgba = np.empty((h, w, 4), np.float32)
    image.pixels.foreach_get(rgba.ravel())
    return rgba[:, :, 0].copy()


def _pack(name, height):
    h, w = height.shape
    im = bpy.data.images.new(name, width=w, height=h, alpha=False, float_buffer=True, is_data=True)
    try:
        rgba = np.empty((h,w,4), np.float32)
        rgba[:,:,:3] = height[:,:,None]
        rgba[:,:,3] = 1
        im.pixels.foreach_set(rgba.ravel())
        im.update()
        im.pack()
        if not im.packed_file or im.file_format != 'OPEN_EXR':
            raise ValueError("Packing the floating point EXR failed")
        return im
    except Exception:
        bpy.data.images.remove(im)
        raise


def geometry(mesh, marked_only):
    if not mesh.uv_layers.active:
        raise ValueError(tr("An active UV map is required", "请先选择要使用的 UV 贴图"))
    uv_layer = mesh.uv_layers.active
    mesh.calc_loop_triangles()
    n = len(mesh.loop_triangles)
    if n > 150000:
        raise ValueError(tr("Preview limit is 150,000 triangles", "预览最多支持 15 万个三角面"))
    faces = np.empty((n,3), np.int32)
    loops = np.empty_like(faces)
    coords = np.empty((len(mesh.loops),2), np.float32)
    mesh.loop_triangles.foreach_get("vertices", faces.ravel())
    mesh.loop_triangles.foreach_get("loops", loops.ravel())
    uv_layer.uv.foreach_get("vector", coords.ravel())
    marked = None
    if marked_only:
        marked = {tuple(e.vertices) for e in mesh.edges if e.use_seam}
        if not marked:
            raise ValueError(tr("No marked seams", "没有标记为缝合边的边"))
    return faces, coords[loops], marked


def _material(image, uv_name, distance):
    mat = bpy.data.materials.new("Height Seam Lab | Neutral")
    mat.use_nodes = True
    tree = mat.node_tree
    bsdf = next(n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs['Base Color'].default_value = (0.46,0.46,0.46,1)
    bsdf.inputs['Roughness'].default_value = 0.55
    uv = tree.nodes.new("ShaderNodeUVMap")
    uv.uv_map = uv_name
    uv.location = (-980,260)
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    tex.name = NODE
    tex.interpolation = 'Cubic'
    tex.extension = 'EXTEND'
    tex.location = (-740,260)
    bump = tree.nodes.new("ShaderNodeBump")
    bump.location = (-365,260)
    bump.inputs["Distance"].default_value = distance
    bump.inputs["Strength"].default_value = 1.0
    tree.links.new(uv.outputs[0], tex.inputs[0])
    tree.links.new(tex.outputs["Color"], bump.inputs["Height"])
    tree.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _studio(scene, ob):
    scene.world = bpy.data.worlds.new("Height Seam Lab | Ambient")
    scene.world.color = (.22,.22,.22)
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.preview_samples = 5
    scene.cycles.samples = 8
    scene.cycles.use_denoising = False
    scene.cycles.use_preview_denoising = False
    scene.cycles.max_bounces = 0
    scene.render.threads_mode = 'FIXED'
    scene.render.threads = 2
    for name, vec, power in [('Key', (.75,-.7,1), 3.4), ('Fill', (-.95,.52,.42), .8)]:
        data = bpy.data.lights.new("HSL "+name, 'SUN')
        data.energy = power
        data.angle = 0.0
        lamp = bpy.data.objects.new(data.name, data)
        scene.collection.objects.link(lamp)
        lamp.location = ob.location + Vector(vec)*2
        lamp.rotation_euler = Vector(vec).to_track_quat('Z','Y').to_euler()


class HSL_Settings(bpy.types.PropertyGroup):
    source_scene: PointerProperty(type=bpy.types.Scene)
    preview_material: PointerProperty(type=bpy.types.Material)
    original: PointerProperty(type=bpy.types.Image)
    second: PointerProperty(type=bpy.types.Image)
    both: PointerProperty(type=bpy.types.Image)
    first: PointerProperty(type=bpy.types.Image)
    joined: PointerProperty(type=bpy.types.Image)
    view: StringProperty()
    summary: StringProperty()


def _tex(scene):
    mat = scene.height_seam_lab.preview_material
    if not mat or not mat.use_nodes:
        return None
    return mat.node_tree.nodes.get(NODE)


def create_preview(context, ob, height, marked_only=False, exact=True, distance=0.01,
                   use_surface=False):
    """Work on a detached base mesh. Reject ambiguous source assignments."""
    if not ob or ob.type != 'MESH' or ob.mode != 'OBJECT':
        raise ValueError(tr("Select one mesh in Object Mode", "请在物体模式下选中网格"))
    if len(ob.data.materials) > 1:
        raise ValueError(tr("Use a single texture set with one material slot", "请使用单个材质槽的网格，避免混合多个纹理集"))
    if len(ob.modifiers) or ob.data.shape_keys:
        raise ValueError(tr("Use a separate, applied copy of the exported base mesh", "请用导出的基础网格副本，不含修改器或形态键"))
    if height.size > MAX_PIXELS:
        raise ValueError("Image exceeds the preview limit")
    faces, corners, marked = geometry(ob.data, marked_only)
    sheet = None
    if use_surface:
        linear = np.array(ob.matrix_world.to_3x3())
        if not np.allclose(linear.T @ linear,np.eye(3),atol=1.e-5) or np.linalg.det(linear)<=0:
            raise ValueError(tr("Apply scale on a separate mesh copy first",
                                "请先在独立网格副本上应用缩放，避免负缩放"))
        if not exact:
            raise ValueError(tr("Surface mode requires exact pairing", "表面坡度模式只接受精确匹配"))
        sheet = join(height, faces, corners, marked)
        marked = sheet.edges
    patch = solve(height, faces, corners, marked=marked, exact=exact)
    if not patch.index.size:
        raise ValueError(tr("No safe matching samples. Check split UVs, pixel alignment and gaps",
                            "未找到安全的补边位置。请检查 UV 分岛、像素对齐和岛间距"))
    images = {}
    scene = mesh = copy = mat = None
    original = context.scene
    try:
        if use_surface:
            images["SECOND"] = _pack("HSL SECOND",patch.apply(height,"SECOND"))
            images["JOINED"] = _pack("HSL CONTINUOUS",sheet.image)
        else:
            for mode in MODES:
                images[mode] = _pack('HSL '+mode, patch.apply(height,mode))
        scene = bpy.data.scenes.new("Height Seam Lab")
        mesh = ob.data.copy()
        mesh.materials.clear()
        copy = bpy.data.objects.new("HSL | "+ob.name, mesh)
        scene.collection.objects.link(copy)
        copy.matrix_world = ob.matrix_world.copy()
        mat = _material(images["SECOND" if use_surface else "ORIGINAL"],
                        mesh.uv_layers.active.name, distance)
        mesh.materials.append(mat)
        _studio(scene, copy)
        state = scene.height_seam_lab
        state.source_scene = original
        state.preview_material = mat
        for name, im in images.items():
            setattr(state, name.lower(), im)
        if use_surface:
            shading.setup(mat,mesh,faces,sheet,images["JOINED"],NODE)
            if not shading.switch(state,_tex(scene),"SURFACE"):
                raise ValueError("Unable to connect the surface shader")
        info = patch.stats
        mode_id = "Exact" if exact else "Approx."
        state.summary = (f"{mode_id}   {info['eligible']}/{info['pairs']}   "
                         f"R1 {info['changed_first']}   R2 {info['changed_second']}")
        if use_surface:
            info.update(joined_edges=len(sheet.edges), copied_centers=sheet.pixels,
                        max_snap_texels=sheet.max_snap)
            state.summary = f"UV · {len(sheet.edges)} edges   {sheet.pixels} texels"
        scene['hsl_info'] = dict(info)
        if context.window is not None:
            context.window.scene = scene
            scene.view_layers[0].objects.active = copy
            copy.select_set(True, view_layer=scene.view_layers[0])
        return scene
    except Exception:
        if context.window and context.window.scene == scene:
            context.window.scene = original
        if scene:
            extras = [(o,o.data) for o in scene.objects if o.type == 'LIGHT']
            world = scene.world
            bpy.data.scenes.remove(scene)
            for lamp, data in extras:
                bpy.data.objects.remove(lamp,do_unlink=True)
                bpy.data.lights.remove(data)
            if world and not world.users:
                bpy.data.worlds.remove(world)
        if copy:
            bpy.data.objects.remove(copy,do_unlink=True)
        if mesh:
            bpy.data.meshes.remove(mesh)
        if mat:
            group = mat.node_tree.nodes.get(shading.GROUP)
            if group and group.node_tree:
                bpy.data.node_groups.remove(group.node_tree,do_unlink=True)
            bpy.data.materials.remove(mat)
        for im in images.values():
            bpy.data.images.remove(im)
        raise


class HSL_OT_Build(bpy.types.Operator, ImportHelper):
    bl_idname = "height_seam.build"
    bl_label = "Height Seam Lab | Import Height"
    bl_description = "Choose a scalar height file, then build a separate neutral preview scene"
    filter_glob: StringProperty(default="*.exr;*.png;*.tif;*.tiff", options={'HIDDEN'})
    marked_only: BoolProperty(name="Marked seams only / 仅标记的缝", default=False)
    use_surface: BoolProperty(default=False, options={'HIDDEN','SKIP_SAVE'})
    approximate: BoolProperty(name="Approximate UV mapping / 近似匹配", default=False,
        description="Experimental. Accept oblique edges using local UV similarity and bilinear donors")
    distance: bpy.props.FloatProperty(name="Bump distance / 凹凸距离", default=.01,
        min=0.000001,soft_max=1,precision=5)

    def execute(self, context):
        try:
            if Path(self.filepath).suffix.lower() not in {'.exr','.png','.tif','.tiff'}:
                raise ValueError("Choose an EXR, PNG or TIFF height texture")
            source = bpy.data.images.load(self.filepath, check_existing=False)
            try:
                source.colorspace_settings.name = 'Non-Color'
                height = _pixels(source)
            finally:
                bpy.data.images.remove(source)
            result = create_preview(context, context.active_object, height, self.marked_only,
                                    not self.approximate, self.distance, self.use_surface)
            self.report({'INFO'},result.height_seam_lab.summary)
        except Exception as exc:
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class HSL_OT_Show(bpy.types.Operator):
    bl_idname = "height_seam.show"
    bl_label = "Compare Height"
    mode: StringProperty()

    def execute(self, context):
        state = context.scene.height_seam_lab
        tex = _tex(context.scene)
        if state.view:
            if tex and shading.switch(state,tex,self.mode):
                return {'FINISHED'}
            self.report({'ERROR'},tr("Missing surface nodes or images","预览节点或图像缺失"))
            return {'CANCELLED'}
        if self.mode not in MODES or not tex:
            return {'CANCELLED'}
        im = getattr(state, self.mode.lower())
        if not im:
            self.report({'ERROR'}, "Preview image missing")
            return {'CANCELLED'}
        tex.image = im
        return {'FINISHED'}


class HSL_OT_Back(bpy.types.Operator):
    bl_idname = "height_seam.back"
    bl_label = "Return to source scene"

    def execute(self, context):
        source = context.scene.height_seam_lab.source_scene
        if not source or not context.window:
            return {'CANCELLED'}
        context.window.scene = source
        return {'FINISHED'}


def export_exr(image, dest):
    dest = Path(dest)
    if dest.suffix.lower() != '.exr':
        raise ValueError("Use .exr")
    if not image or not image.packed_file or image.file_format != 'OPEN_EXR' or image.is_dirty:
        raise ValueError("Select an unedited packed preview image")
    raw = image.packed_file.data
    if raw[:4] != b'\x76\x2f\x31\x01':
        raise ValueError("Expected an OpenEXR file")
    with dest.open('xb') as file:
        file.write(raw)


class HSL_OT_Export(bpy.types.Operator, ExportHelper):
    bl_idname = "height_seam.export"
    bl_label = "Export height to new EXR"
    filename_ext = ".exr"
    filter_glob: StringProperty(default="*.exr",options={'HIDDEN'})

    def execute(self,context):
        tex = _tex(context.scene)
        try:
            valid = ("SECOND","JOINED") if context.scene.height_seam_lab.view else MODES
            if tex is None or not any(tex.image == getattr(context.scene.height_seam_lab, k.lower()) for k in valid):
                raise ValueError("Choose an image from Height Seam Lab")
            export_exr(tex.image, bpy.path.abspath(self.filepath))
        except FileExistsError:
            self.report({'ERROR'},tr("File exists. Choose a new name", "文件已存在，请换一个新名字"))
            return {'CANCELLED'}
        except Exception as e:
            self.report({'ERROR'},str(e))
            return {'CANCELLED'}
        return {'FINISHED'}


class HSL_PT_Main(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_label = 'Height Seam Lab'
    bl_category = 'Height Seam'

    def draw(self,context):
        lay = self.layout
        state = context.scene.height_seam_lab
        tex = _tex(context.scene)
        if tex and state.view:
            lay.label(text=tr("Joined UV · surface slope","同点同坡度 · 三组对照"))
            for i, mode in enumerate(shading.MODES):
                lay.operator("height_seam.show", text=f"{i+1}   "+tr(*shading.LABELS[i]),
                             depress=(mode==state.view)).mode = mode
            distance = state.preview_material.node_tree.nodes.get(shading.DISTANCE)
            if distance:
                lay.prop(distance.outputs[0],"default_value",text=tr("Distance","凹凸距离"))
            lay.label(text=state.summary)
            lay.label(text=tr("Z → Rendered to inspect","按 Z 选择渲染预览"))
            lay.label(text=tr("Save a .blend copy for the shader","另存 .blend 副本以保留节点"),icon='INFO')
            if state.view != "SECOND":
                lay.label(text=tr("EXR requires the joined UV","此 EXR 需配合新 UV 使用"))
            lay.operator("height_seam.export",text=tr("Export height only","仅导出高度 EXR"),icon='EXPORT')
        elif tex:
            lay.label(text=tr("Cubic · shared Bump","三次插值 · 共用凹凸节点"))
            for index, name in enumerate(MODES):
                im = getattr(state,name.lower())
                lay.operator("height_seam.show",text=f"{index+1}   "+tr(*LABELS[index]),
                             depress=(im is not None and im == tex.image)).mode = name
            bump = next((n for n in state.preview_material.node_tree.nodes if n.type=='BUMP'),None)
            if bump:
                lay.prop(bump.inputs["Distance"],"default_value",text=tr("Distance","凹凸距离"))
            lay.label(text=tr("Eligible pairs / total · changed pixels", "可匹配边数 / 总数 · 各圈改动像素"))
            lay.label(text=state.summary)
            lay.label(text=tr("Z → Rendered to inspect","按 Z 选择渲染预览"))
            lay.operator("height_seam.export",text=tr("Export new EXR","导出新 EXR"),icon='EXPORT')
        elif not state.source_scene:
            lay.label(text=tr("Active mesh · active UV · 0–1","活动网格 · 活动 UV · 单个 0–1 区域"))
            lay.label(text=tr("Scalar height · red channel","标量高度 · 读取红通道"))
            lay.label(text=tr("For 1K–2K textures","建议 1K 或 2K 高度图"))
            lay.operator("height_seam.build",text=tr("Shared surface · 3 views","同点同坡度 · 三组对照"),
                         icon='NODETREE').use_surface=True
            lay.operator("height_seam.build",text=tr("Padding · 4 views","跨岛补边 · 四组对照"),
                         icon='IMAGE_DATA').use_surface=False
        if state.source_scene:
            lay.operator("height_seam.back",text=tr("Return to source","返回原场景"),icon='BACK')


CLASSES = (HSL_Settings,HSL_OT_Build,HSL_OT_Show,HSL_OT_Export,HSL_OT_Back,HSL_PT_Main)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.height_seam_lab = PointerProperty(type=HSL_Settings)


def unregister():
    del bpy.types.Scene.height_seam_lab
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
