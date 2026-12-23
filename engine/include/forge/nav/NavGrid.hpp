// A height-aware walking grid for walkers on open ground. Pure C++ and glm,
// main thread only: the host says how high the ground is, levels add what rays
// cannot tell (thin walls, gates), and queries reuse buffers kept here.
#pragma once

#include <glm/vec2.hpp>
#include <glm/vec3.hpp>

#include <array>
#include <cstdint>
#include <functional>
#include <optional>
#include <vector>

namespace forge::nav {

struct NavConfig {
    glm::vec2 min{0.0f}, max{0.0f}; // world x/z
    float cell = 0.75f;
    float maxSlopeDeg = 40.0f;
    float maxStep = 0.45f;
};

class NavGrid {
public:
    // The top of the ground at (x, z); nullopt = nothing to stand on.
    using HeightAt = std::function<std::optional<float>(float x, float z)>;

    // One height per cell centre: things thinner than a cell need blockBox.
    void build(const NavConfig& config, const HeightAt& heightAt);
    [[nodiscard]] bool built() const { return m_nx > 0; }
    [[nodiscard]] int cellsX() const { return m_nx; }
    [[nodiscard]] int cellsZ() const { return m_nz; }

    // Blocks are counted per cell, so openBox with the same numbers gives back
    // exactly what blockBox took. yawDeg turns around +y, as entities do.
    void blockCircle(glm::vec2 centre, float radius);
    void blockBox(glm::vec2 centre, glm::vec2 half, float yawDeg);
    void openBox(glm::vec2 centre, glm::vec2 half, float yawDeg);

    // Brings the clearance up to date. Queries do it themselves when needed;
    // call it to choose the moment.
    void finish();

    // Empty = no way. The first point is `from`, the last `to` (both moved to
    // the closest standing place if a walker of this radius cannot be there).
    [[nodiscard]] std::vector<glm::vec3> findPath(glm::vec3 from, glm::vec3 to, float radius,
                                                  int maxExpanded = 20000) const;
    [[nodiscard]] bool walkable(glm::vec3 p, float radius) const;
    [[nodiscard]] bool lineWalkable(glm::vec3 a, glm::vec3 b, float radius) const;
    [[nodiscard]] std::optional<glm::vec3> nearest(glm::vec3 p, float radius, float within) const;
    // A place between rMin and rMax from p that can be reached from it.
    [[nodiscard]] std::optional<glm::vec3> randomNear(glm::vec3 p, float rMin, float rMax,
                                                      float radius, uint32_t& seed) const;
    [[nodiscard]] std::optional<float> height(float x, float z) const; // bilinear

    // One field toward a goal for many chasers. Call again as the goal moves
    // (a few times a second is enough).
    void flowTo(glm::vec3 goal, float range, float radius = 0.35f);
    // Unit x/z direction from p toward the goal of the last flowTo; zero when
    // p has no way there inside its range.
    [[nodiscard]] glm::vec3 flowDir(glm::vec3 p, float radius) const;

private:
    struct Open {
        float key;
        int cell;
    };

    [[nodiscard]] int cellAt(float x, float z) const; // -1 outside
    [[nodiscard]] glm::vec3 centre(int cell) const;
    [[nodiscard]] bool passable(int cell, float radius) const;
    // The neighbour in direction d (0..7) if a walker can step there, else -1.
    // A diagonal needs both of its sides free: corners are never cut.
    [[nodiscard]] int step(int cell, int d, float radius) const;
    void neighbours(int cell, float radius, std::array<int, 8>& out) const;
    [[nodiscard]] bool line(glm::vec3 a, glm::vec3 b, float radius, float minClear) const;
    [[nodiscard]] int snap(glm::vec3& p, float radius) const;
    void paintBox(glm::vec2 centre, glm::vec2 half, float yawDeg, int delta);
    void paint(int cell, int delta);
    void dropTops();
    void settle() const;
    void clearance(int x0, int z0, int x1, int z1) const;

    NavConfig m_cfg;
    int m_nx = 0, m_nz = 0;
    std::vector<float> m_height;
    std::vector<uint8_t> m_ground; // 1 = ground that can be stood on
    std::vector<uint8_t> m_links;  // bit d: the ground allows the step to direction d
    std::vector<uint8_t> m_steep;
    std::vector<uint16_t> m_blocks;
    mutable std::vector<float> m_clear; // metres to the nearest thing not walkable
    mutable std::vector<float> m_work;
    mutable int m_dirtyX0 = 0, m_dirtyZ0 = 0, m_dirtyX1 = -1, m_dirtyZ1 = -1;

    // A* scratch (stamps spare a clear per query)
    mutable std::vector<float> m_cost;
    mutable std::vector<int> m_parent;
    mutable std::vector<uint32_t> m_seen;
    mutable uint32_t m_stamp = 0;
    mutable std::vector<Open> m_open;
    mutable std::vector<int> m_route;

    // Flow field
    std::vector<float> m_flow;
    std::vector<uint32_t> m_flowSeen;
    std::vector<Open> m_flowOpen;
    uint32_t m_flowStamp = 0;
    glm::vec3 m_goal{0.0f};
    float m_range = 0.0f;
};

} // namespace forge::nav
