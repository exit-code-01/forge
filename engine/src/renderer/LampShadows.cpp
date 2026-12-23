// engine/src/renderer/LampShadows.cpp
#include "LampShadows.hpp"

#include <glm/gtc/type_ptr.hpp>

#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <utility>

namespace forge {

namespace {

// Smaller lights (a laser's glow, a data core) light a few things from close by:
// nobody misses their shadows.
constexpr float kLeastRadius = 5.0f;
// A light inside the bounds of something no bigger than this is the lamp of that
// thing: a lamp's own housing throws no shadow in its light.
constexpr float kHousing = 1.3f;
constexpr float kFadeSeconds = 0.25f;
constexpr uint32_t kHurryFrames = 30;
// Frames a light must have stood still before it gets shadows: a spark's flash is over
// by then.
constexpr uint32_t kSettled = 12;
// A light keeps its shadows until another matters this much more, so that two
// equal ones do not take turns.
constexpr float kKeep = 1.4f;

bool samePlace(const glm::vec3& a, const glm::vec3& b) {
    return a.x == b.x && a.y == b.y && a.z == b.z;
}

// Scrambles the bits, so that sums of such numbers do not cancel out.
uint64_t scramble(uint64_t v) {
    v = (v ^ (v >> 30)) * 0xBF58476D1CE4E5B9ull;
    v = (v ^ (v >> 27)) * 0x94D049BB133111EBull;
    return v ^ (v >> 31);
}

// World -> a tile's clip space, for the view from `light` along axis `face / 2`,
// toward its negative end for odd faces. x and y are the next two axes in turn.
glm::mat4 faceMatrix(const glm::vec3& light, float radius, uint32_t face) {
    const auto axis = static_cast<glm::length_t>(face / 2);
    const float sign = face % 2 == 0 ? 1.0f : -1.0f;
    constexpr float kInner = static_cast<float>(LampShadows::kTile - 2 * LampShadows::kBorder) /
                             static_cast<float>(LampShadows::kTile);
    const float scale = radius / (radius - LampShadows::kNear);
    glm::mat4 m(0.0f); // columns
    m[(axis + 1) % 3][0] = kInner;
    m[(axis + 2) % 3][1] = kInner;
    m[axis][2] = sign * scale;
    m[axis][3] = sign;
    // The light goes to the origin; depth 0 is kNear away, 1 is the light's radius.
    for (glm::length_t row = 0; row < 4; ++row) {
        m[3][row] = -(m[0][row] * light.x + m[1][row] * light.y + m[2][row] * light.z);
    }
    m[3][2] -= LampShadows::kNear * scale;
    return m;
}

} // namespace

uint64_t LampShadows::look(const glm::mat4& model, uint32_t mesh, uint32_t material) {
    // To about 2 mm, so that a crate at rest that trembles in its last digits does
    // not count as moving.
    constexpr float kSteps = 512.0f;
    uint64_t sum = scramble((static_cast<uint64_t>(material) << 32 | mesh) + 0x9E3779B97F4A7C15ull);
    const float* m = glm::value_ptr(model);
    const auto step = [&](size_t i) { // (no std::floor: a library call each, thousands a frame)
        return static_cast<uint64_t>(static_cast<uint32_t>(
            static_cast<int32_t>(m[i] * kSteps + (m[i] < 0.0f ? -0.5f : 0.5f))));
    };
    constexpr size_t kPairs[6][2] = {{0, 1}, {2, 4}, {5, 6}, {8, 9}, {10, 12}, {13, 14}};
    for (const auto& [a, b] : kPairs) { // (the bottom row, 3 7 11 15, is always 0 0 0 1)
        sum = scramble(sum ^ (step(a) << 32 | step(b))) + a;
    }
    return sum;
}

LampShadows::LampShadows(const VulkanDevice& device) : m_device(device) {
    // 16 bits are plenty over a room; every GPU can draw them, nearly all filter them.
    VkFormatProperties props{};
    vkGetPhysicalDeviceFormatProperties(device.physical(), VK_FORMAT_D16_UNORM, &props);
    if ((props.optimalTilingFeatures & VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT) == 0) {
        m_format = VK_FORMAT_D32_SFLOAT;
    }
}

LampShadows::~LampShadows() { destroyImage(); }

void LampShadows::destroyImage() {
    const VkDevice dev = m_device.device();
    vkDestroyImageView(dev, m_view, nullptr);
    vkDestroyImage(dev, m_image, nullptr);
    vkFreeMemory(dev, m_memory, nullptr);
    m_view = VK_NULL_HANDLE;
    m_image = VK_NULL_HANDLE;
    m_memory = VK_NULL_HANDLE;
}

void LampShadows::resize(uint32_t lights) {
    destroyImage();
    lights = std::min(lights, static_cast<uint32_t>(Renderer::kMaxPointLights));
    m_slots.assign(lights, Slot{});
    m_codes.fill(0.0f);
    m_fresh = true;
    m_hurry = kHurryFrames;
    if (lights == 0) {
        return;
    }
    const VkExtent2D size = extent();
    vkutil::allocateImage(m_device, size.width, size.height, m_format,
                          VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT | VK_IMAGE_USAGE_SAMPLED_BIT,
                          m_image, m_memory);
    VkImageViewCreateInfo viewInfo{};
    viewInfo.sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO;
    viewInfo.image = m_image;
    viewInfo.viewType = VK_IMAGE_VIEW_TYPE_2D;
    viewInfo.format = m_format;
    viewInfo.subresourceRange = {VK_IMAGE_ASPECT_DEPTH_BIT, 0, 1, 0, 1};
    if (vkCreateImageView(m_device.device(), &viewInfo, nullptr, &m_view) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateImageView (lamp shadows) failed");
    }
}

void LampShadows::choose(std::span<const PointLight> lights, glm::vec3 eye, bool cut,
                         float seconds) {
    m_codes.fill(0.0f);
    if (m_slots.empty()) {
        return;
    }
    m_hurry = cut ? kHurryFrames : m_hurry - std::min(m_hurry, 1u);
    // At once after a jump, when there is nothing on screen to fade from.
    const float step = m_hurry > 0 ? 1.0f : seconds / kFadeSeconds;

    // The lights that can have shadows, by how much they matter here. One that moves
    // (the drone's) would need all its tiles drawn in every frame: it gets none.
    struct Candidate {
        float rank;
        uint32_t light;
        Slot* slot;
    };
    std::array<Candidate, Renderer::kMaxPointLights> candidates{};
    size_t count = 0;
    for (Slot& slot : m_slots) {
        slot.leaving = true; // until found below
        slot.rank = -1.0f;
    }
    std::swap(m_seen, m_seenBefore);
    m_seen.clear();
    for (uint32_t i = 0; i < lights.size() && i < candidates.size(); ++i) {
        const PointLight& light = lights[i];
        const auto before =
            std::find_if(m_seenBefore.begin(), m_seenBefore.end(),
                         [&](const Seen& s) { return samePlace(s.position, light.position); });
        const uint32_t frames = before != m_seenBefore.end() ? before->frames + 1 : 0;
        m_seen.push_back({light.position, frames});
        if (light.radius < kLeastRadius || frames < (m_hurry > 0 ? 1u : kSettled)) {
            continue;
        }
        const auto held = std::find_if(m_slots.begin(), m_slots.end(), [&](const Slot& s) {
            return s.used && samePlace(s.position, light.position) && s.radius == light.radius;
        });
        const glm::vec3 away = light.position - eye;
        float rank = std::max({light.color.r, light.color.g, light.color.b}) /
                     (away.x * away.x + away.y * away.y + away.z * away.z + 4.0f);
        Slot* const slot = held != m_slots.end() ? &*held : nullptr;
        rank *= slot != nullptr ? kKeep : 1.0f;
        if (slot != nullptr) {
            slot->rank = rank; // (found: the light still exists)
        }
        candidates[count++] = {rank, i, slot};
    }
    std::sort(candidates.begin(), candidates.begin() + static_cast<std::ptrdiff_t>(count),
              [](const Candidate& a, const Candidate& b) {
                  return a.rank != b.rank ? a.rank > b.rank : a.light < b.light;
              });
    const size_t chosen = std::min(count, m_slots.size());
    for (size_t c = 0; c < chosen; ++c) {
        if (candidates[c].slot != nullptr) {
            candidates[c].slot->leaving = false;
        }
    }
    for (Slot& slot : m_slots) {
        if (!slot.used) {
            continue;
        }
        const bool ready = std::all_of(slot.faces.begin(), slot.faces.end(),
                                       [](const Face& face) { return face.valid; });
        if (slot.leaving) {
            slot.shown = std::max(slot.shown - step, 0.0f);
            // Gone out, or faded: free for another light.
            slot.used = slot.rank >= 0.0f && slot.shown > 0.0f;
        } else if (ready) {
            slot.shown = std::min(slot.shown + step, 1.0f);
        }
    }
    m_lo = glm::vec3(1.0e30f);
    m_hi = glm::vec3(-1.0e30f);
    for (size_t c = 0; c < count; ++c) {
        const PointLight& light = lights[candidates[c].light];
        Slot* slot = candidates[c].slot;
        if (slot == nullptr && c < chosen) {
            const auto free =
                std::find_if(m_slots.begin(), m_slots.end(), [](const Slot& s) { return !s.used; });
            if (free != m_slots.end()) { // else once the one that leaves has faded
                slot = &*free;
                *slot = Slot{.used = true,
                             .position = light.position,
                             .radius = light.radius,
                             .rank = candidates[c].rank};
            }
        }
        if (slot == nullptr || !slot->used) {
            continue;
        }
        m_lo = glm::min(m_lo, slot->position - light.radius);
        m_hi = glm::max(m_hi, slot->position + light.radius);
        if (slot->shown > 0.0f) {
            const auto row = static_cast<float>(slot - m_slots.data());
            m_codes[candidates[c].light] = row + 1.0f + 0.99f * (1.0f - slot->shown);
        }
    }
}

std::span<const LampShadows::Tile> LampShadows::plan(std::span<const Caster> casters,
                                                     std::span<const glm::vec4> planes) {
    // Which casters show in which tile, and so what each tile should look like: the
    // sum of its casters' numbers. That finds every change, whatever caused it.
    m_hits.clear();
    for (size_t s = 0; s < m_slots.size(); ++s) {
        Slot& slot = m_slots[s];
        if (!slot.used) {
            continue;
        }
        for (Face& face : slot.faces) {
            face.wanted = 0;
        }
        for (size_t c = 0; c < casters.size(); ++c) {
            const Caster& caster = casters[c];
            const float d[3] = {caster.x - slot.position.x, caster.y - slot.position.y,
                                caster.z - slot.position.z};
            const float distance2 = d[0] * d[0] + d[1] * d[1] + d[2] * d[2];
            const float reach = slot.radius + caster.radius;
            if (distance2 > reach * reach ||
                (caster.radius < kHousing && distance2 < caster.radius * caster.radius)) {
                continue;
            }
            // Inside the pyramid of a face, or within its radius of one of the sides.
            const float slack = caster.radius * 1.42f;
            uint32_t faces = 0;
            for (uint32_t f = 0; f < kFaces; ++f) {
                const uint32_t axis = f / 2;
                const float depth = f % 2 == 0 ? d[axis] : -d[axis];
                if (depth + slack > std::abs(d[(axis + 1) % 3]) &&
                    depth + slack > std::abs(d[(axis + 2) % 3]) && depth + caster.radius > kNear) {
                    faces |= 1u << f;
                    slot.faces[f].wanted += caster.look;
                }
            }
            if (faces != 0) {
                m_hits.push_back({static_cast<uint32_t>(c), static_cast<uint16_t>(s),
                                  static_cast<uint16_t>(faces)});
            }
        }
    }

    // The tiles that wait, the most pressing first: those of lights that have no
    // shadows yet, then by how long they waited. Changes out of view can wait there.
    struct Wait {
        float pressing;
        uint32_t slot, face;
    };
    std::array<Wait, Renderer::kMaxPointLights * kFaces> waiting{};
    size_t count = 0;
    for (uint32_t s = 0; s < m_slots.size(); ++s) {
        Slot& slot = m_slots[s];
        if (!slot.used) {
            continue;
        }
        const bool seen = std::all_of(planes.begin(), planes.end(), [&](const glm::vec4& p) {
            return p.x * slot.position.x + p.y * slot.position.y + p.z * slot.position.z + p.w >
                   -slot.radius;
        });
        for (uint32_t f = 0; f < kFaces; ++f) {
            Face& face = slot.faces[f];
            if (face.valid && (face.drawn == face.wanted || !seen)) {
                face.waited = 0;
                continue;
            }
            ++face.waited;
            const float pressing = (face.valid ? 0.0f : 1000.0f) + (seen ? 100.0f : 0.0f) +
                                   static_cast<float>(face.waited) + std::min(slot.rank, 4.0f);
            waiting[count++] = {pressing, s, f};
        }
    }
    const size_t tiles = std::min<size_t>(count, m_hurry > 0 ? kMaxTilesAfterCut : kMaxTiles);
    std::partial_sort(waiting.begin(), waiting.begin() + static_cast<std::ptrdiff_t>(tiles),
                      waiting.begin() + static_cast<std::ptrdiff_t>(count),
                      [](const Wait& a, const Wait& b) {
                          return a.pressing != b.pressing ? a.pressing > b.pressing
                                 : a.slot != b.slot       ? a.slot < b.slot
                                                          : a.face < b.face;
                      });
    for (size_t t = 0; t < tiles; ++t) {
        const auto [pressing, s, f] = waiting[t];
        Slot& slot = m_slots[s];
        Tile& tile = m_tiles[t];
        tile.area = {{static_cast<int32_t>(f * kTile), static_cast<int32_t>(s * kTile)},
                     {kTile, kTile}};
        tile.viewProj = faceMatrix(slot.position, slot.radius, f);
        tile.keys.clear();
        for (const Hit& hit : m_hits) {
            if (hit.slot == s && (hit.faces >> f & 1u) != 0) {
                tile.keys.push_back(casters[hit.caster].key);
            }
        }
        std::sort(tile.keys.begin(), tile.keys.end());
        slot.faces[f] = {.drawn = slot.faces[f].wanted, .wanted = 0, .valid = true, .waited = 0};
    }
    return {m_tiles.data(), tiles};
}

} // namespace forge
