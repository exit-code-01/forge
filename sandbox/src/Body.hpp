// sandbox/src/Body.hpp - UNIT-7 seen from outside (ADR-046).
//
// Turns what the character controller does (position, velocity, on the ground or not) into a
// body that looks as if IT did it: gait by speed and direction at one shared phase, leaning,
// head and chest toward where one looks, feet on the real ground, landings. Scripts lay actions
// over that (forge.body.*): a blow, a dodge, a throw. Which blow and when is theirs to decide.
#pragma once

#include "forge/anim/Skeleton.hpp"
#include "forge/scripting/Value.hpp"

#include <glm/glm.hpp>

#include <optional>
#include <string>
#include <unordered_map>

namespace forge {
class PhysicsWorld;
}

namespace sandbox {

struct BodyInput {
    float dt = 0.0f;
    glm::vec3 feet{0.0f};     // under the capsule
    glm::vec3 velocity{0.0f}; // what the controller really does
    bool grounded = true;
    bool jumped = false;    // this frame
    float landing = 0.0f;   // m/s of the fall that ended this frame, else 0
    float lookYaw = 0.0f;   // radians, 0 = -z, as the player's
    float lookPitch = 0.0f; // radians, up is positive
    bool faces = false;     // turn to where one looks (aiming, guarding), not to where one goes
    bool fights = false; // stands ready instead of at ease
    bool carries = false;
    glm::vec3 carried{0.0f}; // what the glove holds
};

class Body {
public:
    explicit Body(const forge::PhysicsWorld& physics) : m_physics(physics) {}

    void setClips(const forge::Table& clips); // assets/scripts/body_clips.lua
    void update(const BodyInput& in, forge::anim::Animator& a);
    void unbind() { m_bound = false; } // the animator is another one now
    void warp(float lookYaw); // after a jump of the player elsewhere: nothing to ease

    // One action. `over`: on the upper body only, the legs go on. Otherwise it takes the
    // whole body, its travel moves the player, and walking counts by `walk` (0..1).
    struct Action {
        std::string clip;
        bool over = false;
        bool loop = false;
        float speed = 1.0f;
        float fade = 0.12f;
        float walk = 0.0f;
        std::optional<float> turnTo;       // look yaw (radians) to have at the end of `aim` seconds
        glm::vec3 slide{0.0f};             // metres (world) on top of the clip's own travel...
        float aim = 0.12f;                 // ...within this time
        float travel = 1.0f;               // the clip's own way, times this
    };
    bool act(const Action& action, forge::anim::Animator& a);
    void stop(forge::anim::Animator& a, float fade = 0.18f);
    [[nodiscard]] bool acting() const { return !m_action.clip.empty(); }
    [[nodiscard]] const std::string& clip() const { return m_action.clip; }
    [[nodiscard]] float clipTime() const { return m_actionTime; }

    // A blow taken: from where (world), how hard (1 = a good knock).
    void hit(const glm::vec3& direction, float strength, forge::anim::Animator& a);

    // For the controller.
    [[nodiscard]] glm::vec3 push() const { return m_push; }     // m/s, this frame
    [[nodiscard]] float walk() const { return m_walk; }         // share of the wished speed
    [[nodiscard]] float yaw() const { return m_yaw; }           // the body's, as a look yaw
    [[nodiscard]] float modelYawDeg() const { return 180.0f - glm::degrees(m_yaw); }
    [[nodiscard]] int stepsTaken() { return std::exchange(m_steps, 0); }
    // A bone in the world, after update.
    [[nodiscard]] glm::vec3 bone(const std::string& name, const forge::anim::Animator& a) const;
    [[nodiscard]] glm::mat4 world() const;

private:
    struct Clip {
        float len = 1.0f;
        float speed = 0.0f;
    };
    struct Foot {
        int32_t limb = -1;
        float lift = 0.0f; // smoothed, of the ground under it over the capsule's foot
        glm::vec3 normal{0.0f, 1.0f, 0.0f};
    };
    void bind(forge::anim::Animator& a);
    void gait(const BodyInput& in, forge::anim::Animator& a);
    void feet(const BodyInput& in, forge::anim::Animator& a);
    [[nodiscard]] Clip clipOf(const char* name, float len, float speed) const;

    const forge::PhysicsWorld& m_physics;
    std::unordered_map<std::string, Clip> m_clips;
    bool m_bound = false;
    int32_t m_root = -1, m_hips = -1, m_spine = -1, m_chest = -1, m_head = -1, m_arm = -1;
    int32_t m_handLimb = -1;
    Foot m_foot[2];
    float m_sole = 0.0f; // height of the ankle over the ground in the standing pose

    float m_yaw = 0.0f, m_turnSpeed = 0.0f;
    glm::vec3 m_feet{0.0f};
    glm::vec3 m_lastVelocity{0.0f};
    glm::vec2 m_lean{0.0f}, m_leanSpeed{0.0f}; // forward, sideways (radians)
    float m_lookYaw = 0.0f, m_lookPitch = 0.0f, m_lookWeight = 0.0f;
    float m_sink = 0.0f; // the hips follow the lower foot
    float m_planted = 1.0f;
    float m_air = 0.0f;
    bool m_flying = false;
    float m_carry = 0.0f;
    float m_lastPhase = 0.0f;
    bool m_ready = false; // the fighting stance is the one in the gait
    int m_steps = 0;

    Action m_action;
    float m_actionTime = 0.0f;
    float m_actionLength = 0.0f;
    glm::vec3 m_push{0.0f};
    float m_walk = 1.0f;
};

} // namespace sandbox
