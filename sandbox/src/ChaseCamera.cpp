// sandbox/src/ChaseCamera.cpp - see ChaseCamera.hpp.
#include "ChaseCamera.hpp"

#include "forge/physics/PhysicsWorld.hpp"

#include <algorithm>
#include <cmath>

namespace sandbox {

namespace {
float toward(float halfLife, float dt) { return 1.0f - std::exp2(-dt / halfLife); }
constexpr float kBall = 0.19f; // as thick as the near plane is wide: no wall is ever cut open
} // namespace

void ChaseCamera::update(const ChaseInput& in, forge::Camera& camera) {
    const float dt = in.dt;
    const glm::vec3 up(0.0f, 1.0f, 0.0f);
    const glm::vec3 look = glm::normalize(in.look);
    glm::vec3 right = glm::cross(look, up);
    right = glm::length(right) > 1e-3f ? glm::normalize(right) : glm::vec3(1.0f, 0.0f, 0.0f);

    const glm::vec3 flat{in.velocity.x, 0.0f, in.velocity.z};
    const glm::vec3 lead = flat * (in.aims ? 0.0f : 0.055f);
    const float wanted = in.aims ? 2.05f : in.fights ? 3.7f : 3.1f + 0.35f * in.sprint;
    const float side = in.aims ? 0.60f : in.fights ? 0.78f : 0.45f;
    const float high = in.fights ? 0.42f : 0.12f;
    const float wide = 60.0f + 6.0f * in.sprint - (in.aims ? 9.0f : 0.0f);
    if (m_fresh || glm::length(in.head - m_pivot) > 3.5f) {
        m_fresh = false;
        m_pivot = in.head;
        m_lead = lead;
        m_length = m_wanted = wanted;
        m_side = side;
        m_high = high;
        m_wide = wide;
        m_kick = m_kickSpeed = glm::vec3(0.0f);
        if (m_rises) {
            m_rises = false;
            m_length = 0.25f;
            m_side = m_high = 0.0f;
            m_wide = 60.0f;
        }
    }
    m_pivot += in.ride * dt; // (in a moving cabin the camera moves with it, and does not trail)
    const float level = toward(0.035f, dt);
    m_pivot.x += (in.head.x - m_pivot.x) * level;
    m_pivot.z += (in.head.z - m_pivot.z) * level;
    // Up and down it lags, but never so far that a fall leaves the picture.
    m_pivot.y += (in.head.y - m_pivot.y) * toward(0.10f, dt);
    m_pivot.y = std::clamp(m_pivot.y, in.head.y - 0.7f, in.head.y + 0.7f);
    m_lead += (lead - m_lead) * toward(0.28f, dt);
    m_wanted += (wanted - m_wanted) * toward(0.12f, dt);
    m_side += (side - m_side) * toward(in.aims ? 0.10f : 0.25f, dt);
    m_high += (high - m_high) * toward(0.25f, dt);
    m_wide += (wide - m_wide) * toward(0.12f, dt);

    // The way out to the shoulder, then back.
    const glm::vec3 pivot = m_pivot + m_lead + up * m_high;
    float out = m_side;
    if (const auto hit = m_physics.sphereCast(pivot, right, kBall, m_side)) {
        out = std::max(hit->distance - 0.02f, 0.0f);
    }
    const glm::vec3 shoulder = pivot + right * out;
    float room = m_wanted;
    if (const auto hit = m_physics.sphereCast(shoulder, -look, kBall, m_wanted)) {
        room = std::max(hit->distance - 0.03f, 0.25f);
    }
    if (room < m_length - 0.01f) {
        // A thin thing (a trunk, a post) that only passes by: let it pass, unless we would
        // stand IN something.
        const glm::vec3 at = shoulder - look * m_length;
        const auto inside = m_physics.sphereCast(at, up, kBall * 0.8f, 0.01f);
        // Right before the lens even a thin post is all one sees: past it at once.
        const bool covers = m_length - room < 0.9f;
        m_blocked += dt;
        if (inside || covers || m_blocked > 0.16f) {
            m_length += (room - m_length) * (inside || covers ? 1.0f : toward(0.03f, dt));
        }
    } else {
        m_blocked = 0.0f;
        m_length += (room - m_length) * toward(room > m_length ? 0.22f : 0.05f, dt);
    }

    for (float left = std::min(dt, 0.1f); left > 0.0f; left -= 1.0f / 240.0f) {
        const float h = std::min(left, 1.0f / 240.0f);
        m_kickSpeed -= (m_kick * 260.0f + m_kickSpeed * 24.0f) * h;
        m_kick += m_kickSpeed * h;
    }
    camera.position = shoulder - look * m_length + m_kick;
    camera.target = camera.position + look;
    camera.fovYDegrees = m_wide;
}

} // namespace sandbox
