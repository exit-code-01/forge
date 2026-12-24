// engine/src/anim/Animator.cpp — clip sampling, cross-fade, joint palette (ADR-030).
#include "forge/anim/Skeleton.hpp"

#include <glm/gtc/matrix_transform.hpp>

#include <algorithm>
#include <cmath>
#include <utility>

namespace forge::anim {

namespace {

// Shortest-arc slerp (q and -q are the same rotation: pick the near one),
// falling back to a normalized lerp when the two are nearly parallel.
glm::quat slerpShortest(const glm::quat& a, glm::quat b, float t) {
    float cosTheta = glm::dot(a, b);
    if (cosTheta < 0.0f) {
        b = -b;
        cosTheta = -cosTheta;
    }
    if (cosTheta > 0.9995f) {
        return glm::normalize(a * (1.0f - t) + b * t);
    }
    const float theta = std::acos(cosTheta);
    const float sinTheta = std::sin(theta);
    return (a * std::sin((1.0f - t) * theta) + b * std::sin(t * theta)) / sinTheta;
}

glm::vec3 interpolate(const glm::vec3& a, const glm::vec3& b, float t) { return a + (b - a) * t; }
glm::quat interpolate(const glm::quat& a, const glm::quat& b, float t) {
    return slerpShortest(a, b, t);
}

template <typename T> T sampleTrack(const Track<T>& track, float time, const T& fallback) {
    const std::vector<float>& times = track.times;
    if (times.empty() || track.values.size() < times.size()) {
        return fallback;
    }
    if (time <= times.front()) {
        return track.values.front();
    }
    if (time >= times.back()) {
        return track.values[times.size() - 1];
    }
    const auto upper = std::upper_bound(times.begin(), times.end(), time);
    const auto b = static_cast<size_t>(upper - times.begin());
    const size_t a = b - 1;
    if (track.interpolation == Interpolation::Step) {
        return track.values[a];
    }
    const float span = times[b] - times[a];
    const float alpha = span > 0.0f ? (time - times[a]) / span : 0.0f;
    return interpolate(track.values[a], track.values[b], alpha);
}

glm::mat4 compose(const glm::vec3& t, const glm::quat& r, const glm::vec3& s) {
    glm::mat4 m = glm::mat4_cast(r);
    m[0] *= s.x;
    m[1] *= s.y;
    m[2] *= s.z;
    m[3] = glm::vec4(t, 1.0f);
    return m;
}

// A rotation as axis times angle, the short way round, and back.
glm::vec3 toVector(glm::quat q) {
    if (q.w < 0.0f) {
        q = -q;
    }
    const glm::vec3 v(q.x, q.y, q.z);
    const float s = glm::length(v);
    return s < 1e-6f ? 2.0f * v : v * (2.0f * std::atan2(s, q.w) / s);
}
glm::quat fromVector(const glm::vec3& v) {
    const float angle = glm::length(v);
    if (angle < 1e-6f) {
        return glm::normalize(glm::quat(1.0f, 0.5f * v.x, 0.5f * v.y, 0.5f * v.z));
    }
    return glm::angleAxis(angle, v / angle);
}
// A critically damped spring toward zero, exact for any step.
void decay(glm::vec3& x, glm::vec3& v, float halfLife, float dt) {
    const float y = 2.0f * 0.69314718f / std::max(halfLife, 1e-4f);
    const glm::vec3 j = v + x * y;
    const float e = std::exp(-y * dt);
    x = (x + j * dt) * e;
    v = (v - j * (y * dt)) * e;
}
float angleBetween(const glm::vec3& a, const glm::vec3& b) {
    const float d = glm::length(a) * glm::length(b);
    return d < 1e-9f ? 0.0f : std::acos(std::clamp(glm::dot(a, b) / d, -1.0f, 1.0f));
}

void palette(const Skeleton& skeleton, const std::vector<glm::mat4>& global,
             std::vector<glm::mat4>& out) {
    for (size_t j = 0; j < skeleton.jointNodes.size(); ++j) {
        const auto node = static_cast<size_t>(skeleton.jointNodes[j]);
        out.push_back(skeleton.root * global[node] * skeleton.inverseBind[j]);
    }
}

} // namespace

void restPalette(const Skeleton& skeleton, std::vector<glm::mat4>& out) {
    std::vector<glm::mat4> global(skeleton.nodes.size());
    for (size_t i = 0; i < skeleton.nodes.size(); ++i) {
        const Skeleton::Node& n = skeleton.nodes[i];
        const glm::mat4 local = compose(n.translation, n.rotation, n.scale);
        global[i] = n.parent >= 0 ? global[static_cast<size_t>(n.parent)] * local : local;
    }
    palette(skeleton, global, out);
}

Animator::Animator(std::shared_ptr<const Skeleton> skeleton,
                   std::shared_ptr<const std::vector<SkeletalClip>> clips)
    : m_skeleton(std::move(skeleton)), m_clips(std::move(clips)) {}

size_t Animator::jointCount() const { return m_skeleton ? m_skeleton->jointCount() : 0; }

float Animator::duration() const {
    return m_current.clip >= 0 ? (*m_clips)[static_cast<size_t>(m_current.clip)].duration : 0.0f;
}

std::string_view Animator::clipName() const {
    return m_current.clip >= 0
               ? std::string_view((*m_clips)[static_cast<size_t>(m_current.clip)].name)
               : std::string_view();
}

bool Animator::play(std::string_view clip, const PlayOptions& options) {
    if (!m_skeleton || !m_clips) {
        return false;
    }
    int32_t index = -1;
    for (size_t i = 0; i < m_clips->size(); ++i) {
        if ((*m_clips)[i].name == clip) {
            index = static_cast<int32_t>(i);
            break;
        }
    }
    if (index < 0) {
        return false;
    }
    m_stale = true;
    if (index == m_current.clip && !options.restart) {
        m_current.loop = options.loop;
        m_current.speed = options.speed;
        return true;
    }
    const bool inertial = options.inertial || !m_blend.empty();
    if (inertial) {
        ease(options.fade);
        m_blend.clear();
    }
    const bool fade = !inertial && options.fade > 0.0f && m_current.clip >= 0;
    if (fade) {
        // Interrupting a fade: keep whichever layer dominates the pose now.
        const bool previousDominates =
            m_previous.clip >= 0 && m_fadeDuration > 0.0f && m_fadeTime < 0.5f * m_fadeDuration;
        m_previous = previousDominates ? m_previous : m_current;
        m_fadeTime = 0.0f;
        m_fadeDuration = options.fade;
    } else {
        m_previous = Layer{};
        m_fadeDuration = 0.0f;
    }
    m_current = Layer{index, 0.0f, options.speed, options.loop};
    if (options.speed < 0.0f) {
        m_current.time = (*m_clips)[static_cast<size_t>(index)].duration;
    }
    return true;
}

void Animator::advance(Layer& layer, float dt) const {
    if (layer.clip < 0) {
        return;
    }
    const float length = (*m_clips)[static_cast<size_t>(layer.clip)].duration;
    layer.time += dt * layer.speed;
    if (length <= 0.0f) {
        layer.time = 0.0f;
    } else if (layer.loop) {
        layer.time = std::fmod(layer.time, length);
        if (layer.time < 0.0f) {
            layer.time += length;
        }
    } else {
        layer.time = std::clamp(layer.time, 0.0f, length); // holds the last pose
    }
}

void Animator::update(float dtSeconds) {
    m_stale = true;
    m_pending += dtSeconds;
    if (!m_blend.empty()) {
        m_phase = std::fmod(m_phase + m_cycles * dtSeconds, 1.0f);
        if (m_phase < 0.0f) {
            m_phase += 1.0f;
        }
    }
    if (m_over.clip >= 0) {
        advance(m_over, dtSeconds);
        if (!m_over.loop && m_over.time >= length(m_over.clip)) {
            stopOver();
        }
    }
    if (m_travelNode >= 0 && m_current.clip >= 0) {
        const glm::vec3 before = travelAt(m_current);
        const float was = m_current.time;
        advance(m_current, dtSeconds);
        glm::vec3 way = travelAt(m_current) - before;
        if (m_current.loop && m_current.speed > 0.0f && m_current.time < was) { // came round
            Layer end = m_current;
            end.time = length(m_current.clip);
            way += travelAt(end);
        }
        m_travel += way;
    } else {
        advance(m_current, dtSeconds);
    }
    if (m_previous.clip >= 0) {
        advance(m_previous, dtSeconds);
        m_fadeTime += dtSeconds;
        if (m_fadeTime >= m_fadeDuration) {
            m_previous = Layer{};
        }
    }
}

void Animator::samplePose(const Layer& layer, std::vector<Pose>& pose) const {
    const Skeleton& skeleton = *m_skeleton;
    pose.resize(skeleton.nodes.size());
    for (size_t i = 0; i < skeleton.nodes.size(); ++i) {
        const Skeleton::Node& n = skeleton.nodes[i];
        pose[i] = Pose{n.translation, n.rotation, n.scale};
    }
    if (layer.clip < 0) {
        return;
    }
    for (const NodeChannel& channel : (*m_clips)[static_cast<size_t>(layer.clip)].channels) {
        if (channel.node < 0 || static_cast<size_t>(channel.node) >= pose.size()) {
            continue;
        }
        Pose& p = pose[static_cast<size_t>(channel.node)];
        p.t = sampleTrack(channel.translation, layer.time, p.t);
        p.r = glm::normalize(sampleTrack(channel.rotation, layer.time, p.r));
        p.s = sampleTrack(channel.scale, layer.time, p.s);
    }
}

void Animator::basePose(float ahead, std::vector<Pose>& pose) const {
    const auto later = [&](Layer layer) {
        advance(layer, ahead);
        return layer;
    };
    if (!m_blend.empty()) {
        float sum = 0.0f;
        const float phase = std::fmod(m_phase + m_cycles * ahead + 1.0f, 1.0f);
        std::vector<Pose>& one = m_poseB;
        for (const BlendClip& b : m_blend) {
            if (b.clip < 0 || b.weight <= 0.0f) {
                continue;
            }
            samplePose(Layer{b.clip, phase * length(b.clip), 1.0f, true}, one);
            if (sum == 0.0f) {
                pose = one;
            } else { // running mean: each step mixes the new one in by its share so far
                const float w = b.weight / (sum + b.weight);
                for (size_t i = 0; i < pose.size(); ++i) {
                    pose[i].t = interpolate(pose[i].t, one[i].t, w);
                    pose[i].r = slerpShortest(pose[i].r, one[i].r, w);
                    pose[i].s = interpolate(pose[i].s, one[i].s, w);
                }
            }
            sum += b.weight;
        }
        if (sum == 0.0f) {
            samplePose(Layer{}, pose);
        }
    } else {
        samplePose(later(m_current), pose);
        if (m_previous.clip >= 0 && m_fadeDuration > 0.0f) {
            // Cross-fade: previous (weight 1-w) -> current (weight w).
            samplePose(later(m_previous), m_poseB);
            const float w = std::clamp((m_fadeTime + ahead) / m_fadeDuration, 0.0f, 1.0f);
            for (size_t i = 0; i < pose.size(); ++i) {
                pose[i].t = interpolate(m_poseB[i].t, pose[i].t, w);
                pose[i].r = slerpShortest(m_poseB[i].r, pose[i].r, w);
                pose[i].s = interpolate(m_poseB[i].s, pose[i].s, w);
            }
        }
    }
    if (m_travelNode >= 0 && static_cast<size_t>(m_travelNode) < pose.size()) {
        const glm::vec3& rest = m_skeleton->nodes[static_cast<size_t>(m_travelNode)].translation;
        glm::vec3& t = pose[static_cast<size_t>(m_travelNode)].t;
        t.x = rest.x; // the caller moves the body by it instead
        t.z = rest.z;
    }
    if (m_over.clip >= 0) {
        samplePose(later(m_over), m_poseB);
        for (size_t i = 0; i < pose.size(); ++i) {
            const float w = m_overWeight[i];
            if (w > 0.0f) {
                pose[i].t = interpolate(pose[i].t, m_poseB[i].t, w);
                pose[i].r = slerpShortest(pose[i].r, m_poseB[i].r, w);
                pose[i].s = interpolate(pose[i].s, m_poseB[i].s, w);
            }
        }
    }
}

void Animator::turnAbout(int32_t node, const glm::quat& turn) const {
    const std::vector<Skeleton::Node>& nodes = m_skeleton->nodes;
    const auto first = static_cast<size_t>(node);
    const glm::vec3 pivot(m_global[first][3]);
    const glm::mat4 r = glm::mat4_cast(turn);
    m_below.assign(nodes.size(), 0);
    m_below[first] = 1;
    for (size_t i = first; i < nodes.size(); ++i) { // parents come first
        const int32_t parent = nodes[i].parent;
        if (i != first && (parent < 0 || m_below[static_cast<size_t>(parent)] == 0)) {
            continue;
        }
        m_below[i] = 1;
        const glm::vec3 at(m_global[i][3]);
        m_global[i][3] = glm::vec4(0.0f, 0.0f, 0.0f, 1.0f);
        m_global[i] = r * m_global[i];
        m_global[i][3] = glm::vec4(pivot + turn * (at - pivot), 1.0f);
    }
}

void Animator::evaluate() const {
    if (!m_stale || !m_skeleton) {
        return;
    }
    m_stale = false;
    const Skeleton& skeleton = *m_skeleton;
    const size_t count = skeleton.nodes.size();
    const float dt = std::exchange(m_pending, 0.0f);
    basePose(0.0f, m_poseA);

    // ---- Inertialisation: what was on screen, minus what the new clip shows, dies away.
    if (m_ease > 0.0f && m_last.size() == count) {
        constexpr float kPeek = 1.0f / 60.0f;
        std::vector<Pose> next;
        basePose(kPeek, next); // where the new one is heading: only the difference in speed counts
        m_offsets.resize(count);
        const bool known = m_lastBut1.size() == count && m_lastDt > 1e-4f && m_lastDt < 0.1f;
        for (size_t i = 0; i < count; ++i) {
            Offset& o = m_offsets[i];
            o.t = m_last[i].t - m_poseA[i].t;
            o.r = toVector(m_last[i].r * glm::conjugate(m_poseA[i].r));
            o.tv = -(next[i].t - m_poseA[i].t) / kPeek;
            o.rv = -toVector(next[i].r * glm::conjugate(m_poseA[i].r)) / kPeek;
            if (known) {
                o.tv += (m_last[i].t - m_lastBut1[i].t) / m_lastDt;
                o.rv += toVector(m_last[i].r * glm::conjugate(m_lastBut1[i].r)) / m_lastDt;
            }
            const float fastest = 14.0f; // rad/s: a jerk in the source must not whip a limb round
            if (const float speed = glm::length(o.rv); speed > fastest) {
                o.rv *= fastest / speed;
            }
        }
        m_halfLife = 0.4f * m_ease;
        m_sinceEaseStart = 0.0f;
    }
    m_ease = 0.0f;
    if (m_halfLife > 0.0f) {
        m_sinceEaseStart += dt;
        for (size_t i = 0; i < count; ++i) {
            Offset& o = m_offsets[i];
            decay(o.t, o.tv, m_halfLife, dt);
            decay(o.r, o.rv, m_halfLife, dt);
            m_poseA[i].t += o.t;
            m_poseA[i].r = glm::normalize(fromVector(o.r) * m_poseA[i].r);
        }
        if (m_sinceEaseStart > 12.0f * m_halfLife) {
            m_halfLife = 0.0f;
        }
    }
    if (dt > 0.0f) { // evaluated twice in one frame (the caller sets the feet): one step only
        m_lastBut1.swap(m_last);
        m_lastDt = dt;
    }
    m_last = m_poseA;

    m_global.resize(count);
    for (size_t i = 0; i < count; ++i) {
        const glm::mat4 local = compose(m_poseA[i].t, m_poseA[i].r, m_poseA[i].s);
        const int32_t parent = skeleton.nodes[i].parent;
        m_global[i] = parent >= 0 ? m_global[static_cast<size_t>(parent)] * local : local;
    }
    if (m_bends.empty() && m_swings.empty() && m_limbs.empty() && m_shifts.empty()) {
        return;
    }

    // ---- On top, in model space. The import correction turns and scales; undo it for our axes.
    const glm::mat4 toNodes = glm::inverse(skeleton.root);
    const glm::quat axes = glm::normalize(glm::quat_cast(
        glm::mat3(glm::normalize(glm::vec3(toNodes[0])), glm::normalize(glm::vec3(toNodes[1])),
                  glm::normalize(glm::vec3(toNodes[2])))));
    const auto inNodes = [&](const glm::quat& q) { return axes * q * glm::conjugate(axes); };
    for (const auto& [node, offset] : m_shifts) {
        const glm::vec3 by(toNodes * glm::vec4(offset, 0.0f));
        m_below.assign(count, 0);
        m_below[static_cast<size_t>(node)] = 1;
        for (size_t i = static_cast<size_t>(node); i < count; ++i) {
            const int32_t parent = skeleton.nodes[i].parent;
            if (m_below[i] != 0 || (parent >= 0 && m_below[static_cast<size_t>(parent)] != 0)) {
                m_below[i] = 1;
                m_global[i][3] += glm::vec4(by, 0.0f);
            }
        }
    }
    for (const auto& [node, turn] : m_bends) {
        turnAbout(node, inNodes(turn));
    }
    for (Swing& s : m_swings) { // a little under-damped: it swings back once
        constexpr float kStiff = 190.0f;
        constexpr float kDamp = 15.0f;
        for (float left = std::min(dt, 0.1f); left > 0.0f; left -= 1.0f / 240.0f) {
            const float h = std::min(left, 1.0f / 240.0f);
            s.speed -= (s.angle * kStiff + s.speed * kDamp) * h;
            s.angle += s.speed * h;
        }
        if (const float a = glm::length(s.angle); a > 0.9f) {
            s.angle *= 0.9f / a;
        }
        turnAbout(s.node, inNodes(fromVector(s.angle)));
    }
    std::erase_if(m_swings, [](const Swing& s) {
        return glm::dot(s.angle, s.angle) < 1e-6f && glm::dot(s.speed, s.speed) < 1e-4f;
    });

    // ---- Limbs reach: the middle joint opens or closes to the right distance, then the whole
    // limb swings to the target.
    for (Limb& limb : m_limbs) {
        const auto at = [&](int32_t n) { return glm::vec3(m_global[static_cast<size_t>(n)][3]); };
        const glm::vec3 a = at(limb.upper);
        const glm::vec3 b = at(limb.lower);
        const glm::vec3 c = at(limb.end);
        limb.clipEnd = glm::vec3(skeleton.root * glm::vec4(c, 1.0f));
        if (limb.weight <= 0.001f) {
            continue;
        }
        const glm::vec3 wanted(toNodes * glm::vec4(limb.target, 1.0f));
        const glm::vec3 t = c + (wanted - c) * std::min(limb.weight, 1.0f);
        const float ab = glm::length(b - a);
        const float bc = glm::length(c - b);
        if (ab < 1e-5f || bc < 1e-5f) {
            continue;
        }
        const float most = (ab + bc) * 0.9995f;
        const float least = std::abs(ab - bc) * 1.001f + 1e-5f;
        const float reachTo = std::clamp(glm::length(t - a), least, most);
        const float inside = angleBetween(a - b, c - b); // the angle of the middle joint now
        const float wantInside = std::acos(std::clamp(
            (ab * ab + bc * bc - reachTo * reachTo) / (2.0f * ab * bc), -1.0f, 1.0f));
        glm::vec3 hinge = glm::cross(a - b, c - b);
        if (glm::length(hinge) < 0.02f * ab * bc) { // straight: bend toward the pole
            hinge = glm::cross(c - a, axes * limb.pole);
        }
        if (glm::length(hinge) > 1e-8f) {
            turnAbout(limb.lower, glm::angleAxis(wantInside - inside, glm::normalize(hinge)));
        }
        const glm::vec3 from = at(limb.end) - a;
        const glm::vec3 to = t - a;
        const glm::vec3 axis = glm::cross(from, to);
        if (glm::length(axis) > 1e-8f) {
            turnAbout(limb.upper, glm::angleAxis(angleBetween(from, to), glm::normalize(axis)));
        }
        if (limb.turnEnd.w < 0.99999f) {
            turnAbout(limb.end, inNodes(limb.weight < 1.0f ? glm::slerp(glm::quat(1, 0, 0, 0),
                                                                        limb.turnEnd, limb.weight)
                                                           : limb.turnEnd));
        }
    }
}

void Animator::appendPalette(std::vector<glm::mat4>& out) const {
    if (!m_skeleton) {
        return;
    }
    evaluate();
    if (m_stowed.empty()) {
        palette(*m_skeleton, m_global, out);
        return;
    }
    std::vector<glm::mat4> drawn = m_global;
    std::vector<int32_t> under(drawn.size(), -1); // the stowed node one hangs from
    for (size_t i = 0; i < drawn.size(); ++i) {
        const int32_t parent = m_skeleton->nodes[i].parent;
        if (std::find(m_stowed.begin(), m_stowed.end(), static_cast<int32_t>(i)) != m_stowed.end()) {
            under[i] = static_cast<int32_t>(i);
        }
        if (parent >= 0 && under[static_cast<size_t>(parent)] >= 0) {
            under[i] = under[static_cast<size_t>(parent)];
        }
        if (under[i] >= 0) {
            const glm::vec4 joint = m_global[static_cast<size_t>(under[i])][3];
            drawn[i] = glm::mat4(0.0f);
            drawn[i][3] = joint;
        }
    }
    palette(*m_skeleton, drawn, out);
}

// ---- Closer looks (ADR-046)

int32_t Animator::find(std::string_view clip) const {
    for (size_t i = 0; m_clips && i < m_clips->size(); ++i) {
        if ((*m_clips)[i].name == clip) {
            return static_cast<int32_t>(i);
        }
    }
    return -1;
}

int32_t Animator::node(std::string_view name) const {
    for (size_t i = 0; m_skeleton && i < m_skeleton->nodes.size(); ++i) {
        if (m_skeleton->nodes[i].name == name) {
            return static_cast<int32_t>(i);
        }
    }
    return -1;
}

float Animator::length(int32_t clip) const {
    return clip >= 0 && m_clips && static_cast<size_t>(clip) < m_clips->size()
               ? (*m_clips)[static_cast<size_t>(clip)].duration
               : 0.0f;
}

void Animator::ease(float fade) {
    m_ease = std::max(m_ease, std::max(fade, 0.001f));
    m_stale = true;
}

void Animator::playBlend(std::span<const BlendClip> clips, float cyclesPerSecond, float fade) {
    if (m_blend.empty()) {
        ease(std::max(fade, 0.12f));
        m_current = Layer{};
        m_previous = Layer{};
    } else if (fade > 0.0f) {
        ease(fade);
    }
    m_blend.assign(clips.begin(), clips.end());
    m_cycles = cyclesPerSecond;
    m_stale = true;
}

bool Animator::playOver(std::string_view clip, int32_t from, const PlayOptions& options) {
    const int32_t index = find(clip);
    if (index < 0 || from < 0) {
        return false;
    }
    if (m_over.clip == index && !options.restart) {
        m_over.speed = options.speed;
        m_over.loop = options.loop;
        return true;
    }
    const std::vector<Skeleton::Node>& nodes = m_skeleton->nodes;
    m_overWeight.assign(nodes.size(), 0.0f);
    m_overWeight[static_cast<size_t>(from)] = 1.0f;
    for (size_t i = static_cast<size_t>(from); i < nodes.size(); ++i) {
        const int32_t parent = nodes[i].parent;
        if (parent >= 0 && m_overWeight[static_cast<size_t>(parent)] > 0.0f) {
            m_overWeight[i] = 1.0f;
        }
    }
    // The node under it takes half, or the waist would have a hard seam.
    if (const int32_t under = nodes[static_cast<size_t>(from)].parent; under >= 0) {
        m_overWeight[static_cast<size_t>(under)] =
            nodes[static_cast<size_t>(under)].parent >= 0 &&
                    nodes[static_cast<size_t>(nodes[static_cast<size_t>(under)].parent)].parent >= 0
                ? 0.5f
                : 0.0f; // never the hips or the root
    }
    ease(options.fade);
    m_over = Layer{index, 0.0f, options.speed, options.loop};
    return true;
}

void Animator::stopOver(float fade) {
    if (m_over.clip >= 0) {
        ease(fade);
        m_over = Layer{};
    }
}

glm::vec3 Animator::travelAt(const Layer& layer) const {
    if (layer.clip < 0) {
        return glm::vec3(0.0f);
    }
    for (const NodeChannel& c : (*m_clips)[static_cast<size_t>(layer.clip)].channels) {
        if (c.node == m_travelNode && !c.translation.values.empty()) {
            const glm::vec3 first = c.translation.values.front();
            const glm::vec3 way = sampleTrack(c.translation, layer.time, first) - first;
            const glm::vec3 out(m_skeleton->root * glm::vec4(way, 0.0f));
            return {out.x, 0.0f, out.z};
        }
    }
    return glm::vec3(0.0f);
}

glm::vec3 Animator::takeTravel() { return std::exchange(m_travel, glm::vec3(0.0f)); }

void Animator::bend(int32_t node, const glm::quat& rotation) {
    if (node < 0) {
        return;
    }
    m_stale = true;
    const bool none = std::abs(rotation.w) > 0.999999f;
    for (auto it = m_bends.begin(); it != m_bends.end(); ++it) {
        if (it->first == node) {
            if (none) {
                m_bends.erase(it);
            } else {
                it->second = rotation;
            }
            return;
        }
    }
    if (!none) {
        m_bends.emplace_back(node, rotation);
        std::sort(m_bends.begin(), m_bends.end(), // parents before children
                  [](const auto& a, const auto& b) { return a.first < b.first; });
    }
}

void Animator::knock(int32_t node, const glm::vec3& push) {
    if (node < 0) {
        return;
    }
    m_stale = true;
    for (Swing& s : m_swings) {
        if (s.node == node) {
            s.speed += push;
            return;
        }
    }
    m_swings.push_back({node, glm::vec3(0.0f), push});
    std::sort(m_swings.begin(), m_swings.end(),
              [](const Swing& a, const Swing& b) { return a.node < b.node; });
}

int32_t Animator::addLimb(int32_t upper, int32_t lower, int32_t end, const glm::vec3& pole) {
    if (upper < 0 || lower < 0 || end < 0) {
        return -1;
    }
    Limb limb;
    limb.upper = upper;
    limb.lower = lower;
    limb.end = end;
    limb.pole = pole;
    m_limbs.push_back(limb);
    return static_cast<int32_t>(m_limbs.size()) - 1;
}

void Animator::reach(int32_t limb, const glm::vec3& target, float weight,
                     const glm::quat& turnEnd) {
    if (limb < 0 || static_cast<size_t>(limb) >= m_limbs.size()) {
        return;
    }
    Limb& l = m_limbs[static_cast<size_t>(limb)];
    l.target = target;
    l.weight = weight;
    l.turnEnd = turnEnd.w < 0.0f ? -turnEnd : turnEnd;
    m_stale = true;
}

void Animator::shift(int32_t node, const glm::vec3& offset) {
    if (node < 0) {
        return;
    }
    m_stale = true;
    for (auto& [n, o] : m_shifts) {
        if (n == node) {
            o = offset;
            return;
        }
    }
    m_shifts.emplace_back(node, offset);
}

void Animator::stow(int32_t node, bool away) {
    if (node < 0) {
        return;
    }
    const auto it = std::find(m_stowed.begin(), m_stowed.end(), node);
    if (away && it == m_stowed.end()) {
        m_stowed.push_back(node);
    } else if (!away && it != m_stowed.end()) {
        m_stowed.erase(it);
    }
}

glm::vec3 Animator::limbEnd(int32_t limb) const {
    evaluate();
    return limb >= 0 && static_cast<size_t>(limb) < m_limbs.size()
               ? m_limbs[static_cast<size_t>(limb)].clipEnd
               : glm::vec3(0.0f);
}

glm::mat4 Animator::nodeTransform(int32_t node) const {
    evaluate();
    return m_skeleton && node >= 0 && static_cast<size_t>(node) < m_global.size()
               ? m_skeleton->root * m_global[static_cast<size_t>(node)]
               : glm::mat4(1.0f);
}

} // namespace forge::anim
