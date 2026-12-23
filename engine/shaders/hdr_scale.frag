#version 450
// The last step on an HDR screen (ADR-040): the finished picture, interface included, has 1.0
// at paper white; the window wants 1.0 = 80 nits. Drawn with blending "picture times this".
layout(push_constant) uniform Push {
    vec4 params; // x: paper white / 80
}
push;
layout(location = 0) out vec4 outColor;
void main() { outColor = vec4(push.params.xxx, 1.0); }
