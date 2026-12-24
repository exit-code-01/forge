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
                   // y: the glitch, 0 = none .. 1 = the picture is gone, z: its clock, seconds,
                   // w: the picture's width / its height
    vec4 eye;      // a machine eye that starts, x: how raw its picture is, 0..1, y: how far out
                   // of focus (share of the height), z: 0 all colours, 1 only amber, 2 only
                   // red, 3 only cold, w: its wrong exposure (0 = none)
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

// Display P3 to sRGB primaries, both linear.
const mat3 kWideToSrgb = mat3(1.2249, -0.0420, -0.0197,
                              -0.2247, 1.0419, -0.0786,
                              0.0, 0.0, 1.0979);

// Interleaved gradient noise (Jimenez): a FIXED screen-space pattern, so the
// dither below never shimmers frame to frame.
float ign(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715)))); }

// Brightness squeezed into 0..1 for the sharpening, and back.
vec3 squeeze(vec3 c) { return c / (1.0 + max(c.r, max(c.g, c.b))); }
vec3 unsqueeze(vec3 c) { return c / max(1.0 - max(c.r, max(c.g, c.b)), 1.0 / 2048.0); }

// The scene, with back what averaging many frames softens: a pixel moves away
// from its four neighbours, at most as far as all of them stay within 0..1, so
// edges get no halos (after AMD's RCAS, FidelityFX FSR 1, MIT licence).
vec3 scene(vec2 uv) {
    vec3 here = texture(uScene, uv).rgb;
    if (push.source.z <= 0.0) {
        return here;
    }
    vec2 t = push.source.xy;
    vec3 c = squeeze(here);
    vec3 n = squeeze(texture(uScene, uv - vec2(0.0, t.y)).rgb);
    vec3 s = squeeze(texture(uScene, uv + vec2(0.0, t.y)).rgb);
    vec3 w = squeeze(texture(uScene, uv - vec2(t.x, 0.0)).rgb);
    vec3 e = squeeze(texture(uScene, uv + vec2(t.x, 0.0)).rgb);
    vec3 low = min(min(n, s), min(w, e));
    vec3 high = max(max(n, s), max(w, e));
    vec3 room = max(-min(low, c) / max(4.0 * high, vec3(1e-5)),
                    (1.0 - max(high, c)) / min(4.0 * low - 4.0, vec3(-1e-5)));
    float lobe = clamp(max(room.r, max(room.g, room.b)), -0.1875, 0.0) * push.source.z;
    return unsqueeze(clamp((c + lobe * (n + s + w + e)) / (1.0 + 4.0 * lobe), 0.0, 1.0));
}

// The scene at `uv`, out of focus: a disc of samples, evenly spread (a golden-angle spiral).
vec3 unfocused(vec2 uv) {
    vec2 reach = vec2(push.eye.y / push.display.w, push.eye.y);
    vec3 sum = vec3(0.0);
    const int kTaps = 56;
    float turn = 6.2831853 * ign(gl_FragCoord.xy); // (else the spiral shows in every lamp)
    for (int i = 0; i < kTaps; ++i) {
        float a = 2.39996323 * float(i) + turn;
        float r = sqrt((float(i) + 0.5) / float(kTaps));
        sum += textureLod(uScene, uv + reach * r * vec2(cos(a), sin(a)), 0.0).rgb;
    }
    return sum / float(kTaps);
}

// The scene at `uv` with its bloom.
vec3 picture(vec2 uv) {
    vec3 hdr = push.eye.y > 0.0005 ? unfocused(uv) : scene(uv);
    if (push.params.z > 0.0) {
        // Last upsample of the bloom chain (half -> full res) with the same
        // 3x3 tent as bloom_up.frag: plain bilinear here shows as blockiness
        // around thin emitters.
        vec2 t = push.params.xy;
        vec3 bloom = texture(uBloom, uv).rgb * 4.0;
        bloom += texture(uBloom, uv + vec2(-t.x, 0.0)).rgb * 2.0;
        bloom += texture(uBloom, uv + vec2(t.x, 0.0)).rgb * 2.0;
        bloom += texture(uBloom, uv + vec2(0.0, -t.y)).rgb * 2.0;
        bloom += texture(uBloom, uv + vec2(0.0, t.y)).rgb * 2.0;
        bloom += texture(uBloom, uv + vec2(-t.x, -t.y)).rgb;
        bloom += texture(uBloom, uv + vec2(t.x, -t.y)).rgb;
        bloom += texture(uBloom, uv + vec2(-t.x, t.y)).rgb;
        bloom += texture(uBloom, uv + vec2(t.x, t.y)).rgb;
        hdr += bloom * (push.params.z / 16.0);
    }
    return hdr;
}

float chance(float a, float b, float c) {
    return fract(sin(a * 12.9898 + b * 78.233 + c * 37.719) * 43758.5453);
}

// A dying machine eye (push.display.y): bands jump sideways in steps, blocks freeze or repeat
// what is beside them, the colours part, lines, dropouts, and at the end the picture folds into
// one bright line and goes out. Everything is re-rolled in steps, not every frame.
vec3 glitched(float amount) {
    float time = push.display.z;
    float tick = floor(time * 15.0);
    float strength = amount;
    float fold = clamp((amount - 0.85) / 0.15, 0.0, 1.0);
    vec2 uv = vUv;

    // The fold: down to a line first, then the line shortens and dies.
    float tall = max(1.0 - smoothstep(0.0, 0.55, fold), 0.004);
    uv.y = 0.5 + (uv.y - 0.5) / tall;
    float wide = max(1.0 - smoothstep(0.55, 1.0, fold), 0.0);
    bool gone = uv.y < 0.0 || uv.y > 1.0 || abs(vUv.x - 0.5) > 0.5 * wide + 0.002 || fold >= 1.0;

    // Bands of uneven height: a coarse set and a fine one, their edges moving every tick.
    float shift = 0.0;
    for (int i = 0; i < 2; ++i) {
        float rows = i == 0 ? 9.0 : 41.0;
        float y = uv.y * rows + chance(tick, float(i), 1.0) * 7.0;
        float band = floor(y + 0.45 * sin(y * 2.3 + tick)); // uneven heights
        if (chance(band, tick, 2.0 + float(i)) < strength * (i == 0 ? 0.55 : 0.30)) {
            float jump = chance(band, tick, 4.0 + float(i)) - 0.5;
            shift += floor(jump * 24.0 + 0.5) / 24.0 * strength * (i == 0 ? 0.22 : 0.09);
        }
    }
    uv.x += shift;

    // Blocks: held longer than the bands. Some smear one row of themselves downward (frozen),
    // some show the block beside them.
    vec2 grid = vec2(14.0, 11.0);
    float hold = floor(time * 6.0);
    vec2 cell = floor(vUv * grid / vec2(2.0, 1.0));
    float pick = chance(cell.x, cell.y, hold);
    if (pick < strength * 0.10) {
        uv.y = (floor(uv.y * grid.y) + 0.5) / grid.y + (fract(uv.y * grid.y) - 0.5) * 0.04;
    } else if (pick < strength * 0.19) {
        uv.x -= (chance(cell.y, hold, 6.0) < 0.5 ? 1.0 : -1.0) / grid.x;
    }

    vec2 apart = vec2(strength * (0.006 + 0.012 * chance(tick, 3.0, 7.0)) + abs(shift) * 0.12, 0.0);
    vec3 hdr = picture(uv);
    hdr.r = picture(uv + apart).r;
    hdr.b = picture(uv - apart).b;

    // Fine scan lines, and a brighter bar rolling down.
    hdr *= 1.0 - 0.55 * min(amount * 2.0, 1.0) * step(0.5, fract(gl_FragCoord.y / 3.0));
    hdr *= 1.0 + 0.7 * amount * smoothstep(0.06, 0.0, abs(fract(vUv.y - time * 0.6) - 0.5));
    // Torn bands go pale or dim.
    hdr *= max(1.0 + strength * 1.2 * sign(shift) * step(0.02, abs(shift)), 0.35);
    // Dropouts: the eye loses the picture for a tick.
    if (chance(floor(time * 18.0), 8.0, 9.0) < (amount - 0.3) * 0.28) {
        hdr *= 0.07;
    }
    if (fold > 0.0) { // what is left of the picture burns, brightest as a line
        float line = smoothstep(0.30, 0.55, fold); // only once it is thin: no white flash over the whole screen
        hdr = mix(hdr, vec3(5.0, 6.0, 7.0), line) * (1.0 + 2.0 * line * (1.0 - fold));
        float ends = 1.0 - smoothstep(0.3 * wide, 0.5 * wide + 0.002, abs(vUv.x - 0.5));
        hdr *= mix(1.0, ends, line) * (1.0 - smoothstep(0.8, 1.0, fold));
    }
    return gone ? vec3(0.0) : hdr;
}

// An eye in its first moments (push.eye.x): the sensor answers in big blocks, only some of its
// rows are read, some arrive shifted, there are few steps of brightness and one colour.
vec3 starting(float raw) {
    float time = push.display.z;
    float tick = floor(time * 14.0);
    vec2 uv = vUv;
    float band = floor(uv.y * mix(31.0, 13.0, raw) + 3.0 * chance(tick, 1.0, 2.0));
    float jump = chance(band, tick, 5.0) < raw * 0.55 ? chance(band, tick, 6.0) - 0.5 : 0.0;
    uv.x += jump * 0.55 * raw;

    float rows = mix(170.0, 20.0, sqrt(raw));
    vec2 grid = floor(vec2(rows * push.display.w, rows));
    vec2 area = floor(uv * grid / 4.0); // some areas are further along than others
    if (chance(area.x, area.y, tick) > 0.35 + 0.6 * raw) {
        grid *= 4.0;
    }
    vec2 cell = floor(uv * grid);
    vec3 hdr = picture((cell + 0.5) / grid);
    hdr *= 0.86 + 0.28 * chance(cell.x, cell.y, tick); // each block has its own error

    int tone = int(push.eye.z + 0.5);
    float light = dot(hdr, vec3(0.30, 0.55, 0.15));
    float steps = mix(40.0, 5.0, raw);
    light = exp2(floor(log2(max(light, 1e-3)) * steps / 5.0 + 0.5) * 5.0 / steps);
    vec3 one = tone == 1   ? vec3(2.1, 0.86, 0.10)
               : tone == 2 ? vec3(2.4, 0.16, 0.05)
               : tone == 3 ? vec3(0.35, 1.05, 1.75)
                           : hdr / max(dot(hdr, vec3(0.30, 0.55, 0.15)), 1e-3);
    hdr = one * light;

    // Rows that were not read; and the dark gaps between those that were.
    if (chance(band, tick, 11.0) < raw * 0.42) {
        hdr = one * 0.02 * chance(cell.x, cell.y, tick + 1.0);
    }
    hdr *= 1.0 - 0.6 * raw * step(0.5, fract(gl_FragCoord.y / 4.0));
    return hdr;
}

void main() {
    if (push.params.z < 0.0) { // debug views
        outColor = vec4(scene(vUv), 1.0);
        return;
    }
    vec3 hdr = push.eye.x > 0.0       ? starting(push.eye.x)
               : push.display.y > 0.0 ? glitched(min(push.display.y, 1.0))
                                      : picture(vUv);
    if (push.eye.w > 0.0) {
        hdr *= push.eye.w;
    }

    vec3 light = max(hdr, vec3(0.0)) * (push.params.w * kAcesPreScale);
    vec3 color = acesFilmic(light);
    // HDR: the same picture in the dark and the middle. What is bright goes through the same
    // curve with more room above it: a flame gets brighter there where it had to turn white.
    float room = push.display.x;
    float glow = 0.0;
    if (room > 1.0) {
        glow = smoothstep(0.35, 2.5, max(light.r, max(light.g, light.b)));
        color = mix(color, acesFilmic(light / room) * room, glow);
    }

    // The player's own setting for their screen: lifts or sinks the dark end most.
    color = pow(max(color, vec3(0.0)), vec3(push.source.w));

    // About +-0.5 LSB of dither, scaled to follow the sRGB encode's slope:
    // wide bloom gradients in dark rooms band visibly in 8 bits without it.
    float noise = ign(gl_FragCoord.xy) - 0.5;
    color += noise * (1.0 / 255.0) * (2.0 * sqrt(max(color, vec3(0.0))) + 0.02);

    // Alpha: the brightness as the eye sees it, for fxaa.frag. The window ignores it.
    color = max(color, vec3(0.0));
    if (glow > 0.0) { // such a screen shows deeper colours than sRGB has: below 0 or above, in its terms
        color = mix(color, kWideToSrgb * color, 0.7 * glow);
    }
    outColor = vec4(color, sqrt(max(dot(color, vec3(0.2126, 0.7152, 0.0722)), 0.0)));
}
