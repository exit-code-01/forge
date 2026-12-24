// engine/src/physics/PhysicsWorld.cpp
//
// The ONLY translation unit that includes Jolt. All of Jolt's init ceremony
// (allocator, factory, type registry, layer taxonomy) lives here, once.
#include "forge/physics/PhysicsWorld.hpp"
#include "forge/core/Log.hpp"

// Jolt.h must precede every other Jolt header — it defines the macros they need.
#include <Jolt/Jolt.h>

#include <Jolt/Core/Factory.h>
#include <Jolt/Core/JobSystemThreadPool.h>
#include <Jolt/Core/TempAllocator.h>
#include <Jolt/Physics/Body/Body.h>
#include <Jolt/Physics/Body/BodyCreationSettings.h>
#include <Jolt/Physics/Body/BodyInterface.h>
#include <Jolt/Physics/Body/BodyLock.h>
#include <Jolt/Physics/Character/CharacterVirtual.h>
#include <Jolt/Physics/Collision/BroadPhase/BroadPhaseQuery.h>
#include <Jolt/Physics/Collision/CastResult.h>
#include <Jolt/Physics/Collision/CollisionCollectorImpl.h>
#include <Jolt/Physics/Collision/RayCast.h>
#include <Jolt/Physics/Collision/ShapeCast.h>
#include <Jolt/Physics/Collision/Shape/BoxShape.h>
#include <Jolt/Physics/Collision/Shape/CapsuleShape.h>
#include <Jolt/Physics/Collision/Shape/HeightFieldShape.h>
#include <Jolt/Physics/Collision/Shape/MeshShape.h>
#include <Jolt/Physics/Collision/Shape/SphereShape.h>
#include <Jolt/Physics/PhysicsSettings.h>
#include <Jolt/Physics/PhysicsSystem.h>
#include <Jolt/RegisterTypes.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <memory>
#include <thread>
#include <unordered_map>

namespace forge {

namespace {

// Jolt's collision taxonomy: OBJECT layers are what bodies wear, BROADPHASE
// layers are how the acceleration structure buckets them. Two of each is the
// canonical minimum — the whole point is that static-vs-static pairs never
// even reach the narrow phase.
namespace layers {
constexpr JPH::ObjectLayer kNonMoving = 0;
constexpr JPH::ObjectLayer kMoving = 1;
} // namespace layers

namespace bp {
constexpr JPH::BroadPhaseLayer kNonMoving(0);
constexpr JPH::BroadPhaseLayer kMoving(1);
constexpr JPH::uint kCount = 2;
} // namespace bp

class BroadPhaseLayers final : public JPH::BroadPhaseLayerInterface {
public:
    [[nodiscard]] JPH::uint GetNumBroadPhaseLayers() const override { return bp::kCount; }
    [[nodiscard]] JPH::BroadPhaseLayer GetBroadPhaseLayer(JPH::ObjectLayer layer) const override {
        return layer == layers::kNonMoving ? bp::kNonMoving : bp::kMoving;
    }
#if defined(JPH_EXTERNAL_PROFILE) || defined(JPH_PROFILE_ENABLED)
    [[nodiscard]] const char* GetBroadPhaseLayerName(JPH::BroadPhaseLayer layer) const override {
        return layer == bp::kNonMoving ? "NON_MOVING" : "MOVING";
    }
#endif
};

class ObjectVsBroadPhaseFilter final : public JPH::ObjectVsBroadPhaseLayerFilter {
public:
    [[nodiscard]] bool ShouldCollide(JPH::ObjectLayer layer,
                                     JPH::BroadPhaseLayer bpLayer) const override {
        // Only static-vs-static is skipped.
        return layer == layers::kMoving || bpLayer == bp::kMoving;
    }
};

class ObjectLayerPairFilter final : public JPH::ObjectLayerPairFilter {
public:
    [[nodiscard]] bool ShouldCollide(JPH::ObjectLayer a, JPH::ObjectLayer b) const override {
        return a == layers::kMoving || b == layers::kMoving;
    }
};

// Process-wide Jolt globals, refcounted like GLFW in Window.cpp: first world
// initializes, last world tears down. Main-thread only by our own contract.
int s_joltRefCount = 0;

} // namespace

struct PhysicsWorld::Impl {
    // Declaration order matters: the filters must outlive the system.
    BroadPhaseLayers broadPhaseLayers;
    ObjectVsBroadPhaseFilter objectVsBroadPhase;
    ObjectLayerPairFilter objectPairFilter;
    std::unique_ptr<JPH::TempAllocatorImpl> tempAllocator;
    std::unique_ptr<JPH::JobSystemThreadPool> jobSystem;
    std::unique_ptr<JPH::PhysicsSystem> system;
    float accumulator = 0.0f;

    // VAULT week 1: the one player character (see header rationale).
    JPH::Ref<JPH::CharacterVirtual> character;
    float characterVerticalVelocity = 0.0f;
    float characterAirTime = 0.0f; // seconds since last grounded (coyote)
    bool characterJumped = false;  // a jump is in flight (no double coyote)
    glm::vec3 characterPush{0.0f}; // one-frame external velocity
    glm::vec3 characterLastVelocity{0.0f};
    glm::vec3 characterStride{0.0f}; // own horizontal velocity: what input has built up so far
    glm::vec3 characterCarry{0.0f};  // horizontal velocity of the ground last stood on

    // Kinematic targets: consumed tick by tick inside update().
    std::unordered_map<uint32_t, glm::vec3> kinematicTargets;

    // Render interpolation (ADR-036): every awake body's pose just before the
    // latest tick, and how far the accumulator is into the next one (0..1).
    struct Pose {
        JPH::RVec3 position;
        JPH::Quat rotation;
    };
    std::unordered_map<uint32_t, Pose> previousPose;
    JPH::BodyIDVector activeScratch;
    float renderAlpha = 1.0f;
};

PhysicsWorld::PhysicsWorld() : m_impl(std::make_unique<Impl>()) {
    if (s_joltRefCount++ == 0) {
        JPH::RegisterDefaultAllocator();
        JPH::Factory::sInstance = new JPH::Factory();
        JPH::RegisterTypes();
    }

    // 10 MiB scratch arena for the solver's per-step working set.
    m_impl->tempAllocator = std::make_unique<JPH::TempAllocatorImpl>(10 * 1024 * 1024);
    const auto hardware = std::thread::hardware_concurrency();
    const int workers = std::max(1, static_cast<int>(hardware) - 1); // leave main thread a core
    m_impl->jobSystem = std::make_unique<JPH::JobSystemThreadPool>(
        JPH::cMaxPhysicsJobs, JPH::cMaxPhysicsBarriers, workers);

    m_impl->system = std::make_unique<JPH::PhysicsSystem>();
    // Capacities sized for the demo era; these are hard caps, revisit at P10.
    m_impl->system->Init(16384, 0, 16384, 4096, m_impl->broadPhaseLayers, m_impl->objectVsBroadPhase,
                         m_impl->objectPairFilter);

    FORGE_INFO("physics: Jolt up, {} workers, gravity ({:.1f}, {:.1f}, {:.1f})", workers,
               m_impl->system->GetGravity().GetX(), m_impl->system->GetGravity().GetY(),
               m_impl->system->GetGravity().GetZ());
}

PhysicsWorld::~PhysicsWorld() {
    m_impl.reset(); // world (and its Jolt objects) die before the globals
    if (--s_joltRefCount == 0) {
        JPH::UnregisterTypes();
        delete JPH::Factory::sInstance;
        JPH::Factory::sInstance = nullptr;
    }
}

BodyId PhysicsWorld::addBox(const glm::vec3& halfExtents, const glm::vec3& position, BodyType type,
                            float restitution) {
    BoxDesc desc;
    desc.halfExtents = halfExtents;
    desc.position = position;
    desc.type = type;
    desc.restitution = restitution;
    return addBox(desc);
}

BodyId PhysicsWorld::addBox(const BoxDesc& desc) {
    const glm::vec3& halfExtents = desc.halfExtents;
    const bool isStatic = desc.type == BodyType::Static;
    // Convex radius (edge rounding for stable contacts) must fit inside the
    // box — thin slabs need it shrunk or BoxShape rejects them.
    const float minHalf = std::min({halfExtents.x, halfExtents.y, halfExtents.z});
    const float convexRadius = std::min(JPH::cDefaultConvexRadius, minHalf * 0.5f);

    JPH::EMotionType motion = JPH::EMotionType::Static;
    if (desc.type == BodyType::Dynamic) {
        motion = JPH::EMotionType::Dynamic;
    } else if (desc.type == BodyType::Kinematic) {
        motion = JPH::EMotionType::Kinematic;
    }
    JPH::Ref<JPH::BoxShape> shape =
        new JPH::BoxShape(JPH::Vec3(halfExtents.x, halfExtents.y, halfExtents.z), convexRadius);
    shape->SetDensity(desc.density);
    const JPH::Quat rotation =
        desc.rotation ? JPH::Quat(desc.rotation->x, desc.rotation->y, desc.rotation->z,
                                  desc.rotation->w)
                            .Normalized()
        : desc.yawDeg != 0.0f
            ? JPH::Quat::sRotation(JPH::Vec3::sAxisY(), JPH::DegreesToRadians(desc.yawDeg))
            : JPH::Quat::sIdentity();
    JPH::BodyCreationSettings settings(
        shape, JPH::RVec3(desc.position.x, desc.position.y, desc.position.z), rotation, motion,
        isStatic ? layers::kNonMoving : layers::kMoving);
    if (motion == JPH::EMotionType::Dynamic) {
        // Swept, not stepped: a thrown crate covers 0.4 m a tick, as much as a wall is thick.
        settings.mMotionQuality = JPH::EMotionQuality::LinearCast;
    }
    settings.mRestitution = desc.restitution;
    settings.mFriction = desc.friction;
    if (desc.lockRotation) {
        settings.mAllowedDOFs = JPH::EAllowedDOFs::TranslationX | JPH::EAllowedDOFs::TranslationY |
                                JPH::EAllowedDOFs::TranslationZ;
    }

    const JPH::BodyID id = m_impl->system->GetBodyInterface().CreateAndAddBody(
        settings, isStatic ? JPH::EActivation::DontActivate : JPH::EActivation::Activate);
    return {id.GetIndexAndSequenceNumber()};
}

std::optional<BodyId> PhysicsWorld::createStaticMesh(const std::vector<glm::vec3>& vertices,
                                                     const std::vector<uint32_t>& indices,
                                                     const glm::vec3& position,
                                                     const glm::quat& rotation,
                                                     const glm::vec3& scale, float friction,
                                                     float restitution) {
    // Weld coincident vertices (0.1 mm grid). Exported models duplicate a
    // vertex per face (flat shading, UV seams) and per part; Jolt only
    // finds a mesh's INACTIVE internal edges through shared indices, and an
    // active internal edge is exactly the "character trips on a flat seam"
    // ghost contact.
    struct KeyHash {
        size_t operator()(const std::array<int64_t, 3>& k) const noexcept {
            const auto h = [](int64_t v) { return std::hash<int64_t>{}(v); };
            return h(k[0]) ^ (h(k[1]) * 0x9E3779B97F4A7C15ULL) ^ (h(k[2]) * 0xC2B2AE3D27D4EB4FULL);
        }
    };
    std::unordered_map<std::array<int64_t, 3>, uint32_t, KeyHash> welded;
    welded.reserve(vertices.size());
    JPH::VertexList joltVertices;
    std::vector<uint32_t> remap(vertices.size(), 0);
    for (size_t i = 0; i < vertices.size(); ++i) {
        const glm::vec3 p = vertices[i] * scale;
        const std::array<int64_t, 3> key{std::llround(static_cast<double>(p.x) * 1e4),
                                         std::llround(static_cast<double>(p.y) * 1e4),
                                         std::llround(static_cast<double>(p.z) * 1e4)};
        const auto [it, inserted] =
            welded.try_emplace(key, static_cast<uint32_t>(joltVertices.size()));
        if (inserted) {
            joltVertices.push_back(JPH::Float3(p.x, p.y, p.z));
        }
        remap[i] = it->second;
    }
    // A mirroring scale turns CCW triangles CW: swap two corners back.
    const bool mirrored = scale.x * scale.y * scale.z < 0.0f;
    JPH::IndexedTriangleList triangles;
    triangles.reserve(indices.size() / 3);
    for (size_t i = 0; i + 2 < indices.size(); i += 3) {
        if (indices[i] >= vertices.size() || indices[i + 1] >= vertices.size() ||
            indices[i + 2] >= vertices.size()) {
            continue;
        }
        const uint32_t a = remap[indices[i]];
        const uint32_t b = remap[indices[i + (mirrored ? 2 : 1)]];
        const uint32_t c = remap[indices[i + (mirrored ? 1 : 2)]];
        triangles.emplace_back(a, b, c);
    }
    const size_t welds = vertices.size() - joltVertices.size();

    JPH::MeshShapeSettings meshSettings(std::move(joltVertices), std::move(triangles));
    meshSettings.SetEmbedded(); // stack-owned; only the built shape is ref-counted
    if (meshSettings.mIndexedTriangles.empty()) { // Sanitize() dropped every degenerate
        FORGE_ERROR("physics: static mesh has no usable triangles ({} indices)", indices.size());
        return std::nullopt;
    }
    const JPH::ShapeSettings::ShapeResult result = meshSettings.Create();
    if (result.HasError()) {
        FORGE_ERROR("physics: static mesh rejected: {}", result.GetError().c_str());
        return std::nullopt;
    }
    JPH::BodyCreationSettings settings(
        result.Get(), JPH::RVec3(position.x, position.y, position.z),
        JPH::Quat(rotation.x, rotation.y, rotation.z, rotation.w).Normalized(),
        JPH::EMotionType::Static, layers::kNonMoving);
    settings.mFriction = friction;
    settings.mRestitution = restitution;
    const JPH::BodyID id = m_impl->system->GetBodyInterface().CreateAndAddBody(
        settings, JPH::EActivation::DontActivate);
    if (id.IsInvalid()) {
        FORGE_ERROR("physics: static mesh body not created (body cap reached?)");
        return std::nullopt;
    }
    FORGE_INFO("physics: static mesh collider, {} triangles, {} vertices ({} welded)",
               meshSettings.mIndexedTriangles.size(), meshSettings.mTriangleVertices.size(), welds);
    return BodyId{id.GetIndexAndSequenceNumber()};
}

void PhysicsWorld::moveKinematic(BodyId id, const glm::vec3& targetPosition) {
    if (m_impl->system->GetBodyInterface().GetMotionType(JPH::BodyID(id.value)) ==
        JPH::EMotionType::Kinematic) {
        m_impl->kinematicTargets[id.value] = targetPosition;
    }
}

BodyType PhysicsWorld::bodyType(BodyId id) const {
    switch (m_impl->system->GetBodyInterface().GetMotionType(JPH::BodyID(id.value))) {
    case JPH::EMotionType::Dynamic:
        return BodyType::Dynamic;
    case JPH::EMotionType::Kinematic:
        return BodyType::Kinematic;
    default:
        return BodyType::Static;
    }
}

void PhysicsWorld::update(float dtSeconds) {
    constexpr float kFixedStep = 1.0f / 60.0f;
    constexpr float kMaxFrameDt = 0.1f; // debugger pause != 40 catch-up steps
    m_impl->accumulator += std::min(dtSeconds, kMaxFrameDt);
    int stepsLeft = static_cast<int>(m_impl->accumulator / kFixedStep);
    JPH::BodyInterface& bodies = m_impl->system->GetBodyInterface();
    while (m_impl->accumulator >= kFixedStep) {
        // Kinematic bodies chase their targets with a REAL velocity spread
        // over this frame's remaining ticks — that velocity is what carries
        // riders and shoves crates. Arrived bodies get zero velocity.
        for (const auto& [raw, target] : m_impl->kinematicTargets) {
            const JPH::BodyID body(raw);
            bodies.MoveKinematic(body, JPH::RVec3(target.x, target.y, target.z),
                                 bodies.GetRotation(body),
                                 kFixedStep * static_cast<float>(std::max(stepsLeft, 1)));
        }
        // Where every awake body stands before this tick: after the last tick
        // of the frame, the start of the interpolation span.
        m_impl->previousPose.clear();
        m_impl->system->GetActiveBodies(JPH::EBodyType::RigidBody, m_impl->activeScratch);
        for (const JPH::BodyID body : m_impl->activeScratch) {
            Impl::Pose& pose = m_impl->previousPose[body.GetIndexAndSequenceNumber()];
            bodies.GetPositionAndRotation(body, pose.position, pose.rotation);
        }
        m_impl->system->Update(kFixedStep, 1, m_impl->tempAllocator.get(), m_impl->jobSystem.get());
        m_impl->accumulator -= kFixedStep;
        --stepsLeft;
    }
    // Render poses sit this far between the previous tick and the latest
    // (renderTransform): above 60 fps a frame lands between ticks (ADR-036).
    m_impl->renderAlpha = std::clamp(m_impl->accumulator / kFixedStep, 0.0f, 1.0f);
}

glm::mat4 PhysicsWorld::renderTransform(BodyId id) const {
    const auto it = m_impl->previousPose.find(id.value);
    if (it == m_impl->previousPose.end()) {
        return bodyTransform(id);
    }
    JPH::RVec3 position;
    JPH::Quat rotation;
    m_impl->system->GetBodyInterface().GetPositionAndRotation(JPH::BodyID(id.value), position,
                                                              rotation);
    const float a = m_impl->renderAlpha;
    const JPH::RVec3 p = it->second.position + (position - it->second.position) * a;
    const JPH::Quat q = it->second.rotation.SLERP(rotation, a).Normalized();
    const JPH::RMat44 m = JPH::RMat44::sRotationTranslation(q, p);
    glm::mat4 out{1.0f};
    for (int c = 0; c < 4; ++c) {
        const JPH::Vec4 column = m.GetColumn4(c);
        out[c] = glm::vec4(column.GetX(), column.GetY(), column.GetZ(), column.GetW());
    }
    return out;
}

glm::mat4 PhysicsWorld::bodyTransform(BodyId id) const {
    const JPH::RMat44 m =
        m_impl->system->GetBodyInterface().GetWorldTransform(JPH::BodyID(id.value));
    glm::mat4 out{1.0f};
    for (int c = 0; c < 4; ++c) {
        const JPH::Vec4 column = m.GetColumn4(c);
        out[c] = glm::vec4(column.GetX(), column.GetY(), column.GetZ(), column.GetW());
    }
    return out;
}

void PhysicsWorld::addLinearVelocity(BodyId id, const glm::vec3& velocity) {
    // Activates a sleeping body — a kicked object must wake up.
    m_impl->system->GetBodyInterface().AddLinearVelocity(
        JPH::BodyID(id.value), JPH::Vec3(velocity.x, velocity.y, velocity.z));
}

void PhysicsWorld::teleport(BodyId id, const glm::vec3& position) {
    JPH::BodyInterface& bodies = m_impl->system->GetBodyInterface();
    const JPH::BodyID body(id.value);
    bodies.SetPositionAndRotation(body, JPH::RVec3(position.x, position.y, position.z),
                                  bodies.GetRotation(body), JPH::EActivation::Activate);
    if (bodies.GetMotionType(body) != JPH::EMotionType::Static) {
        bodies.SetLinearAndAngularVelocity(body, JPH::Vec3::sZero(), JPH::Vec3::sZero());
    }
    m_impl->previousPose.erase(id.value); // a warp draws where it lands, no slide
    // A teleported kinematic body forgets where it was heading.
    if (const auto it = m_impl->kinematicTargets.find(id.value);
        it != m_impl->kinematicTargets.end()) {
        it->second = position;
    }
}

void PhysicsWorld::setLinearVelocity(BodyId id, const glm::vec3& velocity) {
    m_impl->system->GetBodyInterface().SetLinearVelocity(
        JPH::BodyID(id.value), JPH::Vec3(velocity.x, velocity.y, velocity.z));
}

namespace {
// Walkers (addWalker) wear this as their user data; everything else has 0.
constexpr JPH::uint64 kGhostWalker = 0x57414C4Bu;
// Static + kinematic only: the level, not the loose props in it, nor who walks there.
class IgnoreDynamicFilter final : public JPH::BodyFilter {
public:
    [[nodiscard]] bool ShouldCollideLocked(const JPH::Body& body) const override {
        return !body.IsDynamic() && body.GetUserData() != kGhostWalker;
    }
};
} // namespace

std::optional<PhysicsWorld::RaycastHit> PhysicsWorld::raycast(const glm::vec3& origin,
                                                              const glm::vec3& direction,
                                                              float maxDistance,
                                                              bool ignoreDynamic) const {
    const JPH::RRayCast ray{JPH::RVec3(origin.x, origin.y, origin.z),
                            JPH::Vec3(direction.x, direction.y, direction.z) * maxDistance};
    JPH::RayCastResult hit;
    const IgnoreDynamicFilter staticOnly;
    const JPH::BodyFilter anyBody;
    const JPH::BodyFilter& filter = ignoreDynamic ? staticOnly : anyBody;
    if (m_impl->system->GetNarrowPhaseQuery().CastRay(ray, hit, {}, {}, filter)) {
        return RaycastHit{BodyId{hit.mBodyID.GetIndexAndSequenceNumber()},
                          hit.mFraction * maxDistance};
    }
    return std::nullopt;
}

std::optional<PhysicsWorld::RaycastHit>
PhysicsWorld::raycastSurface(const glm::vec3& origin, const glm::vec3& direction, float maxDistance,
                             bool ignoreDynamic) const {
    const JPH::RRayCast ray{JPH::RVec3(origin.x, origin.y, origin.z),
                            JPH::Vec3(direction.x, direction.y, direction.z) * maxDistance};
    JPH::RayCastResult hit;
    const IgnoreDynamicFilter staticOnly;
    const JPH::BodyFilter anyBody;
    if (!m_impl->system->GetNarrowPhaseQuery().CastRay(
            ray, hit, {}, {}, ignoreDynamic ? staticOnly : anyBody)) {
        return std::nullopt;
    }
    RaycastHit out{BodyId{hit.mBodyID.GetIndexAndSequenceNumber()}, hit.mFraction * maxDistance};
    const JPH::BodyLockRead lock(m_impl->system->GetBodyLockInterface(), hit.mBodyID);
    if (lock.Succeeded()) {
        const JPH::Vec3 n = lock.GetBody().GetWorldSpaceSurfaceNormal(
            hit.mSubShapeID2, ray.GetPointOnRay(hit.mFraction));
        out.normal = {n.GetX(), n.GetY(), n.GetZ()};
    }
    return out;
}

std::optional<PhysicsWorld::RaycastHit>
PhysicsWorld::sphereCast(const glm::vec3& origin, const glm::vec3& direction, float radius,
                         float maxDistance, bool ignoreDynamic) const {
    const JPH::SphereShape ball(radius);
    const JPH::RShapeCast cast(
        &ball, JPH::Vec3::sReplicate(1.0f),
        JPH::RMat44::sTranslation(JPH::RVec3(origin.x, origin.y, origin.z)),
        JPH::Vec3(direction.x, direction.y, direction.z) * maxDistance);
    JPH::ShapeCastSettings settings;
    JPH::ClosestHitCollisionCollector<JPH::CastShapeCollector> collector;
    const IgnoreDynamicFilter staticOnly;
    const JPH::BodyFilter anyBody;
    m_impl->system->GetNarrowPhaseQuery().CastShape(cast, settings, JPH::RVec3::sZero(), collector,
                                                    {}, {}, ignoreDynamic ? staticOnly : anyBody);
    if (!collector.HadHit()) {
        return std::nullopt;
    }
    const JPH::ShapeCastResult& hit = collector.mHit;
    RaycastHit out{BodyId{hit.mBodyID2.GetIndexAndSequenceNumber()}, hit.mFraction * maxDistance};
    const JPH::Vec3 n = -hit.mPenetrationAxis.NormalizedOr(JPH::Vec3::sAxisY());
    out.normal = {n.GetX(), n.GetY(), n.GetZ()};
    return out;
}

BodyId PhysicsWorld::addWalker(const glm::vec3& center, float radius, float cylinderHalfHeight,
                               bool ghost) {
    JPH::BodyCreationSettings settings(new JPH::CapsuleShape(cylinderHalfHeight, radius),
                                       JPH::RVec3(center.x, center.y, center.z),
                                       JPH::Quat::sIdentity(), JPH::EMotionType::Kinematic,
                                       layers::kMoving);
    settings.mFriction = 0.2f;
    settings.mUserData = ghost ? kGhostWalker : 0;
    const JPH::BodyID id = m_impl->system->GetBodyInterface().CreateAndAddBody(
        settings, JPH::EActivation::Activate);
    return {id.GetIndexAndSequenceNumber()};
}

void PhysicsWorld::settle() { m_impl->system->OptimizeBroadPhase(); }

BodyId PhysicsWorld::addPillar(const glm::vec3& center, float radius, float cylinderHalfHeight) {
    JPH::BodyCreationSettings settings(new JPH::CapsuleShape(cylinderHalfHeight, radius),
                                       JPH::RVec3(center.x, center.y, center.z),
                                       JPH::Quat::sIdentity(), JPH::EMotionType::Static,
                                       layers::kNonMoving);
    const JPH::BodyID id = m_impl->system->GetBodyInterface().CreateAndAddBody(
        settings, JPH::EActivation::DontActivate);
    return {id.GetIndexAndSequenceNumber()};
}

BodyId PhysicsWorld::addHeightField(const std::vector<float>& heights, uint32_t count, float cell,
                                    const glm::vec3& corner, float friction) {
    std::vector<float> samples(heights);
    for (float& h : samples) {
        if (h <= kNoGround) {
            h = JPH::HeightFieldShapeConstants::cNoCollisionValue;
        }
    }
    JPH::HeightFieldShapeSettings shape(samples.data(), JPH::Vec3(corner.x, corner.y, corner.z),
                                        JPH::Vec3(cell, 1.0f, cell), count);
    shape.mBlockSize = 4;
    shape.mBitsPerSample = 8; // of a block's own range: millimetres
    // Edges between nearly level triangles do not trip a sliding foot or crate.
    shape.mActiveEdgeCosThresholdAngle = 0.985f;
    const JPH::ShapeSettings::ShapeResult made = shape.Create();
    if (made.HasError()) {
        FORGE_ERROR("physics: height field: {}", made.GetError().c_str());
        return {};
    }
    JPH::BodyCreationSettings settings(made.Get(), JPH::RVec3::sZero(), JPH::Quat::sIdentity(),
                                       JPH::EMotionType::Static, layers::kNonMoving);
    settings.mFriction = friction;
    const JPH::BodyID id = m_impl->system->GetBodyInterface().CreateAndAddBody(
        settings, JPH::EActivation::DontActivate);
    return {id.GetIndexAndSequenceNumber()};
}

std::vector<BodyId> PhysicsWorld::fastBodiesNear(const glm::vec3& center, float radius,
                                                 float speed) const {
    std::vector<BodyId> out;
    for (const BodyId id : overlapBox(center, glm::vec3(radius))) {
        const glm::vec3 v = linearVelocity(id);
        if (glm::dot(v, v) > speed * speed) {
            out.push_back(id);
        }
    }
    return out;
}

float PhysicsWorld::mass(BodyId id) const {
    const JPH::BodyLockRead lock(m_impl->system->GetBodyLockInterface(), JPH::BodyID(id.value));
    if (!lock.Succeeded() || !lock.GetBody().IsDynamic()) {
        return 0.0f;
    }
    const float inverse = lock.GetBody().GetMotionProperties()->GetInverseMass();
    return inverse > 0.0f ? 1.0f / inverse : 0.0f;
}

void PhysicsWorld::setAngularVelocity(BodyId id, const glm::vec3& w) {
    m_impl->system->GetBodyInterface().SetAngularVelocity(JPH::BodyID(id.value),
                                                          JPH::Vec3(w.x, w.y, w.z));
}

glm::vec3 PhysicsWorld::linearVelocity(BodyId id) const {
    const JPH::Vec3 v = m_impl->system->GetBodyInterface().GetLinearVelocity(JPH::BodyID(id.value));
    return {v.GetX(), v.GetY(), v.GetZ()};
}

void PhysicsWorld::removeBody(BodyId id) {
    JPH::BodyInterface& bodies = m_impl->system->GetBodyInterface();
    const JPH::BodyID body(id.value);
    m_impl->kinematicTargets.erase(id.value);
    m_impl->previousPose.erase(id.value);
    bodies.RemoveBody(body);
    bodies.DestroyBody(body);
}

void PhysicsWorld::createCharacter(const glm::vec3& position, float radius,
                                   float cylinderHalfHeight) {
    JPH::Ref<JPH::CharacterVirtualSettings> settings = new JPH::CharacterVirtualSettings();
    settings->mShape = new JPH::CapsuleShape(cylinderHalfHeight, radius);
    settings->mMaxSlopeAngle = JPH::DegreesToRadians(50.0f);
    m_impl->character =
        new JPH::CharacterVirtual(settings, JPH::RVec3(position.x, position.y, position.z),
                                  JPH::Quat::sIdentity(), 0, m_impl->system.get());
    FORGE_INFO("physics: character controller up (r {:.2f}, height {:.2f})", radius,
               2.0f * (cylinderHalfHeight + radius));
}

bool PhysicsWorld::moveCharacter(const glm::vec3& horizontalVelocity, bool jump, float dtSeconds,
                                 bool jumpHeld) {
    // The jump (ADR-038): as high as it always was (1.55 m, which the levels are
    // built for), but 0.84 s long instead of 1.12: up fast, down faster. A tap
    // reaches about 1 m.
    constexpr float kCoyoteSeconds = 0.1f;
    constexpr float kRiseGravity = 15.0f;
    constexpr float kFallGravity = 21.0f;
    constexpr float kReleasedGravity = 30.0f; // still rising, button let go
    constexpr float kJumpSpeed = 6.82f;       // sqrt(2 * kRiseGravity * 1.55)
    constexpr float kMaxFallSpeed = 30.0f;
    // How fast the stride follows the input, m/s^2.
    constexpr float kGroundGrip = 60.0f; // walking pace in 0.08 s
    constexpr float kAirSteer = 22.0f;
    constexpr float kAirDrag = 7.0f; // no input in the air: momentum fades slowly
    JPH::CharacterVirtual& character = *m_impl->character;
    // (For a frame or two after take-off the ground is still within reach.)
    const bool rising = m_impl->characterJumped && m_impl->characterVerticalVelocity > 0.0f;
    const bool grounded =
        !rising && character.GetGroundState() == JPH::CharacterVirtual::EGroundState::OnGround;

    // Moving ground (kinematic platforms): inherit its velocity while we
    // stand on it, so a carousel CARRIES the player instead of sliding out
    // from under their feet.
    character.UpdateGroundVelocity();
    JPH::Vec3 ground = JPH::Vec3::sZero();
    bool jumped = false;
    float& vertical = m_impl->characterVerticalVelocity;
    float fallen = 0.0f; // mean vertical velocity over this step: same arc at any frame rate
    if (grounded) {
        ground = character.GetGroundVelocity();
        m_impl->characterCarry = {ground.GetX(), 0.0f, ground.GetZ()};
        m_impl->characterAirTime = 0.0f;
        m_impl->characterJumped = false;
        vertical = 0.0f;
    } else {
        m_impl->characterAirTime += dtSeconds;
        const float gravity = vertical <= 0.0f                       ? kFallGravity
                              : m_impl->characterJumped && !jumpHeld ? kReleasedGravity
                                                                     : kRiseGravity;
        const float before = vertical;
        vertical = std::max(vertical - gravity * dtSeconds, -kMaxFallSpeed);
        fallen = 0.5f * (before + vertical);
    }

    glm::vec3& stride = m_impl->characterStride;
    const glm::vec3 wish{horizontalVelocity.x, 0.0f, horizontalVelocity.z};
    const glm::vec3 change = wish - stride;
    const float grip = grounded ? kGroundGrip : (wish == glm::vec3(0.0f) ? kAirDrag : kAirSteer);
    const float missing = glm::length(change);
    stride = missing <= grip * dtSeconds ? wish : stride + change * (grip * dtSeconds / missing);
    // Coyote time: the jump still fires just after walking off an edge.
    if (jump && !m_impl->characterJumped &&
        (grounded || m_impl->characterAirTime <= kCoyoteSeconds)) {
        vertical = kJumpSpeed;
        fallen = kJumpSpeed - 0.5f * kRiseGravity * dtSeconds;
        vertical -= kRiseGravity * dtSeconds;
        m_impl->characterJumped = true;
        jumped = true;
    }
    const glm::vec3 push = m_impl->characterPush;
    m_impl->characterPush = glm::vec3(0.0f);
    const glm::vec3 carry = m_impl->characterCarry;
    const float wantY = fallen + push.y + (jumped ? std::max(ground.GetY(), 0.0f) : ground.GetY());
    character.SetLinearVelocity(
        JPH::Vec3(stride.x + push.x + carry.x, wantY, stride.z + push.z + carry.z));
    const JPH::RVec3 from = character.GetPosition();

    // ExtendedUpdate = move + slide + stick-to-floor + walk-stairs, the
    // whole character-controller kitchen in one Jolt call.
    JPH::CharacterVirtual::ExtendedUpdateSettings updateSettings;
    updateSettings.mWalkStairsStepUp = JPH::Vec3(0.0f, 0.35f, 0.0f);
    if (!grounded || jumped || wantY > 0.5f) {
        // In the air, or leaving the ground on purpose: stick-to-floor would yank
        // us down (Jolt counts a ceiling as support, too).
        updateSettings.mStickToFloorStepDown = JPH::Vec3::sZero();
    }
    character.ExtendedUpdate(dtSeconds, m_impl->system->GetGravity(), updateSettings,
                             m_impl->system->GetDefaultBroadPhaseLayerFilter(layers::kMoving),
                             m_impl->system->GetDefaultLayerFilter(layers::kMoving),
                             JPH::BodyFilter{}, JPH::ShapeFilter{}, *m_impl->tempAllocator);

    // What stood in the way? Jolt leaves the velocity as we set it, so only the
    // distance covered tells. A ceiling ends the rise (else the player hangs
    // under a door frame); a wall met in the air takes the speed toward it.
    if (dtSeconds > 1e-5f) {
        const JPH::Vec3 moved = JPH::Vec3(character.GetPosition() - from) / dtSeconds;
        if (vertical > 0.0f && moved.GetY() < wantY * 0.5f) {
            vertical = 0.0f;
        }
        if (!grounded && !jumped) {
            const glm::vec3 own{moved.GetX() - push.x - carry.x, 0.0f,
                                moved.GetZ() - push.z - carry.z};
            if (glm::dot(own, stride) <= 0.0f) {
                stride = glm::vec3(0.0f);
            } else if (glm::length(own) < 0.98f * glm::length(stride)) {
                stride = own;
            }
        }
    }
    const JPH::Vec3 asked = character.GetLinearVelocity();
    m_impl->characterLastVelocity = {asked.GetX(), asked.GetY(), asked.GetZ()};
    return jumped;
}

void PhysicsWorld::pushCharacter(const glm::vec3& velocity) { m_impl->characterPush += velocity; }

glm::vec3 PhysicsWorld::characterVelocity() const { return m_impl->characterLastVelocity; }

glm::vec3 PhysicsWorld::characterCarry() const { return m_impl->characterCarry; }

glm::vec3 PhysicsWorld::characterPosition() const {
    const JPH::RVec3 p = m_impl->character->GetPosition();
    return {p.GetX(), p.GetY(), p.GetZ()};
}

void PhysicsWorld::setCharacterPosition(const glm::vec3& position) {
    m_impl->character->SetPosition(JPH::RVec3(position.x, position.y, position.z));
    m_impl->character->SetLinearVelocity(JPH::Vec3::sZero());
    m_impl->characterVerticalVelocity = 0.0f; // else the next frame re-applies the fall
    m_impl->characterPush = glm::vec3(0.0f);
    m_impl->characterStride = glm::vec3(0.0f);
    m_impl->characterCarry = glm::vec3(0.0f);
    m_impl->characterAirTime = 0.0f;
    m_impl->characterJumped = false;
}

std::vector<BodyId> PhysicsWorld::overlapBox(const glm::vec3& center,
                                             const glm::vec3& halfExtents) const {
    const JPH::AABox box(
        JPH::Vec3(center.x - halfExtents.x, center.y - halfExtents.y, center.z - halfExtents.z),
        JPH::Vec3(center.x + halfExtents.x, center.y + halfExtents.y, center.z + halfExtents.z));
    JPH::AllHitCollisionCollector<JPH::CollideShapeBodyCollector> collector;
    // MOVING broadphase layer == dynamic bodies only (the plate never
    // wants to count itself or the walls).
    m_impl->system->GetBroadPhaseQuery().CollideAABox(
        box, collector, JPH::SpecifiedBroadPhaseLayerFilter(JPH::BroadPhaseLayer(1)));
    std::vector<BodyId> out;
    out.reserve(collector.mHits.size());
    const JPH::BodyInterface& bodyInterface = m_impl->system->GetBodyInterface();
    for (const JPH::BodyID& id : collector.mHits) {
        // Kinematic platforms share the moving broadphase layer but are not
        // "weight" — a lift must never press a plate or shatter glass.
        if (bodyInterface.GetMotionType(id) == JPH::EMotionType::Dynamic) {
            out.push_back({id.GetIndexAndSequenceNumber()});
        }
    }
    return out;
}

bool PhysicsWorld::characterGrounded() const {
    return m_impl->character->GetGroundState() == JPH::CharacterVirtual::EGroundState::OnGround;
}

} // namespace forge
