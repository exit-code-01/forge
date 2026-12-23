// engine/src/world/Ground.cpp - see World.hpp.
#include "forge/world/World.hpp"

#include "forge/assets/Assets.hpp"
#include "forge/core/Log.hpp"

#include <algorithm>
#include <array>
#include <cmath>

namespace forge::world {

namespace {
constexpr int kTile = 32; // cells along a tile's side: divides by 8, the coarsest step
}

float Ground::at(int x, int z) const {
    x = std::clamp(x, 0, m_count - 1);
    z = std::clamp(z, 0, m_count - 1);
    return m_heights[static_cast<size_t>(z) * static_cast<size_t>(m_count) + static_cast<size_t>(x)];
}

bool Ground::load(const Desc& desc, Renderer* renderer, PhysicsWorld& physics) {
    const auto heights = assets::loadGrey16(desc.heights);
    if (!heights || heights->width != heights->height || heights->width % kTile != 1) {
        FORGE_ERROR("ground: {} is no square of n x {} + 1 samples", desc.heights, kTile);
        return false;
    }
    m_desc = desc;
    m_count = static_cast<int>(heights->width);
    const auto n = static_cast<size_t>(m_count);
    m_heights.resize(n * n);
    for (size_t i = 0; i < n * n; ++i) {
        m_heights[i] = desc.corner.y + desc.low +
                       (desc.high - desc.low) * static_cast<float>(heights->values[i]) / 65535.0f;
    }
    m_cover.assign(4 * n * n, 0);
    try {
        const auto cover = assets::loadImage(desc.cover);
        if (cover.width == heights->width && cover.height == heights->height) {
            m_cover = cover.rgba;
        } else {
            FORGE_WARN("ground: {} is not as large as the heights", desc.cover);
        }
    } catch (const std::exception& e) {
        FORGE_WARN("ground: {}", e.what());
    }
    m_body = physics.addHeightField(m_heights, heights->width, desc.cell,
                                    {desc.corner.x, 0.0f, desc.corner.z});

    m_tiles.clear();
    const int tiles = (m_count - 1) / kTile;
    size_t points = 0;
    std::vector<Renderer::MeshData> meshes; // four a tile
    for (int tz = 0; tz < tiles; ++tz) {
        for (int tx = 0; tx < tiles; ++tx) {
            Tile tile;
            glm::vec3 lo(1e9f);
            glm::vec3 hi(-1e9f);
            for (int level = 0; level < 4; ++level) {
                const int step = 1 << level;
                const int side = kTile / step + 1;
                std::vector<Vertex> vertices;
                std::vector<uint32_t> indices;
                vertices.reserve(static_cast<size_t>(side * side + 4 * side));
                const auto point = [&](int ix, int iz, float down) {
                    const int x = tx * kTile + ix * step;
                    const int z = tz * kTile + iz * step;
                    Vertex v{};
                    v.position = {desc.corner.x + static_cast<float>(x) * desc.cell, at(x, z) - down,
                                  desc.corner.z + static_cast<float>(z) * desc.cell};
                    // The normal always from the full detail: levels then light alike.
                    const float dx = at(x + 1, z) - at(x - 1, z);
                    const float dz = at(x, z + 1) - at(x, z - 1);
                    v.normal = glm::normalize(glm::vec3(-dx, 2.0f * desc.cell, -dz));
                    const size_t c = 4 * (static_cast<size_t>(z) * n + static_cast<size_t>(x));
                    // The four shares ride in uv and tangent.w; the last is the rest (mesh.frag).
                    v.uv = {static_cast<float>(m_cover[c]) / 255.0f,
                            static_cast<float>(m_cover[c + 1]) / 255.0f};
                    v.tangent = {0.0f, 0.0f, 0.0f, static_cast<float>(m_cover[c + 2]) / 255.0f};
                    return v;
                };
                for (int iz = 0; iz < side; ++iz) {
                    for (int ix = 0; ix < side; ++ix) {
                        vertices.push_back(point(ix, iz, 0.0f));
                        lo = glm::min(lo, vertices.back().position);
                        hi = glm::max(hi, vertices.back().position);
                    }
                }
                const auto id = [&](int ix, int iz) { return static_cast<uint32_t>(iz * side + ix); };
                for (int iz = 0; iz + 1 < side; ++iz) {
                    for (int ix = 0; ix + 1 < side; ++ix) {
                        // As Jolt cuts a height field: along the same diagonal.
                        indices.insert(indices.end(), {id(ix, iz), id(ix, iz + 1), id(ix + 1, iz + 1),
                                                       id(ix, iz), id(ix + 1, iz + 1), id(ix + 1, iz)});
                    }
                }
                // Skirts: the edge once more, lower, facing out.
                const float down = 0.35f * static_cast<float>(step) * desc.cell + 0.15f;
                const auto skirt = [&](auto&& edge, bool turned) {
                    uint32_t last = 0;
                    for (int i = 0; i < side; ++i) {
                        const auto [ix, iz] = edge(i);
                        const auto low = static_cast<uint32_t>(vertices.size());
                        vertices.push_back(point(ix, iz, down));
                        if (i > 0) {
                            const auto [px, pz] = edge(i - 1);
                            const uint32_t a = id(px, pz);
                            const uint32_t b = id(ix, iz);
                            if (turned) {
                                indices.insert(indices.end(), {a, last, low, a, low, b});
                            } else {
                                indices.insert(indices.end(), {a, low, last, a, b, low});
                            }
                        }
                        last = low;
                    }
                };
                skirt([&](int i) { return std::array<int, 2>{i, 0}; }, false);
                skirt([&](int i) { return std::array<int, 2>{i, side - 1}; }, true);
                skirt([&](int i) { return std::array<int, 2>{0, i}; }, true);
                skirt([&](int i) { return std::array<int, 2>{side - 1, i}; }, false);
                points += vertices.size();
                meshes.push_back({std::move(vertices), std::move(indices)});
            }
            tile.center = 0.5f * (lo + hi);
            tile.radius = 0.5f * glm::length(hi - lo);
            m_tiles.push_back(tile);
        }
    }
    if (renderer != nullptr) {
        const std::vector<MeshHandle> handles = renderer->addMeshes(meshes);
        for (size_t i = 0; i < handles.size(); ++i) {
            m_tiles[i / 4].mesh[i % 4] = handles[i];
        }
    }
    FORGE_INFO("ground: {} x {} samples, {} tiles, {} points", m_count, m_count, m_tiles.size(),
               points);
    return true;
}

std::optional<float> Ground::height(float x, float z) const {
    if (m_count == 0) {
        return std::nullopt;
    }
    const float fx = (x - m_desc.corner.x) / m_desc.cell;
    const float fz = (z - m_desc.corner.z) / m_desc.cell;
    const auto most = static_cast<float>(m_count - 1);
    if (fx < 0.0f || fz < 0.0f || fx > most || fz > most) {
        return std::nullopt;
    }
    const int ix = std::min(static_cast<int>(fx), m_count - 2);
    const int iz = std::min(static_cast<int>(fz), m_count - 2);
    const float u = fx - static_cast<float>(ix);
    const float v = fz - static_cast<float>(iz);
    const float a = at(ix, iz);
    const float d = at(ix + 1, iz + 1);
    // On the triangle itself, not a bilinear patch: feet and stones sit exactly on it.
    return v > u ? a + (at(ix, iz + 1) - a) * v + (d - at(ix, iz + 1)) * u
                 : a + (at(ix + 1, iz) - a) * u + (d - at(ix + 1, iz)) * v;
}

glm::vec3 Ground::normal(float x, float z) const {
    const float e = m_desc.cell;
    const float h = height(x, z).value_or(0.0f);
    const float dx = height(x + e, z).value_or(h) - height(x - e, z).value_or(h);
    const float dz = height(x, z + e).value_or(h) - height(x, z - e).value_or(h);
    return glm::normalize(glm::vec3(-dx, 2.0f * e, -dz));
}

float Ground::cover(float x, float z, int channel) const {
    if (m_count == 0) {
        return 0.0f;
    }
    const int ix = std::clamp(static_cast<int>(std::lround((x - m_desc.corner.x) / m_desc.cell)), 0, m_count - 1);
    const int iz = std::clamp(static_cast<int>(std::lround((z - m_desc.corner.z) / m_desc.cell)), 0, m_count - 1);
    const size_t c = 4 * (static_cast<size_t>(iz) * static_cast<size_t>(m_count) + static_cast<size_t>(ix));
    return static_cast<float>(m_cover[c + static_cast<size_t>(std::clamp(channel, 0, 3))]) / 255.0f;
}

namespace {
bool outside(const Eye& eye, const glm::vec3& center, float radius, float keep) {
    const glm::vec3 d = center - eye.position;
    const float far2 = glm::dot(d, d);
    if (far2 < (keep + radius) * (keep + radius)) {
        return false;
    }
    const float depth = glm::dot(d, eye.forward);
    if (depth - radius > eye.farPlane) {
        return true;
    }
    const float lateral = std::sqrt(std::max(far2 - depth * depth, 0.0f));
    return lateral * eye.coneCos - depth * eye.coneSin > radius;
}
} // namespace

void Ground::draw(const Eye& eye, std::vector<DrawItem>& out) const {
    DrawItem item;
    item.material = m_desc.material;
    for (const Tile& tile : m_tiles) {
        if (outside(eye, tile.center, tile.radius, eye.shadowReach * 0.6f)) {
            continue;
        }
        const glm::vec3 d = tile.center - eye.position;
        const float near =
            std::max(std::sqrt(d.x * d.x + d.z * d.z) - tile.radius, 0.0f) / eye.detail;
        const int level = near < m_desc.levels.x - 23.0f   ? 0
                          : near < m_desc.levels.y - 23.0f ? 1
                          : near < m_desc.levels.z - 23.0f ? 2
                                                           : 3;
        item.mesh = tile.mesh[level];
        out.push_back(item);
    }
}

} // namespace forge::world
