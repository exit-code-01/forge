#version 450
#extension GL_GOOGLE_include_directive : require
// Mesh vertex shader (P3.1). Per-frame data from the frame UBO, per-draw data
// from the instance buffer (ADR-038).
#include "common/draw.glsl"
#include "common/frame.glsl"
#include "common/wind.glsl"

layout(location = 0) in vec3 inPosition;
layout(location = 1) in vec3 inNormal;
layout(location = 2) in vec2 inUv;
layout(location = 5) in vec4 inTangent; // w: handedness, 0 = the mesh has none

layout(location = 0) out vec3 vWorldPos;
layout(location = 1) out vec3 vWorldNormal;
layout(location = 2) out vec2 vUv;
layout(location = 3) out vec4 vWorldTangent;
layout(location = 4) out vec3 vProjPos;    // box projection: metres, object axes
layout(location = 5) out vec3 vProjNormal; // ...and the normal in those axes
layout(location = 6) flat out uint vInstance; // low half: the item, high half: its point lights
layout(location = 7) flat out vec4 vEmissive; // the instance's, as in common/draw.glsl
layout(location = 8) flat out vec4 vTint;
layout(location = 9) flat out uint vMaterial; // ids.w in the top two bits

invariant gl_Position; // a depth prepass must land on the same depth

void main() {
    uint id = drawRefs[gl_InstanceIndex];
    mat4 model = instances[id].model;
    vec4 world = model * vec4(inPosition, 1.0);
    world.xyz = inTheWind(world.xyz, model[3].xyz, instances[id].ids.x);
    vWorldPos = world.xyz;
    // model = translate * rotate * scale: dividing by the squared scale first
    // makes this the inverse-transpose, right for stretched models too. Unit
    // length again here, or long normals would win when they are interpolated.
    vec3 scale2 = vec3(dot(model[0].xyz, model[0].xyz), dot(model[1].xyz, model[1].xyz),
                       dot(model[2].xyz, model[2].xyz));
    vWorldNormal = normalize(mat3(model) * (inNormal / max(scale2, vec3(1e-12))));
    vec3 tangent = mat3(model) * inTangent.xyz; // zero when the mesh has none
    vWorldTangent = vec4(tangent * inversesqrt(max(dot(tangent, tangent), 1e-12)), inTangent.w); // (ground: w is a share)
    // Equals the world position for a box that is not turned and has not
    // moved since it was spawned, so neighbouring slabs line up.
    vec3 scale = sqrt(scale2);
    vProjPos = inPosition * scale + instances[id].anchor.xyz;
    vProjNormal = inNormal / max(scale, vec3(1e-6));
    vUv = inUv;
    vInstance = id | (instances[id].ids.w & 0xFFFF0000u);
    vEmissive = instances[id].emissive;
    vTint = instances[id].tint;
    vMaterial = instances[id].ids.x | (instances[id].ids.w << 30);
    gl_Position = frame.viewProj * world;
}
