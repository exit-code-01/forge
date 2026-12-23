// sandbox/src/Mobs.cpp - see Mobs.hpp.
#include "Mobs.hpp"

#include <glm/gtc/matrix_transform.hpp>

#include <algorithm>
#include <cmath>

namespace sandbox {

namespace {
constexpr float kPi = 3.14159265f;
float toward(float halfLife, float dt) { return 1.0f - std::exp2(-dt / halfLife); }
void settle(float& x, float& v, float halfLife, float dt) { // critically damped, toward zero
    const float y = 2.0f * 0.69314718f / halfLife;
    const float j = v + x * y;
    const float e = std::exp(-y * dt);
    x = (x + j * dt) * e;
    v = (v - j * y * dt) * e;
}
// The model faces +z; its yaw is the entity's rotation about +y.
glm::vec3 ahead(float yaw) { return {std::sin(yaw), 0.0f, std::cos(yaw)}; }
} // namespace

Mobs::Mob* Mobs::find(const std::string& name) {
    const auto it = std::find_if(m_mobs.begin(), m_mobs.end(),
                                 [&](const Mob& m) { return m.name == name; });
    return it != m_mobs.end() ? &*it : nullptr;
}
const Mobs::Mob* Mobs::find(const std::string& name) const {
    return const_cast<Mobs*>(this)->find(name);
}

std::optional<forge::PhysicsWorld::RaycastHit> Mobs::floorUnder(const glm::vec3& at, float up,
                                                                float down) const {
    return m_physics.raycastSurface(at + glm::vec3(0.0f, up, 0.0f), {0.0f, -1.0f, 0.0f}, up + down,
                                    true);
}

glm::mat4 Mobs::world(const Mob& m) const {
    return glm::rotate(glm::translate(glm::mat4(1.0f), m.feet), m.yaw, {0.0f, 1.0f, 0.0f});
}

bool Mobs::add(const std::string& name, const forge::Table& d) {
    remove(name);
    forge::anim::Animator* const a = m_host.animator(name);
    if (a == nullptr) {
        return false;
    }
    Mob m;
    m.name = name;
    m.radius = d["radius"].number(m.radius);
    m.height = std::max(d["height"].number(m.height), 2.0f * m.radius + 0.02f);
    m.grip = d["grip"].number(m.grip);
    m.turn = glm::radians(d["turn"].number(360.0f));
    m.weight = std::max(d["weight"].number(1.0f), 0.05f);
    m.stepTime = d["step_time"].number(m.stepTime);
    m.stepLift = d["step_lift"].number(m.stepLift);
    m.stepReach = d["step_reach"].number(m.stepReach);
    m.bob = d["bob"].number(m.bob);
    m.feet = d["at"].vector();
    m.yaw = glm::radians(d["yaw"].number());
    m.root = a->node(d["root"].text("root"));
    m.body = a->node(d["body"].text("body"));
    for (const forge::Value& v : d["legs"].table().list) {
        const forge::Table& t = v.table();
        Leg leg;
        const int32_t end = a->node(t["foot"].text());
        leg.limb = a->addLimb(a->node(t["upper"].text()), a->node(t["lower"].text()), end,
                              t["pole"].vector({0.0f, 1.0f, 0.0f}));
        if (leg.limb < 0) {
            continue;
        }
        const glm::vec3 rest = a->limbEnd(leg.limb);
        leg.home = t["home"].vector({rest.x, 0.0f, rest.z});
        leg.home.y = 0.0f;
        leg.sole = t["sole"].number(rest.y);
        leg.group = static_cast<int>(t["group"].number());
        m.legs.push_back(leg);
    }
    m.walker = m_physics.addWalker(m.feet + glm::vec3(0.0f, 0.5f * m.height, 0.0f), m.radius,
                                   0.5f * m.height - m.radius);
    m_mobs.push_back(std::move(m));
    warp(name, m_mobs.back().feet, d["yaw"].number());
    return true;
}

void Mobs::remove(const std::string& name) {
    for (auto it = m_mobs.begin(); it != m_mobs.end(); ++it) {
        if (it->name == name) {
            m_physics.removeBody(it->walker);
            m_mobs.erase(it);
            return;
        }
    }
}

void Mobs::clear() {
    for (const Mob& m : m_mobs) {
        m_physics.removeBody(m.walker);
    }
    m_mobs.clear();
    m_events.clear();
}

void Mobs::go(const std::string& name, const glm::vec3& velocity) {
    if (Mob* m = find(name)) {
        m->wish = {velocity.x, 0.0f, velocity.z};
    }
}
void Mobs::face(const std::string& name, std::optional<float> yawDeg) {
    if (Mob* m = find(name)) {
        m->face = yawDeg ? std::optional<float>(glm::radians(*yawDeg)) : std::nullopt;
    }
}
void Mobs::shove(const std::string& name, const glm::vec3& velocity) {
    if (Mob* m = find(name)) {
        m->shove += glm::vec3(velocity.x, 0.0f, velocity.z) / m->weight;
        if (velocity.y > 0.5f) {
            m->flying = true;
            m->fall = std::max(m->fall, velocity.y / m->weight);
        }
    }
}
void Mobs::leap(const std::string& name, const glm::vec3& velocity) {
    if (Mob* m = find(name)) {
        m->velocity = {velocity.x, 0.0f, velocity.z};
        m->fall = velocity.y;
        m->flying = true;
    }
}
void Mobs::crouch(const std::string& name, float metres) {
    if (Mob* m = find(name)) {
        m->crouchTo = metres;
    }
}
void Mobs::warp(const std::string& name, const glm::vec3& feet, float yawDeg) {
    if (Mob* m = find(name)) {
        m->feet = feet;
        if (const auto floor = floorUnder(feet, 1.0f, 4.0f)) {
            m->feet.y = feet.y + 1.0f - floor->distance;
            m->ground = floor->normal;
        }
        m->yaw = glm::radians(yawDeg);
        m->velocity = m->shove = m->lastVelocity = glm::vec3(0.0f);
        m->yawSpeed = m->fall = 0.0f;
        m->flying = false;
        m->tilt = m->tiltSpeed = glm::vec2(0.0f);
        const glm::mat4 w = world(*m);
        for (Leg& leg : m->legs) {
            leg.planted = glm::vec3(w * glm::vec4(leg.home, 1.0f));
            if (const auto floor = floorUnder(leg.planted, 0.8f, 1.6f)) {
                leg.planted.y += 0.8f - floor->distance;
                leg.normal = floor->normal;
            }
            leg.swing = 1.0f;
            leg.since = 0.0f;
        }
        m_physics.teleport(m->walker, m->feet + glm::vec3(0.0f, 0.5f * m->height, 0.0f));
    }
}

forge::Value Mobs::state(const std::string& name) const {
    const Mob* m = find(name);
    if (m == nullptr) {
        return {};
    }
    forge::Table t;
    t.fields["at"] = m->feet;
    t.fields["velocity"] = m->velocity + m->shove;
    t.fields["yaw"] = glm::degrees(m->yaw);
    t.fields["flying"] = m->flying;
    t.fields["radius"] = m->radius;
    t.fields["height"] = m->height;
    return t;
}

void Mobs::move(Mob& m, float dt, const glm::vec3& playerFeet) {
    // ---- Speed: what it wants, as fast as its feet can push.
    if (!m.flying) {
        const glm::vec3 missing = m.wish - m.velocity;
        const float far = glm::length(missing);
        m.velocity += far > m.grip * dt ? missing * (m.grip * dt / far) : missing;
    }
    m.shove *= std::exp(-dt * (m.flying ? 0.6f : 5.5f));

    // Not into each other, and not into the player: a soft push out.
    glm::vec3 apart(0.0f);
    const auto keepOff = [&](const glm::vec3& other, float reach, float strength) {
        const glm::vec3 d{m.feet.x - other.x, 0.0f, m.feet.z - other.z};
        const float far = glm::length(d);
        if (far < reach && far > 1e-3f && std::abs(m.feet.y - other.y) < 1.8f) {
            apart += d / far * ((reach - far) * strength);
        }
    };
    for (const Mob& o : m_mobs) {
        if (&o != &m) {
            keepOff(o.feet, 1.15f * (o.radius + m.radius), 9.0f / m.weight);
        }
    }
    keepOff(playerFeet, m.radius + 0.42f, 10.0f);

    glm::vec3 way = (m.velocity + m.shove + apart) * dt;
    way.y = 0.0f;

    // ---- Walls: a ball at hip height goes ahead; what is left slides along.
    const float ball = 0.85f * m.radius;
    const float hip = std::max(0.5f * m.height, ball + 0.35f);
    for (int pass = 0; pass < 2; ++pass) {
        const float far = glm::length(way);
        if (far < 1e-5f) {
            break;
        }
        const glm::vec3 dir = way / far;
        const auto hit = m_physics.sphereCast(m.feet + glm::vec3(0.0f, hip, 0.0f), dir, ball, far + 0.02f);
        if (!hit || hit->normal.y > 0.7f) {
            break;
        }
        glm::vec3 n{hit->normal.x, 0.0f, hit->normal.z};
        if (glm::length(n) < 1e-3f) {
            break;
        }
        n = glm::normalize(n);
        if (hit->distance <= 0.0f) { // already in it: out along the normal
            way = n * std::max(0.03f, glm::dot(way, n));
            break;
        }
        const glm::vec3 free = dir * std::max(hit->distance - 0.02f, 0.0f);
        glm::vec3 rest = way - free;
        rest -= n * std::min(glm::dot(rest, n), 0.0f);
        way = free + rest;
        const auto stop = [&](glm::vec3& v) { v -= n * std::min(glm::dot(v, n), 0.0f); };
        stop(m.velocity);
        stop(m.shove);
    }
    glm::vec3 next = m.feet + way;

    // ---- Up and down.
    const auto floor = floorUnder(next, 0.75f, m.flying ? 0.75f : 1.1f);
    const float level = floor ? next.y + 0.75f - floor->distance : -1e9f;
    if (m.flying) {
        const float before = m.fall;
        m.fall = std::max(m.fall - 19.0f * dt, -30.0f);
        next.y += 0.5f * (before + m.fall) * dt;
        if (m.fall <= 0.0f && floor && next.y <= level) {
            next.y = level;
            m.flying = false;
            m.sagSpeed -= std::min(-m.fall, 12.0f) * 0.22f;
            m_events.push_back({"landed", m.name, next, {}, -m.fall * m.radius, 0});
            m.fall = 0.0f;
        }
    } else if (!floor) {
        m.flying = true;
        m.fall = 0.0f;
    } else if (floor->normal.y < 0.62f && level > m.feet.y + 0.02f) {
        next = m.feet; // too steep to climb
        m.velocity *= 0.5f;
    } else {
        next.y += (level - next.y) * toward(0.03f, dt);
        m.ground = glm::normalize(glm::mix(m.ground, floor->normal, toward(0.08f, dt)));
    }
    m.feet = next;
    m_physics.moveKinematic(m.walker, m.feet + glm::vec3(0.0f, 0.5f * m.height, 0.0f));

    // ---- Which way round: where the script says, else where it goes.
    float want = m.yaw;
    if (m.face) {
        want = *m.face;
    } else if (glm::length(m.velocity) > 0.3f && !m.flying) {
        want = std::atan2(m.velocity.x, m.velocity.z);
    }
    float off = std::remainder(m.yaw - want, 2.0f * kPi);
    const float before = m.yaw;
    settle(off, m.yawSpeed, 0.10f, dt);
    const float turned =
        std::clamp(std::remainder(want + off - before, 2.0f * kPi), -m.turn * dt, m.turn * dt);
    if (dt > 0.0f && std::abs(turned) >= m.turn * dt * 0.999f) {
        m.yawSpeed = turned / dt;
    }
    m.yaw = std::remainder(before + turned, 2.0f * kPi);
}

void Mobs::legs(Mob& m, float dt) {
    forge::anim::Animator* const a = m_host.animator(m.name);
    if (a == nullptr) {
        return;
    }
    const glm::mat4 toWorld = world(m);
    const glm::vec3 going = m.velocity + m.shove;
    const float speed = glm::length(going);
    const float hurry = std::clamp(speed / 5.0f, 0.0f, 1.0f);
    const float swingTime = m.stepTime * std::lerp(1.0f, 0.55f, hurry);
    const float turning = std::abs(m.yawSpeed);

    int swinging = -1; // the group in the air
    for (const Leg& leg : m.legs) {
        if (leg.swing < 1.0f) {
            swinging = leg.group;
        }
    }
    // The group that has been left behind furthest goes next.
    int next = -1;
    float worst = 0.0f;
    std::vector<glm::vec3> ideal(m.legs.size());
    for (size_t i = 0; i < m.legs.size(); ++i) {
        const Leg& leg = m.legs[i];
        ideal[i] = glm::vec3(toWorld * glm::vec4(leg.home, 1.0f));
        const glm::vec3 d = leg.planted - (ideal[i] + going * (0.35f * swingTime));
        const float off = glm::length(glm::vec2(d.x, d.z));
        const float allowed = speed < 0.15f && turning < 0.4f ? 0.22f * m.stepReach : m.stepReach;
        if (leg.swing >= 1.0f && off > allowed && off - allowed > worst) {
            worst = off - allowed + 1e-4f;
            next = leg.group;
        }
    }
    if (!m.flying && swinging < 0 && next >= 0) {
        for (size_t i = 0; i < m.legs.size(); ++i) {
            Leg& leg = m.legs[i];
            if (leg.group != next) {
                continue;
            }
            leg.from = leg.planted;
            // It will be in the air for swingTime and then stand for about as long: land ahead.
            const glm::vec3 lead = going * (swingTime * 1.45f);
            const float most = 1.6f * m.stepReach;
            const float far = glm::length(lead);
            leg.to = ideal[i] + (far > most ? lead * (most / far) : lead);
            leg.swing = 0.0f;
        }
    }
    float mean = 0.0f;
    glm::vec3 left(0.0f), right(0.0f), front(0.0f), back(0.0f);
    float nl = 0.0f, nr = 0.0f, nf = 0.0f, nb = 0.0f;
    const glm::mat4 toModel = glm::inverse(toWorld);
    for (size_t i = 0; i < m.legs.size(); ++i) {
        Leg& leg = m.legs[i];
        glm::vec3 at = leg.planted;
        if (m.flying) { // tucked in, trailing the way it flies
            const glm::vec3 tuck = ideal[i] + glm::vec3(0.0f, 0.22f * m.height, 0.0f) - going * 0.03f;
            leg.planted += (tuck - leg.planted) * toward(0.05f, dt);
            leg.swing = 1.0f;
            at = leg.planted;
        } else if (leg.swing < 1.0f) {
            leg.swing = std::min(leg.swing + dt / swingTime, 1.0f);
            // The goal moves on with the body while the foot is in the air.
            leg.to += (going * dt) * (1.0f - leg.swing);
            if (const auto floor = floorUnder({leg.to.x, m.feet.y, leg.to.z}, 0.8f, 1.2f)) {
                leg.to.y = m.feet.y + 0.8f - floor->distance;
                leg.normal = floor->normal;
            } else {
                leg.to.y = m.feet.y;
            }
            const float s = leg.swing;
            const float along = s * s * (3.0f - 2.0f * s);
            at = glm::mix(leg.from, leg.to, along);
            // Up quickly, set down more slowly.
            at.y += m.stepLift * (0.6f + 0.6f * hurry) * std::sin(kPi * std::pow(s, 0.75f));
            if (leg.swing >= 1.0f) {
                leg.planted = leg.to;
                leg.since = 0.0f;
                m_events.push_back({"step", m.name, leg.to, {}, m.radius, 0});
                m.sagSpeed -= 0.10f * m.bob * (0.5f + hurry);
            }
        } else {
            leg.since += dt;
        }
        const glm::vec3 local(toModel * glm::vec4(at, 1.0f));
        const glm::vec3 up = glm::mat3(toModel) * leg.normal;
        const glm::vec3 axis = glm::cross(glm::vec3(0.0f, 1.0f, 0.0f), up);
        const float s = glm::length(axis);
        const glm::quat sole = s > 1e-4f && leg.swing >= 1.0f && !m.flying
                                   ? glm::angleAxis(std::min(std::asin(std::min(s, 1.0f)), 0.6f), axis / s)
                                   : glm::quat(1.0f, 0.0f, 0.0f, 0.0f);
        a->reach(leg.limb, local + glm::vec3(0.0f, leg.sole, 0.0f), 1.0f, sole);
        const float ground = leg.swing < 1.0f ? glm::mix(leg.from.y, leg.to.y, leg.swing) : at.y;
        const glm::vec3 g{local.x, ground - m.feet.y, local.z};
        mean += g.y;
        (leg.home.x < 0.0f ? right : left) += g;
        (leg.home.x < 0.0f ? nr : nl) += 1.0f;
        (leg.home.z < 0.0f ? back : front) += g;
        (leg.home.z < 0.0f ? nb : nf) += 1.0f;
    }

    // ---- The body rides on the feet: height, tilt, and what a blow or a start does to it.
    const glm::vec3 change = dt > 0.0f ? (going - m.lastVelocity) / dt : glm::vec3(0.0f);
    m.lastVelocity = going;
    const glm::vec3 f = ahead(m.yaw);
    const glm::vec3 side{f.z, 0.0f, -f.x}; // the model's +x
    glm::vec2 aim{std::clamp(glm::dot(change, f) * 0.007f, -0.14f, 0.14f),
                  std::clamp(-glm::dot(change, side) * 0.007f, -0.14f, 0.14f)};
    if (m.legs.size() >= 4 && nf > 0.0f && nb > 0.0f && nl > 0.0f && nr > 0.0f) {
        const glm::vec3 fb = front / nf - back / nb;
        const glm::vec3 lr = left / nl - right / nr;
        aim.x -= std::atan2(fb.y, std::max(std::abs(fb.z), 0.1f));
        aim.y += std::atan2(lr.y, std::max(std::abs(lr.x), 0.1f));
    }
    if (m.flying) {
        aim.x -= std::clamp(m.fall * 0.035f, -0.4f, 0.4f);
    }
    glm::vec2 rest = m.tilt - aim;
    settle(rest.x, m.tiltSpeed.x, 0.07f, dt);
    settle(rest.y, m.tiltSpeed.y, 0.07f, dt);
    m.tilt = aim + rest;
    m.crouch += (m.crouchTo - m.crouch) * toward(0.05f, dt);
    for (float leftTime = std::min(dt, 0.1f); leftTime > 0.0f; leftTime -= 1.0f / 240.0f) {
        const float h = std::min(leftTime, 1.0f / 240.0f);
        m.sagSpeed -= (m.sag * 240.0f + m.sagSpeed * 17.0f) * h;
        m.sag += m.sagSpeed * h;
    }
    const float legsCount = std::max(static_cast<float>(m.legs.size()), 1.0f);
    const float ride = m.legs.empty() ? 0.0f : std::clamp(mean / legsCount, -0.4f, 0.4f);
    if (m.body >= 0) {
        const float low = std::clamp(m.sag, -0.25f * m.height, 0.1f * m.height);
        a->shift(m.body, {0.0f, (m.flying ? 0.0f : ride) + low - m.crouch, 0.0f});
        a->bend(m.body, glm::angleAxis(m.tilt.x, glm::vec3(1.0f, 0.0f, 0.0f)) *
                            glm::angleAxis(m.tilt.y, glm::vec3(0.0f, 0.0f, 1.0f)));
    }
}

void Mobs::update(float dt, const glm::vec3& playerFeet) {
    if (dt <= 0.0f) {
        return;
    }
    for (Mob& m : m_mobs) {
        move(m, dt, playerFeet);
        legs(m, dt);
        m_host.place(m.name, m.feet, {0.0f, glm::degrees(m.yaw), 0.0f});

        // ---- What flies at it.
        for (auto& [body, wait] : m.struckBy) {
            wait -= dt;
        }
        std::erase_if(m.struckBy, [](const auto& s) { return s.second <= 0.0f; });
        const glm::vec3 middle = m.feet + glm::vec3(0.0f, 0.55f * m.height, 0.0f);
        const forge::BodyId held = m_host.held();
        for (const forge::BodyId id : m_physics.fastBodiesNear(middle, m.radius + 1.8f, 4.0f)) {
            const bool known = std::any_of(m.struckBy.begin(), m.struckBy.end(),
                                           [&](const auto& s) { return s.first == id.value; });
            if (known || id.value == held.value) {
                continue;
            }
            const glm::vec3 v = m_physics.linearVelocity(id);
            const glm::vec3 at(m_physics.bodyTransform(id)[3]);
            // Will it be here before the next look? At 25 frames a second a crate flies in, strikes
            // and lies still between two of them.
            const glm::vec3 gap = middle - at;
            const float far = glm::length(gap);
            const float closing = glm::dot(v - m.velocity, gap) / std::max(far, 0.01f);
            const float reach = m.radius + 0.28f;
            const glm::vec3 passes = gap - v * (glm::dot(gap, v) / std::max(glm::dot(v, v), 0.01f));
            if (closing <= 0.0f || far - reach > closing * std::max(dt, 1.0f / 60.0f) * 1.4f + 0.05f ||
                glm::length(passes) > reach + 0.5f * m.height) {
                continue; // on its way out, not here yet, or past it
            }
            m.struckBy.emplace_back(id.value, 0.5f);
            m_events.push_back({"struck", m.name, at, v,
                                glm::length(v) * std::cbrt(std::max(m_physics.mass(id), 1.0f)),
                                id.value});
        }
    }
}

} // namespace sandbox
