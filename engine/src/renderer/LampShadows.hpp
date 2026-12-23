// engine/src/renderer/LampShadows.hpp  (PRIVATE — never leaves src/)
//
// Shadows of the point lights (ADR-038, R10). Each light that has them owns six
// square tiles of one depth image, a 90-degree view along each axis. A tile is
// drawn again only when something that shows in it has changed, and only a few
// are drawn in any frame.
//
// This class decides which lights have shadows, which tiles are out of date and
// what goes into each; the renderer draws them. How a tile's texels lie in the
// world is repeated in mesh.frag's lampLight.
#pragma once

#include "VulkanCommon.hpp"
#include "VulkanDevice.hpp"
#include "forge/renderer/Renderer.hpp"

#include <glm/mat4x4.hpp>
#include <glm/vec3.hpp>

#include <array>
#include <cstdint>
#include <span>
#include <vector>

namespace forge {

class LampShadows {
public:
    static constexpr uint32_t kFaces = 6;
    static constexpr uint32_t kTile = 384;   // side of a tile in texels, as in common/frame.glsl
    static constexpr uint32_t kBorder = 4;   // texels a tile shows beyond its 90 degrees (same)
    static constexpr float kNear = 0.35f; // metres (same): clears the lamp's own housing
    static constexpr uint32_t kMaxTiles = 6; // drawn per frame, and
    static constexpr uint32_t kMaxTilesAfterCut = 12; // ...just after the camera jumped

    explicit LampShadows(const VulkanDevice& device);
    ~LampShadows();
    LampShadows(const LampShadows&) = delete;
    LampShadows& operator=(const LampShadows&) = delete;
    LampShadows(LampShadows&&) = delete;
    LampShadows& operator=(LampShadows&&) = delete;

    // How many lights can have shadows; 0 frees the image. The GPU must be idle.
    void resize(uint32_t lights);
    [[nodiscard]] uint32_t capacity() const { return static_cast<uint32_t>(m_slots.size()); }
    [[nodiscard]] VkImage image() const { return m_image; }
    [[nodiscard]] VkImageView view() const { return m_view; }
    [[nodiscard]] VkFormat format() const { return m_format; }
    [[nodiscard]] VkExtent2D extent() const { return {kFaces * kTile, capacity() * kTile}; }

    // First, once per frame: gives the shadows to the lights that matter most around
    // `eye`. `cut`: the camera jumped. `seconds`: since the last frame.
    void choose(std::span<const PointLight> lights, glm::vec3 eye, bool cut, float seconds);
    // What mesh.frag needs to know of light i: 0 = no shadows, else its row in the
    // image plus one, plus 0 (whole) to 0.99 (barely there) for how faint they are.
    [[nodiscard]] float code(size_t light) const { return m_codes[light]; }

    // Something that throws shadows: its bounding sphere, a number that changes
    // whenever its shadow would, and what the renderer sorts and draws it by.
    struct Caster {
        float x, y, z, radius;
        uint64_t look;
        uint64_t key;
    };
    // Caster::look of this mesh there. material: 0 unless it cuts holes.
    [[nodiscard]] static uint64_t look(const glm::mat4& model, uint32_t mesh, uint32_t material);
    // Could a sphere cast a shadow in any light's image?
    [[nodiscard]] bool reaches(float x, float y, float z, float radius) const {
        return x + radius > m_lo.x && x - radius < m_hi.x && y + radius > m_lo.y &&
               y - radius < m_hi.y && z + radius > m_lo.z && z - radius < m_hi.z;
    }
    struct Tile {
        VkRect2D area{};
        glm::mat4 viewProj{1.0f};
        std::vector<uint64_t> keys; // the casters in it, sorted
    };
    // Second: the tiles to draw in this frame. planes: the camera's frustum.
    [[nodiscard]] std::span<const Tile> plan(std::span<const Caster> casters,
                                             std::span<const glm::vec4> planes);
    // The image's contents are undefined until the first tiles were drawn.
    [[nodiscard]] bool fresh() const { return m_fresh; }
    void drawn() { m_fresh = false; }

private:
    struct Face {
        uint64_t drawn = 0;  // what the tile shows
        uint64_t wanted = 0; // what it should show
        bool valid = false;
        uint32_t waited = 0; // frames since it is out of date
    };
    struct Slot { // one light's row of tiles
        bool used = false;
        bool leaving = false; // another light matters more: fades out first
        glm::vec3 position{0.0f};
        float radius = 0.0f;
        float rank = 0.0f;
        float shown = 0.0f; // 0..1, how much of the shadow is there
        std::array<Face, kFaces> faces;
    };
    struct Hit {
        uint32_t caster;
        uint16_t slot;
        uint16_t faces; // bits
    };
    void destroyImage();

    const VulkanDevice& m_device;
    VkFormat m_format = VK_FORMAT_D16_UNORM;
    VkImage m_image = VK_NULL_HANDLE;
    VkDeviceMemory m_memory = VK_NULL_HANDLE;
    VkImageView m_view = VK_NULL_HANDLE;
    bool m_fresh = true;

    std::vector<Slot> m_slots;
    std::array<float, Renderer::kMaxPointLights> m_codes{};
    struct Seen {
        glm::vec3 position{0.0f};
        uint32_t frames = 0; // in a row that a light stood there
    };
    std::vector<Seen> m_seen, m_seenBefore;
    glm::vec3 m_lo{0.0f}, m_hi{0.0f}; // the box around every light in a slot
    uint32_t m_hurry = 0;             // frames left in which new shadows need not fade in
    std::vector<Hit> m_hits;
    std::array<Tile, kMaxTilesAfterCut> m_tiles; // kept to reuse their memory
};

} // namespace forge
