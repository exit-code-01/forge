#version 450
#extension GL_GOOGLE_include_directive : require
// Shadow pass: rasterize the scene from the LIGHT's point of view, once per
// cascade (ADR-033). There is no fragment shader: the depth-attachment
// write IS the output. Consumes only position from the shared vertex layout;
// the cascade's matrix is the one push constant (ADR-038).
#include "common/draw.glsl"
#include "common/frame.glsl"
#include "common/wind.glsl"

layout(location = 0) in vec3 inPosition;

layout(push_constant) uniform Push { mat4 lightViewProj; } // this cascade: world -> light clip
push;

void main() {
    uint id = drawRefs[gl_InstanceIndex];
    mat4 model = instances[id].model;
    vec3 world = (model * vec4(inPosition, 1.0)).xyz;
    gl_Position = push.lightViewProj * vec4(inTheWind(world, model[3].xyz, instances[id].ids.x), 1.0);
}
