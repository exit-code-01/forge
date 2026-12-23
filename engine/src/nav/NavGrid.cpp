#include "forge/nav/NavGrid.hpp"

#include <glm/geometric.hpp>
#include <glm/trigonometric.hpp>

#include <algorithm>
#include <cmath>
#include <limits>

namespace forge::nav {

namespace {

// Directions: the four sides first, then the diagonals.
constexpr int kDx[8] = {1, -1, 0, 0, 1, -1, 1, -1};
constexpr int kDz[8] = {0, 0, 1, -1, 1, 1, -1, -1};
constexpr int kSideX[8] = {0, 0, 0, 0, 0, 1, 0, 1}; // diagonal -> its x side
constexpr int kSideZ[8] = {0, 0, 0, 0, 2, 2, 3, 3}; // diagonal -> its z side
constexpr float kDiag = 1.41421356f;
constexpr float kClearCap = 4.0f; // clearance beyond this never matters
constexpr float kRoomy = 0.75f;   // paths like this much air beside the walker
constexpr float kShy = 1.6f;      // and pay this much per metre of it missing

constexpr auto kLater = [](const auto& a, const auto& b) { return a.key > b.key; };

float flat(glm::vec3 a, glm::vec3 b) { return std::hypot(a.x - b.x, a.z - b.z); }

float octile(int ax, int az, int bx, int bz) {
    const int dx = std::abs(ax - bx), dz = std::abs(az - bz);
    return static_cast<float>(std::max(dx, dz)) + (kDiag - 1.0f) * static_cast<float>(std::min(dx, dz));
}

} // namespace

void NavGrid::build(const NavConfig& config, const HeightAt& heightAt) {
    m_cfg = config;
    m_cfg.cell = std::max(m_cfg.cell, 0.1f);
    const float cell = m_cfg.cell;
    const glm::vec2 size = glm::max(m_cfg.max - m_cfg.min, glm::vec2(cell));
    m_nx = std::min(static_cast<int>(std::ceil(size.x / cell)), 2048);
    m_nz = std::min(static_cast<int>(std::ceil(size.y / cell)), 2048);
    const std::size_t n = static_cast<std::size_t>(m_nx) * static_cast<std::size_t>(m_nz);

    m_height.assign(n, 0.0f);
    m_ground.assign(n, 0);
    m_links.assign(n, 0);
    m_blocks.assign(n, 0);
    m_clear.assign(n, 0.0f);
    m_work.assign(n, 0.0f);
    m_cost.assign(n, 0.0f);
    m_parent.assign(n, -1);
    m_seen.assign(n, 0);
    m_flow.assign(n, 0.0f);
    m_flowSeen.assign(n, 0);
    m_stamp = m_flowStamp = 0;
    m_range = 0.0f;

    for (int z = 0; z < m_nz; ++z) {
        for (int x = 0; x < m_nx; ++x) {
            const int c = z * m_nx + x;
            const glm::vec3 p = centre(c);
            if (const std::optional<float> h = heightAt(p.x, p.z)) {
                m_height[c] = *h;
                m_ground[c] = 1;
            }
        }
    }

    // Slope: along each axis the gentler of the two sides, so that the foot of
    // a wall or the lip of a drop is not taken for a hillside.
    const float tanMax = std::tan(glm::radians(m_cfg.maxSlopeDeg));
    std::vector<float> grade(n, 0.0f);
    for (int z = 0; z < m_nz; ++z) {
        for (int x = 0; x < m_nx; ++x) {
            const int c = z * m_nx + x;
            if (!m_ground[c]) {
                continue;
            }
            const auto rise = [&](int ox, int oz) {
                float best = std::numeric_limits<float>::max();
                for (int s = -1; s <= 1; s += 2) {
                    const int qx = x + s * ox, qz = z + s * oz;
                    if (qx >= 0 && qz >= 0 && qx < m_nx && qz < m_nz && m_ground[qz * m_nx + qx]) {
                        best = std::min(best, std::abs(m_height[qz * m_nx + qx] - m_height[c]));
                    }
                }
                return best == std::numeric_limits<float>::max() ? 0.0f : best / cell;
            };
            grade[c] = std::hypot(rise(1, 0), rise(0, 1));
        }
    }
    m_steep.assign(n, 0);
    for (std::size_t c = 0; c < n; ++c) {
        if (grade[c] > tanMax) {
            m_steep[c] = 1;
            m_ground[c] = 0;
        }
    }

    // A step between two cells: small enough for the feet, or part of one
    // continuous slope that is not too steep.
    for (int z = 0; z < m_nz; ++z) {
        for (int x = 0; x < m_nx; ++x) {
            const int c = z * m_nx + x;
            if (!m_ground[c]) {
                continue;
            }
            for (int d = 0; d < 8; ++d) {
                const int qx = x + kDx[d], qz = z + kDz[d];
                if (qx < 0 || qz < 0 || qx >= m_nx || qz >= m_nz || !m_ground[qz * m_nx + qx]) {
                    continue;
                }
                const int q = qz * m_nx + qx;
                const float dist = cell * (d < 4 ? 1.0f : kDiag);
                const float dh = std::abs(m_height[q] - m_height[c]);
                if (dh <= m_cfg.maxStep ||
                    (dh <= tanMax * dist && std::min(grade[c], grade[q]) * dist >= 0.5f * dh)) {
                    m_links[c] |= static_cast<uint8_t>(1u << d);
                }
            }
        }
    }

    dropTops();

    m_dirtyX0 = m_dirtyZ0 = 0;
    m_dirtyX1 = m_nx - 1;
    m_dirtyZ1 = m_nz - 1;
    settle();
}

// A small patch of ground whose every way out is a drop is the top of a wall,
// a rock or a roof: nobody walks up there, and nobody should be snapped there.
void NavGrid::dropTops() {
    constexpr float kLargest = 120.0f; // square metres
    const auto most = static_cast<std::size_t>(kLargest / (m_cfg.cell * m_cfg.cell));
    std::vector<uint8_t> done(m_ground.size(), 0);
    std::vector<int> patch;
    for (int start = 0; start < static_cast<int>(m_ground.size()); ++start) {
        if (!m_ground[start] || done[start]) {
            continue;
        }
        patch.assign(1, start);
        done[start] = 1;
        bool drop = false, climb = false;
        for (std::size_t i = 0; i < patch.size(); ++i) {
            const int c = patch[i];
            const int x = c % m_nx, z = c / m_nx;
            for (int d = 0; d < 4; ++d) {
                const int qx = x + kDx[d], qz = z + kDz[d];
                if (qx < 0 || qz < 0 || qx >= m_nx || qz >= m_nz) {
                    continue;
                }
                const int q = qz * m_nx + qx;
                if (!(m_links[c] & (1u << d))) {
                    if (m_ground[q] || m_steep[q]) {
                        (m_height[q] < m_height[c] ? drop : climb) = true;
                    }
                } else if (!done[q]) {
                    done[q] = 1;
                    patch.push_back(q);
                }
            }
        }
        if (drop && !climb && patch.size() <= most) {
            for (const int c : patch) {
                m_ground[c] = 0;
            }
        }
    }
}

void NavGrid::paint(int c, int delta) {
    const int v = static_cast<int>(m_blocks[c]) + delta;
    m_blocks[c] = static_cast<uint16_t>(std::clamp(v, 0, 65535));
    const int x = c % m_nx, z = c / m_nx;
    if (m_dirtyX1 < m_dirtyX0) {
        m_dirtyX0 = m_dirtyX1 = x;
        m_dirtyZ0 = m_dirtyZ1 = z;
    } else {
        m_dirtyX0 = std::min(m_dirtyX0, x);
        m_dirtyX1 = std::max(m_dirtyX1, x);
        m_dirtyZ0 = std::min(m_dirtyZ0, z);
        m_dirtyZ1 = std::max(m_dirtyZ1, z);
    }
}

void NavGrid::blockCircle(glm::vec2 c, float radius) {
    if (!built()) {
        return;
    }
    const float cell = m_cfg.cell, r = std::max(radius, 0.0f) + 0.25f * cell;
    const int x0 = std::max(static_cast<int>(std::floor((c.x - r - m_cfg.min.x) / cell)), 0);
    const int x1 = std::min(static_cast<int>(std::floor((c.x + r - m_cfg.min.x) / cell)), m_nx - 1);
    const int z0 = std::max(static_cast<int>(std::floor((c.y - r - m_cfg.min.y) / cell)), 0);
    const int z1 = std::min(static_cast<int>(std::floor((c.y + r - m_cfg.min.y) / cell)), m_nz - 1);
    const int own = cellAt(c.x, c.y); // a thin post still takes its cell
    for (int z = z0; z <= z1; ++z) {
        for (int x = x0; x <= x1; ++x) {
            const glm::vec3 p = centre(z * m_nx + x);
            if (std::hypot(p.x - c.x, p.z - c.y) <= r || z * m_nx + x == own) {
                paint(z * m_nx + x, 1);
            }
        }
    }
}

void NavGrid::paintBox(glm::vec2 c, glm::vec2 half, float yawDeg, int delta) {
    if (!built()) {
        return;
    }
    const float cell = m_cfg.cell;
    // Widened so that a thin wall, turned any way, leaves no chain of free cells.
    const glm::vec2 h = glm::max(glm::abs(half) + 0.25f * cell, glm::vec2(0.5f * cell));
    const float yaw = glm::radians(yawDeg), cs = std::cos(yaw), sn = std::sin(yaw);
    const float ex = std::abs(cs) * h.x + std::abs(sn) * h.y;
    const float ez = std::abs(sn) * h.x + std::abs(cs) * h.y;
    const int x0 = std::max(static_cast<int>(std::floor((c.x - ex - m_cfg.min.x) / cell)), 0);
    const int x1 = std::min(static_cast<int>(std::floor((c.x + ex - m_cfg.min.x) / cell)), m_nx - 1);
    const int z0 = std::max(static_cast<int>(std::floor((c.y - ez - m_cfg.min.y) / cell)), 0);
    const int z1 = std::min(static_cast<int>(std::floor((c.y + ez - m_cfg.min.y) / cell)), m_nz - 1);
    for (int z = z0; z <= z1; ++z) {
        for (int x = x0; x <= x1; ++x) {
            const glm::vec3 p = centre(z * m_nx + x);
            const float dx = p.x - c.x, dz = p.z - c.y;
            // A turn around +y takes local x to (cos, -sin) in x/z.
            if (std::abs(dx * cs - dz * sn) <= h.x && std::abs(dx * sn + dz * cs) <= h.y) {
                paint(z * m_nx + x, delta);
            }
        }
    }
}

void NavGrid::blockBox(glm::vec2 c, glm::vec2 half, float yawDeg) { paintBox(c, half, yawDeg, 1); }
void NavGrid::openBox(glm::vec2 c, glm::vec2 half, float yawDeg) { paintBox(c, half, yawDeg, -1); }

void NavGrid::finish() { settle(); }

void NavGrid::settle() const {
    if (m_dirtyX1 < m_dirtyX0) {
        return;
    }
    clearance(m_dirtyX0, m_dirtyZ0, m_dirtyX1, m_dirtyZ1);
    m_dirtyX1 = m_dirtyX0 - 1;
}

// Two chamfer passes over the changed cells and everything within the cap of
// them; the ring beyond that keeps its values and feeds them inward.
void NavGrid::clearance(int x0, int z0, int x1, int z1) const {
    const float cell = m_cfg.cell, cap = kClearCap + cell;
    const int reach = static_cast<int>(std::ceil(cap / cell)) + 1;
    x0 = std::max(x0 - reach, 0);
    z0 = std::max(z0 - reach, 0);
    x1 = std::min(x1 + reach, m_nx - 1);
    z1 = std::min(z1 + reach, m_nz - 1);

    // m_work = distance from a cell centre to the centre of an obstacle cell.
    for (int z = z0; z <= z1; ++z) {
        for (int x = x0; x <= x1; ++x) {
            const int c = z * m_nx + x;
            float d = cap;
            if (!m_ground[c] || m_blocks[c]) {
                d = 0.0f;
            } else if (m_links[c] != 0xff) {
                d = cell; // a ledge or the border: half a cell of air
            }
            m_work[c] = d;
        }
    }
    const float side = cell, diag = cell * kDiag;
    const auto relax = [&](int c, int x, int z, int ox, int oz, float w) {
        const int qx = x + ox, qz = z + oz;
        if (qx < 0 || qz < 0 || qx >= m_nx || qz >= m_nz) {
            return;
        }
        const int q = qz * m_nx + qx;
        const bool inside = qx >= x0 && qx <= x1 && qz >= z0 && qz <= z1;
        const float other =
            inside ? m_work[q] : (m_clear[q] > 0.0f ? m_clear[q] + 0.5f * cell : 0.0f);
        m_work[c] = std::min(m_work[c], other + w);
    };
    for (int z = z0; z <= z1; ++z) {
        for (int x = x0; x <= x1; ++x) {
            const int c = z * m_nx + x;
            relax(c, x, z, -1, 0, side);
            relax(c, x, z, -1, -1, diag);
            relax(c, x, z, 0, -1, side);
            relax(c, x, z, 1, -1, diag);
        }
    }
    for (int z = z1; z >= z0; --z) {
        for (int x = x1; x >= x0; --x) {
            const int c = z * m_nx + x;
            relax(c, x, z, 1, 0, side);
            relax(c, x, z, 1, 1, diag);
            relax(c, x, z, 0, 1, side);
            relax(c, x, z, -1, 1, diag);
        }
    }
    for (int z = z0; z <= z1; ++z) {
        for (int x = x0; x <= x1; ++x) {
            const int c = z * m_nx + x;
            m_clear[c] = m_work[c] > 0.0f ? std::min(m_work[c] - 0.5f * cell, kClearCap) : 0.0f;
        }
    }
}

int NavGrid::cellAt(float x, float z) const {
    const float fx = std::floor((x - m_cfg.min.x) / m_cfg.cell);
    const float fz = std::floor((z - m_cfg.min.y) / m_cfg.cell);
    if (!(fx >= 0.0f && fz >= 0.0f && fx < static_cast<float>(m_nx) && fz < static_cast<float>(m_nz))) {
        return -1;
    }
    return static_cast<int>(fz) * m_nx + static_cast<int>(fx);
}

glm::vec3 NavGrid::centre(int c) const {
    return {m_cfg.min.x + (static_cast<float>(c % m_nx) + 0.5f) * m_cfg.cell, m_height[c],
            m_cfg.min.y + (static_cast<float>(c / m_nx) + 0.5f) * m_cfg.cell};
}

bool NavGrid::passable(int c, float radius) const {
    // A walker no wider than half a cell fits any free cell.
    return m_clear[c] > 0.0f && m_clear[c] >= std::min(radius, kClearCap) - 0.01f;
}

int NavGrid::step(int c, int d, float radius) const {
    if (!(m_links[c] & (1u << d))) {
        return -1;
    }
    const int q = c + kDz[d] * m_nx + kDx[d];
    if (!passable(q, radius)) {
        return -1;
    }
    if (d >= 4 && (step(c, kSideX[d], radius) < 0 || step(c, kSideZ[d], radius) < 0)) {
        return -1;
    }
    return q;
}

// All eight steps at once, so the searches test each side only once.
void NavGrid::neighbours(int c, float radius, std::array<int, 8>& out) const {
    const unsigned links = m_links[c];
    for (int d = 0; d < 8; ++d) {
        out[d] = -1;
        if (!(links & (1u << d)) || (d >= 4 && (out[kSideX[d]] < 0 || out[kSideZ[d]] < 0))) {
            continue;
        }
        const int q = c + kDz[d] * m_nx + kDx[d];
        if (passable(q, radius)) {
            out[d] = q;
        }
    }
}

// Every cell the segment passes through must be free and joined to the last.
bool NavGrid::line(glm::vec3 a, glm::vec3 b, float radius, float minClear) const {
    const int from = cellAt(a.x, a.z), to = cellAt(b.x, b.z);
    const float need = std::max(radius, minClear);
    if (from < 0 || to < 0 || !passable(from, radius) || !passable(to, radius)) {
        return false;
    }
    const float ax = (a.x - m_cfg.min.x) / m_cfg.cell, az = (a.z - m_cfg.min.y) / m_cfg.cell;
    const float dx = (b.x - m_cfg.min.x) / m_cfg.cell - ax;
    const float dz = (b.z - m_cfg.min.y) / m_cfg.cell - az;
    int x = from % m_nx, z = from / m_nx;
    const int sx = dx > 0.0f ? 1 : -1, sz = dz > 0.0f ? 1 : -1;
    const float inf = std::numeric_limits<float>::infinity();
    const float tdx = dx != 0.0f ? std::abs(1.0f / dx) : inf;
    const float tdz = dz != 0.0f ? std::abs(1.0f / dz) : inf;
    float tx = dx != 0.0f ? (static_cast<float>(x + (sx > 0)) - ax) / dx : inf;
    float tz = dz != 0.0f ? (static_cast<float>(z + (sz > 0)) - az) / dz : inf;
    int c = from;
    for (int guard = m_nx + m_nz + 4; c != to && guard > 0; --guard) {
        const bool corner = std::abs(tx - tz) < 1e-5f;
        int d;
        if (corner) {
            d = sx > 0 ? (sz > 0 ? 4 : 6) : (sz > 0 ? 5 : 7);
        } else if (tx < tz) {
            d = sx > 0 ? 0 : 1;
        } else {
            d = sz > 0 ? 2 : 3;
        }
        if (corner || tx < tz) {
            x += sx;
            tx += tdx;
        }
        if (corner || d >= 2) {
            z += sz;
            tz += tdz;
        }
        if (x < 0 || z < 0 || x >= m_nx || z >= m_nz) {
            return false;
        }
        c = step(c, d, radius);
        if (c < 0 || (c != to && m_clear[c] < need - 0.01f)) {
            return false;
        }
    }
    return c == to;
}

bool NavGrid::walkable(glm::vec3 p, float radius) const {
    settle();
    const int c = cellAt(p.x, p.z);
    return c >= 0 && passable(c, radius);
}

bool NavGrid::lineWalkable(glm::vec3 a, glm::vec3 b, float radius) const {
    settle();
    return line(a, b, radius, 0.0f);
}

std::optional<glm::vec3> NavGrid::nearest(glm::vec3 p, float radius, float within) const {
    settle();
    if (!built()) {
        return std::nullopt;
    }
    const float cell = m_cfg.cell;
    if (const int c = cellAt(p.x, p.z); c >= 0 && passable(c, radius)) {
        return glm::vec3(p.x, height(p.x, p.z).value_or(m_height[c]), p.z);
    }
    const int px = static_cast<int>(std::floor((p.x - m_cfg.min.x) / cell));
    const int pz = static_cast<int>(std::floor((p.z - m_cfg.min.y) / cell));
    const int rings = std::min(static_cast<int>(within / cell) + 1, m_nx + m_nz);
    float best = within + 1e-3f;
    std::optional<glm::vec3> found;
    for (int r = 1; r <= rings && static_cast<float>(r - 1) * cell <= best; ++r) {
        for (int z = pz - r; z <= pz + r; ++z) {
            const bool edgeRow = z == pz - r || z == pz + r;
            for (int x = px - r; x <= px + r; x += edgeRow ? 1 : 2 * r) {
                if (x < 0 || z < 0 || x >= m_nx || z >= m_nz || !passable(z * m_nx + x, radius)) {
                    continue;
                }
                const glm::vec3 q = centre(z * m_nx + x);
                if (const float d = flat(p, q); d < best) {
                    best = d;
                    found = q;
                }
            }
        }
    }
    return found;
}

int NavGrid::snap(glm::vec3& p, float radius) const {
    const std::optional<glm::vec3> q = nearest(p, radius, std::max(2.0f, radius + 2.0f * m_cfg.cell));
    if (!q) {
        return -1;
    }
    p = *q;
    return cellAt(p.x, p.z);
}

std::vector<glm::vec3> NavGrid::findPath(glm::vec3 from, glm::vec3 to, float radius,
                                         int maxExpanded) const {
    settle();
    const int start = snap(from, radius), goal = snap(to, radius);
    if (start < 0 || goal < 0) {
        return {};
    }
    if (line(from, to, radius, radius + kRoomy)) {
        return {from, to};
    }

    const int gx = goal % m_nx, gz = goal / m_nx;
    const float cell = m_cfg.cell;
    if (++m_stamp == 0) {
        std::fill(m_seen.begin(), m_seen.end(), 0u);
        m_stamp = 1;
    }
    m_open.clear();
    m_seen[start] = m_stamp;
    m_cost[start] = 0.0f;
    m_parent[start] = -1;
    m_open.push_back({octile(start % m_nx, start / m_nx, gx, gz) * cell, start});

    bool found = false;
    std::array<int, 8> next{};
    for (int expanded = 0; !m_open.empty() && expanded < maxExpanded;) {
        std::pop_heap(m_open.begin(), m_open.end(), kLater);
        const Open top = m_open.back();
        m_open.pop_back();
        const int c = top.cell;
        if (top.key > m_cost[c] + octile(c % m_nx, c / m_nx, gx, gz) * cell + 1e-3f) {
            continue; // an older, dearer entry
        }
        if (c == goal) {
            found = true;
            break;
        }
        ++expanded;
        neighbours(c, radius, next);
        for (int d = 0; d < 8; ++d) {
            const int q = next[d];
            if (q < 0) {
                continue;
            }
            const float tight = std::max(0.0f, radius + kRoomy - m_clear[q]);
            const float g = m_cost[c] + cell * (d < 4 ? 1.0f : kDiag) * (1.0f + kShy * tight);
            if (m_seen[q] != m_stamp || g < m_cost[q]) {
                m_seen[q] = m_stamp;
                m_cost[q] = g;
                m_parent[q] = c;
                m_open.push_back({g + octile(q % m_nx, q / m_nx, gx, gz) * cell, q});
                std::push_heap(m_open.begin(), m_open.end(), kLater);
            }
        }
    }
    if (!found) {
        return {};
    }

    m_route.clear();
    for (int c = goal; c >= 0; c = m_parent[c]) {
        m_route.push_back(c);
    }
    std::reverse(m_route.begin(), m_route.end());

    // Pull tight: from each kept point go to the farthest one seen straight,
    // never closer to the walls than the piece of route it replaces.
    const auto point = [&](std::size_t i) {
        return i == 0 ? from : i + 1 >= m_route.size() ? to : centre(m_route[i]);
    };
    std::vector<glm::vec3> path{from};
    const std::size_t last = m_route.size() > 1 ? m_route.size() - 1 : 1;
    for (std::size_t i = 0; i < last;) {
        std::size_t best = i + 1;
        float minClear = std::min(radius + kRoomy, m_clear[m_route[i]]);
        for (std::size_t j = i + 1, misses = 0; j <= last && misses < 24; ++j) {
            if (j < m_route.size()) {
                minClear = std::min(minClear, m_clear[m_route[j]]);
            }
            if (line(point(i), point(j), radius, minClear)) {
                best = j;
                misses = 0;
            } else {
                ++misses;
            }
        }
        path.push_back(point(best));
        i = best;
    }
    return path;
}

std::optional<glm::vec3> NavGrid::randomNear(glm::vec3 p, float rMin, float rMax, float radius,
                                             uint32_t& seed) const {
    settle();
    if (!built()) {
        return std::nullopt;
    }
    const auto roll = [&seed]() { // xorshift32
        seed = seed ? seed : 0x9e3779b9u;
        seed ^= seed << 13;
        seed ^= seed >> 17;
        seed ^= seed << 5;
        return static_cast<float>(seed >> 8) / 16777216.0f;
    };
    rMax = std::max(rMax, rMin);
    int searches = 0;
    for (int i = 0; i < 24; ++i) {
        const float a = roll() * 6.2831853f;
        const float r = std::sqrt(rMin * rMin + roll() * (rMax * rMax - rMin * rMin));
        glm::vec3 q{p.x + std::cos(a) * r, p.y, p.z + std::sin(a) * r};
        const int c = cellAt(q.x, q.z);
        if (c < 0 || !passable(c, radius)) {
            continue;
        }
        q.y = height(q.x, q.z).value_or(m_height[c]);
        if (line(p, q, radius, 0.0f) ||
            (searches++ < 4 && !findPath(p, q, radius, 4000).empty())) {
            return q;
        }
    }
    return std::nullopt;
}

std::optional<float> NavGrid::height(float x, float z) const {
    const int own = cellAt(x, z);
    if (own < 0 || !m_ground[own]) {
        return std::nullopt;
    }
    const float u = (x - m_cfg.min.x) / m_cfg.cell - 0.5f, v = (z - m_cfg.min.y) / m_cfg.cell - 0.5f;
    const int x0 = static_cast<int>(std::floor(u)), z0 = static_cast<int>(std::floor(v));
    const float fu = u - static_cast<float>(x0), fv = v - static_cast<float>(z0);
    const float base = m_height[own];
    const auto at = [&](int cx, int cz) {
        const int c = std::clamp(cz, 0, m_nz - 1) * m_nx + std::clamp(cx, 0, m_nx - 1);
        // Across a wall or a drop the neighbour says nothing about this ground.
        return m_ground[c] && std::abs(m_height[c] - base) <= m_cfg.cell * 1.5f ? m_height[c] : base;
    };
    const float a = at(x0, z0) + (at(x0 + 1, z0) - at(x0, z0)) * fu;
    const float b = at(x0, z0 + 1) + (at(x0 + 1, z0 + 1) - at(x0, z0 + 1)) * fu;
    return a + (b - a) * fv;
}

// Dijkstra outward from the goal, over free cells inside range.
void NavGrid::flowTo(glm::vec3 goal, float range, float radius) {
    settle();
    m_range = 0.0f;
    const int start = snap(goal, radius);
    if (start < 0 || range <= 0.0f) {
        return;
    }
    m_goal = goal;
    m_range = range;
    if (++m_flowStamp == 0) {
        std::fill(m_flowSeen.begin(), m_flowSeen.end(), 0u);
        m_flowStamp = 1;
    }
    const float cell = m_cfg.cell, limit = range * 2.0f; // room for a way round
    const int gx = start % m_nx, gz = start / m_nx;
    const int reach = static_cast<int>(range / cell) + 1;
    m_flowOpen.clear();
    m_flowSeen[start] = m_flowStamp;
    m_flow[start] = 0.0f;
    m_flowOpen.push_back({0.0f, start});
    std::array<int, 8> next{};
    while (!m_flowOpen.empty()) {
        std::pop_heap(m_flowOpen.begin(), m_flowOpen.end(), kLater);
        const Open top = m_flowOpen.back();
        m_flowOpen.pop_back();
        const int c = top.cell;
        if (top.key > m_flow[c]) {
            continue;
        }
        neighbours(c, radius, next);
        for (int d = 0; d < 8; ++d) {
            const int q = next[d];
            if (q < 0) {
                continue;
            }
            const int dx = q % m_nx - gx, dz = q / m_nx - gz;
            if (dx * dx + dz * dz > reach * reach) {
                continue;
            }
            const float tight = std::max(0.0f, radius + kRoomy - m_clear[q]);
            const float g = m_flow[c] + cell * (d < 4 ? 1.0f : kDiag) * (1.0f + kShy * tight);
            if (g <= limit && (m_flowSeen[q] != m_flowStamp || g < m_flow[q])) {
                m_flowSeen[q] = m_flowStamp;
                m_flow[q] = g;
                m_flowOpen.push_back({g, q});
                std::push_heap(m_flowOpen.begin(), m_flowOpen.end(), kLater);
            }
        }
    }
}

glm::vec3 NavGrid::flowDir(glm::vec3 p, float radius) const {
    settle();
    const glm::vec3 none{0.0f};
    const int here = built() ? cellAt(p.x, p.z) : -1;
    if (here < 0 || m_range <= 0.0f) {
        return none;
    }
    const auto toward = [&](glm::vec3 q) {
        const glm::vec3 d{q.x - p.x, 0.0f, q.z - p.z};
        const float len = glm::length(d);
        return len > 0.05f ? d / len : none;
    };
    if (flat(p, m_goal) <= m_range && line(p, m_goal, radius, 0.0f)) {
        return toward(m_goal);
    }
    const auto known = [&](int c) { return m_flowSeen[c] == m_flowStamp; };
    const auto downhill = [&](int c, float walker) {
        int best = -1;
        float low = known(c) ? m_flow[c] : std::numeric_limits<float>::max();
        for (int d = 0; d < 8; ++d) {
            // From a cell the walker does not fit (pressed to a wall) any
            // joined neighbour that it does fit will do.
            const int q = step(c, d, walker);
            if (q >= 0 && known(q) && m_flow[q] < low) {
                low = m_flow[q];
                best = q;
            }
        }
        return best;
    };
    int next = downhill(here, radius);
    if (next < 0) {
        const std::optional<glm::vec3> out = nearest(p, radius, 2.0f);
        return out ? toward(*out) : none;
    }
    // Aim a few cells ahead while the way there is straight, so that walkers
    // do not zigzag from cell to cell.
    glm::vec3 aim = centre(next);
    for (int i = 0; i < 6; ++i) {
        next = downhill(next, radius);
        if (next < 0 || !line(p, centre(next), radius, 0.0f)) {
            break;
        }
        aim = centre(next);
    }
    return toward(aim);
}

} // namespace forge::nav
