#version 450
// Fast approximate anti-aliasing (ADR-038, R8), after Lottes 2009 (FXAA 3): finds
// edges in the finished picture by brightness, follows each one to both of its
// ends, and samples across it by how far along this pixel is. Reads the
// composite's image, which may be smaller than the window, and sharpens what is
// not an edge. The cheap way: one frame, no history.

layout(location = 0) in vec2 vUv;
layout(set = 0, binding = 0) uniform sampler2D uImage; // sRGB, read as linear; a: brightness

layout(push_constant) uniform Push {
    vec4 unused;
    vec4 source; // xy: uImage's texel size, z: sharpening, 0..1
}
push;

layout(location = 0) out vec4 outColor;

const float kThreshold = 0.125; // contrast that counts as an edge: this share of the
const float kDark = 0.04;       // brightest neighbour, and at least this much
const float kSubpixel = 0.6;    // how much single bright or dark pixels are softened
const int kSteps = 7;
const float kStep[kSteps] = float[](1.0, 1.5, 2.0, 2.0, 2.0, 4.0, 8.0);

float brightness(vec2 uv) { return textureLod(uImage, uv, 0.0).a; }

void main() {
    vec2 t = push.source.xy;
    // The image's own pixel here: edges are looked for between those, and what is
    // found moves the place this window pixel is read from.
    vec2 at = (floor(vUv / t) + 0.5) * t;
    vec4 c = textureLod(uImage, at, 0.0);
    vec4 n = textureLod(uImage, at - vec2(0.0, t.y), 0.0);
    vec4 s = textureLod(uImage, at + vec2(0.0, t.y), 0.0);
    vec4 w = textureLod(uImage, at - vec2(t.x, 0.0), 0.0);
    vec4 e = textureLod(uImage, at + vec2(t.x, 0.0), 0.0);
    float low = min(c.a, min(min(n.a, s.a), min(w.a, e.a)));
    float high = max(c.a, max(max(n.a, s.a), max(w.a, e.a)));
    float range = high - low;
    if (range < max(kDark, high * kThreshold)) {
        // No edge: a little contrast back, as in composite.frag.
        vec3 lo = min(min(n.rgb, s.rgb), min(w.rgb, e.rgb));
        vec3 hi = max(max(n.rgb, s.rgb), max(w.rgb, e.rgb));
        vec3 room = max(-min(lo, c.rgb) / max(4.0 * hi, vec3(1e-5)),
                        (1.0 - max(hi, c.rgb)) / min(4.0 * lo - 4.0, vec3(-1e-5)));
        float lobe = clamp(max(room.r, max(room.g, room.b)), -0.1875, 0.0) * push.source.z;
        vec3 here = textureLod(uImage, vUv, 0.0).rgb;
        vec3 sharp = (here + lobe * (n.rgb + s.rgb + w.rgb + e.rgb)) / (1.0 + 4.0 * lobe);
        outColor = vec4(clamp(sharp, 0.0, 1.0), 1.0);
        return;
    }
    float nw = brightness(at - t);
    float se = brightness(at + t);
    float ne = brightness(at + vec2(t.x, -t.y));
    float sw = brightness(at + vec2(-t.x, t.y));

    // Single pixels: how far this one is from the average around it.
    float around = (2.0 * (n.a + s.a + w.a + e.a) + nw + ne + sw + se) / 12.0;
    float single = smoothstep(0.0, 1.0, clamp(abs(around - c.a) / range, 0.0, 1.0));
    single *= single * kSubpixel;

    // Which way the edge runs, and on which side of this pixel it lies.
    float across = abs(nw + sw - 2.0 * w.a) + 2.0 * abs(n.a + s.a - 2.0 * c.a) +
                   abs(ne + se - 2.0 * e.a);
    float down = abs(nw + ne - 2.0 * n.a) + 2.0 * abs(w.a + e.a - 2.0 * c.a) +
                 abs(sw + se - 2.0 * s.a);
    bool level = across >= down; // the edge is nearer to level than to upright
    float before = level ? n.a : w.a;
    float after = level ? s.a : e.a;
    bool towardBefore = abs(before - c.a) >= abs(after - c.a);
    float other = towardBefore ? before : after;
    float gradient = abs(other - c.a) * 0.25;
    vec2 side = level ? vec2(0.0, t.y) : vec2(t.x, 0.0);
    side = towardBefore ? -side : side;
    vec2 along = level ? vec2(t.x, 0.0) : vec2(0.0, t.y);

    // Walk along the seam between the two rows until the brightness changes.
    float middle = 0.5 * (c.a + other);
    vec2 seam = at + 0.5 * side;
    float ahead = 0.0, back = 0.0;
    float endAhead = 0.0, endBack = 0.0;
    bool doneAhead = false, doneBack = false;
    for (int i = 0; i < kSteps && !(doneAhead && doneBack); ++i) {
        if (!doneAhead) {
            ahead += kStep[i];
            endAhead = brightness(seam + along * ahead) - middle;
            doneAhead = abs(endAhead) >= gradient;
        }
        if (!doneBack) {
            back += kStep[i];
            endBack = brightness(seam - along * back) - middle;
            doneBack = abs(endBack) >= gradient;
        }
    }
    // The nearer end tells whether this pixel lies where the line cuts into it.
    float end = ahead < back ? endAhead : endBack;
    float shift = (end < 0.0) != (c.a < middle) ? 0.5 - min(ahead, back) / (ahead + back) : 0.0;
    shift = max(shift, single);
    outColor = vec4(textureLod(uImage, vUv + shift * side, 0.0).rgb, 1.0);
}
