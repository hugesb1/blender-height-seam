# SPDX-License-Identifier: GPL-3.0-or-later
"""End-to-end normal export, collapsed-padding control, repair and portable demo.

Run only in a fresh Blender background process. See tests/README.md.
"""
from pathlib import Path
import hashlib
import json
import sys

import bpy
import numpy as np
from mathutils import Vector

assert bpy.app.background and not bpy.data.filepath
args = sys.argv[sys.argv.index('--')+1:]
out = Path(args[0]).resolve()
out.mkdir(exist_ok=False)
root = Path(__file__).resolve().parents[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
if '--installed' in args:
    import addon_utils
    addon_utils.enable('bl_ext.user_default.height_seam',default_set=False)
    hsl = sys.modules['bl_ext.user_default.height_seam']
else:
    sys.path.insert(0,str(root))
    import height_seam as hsl
    hsl.register()

bn = hsl.blender_normal
ops = bpy.ops.height_seam
src = root/'examples'
assert bpy.ops.wm.obj_import(filepath=str(src/'slope.obj'))=={'FINISHED'}
original = bpy.context.scene
ob = bpy.context.active_object
uv = ob.data.uv_layers.active.name
original_uv = [tuple(s.uv) for s in ob.data.uv_layers.active.data]
assert ops.build(filepath=str(src/'slope.exr'),distance=.11,use_surface=True)=={'FINISHED'}
surface_scene = bpy.context.scene
state = surface_scene.height_seam_lab
surface_ob = bpy.context.active_object
baked = out/'slope_baked_GL16.png'
assert ops.bake_normal(filepath=str(baked),scale='4',preview=True)=={'FINISHED'}
info = dict(bake=surface_scene['hsl_normal'].to_dict())
assert state.view=='NORMAL' and state.normal_map.packed_file
assert state.normal_map.colorspace_settings.name=='Non-Color'
assert tuple(state.normal_map.size)==(512,512)
assert info['bake']['linear_after']<.04 and info['bake']['cubic_after']<.04


def check_material(s, name):
    nodes = s.preview_material.node_tree.nodes
    bsdf = nodes[hsl.shading.OUTPUT]
    normal = bsdf.inputs['Normal'].links[0].from_node
    assert normal.type=='NORMAL_MAP' and normal.uv_map==uv
    assert normal.space=='TANGENT' and normal.inputs['Strength'].default_value==1
    tex = normal.inputs['Color'].links[0].from_node
    assert tex.interpolation=='Cubic' and tex.extension=='EXTEND'
    assert tex.inputs['Vector'].links[0].from_node.uv_map==uv
    assert tex.image==getattr(s,name)


check_material(state,'normal_map')
for mode in ['SECOND','JOINED','SURFACE','NORMAL','SURFACE']:
    assert ops.show(mode=mode)=={'FINISHED'} and state.view==mode
    if mode=='NORMAL':
        check_material(state,'normal_map')
digest = hashlib.sha256(baked.read_bytes()).digest()
try:
    ops.bake_normal(filepath=str(baked),scale='1')
except RuntimeError:
    pass
else:
    raise AssertionError("Expected overwrite refusal")
assert hashlib.sha256(baked.read_bytes()).digest()==digest
assert ops.show(mode='NORMAL')=={'FINISHED'}
rgb = bn.read_png(baked)
# Synthetic reverse experiment. Copy the interior edge to each of the first
# four exterior rows. Interior data on both islands remains bit identical.
bad = rgb.copy()
for i in range(4):
    bad[64:320,160+i] = rgb[64:320,159]
    bad[351-i,64:320] = rgb[352,64:320]
control = out/'slope_repeat_GL16.png'
bn.write_new(control,bad)
np.testing.assert_array_equal(bn.read_png(control),bad)
assert ops.back()=={'FINISHED'} and bpy.context.scene==original
assert ops.repair_normal(filepath=str(control),preview=True)=={'FINISHED'}
compare_scene = bpy.context.scene
pair = compare_scene.height_seam_lab
assert compare_scene!=original and pair.normal_source and pair.normal_map
fixed = out/'slope_repeat_GL16_HSL_GL16.png'
resolved = bn.read_png(fixed)
info['repair'] = compare_scene['hsl_normal'].to_dict()
assert info['repair']['linear_after']<.04 and info['repair']['cubic_after']<.04
assert info['repair']['linear_before']>.5 and info['repair']['cubic_before']>.5
covered = np.zeros((512,512),bool)
covered[64:320,32:160] = True
covered[352:480,64:320] = True
np.testing.assert_array_equal(resolved[covered],bad[covered])
info['interior_centers'] = int(covered.sum())
info['interior_changed'] = int(np.any(resolved[covered]!=bad[covered],axis=1).sum())
assert np.count_nonzero(np.any(resolved!=bad,axis=2))==info['repair']['changed']
for mode in ['INPUT','NORMAL']:
    assert ops.show(mode=mode)=={'FINISHED'}
    check_material(pair,'normal_map' if mode=='NORMAL' else 'normal_source')
assert ops.back()=={'FINISHED'}
assert ob.data.uv_layers.active.name==uv and len(ob.data.uv_layers)==1
assert original_uv==[tuple(s.uv) for s in ob.data.uv_layers.active.data]
assert not ob.data.materials
assert bn.result_path(control)!=fixed
# Re-import the control as -Y. The result is still +Y and matches exactly.
dx = bad.copy()
dx[:,:,1] = 65535-dx[:,:,1]
source_dx = out/'control_dx.png'
bn.write_new(source_dx,dx)
assert ops.repair_normal(filepath=str(source_dx),directx=True,preview=True)=={'FINISHED'}
np.testing.assert_array_equal(bn.read_png(out/'control_dx_HSL_GL16.png'),resolved)
assert bpy.context.scene==original
print('MEASURED',json.dumps(info),flush=True)
(out/'normal_metrics.json').write_text(json.dumps(info,indent=2)+'\n',encoding='utf8')

# Round-trip the actual extension scenes before constructing the portable demo.
bpy.context.window.scene = surface_scene
testfile = out/'reload-test.blend'
bpy.ops.wm.save_as_mainfile(filepath=str(testfile))
bpy.ops.wm.open_mainfile(filepath=str(testfile),load_ui=False,use_scripts=False)
surface_scene = bpy.context.scene
state = surface_scene.height_seam_lab
surface_ob = next(ob for ob in surface_scene.objects if ob.type=='MESH')
check_material(state,'normal_map')
assert ops.show(mode='SURFACE')=={'FINISHED'}
assert ops.show(mode='NORMAL')=={'FINISHED'}
compare_scene = next(sc for sc in bpy.data.scenes if sc.height_seam_lab.normal_source)
bpy.context.window.scene = compare_scene
pair = compare_scene.height_seam_lab
assert ops.show(mode='INPUT')=={'FINISHED'}
check_material(pair,'normal_source')
assert ops.show(mode='NORMAL')=={'FINISHED'}
check_material(pair,'normal_map')


def demonstration():
    """One neutral mesh, one camera, and three directions selected by frame."""
    scene = bpy.data.scenes.new('UV seam | 1 repeated · 2 repaired · 3 shared')
    bpy.context.window.scene = scene
    mesh = surface_ob.data.copy()
    mesh.materials.clear()
    copy = bpy.data.objects.new('Slope | original split UV',mesh)
    copy.matrix_world = surface_ob.matrix_world.copy()
    scene.collection.objects.link(copy)
    scene.view_layers[0].objects.active = copy
    copy.select_set(True,view_layer=scene.view_layers[0])
    mat = bpy.data.materials.new('Frame 1 | 2 | 3')
    mesh.materials.append(mat)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type=='BSDF_PRINCIPLED')
    bsdf.inputs['Base Color'].default_value = (.46,.46,.46,1)
    bsdf.inputs['Roughness'].default_value = .55
    bsdf.inputs['Emission Color'].default_value = (.035,.035,.035,1)
    bsdf.inputs['Emission Strength'].default_value = 1

    def node(kind,x,y,title):
        n = nt.nodes.new(kind)
        n.label = title
        n.location = x,y
        return n

    split = node('ShaderNodeUVMap',-1550,200,'Original split UV')
    split.uv_map = uv

    def branch(image,y,title):
        tex = node('ShaderNodeTexImage',-1300,y,title)
        tex.image = image
        tex.interpolation = 'Cubic'
        tex.extension = 'EXTEND'
        nt.links.new(split.outputs[0],tex.inputs[0])
        normal = node('ShaderNodeNormalMap',-950,y,'OpenGL · strength 1')
        normal.uv_map = uv
        nt.links.new(tex.outputs['Color'],normal.inputs['Color'])
        return normal.outputs['Normal']

    before = branch(pair.normal_source,410,'1 · Repeated border')
    after = branch(pair.normal_map,-40,'2 · Repaired exterior only')
    third = node('ShaderNodeGroup',-950,-510,'3 · Shared height gradient')
    third.node_tree = state.preview_material.node_tree.nodes[hsl.shading.GROUP].node_tree
    third.inputs['Distance'].default_value = .11
    atlas = node('ShaderNodeUVMap',-1300,-510,'Continuous height UV')
    atlas.uv_map = state.preview_material.node_tree.nodes[hsl.shading.JOINED_UV].uv_map
    nt.links.new(atlas.outputs[0],third.inputs['UV'])

    def select(left,right,x,y,when):
        switch = node('ShaderNodeMixRGB',x,y,'Select on frame '+str(when))
        switch.use_clamp = False
        nt.links.new(left,switch.inputs[1])
        nt.links.new(right,switch.inputs[2])
        for frame in (1,2,3):
            switch.inputs[0].default_value = float(frame>=when)
            switch.inputs[0].keyframe_insert(data_path='default_value',frame=frame)
        return switch.outputs[0]

    switch = select(select(before,after,-700,210,2),third.outputs['Normal'],-450,40,3)
    nt.links.new(switch,bsdf.inputs['Normal'])
    hsl._studio(scene,copy)
    for obj in scene.objects:
        if obj.type=='LIGHT':
            if 'Fill' in obj.name:
                obj.hide_render = obj.hide_viewport = True
            else:
                obj.rotation_euler = Vector((1,.12,.78)).to_track_quat('Z','Y').to_euler()
    camera = bpy.data.cameras.new('Fixed orthographic')
    camera.type = 'ORTHO'
    camera.ortho_scale = .52
    cam = bpy.data.objects.new('Look at seam',camera)
    scene.collection.objects.link(cam)
    cam.location = (0,0,3)
    scene.camera = cam
    scene.render.resolution_x = 820
    scene.render.resolution_y = 520
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'BW'
    scene.render.dither_intensity = 0
    for prop in ('filename','date','time','render_time','memory','frame','scene','camera'):
        setattr(scene.render,'use_stamp_'+prop,False)
    scene.render.filepath = '//result_'
    scene.cycles.samples = 8
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.seed = 31
    scene.world.cycles.sampling_method = 'NONE'
    scene.frame_start = 1
    scene.frame_end = 3
    for i,title in enumerate(('Repeated padding','Repaired PNG','Live reference'),1):
        scene.timeline_markers.new(title,frame=i)
    scene.frame_set(2)
    for sc in list(bpy.data.scenes):
        if sc != scene:
            bpy.data.scenes.remove(sc)
    bpy.data.orphans_purge(do_recursive=True)
    for image in bpy.data.images:
        if image.type in {'RENDER_RESULT','COMPOSITING'}:
            continue
        assert image.packed_file, image.name
        # Clear fixed-size legacy path buffers before assigning portable names.
        filename = image.name if image.name.endswith('.png') else 'surface.exr'
        image.filepath_raw = '//'+('_'*820)
        image.filepath_raw = '//'+filename
        for part in image.packed_files:
            part.filepath = '//'+('_'*820)
            part.filepath = image.filepath_raw
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type=='FILE_BROWSER' and space.params:
                    space.params.directory = b'/'*500
                    space.params.directory = b'//'
    for area in bpy.context.screen.areas:
        if area.type=='VIEW_3D':
            space = area.spaces.active
            space.region_3d.view_perspective = 'CAMERA'
            space.region_3d.view_camera_zoom = 14
            space.overlay.show_overlays = False
            space.shading.type = 'RENDERED'
    demo = out/'Height-Seam-Demo.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(demo),compress=False,relative_remap=False)
    bpy.ops.wm.open_mainfile(filepath=str(demo),load_ui=False,use_scripts=False)
    sc = bpy.context.scene
    assert len(bpy.data.scenes)==1 and sc.frame_current==2
    if '--render' in args:
        for i,label in enumerate(('REPEAT','REPAIRED','REFERENCE'),1):
            sc.frame_set(i)
            sc.render.filepath = str(out/(label+'.png'))
            bpy.ops.render.render(write_still=True)


demonstration()
print('NORMAL_OK',bpy.app.version_string,flush=True)
