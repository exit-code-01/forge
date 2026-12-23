// engine/src/world/Scatter.cpp - see World.hpp.
#include "forge/world/World.hpp"

#include "forge/core/Log.hpp"

#include <glm/gtc/matrix_transform.hpp>
#include <glm/gtc/quaternion.hpp>

#include <algorithm>
#include <cmath>
#include <cstring>
#include <fstream>
#include <map>

namespace forge::world {

bool Scatter::load(const std::string& path, const glm::vec3& origin, std::vector<Species> species,
                   const Ground& ground, PhysicsWorld& physics) {
    std::ifstream file(path, std::ios::binary);
    char magic[4] = {};
    uint32_t count = 0;
    file.read(magic, 4);
    file.read(reinterpret_cast<char*>(&count), 4);
    if (!file || std::memcmp(magic, "FSC1", 4) != 0 || count > 2'000'000) {
        FORGE_ERROR("scatter: {} cannot be read", path);
        return false;
    }
    std::vector<Copy> copies(count);
    file.read(reinterpret_cast<char*>(copies.data()),
              static_cast<std::streamsize>(count * sizeof(Copy)));
    if (!file) {
        FORGE_ERROR("scatter: {} is cut short", path);
        return false;
    }
    m_species = std::move(species);
    m_parts.clear();
    m_reach.clear();
    m_farthest = 0.0f;
    for (Species& s : m_species) {
        std::vector<std::vector<DrawItem>> levels;
        float reach = 0.0f;
        for (const Model* model : s.models) {
            std::vector<DrawItem> items;
            appendModelDraws(items, *model, glm::mat4(1.0f), ModelLook{});
            levels.push_back(std::move(items));
            reach = std::max({reach, glm::length(model->boundsMin), glm::length(model->boundsMax)});
        }
        s.until.resize(s.models.size(), s.until.empty() ? 100.0f : s.until.back());
        m_farthest = std::max(m_farthest, s.until.empty() ? 0.0f : s.until.back());
        m_parts.push_back(std::move(levels));
        m_reach.push_back(reach);
    }

    std::map<std::pair<int, int>, Cell> cells;
    m_placed.clear();
    m_placed.reserve(copies.size());
    size_t trunks = 0;
    for (const Copy& c : copies) {
        const float x = origin.x + c.x;
        const float z = origin.z + c.z;
        const auto h = ground.height(x, z);
        if (c.species >= m_species.size() || !h) {
            continue;
        }
        const Species& s = m_species[c.species];
        Placed p;
        p.species = c.species;
        p.scale = c.scale;
        const glm::vec3 at(x, *h - c.sink, z);
        glm::quat turn = glm::angleAxis(c.yaw, glm::vec3(0.0f, 1.0f, 0.0f));
        if (s.lean > 0.0f) {
            const glm::vec3 up =
                glm::normalize(glm::mix(glm::vec3(0.0f, 1.0f, 0.0f), ground.normal(x, z), s.lean));
            const glm::vec3 axis = glm::cross(glm::vec3(0.0f, 1.0f, 0.0f), up);
            if (const float l = glm::length(axis); l > 1e-4f) {
                turn = glm::angleAxis(std::asin(std::min(l, 1.0f)), axis / l) * turn;
            }
        }
        p.model = glm::translate(glm::mat4(1.0f), at) * glm::mat4_cast(turn);
        p.model[0] *= c.scale;
        p.model[1] *= c.scale;
        p.model[2] *= c.scale;
        p.anchor = glm::conjugate(turn) * at;
        p.tint = glm::mix(s.tintA, s.tintB, static_cast<float>(c.tint) / 65535.0f);
        if (s.trunk > 0.0f) {
            const float r = s.trunk * c.scale;
            p.body = physics.addPillar(at + glm::vec3(0.0f, 0.5f * s.trunkHigh, 0.0f), r,
                                       std::max(0.5f * s.trunkHigh - r, 0.05f));
            ++trunks;
        }
        const float reach = m_reach[c.species] * c.scale;
        Cell& cell = cells[{static_cast<int>(std::floor(x / kCell)), static_cast<int>(std::floor(z / kCell))}];
        cell.lo = glm::min(cell.lo, at - glm::vec3(reach));
        cell.hi = glm::max(cell.hi, at + glm::vec3(reach));
        cell.copies.push_back(static_cast<uint32_t>(m_placed.size()));
        m_placed.push_back(p);
    }
    physics.settle();
    m_cells.clear();
    for (auto& [key, cell] : cells) {
        std::sort(cell.copies.begin(), cell.copies.end(), [&](uint32_t a, uint32_t b) {
            return m_placed[a].species < m_placed[b].species;
        });
        m_cells.push_back(std::move(cell));
    }
    FORGE_INFO("scatter: {} copies of {} models in {} cells, {} trunks", m_placed.size(),
               m_species.size(), m_cells.size(), trunks);
    return true;
}

void Scatter::draw(const Eye& eye, std::vector<DrawItem>& out) const {
    // Plain floats in the inner loop: this runs for every copy in reach, every frame.
    const float ex = eye.position.x;
    const float ey = eye.position.y;
    const float ez = eye.position.z;
    for (const Cell& cell : m_cells) {
        const glm::vec3 middle = 0.5f * (cell.lo + cell.hi);
        const float round = 0.5f * glm::length(cell.hi - cell.lo);
        const glm::vec3 to = middle - eye.position;
        const float far2 = glm::dot(to, to);
        if (far2 > (m_farthest + round) * (m_farthest + round)) {
            continue;
        }
        const float cellFar = std::sqrt(far2);
        const float cellNear = std::max(cellFar - round, 0.0f);
        const float cellDepth = glm::dot(to, eye.forward);
        const float cellSide = std::sqrt(std::max(far2 - cellDepth * cellDepth, 0.0f));
        const bool seen = cellFar < round || (cellSide * eye.coneCos - cellDepth * eye.coneSin <= round &&
                                              cellDepth - round <= eye.farPlane);
        if (!seen && cellNear > eye.shadowReach) {
            continue;
        }
        uint16_t species = 0xFFFF;
        const Species* s = nullptr;
        float last = 0.0f;
        for (const uint32_t index : cell.copies) {
            const Placed& p = m_placed[index];
            if (p.species != species) {
                species = p.species;
                s = &m_species[species];
                // Trees keep their far picture (it costs next to nothing); small things end sooner.
                last = s->until.empty() ? 0.0f
                                        : s->until.back() * (s->until.size() > 1 ? 1.0f : eye.detail);
            }
            if (p.gone || cellNear > last * 1.6f) {
                continue;
            }
            const float dx = p.model[3][0] - ex;
            const float dy = p.model[3][1] - ey;
            const float dz = p.model[3][2] - ez;
            const float d2 = dx * dx + dy * dy + dz * dz;
            // A large one is worth its detail for longer.
            const float stretch = std::clamp(p.scale, 0.6f, 1.6f);
            const float end = last * stretch;
            if (d2 > end * end) {
                continue;
            }
            const float d = std::sqrt(d2);
            const float reach = m_reach[species] * p.scale;
            const bool casts = d < s->shadow * eye.detail;
            const float depth = dx * eye.forward.x + dy * eye.forward.y + dz * eye.forward.z;
            const float side = std::sqrt(std::max(d2 - depth * depth, 0.0f));
            const bool inView = d < reach || side * eye.coneCos - depth * eye.coneSin <= reach;
            if (!inView && !(casts && d < eye.shadowReach)) {
                continue;
            }
            size_t level = 0;
            while (level + 1 < s->until.size() && d > s->until[level] * stretch * eye.detail) {
                ++level;
            }
            for (const DrawItem& part : m_parts[species][level]) {
                DrawItem& item = out.emplace_back(part);
                item.model = p.model;
                item.anchor = p.anchor;
                item.tint = part.tint * p.tint;
                item.castsShadow = casts;
                if (s->shrink > 0.0f && d > end - s->shrink) { // sinks into the ground, no edge to see
                    const float k = std::max((end - d) / s->shrink, 0.02f);
                    item.model[1] *= k;
                }
            }
        }
    }
}

std::vector<glm::vec3> Scatter::trunks() const {
    std::vector<glm::vec3> out;
    for (const Placed& p : m_placed) {
        const float r = m_species[p.species].trunk * p.scale;
        if (!p.gone && r > 0.0f) {
            out.emplace_back(p.model[3][0], p.model[3][2], r);
        }
    }
    return out;
}

int Scatter::clear(const glm::vec3& at, float r, int onlySpecies, PhysicsWorld& physics) {
    int n = 0;
    for (Placed& p : m_placed) {
        const float dx = p.model[3][0] - at.x;
        const float dz = p.model[3][2] - at.z;
        if (p.gone || dx * dx + dz * dz > r * r ||
            (onlySpecies >= 0 && p.species != static_cast<uint16_t>(onlySpecies))) {
            continue;
        }
        p.gone = true;
        if (p.body.value != 0) {
            physics.removeBody(p.body);
            p.body = {};
        }
        ++n;
    }
    return n;
}

} // namespace forge::world
