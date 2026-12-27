# SPDX-License-Identifier: GPL-3.0-or-later
"""Bridge from Blender loop attributes to the two normal-map workflows."""
from pathlib import Path
import bpy
import numpy as np

from . import shading
from .normal_field import Geometry, Surface, bake
from .normal_fit import repair
from .normal_png import dimensions, write_new

TEX = 'HSL Normal Texture'
CONVERT = 'HSL Tangent Normal'
UV = 'HSL Normal UV'


def valid_object(ob):
    if not ob or ob.type!='MESH' or ob.mode!='OBJECT' or not ob.data.uv_layers.active:
        raise ValueError("Object Mode · select one mesh with an active UV. 请选择带 UV 的网格")
    if len(ob.data.materials)>1 or len(ob.modifiers) or ob.data.shape_keys:
        raise ValueError("Use one material on an applied copy without shape keys or modifiers")
    if len(ob.data.loop_triangles)>150000:
        raise ValueError("Use at most 150000 triangles")
    matrix = np.asarray(ob.matrix_world.to_3x3())
    if not np.allclose(matrix.T @ matrix,np.eye(3),atol=1.e-5) or np.linalg.det(matrix)<=0:
        raise ValueError("Apply scale on a copy first. 请在副本上应用缩放")


def extract(mesh, name):
    """Call this only on a temporary copy. Tangents are computed on original UVs."""
    mesh.calc_loop_triangles()
    count = len(mesh.loop_triangles)
    if not 0<count<=150000:
        raise ValueError("Use 1–150000 triangles")
    if name not in mesh.uv_layers:
        raise ValueError("Original UV layer is missing")
    mesh.calc_tangents(uvmap=name)
    faces = np.empty((count,3),np.int32)
    loops = np.empty_like(faces)
    mesh.loop_triangles.foreach_get('vertices',faces.ravel())
    mesh.loop_triangles.foreach_get('loops',loops.ravel())

    def read(data, attr, dims):
        out = np.empty((len(mesh.loops),dims),np.float32)
        data.foreach_get(attr,out.ravel())
        return out[loops].astype(np.float64)

    geom = Geometry(faces,read(mesh.uv_layers[name].uv,'vector',2),
                    read(mesh.corner_normals,'vector',3),read(mesh.loops,'tangent',3),
                    read(mesh.loops,'bitangent_sign',1)[:,:,0])
    return geom, read


def _compute(data, layout, path, surface=None):
    keys, colors, stats = repair(data,layout,surface)
    if stats['rejected']:
        raise ValueError("Validation rejected the fit. Try a shorter marked seam. 校验未通过，未写入文件")
    if surface is None and not len(keys):
        raise ValueError("No safe change found. 未找到需要修正的岛外像素")
    data.reshape(-1,3)[keys] = colors
    write_new(path,data)
    return stats


def bake_surface(scene, scale, path, read_height):
    state = scene.height_seam_lab
    items = [o for o in scene.objects if o.type=='MESH' and o.active_material==state.preview_material]
    if state.view!='SURFACE' or len(items)!=1 or not state.joined or state.joined.is_dirty:
        raise ValueError("Select the unedited shared surface (view 3) first. 请先选择未修改的第 3 组")
    valid_object(items[0])
    nodes = state.preview_material.node_tree.nodes
    name = nodes[shading.ORIGINAL_UV].uv_map
    joined = nodes[shading.JOINED_UV].uv_map
    value = nodes[shading.DISTANCE].outputs[0].default_value
    height = read_height(state.joined)
    shape = tuple(int(s)*scale for s in height.shape)
    if min(shape)<1 or max(shape)>4096:
        raise ValueError("Choose a smaller multiplier. 输出的长边不能超过 4096")
    mesh = items[0].data.copy()
    try:
        geom, read = extract(mesh,name)
        group = nodes[shading.GROUP].node_tree
        def field(key):
            names = [n.attribute_name for n in group.nodes
                     if n.type=='ATTRIBUTE' and n.attribute_name.startswith(key)]
            if len(names)!=1 or names[0] not in mesh.attributes:
                raise ValueError("Missing shared-gradient attribute")
            attr = mesh.attributes[names[0]]
            if attr.domain!='CORNER' or attr.data_type!='FLOAT_VECTOR':
                raise ValueError("Expected a per-corner gradient")
            return read(attr.data,'vector',3)
        surface = Surface(height,read(mesh.uv_layers[joined].uv,'vector',2),
                          field('HSL dU'),field('HSL dV'),value)
    finally:
        bpy.data.meshes.remove(mesh)
    layout = geom.layout(shape,joined=surface.coords)
    result = bake(layout,surface)
    stats = _compute(result,layout,path,surface)
    stats.update(width=shape[1],height=shape[0],distance=value)
    return name,stats


def read_png(path, flip=False):
    w,h,bits = dimensions(path)
    image = bpy.data.images.load(str(path),check_existing=False)
    try:
        image.alpha_mode = 'CHANNEL_PACKED'
        image.colorspace_settings.name = 'Non-Color'
        if tuple(image.size)!=(w,h) or image.channels!=4 or (bits==16 and not image.is_float):
            raise ValueError("Blender could not preserve the required PNG depth")
        data = np.empty((h,w,3),np.uint16)
        # Limit temporary Python floats for large frames. Do not keep a second
        # 4K RGBA float buffer on top of Blender's image and the RGB16 output.
        pixels = image.pixels
        for y in range(0,h,16):
            end = min(y+16,h)
            a = np.asarray(pixels[y*w*4:end*w*4],np.float32).reshape(end-y,w,4)
            if np.any(a[:,:,3]<1):
                raise ValueError("Use RGB or fully opaque RGBA. 不支持含透明或打包数据的 Alpha")
            data[y:end] = np.rint(a[:,:,:3].clip(0,1)*65535.).astype(np.uint16)
        if flip:
            data[:,:,1] = 65535-data[:,:,1]
        return data
    finally:
        bpy.data.images.remove(image)


def repair_file(ob, source, path, marked_only=False, flip=False):
    valid_object(ob)
    w,h,_ = dimensions(source)
    name = ob.data.uv_layers.active.name
    mesh = ob.data.copy()
    try:
        marked = {tuple(e.vertices) for e in mesh.edges if e.use_seam} if marked_only else None
        geom, _ = extract(mesh,name)
    finally:
        bpy.data.meshes.remove(mesh)
    pixels = read_png(source,flip)
    layout = geom.layout((h,w),marked)
    stats = _compute(pixels,layout,path)
    stats.update(width=w,height=h)
    return name,stats


def result_path(source):
    source = Path(source)
    for k in range(1000):
        extra = '' if not k else '_'+str(k).zfill(3)
        path = source.with_name(source.stem+'_HSL_GL16'+extra+'.png')
        if not path.exists():
            return path
    raise ValueError("Choose another file name")


def packed_png(path):
    image = bpy.data.images.load(str(path),check_existing=False)
    try:
        image.colorspace_settings.name = 'Non-Color'
        image.alpha_mode = 'CHANNEL_PACKED'
        image.pack()
        if not image.packed_file:
            raise ValueError("Could not pack the preview image")
        return image
    except Exception:
        bpy.data.images.remove(image)
        raise


def show(state, image, name, mode):
    """Connect a plain Image Texture and Normal Map to the isolated preview."""
    nt = state.preview_material.node_tree
    bsdf = nt.nodes[shading.OUTPUT]
    def ensure(key,kind,location):
        if key not in nt.nodes:
            new = nt.nodes.new(kind)
            new.name = key
            new.location = location
        return nt.nodes[key]
    uv = ensure(UV,'ShaderNodeUVMap',(-980,-610))
    uv.uv_map = name
    tex = ensure(TEX,'ShaderNodeTexImage',(-740,-610))
    tex.image = image
    tex.interpolation = 'Cubic'
    tex.extension = 'EXTEND'
    converter = ensure(CONVERT,'ShaderNodeNormalMap',(-365,-610))
    converter.space = 'TANGENT'
    converter.uv_map = name
    converter.inputs['Strength'].default_value = 1.
    nt.links.new(uv.outputs[0],tex.inputs[0])
    nt.links.new(tex.outputs['Color'],converter.inputs['Color'])
    nt.links.new(converter.outputs['Normal'],bsdf.inputs['Normal'])
    state.view = mode


def attach(scene,path,name):
    state = scene.height_seam_lab
    current = packed_png(path)
    old = state.normal_map
    state.normal_map = current
    state.normal_uv = name
    show(state,current,name,'NORMAL')
    if old and not old.users and not old.is_dirty:
        bpy.data.images.remove(old)


def compare(context, ob, source, path, name, studio, stats):
    """Compare a supplied GL map with its repaired copy. No source edits."""
    original = context.scene
    scene = mesh = obj = mat = first = second = None
    try:
        first = packed_png(source)
        second = packed_png(path)
        scene = bpy.data.scenes.new('Height Seam Lab | Normal')
        mesh = ob.data.copy()
        mesh.materials.clear()
        obj = bpy.data.objects.new('HSL | '+ob.name,mesh)
        scene.collection.objects.link(obj)
        obj.matrix_world = ob.matrix_world.copy()
        mat = bpy.data.materials.new('HSL | Normals')
        mat.use_nodes = True
        bsdf = next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
        bsdf.name = shading.OUTPUT
        bsdf.location = (10,-610)
        bsdf.inputs['Roughness'].default_value = .55
        bsdf.inputs['Base Color'].default_value = (.46,.46,.46,1)
        mesh.materials.append(mat)
        studio(scene,obj)
        state = scene.height_seam_lab
        state.source_scene = original
        state.preview_material = mat
        state.normal_uv = name
        state.normal_source = first
        state.normal_map = second
        scene['hsl_normal'] = stats
        show(state,second,name,'NORMAL')
        if context.window:
            context.window.scene = scene
            scene.view_layers[0].objects.active = obj
            obj.select_set(True,view_layer=scene.view_layers[0])
        return scene
    except Exception:
        if scene:
            if context.window and context.window.scene==scene:
                context.window.scene = original
            extras = [(o,o.data) for o in scene.objects if o.type=='LIGHT']
            world = scene.world
            bpy.data.scenes.remove(scene)
            for lamp,light in extras:
                bpy.data.objects.remove(lamp,do_unlink=True)
                bpy.data.lights.remove(light)
            if world and not world.users:
                bpy.data.worlds.remove(world)
        for block,collection in [(obj,bpy.data.objects),(mesh,bpy.data.meshes),
                                 (mat,bpy.data.materials),(first,bpy.data.images),
                                 (second,bpy.data.images)]:
            if block:
                collection.remove(block,do_unlink=True)
        raise
