#version 450
#extension GL_GOOGLE_include_directive : require
// motion.vert for skinned meshes: the position of mesh_skinned.vert, and the
// one the last frame's joints gave. Those stand in the second half of the
// palette (ids.z points there).
#include "common/draw.glsl"
#include "common/frame.glsl"

layout(location = 0) in vec3 inPosition;
layout(location = 3) in uvec4 inJoints;
layout(location = 4) in vec4 inWeights;

layout(std430, set = 0, binding = 2) readonly buffer JointPalette { mat4 joints[]; }
palette;

layout(location = 0) out vec4 vBefore; // clip position in the last frame, without jitter

invariant gl_Position;

mat4 skinFrom(uint base) {
    return inWeights.x * palette.joints[base + inJoints.x] +
           inWeights.y * palette.joints[base + inJoints.y] +
           inWeights.z * palette.joints[base + inJoints.z] +
           inWeights.w * palette.joints[base + inJoints.w];
}

void main() {
    uint id = drawRefs[gl_InstanceIndex];
    uint base = instances[id].ids.y;
    mat4 skin = inWeights.x * palette.joints[base + inJoints.x] +
                inWeights.y * palette.joints[base + inJoints.y] +
                inWeights.z * palette.joints[base + inJoints.z] +
                inWeights.w * palette.joints[base + inJoints.w];
    mat4 world = instances[id].model * skin;
    vec4 worldPos = world * vec4(inPosition, 1.0);
    vBefore = frame.prevViewProj *
              (instances[id].prevModel * (skinFrom(instances[id].ids.z) * vec4(inPosition, 1.0)));
    gl_Position = frame.viewProj * worldPos;
}
