// common/ao.glsl - what the ambient occlusion passes share (ADR-038, R5):
// depth_mips.comp -> gtao.comp -> gtao_blur.comp twice -> gtao_upsample.comp
// when the AO grid is half size. Push block: AoPush in AmbientOcclusion.cpp.
//
// View space here: x right, y DOWN, z forward (metres), so it lines up with
// texel coordinates.

layout(local_size_x = 8, local_size_y = 8) in;

layout(push_constant) uniform Push {
    vec2 tanHalf;    // view x and y at depth 1, at the right and bottom screen edges
    vec2 texelFull;  // 1 / the screen's size
    ivec2 sizeFull;
    ivec2 size;      // the AO grid's: the screen's, or half (rounded up)
    vec2 depthTerms; // view depth = x / (y - depth buffer value)
    ivec2 direction; // gtao_blur.comp: the axis to blur along
    int stride;      // screen pixels per AO texel: 1 or 2
    int slices;      // gtao.comp: directions per texel...
    int steps;       // ...and depth samples along each side of one
    float radius;    // metres
    float power;     // contrast of the result
    float farDepth;  // view depth of the far plane
    int finish;      // gtao_blur.comp: 1 = the last pass, make the result
    float phase;     // gtao.comp: 0..1, moves the noise pattern on every frame (0 = fixed)
}
pc;

layout(set = 0, binding = 0) uniform sampler2D uDepth; // the depth buffer

// View depth of a screen pixel.
float screenDepth(ivec2 pixel) {
    return pc.depthTerms.x / (pc.depthTerms.y - texelFetch(uDepth, pixel, 0).r);
}

// AO texel p stands for the screen pixel p * stride: a real sample, whose exact
// place is known, not an average of several.
vec2 screenUv(ivec2 p) { return (vec2(p * pc.stride) + 0.5) * pc.texelFull; }
float gridDepth(ivec2 p) {
    return screenDepth(clamp(p * pc.stride, ivec2(0), pc.sizeFull - 1));
}

// The radius in screen pixels at view depth z.
float reachAt(float z) { return pc.radius * float(pc.sizeFull.y) / (2.0 * pc.tanHalf.y * z); }

// How much the result counts there: where the radius is only a few pixels (far
// away) there is nothing left to measure, and it would only look like dirt.
float strengthAt(float z) {
    return z >= 0.999 * pc.farDepth ? 0.0 : clamp((reachAt(z) - 2.0) / 6.0, 0.0, 1.0);
}

// From the mean of many slices to what mesh.frag reads. Only here, after the
// blur: a slice alone may well see more than 1, and that is part of the mean.
float finishAo(float visibility, float z) {
    return mix(1.0, pow(clamp(visibility, 0.0, 1.0), pc.power), strengthAt(z));
}
