#version 450
#extension GL_GOOGLE_include_directive : require
// Cook-Torrance PBR: one shadowed directional key light (3 shadow cascades,
// ADR-033) + up to 16 point lights, the nearest with shadows + hemisphere ambient +
// exponential fog + emissive. The surface comes from the draw's material
// (ADR-038): base colour, normal, occlusion/roughness/metallic and emissive
// maps, on the mesh's UVs or projected in metres (common/surface.glsl). The
// instance adds its tint and glow, and may replace the roughness and metallic
// factors.
//
// Everything here is LINEAR and the output is scene-referred HDR radiance
// (RGBA16F target): exposure, tone mapping and bloom happen in the post
// chain (composite.frag), never here.
#include "common/draw.glsl"
#include "common/frame.glsl"
#include "common/surface.glsl"
#include "common/haze.glsl"

// Set in the pipeline of materials with an alpha cutoff only: a shader that
// may discard loses the early depth test.
layout(constant_id = 0) const bool kAlphaTest = false;
// See-through surfaces: outColor is laid over what is there already.
layout(constant_id = 1) const bool kBlend = false;

layout(location = 0) in vec3 vWorldPos;
layout(location = 1) in vec3 vWorldNormal;
layout(location = 3) in vec4 vWorldTangent;
layout(location = 6) flat in uint vInstance; // low half: the item, high half: its point lights
layout(location = 7) flat in vec4 vEmissive; // rgb: HDR radiance, a: roughness (< 0 = material's)
layout(location = 8) flat in vec4 vTint;     // rgb: albedo multiplier, a: metallic (same)

// One layer per cascade. Comparison sampler: each tap returns 1 (lit) or 0
// (occluded), and LINEAR filtering gives hardware 2x2 PCF per tap for free.
layout(set = 0, binding = 1) uniform sampler2DArrayShadow uShadowMap;
// Ambient occlusion of the pixel (R5): 1 = open. Plain white while it is off.
layout(set = 0, binding = 6) uniform sampler2D uAo;

// The point lights' shadows: a row per light, a tile per side of the cube around it.
layout(set = 0, binding = 7) uniform sampler2DShadow uLampShadows;

layout(location = 0) out vec4 outColor; // a: see the end of main

const float kPi = 3.14159265359;
const float kRimOpacity = 0.6; // of a see-through box's edges

// GGX/Trowbridge-Reitz: how many microfacets point exactly at H.
float distributionGGX(float NdotH, float roughness) {
    float a = roughness * roughness; // Disney remap: perceptually linear sliders
    float a2 = a * a;
    float d = NdotH * NdotH * (a2 - 1.0) + 1.0;
    return a2 / (kPi * d * d);
}

// Smith height-correlated-ish Schlick-GGX: microfacet self-shadowing.
float geometrySchlickGGX(float NdotX, float roughness) {
    float r = roughness + 1.0;
    float k = (r * r) / 8.0;
    return NdotX / (NdotX * (1.0 - k) + k);
}

// Fresnel-Schlick: reflectance grows toward grazing angles.
vec3 fresnelSchlick(float cosTheta, vec3 f0) {
    return f0 + (1.0 - f0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

// The one BRDF every light goes through. Returns outgoing radiance for
// incoming `radiance` from direction l (already includes N.L).
vec3 shade(vec3 n, vec3 v, vec3 l, vec3 albedo, vec3 f0, float roughness, float metallic,
           vec3 radiance) {
    float ndotl = max(dot(n, l), 0.0);
    if (ndotl <= 0.0) {
        return vec3(0.0);
    }
    vec3 h = normalize(v + l);
    float ndotv = max(dot(n, v), 0.0);
    float ndoth = max(dot(n, h), 0.0);

    float d = distributionGGX(ndoth, roughness);
    float g = geometrySchlickGGX(ndotv, roughness) * geometrySchlickGGX(ndotl, roughness);
    vec3 f = fresnelSchlick(max(dot(h, v), 0.0), f0);
    vec3 specular = (d * g * f) / max(4.0 * ndotv * ndotl, 0.0001);

    // Energy conservation: light is either reflected (kS=f) or refracted
    // into diffuse — and metals have no diffuse at all.
    vec3 kd = (vec3(1.0) - f) * (1.0 - metallic);
    return (kd * albedo / kPi + specular) * radiance * ndotl;
}

// Cascade c's shadow-map coordinate for a world position: uv in 0..1, z =
// the light depth to compare. The position is first pushed along the normal
// by a fraction of THAT cascade's texel (normal-offset bias): coarse far
// cascades need proportionally more, which a fixed epsilon cannot give.
vec3 cascadeCoord(int c, vec3 worldPos, vec3 n) {
    vec3 p = worldPos + n * (frame.cascadeTexel[c] * frame.shadowParams.w);
    vec4 clip = frame.cascadeViewProj[c] * vec4(p, 1.0); // ortho: w == 1
    return vec3(clip.xy * 0.5 + 0.5, clip.z);
}

// 3x3 PCF over hardware-compared taps in one cascade layer. Slope-scaled
// depth bias happened at shadow-RENDER time (rasterizer), per cascade.
float cascadePcf(int c, vec3 coord) {
    if (kBlend) { // faint: one tap will do
        return texture(uShadowMap, vec4(coord.xy, float(c), coord.z));
    }
    vec2 texel = 1.0 / vec2(textureSize(uShadowMap, 0).xy);
    float lit = 0.0;
    for (int y = -1; y <= 1; ++y) {
        for (int x = -1; x <= 1; ++x) {
            lit += texture(uShadowMap, vec4(coord.xy + vec2(x, y) * texel, float(c), coord.z));
        }
    }
    return lit / 9.0;
}

// How far inside cascade c's map a coordinate is: distance to the nearest
// map edge in uv, or -1 when the depth falls outside the cascade's slab.
float cascadeInset(vec3 coord) {
    if (coord.z <= 0.0 || coord.z >= 1.0) {
        return -1.0;
    }
    vec2 e = min(coord.xy, 1.0 - coord.xy);
    return min(e.x, e.y);
}

// 1 = fully lit, 0 = fully shadowed. Picks the FINEST cascade whose map
// holds the point (map-based selection: the stabilised cascades are spheres,
// so cascade 0 reaches well past its split), cross-fades into the next one
// over a band at the map edge, and fades to lit with view distance.
float shadowFactor(vec3 worldPos, vec3 n, float viewDist) {
    float fadeEnd = frame.shadowParams.y;
    if (viewDist >= fadeEnd) {
        return 1.0;
    }
    // Stay 2 texels inside the map so the PCF footprint never leaves it.
    float margin = 2.0 / float(textureSize(uShadowMap, 0).x);
    float band = frame.shadowParams.z;
    float lit = 1.0;
    for (int c = 0; c < kCascades; ++c) {
        vec3 coord = cascadeCoord(c, worldPos, n);
        float inset = cascadeInset(coord);
        if (inset < margin) {
            continue; // not (safely) in this cascade: try the next, coarser one
        }
        lit = cascadePcf(c, coord);
        if (inset < band && c + 1 < kCascades) {
            vec3 next = cascadeCoord(c + 1, worldPos, n);
            if (cascadeInset(next) >= margin) {
                lit = mix(cascadePcf(c + 1, next), lit, smoothstep(margin, band, inset));
            }
        }
        break;
    }
    return mix(lit, 1.0, smoothstep(frame.shadowParams.x, fadeEnd, viewDist));
}

// Inverse-square falloff, windowed (Karis 2013) so it reaches EXACTLY zero at
// the light's radius with zero slope — no visible cutoff ring, and the +1 in
// the denominator keeps it finite when a surface touches the light.
float pointAttenuation(float dist, float radius) {
    float x = dist / max(radius, 1e-4);
    float x2 = x * x;
    float window = clamp(1.0 - x2 * x2, 0.0, 1.0);
    return (window * window) / (dist * dist + 1.0);
}

const float kLampWeak = 0.02;

// How much of point light i arrives: 1 all, 0 none. toLight: from the surface to
// the light, not normalized; n: the surface's own normal, not a bumped one.
// strength: what the light adds here at most. A shadow in light this weak would not
// show, so it is not looked up (most lamps are that weak on most of what they reach).
float lampLight(int i, vec3 toLight, vec3 n, float strength) {
    float code = frame.pointColor[i].a;
    if (code < 1.0 || strength <= kLampWeak) {
        return 1.0; // it has no shadows (here)
    }
    float faint = max(fract(code), 1.0 - smoothstep(kLampWeak, 2.5 * kLampWeak, strength));
    if (dot(n, toLight) <= 0.0) {
        return faint; // the surface turns its back on it
    }
    // The side of the cube it is seen through, and the point and normal as that side
    // has them: x and y across it, z the way it looks (LampShadows' faceMatrix).
    vec3 v = -toLight;
    vec3 a = abs(v);
    int axis = a.x >= a.y && a.x >= a.z ? 0 : a.y >= a.z ? 1 : 2;
    vec3 p = axis == 0 ? v.yzx : axis == 1 ? v.zxy : v;
    vec3 m = axis == 0 ? n.yzx : axis == 1 ? n.zxy : n;
    float side = float(2 * axis + (p.z < 0.0 ? 1 : 0));
    const float inner = kLampTile - 2.0 * kLampBorder;
    float texel = 2.0 / inner; // how wide one is, a metre from the light
    p += m * (texel * abs(p.z)); // off the surface, against speckles
    float depth = abs(p.z);
    vec2 at = p.xy / depth;

    // Taps around the point. Each is compared with where THIS surface's plane lies
    // on its way, not with the point's own depth: a slanted wall does not shadow
    // itself then, however wide the taps are.
    float plane = min(dot(m, p) / depth, -1.0e-3);
    float range = frame.pointPosRadius[i].w;
    float scale = range / (range - kLampNear);
    bool averaged = frame.jitter.w > 0.5;
    int taps = kBlend ? 1 : averaged ? 2 : 9;
    float turn = 0.0;
    if (averaged && !kBlend) { // a different turn per pixel and frame, which TAA evens out
        turn = 6.2831853 * fract(frame.jitter.z +
                                 52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
    }
    mat2 turned = mat2(cos(turn), sin(turn), -sin(turn), cos(turn));
    const vec2 kDisc[2] = vec2[](vec2(0.45, 0.0), vec2(-0.85, 0.0));
    float lit = 0.0;
    for (int t = 0; t < taps; ++t) {
        vec2 o = kBlend     ? vec2(0.0)
                 : averaged ? turned * kDisc[t] * (2.8 * texel)
                            : vec2(t % 3 - 1, t / 3 - 1) * (1.4 * texel);
        float nearer = clamp(1.0 + dot(m.xy, o) / plane, 0.75, 1.33);
        float z = scale - scale * kLampNear * nearer / depth;
        vec2 uv = (at + o) * (0.5 * inner / kLampTile) + 0.5;
        uv = clamp(uv, vec2(0.75 / kLampTile), vec2(1.0 - 0.75 / kLampTile));
        lit += texture(uLampShadows, vec3((side + uv.x) / 6.0,
                                          (floor(code) - 1.0 + uv.y) * frame.lampShadows.x, z));
    }
    return mix(lit / float(taps), 1.0, faint);
}

// The world normal the material's normal map gives. Maps are "OpenGL" / glTF
// style: green points toward DECREASING v, which is where b points here.
vec3 mappedNormal(GpuMaterial mat, MapCoord c, vec3 n) {
    vec3 t, b;
    if (c.projected) {
        mat4 m = instances[vInstance & 0xFFFFu].model; // object axes -> world
        t = normalize(m[0].xyz) * c.t.x + normalize(m[1].xyz) * c.t.y +
            normalize(m[2].xyz) * c.t.z;
        t = normalize(t - n * dot(n, t));
        b = cross(n, t);
    } else if (vWorldTangent.w != 0.0) {
        t = normalize(vWorldTangent.xyz - n * dot(n, vWorldTangent.xyz));
        b = cross(n, t) * sign(vWorldTangent.w);
    } else {
        // No tangents in the mesh: a cotangent frame from screen derivatives.
        vec3 dp1 = dFdx(vWorldPos);
        vec3 dp2 = dFdy(vWorldPos);
        vec2 duv1 = dFdx(c.uv);
        vec2 duv2 = dFdy(c.uv);
        vec3 p2 = cross(dp2, n);
        vec3 p1 = cross(n, dp1);
        t = p2 * duv1.x + p1 * duv2.x;
        b = p2 * duv1.y + p1 * duv2.y;
        // Vulkan's y-down derivatives make this determinant negative: keep its sign.
        float inv = sign(dot(cross(dp1, dp2), n)) *
                    inversesqrt(max(max(dot(t, t), dot(b, b)), 1e-20));
        t *= inv;
        b *= -inv; // v grows downward, green grows upward
    }
    // Only red and green are read (a BC5 map has no more); z is rebuilt.
    vec2 xy = tap(mat.tex.y, c).rg * 2.0 - 1.0;
    float z = sqrt(max(1.0 - dot(xy, xy), 0.0));
    xy *= mat.params.z;
    return normalize(t * xy.x + b * xy.y + n * z);
}

// The share of light from all around that a surface mirrors: x scales f0, y is
// added to it (Karis 2014, an analytic fit of the split-sum BRDF table).
vec2 environmentBrdf(float ndotv, float roughness) {
    vec4 r = roughness * vec4(-1.0, -0.0275, -0.572, 0.022) + vec4(1.0, 0.0425, 1.04, -0.04);
    float a = min(r.x * r.x, exp2(-9.28 * ndotv)) * r.x + r.y;
    return vec2(-1.04, 1.04) * a + r.zw;
}

// How much light is left where `open` of it arrives directly: inside a corner it
// bounces on, the more the paler the walls (Jimenez et al. 2016).
vec3 withBounces(float open, vec3 color) {
    vec3 a = 2.0404 * color - 0.3324;
    vec3 b = -4.7951 * color + 0.6417;
    vec3 c = 2.7552 * color + 0.6903;
    return max(vec3(open), ((open * a + b) * open + c) * open);
}

// Light from all around: the hemisphere's two colours, received by matte
// surfaces and mirrored by metals and smooth ones. occlusion: how much of it
// arrives (1 = all).
vec3 ambientLight(vec3 n, vec3 geoNormal, vec3 v, vec3 albedo, vec3 f0, float roughness,
                  float metallic, float occlusion) {
    vec3 ground = frame.ambientGround.rgb;
    vec3 sky = frame.ambientSky.rgb;
    vec3 received = mix(ground, sky, n.y * 0.5 + 0.5);

    // The two colours mean a bright upper and a dim lower half: rough surfaces
    // mix them like a matte one does, smooth ones show the horizon between them.
    float ndotv = clamp(dot(n, v), 0.0, 1.0);
    vec3 r = reflect(-v, n);
    float up = clamp(r.y * mix(3.0, 1.0, roughness) * 0.5 + 0.5, 0.0, 1.0);
    vec3 mirrored = mix(ground, sky, up);
    vec2 env = environmentBrdf(ndotv, roughness);
    vec3 specular = f0 * env.x + env.y;
    // Light that leaves a rough metal only after several bounces, which the
    // table leaves out (Turquin 2019): without it rough metals turn grey.
    specular *= 1.0 + f0 * (1.0 / max(env.x + env.y, 0.05) - 1.0);

    // Occlusion was measured for the whole hemisphere; a mirror looks at a
    // small part of it (Lagarde 2014). Nor can a bump mirror what is below the
    // surface it sits on.
    float mirroredOpen =
        clamp(pow(ndotv + occlusion, exp2(-16.0 * roughness - 1.0)) - 1.0 + occlusion, 0.0, 1.0);
    float above = clamp(1.0 + dot(r, geoNormal), 0.0, 1.0);
    mirroredOpen *= above * above;

    vec3 matte = albedo * (1.0 - metallic) * (1.0 - specular);
    return received * matte * withBounces(occlusion, albedo) +
           mirrored * specular * withBounces(mirroredOpen, f0);
}

// Shade boxes: how much of the location's ambient light reaches a point. A dark
// hall is dark by itself then, seen from outside as well as from inside, and
// the world past its door stays lit.
float ambientShare(vec3 p) {
    float share = 1.0;
    for (int i = 0; i < int(frame.counts.y); ++i) {
        vec3 beyond = max(max(frame.shadeMin[i].xyz - p, p - frame.shadeMax[i].xyz), 0.0);
        float inside = 1.0 - clamp(length(beyond) / max(frame.shadeMax[i].w, 1e-3), 0.0, 1.0);
        share *= mix(1.0, frame.shadeMin[i].w, inside * inside * (3.0 - 2.0 * inside));
    }
    return share;
}

// The sun and the point lights on an opaque surface.
vec3 lightSolid(vec3 n, vec3 geoNormal, vec3 v, float viewDist, vec3 albedo, vec3 f0,
                float roughness, float metallic) {
    // Faces turned away from the sun skip the cascade lookups (9-18 compare taps):
    // they get nothing to shadow.
    vec3 color = shade(n, v, normalize(frame.lightDirection.xyz), albedo, f0, roughness, metallic,
                       frame.lightColor.rgb);
    if (color.r + color.g + color.b > 0.0) {
        // (The bias uses the real surface: a bumped normal would speckle.)
        color *= shadowFactor(vWorldPos, geoNormal, viewDist);
    }
    for (uint left = vInstance >> 16; left != 0u; left &= left - 1u) {
        int i = findLSB(left);
        vec3 toLight = frame.pointPosRadius[i].xyz - vWorldPos;
        float dist = length(toLight);
        float radius = frame.pointPosRadius[i].w;
        if (dist >= radius || dot(n, toLight) <= 0.0) {
            continue;
        }
        vec3 radiance = frame.pointColor[i].rgb * pointAttenuation(dist, radius);
        float arrives = lampLight(i, toLight, geoNormal,
                                  max(radiance.r, max(radiance.g, radiance.b)) *
                                      dot(n, toLight) / max(dist, 1e-5));
        if (arrives <= 0.0) {
            continue;
        }
        radiance *= arrives;
        color += shade(n, v, toLight / max(dist, 1e-5), albedo, f0, roughness, metallic, radiance);
    }
    return color;
}

// The mirrored part of shade() alone, already times N.L.
vec3 highlight(vec3 n, vec3 v, vec3 l, vec3 f0, float roughness) {
    float ndotl = max(dot(n, l), 0.0);
    float ndotv = max(dot(n, v), 0.0);
    vec3 h = normalize(v + l);
    float g = geometrySchlickGGX(ndotv, roughness) * geometrySchlickGGX(ndotl, roughness);
    return distributionGGX(max(dot(n, h), 0.0), roughness) * g *
           fresnelSchlick(max(dot(h, v), 0.0), f0) / max(4.0 * ndotv, 0.0001);
}

// All the light on a see-through surface. Its matte part is faint (albedo comes times
// the opacity), so what makes shade() and ambientLight() dear is left out: a light
// costs little more than its distance unless its highlight shows here. mirrored: the
// share of light from around that the surface sends to the camera.
vec3 lightPane(vec3 n, vec3 geoNormal, vec3 v, float viewDist, vec3 albedo, vec3 f0,
               float roughness, vec3 mirrored) {
    vec3 r = reflect(-v, n);
    // A highlight counts down to 1/600 of its middle: half vectors within this cosine
    // of the normal, so lights within twice that angle of the mirrored view.
    float a2 = roughness * roughness * roughness * roughness;
    float cos2 = clamp((1.0 - 25.0 * a2) / (1.0 - a2), 0.0, 1.0);
    float least = 2.0 * cos2 - 1.0;

    vec3 toSun = normalize(frame.lightDirection.xyz);
    vec3 color = vec3(0.0);
    float facing = dot(n, toSun);
    if (facing > 0.0) {
        vec3 sent = albedo * (facing / kPi);
        if (dot(r, toSun) > least) {
            sent += highlight(n, v, toSun, f0, roughness);
        }
        color = frame.lightColor.rgb * sent * shadowFactor(vWorldPos, geoNormal, viewDist);
    }
    for (uint left = vInstance >> 16; left != 0u; left &= left - 1u) {
        int i = findLSB(left);
        vec3 toLight = frame.pointPosRadius[i].xyz - vWorldPos;
        float dist2 = dot(toLight, toLight);
        float radius = frame.pointPosRadius[i].w;
        facing = dot(n, toLight);
        if (dist2 >= radius * radius || facing <= 0.0) {
            continue;
        }
        float near = inversesqrt(max(dist2, 1e-10));
        vec3 sent = albedo * (facing * near / kPi);
        if (dot(r, toLight) * near > least) {
            sent += highlight(n, v, toLight * near, f0, roughness);
        }
        vec3 radiance = frame.pointColor[i].rgb * pointAttenuation(dist2 * near, radius);
        color += radiance * sent *
                 lampLight(i, toLight, geoNormal, max(radiance.r, max(radiance.g, radiance.b)));
    }
    float share = ambientShare(vWorldPos);
    vec3 received = share * mix(frame.ambientGround.rgb, frame.ambientSky.rgb, n.y * 0.5 + 0.5);
    float up = clamp(r.y * mix(3.0, 1.0, roughness) * 0.5 + 0.5, 0.0, 1.0);
    return color + received * albedo * (1.0 - mirrored) +
           share * mix(frame.ambientGround.rgb, frame.ambientSky.rgb, up) * mirrored;
}

// What the material's maps say here. Maps it does not have stay 0.
struct Texels {
    vec4 base; // _SRGB format: the sampler hands us LINEAR colour, no manual pow(2.2)
    vec3 orm;
    vec3 emissive;
    vec3 normal; // world space
};

// Adds `weight` of the maps at c. n: the surface's own normal.
void readMaps(GpuMaterial mat, MapCoord c, vec3 n, float weight, inout Texels texels) {
    texels.base += weight * tap(mat.tex.x, c);
    if ((mat.flags.x & kMatOrmMap) != 0u) {
        texels.orm += weight * tap(mat.tex.z, c).rgb;
    }
    if ((mat.flags.x & kMatEmissiveMap) != 0u) {
        texels.emissive += weight * tap(mat.tex.w, c).rgb;
    }
    if ((mat.flags.x & kMatNormalMap) != 0u) {
        texels.normal += weight * mappedNormal(mat, c, n);
    }
}

// Smooth noise with one random value per cell corner: 0..1, on average 0.5.
float valueNoise(vec3 p) {
    vec3 cell = floor(p);
    vec3 f = p - cell;
    f = f * f * (3.0 - 2.0 * f);
    uvec3 a = uvec3(ivec3(cell)) * uvec3(1597334677u, 3812015801u, 2798796415u);
    uvec3 b = a + uvec3(1597334677u, 3812015801u, 2798796415u);
    // The corners in the order (x, y): 00, 10, 01, 11, on the near and far side in z.
    uvec4 plane = uvec4(a.x ^ a.y, b.x ^ a.y, a.x ^ b.y, b.x ^ b.y);
    uvec4 near = plane ^ a.z;
    uvec4 far = plane ^ b.z;
    near = (near ^ (near >> 15)) * 2246822519u;
    far = (far ^ (far >> 15)) * 2246822519u;
    near ^= near >> 13;
    far ^= far >> 13;
    vec4 corners = mix(vec4(near & 0xFFFFu), vec4(far & 0xFFFFu), f.z) / 65535.0;
    vec2 edges = mix(corners.xz, corners.yw, f.x);
    return mix(edges.x, edges.y, f.y);
}

// Materials with `macro`: large soft patches of light and dark that hide the
// texture's repeats. In metres along the object's axes, like box projection.
float macroShade(GpuMaterial mat) {
    vec2 strengthAndScale = unpackHalf2x16(mat.flags.y);
    vec3 p = vProjPos * strengthAndScale.y;
    float n = 0.62 * valueNoise(p) + 0.38 * valueNoise(p * 2.63 + 31.7);
    return 1.0 + strengthAndScale.x * (2.0 * n - 1.0);
}

// Open ground: four materials by the shares the mesh carries. Where two meet, the one whose own
// surface stands higher there wins, so gravel lies between grass and not under a grey veil.
void readGround(GpuMaterial mat, vec3 n, inout Texels texels) {
    vec4 share = vec4(vUv, vWorldTangent.w, 0.0);
    share.w = max(1.0 - share.x - share.y - share.z, 0.0);
    vec3 dpx = dFdx(vProjPos);
    vec3 dpy = dFdy(vProjPos);
    float far = clamp((distance(vWorldPos, frame.cameraPos.xyz) - 40.0) / 60.0, 0.0, 1.0);
    vec4 ragged = vec4(valueNoise(vProjPos * 1.9), valueNoise(vProjPos * 2.7 + 11.3),
                       valueNoise(vProjPos * 3.7 + 47.1), valueNoise(vProjPos * 0.9 + 5.9));
    vec4 w = share * (0.35 + mix(1.3 * ragged, vec4(0.65), far));
    float top = max(max(w.x, w.y), max(w.z, w.w));
    w = max(w - 0.72 * top, 0.0) * step(0.004, share);
    w /= w.x + w.y + w.z + w.w;
    for (int i = 0; i < 4; ++i) {
        if (w[i] <= 0.0) {
            continue;
        }
        GpuMaterial layer = materials[mat.tex[i]];
        Texels t = Texels(vec4(0.0), vec3(0.0), vec3(0.0), vec3(0.0));
        if (i == 3 && n.y < 0.90) { // the last layer is rock: it stands on slopes, all three planes
            vec3 planes = planeWeights();
            for (int k = 0; k < 3; ++k) {
                if (planes[k] > 0.0) {
                    readMaps(layer, projectAlong(layer, k, dpx, dpy), n, planes[k], t);
                }
            }
        } else {
            readMaps(layer, projectAlong(layer, 1, dpx, dpy), n, 1.0, t);
        }
        texels.base += w[i] * vec4(t.base.rgb * layer.baseColor.rgb * macroShade(layer), 1.0);
        bool mapped = (layer.flags.x & kMatOrmMap) != 0u;
        texels.orm += w[i] * vec3(mapped ? mix(1.0, t.orm.r, layer.params.w) : 1.0,
                                  layer.params.x * (mapped ? t.orm.g : 1.0), 0.0);
        texels.normal += w[i] * ((layer.flags.x & kMatNormalMap) != 0u ? t.normal : n);
    }
}

// See-through boxes with a `rim`: 1 in a band along the edges of the unit cube the
// instance stretches, 0 on the open pane.
float rimShare(GpuMaterial mat) {
    uint id = vInstance & 0xFFFFu;
    mat4 m = instances[id].model;
    vec3 size = vec3(length(m[0].xyz), length(m[1].xyz), length(m[2].xyz));
    // Metres to the box's sides, along its three axes. One is 0 on any face, so the
    // middle one is the way to the nearest edge.
    vec3 d = 0.5 * size - abs(vProjPos - instances[id].anchor.xyz);
    float edge = max(min(d.x, d.y), min(max(d.x, d.y), d.z));
    float width = uintBitsToFloat(mat.flags.z);
    float soft = 0.75 * fwidth(edge) + 1.0e-4;
    return 1.0 - smoothstep(width - soft, width + soft, edge);
}

// Running water: materials whose `occlusion` is above 1 (it means nothing without an orm map).
// 2 is a surface, 3 a thin sheet over something else: foam, falls. The frame data has no clock: a
// script passes the time in the instance's metallic, 0..1 over and over (20 s), and every layer
// moves by whole repeats meanwhile, so the jump back does not show. The instance's roughness
// says how lively it is.
const float kWaterSurface = 1.5;
const float kWaterSheet = 2.5;
const float kRunningLight = 3.5; // `occlusion` above this: a fibre, not water (runningLight)

vec2 ripple(uint map, vec2 uv) {
    return texture(uTextures[map], uv).xy * 2.0 - 1.0;
}

// A level surface, in world metres. pace: up to 0.5 it lies still, more and more choppy;
// above, it runs toward +z. Returns the normal; foam: how much froth floats here.
vec3 waterSurface(GpuMaterial mat, float time, float pace, out float foam) {
    vec2 p = vWorldPos.xz;
    float run = floor(max(pace - 0.5, 0.0) * 64.0 + 0.5); // 3 m each in one cycle
    vec2 a = p / 3.0 + time * vec2(run > 0.0 ? 0.0 : 1.0, -run);
    vec2 b = mat2(0.6, 0.8, -0.8, 0.6) * p / 1.37 +
             time * (run > 0.0 ? -floor(vec2(0.8, 0.6) * run * 2.19 + 0.5) : vec2(-2.0, 3.0));
    vec2 slope = ripple(mat.tex.y, p.yx / 11.0 + time * vec2(-1.0, 1.0)) * 0.7 +
                 ripple(mat.tex.y, a) + ripple(mat.tex.y, b) * 0.6;
    slope *= mat.params.z * mix(0.45, 1.0, clamp(pace * 2.0, 0.0, 1.0));
    // Froth: torn along the current, and only where two patterns meet.
    vec2 torn = run > 0.0 ? vec2(1.0 / 1.9, 1.0 / 4.0) : vec2(1.0 / 4.0);
    float f = texture(uTextures[mat.tex.x], p * torn - time * vec2(0.0, floor(run * 0.75 + 0.5))).r *
              texture(uTextures[mat.tex.x], p / vec2(5.3, 7.1) + 0.31 - time * vec2(0.0, floor(run * 0.42 + 0.5))).r;
    foam = 0.85 * smoothstep(0.42, 0.95, f * 4.0 * max(pace - 0.12, 0.0));
    return normalize(vec3(slope.x, 1.0, -slope.y));
}

// A sheet with u along the flow and v across it, 0..1: how much of it is there.
float waterSheet(GpuMaterial mat, float time, float pace) {
    float run = floor(pace * 32.0 + 0.5); // repeats in one cycle
    float f = texture(uTextures[mat.tex.x], vUv - time * vec2(run, 0.0)).r *
              texture(uTextures[mat.tex.x],
                      vUv * vec2(2.0, 1.0) + vec2(0.4, 0.37) - time * vec2(floor(run * 2.6 + 0.5), 0.0)).r;
    float inside = min(vUv.y, 1.0 - vUv.y) * 2.0;
    return smoothstep(0.02, 0.45, f * 3.2 - 1.15 * (1.0 - smoothstep(0.0, 0.75, inside)));
}

// Running light: materials of `occlusion` 4, the glass fibres of the data cable. u = metres along
// the fibre, v's whole part = which fibre (its own phase and pace), its fraction = round it. The
// clock is the water's (instance metallic, 0..1 over and over): every fibre moves by a whole
// number of its own pulse spacings in that time and repeats its pattern after as many.
float lot(float a, float b) { return fract(sin(a * 12.9898 + b * 78.233) * 43758.5453); }

// The share of the instance's glow that leaves the fibre here.
float runningLight(float time, vec3 n, vec3 v) {
    // How squarely the fibre is seen ACROSS its length: 1 along its middle, 0 at its two edges,
    // whatever the slant along it (a tunnel's fibres are all seen nearly end on).
    vec3 along = dFdx(vWorldPos) * dFdy(vUv.y) - dFdy(vWorldPos) * dFdx(vUv.y);
    along *= inversesqrt(max(dot(along, along), 1e-20));
    vec3 across = v - along * dot(v, along);
    float facing = clamp(dot(n, across * inversesqrt(max(dot(across, across), 1e-8))), 0.0, 1.0);
    float fibre = floor(vUv.y);
    float round_ = fract(vUv.y);
    float spacing = mix(6.0, 15.0, lot(fibre, 1.0));                  // metres from pulse to pulse
    float cells = floor(mix(8.0, 16.0, lot(fibre, 2.0)));             // spacings in one cycle
    float busy = mix(0.25, 0.95, lot(fibre, 3.0));
    float blur = fwidth(vUv.x);
    float light = 0.0;
    // Two trains: long heavy pulses, and short quick ones between them.
    for (int i = 0; i < 2; ++i) {
        float k = float(i);
        float gap = spacing / (1.0 + 1.6 * k);
        float run = cells * (1.0 + k);
        float x = vUv.x / gap - time * run + lot(fibre, 4.0 + k);
        float cell = mod(floor(x), run);
        float seed = lot(fibre * 3.0 + k, cell);
        if (seed > busy) {
            continue;
        }
        float tail = mix(0.4, 3.2, lot(cell, fibre + 9.0 * k)) / (1.0 + k);
        float head = 0.93;
        // Metres behind the sharp head, which is pointed: it comes further in the middle.
        float behind = (head - fract(x)) * gap - (1.0 - facing * facing) * 0.9;
        float edge = max(blur, 0.12);
        float body = behind > 0.0 ? exp(-behind / tail) + 2.5 * exp(-behind / 0.25)
                                  : 3.5 * max(1.0 + behind / edge, 0.0);
        // (gone before the next cell begins)
        body *= smoothstep(0.0, 0.25, fract(x));
        light += body * mix(1.0, 0.45, k) * mix(0.5, 1.4, lot(cell, fibre + 17.0));
    }
    // Glass: a thin hot core, fine strands round it, a soft body, and a glint along both edges.
    float strand = 0.5 + 0.5 * sin(round_ * 31.42 + fibre * 2.4 + vUv.x * 0.7);
    float inside = 0.07 + 0.22 * facing * facing + 1.5 * pow(facing, 24.0) +
                   0.55 * strand * strand * strand * strand * facing;
    float edgeOn = pow(1.0 - facing, 4.0);
    return light * (inside + 0.25 * edgeOn) + 0.006 + 0.02 * pow(facing, 24.0) + 0.05 * edgeOn;
}

// Still, deep water under a word of glowing tubes (`occlusion` 5, see-through): the title's hall.
// What stands mirrored below it shows through as its reflection; the word is worked out here,
// so that the swell and the rings of falling drops bend it. The instance carries, 8 bits each:
//   emissive.rgb, tint.r   how bright each of the 11 letters is (0..4), and how amber they are
//   tint.gb                two drops: where one fell (x, z) and when
//   roughness              the same for a handful of sparks, which fall round that place
//   metallic               the time, 0..1 for kStillSpan seconds
const float kStillWater = 4.5;
const float kStillSpan = 32.0;
const vec2 kStillReach = vec2(20.0, 12.0); // metres a drop's 8 bits stand for, from the middle
const vec4 kWordArea = vec4(-5.12, -0.14, 10.24, 1.28); // of the base map, seen from the front
const float kWordHigh = 0.62; // the word's foot stands this far above the instance's middle,
const float kWordNear = 0.022; // and its tubes this far before it

vec3 bytesOf(float bits) {
    uint u = uint(bits + 0.5);
    return vec3(u & 255u, (u >> 8) & 255u, (u >> 16) & 255u) / 255.0;
}

// The slope one ring adds: a few waves on a front that runs outward and dies away. blur: metres
// one pixel covers here (waves finer than that are left out).
vec2 ringSlope(vec2 p, vec2 at, float age, float strength, float blur) {
    if (age <= 0.0 || age > 5.0) {
        return vec2(0.0);
    }
    vec2 d = p - at;
    float r = max(length(d), 1e-3);
    float behind = 0.62 * age - r;
    float wide = 0.10 + 0.07 * age;
    float wave = 34.0 / (1.0 + 0.35 * age);
    float a = strength * exp(-0.85 * age) / (1.0 + 1.6 * r) *
              exp(-behind * behind / (2.0 * wide * wide)) * exp(-0.10 * blur * blur * wave * wave);
    return d / r * (a * cos(behind * wave));
}

// How bright the letters are where x (metres from the word's middle) falls among them.
// soft: metres over which one gives way to the next.
float letterLight(float x, float soft, vec3 a, vec3 b, vec3 c, vec3 d) {
    float light[11] = float[](a.x, a.y, a.z, b.x, b.y, b.z, c.x, c.y, c.z, d.x, d.y);
    // Half way between one letter and the next (title.lua: WIDE, GAP).
    const float kEnd[10] = float[](-3.99, -2.99, -2.07, -1.15, -0.21, 0.71, 1.63, 2.59, 2.99, 3.97);
    float seen = light[0];
    for (int i = 1; i < 11; ++i) {
        seen = mix(seen, light[i], smoothstep(-soft, soft, x - kEnd[i - 1]));
    }
    return seen;
}

// The still water's whole colour; covered: how much of what is mirrored below it is hidden.
vec3 stillWater(GpuMaterial mat, vec3 v, float viewDist, out float covered) {
    vec3 lettersA = bytesOf(vEmissive.r);
    vec3 lettersB = bytesOf(vEmissive.g);
    vec3 lettersC = bytesOf(vEmissive.b);
    vec3 lettersD = bytesOf(vTint.r);
    float time = vTint.a * kStillSpan;
    vec3 middle = instances[vInstance & 0xFFFFu].model[3].xyz;
    vec3 p = vWorldPos - middle;
    vec2 at = p.xz;
    float blur = max(length(dFdx(at)), length(dFdy(at)));

    // A long slow swell, and the faintest skin on it.
    vec2 slope = vec2(0.0);
    const vec4 kSwell[4] = vec4[](vec4(0.9, 1.7, 0.55, 0.0050), vec4(-1.6, 2.1, 0.80, 0.0042),
                                  vec4(2.9, 1.2, 1.05, 0.0030), vec4(-3.4, -3.9, 1.45, 0.0022));
    for (int i = 0; i < 4; ++i) {
        slope += normalize(kSwell[i].xy) * kSwell[i].w *
                 cos(dot(at, kSwell[i].xy) + time * kSwell[i].z + float(i) * 1.7);
    }
    slope += (texture(uTextures[mat.tex.y], at / 2.3 + time * vec2(0.010, 0.006)).xy * 2.0 - 1.0) *
             mat.params.z * 0.010;
    for (int i = 0; i < 2; ++i) {
        vec3 drop = bytesOf(i == 0 ? vTint.g : vTint.b);
        slope += ringSlope(at, (drop.xy - 0.5) * kStillReach, time - drop.z * kStillSpan, 0.34, blur);
    }
    vec3 spray = bytesOf(max(vEmissive.a, 0.0) * 16777216.0);
    float since = time - spray.z * kStillSpan;
    if (since > 0.0 && since < 5.0) {
        for (int i = 0; i < 12; ++i) {
            float k = float(i);
            vec2 to = (spray.xy - 0.5) * kStillReach + (vec2(lot(k, 1.0), lot(k, 2.0)) - 0.5) * vec2(7.4, 3.2);
            slope += ringSlope(at, to, since - 1.5 * lot(k, 3.0), 0.16, blur);
        }
    }

    vec3 n = normalize(vec3(-slope.x, 1.0, -slope.y));
    float facing = clamp(dot(n, v), 0.0, 1.0);
    float mirrors = 0.03 + 0.97 * pow(1.0 - facing, 4.4);

    // The word: straight reflections, and wide ones along the way one looks, which draw the
    // light out into streaks (many small slopes lie within one pixel).
    vec3 color = vec3(0.0);
    vec2 away = normalize(v.xz + vec2(1e-5));
    const float kTaps[11] = float[](0.0, 0.010, -0.010, 0.026, -0.024, 0.052, -0.044, 0.085, -0.068, 0.130, -0.098);
    const float kShare[11] = float[](0.30, 0.15, 0.15, 0.09, 0.09, 0.055, 0.050, 0.040, 0.035, 0.022, 0.018);
    // (each pixel looks a little beside them, else the few copies would show as copies)
    float beside = fract(frame.jitter.z + 52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)))) - 0.5;
    for (int i = 0; i < 11; ++i) {
        float lean = kTaps[i] * (1.0 + 0.45 * beside);
        vec3 m = normalize(vec3(-slope.x + away.x * lean, 1.0, -slope.y + away.y * lean));
        vec3 r = reflect(-v, m);
        if (abs(r.z) < 1e-4) {
            continue;
        }
        float far = (kWordNear - p.z) / r.z;
        if (far <= 0.0) {
            continue;
        }
        vec3 hit = p + r * far;
        vec2 uv = (vec2(hit.x, hit.y - kWordHigh) - kWordArea.xy) / kWordArea.zw;
        float level = log2(max(200.0 * (0.4 * blur + far * (0.004 + 0.50 * abs(lean))), 1.0));
        // (the map repeats: its edges are dark)
        float inside = step(0.0, uv.y) * step(uv.y, 1.0) * step(0.0, uv.x) * step(uv.x, 1.0);
        float shape = inside * textureLod(uTextures[mat.tex.x], vec2(uv.x, 1.0 - uv.y), level).r;
        // the lit air round the tubes
        float glow = 0.045 * exp(-2.4 * abs(uv.y - 0.5) - 1.6 * max(abs(hit.x) - 4.4, 0.0));
        float light = letterLight(hit.x, 0.17, lettersA, lettersB, lettersC, lettersD) * 4.0;
        float round_ = letterLight(hit.x, 0.90, lettersA, lettersB, lettersC, lettersD) * 4.0;
        vec3 tone = mix(vec3(2.5, 3.1, 4.0), vec3(11.0, 4.7, 0.7), lettersD.z);
        color += tone * ((light * shape + round_ * glow) * kShare[i] * smoothstep(0.0, 0.05, abs(r.z)));
    }
    color *= mirrors;

    // Lamps: the same slopes give one soft streak each, never a dot.
    for (uint left = vInstance >> 16; left != 0u; left &= left - 1u) {
        int i = findLSB(left);
        vec3 toLight = frame.pointPosRadius[i].xyz - vWorldPos;
        float dist = length(toLight);
        if (dist < frame.pointPosRadius[i].w && toLight.y > 0.0) {
            vec3 l = toLight / max(dist, 1e-4);
            color += frame.pointColor[i].rgb * pointAttenuation(dist, frame.pointPosRadius[i].w) *
                     (highlight(n, v, l, vec3(0.03), 0.24) * 0.55 +
                      highlight(n, v, l, vec3(0.03), 0.42) * 0.45 + mat.baseColor.rgb * n.y * l.y / kPi);
        }
    }
    covered = 1.0 - 0.92 * mirrors;
    return color;
}

// The sky in a water surface, without the canyon's rim that stands in front of it low down.
vec3 mirroredSky(vec3 r) {
    vec3 sky = mix(frame.skyHorizon.rgb, frame.skyZenith.rgb, sqrt(max(r.y, 0.0)));
    if (frame.skyParams.x > 0.5) {
        int map = int(frame.skyGround.a + 0.5);
        vec2 uv = vec2((atan(r.x, -r.z) + frame.skyHorizon.a) / (2.0 * kPi) + 0.5,
                       acos(clamp(r.y, 0.0, 1.0)) / kPi);
        sky = textureLod(uTextures[map], uv, max(float(textureQueryLevels(uTextures[map])) - 9.0, 0.0)).rgb *
              frame.skyParams.y;
    }
    return mix(frame.ambientGround.rgb * 0.45, sky, smoothstep(0.02, 0.34, r.y));
}

void main() {
    GpuMaterial mat = materials[materialIndex()];
    if (kBlend && mat.params.w > kStillWater) {
        vec3 to = frame.cameraPos.xyz - vWorldPos;
        float covered;
        vec3 seen = stillWater(mat, to / max(length(to), 1e-5), length(to), covered);
        outColor = vec4(seen, min(covered, 0.97));
        return;
    }
    bool isFibre = mat.params.w > kRunningLight;
    bool waterIsSheet = !isFibre && mat.params.w > kWaterSheet;
    bool waterIsSurface = !isFibre && !waterIsSheet && mat.params.w > kWaterSurface;
    float froth = 0.0;
    float rim = kBlend && mat.flags.z != 0u ? rimShare(mat) : 0.0;
    vec3 geoNormal = normalize(vWorldNormal); // the surface's own; n adds the normal map
    Texels texels = Texels(vec4(0.0), vec3(0.0), vec3(0.0), vec3(0.0));
    if (waterIsSurface) {
        texels.normal = waterSurface(mat, max(vTint.a, 0.0), max(vEmissive.a, 0.0), froth);
        texels.base = vec4(1.0);
    } else if (waterIsSheet) {
        texels.base = vec4(1.0, 1.0, 1.0, waterSheet(mat, max(vTint.a, 0.0), max(vEmissive.a, 0.0)));
        texels.normal = geoNormal;
    } else if ((mat.flags.x & kMatGround) != 0u) {
        readGround(mat, geoNormal, texels);
    } else if ((mat.flags.x & kMatTriplanar) != 0u) {
        // Each plane bends the surface's own normal by its map in its own
        // directions, so the blend stays a normal of this surface.
        vec3 w = planeWeights();
        vec3 dpx = dFdx(vProjPos);
        vec3 dpy = dFdy(vProjPos);
        for (int i = 0; i < 3; ++i) {
            if (w[i] > 0.0) {
                readMaps(mat, projectAlong(mat, i, dpx, dpy), geoNormal, w[i], texels);
            }
        }
    } else {
        MapCoord c = mapCoord(mat);
        // The far side of a clear pane adds nothing but its edges. (Projected maps
        // only: they are read with gradients, which need no neighbours from here on.)
        if (kBlend && mat.flags.z != 0u && !gl_FrontFacing && rim == 0.0 && c.projected) {
            outColor = vec4(0.0);
            return;
        }
        if ((mat.flags.x & kMatSheet) != 0u) {
            // A film: this picture melts into the next one.
            float side = float(mat.flags.w);
            float last = side * side - 1.0;
            float at = clamp(vEmissive.r, 0.0, last);
            MapCoord from = c;
            MapCoord to = c;
            float a = floor(at);
            float b = min(a + 1.0, last);
            from.uv = (vec2(mod(a, side), floor(a / side)) + c.uv) / side;
            to.uv = (vec2(mod(b, side), floor(b / side)) + c.uv) / side;
            texels.base = mix(tap(mat.tex.x, from), tap(mat.tex.x, to), at - a);
            texels.base.a *= vEmissive.g;
        } else {
            readMaps(mat, c, geoNormal, 1.0, texels);
        }
    }
    vec3 albedo = texels.base.rgb * mat.baseColor.rgb * vTint.rgb;
    if ((mat.flags.x & kMatMacro) != 0u) {
        albedo *= macroShade(mat);
    }

    // Surface response: the instance's own factors, else the material's,
    // times the map (R occlusion, G roughness, B metallic).
    float roughness = vEmissive.a >= 0.0 ? vEmissive.a : mat.params.x;
    float metallic = vTint.a >= 0.0 ? vTint.a : mat.params.y;
    if (waterIsSurface || waterIsSheet) { // (those two carry its time and pace)
        roughness = mix(mat.params.x, 0.9, froth);
        metallic = 0.0;
        albedo = mix(albedo, vec3(0.50, 0.55, 0.56), froth);
    } else if (isFibre) { // (the same: its metallic is the time)
        roughness = mat.params.x;
        metallic = 0.0;
    }
    float occlusion = 1.0;
    if ((mat.flags.x & kMatOrmMap) != 0u) {
        occlusion = mix(1.0, texels.orm.r, mat.params.w);
        roughness *= texels.orm.g;
        metallic *= texels.orm.b;
    }

    vec3 n = geoNormal;
    if ((mat.flags.x & kMatNormalMap) != 0u) {
        n = normalize(texels.normal);
        // Specular anti-aliasing (Tokuyoshi-Kaplanyan): bumps smaller than a
        // pixel widen the highlight instead of sparkling.
        vec3 nx = dFdx(n);
        vec3 ny = dFdy(n);
        float kernel = min(0.5 * (dot(nx, nx) + dot(ny, ny)), 0.18);
        roughness = min(roughness, 1.0);
        roughness = sqrt(sqrt(min(roughness * roughness * roughness * roughness + kernel, 1.0)));
    }
    if (kAlphaTest && texels.base.a < mat.baseColor.a) {
        discard; // (after the last screen derivative, which needs its neighbours)
    }
    if ((mat.flags.x & kMatFlipBack) != 0u && !gl_FrontFacing) {
        n = -n;
        geoNormal = -geoNormal;
    }
    // The roughness floor keeps the GGX lobe finite.
    roughness = clamp(roughness, 0.045, 1.0);
    metallic = clamp(metallic, 0.0, 1.0);

    vec3 emissive = mat.emissive.rgb;
    if ((mat.flags.x & kMatEmissiveMap) != 0u) {
        emissive *= texels.emissive;
    }
    if ((mat.flags.x & kMatSheet) == 0u) {
        emissive = max(emissive + vEmissive.rgb, vec3(0.0)); // (below 0 it puts a thing's own lights out)
    }

    vec3 toCamera = frame.cameraPos.xyz - vWorldPos;
    float viewDist = length(toCamera);
    vec3 v = toCamera / max(viewDist, 1e-5);

    if (isFibre) { // the glow is the light in it, and it sinks into the dark far off
        emissive *= runningLight(max(vTint.a, 0.0), n, v) * exp(-viewDist / 75.0);
    }

    // Metals tint their reflection with albedo; dielectrics reflect ~4% white.
    vec3 f0 = mix(vec3(0.04), albedo, metallic);

    // See-through: `opacity` is how much the matte part of the surface hides. Only
    // that part is scaled by it; what the surface mirrors arrives whole, and takes
    // the place of as much light from behind (more toward grazing angles).
    float covered = 1.0;
    vec3 color = vec3(0.0);
    if (kBlend) {
        float opacity = clamp(mat.emissive.a * texels.base.a, 0.0, 1.0);
        opacity = mix(opacity, max(opacity, kRimOpacity), rim);
        vec2 env = environmentBrdf(clamp(dot(n, v), 0.0, 1.0), roughness);
        vec3 mirrored = f0 * env.x + env.y;
        if (roughness > 0.98) {
            mirrored = vec3(0.0); // mist mirrors nothing (its card would show)
        }
        covered = 1.0 - (1.0 - opacity) * (1.0 - dot(mirrored, vec3(1.0 / 3.0)));
        covered = min(covered, 0.97); // never all: see the end
        color = lightPane(n, geoNormal, v, viewDist, albedo * (opacity * (1.0 - metallic)), f0,
                          roughness, mirrored);
    } else {
        color = lightSolid(n, geoNormal, v, viewDist, albedo, f0, roughness, metallic);
    }

    // Hemisphere ambient: sky tint from above, ground bounce from below.
    // Shadows kill direct light only, so this is what gives shadowed
    // interiors their form. Only here does ambient occlusion count: the
    // material's own (cracks in its map) or the scene's, whichever is darker.
    float open = 1.0;
    if ((vMaterial >> 30 & kInstNoAo) == 0u) {
        open = textureLod(uAo, gl_FragCoord.xy * frame.screen.xy, 0.0).r;
    }
    if (frame.screen.z > 0.5) { // debug view
        outColor = kBlend ? vec4(0.0) : vec4(vec3(open), 1.0);
        return;
    }
    float share = ambientShare(vWorldPos);
    if (!kBlend) {
        color += share * ambientLight(n, geoNormal, v, albedo, f0, roughness, metallic,
                                      min(occlusion, open));
        if (waterIsSurface) { // what it mirrors is the sky itself, not the ambient light's two colours
            vec3 r = reflect(-v, n);
            r = normalize(vec3(r.x, abs(r.y), r.z));
            float up = clamp(r.y * mix(3.0, 1.0, roughness) * 0.5 + 0.5, 0.0, 1.0);
            vec2 env = environmentBrdf(clamp(dot(n, v), 0.0, 1.0), roughness);
            color += share * open * (1.0 - froth) * (f0.r * env.x + env.y) *
                     (mirroredSky(r) - mix(frame.ambientGround.rgb, frame.ambientSky.rgb, up));
            color = max(color, vec3(0.0));
        }
    }

    // Exponential distance fog, in linear HDR (before any tone mapping).
    float haze = hazeBetween(frame.cameraPos.xyz, vWorldPos, viewDist);
    float transmittance = exp(-haze);
    color = mix(frame.fogColor.rgb * (share * covered), color, transmittance); // haze indoors is unlit too

    // Emissive is added AFTER lighting, shadows and fog. It only fades at
    // half the fog rate: emitters are the game's colour language and must
    // read through haze, while still sinking into it at long range.
    color += emissive * exp(-0.5 * haze);

    if (kBlend) {
        // Where the map says there is nothing, nothing shines either. The blending
        // keeps 1 - a of what is behind, in the target's alpha too: how much of the
        // pixel is what the depth buffer says it is (taa.comp).
        float there = clamp(texels.base.a * 16.0, 0.0, 1.0);
        outColor = vec4(color, covered) * there;
        return;
    }

    // Alpha: how far the last frames may smooth this pixel (taa.comp). Water runs on inside a
    // surface that stands still, so most of its past is of no use.
    float smoothed = waterIsSurface ? mix(0.7, 0.15, clamp(vEmissive.a * 2.0, 0.0, 1.0)) : 1.0;
    outColor = vec4(color, (vMaterial >> 30 & kInstFleeting) == 0u ? smoothed : 0.0);
}
