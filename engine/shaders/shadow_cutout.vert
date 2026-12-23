#version 450
#extension GL_GOOGLE_include_directive : require
// shadow.vert for materials with an alpha cutoff: also hands cutout.frag what
// it needs to find the holes (as mesh.vert does for the scene pass).
#include "common/draw.glsl"
#include "common/frame.glsl"
#include "common/wind.glsl"

layout(location = 0) in vec3 inPosition;
layout(location = 1) in vec3 inNormal;
layout(location = 2) in vec2 inUv;

layout(location = 2) out vec2 vUv;
layout(location = 4) out vec3 vProjPos;
layout(location = 5) out vec3 vProjNormal;
layout(location = 9) flat out uint vMaterial;

layout(push_constant) uniform Push { mat4 lightViewProj; } // this cascade: world -> light clip
push;

void main() {
    uint id = drawRefs[gl_InstanceIndex];
    mat4 model = instances[id].model;
    vec3 scale = sqrt(vec3(dot(model[0].xyz, model[0].xyz), dot(model[1].xyz, model[1].xyz),
                           dot(model[2].xyz, model[2].xyz)));
    vUv = inUv;
    vProjPos = inPosition * scale + instances[id].anchor.xyz;
    vProjNormal = inNormal / max(scale, vec3(1e-6));
    vMaterial = instances[id].ids.x;
    vec3 world = (model * vec4(inPosition, 1.0)).xyz;
    gl_Position = push.lightViewProj * vec4(inTheWind(world, model[3].xyz, instances[id].ids.x), 1.0);
}
