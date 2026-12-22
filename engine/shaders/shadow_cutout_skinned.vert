#version 450
#extension GL_GOOGLE_include_directive : require
// shadow_skinned.vert for materials with an alpha cutoff: also hands
// cutout.frag what it needs to find the holes. Skinned models use their own
// UVs, never projection.
#include "common/draw.glsl"

layout(location = 0) in vec3 inPosition;
layout(location = 1) in vec3 inNormal;
layout(location = 2) in vec2 inUv;
layout(location = 3) in uvec4 inJoints;
layout(location = 4) in vec4 inWeights;

layout(std430, set = 0, binding = 2) readonly buffer JointPalette { mat4 joints[]; }
palette;

layout(location = 2) out vec2 vUv;
layout(location = 4) out vec3 vProjPos;
layout(location = 5) out vec3 vProjNormal;
layout(location = 9) flat out uint vMaterial;

layout(push_constant) uniform Push { mat4 lightViewProj; } // this cascade: world -> light clip
push;

void main() {
    uint id = drawRefs[gl_InstanceIndex];
    uint base = instances[id].ids.y;
    mat4 skin = inWeights.x * palette.joints[base + inJoints.x] +
                inWeights.y * palette.joints[base + inJoints.y] +
                inWeights.z * palette.joints[base + inJoints.z] +
                inWeights.w * palette.joints[base + inJoints.w];
    vUv = inUv;
    vProjPos = inPosition;
    vProjNormal = inNormal;
    vMaterial = instances[id].ids.x;
    gl_Position = push.lightViewProj * (instances[id].model * (skin * vec4(inPosition, 1.0)));
}
