# SPDX-License-Identifier: GPL-3.0-or-later
"""Run in a clean background Blender, never in a working scene.
blender -b --factory-startup --disable-autoexec -t 1 --python-exit-code 1 --python tests/blender_smoke.py -- OUTPUT
Optionally append --installed to use the installed extension.
"""
from pathlib import Path
import sys
import bpy
import numpy as np

assert bpy.app.background and not bpy.data.filepath
args = sys.argv[sys.argv.index("--")+1:]
target = Path(args[0]).resolve()
target.mkdir(exist_ok=False)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from example import VERTICES, QUADS, UV, example

if '--installed' in args:
    import addon_utils
    addon_utils.enable("bl_ext.user_default.height_seam", default_set=False)
    hsl = sys.modules["bl_ext.user_default.height_seam"]
else:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    import height_seam as hsl
    hsl.register()

source = bpy.context.scene
mesh = bpy.data.meshes.new('Coupon')
mesh.from_pydata(VERTICES, [], QUADS)
mesh.update()
uv = mesh.uv_layers.new(name="UVMap")
uv.uv.foreach_set('vector',(UV/128).astype('f').ravel())
for e in mesh.edges:
    e.use_seam = set(e.vertices)=={1,4}
mesh.update()
obj = bpy.data.objects.new('Test surface',mesh)
source.collection.objects.link(obj)
bpy.context.view_layer.objects.active = obj
obj.select_set(True)
height = example()
raw = hsl._pack('Synthetic',height)
src = target/'coupon.exr'
hsl.export_exr(raw,src)
bpy.data.images.remove(raw)
# A tiny user-importable mesh with exactly the same shared edges.
with (target/'coupon.obj').open('x',encoding='ascii') as f:
    print('o Coupon',file=f)
    for pt in VERTICES:
        print('v',*pt,file=f)
    for p in UV.reshape(-1,2)/128:
        print('vt',*p,file=f)
    for j,face in enumerate(QUADS):
        print('f',*(f'{v+1}/{4*j+i+1}' for i,v in enumerate(face)),file=f)
result = bpy.ops.height_seam.build(filepath=str(src),distance=.11,marked_only=True)
assert result=={'FINISHED'}, result
scene = bpy.context.scene
assert scene!=source and scene.height_seam_lab.source_scene==source
assert not mesh.materials and obj.data==mesh and len(source.objects)==4
s = scene.height_seam_lab
assert s.original and s.both
faces, corners, marked = hsl.geometry(mesh,True)
base = hsl._pixels(s.original)
np.testing.assert_array_equal(height,base)
patch = hsl.solve(height,faces,corners,marked=marked)
print('PATCH',patch.stats)
assert patch.stats['changed_second']>0
for k in hsl.MODES:
    assert bpy.ops.height_seam.show(mode=k)=={'FINISHED'}
    active = hsl._tex(scene).image
    np.testing.assert_array_equal(hsl._pixels(active),patch.apply(height,k))
    file = target/(k+'.exr')
    assert bpy.ops.height_seam.export(filepath=str(file))=={'FINISHED'}
    try:
        hsl.export_exr(active,file)
    except FileExistsError:
        pass
    else:
        raise AssertionError("Would overwrite an existing file")
    reread = bpy.data.images.load(str(file),check_existing=False)
    reread.colorspace_settings.name='Non-Color'
    np.testing.assert_array_equal(hsl._pixels(reread),patch.apply(height,k))
    bpy.data.images.remove(reread)
assert bpy.ops.height_seam.back()=={'FINISHED'} and bpy.context.scene==source
bpy.context.window.scene=scene
assert scene.height_seam_lab.preview_material
camera=bpy.data.cameras.new('View')
camera.type='ORTHO'
camera.ortho_scale=.88
cam=bpy.data.objects.new('Camera',camera)
scene.collection.objects.link(cam)
cam.location=(0,0,3)
scene.camera=cam
scene.render.resolution_x=620
scene.render.resolution_y=410
scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG'
scene.render.image_settings.color_mode='BW'
scene.render.dither_intensity=0
scene.cycles.samples=16
scene.cycles.use_adaptive_sampling=False
scene.cycles.seed=31
# Use a single directional light with a constant floor for stable comparisons.
scene.world.cycles.sampling_method='NONE'
next(o for o in scene.objects if o.type=='LIGHT' and 'Fill' in o.name).hide_render=True
bs = next(n for n in s.preview_material.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
bs.inputs["Emission Color"].default_value=(.038,.038,.038,1)
bs.inputs["Emission Strength"].default_value=1
if '--render' in args:
    for k in ('ORIGINAL','BOTH'):
        bpy.ops.height_seam.show(mode=k)
        scene.render.filepath=str(target/(k+'.png'))
        bpy.ops.render.render(write_still=True)
scene.render.filepath="//preview_"
bpy.ops.height_seam.show(mode='ORIGINAL')
blend = target/'smoke.blend'
bpy.ops.wm.save_as_mainfile(filepath=str(blend))
bpy.ops.wm.open_mainfile(filepath=str(blend),load_ui=False,use_scripts=False)
scene=bpy.context.scene
assert scene.height_seam_lab.source_scene
for k in hsl.MODES:
    assert bpy.ops.height_seam.show(mode=k)=={'FINISHED'}
    im=hsl._tex(scene).image
    assert im.packed_file
    np.testing.assert_array_equal(hsl._pixels(im),patch.apply(height,k))
assert bpy.ops.height_seam.back()=={'FINISHED'}
print('SMOKE_OK',bpy.app.version_string)
