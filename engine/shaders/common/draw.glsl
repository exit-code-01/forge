// common/draw.glsl - per-draw data (set 0, std430, ADR-038): the ONE GLSL copy
// of GpuInstance / GpuMaterial in Renderer.cpp. A draw's instances are found
// through DrawRefs: drawRefs[gl_InstanceIndex] is an index into Instances.

struct GpuInstance {
    mat4 model;     //   0
    mat4 prevModel; //  64  last frame's model, for items the motion pass draws
    vec4 emissive;  // 128  rgb: linear HDR radiance, a: roughness override (< 0 = material's)
    vec4 tint;      // 144  rgb: albedo multiplier, a: metallic override (< 0 = material's)
    vec4 anchor;    // 160  xyz: box-projection anchor (spawn position in object axes)
    uvec4 ids;      // 176  x: material, y: joint offset, z: last frame's joint offset,
                    //      w: kInst*, and from bit 16 on the point lights that reach the item
};                  // 192
const uint kInstNoAo = 1u; // stands outside ambient occlusion (the glove, light sources)
const uint kInstFleeting = 2u; // sparks: too quick for the last frames to help smooth it

struct GpuMaterial {
    vec4 baseColor; //  0  rgb: factor, a: alpha cutoff (0 = no test)
    vec4 params;    // 16  x: roughness, y: metallic, z: normal scale, w: occlusion strength
    vec4 emissive;  // 32  rgb: factor * strength, a: opacity (see-through materials)
    vec4 uv;        // 48  xy: uv multiplier, or tiles per metre (box), zw: offset
    uvec4 tex;      // 64  x: base colour, y: normal, z: ORM, w: emissive (uTextures indices)
    uvec4 flags;    // 80  x: the kMat* bits below, y: macro strength and cells per metre (halves),
                    //     z: rim width in metres (float bits; see-through materials)
};                  // 96
const uint kMatBox = 1u;         // project in metres along the object's axes: one plane
const uint kMatNormalMap = 2u;   // the maps the material really has: the
const uint kMatOrmMap = 4u;      // others are white and are not sampled
const uint kMatEmissiveMap = 8u;
const uint kMatTriplanar = 16u;  // ...or up to three planes, blended
const uint kMatFlipBack = 32u;   // seen from behind, the normal turns to the viewer
const uint kMatMacro = 64u;      // large soft patches of light and dark over the base colour
const uint kMatNoRepeat = 128u;  // projected maps: shuffled patches instead of a visible grid
const uint kMatSheet = 256u;     // the base map holds flags.w x flags.w pictures of a film: the
                                 // instance says which (emissive.r) and how strongly (emissive.g)

const uint kMatGround = 512u;    // open ground: tex names four materials, shared by weight
const uint kMatSway = 1024u;     // moves in the wind: flags.w = metres at 1 m height (float bits)

layout(std430, set = 0, binding = 3) readonly buffer Instances { GpuInstance instances[]; };
layout(std430, set = 0, binding = 4) readonly buffer Materials { GpuMaterial materials[]; };
layout(std430, set = 0, binding = 5) readonly buffer DrawRefs { uint drawRefs[]; };
