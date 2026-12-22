#version 450
#extension GL_GOOGLE_include_directive : require
// Cook-Torrance PBR: one shadowed directional key light (3 shadow cascades,
// ADR-033) + up to 16 unshadowed point lights + hemisphere ambient +
// exponential fog + emissive. The surface comes from the draw's material
// (ADR-038): base colour, normal, occlusion/roughness/metallic and emissive
// maps, on the mesh's UVs or box-projected in metres. The instance adds its
// tint and glow, and may replace the roughness and metallic factors.
//
// Everything here is LINEAR and the output is scene-referred HDR radiance
// (RGBA16F target): exposure, tone mapping and bloom happen in the post
// chain (composite.frag), never here.
#include "common/draw.glsl"
#include "common/frame.glsl"

layout(location = 0) in vec3 vWorldPos;
layout(location = 1) in vec3 vWorldNormal;
layout(location = 2) in vec2 vUv;
layout(location = 3) in vec4 vWorldTangent;
layout(location = 4) in vec3 vProjPos;
layout(location = 5) in vec3 vProjNormal;
layout(location = 6) flat in uint vInstance;
layout(location = 7) flat in vec4 vEmissive; // rgb: HDR radiance, a: roughness (< 0 = material's)
layout(location = 8) flat in vec4 vTint;     // rgb: albedo multiplier, a: metallic (same)
layout(location = 9) flat in uint vMaterial; // the same for a whole draw

// One layer per cascade. Comparison sampler: each tap returns 1 (lit) or 0
// (occluded), and LINEAR filtering gives hardware 2x2 PCF per tap for free.
layout(set = 0, binding = 1) uniform sampler2DArrayShadow uShadowMap;

// Every texture (ADR-038). Indices come from the draw's material, which is the
// same for all instances of one draw, so no nonuniform indexing is needed.
layout(set = 1, binding = 0) uniform sampler2D uTextures[1024]; // Renderer::kMaxTextures

layout(location = 0) out vec4 outColor;

const float kPi = 3.14159265359;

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

// Where on the material's maps this fragment is. dx/dy are only used (and
// only set) for box projection, which can switch axis inside a 2x2 quad on a
// smooth mesh: explicit gradients keep that from picking a tiny mip.
struct MapCoord {
    vec2 uv, dx, dy;
    bool box;
};

// Box projection, one texture sample per map: the face's dominant axis picks
// the plane. t = the direction u grows in, b = the direction v SHRINKS in
// (both in object axes); t, b and the outward axis are right-handed.
void boxAxes(out vec3 t, out vec3 b) {
    vec3 an = abs(vProjNormal);
    vec3 axis;
    if (an.y >= an.x && an.y >= an.z) {
        axis = vec3(0.0, sign(vProjNormal.y), 0.0);
        t = vec3(1.0, 0.0, 0.0);
    } else if (an.x >= an.z) {
        axis = vec3(sign(vProjNormal.x), 0.0, 0.0);
        t = vec3(0.0, 0.0, -axis.x);
    } else {
        axis = vec3(0.0, 0.0, sign(vProjNormal.z));
        t = vec3(axis.z, 0.0, 0.0);
    }
    b = cross(axis, t);
}

MapCoord mapCoord(GpuMaterial mat) {
    MapCoord c;
    c.box = (mat.flags.x & kMatBox) != 0u;
    if (c.box) {
        vec3 t, b;
        boxAxes(t, b);
        vec3 dpx = dFdx(vProjPos);
        vec3 dpy = dFdy(vProjPos);
        c.uv = vec2(dot(vProjPos, t), -dot(vProjPos, b)) * mat.uv.xy + mat.uv.zw;
        c.dx = vec2(dot(dpx, t), -dot(dpx, b)) * mat.uv.xy;
        c.dy = vec2(dot(dpy, t), -dot(dpy, b)) * mat.uv.xy;
    } else {
        c.uv = vUv * mat.uv.xy + mat.uv.zw;
        c.dx = vec2(0.0);
        c.dy = vec2(0.0);
    }
    return c;
}

vec4 tap(uint index, MapCoord c) {
    return c.box ? textureGrad(uTextures[index], c.uv, c.dx, c.dy)
                 : texture(uTextures[index], c.uv);
}

// The world normal the material's normal map gives. Maps are "OpenGL" / glTF
// style: green points toward DECREASING v, which is where b points here.
vec3 mappedNormal(GpuMaterial mat, MapCoord c, vec3 n) {
    vec3 t, b;
    if (c.box) {
        vec3 objT, objB;
        boxAxes(objT, objB);
        mat4 m = instances[vInstance].model; // object axes -> world
        t = normalize(m[0].xyz) * objT.x + normalize(m[1].xyz) * objT.y +
            normalize(m[2].xyz) * objT.z;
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

void main() {
    GpuMaterial mat = materials[vMaterial];
    MapCoord coord = mapCoord(mat);
    // _SRGB format: the sampler hands us LINEAR albedo, no manual pow(2.2).
    vec3 albedo = tap(mat.tex.x, coord).rgb * mat.baseColor.rgb * vTint.rgb;

    // Surface response: the instance's own factors, else the material's,
    // times the map (R occlusion, G roughness, B metallic).
    float roughness = vEmissive.a >= 0.0 ? vEmissive.a : mat.params.x;
    float metallic = vTint.a >= 0.0 ? vTint.a : mat.params.y;
    float occlusion = 1.0;
    if ((mat.flags.x & kMatOrmMap) != 0u) {
        vec3 orm = tap(mat.tex.z, coord).rgb;
        occlusion = mix(1.0, orm.r, mat.params.w);
        roughness *= orm.g;
        metallic *= orm.b;
    }

    // geoNormal is the surface's own; n adds the normal map.
    vec3 geoNormal = normalize(vWorldNormal);
    vec3 n = geoNormal;
    if ((mat.flags.x & kMatNormalMap) != 0u) {
        n = mappedNormal(mat, coord, geoNormal);
        // Specular anti-aliasing (Tokuyoshi-Kaplanyan): bumps smaller than a
        // pixel widen the highlight instead of sparkling.
        vec3 nx = dFdx(n);
        vec3 ny = dFdy(n);
        float kernel = min(0.5 * (dot(nx, nx) + dot(ny, ny)), 0.18);
        roughness = min(roughness, 1.0);
        roughness = sqrt(sqrt(min(roughness * roughness * roughness * roughness + kernel, 1.0)));
    }
    // The roughness floor keeps the GGX lobe finite.
    roughness = clamp(roughness, 0.045, 1.0);
    metallic = clamp(metallic, 0.0, 1.0);

    vec3 emissive = mat.emissive.rgb;
    if ((mat.flags.x & kMatEmissiveMap) != 0u) {
        emissive *= tap(mat.tex.w, coord).rgb;
    }
    emissive += vEmissive.rgb;

    vec3 toCamera = frame.cameraPos.xyz - vWorldPos;
    float viewDist = length(toCamera);
    vec3 v = toCamera / max(viewDist, 1e-5);

    // Metals tint their reflection with albedo; dielectrics reflect ~4% white.
    vec3 f0 = mix(vec3(0.04), albedo, metallic);

    // Key light: the only shadow caster. Faces turned away from it skip the
    // cascade lookups (9-18 compare taps) — they get nothing to shadow.
    vec3 color = shade(n, v, normalize(frame.lightDirection.xyz), albedo, f0, roughness,
                       metallic, frame.lightColor.rgb);
    if (color.r + color.g + color.b > 0.0) {
        // (The bias uses the real surface: a bumped normal would speckle.)
        color *= shadowFactor(vWorldPos, geoNormal, viewDist);
    }

    // Local lights: same BRDF, no shadows.
    int pointCount = min(int(frame.counts.x), kMaxPointLights);
    for (int i = 0; i < pointCount; ++i) {
        vec3 toLight = frame.pointPosRadius[i].xyz - vWorldPos;
        float dist = length(toLight);
        float radius = frame.pointPosRadius[i].w;
        if (dist >= radius) {
            continue;
        }
        vec3 radiance = frame.pointColor[i].rgb * pointAttenuation(dist, radius);
        color += shade(n, v, toLight / max(dist, 1e-5), albedo, f0, roughness, metallic,
                       radiance);
    }

    // Hemisphere ambient: sky tint from above, ground bounce from below.
    // Shadows kill direct light only, so this is what gives shadowed
    // interiors their form.
    vec3 ambient = mix(frame.ambientGround.rgb, frame.ambientSky.rgb, n.y * 0.5 + 0.5);
    color += ambient * albedo * occlusion;

    // Exponential distance fog, in linear HDR (before any tone mapping).
    float density = frame.fogColor.a;
    float transmittance = exp(-density * viewDist);
    color = mix(frame.fogColor.rgb, color, transmittance);

    // Emissive is added AFTER lighting, shadows and fog. It only fades at
    // half the fog rate: emitters are the game's colour language and must
    // read through haze, while still sinking into it at long range.
    color += emissive * exp(-0.5 * density * viewDist);

    outColor = vec4(color, 1.0);
}
