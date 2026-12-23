#version 450
#extension GL_GOOGLE_include_directive : require
// Cook-Torrance PBR: one shadowed directional key light (3 shadow cascades,
// ADR-033) + up to 16 unshadowed point lights + hemisphere ambient +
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

// Set in the pipeline of materials with an alpha cutoff only: a shader that
// may discard loses the early depth test.
layout(constant_id = 0) const bool kAlphaTest = false;

layout(location = 0) in vec3 vWorldPos;
layout(location = 1) in vec3 vWorldNormal;
layout(location = 3) in vec4 vWorldTangent;
layout(location = 6) flat in uint vInstance;
layout(location = 7) flat in vec4 vEmissive; // rgb: HDR radiance, a: roughness (< 0 = material's)
layout(location = 8) flat in vec4 vTint;     // rgb: albedo multiplier, a: metallic (same)

// One layer per cascade. Comparison sampler: each tap returns 1 (lit) or 0
// (occluded), and LINEAR filtering gives hardware 2x2 PCF per tap for free.
layout(set = 0, binding = 1) uniform sampler2DArrayShadow uShadowMap;
// Ambient occlusion of the pixel (R5): 1 = open. Plain white while it is off.
layout(set = 0, binding = 6) uniform sampler2D uAo;

layout(location = 0) out vec4 outColor; // a: see the end of main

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

// The world normal the material's normal map gives. Maps are "OpenGL" / glTF
// style: green points toward DECREASING v, which is where b points here.
vec3 mappedNormal(GpuMaterial mat, MapCoord c, vec3 n) {
    vec3 t, b;
    if (c.projected) {
        mat4 m = instances[vInstance].model; // object axes -> world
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

void main() {
    GpuMaterial mat = materials[materialIndex()];
    vec3 geoNormal = normalize(vWorldNormal); // the surface's own; n adds the normal map
    Texels texels = Texels(vec4(0.0), vec3(0.0), vec3(0.0), vec3(0.0));
    if ((mat.flags.x & kMatTriplanar) != 0u) {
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
        readMaps(mat, mapCoord(mat), geoNormal, 1.0, texels);
    }
    vec3 albedo = texels.base.rgb * mat.baseColor.rgb * vTint.rgb;
    if ((mat.flags.x & kMatMacro) != 0u) {
        albedo *= macroShade(mat);
    }

    // Surface response: the instance's own factors, else the material's,
    // times the map (R occlusion, G roughness, B metallic).
    float roughness = vEmissive.a >= 0.0 ? vEmissive.a : mat.params.x;
    float metallic = vTint.a >= 0.0 ? vTint.a : mat.params.y;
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
    // interiors their form. Only here does ambient occlusion count: the
    // material's own (cracks in its map) or the scene's, whichever is darker.
    float open = 1.0;
    if ((vMaterial >> 30 & kInstNoAo) == 0u) {
        open = textureLod(uAo, gl_FragCoord.xy * frame.screen.xy, 0.0).r;
    }
    if (frame.screen.z > 0.5) { // debug view
        outColor = vec4(vec3(open), 1.0);
        return;
    }
    float share = ambientShare(vWorldPos);
    color += share * ambientLight(n, geoNormal, v, albedo, f0, roughness, metallic,
                                  min(occlusion, open));

    // Exponential distance fog, in linear HDR (before any tone mapping).
    float density = frame.fogColor.a;
    float transmittance = exp(-density * viewDist);
    color = mix(frame.fogColor.rgb * share, color, transmittance); // haze indoors is unlit too

    // Emissive is added AFTER lighting, shadows and fog. It only fades at
    // half the fog rate: emitters are the game's colour language and must
    // read through haze, while still sinking into it at long range.
    color += emissive * exp(-0.5 * density * viewDist);

    // Alpha: how far the last frames may smooth this pixel (taa.comp).
    outColor = vec4(color, (vMaterial >> 30 & kInstFleeting) == 0u ? 1.0 : 0.0);
}
