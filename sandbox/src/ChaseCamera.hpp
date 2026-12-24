// sandbox/src/ChaseCamera.hpp - the view over UNIT-7's shoulder (ADR-046).
//
// The mouse turns it, nothing else does. It hangs behind the head on a soft line: quick
// sideways, slow up and down (steps do not shake it); out of walls at once, back out slowly.
#pragma once

#include "forge/renderer/Renderer.hpp"

#include <glm/glm.hpp>

#include <optional>

namespace forge {
class PhysicsWorld;
}

namespace sandbox {

struct ChaseInput {
    float dt = 0.0f;
    glm::vec3 head{0.0f};
    glm::vec3 look{0.0f, 0.0f, -1.0f}; // where the player looks
    glm::vec3 velocity{0.0f}; // its own; what carries it (a cabin) is `ride`
    glm::vec3 ride{0.0f};
    float sprint = 0.0f; // 0..1
    bool aims = false;   // closer, over the shoulder
    bool fights = false; // a little further back
};

class ChaseCamera {
public:
    explicit ChaseCamera(const forge::PhysicsWorld& physics) : m_physics(physics) {}
    void cut() { m_fresh = true; }               // the next frame starts in place
    void rise() { m_fresh = m_rises = true; }    // ... or in the eyes, and glides back from there
    void kick(const glm::vec3& push) { m_kickSpeed += push; } // a blow: m/s, world
    void update(const ChaseInput& in, forge::Camera& camera);
    // From the player's depth on: what the crosshair ray starts from.
    [[nodiscard]] float boom() const { return m_length; }

private:
    const forge::PhysicsWorld& m_physics;
    bool m_fresh = true;
    bool m_rises = false;
    glm::vec3 m_pivot{0.0f};
    glm::vec3 m_lead{0.0f};
    glm::vec3 m_kick{0.0f}, m_kickSpeed{0.0f};
    float m_length = 3.1f;  // as it is
    float m_wanted = 3.1f;  // as it would be in the open, eased between the moods
    float m_side = 0.45f;
    float m_high = 0.12f; // over the head: more in a fight, one looks past oneself at the other
    float m_wide = 60.0f;
    float m_blocked = 0.0f; // seconds something has stood in between
};

} // namespace sandbox
