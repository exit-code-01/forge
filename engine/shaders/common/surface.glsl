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
};

vec4 tap(uint index, MapCoord c) {
    return c.projected ? textureGrad(uTextures[index], c.uv, c.dx, c.dy)
                       : texture(uTextures[index], c.uv);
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
