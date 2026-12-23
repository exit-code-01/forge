// sandbox/src/Mobs.hpp - machines that walk by themselves (ADR-046).
//
// The script decides where one wants to go (forge.mob.go) and what it does; this keeps it on
// the ground, out of walls and of each other, turns it, throws it about, and moves its legs.
// Legs are no clips: every foot stands where it was put until the body has left it behind,
// then swings to where it will be needed. So nothing slides, on any ground.
#pragma once

#include "forge/anim/Skeleton.hpp"
#include "forge/physics/PhysicsWorld.hpp"
#include "forge/scripting/Value.hpp"

#include <glm/glm.hpp>
#include <glm/gtc/quaternion.hpp>

#include <functional>
#include <optional>
#include <string>
#include <vector>

namespace sandbox {

class Mobs {
public:
    // What the host does for us: an entity's animator, and its place in the picture.
    struct Host {
        std::function<forge::anim::Animator*(const std::string&)> animator;
        std::function<void(const std::string&, const glm::vec3& at, const glm::vec3& eulerDeg)> place;
        std::function<forge::BodyId()> held; // what the player carries: it strikes nobody
    };
    struct Event {
        std::string kind; // "step", "struck", "landed"
        std::string mob;
        glm::vec3 at{0.0f};
        glm::vec3 way{0.0f}; // struck: the thing's velocity
        float force = 0.0f;  // step: size of the machine; struck: speed * mass^(1/3)
        uint32_t body = 0;
    };

    Mobs(forge::PhysicsWorld& physics, Host host) : m_physics(physics), m_host(std::move(host)) {}

    bool add(const std::string& name, const forge::Table& desc);
    void remove(const std::string& name);
    void clear();
    void update(float dt, const glm::vec3& playerFeet);

    void go(const std::string& name, const glm::vec3& velocity);
    void face(const std::string& name, std::optional<float> yawDeg);
    void shove(const std::string& name, const glm::vec3& velocity); // a push that dies away
    void leap(const std::string& name, const glm::vec3& velocity);  // off the ground, ballistic
    void warp(const std::string& name, const glm::vec3& feet, float yawDeg);
    void crouch(const std::string& name, float metres); // the body lower (a wind-up), eased
    [[nodiscard]] forge::Value state(const std::string& name) const;
    [[nodiscard]] std::vector<Event> takeEvents() { return std::exchange(m_events, {}); }
    [[nodiscard]] size_t count() const { return m_mobs.size(); }

private:
    struct Leg {
        int32_t limb = -1;
        glm::vec3 home{0.0f}; // where it stands under a resting body, model space
        int group = 0;        // legs of one group swing together
        float sole = 0.0f;    // the end joint's height over the ground
        glm::vec3 planted{0.0f}, from{0.0f}, to{0.0f};
        glm::vec3 normal{0.0f, 1.0f, 0.0f};
        float swing = 1.0f; // 1 = standing
        float since = 0.0f; // time on the ground
    };
    struct Mob {
        std::string name;
        float radius = 0.4f, height = 0.9f;
        float grip = 14.0f, turn = 6.0f; // m/s^2, rad/s
        float weight = 1.0f;             // shoves count by 1 / weight
        float stepTime = 0.22f, stepLift = 0.12f, stepReach = 0.30f;
        float bob = 1.0f;
        glm::vec3 feet{0.0f}, velocity{0.0f}, wish{0.0f}, shove{0.0f};
        float yaw = 0.0f, yawSpeed = 0.0f;
        std::optional<float> face;
        bool flying = false;
        float fall = 0.0f;
        glm::vec3 ground{0.0f, 1.0f, 0.0f};
        std::vector<Leg> legs;
        int32_t root = -1, body = -1;
        float crouch = 0.0f, crouchTo = 0.0f, sag = 0.0f, sagSpeed = 0.0f;
        glm::vec2 tilt{0.0f}, tiltSpeed{0.0f};
        glm::vec3 lastVelocity{0.0f};
        forge::BodyId walker{};
        std::vector<std::pair<uint32_t, float>> struckBy; // body, seconds until it may again
    };
    Mob* find(const std::string& name);
    [[nodiscard]] const Mob* find(const std::string& name) const;
    void move(Mob& m, float dt, const glm::vec3& playerFeet);
    void legs(Mob& m, float dt);
    [[nodiscard]] glm::mat4 world(const Mob& m) const;
    [[nodiscard]] std::optional<forge::PhysicsWorld::RaycastHit> floorUnder(const glm::vec3& at,
                                                                            float up,
                                                                            float down) const;

    forge::PhysicsWorld& m_physics;
    Host m_host;
    std::vector<Mob> m_mobs;
    std::vector<Event> m_events;
};

} // namespace sandbox
