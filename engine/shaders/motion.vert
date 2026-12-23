#version 450
#extension GL_GOOGLE_include_directive : require
// Motion pass (ADR-038, R8): the items that moved since the last frame, drawn
// again over the finished depth to say where each of their points was before.
// The same position as in mesh.vert to the last bit, for an EQUAL depth test.
#include "common/draw.glsl"
#include "common/frame.glsl"

layout(location = 0) in vec3 inPosition;

layout(location = 0) out vec4 vBefore; // clip position in the last frame, without jitter

invariant gl_Position;

void main() {
    uint id = drawRefs[gl_InstanceIndex];
    mat4 model = instances[id].model;
    vec4 world = model * vec4(inPosition, 1.0);
    vBefore = frame.prevViewProj * (instances[id].prevModel * vec4(inPosition, 1.0));
    gl_Position = frame.viewProj * world;
}
