#version 450
#extension GL_GOOGLE_include_directive : require
// Shadow pass: rasterize the scene from the LIGHT's point of view, once per
// cascade (ADR-033). There is no fragment shader: the depth-attachment
// write IS the output. Consumes only position from the shared vertex layout;
// the cascade's matrix is the one push constant (ADR-038).
#include "common/draw.glsl"

layout(location = 0) in vec3 inPosition;

layout(push_constant) uniform Push { mat4 lightViewProj; } // this cascade: world -> light clip
push;

void main() {
    mat4 model = instances[drawRefs[gl_InstanceIndex]].model;
    gl_Position = push.lightViewProj * (model * vec4(inPosition, 1.0));
}
