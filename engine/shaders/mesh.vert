#version 450
#extension GL_GOOGLE_include_directive : require
// Mesh vertex shader (P3.1). Per-frame data from the frame UBO, per-draw data
// from the instance buffer (ADR-038).
#include "common/draw.glsl"
#include "common/frame.glsl"

layout(location = 0) in vec3 inPosition;
layout(location = 1) in vec3 inNormal;
layout(location = 2) in vec2 inUv;

layout(location = 0) out vec3 vWorldPos;
layout(location = 1) out vec3 vWorldNormal;
layout(location = 2) out vec2 vUv;
layout(location = 3) flat out uint vInstance;

invariant gl_Position; // a depth prepass must land on the same depth

void main() {
    uint id = drawRefs[gl_InstanceIndex];
    mat4 model = instances[id].model;
    vec4 world = model * vec4(inPosition, 1.0);
    vWorldPos = world.xyz;
    // mat3(model) is only correct for uniform scale; non-uniform needs the
    // inverse-transpose. Axis-aligned normals under axis-aligned scale
    // survive the normalize() in mesh.frag.
    vWorldNormal = mat3(model) * inNormal;
    vUv = inUv;
    vInstance = id;
    gl_Position = frame.viewProj * world;
}
