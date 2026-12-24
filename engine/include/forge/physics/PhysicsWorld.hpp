// engine/include/forge/physics/PhysicsWorld.hpp
//
// The physics simulation: a parallel world of shapes, masses, and velocities
// that advances in FIXED 1/60s ticks (variable steps make collision response
// non-deterministic and springy — the accumulator in update() converts messy
// frame times into clean ticks). Rendering subscribes: ask bodyTransform()
// where things ended up, hand the matrices to the Renderer.
//
// Jolt is an IMPLEMENTATION DETAIL (pimpl, PRIVATE link) — the same seam
// discipline as GLFW behind Window and Vulkan behind Renderer. Consumers see
// glm types and opaque handles, nothing else.
//
// Units: meters, kilograms, seconds, Y-up — matching the renderer exactly.
// THREADING: all calls main-thread; Jolt parallelizes INTERNALLY via its
// own job system. Cross-system threading is a P8+ conversation.

#pragma once

#include <glm/gtc/quaternion.hpp>
#include <glm/mat4x4.hpp>
#include <glm/vec3.hpp>

#include <cstdint>
#include <memory>
#include <optional>
#include <vector>

namespace forge {

enum class BodyType {
    Static,   // infinite mass, never moves: floors, walls
    Dynamic,  // simulated: gravity, collisions, impulses
    Kinematic // scripted motion that PUSHES: platforms, lifts (moveKinematic)
};

// Full box description (the positional addBox overload covers the common
// case). friction 0..1; lockRotation keeps a dynamic box axis-aligned
// (prism cubes, batteries that must stay upright).
struct BoxDesc {
    glm::vec3 halfExtents{0.5f};
    glm::vec3 position{0.0f};
    BodyType type = BodyType::Static;
    float restitution = 0.3f;
    float friction = 0.5f;
    float density = 1000.0f; // kg/m^3, dynamic only
    bool lockRotation = false;
    float yawDeg = 0.0f; // initial rotation about +Y (ADR-032 spawn opts.yaw)
    std::optional<glm::quat> rotation; // any initial rotation, in place of yawDeg
};

// Opaque body handle (index + generation packed inside, so stale handles
// are detectable by the backend — same philosophy as ecs::Entity).
struct BodyId {
    uint32_t value = 0;
};

class PhysicsWorld {
public:
    PhysicsWorld();
    ~PhysicsWorld();

    PhysicsWorld(const PhysicsWorld&) = delete;
    PhysicsWorld& operator=(const PhysicsWorld&) = delete;
    PhysicsWorld(PhysicsWorld&&) = delete;
    PhysicsWorld& operator=(PhysicsWorld&&) = delete;

    // Box collider. halfExtents in meters; restitution 0 = clay, 1 = superball.
    BodyId addBox(const glm::vec3& halfExtents, const glm::vec3& position, BodyType type,
                  float restitution = 0.3f);
    BodyId addBox(const BoxDesc& desc);

    // STATIC triangle-mesh collider (ADR-032): terrain, cliffs, ramps. CCW
    // triangles (front = the side they face; simulation is one-sided, the
    // character also blocks on back faces). `scale` is baked into the
    // vertices (non-uniform is fine); the body sits at position/rotation.
    // Coincident vertices are welded so internal edges between triangles
    // (and between merged model parts) never catch a sliding character or
    // crate. Removal is removeBody(); raycasts see it like any static body.
    // nullopt (logged) when the mesh has no usable triangles.
    [[nodiscard]] std::optional<BodyId>
    createStaticMesh(const std::vector<glm::vec3>& vertices, const std::vector<uint32_t>& indices,
                     const glm::vec3& position, const glm::quat& rotation,
                     const glm::vec3& scale = glm::vec3(1.0f), float friction = 0.5f,
                     float restitution = 0.3f);

    // Kinematic platforms (closes the ADR-020 gap): request a position; the
    // body SWEEPS there over the next simulated ticks with a real velocity,
    // so riders are carried and obstacles pushed instead of tunnelled.
    // Call every frame with the animated target. No-op for other body types.
    void moveKinematic(BodyId id, const glm::vec3& targetPosition);
    [[nodiscard]] BodyType bodyType(BodyId id) const;

    // Advance the simulation by a frame's worth of real time. Internally
    // steps at a fixed 60 Hz; dt is clamped so a debugger pause can't cause
    // a catch-up death spiral.
    void update(float dtSeconds);

    // Where the body ended up: rotation + translation, ready for drawFrame().
    // Scale is NOT included — physics bodies are rigid; scale your mesh.
    [[nodiscard]] glm::mat4 bodyTransform(BodyId id) const;
    // The pose to DRAW (ADR-036): interpolated between the last two fixed
    // ticks by the time left in the accumulator, so a frame rendered between
    // ticks (anything above 60 fps) shows a moving body between them instead
    // of stepping at 60 Hz. One tick behind the simulation: gameplay keeps
    // reading bodyTransform. A body teleported since the last tick, or asleep
    // through it, draws where it is.
    [[nodiscard]] glm::mat4 renderTransform(BodyId id) const;

    // Instant velocity change, mass-independent (demo/gameplay kicks).
    // Wakes the body if it was sleeping.
    void addLinearVelocity(BodyId id, const glm::vec3& velocity);

    // Editor move: set position directly, clearing velocities (a dragged
    // object should not remember it was falling). Rotation is preserved.
    // Works on static bodies too (colliders follow editor placement).
    void teleport(BodyId id, const glm::vec3& position);

    // ---- VAULT week 1 additions (flagged ENGINE GAPs, kept minimal) ----

    // Gravity-glove support: hard-set velocity (mass-independent spring
    // carry, throws) and "what is the crosshair pointing at".
    void setLinearVelocity(BodyId id, const glm::vec3& velocity);
    [[nodiscard]] glm::vec3 linearVelocity(BodyId id) const;

    struct RaycastHit {
        BodyId body{};
        float distance = 0.0f; // meters along the (normalized) direction
        glm::vec3 normal{0.0f, 1.0f, 0.0f}; // of the surface; sphereCast and raycastSurface set it
    };
    // ignoreDynamic: see only static and kinematic bodies (walls, doors,
    // panes): "is this path blocked by the level?" past loose props.
    [[nodiscard]] std::optional<RaycastHit> raycast(const glm::vec3& origin,
                                                    const glm::vec3& direction, float maxDistance,
                                                    bool ignoreDynamic = false) const;

    // The same with the surface's normal (feet on a slope, sparks off a wall).
    [[nodiscard]] std::optional<RaycastHit> raycastSurface(const glm::vec3& origin,
                                                           const glm::vec3& direction,
                                                           float maxDistance,
                                                           bool ignoreDynamic = false) const;
    // A ball sent along a line: how far does it get? distance = 0 when it starts inside
    // something. For cameras and for whatever has a width.
    [[nodiscard]] std::optional<RaycastHit> sphereCast(const glm::vec3& origin,
                                                       const glm::vec3& direction, float radius,
                                                       float maxDistance,
                                                       bool ignoreDynamic = true) const;
    // An upright capsule that is moved from outside (moveKinematic): a machine that walks. It
    // stops the player and shoves loose things; rays that ignore dynamics see it too, unless
    // `ghost` (then only the player and loose things feel it).
    BodyId addWalker(const glm::vec3& center, float radius, float cylinderHalfHeight,
                     bool ghost = true);
    // A post that never moves (a tree's trunk): an upright capsule.
    BodyId addPillar(const glm::vec3& center, float radius, float cylinderHalfHeight);
    // After adding thousands of bodies at once: sorts the tree every query walks. Slow; at loading.
    void settle();
    // Ground from a grid of heights, `count` x `count` samples `cell` metres apart, the first at
    // `corner` (y is added to each), rows along +z. A sample at or below kNoGround is a hole.
    static constexpr float kNoGround = -10000.0f;
    BodyId addHeightField(const std::vector<float>& heights, uint32_t count, float cell,
                          const glm::vec3& corner, float friction = 0.7f);
    // Dynamic bodies faster than `speed` that touch the ball: what was thrown at somebody.
    [[nodiscard]] std::vector<BodyId> fastBodiesNear(const glm::vec3& center, float radius,
                                                     float speed) const;
    [[nodiscard]] float mass(BodyId id) const; // kg; 0 for what does not move by itself
    // Tumbling, for things that fly apart. Dynamic bodies only.
    void setAngularVelocity(BodyId id, const glm::vec3& radiansPerSecond);

    // Week 2 (glass): remove a body permanently. The caller owns forgetting
    // the handle — using it afterward is a stale-handle bug by definition.
    void removeBody(BodyId id);

    // THE character controller (Jolt CharacterVirtual): capsule centered at
    // `position`, total height = 2*(cylinderHalfHeight + radius). Exactly
    // one — VAULT has one player; a roster is a later design conversation.
    void createCharacter(const glm::vec3& position, float radius, float cylinderHalfHeight);
    // Per frame: horizontal velocity (y ignored; gravity/jump handled
    // internally), jump edge, real frame dt. Walks steps up to ~0.35 m.
    // Returns true on the frame a jump actually launched (coyote time lets a
    // jump fire up to ~0.1 s after walking off a ledge). The character rides
    // moving ground (kinematic platforms) and takes the one-frame external
    // velocity set by pushCharacter (conveyors, fans).
    // horizontalVelocity is what the player asks for; the body gets there
    // within a few frames on the ground and slowly in the air, where it keeps
    // its momentum (and that of the platform it left). jumpHeld: letting go on
    // the way up makes a lower jump.
    bool moveCharacter(const glm::vec3& horizontalVelocity, bool jump, float dtSeconds,
                       bool jumpHeld = true);
    // Extra velocity applied on the NEXT moveCharacter only (re-push per frame).
    void pushCharacter(const glm::vec3& velocity);
    [[nodiscard]] glm::vec3 characterVelocity() const;
    // The part of it that is the moving ground's (a lift, a cabin): no step of one's own.
    [[nodiscard]] glm::vec3 characterCarry() const;
    [[nodiscard]] glm::vec3 characterPosition() const; // capsule center
    [[nodiscard]] bool characterGrounded() const;
    // Respawn/checkpoint warp (VAULT week 6): hard-set the capsule center and
    // clear its velocity so the player doesn't inherit fall speed on respawn.
    void setCharacterPosition(const glm::vec3& position);

    // Week 2: DYNAMIC bodies (kinematic platforms excluded) whose bounds overlap an axis-aligned
    // box. The pressure-plate primitive: cheap broadphase query, main thread, no contact-listener
    // threading — polled from Lua each frame.
    [[nodiscard]] std::vector<BodyId> overlapBox(const glm::vec3& center,
                                                 const glm::vec3& halfExtents) const;

private:
    struct Impl;
    std::unique_ptr<Impl> m_impl;
};

} // namespace forge
