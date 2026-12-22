#version 450
#extension GL_GOOGLE_include_directive : require
// Depth-only passes of materials with an alpha cutoff (ADR-038): leaves holes
// where the base colour's alpha is below it. Opaque materials draw these
// passes without a fragment shader.
#include "common/draw.glsl"
#include "common/surface.glsl"

void main() {
    GpuMaterial mat = materials[materialIndex()];
    if (surfaceAlpha(mat) < mat.baseColor.a) {
        discard;
    }
}
