#version 450
#extension GL_GOOGLE_include_directive : require
// How far this point moved on screen since the last frame, in screen widths and
// heights. Only things that moved by themselves are drawn here: for the rest
// taa.comp works the camera's motion out from the depth.
#include "common/frame.glsl"

layout(location = 0) in vec4 vBefore;
layout(location = 0) out vec2 outMotion;

void main() {
    vec2 now = (gl_FragCoord.xy - frame.jitter.xy) * frame.screen.xy;
    // Behind the last camera: nowhere on its screen.
    vec2 before = vBefore.w > 0.0 ? vBefore.xy / vBefore.w * 0.5 + 0.5 : vec2(-100.0);
    outMotion = clamp(now - before, -100.0, 100.0);
}
