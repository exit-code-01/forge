// common/surface.glsl - where a material's maps lie on a fragment (ADR-038).
// Shared by mesh.frag and cutout.frag, so a hole in the depth-only passes is
// the hole the scene pass draws. Include common/draw.glsl first.

layout(location = 2) in vec2 vUv;
layout(location = 4) in vec3 vProjPos;    // projected maps: metres, object axes
layout(location = 5) in vec3 vProjNormal; // ...and the normal in those axes
layout(location = 9) flat in uint vMaterial; // top two bits: kInst*; the rest is the same for a whole draw

uint materialIndex() { return vMaterial & 0x3FFFFFFFu; }

// Every texture (ADR-038). Indices come from the draw's material, which is the
// same for all instances of one draw, so no nonuniform indexing is needed.
layout(set = 1, binding = 0) uniform sampler2D uTextures[1024]; // Renderer::kMaxTextures

// Where on the maps this fragment is. dx/dy, t and b are only set for
// projected maps. Those can switch plane inside a 2x2 quad on a smooth mesh:
// explicit gradients keep that from picking a tiny mip.
struct MapCoord {
    vec2 uv, dx, dy;
    vec3 t; // the direction u grows in (object axes)
    vec3 b; // the direction v SHRINKS in; t, b and the outward axis are right-handed
    bool projected;
    vec3 share;   // how much of each of the three patches below shows; (1, 0, 0) without kMatNoRepeat
    vec2 shift[3]; // where each patch reads the maps
};

vec2 patchShift(ivec2 corner) {
    uvec2 q = uvec2(corner) * uvec2(1597334677u, 3812015801u);
    uint n = (q.x ^ q.y) * 1597334677u;
    n ^= n >> 15;
    n *= 2246822519u;
    n ^= n >> 13;
    return vec2(n & 0xFFFFu, n >> 16) / 65536.0;
}

// Repeats show as a grid on big surfaces. This lays a grid of triangles over
// the plane, about one repeat wide; each corner reads the maps from a random
// place, and a fragment blends its three corners, sharply, so most fragments
// see one or two. (After Heitz and Neyret 2018 and Mikkelsen 2022, without their
// histogram step.) Only shifts, no turns: normal maps stay right as they are.
void shufflePatches(inout MapCoord c) {
    vec2 s = mat2(1.0, 0.0, -0.57735027, 1.15470054) * (c.uv * 1.15);
    ivec2 cell = ivec2(floor(s));
    vec2 f = fract(s);
    float third = 1.0 - f.x - f.y;
    ivec2 a, b, d;
    vec3 w;
    if (third > 0.0) {
        w = vec3(third, f.y, f.x);
        a = cell;
        b = cell + ivec2(0, 1);
        d = cell + ivec2(1, 0);
    } else {
        w = vec3(-third, 1.0 - f.y, 1.0 - f.x);
        a = cell + ivec2(1, 1);
        b = cell + ivec2(1, 0);
        d = cell + ivec2(0, 1);
    }
    w *= w;
    w *= w * w; // to the 6th
    w = max(w / (w.x + w.y + w.z) - 0.05, 0.0);
    c.share = w / (w.x + w.y + w.z);
    c.shift[0] = patchShift(a);
    c.shift[1] = patchShift(b);
    c.shift[2] = patchShift(d);
}

vec4 tap(uint index, MapCoord c) {
    if (!c.projected) {
        return texture(uTextures[index], c.uv);
    }
    if (c.share.x == 1.0) { // no shuffling, or the middle of the first patch
        return textureGrad(uTextures[index], c.uv + c.shift[0], c.dx, c.dy);
    }
    vec4 sum = vec4(0.0);
    for (int i = 0; i < 3; ++i) {
        if (c.share[i] > 0.0) {
            sum += c.share[i] * textureGrad(uTextures[index], c.uv + c.shift[i], c.dx, c.dy);
        }
    }
    return sum;
}

// The maps projected along object axis `axis` (0 = x, 1 = y, 2 = z) onto the
// side the surface faces. dpx, dpy: vProjPos' screen derivatives.
MapCoord projectAlong(GpuMaterial mat, int axis, vec3 dpx, vec3 dpy) {
    vec3 facing;
    MapCoord c;
    if (axis == 1) {
        facing = vec3(0.0, sign(vProjNormal.y), 0.0);
        c.t = vec3(1.0, 0.0, 0.0);
    } else if (axis == 0) {
        facing = vec3(sign(vProjNormal.x), 0.0, 0.0);
        c.t = vec3(0.0, 0.0, -facing.x);
    } else {
        facing = vec3(0.0, 0.0, sign(vProjNormal.z));
        c.t = vec3(facing.z, 0.0, 0.0);
    }
    c.b = cross(facing, c.t);
    c.uv = vec2(dot(vProjPos, c.t), -dot(vProjPos, c.b)) * mat.uv.xy + mat.uv.zw;
    c.dx = vec2(dot(dpx, c.t), -dot(dpx, c.b)) * mat.uv.xy;
    c.dy = vec2(dot(dpy, c.t), -dot(dpy, c.b)) * mat.uv.xy;
    c.projected = true;
    c.share = vec3(1.0, 0.0, 0.0);
    c.shift[0] = c.shift[1] = c.shift[2] = vec2(0.0);
    if ((mat.flags.x & kMatNoRepeat) != 0u) {
        shufflePatches(c);
    }
    return c;
}

// Materials with one set of coordinates: the mesh's UVs, or box projection
// (the plane of the dominant axis).
MapCoord mapCoord(GpuMaterial mat) {
    if ((mat.flags.x & kMatBox) != 0u) {
        vec3 a = abs(vProjNormal);
        int axis = (a.y >= a.x && a.y >= a.z) ? 1 : (a.x >= a.z ? 0 : 2);
        return projectAlong(mat, axis, dFdx(vProjPos), dFdy(vProjPos));
    }
    MapCoord c;
    c.uv = vUv * mat.uv.xy + mat.uv.zw;
    c.dx = c.dy = vec2(0.0);
    c.t = c.b = vec3(0.0);
    c.projected = false;
    c.share = vec3(1.0, 0.0, 0.0);
    c.shift[0] = c.shift[1] = c.shift[2] = vec2(0.0);
    return c;
}

// Triplanar: how much each plane shows. The 8th power keeps the blend narrow
// (a surface 34 degrees or less off an axis shows one plane only), and planes
// left with 0 are not sampled.
vec3 planeWeights() {
    vec3 w = abs(normalize(vProjNormal));
    w *= w;
    w *= w;
    w *= w;
    w = max(w / (w.x + w.y + w.z) - 0.04, 0.0);
    return w / (w.x + w.y + w.z);
}

// The base colour's alpha, for materials with a cutoff.
float surfaceAlpha(GpuMaterial mat) {
    if ((mat.flags.x & kMatTriplanar) != 0u) {
        vec3 w = planeWeights();
        vec3 dpx = dFdx(vProjPos);
        vec3 dpy = dFdy(vProjPos);
        float alpha = 0.0;
        for (int i = 0; i < 3; ++i) {
            if (w[i] > 0.0) {
                alpha += w[i] * tap(mat.tex.x, projectAlong(mat, i, dpx, dpy)).a;
            }
        }
        return alpha;
    }
    return tap(mat.tex.x, mapCoord(mat)).a;
}
