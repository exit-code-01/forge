"""Real smoke, baked to a sheet the game can afford (ADR-040).

    blender -b --factory-startup -P tools/blender/sim_smoke.py -- <cache folder> <out folder> <kind>

kind pour: cold fog that falls out of an opening and rolls along the floor, seen from the front;
     puff: a lump that swells, tears and thins out.
A Mantaflow gas simulation, rendered in Cycles as 64 pictures; tools/pack_smoke.py puts them into
one 8 x 8 sheet: how much light from above it scatters (grey) and how much it hides (alpha).
"""
import bpy, math, os, sys
cache, out, kind = sys.argv[sys.argv.index("--") + 1:][:3]
FRAMES, SKIP = 64, 6 if kind == "pour" else 3
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.frame_start, sc.frame_end = 1, SKIP + FRAMES + 2

bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 1.0 if kind == "pour" else 1.5))
dom = bpy.context.object
dom.scale = (3.4, 2.4, 2.0) if kind == "pour" else (3.0, 3.0, 3.0)
bpy.ops.object.transform_apply(scale=True)
m = dom.modifiers.new("f", "FLUID")
m.fluid_type = "DOMAIN"
d = m.domain_settings
d.domain_type = "GAS"
d.resolution_max = 112
d.cache_directory = os.path.join(cache, kind)
d.cache_type = "ALL"
d.cache_frame_start, d.cache_frame_end = 1, sc.frame_end
d.alpha = 0.0 if kind == "pour" else 0.25   # density: heavier than air falls (set per flow below)
d.beta = 1.0
d.vorticity = 0.22 if kind == "pour" else 0.35
d.use_dissolve_smoke = True
d.dissolve_speed = 95 if kind == "pour" else 42
d.use_noise = True
d.noise_scale = 2
d.noise_strength = 1.1
for side in ("use_collision_border_front", "use_collision_border_back", "use_collision_border_left", "use_collision_border_right", "use_collision_border_top"):
    setattr(d, side, False)
d.use_collision_border_bottom = kind == "pour"

if kind == "pour":
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0.85, 1.05))
    src = bpy.context.object
    src.scale = (0.75, 0.22, 1.7)
else:
    bpy.ops.mesh.primitive_ico_sphere_add(radius=0.42, subdivisions=3, location=(0, 0, 1.15))
    src = bpy.context.object
s = src.modifiers.new("f", "FLUID")
s.fluid_type = "FLOW"
f = s.flow_settings
f.flow_type = "SMOKE"
f.flow_behavior = "INFLOW"
f.density = 1.0
f.temperature = -1.6 if kind == "pour" else 0.7   # cold: it sinks and runs along the floor
f.use_initial_velocity = True
f.velocity_coord = (0, -1.5, -0.3) if kind == "pour" else (0, 0, 0.5)
f.surface_distance = 0.5
tex = bpy.data.textures.new("n", "CLOUDS")
tex.noise_scale = 0.28
f.use_texture = True
f.noise_texture = tex
f.texture_size = 1.0
last = SKIP + (22 if kind == "pour" else 7)
f.use_inflow = True
f.keyframe_insert("use_inflow", frame=1)
f.keyframe_insert("use_inflow", frame=last)
f.use_inflow = False
f.keyframe_insert("use_inflow", frame=last + 1)
src.hide_render = True

mat = bpy.data.materials.new("smoke")
mat.use_nodes = True
nt = mat.node_tree
nt.nodes.clear()
vol = nt.nodes.new("ShaderNodeVolumePrincipled")
vol.inputs["Color"].default_value = (0.96, 0.96, 0.96, 1)
vol.inputs["Density"].default_value = 7.5
vol.inputs["Anisotropy"].default_value = 0.25
o = nt.nodes.new("ShaderNodeOutputMaterial")
nt.links.new(vol.outputs["Volume"], o.inputs["Volume"])
dom.data.materials.clear()
dom.data.materials.append(mat)

sun = bpy.data.lights.new("top", "AREA")
sun.energy, sun.size = 520, 4.0
so = bpy.data.objects.new("top", sun)
so.location = (0.8, -1.2, 5.2)
so.rotation_euler = (0.22, 0.14, 0)
sc.collection.objects.link(so)
w = bpy.data.worlds.new("w")
sc.world = w
w.use_nodes = True
bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs[0].default_value = (1, 1, 1, 1)
bg.inputs[1].default_value = 0.28

cam = bpy.data.cameras.new("c")
cam.type = "ORTHO"
cam.ortho_scale = 3.4 if kind == "pour" else 3.0
co = bpy.data.objects.new("c", cam)
co.location = (0, -8, 1.0 if kind == "pour" else 1.5)
co.rotation_euler = (math.radians(90), 0, 0)
sc.collection.objects.link(co)
sc.camera = co

sc.render.engine = "CYCLES"
try:
    p = bpy.context.preferences.addons["cycles"].preferences
    p.compute_device_type = "OPTIX"
    p.get_devices()
    for dev in p.devices:
        dev.use = dev.type == "OPTIX"
    sc.cycles.device = "GPU"
except Exception as e:
    print("GPU:", e)
sc.cycles.samples = 40
sc.cycles.use_denoising = True
sc.cycles.volume_bounces = 3
sc.render.film_transparent = True
sc.render.resolution_x = sc.render.resolution_y = 256
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGBA"
sc.view_settings.view_transform = "Raw"
sc.render.threads_mode = "FIXED"
sc.render.threads = 6

bpy.context.view_layer.objects.active = dom
dom.select_set(True)
with bpy.context.temp_override(object=dom, active_object=dom, scene=sc):
    bpy.ops.fluid.bake_all()
print("BAKED", kind)
for k in range(FRAMES):
    sc.frame_set(SKIP + 1 + k)
    sc.render.filepath = os.path.join(out, f"{kind}_{k:02d}.png")
    bpy.ops.render.render(write_still=True)
print("RENDERED", kind)
