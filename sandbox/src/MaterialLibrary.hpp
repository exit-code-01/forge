// sandbox/src/MaterialLibrary.hpp
//
// assets/materials/materials.ini (ADR-038): the surfaces scripts and models
// name. One section per surface:
//
//   [concrete]             a name scripts already use as a texture
//   [model:rock_light]     a material name inside a model file
//   like = other section   start from a section ABOVE this one, then override
//   base / normal / orm / emissive_map = file in assets/textures/pbr
//                          (normal: green up; orm: R occlusion, G roughness, B metallic)
//   mapping = box|triplanar|uv
//                          box: projected in metres along the object's axes, for
//                          boxy things; triplanar: the same, blended where a
//                          smooth surface turns (rock, terrain; up to 3x the
//                          texture reads); uv: the mesh's own UVs
//   tile = 2.0             metres per repeat (box and triplanar)
//   tint = r g b           multiplies the base colour, linear
//   gain = 2.0             multiplies tint (undoes a dark albedo map)
//   keep_color = 1         [model:] only: also multiply by the model's own colour
//   roughness, metallic, normal_scale, occlusion = factors on the maps
//   emissive = r g b       linear HDR light; above 1 it blooms. Left out, a
//                          [model:] section keeps the glow the file gives it
//   alpha_cutoff = 0.5     holes where base's alpha (a PNG) is below this
//   opacity = 0.2          see-through: how much of the background the surface's
//                          matte part hides (times base's alpha); its highlights
//                          stay whole. Casts no shadow. 1 = opaque (default)
//   rim = 0.03             see-through boxes: metres of a more solid band along
//                          the edges, so that a clear pane can be seen
//   double_sided = 1       drawn from behind too. Left out, a [model:] section
//                          keeps the file's cutoff, opacity and sides
//   macro = 0..1           soft patches of light and dark over the base colour, to
//                          hide its repeats on terrain, cliffs and big walls
//                          (default 0 = none; the average brightness stays)
//   macro_tile = 17        metres from one such patch to the next, about
//   no_repeat = 1          projected maps: random patches of the maps, blended, so
//                          no grid shows (irregular textures only)
//   back_normals = keep|flip  double-sided only: light the back as the front, or
//                          turn it to the viewer. Default: keep with an
//                          alpha_cutoff (foliage), else flip
//
// Maps load when the first surface that is really used needs them: every
// plain section (a script may name it at any time), and those [model:]
// sections some loaded model asks for.
#pragma once

#include "forge/renderer/Renderer.hpp"

#include <glm/vec3.hpp>

#include <optional>
#include <string>
#include <unordered_map>

namespace forge::assets {
struct MaterialData;
}

namespace sandbox {

// A surface as an entity wears it: a texture, or a material that replaces it.
struct Surface {
    forge::TextureHandle texture = forge::Renderer::defaultTexture();
    forge::MaterialHandle material;
    forge::MaterialHandle materialOnUvs; // the same without projection
    bool named = false;                  // false: the name meant nothing
};

class MaterialLibrary {
public:
    // halfResolution: load every map one mip level down (small GPUs).
    MaterialLibrary(forge::Renderer& renderer, std::string mapFolder, bool halfResolution);

    // Reads the file and builds every plain section's material. No file: no
    // sections, and everything draws as it did without materials.
    void load(const std::string& path);

    // Fills in surface's materials if `name` is a section.
    void apply(const std::string& name, Surface& surface) const;

    // The [model:NAME] section for a model file's material, if there is one.
    [[nodiscard]] std::optional<forge::MaterialDesc>
    forModel(const forge::assets::MaterialData& material);

private:
    struct Section {
        std::string base, normal, orm, emissiveMap;
        forge::MaterialDesc::Mapping mapping = forge::MaterialDesc::Mapping::Uv;
        forge::MaterialDesc::BackNormal backNormal = forge::MaterialDesc::BackNormal::Auto;
        bool keepColor = false;
        float tile = 1.0f;
        float gain = 1.0f;
        float normalScale = 1.0f;
        float macro = 0.0f;
        float macroTile = 17.0f;
        bool noRepeat = false;
    float sheet = 0.0f; // a film of sheet x sheet pictures
        float rim = 0.0f;
        float sway = 0.0f;
        glm::vec3 tint{1.0f};
        std::optional<glm::vec3> emissive;
        std::optional<float> roughness, metallic, occlusion, alphaCutoff, opacity;
        std::optional<bool> doubleSided;
    };
    void set(Section& section, const std::string& where, const std::string& key,
             const std::string& value);
    [[nodiscard]] forge::TextureHandle map(const std::string& file, forge::TextureKind kind,
                                           forge::TextureHandle fallback, float alphaCutoff = 0.0f);
    // file: the model's own material, for what the section leaves out.
    [[nodiscard]] forge::MaterialDesc describe(const Section& section,
                                               const forge::assets::MaterialData* file = nullptr);

    forge::Renderer& m_renderer;
    std::string m_folder;
    bool m_half;
    std::unordered_map<std::string, Section> m_sections;
    std::unordered_map<std::string, Surface> m_named;
    std::unordered_map<std::string, forge::TextureHandle> m_maps; // by kind and file
};

} // namespace sandbox
