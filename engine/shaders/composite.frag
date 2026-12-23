#version 450
// Final composite: linear HDR scene (+ bloom) -> exposure -> ACES filmic
// tone map -> swapchain. The swapchain is an _SRGB format, so this shader
// writes LINEAR display-referred values and the hardware applies the sRGB
// encode — no pow(1/2.2) here, ever (that would double-gamma). With FXAA the
// target is an _SRGB image of the scene's size instead, which fxaa.frag reads.

layout(location = 0) in vec2 vUv;
layout(set = 0, binding = 0) uniform sampler2D uScene; // RGBA16F
layout(set = 0, binding = 1) uniform sampler2D uBloom; // RGBA16F, half res (chain mip 0)

layout(push_constant) uniform Push {
    vec4 params; // xy: bloom texel size, z: bloom strength (0 = off, < 0 = show uScene as it is), w: exposure
    vec4 source; // xy: uScene's texel size, z: sharpening, 0..1 (after temporal anti-aliasing),
                 // w: the player's brightness as a power, 1 = as made
    vec4 display;  // x: how much brighter than paper white the screen can go, 1 = not (SDR)
}
push;

layout(location = 0) out vec4 outColor;

// ACES filmic fit by Stephen Hill (RRT + ODT), sRGB primaries in and out.
// Unlike the single-curve fits it desaturates very bright saturated colors
// toward white, so a hot emissive reads as "bright", not as a flat clip.
const mat3 kAcesIn = mat3(0.59719, 0.07600, 0.02840,
                          0.35458, 0.90834, 0.13383,
                          0.04823, 0.01566, 0.83777);
const mat3 kAcesOut = mat3(1.60475, -0.10208, -0.00327,
                           -0.53108, 1.10813, -0.07276,
                           -0.07367, -0.00605, 1.07602);

vec3 rrtAndOdtFit(vec3 v) {
    vec3 a = v * (v + 0.0245786) - 0.000090537;
    vec3 b = v * (0.983729 * v + 0.4329510) + 0.238081;
    return a / b;
}

vec3 acesFilmic(vec3 color) {
    color = kAcesIn * color;
    color = rrtAndOdtFit(color);
    color = kAcesOut * color;
    return clamp(color, 0.0, 1.0);
}

// The fit above is darker than the curve it replaces at the same input; this
// constant re-normalizes so exposure 1 keeps mid-tones roughly where the old
// in-shader Reinhard put them (tuned against before/after captures).
const float kAcesPreScale = 1.25;

// Interleaved gradient noise (Jimenez): a FIXED screen-space pattern, so the
// dither below never shimmers frame to frame.
float ign(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715)))); }

// Brightness squeezed into 0..1 for the sharpening, and back.
vec3 squeeze(vec3 c) { return c / (1.0 + max(c.r, max(c.g, c.b))); }
vec3 unsqueeze(vec3 c) { return c / max(1.0 - max(c.r, max(c.g, c.b)), 1.0 / 2048.0); }

// The scene, with back what averaging many frames softens: a pixel moves away
// from its four neighbours, at most as far as all of them stay within 0..1, so
// edges get no halos (after AMD's RCAS, FidelityFX FSR 1, MIT licence).
vec3 scene() {
    vec3 here = texture(uScene, vUv).rgb;
    if (push.source.z <= 0.0) {
        return here;
    }
    vec2 t = push.source.xy;
    vec3 c = squeeze(here);
    vec3 n = squeeze(texture(uScene, vUv - vec2(0.0, t.y)).rgb);
    vec3 s = squeeze(texture(uScene, vUv + vec2(0.0, t.y)).rgb);
    vec3 w = squeeze(texture(uScene, vUv - vec2(t.x, 0.0)).rgb);
    vec3 e = squeeze(texture(uScene, vUv + vec2(t.x, 0.0)).rgb);
    vec3 low = min(min(n, s), min(w, e));
    vec3 high = max(max(n, s), max(w, e));
    vec3 room = max(-min(low, c) / max(4.0 * high, vec3(1e-5)),
                    (1.0 - max(high, c)) / min(4.0 * low - 4.0, vec3(-1e-5)));
    float lobe = clamp(max(room.r, max(room.g, room.b)), -0.1875, 0.0) * push.source.z;
    return unsqueeze(clamp((c + lobe * (n + s + w + e)) / (1.0 + 4.0 * lobe), 0.0, 1.0));
}

void main() {
    vec3 hdr = scene();
    if (push.params.z < 0.0) { // debug views
        outColor = vec4(hdr, 1.0);
        return;
    }

    if (push.params.z > 0.0) {
        // Last upsample of the bloom chain (half -> full res) with the same
        // 3x3 tent as bloom_up.frag: plain bilinear here shows as blockiness
        // around thin emitters.
        vec2 t = push.params.xy;
        vec3 bloom = texture(uBloom, vUv).rgb * 4.0;
        bloom += texture(uBloom, vUv + vec2(-t.x, 0.0)).rgb * 2.0;
        bloom += texture(uBloom, vUv + vec2(t.x, 0.0)).rgb * 2.0;
        bloom += texture(uBloom, vUv + vec2(0.0, -t.y)).rgb * 2.0;
        bloom += texture(uBloom, vUv + vec2(0.0, t.y)).rgb * 2.0;
        bloom += texture(uBloom, vUv + vec2(-t.x, -t.y)).rgb;
        bloom += texture(uBloom, vUv + vec2(t.x, -t.y)).rgb;
        bloom += texture(uBloom, vUv + vec2(-t.x, t.y)).rgb;
        bloom += texture(uBloom, vUv + vec2(t.x, t.y)).rgb;
        hdr += bloom * (push.params.z / 16.0);
    }

    vec3 light = max(hdr, vec3(0.0)) * (push.params.w * kAcesPreScale);
    vec3 color = acesFilmic(light);
    if (push.display.x > 1.0) { // HDR: the same picture up to white; what glows goes on above it
        float hottest = max(light.r, max(light.g, light.b));
        color *= 1.0 + (push.display.x - 1.0) * smoothstep(0.8, 9.0, hottest);
    }

    // The player's own setting for their screen: lifts or sinks the dark end most.
    color = pow(max(color, vec3(0.0)), vec3(push.source.w));

    // About +-0.5 LSB of dither, scaled to follow the sRGB encode's slope:
    // wide bloom gradients in dark rooms band visibly in 8 bits without it.
    float noise = ign(gl_FragCoord.xy) - 0.5;
    color += noise * (1.0 / 255.0) * (2.0 * sqrt(max(color, vec3(0.0))) + 0.02);

    // Alpha: the brightness as the eye sees it, for fxaa.frag. The window ignores it.
    color = max(color, vec3(0.0));
    outColor = vec4(color, sqrt(dot(color, vec3(0.2126, 0.7152, 0.0722))));
}
