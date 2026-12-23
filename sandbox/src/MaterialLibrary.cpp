// sandbox/src/MaterialLibrary.cpp
#include "MaterialLibrary.hpp"

#include "forge/assets/Assets.hpp"
#include "forge/core/Log.hpp"

#include <algorithm>
#include <exception>
#include <fstream>
#include <sstream>
#include <utility>
#include <vector>

namespace sandbox {

namespace {

constexpr const char* kModelPrefix = "model:";

std::string trimmed(const std::string& text) {
    const auto first = text.find_first_not_of(" \t\r");
    const auto last = text.find_last_not_of(" \t\r");
    return first == std::string::npos ? std::string() : text.substr(first, last - first + 1);
}

} // namespace

MaterialLibrary::MaterialLibrary(forge::Renderer& renderer, std::string mapFolder,
                                 bool halfResolution)
    : m_renderer(renderer), m_folder(std::move(mapFolder)), m_half(halfResolution) {}

void MaterialLibrary::load(const std::string& path) {
    std::ifstream file(path);
    if (!file) {
        FORGE_INFO("materials: no {}, plain textures only", path);
        return;
    }
    std::vector<std::string> plain; // in file order
    std::string line;
    std::string name;
    while (std::getline(file, line)) {
        line = trimmed(line.substr(0, line.find('#')));
        if (line.empty()) {
            continue;
        }
        if (line.front() == '[' && line.back() == ']') {
            name = trimmed(line.substr(1, line.size() - 2));
            if (m_sections.contains(name)) {
                FORGE_WARN("{}: [{}] appears twice; the later one counts", path, name);
            } else if (!name.starts_with(kModelPrefix)) {
                plain.push_back(name);
            }
            m_sections[name] = Section{};
            continue;
        }
        const auto eq = line.find('=');
        if (name.empty() || eq == std::string::npos) {
            FORGE_WARN("{}: ignoring line '{}'", path, line);
            continue;
        }
        const std::string key = trimmed(line.substr(0, eq));
        const std::string value = trimmed(line.substr(eq + 1));
        if (key == "like") {
            if (const auto it = m_sections.find(value); it != m_sections.end() && value != name) {
                const Section copy = it->second;
                m_sections[name] = copy;
            } else {
                FORGE_WARN("{}: [{}] like = {}: no such section above it", path, name, value);
            }
        } else {
            set(m_sections[name], path + ": [" + name + "]", key, value);
        }
    }
    for (const std::string& each : plain) {
        const Section& section = m_sections[each];
        forge::MaterialDesc desc = describe(section);
        Surface& surface = m_named[each];
        surface.material = m_renderer.addMaterial(desc);
        surface.materialOnUvs = surface.material;
        if (section.mapping != forge::MaterialDesc::Mapping::Uv) {
            desc.mapping = forge::MaterialDesc::Mapping::Uv;
            desc.uvScale = glm::vec2(1.0f);
            surface.materialOnUvs = m_renderer.addMaterial(desc);
        }
    }
    FORGE_INFO("materials: {} sections in {}", m_sections.size(), path);
}

void MaterialLibrary::set(Section& section, const std::string& where, const std::string& key,
                          const std::string& value) {
    std::istringstream in(value);
    float number = 0.0f;
    glm::vec3 color{0.0f};
    const auto readNumber = [&](auto& target) {
        if (in >> number) {
            target = number;
        } else {
            FORGE_WARN("{} {} = '{}' is not a number", where, key, value);
        }
    };
    const auto readColor = [&](auto& target) {
        if (in >> color.r >> color.g >> color.b) {
            target = color;
        } else {
            FORGE_WARN("{} {} = '{}' is not three numbers", where, key, value);
        }
    };
    if (key == "base") {
        section.base = value;
    } else if (key == "normal") {
        section.normal = value;
    } else if (key == "orm") {
        section.orm = value;
    } else if (key == "emissive_map") {
        section.emissiveMap = value;
    } else if (key == "mapping" && (value == "box" || value == "uv" || value == "triplanar")) {
        using Mapping = forge::MaterialDesc::Mapping;
        section.mapping = value == "box"         ? Mapping::Box
                          : value == "triplanar" ? Mapping::Triplanar
                                                 : Mapping::Uv;
    } else if (key == "tile") {
        readNumber(section.tile);
    } else if (key == "tint") {
        readColor(section.tint);
    } else if (key == "gain") {
        readNumber(section.gain);
    } else if (key == "keep_color") {
        section.keepColor = value == "1";
    } else if (key == "roughness") {
        readNumber(section.roughness);
    } else if (key == "metallic") {
        readNumber(section.metallic);
    } else if (key == "occlusion") {
        readNumber(section.occlusion);
    } else if (key == "normal_scale") {
        readNumber(section.normalScale);
    } else if (key == "macro") {
        readNumber(section.macro);
    } else if (key == "no_repeat") {
        section.noRepeat = value == "1";
    } else if (key == "sheet") {
        readNumber(section.sheet);
    } else if (key == "macro_tile") {
        readNumber(section.macroTile);
    } else if (key == "emissive") {
        readColor(section.emissive);
    } else if (key == "alpha_cutoff") {
        readNumber(section.alphaCutoff);
    } else if (key == "opacity") {
        readNumber(section.opacity);
    } else if (key == "sway") {
        readNumber(section.sway);
    } else if (key == "rim") {
        readNumber(section.rim);
    } else if (key == "double_sided") {
        section.doubleSided = value == "1";
    } else if (key == "back_normals" && (value == "flip" || value == "keep")) {
        using Back = forge::MaterialDesc::BackNormal;
        section.backNormal = value == "flip" ? Back::Flip : Back::Keep;
    } else {
        FORGE_WARN("{} does not understand '{} = {}'", where, key, value);
    }
}

forge::TextureHandle MaterialLibrary::map(const std::string& file, forge::TextureKind kind,
                                          forge::TextureHandle fallback, float alphaCutoff) {
    if (file.empty()) {
        return fallback;
    }
    const bool cutout = kind == forge::TextureKind::Cutout;
    const std::string key = std::to_string(static_cast<int>(kind)) +
                            (cutout ? std::to_string(alphaCutoff) + "|" : "") + file;
    if (const auto it = m_maps.find(key); it != m_maps.end()) {
        return it->second;
    }
    forge::TextureHandle texture = fallback;
    try {
        const std::string path = m_folder + "/" + file;
        texture = m_renderer.addImageTexture(forge::assets::openImage(path), path, kind,
                                             alphaCutoff, m_half);
    } catch (const std::exception& e) {
        FORGE_WARN("materials: map skipped: {}", e.what());
    }
    m_maps.emplace(key, texture);
    return texture;
}

forge::MaterialDesc MaterialLibrary::describe(const Section& section,
                                              const forge::assets::MaterialData* file) {
    using forge::TextureKind;
    const bool hasOrm = !section.orm.empty();
    forge::MaterialDesc desc;
    desc.alphaCutoff = section.alphaCutoff.value_or(file != nullptr ? file->alphaCutoff : 0.0f);
    desc.doubleSided = section.doubleSided.value_or(file != nullptr && file->doubleSided);
    desc.backNormal = section.backNormal;
    desc.opacity = section.opacity.value_or(file != nullptr ? file->opacity : 1.0f);
    desc.rim = section.rim;
    desc.sway = section.sway;
    desc.baseColor =
        map(section.base, desc.alphaCutoff > 0.0f ? TextureKind::Cutout : TextureKind::Color,
            desc.baseColor, desc.alphaCutoff);
    desc.normal = map(section.normal, TextureKind::Normal, desc.normal);
    desc.orm = map(section.orm, TextureKind::Data, desc.orm);
    desc.emissive = map(section.emissiveMap, TextureKind::Color, desc.emissive);
    desc.baseColorFactor = section.tint * section.gain;
    desc.emissiveFactor = section.emissive.value_or(glm::vec3(0.0f));
    // With a map, the factors default to "the map as it is".
    desc.roughness = section.roughness.value_or(hasOrm ? 1.0f : desc.roughness);
    desc.metallic = section.metallic.value_or(hasOrm ? 1.0f : desc.metallic);
    desc.occlusionStrength = section.occlusion.value_or(hasOrm ? 1.0f : 0.0f);
    desc.normalScale = section.normalScale;
    desc.macro = section.macro;
    desc.macroTile = section.macroTile;
    desc.noRepeat = section.noRepeat;
    desc.sheet = static_cast<uint32_t>(std::max(section.sheet, 0.0f));
    desc.mapping = section.mapping;
    if (section.mapping != forge::MaterialDesc::Mapping::Uv) {
        desc.uvScale = glm::vec2(1.0f / std::max(section.tile, 0.01f));
    }
    return desc;
}

void MaterialLibrary::apply(const std::string& name, Surface& surface) const {
    if (const auto it = m_named.find(name); it != m_named.end()) {
        surface.material = it->second.material;
        surface.materialOnUvs = it->second.materialOnUvs;
        surface.named = true;
    }
}

std::optional<forge::MaterialDesc>
MaterialLibrary::forModel(const forge::assets::MaterialData& material) {
    const auto it = m_sections.find(kModelPrefix + material.name);
    if (it == m_sections.end()) {
        return std::nullopt;
    }
    forge::MaterialDesc desc = describe(it->second, &material);
    if (it->second.keepColor) {
        desc.baseColorFactor *= glm::vec3(material.baseColor);
    }
    if (!it->second.emissive) {
        desc.emissiveFactor = material.emissive;
    }
    return desc;
}

} // namespace sandbox
