# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender, fresh background file only. See tests/README.md."""
from pathlib import Path
import sys

import bpy
import numpy as np

assert bpy.app.background and not bpy.data.filepath
args = sys.argv[sys.argv.index("--")+1:]
dest = Path(args[0]).resolve()
dest.mkdir(exist_ok=False)
sys.path.insert(0,str(Path(__file__).resolve().parent))
from example import example

if '--installed' in args:
    import addon_utils
    addon_utils.enable("bl_ext.user_default.height_seam",default_set=False)
    hsl = sys.modules["bl_ext.user_default.height_seam"]
else:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    import height_seam as hsl
    hsl.register()

# Blender's default OBJ import is Y-up. Deliberately compress one side in 3D.
objfile = dest/"slope.obj"
with objfile.open("x",encoding="ascii") as out:
    print("o Slope",file=out)
    steps = [-32,-4,0,4,32]
    for v in (-32,32):
        for u in steps:
            print("v",u/32 if u<=0 else .58*u/32,0,-v/32,file=out)
    for i,(a,b) in enumerate(zip(steps,steps[1:])):
        for u,v in ((a,-32),(b,-32),(b,32),(a,32)):
            x,y = (40+u,48+v) if b<=0 else (48-v,88+u)
            print("vt",x/128,y/128,file=out)
    for i in range(4):
        print("f",*(f"{i+v}/{4*i+j+1}" for j,v in enumerate((1,2,7,6))),file=out)

height = example()
# Slanted ripples traverse the join. They make the change in slope visible.
for y,x in (np.mgrid[16:80,8:40],np.mgrid[88:120,16:80]):
    u,v = (x+.5-40,y+.5-48) if x.min()==8 else (y+.5-88,48-x-.5)
    height[y,x] += .11*np.sin(.68*u-.89*v) + .05*np.cos(.43*u+.72*v)
for r in (1,2):
    height[16:80,39+r]=height[88,16:80][::-1]
    height[88-r,16:80]=height[16:80,39][::-1]
# Simulate a slight bias in the first gutter. Interior values stay intact.
height[16:80,40] += .08
height[87,16:80] += .08
image = hsl._pack("Slope source",height)
src = dest/"slope.exr"
hsl.export_exr(image,src)
bpy.data.images.remove(image)
assert bpy.ops.wm.obj_import(filepath=str(objfile)) == {'FINISHED'}
source = bpy.context.scene
original = bpy.context.active_object
assert original.type=='MESH' and len(original.data.vertices)==10
name = original.data.uv_layers.active.name
orig = np.array([e.uv[:] for e in original.data.uv_layers.active.data])
assert bpy.ops.height_seam.build(filepath=str(src),distance=.11,use_surface=True)=={'FINISHED'}
scene = bpy.context.scene
s = scene.height_seam_lab
mesh = bpy.context.active_object.data
assert scene!=source and s.source_scene==source
assert s.view=="SURFACE" and scene["hsl_info"]["joined_edges"]==1
assert len(mesh.uv_layers)==2 and mesh.uv_layers.active.name==name
np.testing.assert_array_equal(orig,[e.uv[:] for e in mesh.uv_layers[name].data])
assert len(original.data.uv_layers)==1 and original.data!=mesh
assert len(original.data.materials)==0
for loops in ((5,8),(6,11)):
    a,b = loops
    uv = mesh.uv_layers["HSL Continuous"].data
    assert uv[a].uv[:]==uv[b].uv[:]
    for key in ("HSL dU","HSL dV"):
        values = mesh.attributes[key].data
        assert values[a].vector[:]==values[b].vector[:]

def verify(scene,k):
    state = scene.height_seam_lab
    tree = state.preview_material.node_tree
    nodes = tree.nodes
    tex = hsl._tex(scene)
    assert k==state.view
    branch = hsl.shading.GROUP if k=="SURFACE" else hsl.shading.NATIVE
    assert nodes[hsl.shading.OUTPUT].inputs["Normal"].links[0].from_node==nodes[branch]
    assert tex.image==(state.second if k=="SECOND" else state.joined)
    assert tex.inputs[0].links[0].from_node.uv_map==(name if k=="SECOND" else "HSL Continuous")
    assert np.isclose(nodes[hsl.shading.DISTANCE].outputs[0].default_value,.11)
    samplers = [n for n in nodes[hsl.shading.GROUP].node_tree.nodes if n.type=='TEX_IMAGE']
    assert len(samplers)==4
    assert all(n.image==state.joined and n.interpolation=='Cubic' for n in samplers)

verify(scene,"SURFACE")
camera = bpy.data.cameras.new("View")
camera.type='ORTHO'
camera.ortho_scale=.83
cam = bpy.data.objects.new("View",camera)
scene.collection.objects.link(cam)
cam.location=(0,0,3)
scene.camera=cam
scene.render.resolution_x=620
scene.render.resolution_y=410
scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG'
scene.render.image_settings.color_mode='BW'
scene.render.dither_intensity=0
scene.cycles.samples=6
scene.cycles.use_adaptive_sampling=False
scene.cycles.seed=31
scene.world.cycles.sampling_method='NONE'
next(o for o in scene.objects if o.type=='LIGHT' and 'Fill' in o.name).hide_render=True
from mathutils import Vector
lamp=next(o for o in scene.objects if o.type=='LIGHT' and 'Key' in o.name)
lamp.rotation_euler=Vector((1,.12,.78)).to_track_quat('Z','Y').to_euler()
bs=s.preview_material.node_tree.nodes[hsl.shading.OUTPUT]
bs.inputs["Emission Color"].default_value=(.038,.038,.038,1)
bs.inputs["Emission Strength"].default_value=1
for k in hsl.shading.MODES:
    assert bpy.ops.height_seam.show(mode=k)=={'FINISHED'}
    verify(scene,k)
    assert bpy.ops.height_seam.export(filepath=str(dest/(k+".exr")))=={'FINISHED'}
    if '--render' in args:
        scene.render.filepath=str(dest/(k+'.png'))
        bpy.ops.render.render(write_still=True)
assert (dest/'JOINED.exr').read_bytes()==(dest/'SURFACE.exr').read_bytes()
assert (dest/'SECOND.exr').read_bytes()!=(dest/'SURFACE.exr').read_bytes()
scene.render.filepath="//surface_"
blend=dest/"surface.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(blend))
bpy.ops.wm.open_mainfile(filepath=str(blend),load_ui=False,use_scripts=False)
scene=bpy.context.scene
verify(scene,"SURFACE")
for k in hsl.shading.MODES:
    assert bpy.ops.height_seam.show(mode=k)=={'FINISHED'}
    verify(scene,k)
assert bpy.ops.height_seam.back()=={'FINISHED'}
assert bpy.context.scene!=scene
print("SURFACE_OK",bpy.app.version_string)
