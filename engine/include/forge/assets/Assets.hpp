// engine/include/forge/assets/Assets.hpp
//
// The border crossing (ADR-016): outside live tool formats (OBJ, glTF, PNG),
// inside lives exactly what the engine wants — Vertex arrays and RGBA8
// texels. Importers produce plain CPU data; the Renderer consumes plain CPU
// data; neither ever sees the other's third-party types. That seam is also
// what makes hot reload cheap: reload the file, walk the same upload path.
//
// Assimp (OBJ), cgltf (glTF/GLB) and stb_image are IMPLEMENTATION DETAILS
// confined to src/assets/, one TU each. Paths are relative to the working
// directory until P10 adds a proper asset root; the sandbox and CI both run
// from the repo root.

#pragma once

#include "forge/anim/Skeleton.hpp"
#include "forge/renderer/Renderer.hpp" // forge::Vertex, forge::SkinVertex

#include <glm/vec3.hpp>
#include <glm/vec4.hpp>

#include <cstddef>
#include <cstdint>
#include <memory>
#include <optional>
#include <string>
#include <vector>

namespace forge::assets {

struct MeshData {
    std::vector<Vertex> vertices;
    std::vector<uint32_t> indices;
};

// Imports the FIRST mesh in an OBJ file (the P5 path; the torus hot-reload
// demo still uses it). Triangulated; smooth normals generated when missing;
// UVs flipped to image convention (v = 0 at the top, matching our textures).
// Throws std::runtime_error with the importer's reason on failure.
[[nodiscard]] MeshData loadMesh(const std::string& path);

struct ImageData {
    uint32_t width = 0;
    uint32_t height = 0;
    std::vector<uint8_t> rgba; // 8-bit RGBA, tightly packed, row 0 = top
    // An image not decoded yet (openImage, loadModel): the PNG or JPEG file
    // itself, with width and height read from its header and rgba empty.
    std::vector<uint8_t> file;
};

// PNG/JPEG via stb_image, always expanded to RGBA8. Throws on failure.
[[nodiscard]] ImageData loadImage(const std::string& path);
// Same, from an in-memory file (images embedded in a GLB). `name` is only
// used in log/error text. Throws on failure.
[[nodiscard]] ImageData loadImageFromMemory(const uint8_t* bytes, size_t size,
                                            const std::string& name);
// A grey picture with 16 bits a pixel (height maps). nullopt (logged) if it cannot be read.
struct Grey16 {
    uint32_t width = 0, height = 0;
    std::vector<uint16_t> values; // row 0 = top
};
[[nodiscard]] std::optional<Grey16> loadGrey16(const std::string& path);
// The same without decoding: size from the header, the file kept in `file`, so
// a texture already in the cache is never decoded (ADR-038). Throws if there is
// no PNG/JPEG header to read.
[[nodiscard]] ImageData openImage(const std::string& path);
[[nodiscard]] ImageData openImageFromMemory(const uint8_t* bytes, size_t size,
                                            const std::string& name);
// Fills rgba from `file` (and drops it); does nothing to a decoded image.
void decodeImage(ImageData& image, const std::string& name);
// The next mip level down (each side halved, at least 1): every texel is the
// average of the 2x2 above it, taken in linear light for Color, and made unit
// length again for Normal. For Cutout, colours count by their alpha, so the
// colour behind a leaf's holes does not bleed into it. An odd last row or
// column is dropped.
[[nodiscard]] ImageData halveImage(const ImageData& image, TextureKind kind);
// Averaging alpha thins leaves out: fewer texels of a smaller level pass the
// alpha test. The first gives the share of texels that do; the second scales
// an image's alpha until its share is `coverage` again.
[[nodiscard]] float alphaCoverage(const ImageData& image, float cutoff);
void restoreAlphaCoverage(ImageData& image, float cutoff, float coverage);

// ---- Whole-file model import (ADR-030) ------------------------------------

// Per-model corrections, applied at import (assets/models/import.ini in the
// sandbox). Packs are often authored in centimetres or Z-up: fix it once
// here instead of in every spawn call.
struct ImportOptions {
    float scale = 1.0f;            // uniform; 0.01 turns a centimetre pack into metres
    glm::vec3 rotationDeg{0.0f};   // applied after scale, X then Y then Z (e.g. -90 0 0: Z-up)
    std::vector<std::string> hide; // node names whose meshes are skipped (accessory slots)
    // Use the file's own roughness and metallic even when its materials have
    // no maps (see MaterialData::pbr). Off: they keep the engine's defaults.
    bool pbr = false;
};

struct MaterialData {
    std::string name;
    glm::vec4 baseColor{1.0f}; // linear rgba multiplier (glTF baseColorFactor / MTL Kd)
    int32_t image = -1;        // index into ModelData::images; -1 = untextured
    // false = the file had no material of its own (an OBJ without MTL, a
    // glTF primitive without one): the spawning entity's texture shows, as
    // single-mesh models always behaved.
    bool authored = true;
    // The rest of the glTF material (ADR-038); image indices as above.
    int32_t normalImage = -1; // green up
    int32_t ormImage = -1;    // R occlusion, G roughness, B metallic
    int32_t emissiveImage = -1;
    glm::vec3 emissive{0.0f}; // linear HDR radiance
    float roughness = 1.0f;   // factors on ormImage
    float metallic = 1.0f;
    float normalScale = 1.0f;
    float occlusionStrength = 0.0f; // 0 when the file has no occlusion map
    // true = use roughness/metallic above. Set for materials with a normal,
    // occlusion or metallic-roughness map, an alphaCutoff or an opacity, or by
    // ImportOptions::pbr. Most
    // packs export placeholder factors, so others keep the engine's defaults.
    bool pbr = false;
    // glTF alphaMode MASK: holes where the base colour's alpha (map times
    // baseColor.a) is below this. 0 = no holes.
    float alphaCutoff = 0.0f;
    // glTF alphaMode BLEND: baseColor.a, times the base colour map's alpha. 1 = opaque.
    float opacity = 1.0f;
    bool doubleSided = false;
};

struct SubmeshData {
    std::string name; // source node name (for logs)
    // Static part: node transform + import correction baked in. Skinned
    // part (skin non-empty): BIND-space vertices; the skeleton places them.
    MeshData mesh;
    std::vector<SkinVertex> skin; // empty = static; else one per vertex
    uint32_t material = 0;
};

struct ModelData {
    std::vector<SubmeshData> submeshes;
    std::vector<MaterialData> materials; // never empty when submeshes isn't
    std::vector<ImageData> images;
    // Parallel to images: the normalized file path an image came from, or ""
    // when it was embedded. Lets uploads share one GPU texture between the
    // many files of a pack that reference the same atlas (Kenney colormaps).
    std::vector<std::string> imageSources;
    glm::vec3 boundsMin{0.0f}; // after the import correction (metres, Y up);
    glm::vec3 boundsMax{0.0f}; // skinned models: the rest pose
    // Animated files (any skin or animation): every part is skinned against
    // this skeleton, and clips holds every animation in file order.
    std::shared_ptr<const anim::Skeleton> skeleton;
    std::vector<anim::SkeletalClip> clips;
};

// Every mesh in the file's node hierarchy, each with its material. .gltf /
// .glb go through cgltf (incl. skins + animation clips), everything else
// (OBJ + MTL) through Assimp. Same conventions as loadMesh: CCW front
// faces, v = 0 at the top. Throws on a
// file that cannot be read; an unreadable TEXTURE only logs and leaves that
// material untextured.
[[nodiscard]] ModelData loadModel(const std::string& path, const ImportOptions& options = {});

} // namespace forge::assets
