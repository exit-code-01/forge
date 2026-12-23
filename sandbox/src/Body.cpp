// sandbox/src/Body.cpp - see Body.hpp.
#include "Body.hpp"

#include "forge/physics/PhysicsWorld.hpp"

#include <glm/gtc/matrix_transform.hpp>
#include <glm/gtc/quaternion.hpp>

#include <algorithm>
#include <array>
#include <cmath>
#include <utility>

namespace sandbox {

namespace {
constexpr float kPi = 3.14159265f;

float wrap(float a) { return std::remainder(a, 2.0f * kPi); }
// The share of the way to go in dt, for a given half-life: the same at any frame rate.
float toward(float halfLife, float dt) { return 1.0f - std::exp2(-dt / std::max(halfLife, 1e-4f)); }
// A critically damped spring of an angle toward zero.
void settle(float& x, float& v, float halfLife, float dt) {
    const float y = 2.0f * 0.69314718f / halfLife;
    const float j = v + x * y;
    const float e = std::exp(-y * dt);
    x = (x + j * dt) * e;
    v = (v - j * y * dt) * e;
}
glm::vec3 ahead(float lookYaw) { return {std::sin(lookYaw), 0.0f, -std::cos(lookYaw)}; }
} // namespace

void Body::setClips(const forge::Table& clips) {
    m_clips.clear();
    for (const auto& [name, v] : clips.fields) {
        m_clips[name] = {v.table()["len"].number(1.0f), v.table()["speed"].number()};
    }
}

Body::Clip Body::clipOf(const char* name, float len, float speed) const {
    const auto it = m_clips.find(name);
    return it == m_clips.end() ? Clip{len, speed}
                               : Clip{it->second.len, it->second.speed > 0.0f ? it->second.speed : speed};
}

void Body::warp(float lookYaw) {
    m_yaw = lookYaw;
    m_turnSpeed = 0.0f;
    m_lean = m_leanSpeed = glm::vec2(0.0f);
    m_lookYaw = m_lookPitch = 0.0f;
    m_sink = 0.0f;
    m_action = {};
    m_push = glm::vec3(0.0f);
    m_walk = 1.0f;
    m_flying = false;
    for (Foot& f : m_foot) {
        f.lift = 0.0f;
        f.normal = {0.0f, 1.0f, 0.0f};
    }
}

void Body::bind(forge::anim::Animator& a) {
    m_bound = true;
    m_root = a.node("root");
    m_hips = a.node("hips");
    m_spine = a.node("spine");
    m_chest = a.node("chest");
    m_head = a.node("head");
    m_arm = a.node("shoulder.R") >= 0 ? a.node("shoulder.R") : a.node("upper_arm.R");
    const char* const sides[2] = {".L", ".R"};
    for (int i = 0; i < 2; ++i) {
        const std::string s = sides[i];
        m_foot[i].limb = a.addLimb(a.node("thigh" + s), a.node("shin" + s), a.node("foot" + s),
                                   {0.0f, 0.0f, 1.0f});
    }
    m_handLimb = a.addLimb(a.node("upper_arm.R"), a.node("forearm.R"), a.node("hand.R"),
                           {-0.3f, -1.0f, -0.4f}); // the elbow hangs down and a little out
    a.setTravelNode(m_root);
}

glm::mat4 Body::world() const {
    return glm::rotate(glm::translate(glm::mat4(1.0f), m_feet), glm::radians(modelYawDeg()),
                       {0.0f, 1.0f, 0.0f});
}

glm::vec3 Body::bone(const std::string& name, const forge::anim::Animator& a) const {
    return glm::vec3(world() * a.nodeTransform(a.node(name))[3]);
}

bool Body::act(const Action& action, forge::anim::Animator& a) {
    const int32_t clip = a.find(action.clip);
    if (clip < 0) {
        return false;
    }
    if (!m_bound) {
        bind(a);
    }
    forge::anim::PlayOptions o;
    o.loop = action.loop;
    o.speed = action.speed;
    o.fade = action.fade;
    o.restart = true;
    o.inertial = true;
    if (action.over) {
        return a.playOver(action.clip, m_chest, o);
    }
    a.stopOver(action.fade);
    a.play(action.clip, o);
    (void)a.takeTravel();
    m_action = action;
    m_actionTime = 0.0f;
    m_actionLength = a.length(clip) / std::max(std::abs(action.speed), 0.01f);
    return true;
}

void Body::stop(forge::anim::Animator& a, float fade) {
    if (acting()) {
        a.ease(fade);
        m_action = {};
    }
    a.stopOver(fade);
}

void Body::hit(const glm::vec3& direction, float strength, forge::anim::Animator& a) {
    // Pushed over an axis level with the ground, across the blow; the head whips later and more.
    const glm::vec3 local = glm::rotate(glm::mat4(1.0f), -glm::radians(modelYawDeg()),
                                        {0.0f, 1.0f, 0.0f}) *
                            glm::vec4(direction.x, 0.0f, direction.z, 0.0f);
    const glm::vec3 axis = glm::cross(glm::vec3(0.0f, 1.0f, 0.0f), local);
    a.knock(m_spine, axis * (3.2f * strength));
    a.knock(m_chest, axis * (4.0f * strength) + glm::vec3(0.0f, 1.5f * strength * local.x, 0.0f));
    a.knock(m_head, axis * (-2.5f * strength));
}

// Which loops, how much of each and how fast. Everything shares one phase: the left foot
// comes down at 0, the right one at a half.
void Body::gait(const BodyInput& in, forge::anim::Animator& a) {
    static const std::array<const char*, 8> kNames = {"Idle",    "Walk",    "Run",     "Sprint",
                                                      "WalkBack", "RunBack", "StrafeL", "StrafeR"};
    const glm::vec3 flat{in.velocity.x, 0.0f, in.velocity.z};
    const float speed = glm::length(flat);
    const Clip walk = clipOf("Walk", 1.0f, 1.6f);
    const Clip run = clipOf("Run", 0.6f, 4.5f);
    const Clip sprint = clipOf("Sprint", 0.45f, 7.0f);
    const Clip idle = clipOf(m_ready ? "IdleFight" : "Idle", 2.4f, 0.0f);
    std::array<float, 8> w{};
    const float slow = 0.25f;
    if (speed < slow) {
        w[0] = 1.0f;
    } else {
        const glm::vec3 to = flat / speed;
        const glm::vec3 f = ahead(m_yaw);
        const float along = glm::dot(to, f);
        const float side = to.x * -f.z + to.z * f.x; // right is positive
        const float front = along > 0.0f ? along * along : 0.0f;
        const float back = along < 0.0f ? along * along : 0.0f;
        const float across = side * side;
        const float moving = std::clamp((speed - slow) / (0.8f * walk.speed), 0.0f, 1.0f);
        const float fast = std::clamp((speed - walk.speed) / (run.speed - walk.speed), 0.0f, 1.0f);
        const float faster =
            std::clamp((speed - run.speed) / std::max(sprint.speed - run.speed, 0.1f), 0.0f, 1.0f);
        w[0] = 1.0f - moving;
        w[1] = moving * front * (1.0f - fast);
        w[2] = moving * front * fast * (1.0f - faster);
        w[3] = moving * front * faster;
        w[4] = moving * back * (1.0f - fast);
        w[5] = moving * back * fast;
        w[side < 0.0f ? 6 : 7] = moving * across;
    }
    // One cycle covers each clip's own ground; the feet then keep up with the real speed.
    float stride = 0.0f;
    float share = 0.0f;
    std::array<forge::anim::BlendClip, 8> blend{};
    if (in.fights != m_ready) {
        m_ready = in.fights;
        a.ease(0.30f);
    }
    for (size_t i = 0; i < w.size(); ++i) {
        blend[i] = {a.find(i == 0 && m_ready ? "IdleFight" : kNames[i]), w[i]};
        if (i > 0 && w[i] > 0.0f) {
            const Clip c = clipOf(kNames[i], 0.6f, i == 1 || i == 4 ? 1.6f : i == 3 ? 7.0f : 4.5f);
            stride += w[i] * c.len * c.speed;
            share += w[i];
        }
    }
    const float walking = stride > 0.0f ? speed / (stride / share) : 0.0f;
    const float cycles = std::lerp(1.0f / std::max(idle.len, 0.1f), walking, share);
    a.playBlend(blend, cycles, 0.0f);
    const float phase = a.phase();
    if (share > 0.4f) {
        for (const float down : {0.0f, 0.5f}) {
            const bool crossed = m_lastPhase <= phase ? (m_lastPhase < down && phase >= down)
                                                      : (m_lastPhase < down || phase >= down);
            m_steps += crossed ? 1 : 0;
        }
    }
    m_lastPhase = phase;
}

// Feet on what is really there: each foot looks for the ground below it, the hips go down with
// the lower one, the soles lie on the slope.
void Body::feet(const BodyInput& in, forge::anim::Animator& a) {
    const float dt = in.dt;
    m_planted += ((in.grounded && !m_flying ? 1.0f : 0.0f) - m_planted) * toward(0.05f, dt);
    const glm::mat4 toWorld = world();
    const glm::mat4 toModel = glm::inverse(toWorld);
    float lowest = 0.0f;
    std::array<glm::vec3, 2> clipEnd{};
    a.shift(m_hips, glm::vec3(0.0f));
    for (int i = 0; i < 2; ++i) {
        a.reach(m_foot[i].limb, glm::vec3(0.0f), 0.0f);
    }
    for (int i = 0; i < 2; ++i) {
        Foot& f = m_foot[i];
        clipEnd[static_cast<size_t>(i)] = a.limbEnd(f.limb);
        const glm::vec3 at(toWorld * glm::vec4(clipEnd[static_cast<size_t>(i)], 1.0f));
        float lift = 0.0f;
        glm::vec3 normal(0.0f, 1.0f, 0.0f);
        if (in.grounded) {
            if (const auto hit = m_physics.raycastSurface(
                    {at.x, in.feet.y + 0.5f, at.z}, {0.0f, -1.0f, 0.0f}, 1.05f)) {
                const float over = 0.5f - hit->distance;
                if (over > -0.42f && over < 0.42f && hit->normal.y > 0.6f) {
                    lift = over;
                    normal = hit->normal;
                }
            }
        }
        f.lift += (lift - f.lift) * toward(0.035f, dt);
        f.normal = glm::normalize(glm::mix(f.normal, normal, toward(0.05f, dt)));
        lowest = std::min(lowest, f.lift);
    }
    m_sink += (std::max(lowest, -0.38f) - m_sink) * toward(0.05f, dt);
    const float hips = m_sink * m_planted;
    if (std::abs(hips) > 0.002f) {
        a.shift(m_hips, {0.0f, hips, 0.0f});
    }
    const glm::mat3 turn(toModel);
    for (int i = 0; i < 2; ++i) {
        const Foot& f = m_foot[i];
        const glm::vec3 up = turn * f.normal;
        const bool flat = std::abs(f.lift) < 0.004f && std::abs(hips) < 0.002f && up.y > 0.9995f &&
                          glm::dot(m_lean, m_lean) < 1e-5f;
        if (flat || m_planted < 0.02f) {
            continue;
        }
        glm::vec3 target = clipEnd[static_cast<size_t>(i)];
        target.y += f.lift;
        // The higher the foot swings, the less the ground turns it.
        const float down =
            1.0f - std::clamp((clipEnd[static_cast<size_t>(i)].y - 0.10f) / 0.18f, 0.0f, 1.0f);
        const glm::vec3 axis = glm::cross(glm::vec3(0.0f, 1.0f, 0.0f), up);
        const float s = glm::length(axis);
        const glm::quat sole =
            s > 1e-4f ? glm::angleAxis(std::min(std::asin(std::min(s, 1.0f)), 0.55f) * down, axis / s)
                      : glm::quat(1.0f, 0.0f, 0.0f, 0.0f);
        a.reach(f.limb, target, m_planted, sole);
    }
}

void Body::update(const BodyInput& in, forge::anim::Animator& a) {
    if (!m_bound) {
        bind(a);
    }
    const float dt = in.dt;
    m_feet = in.feet;
    m_push = glm::vec3(0.0f);
    m_walk = 1.0f;
    if (dt <= 0.0f) {
        return;
    }
    a.update(dt);
    const glm::vec3 flat{in.velocity.x, 0.0f, in.velocity.z};
    const float speed = glm::length(flat);

    // ---- In the air and down again.
    m_air = in.grounded ? 0.0f : m_air + dt;
    if (in.jumped && !acting()) {
        act({.clip = "JumpStart", .fade = 0.06f, .walk = 1.0f, .travel = 0.0f}, a);
        m_flying = true;
    } else if (!m_flying && m_air > 0.14f && !acting()) {
        act({.clip = "Fall", .loop = true, .fade = 0.22f, .walk = 1.0f, .travel = 0.0f}, a);
        m_flying = true;
    }
    if (m_flying) {
        if (in.grounded && !in.jumped && m_actionTime > 0.05f) {
            m_flying = false;
            const bool hard = in.landing > 10.5f;
            if (m_action.clip == "Fall" || m_action.clip == "JumpStart") {
                if (hard) {
                    act({.clip = "LandHard", .fade = 0.05f, .walk = 0.15f, .travel = 0.0f}, a);
                } else if (speed < 1.5f && in.landing > 2.5f) {
                    act({.clip = "Land", .fade = 0.05f, .walk = 0.8f, .travel = 0.0f}, a);
                } else {
                    stop(a, 0.14f); // straight on into the run
                    a.knock(m_spine, {std::min(in.landing, 9.0f) * 0.22f, 0.0f, 0.0f});
                }
            }
        } else if (m_action.clip == "JumpStart" && m_actionTime > m_actionLength - 0.02f) {
            act({.clip = "Fall", .loop = true, .fade = 0.2f, .walk = 1.0f, .travel = 0.0f}, a);
        }
    }

    // ---- Which way round. Going: toward where one goes. Facing: toward where one looks.
    float want = m_yaw;
    float quick = 0.075f;
    if (acting() && m_action.turnTo) {
        if (m_actionTime < m_action.aim + 0.05f) {
            want = *m_action.turnTo;
            quick = std::max(0.35f * m_action.aim, 0.02f);
        }
    } else if (acting() && m_action.walk < 0.5f) {
        // an action holds its line
    } else if (in.faces) {
        want = in.lookYaw;
        quick = 0.05f;
    } else if (speed > 0.6f) {
        want = std::atan2(flat.x, -flat.z);
    }
    float off = wrap(m_yaw - want);
    settle(off, m_turnSpeed, quick, dt);
    m_yaw = wrap(want + off);

    // ---- Leaning: into the change of speed, and into the curve.
    {
        const glm::vec3 change = (flat - m_lastVelocity) / dt;
        m_lastVelocity = flat;
        const glm::vec3 f = ahead(m_yaw);
        const glm::vec3 r{-f.z, 0.0f, f.x};
        const float forward = std::clamp(glm::dot(change, f) * 0.011f, -0.16f, 0.16f);
        const float across = std::clamp(glm::dot(change, r) * 0.014f, -0.22f, 0.22f);
        const glm::vec2 aim = in.grounded && !acting() ? glm::vec2(forward, across) : glm::vec2(0.0f);
        glm::vec2 rest = m_lean - aim;
        settle(rest.x, m_leanSpeed.x, 0.09f, dt);
        settle(rest.y, m_leanSpeed.y, 0.09f, dt);
        m_lean = aim + rest;
        a.bend(m_root, glm::angleAxis(m_lean.x, glm::vec3(1.0f, 0.0f, 0.0f)) *
                           glm::angleAxis(m_lean.y, glm::vec3(0.0f, 0.0f, 1.0f)));
    }

    // ---- Head and chest look along. Not further than a neck goes, and hardly at all in a blow.
    {
        const float turned = wrap(in.lookYaw - m_yaw);
        const bool behind = std::abs(turned) > 2.0f;
        const float weight = acting() && !m_action.loop && m_action.walk < 0.5f ? 0.15f
                             : behind                                          ? 0.0f
                             : in.faces || in.carries                          ? 1.0f
                                                                               : 0.55f;
        m_lookWeight += (weight - m_lookWeight) * toward(0.12f, dt);
        const float by = toward(0.07f, dt);
        m_lookYaw += (std::clamp(turned, -1.25f, 1.25f) - m_lookYaw) * by;
        m_lookPitch += (std::clamp(in.lookPitch, -0.75f, 0.75f) - m_lookPitch) * by;
        const float y = -m_lookYaw * m_lookWeight; // the model's +y turns to its left
        const float p = -m_lookPitch * m_lookWeight;
        const glm::vec3 up(0.0f, 1.0f, 0.0f);
        const glm::vec3 across(std::cos(y), 0.0f, -std::sin(y)); // pitch about where the head faces
        a.bend(m_spine, glm::angleAxis(0.18f * y, up) * glm::angleAxis(0.12f * p, across));
        a.bend(m_chest, glm::angleAxis(0.27f * y, up) * glm::angleAxis(0.23f * p, across));
        a.bend(m_head, glm::angleAxis(0.50f * y, up) * glm::angleAxis(0.55f * p, across));
    }

    // ---- The action, or the gait.
    if (acting()) {
        m_actionTime += dt;
        const float t = m_actionTime;
        m_walk = m_action.walk;
        const glm::mat4 turn =
            glm::rotate(glm::mat4(1.0f), glm::radians(modelYawDeg()), {0.0f, 1.0f, 0.0f});
        m_push = glm::vec3(turn * glm::vec4(a.takeTravel(), 0.0f)) * (m_action.travel / dt);
        if (t - dt < m_action.aim && m_action.aim > 0.0f) {
            // eased: the slide starts and ends without a jerk (the derivative of a smoothstep)
            const auto ease = [&](float s) {
                s = std::clamp(s / m_action.aim, 0.0f, 1.0f);
                return s * s * (3.0f - 2.0f * s);
            };
            m_push += m_action.slide * ((ease(t) - ease(t - dt)) / dt);
        }
        if (!m_action.loop && t >= m_actionLength) {
            m_action = {};
            m_walk = 1.0f;
            gait(in, a);
            a.ease(0.18f);
        }
    } else {
        gait(in, a);
    }
    feet(in, a);

    // ---- The arm that carries reaches for what it holds.
    m_carry += ((in.carries && !acting() ? 1.0f : 0.0f) - m_carry) * toward(0.06f, dt);
    if (m_handLimb >= 0) {
        if (m_carry > 0.01f) {
            const glm::vec3 shoulder = bone("upper_arm.R", a);
            glm::vec3 way = in.carried - shoulder;
            const float far = glm::length(way);
            way = far > 1e-3f ? way / far : ahead(m_yaw);
            const glm::vec3 hand = shoulder + way * std::min(far, 0.60f);
            a.reach(m_handLimb, glm::vec3(glm::inverse(world()) * glm::vec4(hand, 1.0f)), m_carry);
        } else {
            a.reach(m_handLimb, glm::vec3(0.0f), 0.0f);
        }
    }
}

} // namespace sandbox
