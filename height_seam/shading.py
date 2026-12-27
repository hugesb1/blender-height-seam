# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender bridge for the joined height sheet and shared surface derivatives."""
import bpy
import numpy as np
from .surface import gradients

MODES = ("SECOND", "JOINED", "SURFACE")
LABELS = (("Second ring · Bump","第二圈 · 原生凹凸"),
          ("Joined UV · Bump","共用坐标 · 原生凹凸"),
          ("Shared gradient","共用坐标 · 表面坡度"))
GROUP = "HSL Surface"
DISTANCE = "HSL Distance"
ORIGINAL_UV = "HSL Original UV"
JOINED_UV = "HSL Joined UV"
NATIVE = "HSL Bump"
OUTPUT = "HSL Shading"


def attributes(mesh, faces, sheet):
    """Operate only on the detached copy. Transfer triangle corner data to loops."""
    n = len(mesh.loops)
    loops = np.empty(faces.shape,dtype=np.int32)
    mesh.loop_triangles.foreach_get("loops", loops.ravel())
    corners = np.empty((n,3),dtype=np.float32)
    mesh.corner_normals.foreach_get("vector", corners.ravel())
    points = np.empty((len(mesh.vertices),3),dtype=np.float32)
    mesh.vertices.foreach_get("co",points.ravel())
    fields = gradients(points,faces,corners[loops],sheet)
    if len(mesh.uv_layers)>=8:
        raise ValueError("Need room for an extra UV map")
    original = mesh.uv_layers.active_index
    target = mesh.uv_layers.new(name="HSL Continuous",do_init=False)
    uv_name = target.name
    uv = np.zeros((n,2),dtype=np.float32)
    uv[loops] = sheet.uv
    target.uv.foreach_set("vector",uv.ravel())
    mesh.uv_layers.active_index = original
    names = []
    for i, name in enumerate(("HSL dU","HSL dV")):
        attr = mesh.attributes.new(name=name,type="FLOAT_VECTOR",domain="CORNER")
        packed = np.zeros((n,3),dtype=np.float32)
        packed[loops] = fields[:,:,:,i]
        attr.data.foreach_set("vector",packed.ravel())
        names.append(attr.name)
    mesh.update()
    return uv_name,names


def _group(tree, image, names):
    tree.interface.new_socket(name="UV",in_out='INPUT',socket_type="NodeSocketVector")
    tree.interface.new_socket(name="Distance",in_out='INPUT',socket_type="NodeSocketFloat")
    tree.interface.new_socket(name="Normal",in_out='OUTPUT',socket_type="NodeSocketVector")
    def node(kind,x,y,label):
        m=tree.nodes.new(kind)
        m.location=(x,y)
        m.label=label
        return m
    def put(source, socket):
        if isinstance(source,bpy.types.NodeSocket):
            tree.links.new(source,socket)
        else:
            socket.default_value=source
    def vec(op,x,y,a,b=None):
        v=node("ShaderNodeVectorMath",x,y,op)
        v.operation=op
        put(a,v.inputs[0])
        if b is not None:
            put(b,v.inputs[3 if op=='SCALE' else 1])
        return v.outputs[0]
    def scalar(op,x,y,a,b):
        v=node("ShaderNodeMath",x,y,op)
        v.operation=op
        put(a,v.inputs[0])
        put(b,v.inputs[1])
        return v.outputs[0]
    inp=node("NodeGroupInput",-2100,250,"Shared coordinates")
    scale=scalar("MULTIPLY",-1170,500,inp.outputs["Distance"],8.)
    def sample(axis, sign, y):
        shift=[0.,0.,0.]
        shift[axis]=sign*.0625/image.size[axis]
        tex=node("ShaderNodeTexImage",-1570,y,"Cubic · ±1/16 texel")
        tex.interpolation='Cubic'
        tex.extension='EXTEND'
        tex.image=image
        put(vec("ADD",-1840,y,inp.outputs["UV"],shift),tex.inputs["Vector"])
        return tex.outputs["Color"]
    def term(axis,y):
        diff=scalar("SUBTRACT",-1200,y-230,sample(axis,1,y),sample(axis,-1,y-410))
        factor=scalar("MULTIPLY",-960,y-230,diff,scale)
        field=node("ShaderNodeAttribute",-1200,y-460,names[axis])
        field.attribute_name=names[axis]
        return vec("SCALE",-735,y-260,field.outputs['Vector'],factor)
    local=vec("ADD",-500,-650,term(0,150),term(1,-780))
    world=node("ShaderNodeVectorTransform",-285,-620,"Object → World")
    world.vector_type='VECTOR'
    world.convert_from='OBJECT'
    world.convert_to='WORLD'
    put(local,world.inputs[0])
    normal=node("ShaderNodeNewGeometry",-275,-175,"Smooth normal").outputs['Normal']
    g=world.outputs[0]
    tangential=vec("SUBTRACT",150,-455,g,vec("PROJECT",-70,-700,g,normal))
    result=vec("NORMALIZE",600,-250,vec("SUBTRACT",380,-280,normal,tangential))
    put(result,node("NodeGroupOutput",820,-250,"Surface gradient").inputs["Normal"])


def setup(mat, mesh, faces, sheet, image, tex_name):
    uv_name,names = attributes(mesh,faces,sheet)
    nt = mat.node_tree
    tex = nt.nodes[tex_name]
    tex.inputs[0].links[0].from_node.name = ORIGINAL_UV
    bump = next(n for n in nt.nodes if n.type=='BUMP')
    bump.name = NATIVE
    bsdf = next(n for n in nt.nodes if n.type=='BSDF_PRINCIPLED')
    bsdf.name = OUTPUT
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = uv_name
    uv.name = JOINED_UV
    uv.location = (-980,-100)
    value = nt.nodes.new("ShaderNodeValue")
    value.name = DISTANCE
    value.label = "Distance · both methods"
    value.location = (-735,-280)
    value.outputs[0].default_value = bump.inputs["Distance"].default_value
    nt.links.new(value.outputs[0],bump.inputs["Distance"])
    group = nt.nodes.new("ShaderNodeGroup")
    group.name = GROUP
    group.label = "Shared surface gradient"
    group.width = 225
    group.location = (-365,-185)
    tree = bpy.data.node_groups.new("HSL | Surface gradient","ShaderNodeTree")
    try:
        _group(tree,image,names)
        group.node_tree = tree
        nt.links.new(uv.outputs[0],group.inputs["UV"])
        nt.links.new(value.outputs[0],group.inputs["Distance"])
    except Exception:
        bpy.data.node_groups.remove(tree,do_unlink=True)
        raise


def switch(state, tex, mode):
    nt = state.preview_material.node_tree
    if mode not in MODES or not all(nt.nodes.get(k) for k in
            (ORIGINAL_UV, JOINED_UV, NATIVE, GROUP, OUTPUT, DISTANCE)):
        return False
    img = state.second if mode=="SECOND" else state.joined
    if not img:
        return False
    src = nt.nodes[ORIGINAL_UV if mode=="SECOND" else JOINED_UV]
    normal = nt.nodes[GROUP if mode=="SURFACE" else NATIVE]
    tex.image = img
    nt.links.new(src.outputs[0],tex.inputs[0])
    nt.links.new(normal.outputs["Normal"],nt.nodes[OUTPUT].inputs["Normal"])
    state.view = mode
    return True
