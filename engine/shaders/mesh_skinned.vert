#version 450
#extension GL_GOOGLE_include_directive : require
// Skinned mesh vertex shader (ADR-030): mesh.vert plus linear-blend skinning.
// The palette is a per-frame storage buffer (set 0, binding 2) holding every
// animated entity's model-space joint matrices back to back; an instance's
// slice starts at its ids.y. Feeds the unchanged mesh.frag.
#include "common/draw.glsl"
#include "common/frame.glsl"

layout(location = 0) in vec3 inPosition;
layout(location = 1) in vec3 inNormal;
layout(location = 2) in vec2 inUv;
layout(location = 3) in uvec4 inJoints; // second vertex stream (SkinVertex)
layout(location = 4) in vec4 inWeights; // sum to 1

layout(std430, set = 0, binding = 2) readonly buffer JointPalette { mat4 joints[]; }
palette;

layout(location = 0) out vec3 vWorldPos;
layout(location = 1) out vec3 vWorldNormal;
layout(location = 2) out vec2 vUv;
layout(location = 3) flat out uint vInstance;

invariant gl_Position; // a depth prepass must land on the same depth

void main() {
    uint id = drawRefs[gl_InstanceIndex];
    uint base = instances[id].ids.y;
    mat4 skin = inWeights.x * palette.joints[base + inJoints.x] +
                inWeights.y * palette.joints[base + inJoints.y] +
                inWeights.z * palette.joints[base + inJoints.z] +
                inWeights.w * palette.joints[base + inJoints.w];
    mat4 world = instances[id].model * skin;
    vec4 worldPos = world * vec4(inPosition, 1.0);
    vWorldPos = worldPos.xyz;
    // Same uniform-scale assumption as mesh.vert; mesh.frag normalizes.
    vWorldNormal = mat3(world) * inNormal;
    vUv = inUv;
    vInstance = id;
    gl_Position = frame.viewProj * worldPos;
}
