// engine/include/forge/renderer/Model.hpp
//
// The engine's "model" (ADR-030): what a file in assets/models becomes on
// the GPU — a list of parts, each a mesh with its own material (texture +
// base-colour tint). The host spawns a model exactly like it used to spawn
// a single mesh; appendModelDraws() turns one entity into one DrawItem per
// part, all under the entity's transform.
//
// THE OVERRIDE RULE (one place, here):
//   * Entity tint MULTIPLIES every part's own tint; entity emissive is ADDED
//     to every part.
//   * A part with no material of its own (an OBJ without MTL — every legacy
//     VAULT asset — or a material-less glTF primitive) shows the ENTITY's
//     texture, exactly as single-mesh models always did.
//   * A part with an authored material shows its own texture (white when the
//     material is untextured) times its base colour — UNLESS the entity was
//     given a named texture (spawn's texture argument resolved, or
//     forge.scene.setTexture). A named texture is an explicit override: every
//     part then shows that texture as authored (part base colours dropped),
//     which keeps the colour-language swaps working on imported models.
//     Spawn with texture "" to keep a model's own materials.
//   * STATE PARTS (ADR-038): when any part's material name ends in ".state",
//     the named texture or material and the entity's emissive apply to those
//     parts ONLY (a door's coloured panel, not its steel frame), and a named
//     material uses the mesh's own UVs there, never box projection.
//   * A named or per-part material (ModelLook::material, ModelPart::material)
//     takes the place of the texture in all of the above.

#pragma once

#include "forge/anim/Skeleton.hpp"
#include "forge/renderer/Renderer.hpp"

#include <glm/mat4x4.hpp>
#include <glm/vec3.hpp>

#include <functional>
#include <memory>
#include <optional>
#include <string>
#include <unordered_map>
#include <vector>

namespace forge {

namespace assets {
struct MaterialData;
struct ModelData;
} // namespace assets

struct ModelPart {
    MeshHandle mesh;
    TextureHandle texture; // the material's own (Renderer::whiteTexture() if untextured)
    glm::vec3 tint{1.0f};  // material base colour, linear
    bool authored = false; // false: the entity's texture shows (see the rule above)
    bool skinned = false;  // mesh carries a skin stream (animated models)
    // Set when the part is more than a texture times a colour (maps, glow, or
    // a surface the host resolved by name); `tint` is then already in it.
    MaterialHandle material{};
    bool state = false; // the material's name ends in ".state": see the rule
};

struct Model {
    std::string name;
    std::vector<ModelPart> parts;
    bool hasState = false;      // any part is a state part
    glm::vec3 boundsMin{-0.5f}; // model space, after the import correction
    glm::vec3 boundsMax{0.5f};
    // Animated models: shared by every entity that spawns this model; each
    // entity owns an anim::Animator over them. Null/empty for static models.
    std::shared_ptr<const anim::Skeleton> skeleton;
    std::shared_ptr<const std::vector<anim::SkeletalClip>> clips;
    // CPU copy for mesh colliders (ADR-032): every STATIC part's triangles,
    // merged, in model space with the import correction baked in — exactly
    // the geometry the parts draw. Empty for skinned parts and the cube.
    std::vector<glm::vec3> collisionVertices;
    std::vector<uint32_t> collisionIndices;
};

// Per-entity look layered over a model (the host's MeshRendererC carries it).
struct ModelLook {
    TextureHandle texture;        // entity texture (checker when none was named)
    bool textureOverride = false; // a NAMED texture was given — see the rule
    glm::vec3 emissive{0.0f};
    glm::vec3 tint{1.0f};
    float roughness = DrawItem::kInherit; // ADR-033: whole entity, every part
    float metallic = DrawItem::kInherit;
    // The named surface (ADR-038), wins over `texture` when valid. stateMaterial
    // is the same surface on the mesh's own UVs, for state parts.
    MaterialHandle material{};
    MaterialHandle stateMaterial{};
    glm::vec3 anchor{0.0f};    // DrawItem::anchor
    glm::vec3 highlight{0.0f}; // glow added to every part, state parts or not
    bool viewModel = false;    // DrawItem::viewModel
    bool castsShadow = true;   // DrawItem::castsShadow
    bool shadowOnly = false;   // DrawItem::shadowOnly
    float span = 0.0f;         // DrawItem::span
    // For DrawItem::moved: the entity's matrix in the last frame, if it moved.
    // Only read during the call.
    const glm::mat4* previousWorld = nullptr;
    uint32_t previousJointOffset = DrawItem::kNoJoints;
};

// File-backed images already on the GPU, by normalized path and kind: pass the
// same cache to every uploadModel so a pack's shared atlas uploads once.
using TextureCache = std::unordered_map<std::string, TextureHandle>;

// Lets the host replace a file's material by name (ADR-038): return the
// surface to draw it with, or nullopt to keep what the file says.
using MaterialResolver =
    std::function<std::optional<MaterialDesc>(const assets::MaterialData& material)>;

// Uploads every part's mesh and every image (once per model; images shared
// between materials upload once, and once per `cache` if one is given).
// Load-time API, like addMesh.
[[nodiscard]] Model uploadModel(Renderer& renderer, const assets::ModelData& data, std::string name,
                                TextureCache* cache = nullptr,
                                const MaterialResolver& resolver = {});

// One mesh as a one-part, material-less model (the built-in cube, sparks).
[[nodiscard]] Model singleMeshModel(MeshHandle mesh, std::string name);

// Appends one DrawItem per part under `world`, applying the override rule.
// jointOffset: where this entity's palette starts in the frame's joint
// array (skinned parts only; kNoJoints draws the bind pose).
void appendModelDraws(std::vector<DrawItem>& out, const Model& model, const glm::mat4& world,
                      const ModelLook& look, uint32_t jointOffset = DrawItem::kNoJoints);

} // namespace forge
