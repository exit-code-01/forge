#version 450
#extension GL_GOOGLE_include_directive : require
// Skinned shadow pass (ADR-030): shadow.vert plus the same linear-blend
// skinning as mesh_skinned.vert, so animated characters cast the shadow of
// the pose they are drawn in. Depth-only: no fragment shader. Drawn into
// every cascade (ADR-033).
#include "common/draw.glsl"

layout(location = 0) in vec3 inPosition;
layout(location = 3) in uvec4 inJoints;
layout(location = 4) in vec4 inWeights;

layout(std430, set = 0, binding = 2) readonly buffer JointPalette { mat4 joints[]; }
palette;

layout(push_constant) uniform Push { mat4 lightViewProj; } // this cascade: world -> light clip
push;

void main() {
    uint id = drawRefs[gl_InstanceIndex];
    uint base = instances[id].ids.y;
    mat4 skin = inWeights.x * palette.joints[base + inJoints.x] +
                inWeights.y * palette.joints[base + inJoints.y] +
                inWeights.z * palette.joints[base + inJoints.z] +
                inWeights.w * palette.joints[base + inJoints.w];
    gl_Position = push.lightViewProj * (instances[id].model * (skin * vec4(inPosition, 1.0)));
}
