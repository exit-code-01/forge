// engine/src/renderer/Model.cpp — CPU model data -> GPU parts (ADR-030).
// Uses only the Renderer's PUBLIC API: no Vulkan here.
#include "forge/renderer/Model.hpp"

#include "forge/assets/Assets.hpp"
#include "forge/core/Log.hpp"

#include <algorithm>
#include <utility>

namespace forge {

namespace {

// The surface of a file's material when it needs more than a texture and a
// colour; nullopt for the plain ones, which keep drawing as they always did.
std::optional<MaterialDesc>
fileMaterial(const assets::MaterialData& material,
             const std::function<TextureHandle(int32_t, TextureKind, float)>& texture) {
    if (!material.pbr && !material.doubleSided && material.emissive == glm::vec3(0.0f)) {
        return std::nullopt;
    }
    MaterialDesc desc;
    if (material.alphaCutoff > 0.0f) { // the factor's alpha moves into the cutoff
        desc.alphaCutoff = material.alphaCutoff / std::max(material.baseColor.a, 0.01f);
    }
    desc.opacity = material.opacity;
    desc.doubleSided = material.doubleSided;
    const auto map = [&](TextureHandle& slot, int32_t image, TextureKind kind) {
        if (image >= 0) {
            slot = texture(image, kind, desc.alphaCutoff);
        }
    };
    map(desc.baseColor, material.image,
        desc.alphaCutoff > 0.0f ? TextureKind::Cutout : TextureKind::Color);
    map(desc.normal, material.normalImage, TextureKind::Normal);
    map(desc.orm, material.ormImage, TextureKind::Data);
    map(desc.emissive, material.emissiveImage, TextureKind::Color);
    desc.baseColorFactor = glm::vec3(material.baseColor);
    desc.emissiveFactor = material.emissive;
    desc.normalScale = material.normalScale;
    desc.occlusionStrength = material.occlusionStrength;
    if (material.pbr) { // else the engine's defaults stay
        desc.roughness = material.roughness;
        desc.metallic = material.metallic;
    }
    return desc;
}

} // namespace

Model uploadModel(Renderer& renderer, const assets::ModelData& data, std::string name,
                  TextureCache* cache, const MaterialResolver& resolver) {
    Model model;
    model.name = std::move(name);
    model.boundsMin = data.boundsMin;
    model.boundsMax = data.boundsMax;
    model.skeleton = data.skeleton;
    if (data.skeleton) {
        model.clips = std::make_shared<const std::vector<anim::SkeletalClip>>(data.clips);
    }

    // Images upload on first use, once per kind: one used both as colour and
    // as data needs two GPU formats, and a cut-out's mips depend on its cutoff.
    std::unordered_map<std::string, TextureHandle> uploaded;
    const auto textureFor = [&](int32_t image, TextureKind kind, float alphaCutoff) {
        const auto index = static_cast<size_t>(image);
        const std::string suffix = kind == TextureKind::Color  ? ""
                                   : kind == TextureKind::Data ? "|data"
                                   : kind == TextureKind::Normal
                                       ? "|normal"
                                       : "|cut" + std::to_string(alphaCutoff);
        const std::string local = std::to_string(image) + suffix;
        if (const auto it = uploaded.find(local); it != uploaded.end()) {
            return it->second;
        }
        const std::string source = index < data.imageSources.size() ? data.imageSources[index] : "";
        if (cache != nullptr && !source.empty()) {
            if (const auto it = cache->find(source + suffix); it != cache->end()) {
                return it->second;
            }
        }
        const TextureHandle texture = renderer.addImageTexture(
            data.images.at(index), source.empty() ? model.name : source, kind, alphaCutoff);
        // Never cache the white fallback: a later, emptier table may fit it.
        if (cache != nullptr && !source.empty() &&
            texture.value != Renderer::whiteTexture().value) {
            cache->emplace(source + suffix, texture);
        }
        uploaded.emplace(local, texture);
        return texture;
    };

    // What each file material becomes, before any part uses it.
    struct Surface {
        TextureHandle texture = Renderer::whiteTexture();
        MaterialHandle material;
        glm::vec3 tint{1.0f};
        bool state = false;
    };
    const bool skinnedModel =
        std::any_of(data.submeshes.begin(), data.submeshes.end(),
                    [](const assets::SubmeshData& s) { return !s.skin.empty(); });
    std::vector<Surface> surfaces;
    for (const assets::MaterialData& material : data.materials) {
        Surface& surface = surfaces.emplace_back();
        surface.state = material.name.ends_with(".state");
        std::optional<MaterialDesc> desc;
        if (resolver && material.authored) {
            desc = resolver(material);
        }
        if (desc && skinnedModel && desc->mapping != MaterialDesc::Mapping::Uv) {
            FORGE_WARN("model '{}': material '{}' is projected, which slides on an animated "
                       "mesh; using its UVs",
                       model.name, material.name);
            desc->mapping = MaterialDesc::Mapping::Uv;
            desc->uvScale = glm::vec2(1.0f);
        }
        if (desc && skinnedModel) {
            desc->macro = 0.0f; // it lies in object space, which an animated mesh leaves
        }
        if (!desc) {
            desc = fileMaterial(material, textureFor);
        }
        if (desc) {
            surface.material = renderer.addMaterial(*desc);
        }
        if (!surface.material.valid()) { // plain, or the material table is full
            surface.tint = glm::vec3(material.baseColor);
            if (material.image >= 0) {
                surface.texture = textureFor(material.image, TextureKind::Color, 0.0f);
            }
        }
    }
    for (const assets::SubmeshData& submesh : data.submeshes) {
        const Surface& surface = surfaces.at(submesh.material);
        ModelPart part;
        part.skinned = !submesh.skin.empty();
        part.mesh = part.skinned ? renderer.addSkinnedMesh(submesh.mesh.vertices,
                                                           submesh.mesh.indices, submesh.skin)
                                 : renderer.addMesh(submesh.mesh.vertices, submesh.mesh.indices);
        part.authored = data.materials.at(submesh.material).authored;
        part.tint = surface.tint;
        part.texture = surface.texture;
        part.material = surface.material;
        part.state = surface.state;
        model.hasState = model.hasState || part.state;
        model.parts.push_back(part);
        if (!part.skinned) { // retained for mesh colliders (ADR-032)
            const auto base = static_cast<uint32_t>(model.collisionVertices.size());
            for (const Vertex& v : submesh.mesh.vertices) {
                model.collisionVertices.push_back(v.position);
            }
            for (const uint32_t index : submesh.mesh.indices) {
                model.collisionIndices.push_back(base + index);
            }
        }
    }
    return model;
}

Model singleMeshModel(MeshHandle mesh, std::string name) {
    Model model;
    model.name = std::move(name);
    ModelPart part;
    part.mesh = mesh;
    part.texture = Renderer::defaultTexture();
    model.parts.push_back(part);
    return model;
}

void appendModelDraws(std::vector<DrawItem>& out, const Model& model, const glm::mat4& world,
                      const ModelLook& look, uint32_t jointOffset) {
    for (const ModelPart& part : model.parts) {
        DrawItem item;
        item.mesh = part.mesh;
        item.model = world;
        // On a model with state parts, the entity's look reaches only those.
        const bool takesLook = !model.hasState || part.state;
        item.emissive = look.highlight + (takesLook ? look.emissive : glm::vec3(0.0f));
        item.roughness = look.roughness;
        item.metallic = look.metallic;
        item.anchor = look.anchor;
        item.viewModel = look.viewModel;
        item.castsShadow = look.castsShadow;
        item.shadowOnly = look.shadowOnly;
        item.span = look.span;
        if (look.previousWorld != nullptr) {
            item.moved = true;
            item.previousModel = *look.previousWorld;
        }
        item.previousJointOffset = part.skinned ? look.previousJointOffset : DrawItem::kNoJoints;
        item.jointOffset = part.skinned ? jointOffset : DrawItem::kNoJoints;
        if (part.authored && !(look.textureOverride && takesLook)) {
            item.texture = part.texture;
            item.material = part.material;
            item.tint = part.tint * look.tint;
        } else {
            item.texture = look.texture;
            item.material = part.state ? look.stateMaterial : look.material;
            item.tint = look.tint;
        }
        out.push_back(item);
    }
}

} // namespace forge
