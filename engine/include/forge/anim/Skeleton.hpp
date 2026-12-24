// engine/include/forge/anim/Skeleton.hpp
//
// Skeletal animation (ADR-030) — the organic-character half of the anim
// layer; Clip.hpp stays the rigid-prop half. Data comes from glTF (cgltf,
// src/assets/GltfLoader.cpp); this header is plain data + the Animator:
//
//   Skeleton      the file's node hierarchy (rest pose, parents first), the
//                 joints that deform meshes (node + inverse bind matrix), and
//                 the per-model import correction as a root matrix.
//   SkeletalClip  per-node translation / rotation / scale tracks, seconds.
//                 LINEAR (vec3 lerp, quaternion slerp) and STEP; glTF
//                 CUBICSPLINE is imported as LINEAR through its key values
//                 (tangents dropped).
//   Animator      one per animated entity: plays a clip (loop, speed), cross-
//                 fades between two clips over a set time, and writes the
//                 joint palette the skinned shaders read:
//                     palette[j] = root * global(jointNode[j]) * inverseBind[j]
//
// For characters one looks at closely (ADR-046) an Animator can do more; all of
// it is optional and costs nothing while unused:
//   inertial changes  the old movement's offset and speed die away under the new
//                     clip, instead of two poses being mixed (PlayOptions::inertial);
//   playBlend         several loops at one shared phase, by weight (walk/run/strafe);
//   playOver          a second clip on part of the body (throwing while running);
//   travel            the root node's way is taken out and handed to the caller;
//   bend / knock      rotations put on top: looking, leaning, springs for blows;
//   limbs             two-bone IK, so that feet and hands reach a given point.
// Model space here is what the entity's transform is applied to (Y up, metres).
//
// Rigid parts of an animated file (a sword parented to a hand node, a
// node-animated door leaf) are joints too: one joint, weight 1, identity
// inverse bind — the same GPU path serves both.

#pragma once

#include <glm/gtc/quaternion.hpp>
#include <glm/mat4x4.hpp>
#include <glm/vec3.hpp>

#include <cstdint>
#include <memory>
#include <span>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace forge::anim {

struct Skeleton {
    struct Node {
        std::string name;
        int32_t parent = -1;         // index into nodes; parents always precede children
        glm::vec3 translation{0.0f}; // rest pose, local to the parent
        glm::quat rotation{1.0f, 0.0f, 0.0f, 0.0f};
        glm::vec3 scale{1.0f};
    };
    std::vector<Node> nodes;
    std::vector<int32_t> jointNodes;    // joint j -> node index
    std::vector<glm::mat4> inverseBind; // joint j: bind (mesh) space -> joint space
    glm::mat4 root{1.0f};               // import correction (scale / up-axis), above all

    [[nodiscard]] size_t jointCount() const { return jointNodes.size(); }
};

enum class Interpolation : uint8_t { Linear, Step };

template <typename T> struct Track {
    std::vector<float> times; // seconds, ascending
    std::vector<T> values;
    Interpolation interpolation = Interpolation::Linear;
};

struct NodeChannel {
    int32_t node = -1;
    Track<glm::vec3> translation; // empty track = node keeps its rest value
    Track<glm::quat> rotation;
    Track<glm::vec3> scale;
};

struct SkeletalClip {
    std::string name;
    float duration = 0.0f; // seconds (the last key of any track)
    std::vector<NodeChannel> channels;
};

struct PlayOptions {
    bool loop = true;
    float speed = 1.0f;   // 1 = authored rate; negative plays backwards
    float fade = 0.2f;    // seconds to cross-fade from the current clip (0 = cut)
    bool restart = false; // replaying the CURRENT clip restarts it only if set
    bool inertial = false; // fade by inertialisation (see above) instead of a cross-fade
};

// One loop of a blend: an index from Animator::find and its share.
struct BlendClip {
    int32_t clip = -1;
    float weight = 0.0f;
};

// Rest-pose palette (no clip applied): what an un-animated entity draws, and
// what the importer skins on the CPU to report bind-pose bounds.
void restPalette(const Skeleton& skeleton, std::vector<glm::mat4>& out);

class Animator {
public:
    Animator() = default;
    Animator(std::shared_ptr<const Skeleton> skeleton,
             std::shared_ptr<const std::vector<SkeletalClip>> clips);

    // Starts `clip` (cross-fading from whatever plays now). Returns false if
    // the clip is unknown — the current animation keeps playing. Playing the
    // clip that is already current only updates loop/speed (unless restart).
    bool play(std::string_view clip, const PlayOptions& options = {});
    void update(float dtSeconds);
    // Appends jointCount() matrices (model space) for the skinned shaders.
    void appendPalette(std::vector<glm::mat4>& out) const;

    [[nodiscard]] bool valid() const { return m_skeleton != nullptr; }
    [[nodiscard]] size_t jointCount() const;
    [[nodiscard]] bool playing() const { return m_current.clip >= 0; }
    [[nodiscard]] float time() const { return m_current.time; } // seconds into the clip
    [[nodiscard]] float duration() const;                       // of the current clip
    [[nodiscard]] std::string_view clipName() const;            // "" when none

    // ---- Closer looks (ADR-046)
    [[nodiscard]] int32_t find(std::string_view clip) const;   // -1: none
    [[nodiscard]] int32_t node(std::string_view name) const;   // -1: none
    [[nodiscard]] float length(int32_t clip) const;            // seconds
    // Loops of one gait family, all at the same phase (0..1). Weights need not sum to 1.
    // Coming from anything else, or with fade > 0, the change is inertial.
    void playBlend(std::span<const BlendClip> clips, float cyclesPerSecond, float fade = 0.0f);
    [[nodiscard]] float phase() const { return m_phase; }
    void setPhase(float phase) { m_phase = phase; }
    // A clip on `from` and everything below it, over whatever plays. `soft` nodes between the
    // hips and `from` take part of it. Ends by itself unless it loops.
    bool playOver(std::string_view clip, int32_t from, const PlayOptions& options = {});
    void stopOver(float fade = 0.2f);
    [[nodiscard]] bool overPlaying() const { return m_over.clip >= 0; }
    [[nodiscard]] float overTime() const { return m_over.time; }
    // The next evaluated pose starts from where the body is now, whatever changed.
    void ease(float fade);
    // Takes the node's ground travel out of clips played with play(). takeTravel: since the last call.
    void setTravelNode(int32_t node) { m_travelNode = node; }
    [[nodiscard]] glm::vec3 takeTravel();
    // A rotation in model space on top of a node's own, kept until changed.
    void bend(int32_t node, const glm::quat& rotation);
    // Sets a node swinging: an angular push (rad/s, model space axis). It springs back.
    void knock(int32_t node, const glm::vec3& push);
    // IK. The limb bends the way the clip bends it, or toward `pole` where it is straight.
    int32_t addLimb(int32_t upper, int32_t lower, int32_t end, const glm::vec3& pole);
    void reach(int32_t limb, const glm::vec3& target, float weight,
               const glm::quat& turnEnd = glm::quat(1.0f, 0.0f, 0.0f, 0.0f));
    // Moves a node (the hips) and everything on it, before the limbs reach.
    void shift(int32_t node, const glm::vec3& offset);
    // Not drawn from this node down (it shrinks into its joint). The pose itself does not change.
    void stow(int32_t node, bool away);
    // Where the clip alone puts a limb's end, model space: what the caller corrects.
    [[nodiscard]] glm::vec3 limbEnd(int32_t limb) const;
    // A node in model space, as drawn.
    [[nodiscard]] glm::mat4 nodeTransform(int32_t node) const;

private:
    struct Layer {
        int32_t clip = -1;
        float time = 0.0f;
        float speed = 1.0f;
        bool loop = true;
    };
    struct Pose { // local TRS per node
        glm::vec3 t;
        glm::quat r;
        glm::vec3 s;
    };
    struct Offset { // what is left of an older movement: value and speed
        glm::vec3 t{0.0f}, tv{0.0f};
        glm::vec3 r{0.0f}, rv{0.0f}; // rotation vector
    };
    struct Swing {
        int32_t node = -1;
        glm::vec3 angle{0.0f}, speed{0.0f};
    };
    struct Limb {
        int32_t upper = -1, lower = -1, end = -1;
        glm::vec3 pole{0.0f, 0.0f, 1.0f};
        glm::vec3 target{0.0f};
        glm::quat turnEnd{1.0f, 0.0f, 0.0f, 0.0f};
        float weight = 0.0f;
        glm::vec3 clipEnd{0.0f};
    };
    void advance(Layer& layer, float dt) const;
    void samplePose(const Layer& layer, std::vector<Pose>& pose) const;
    void basePose(float ahead, std::vector<Pose>& pose) const; // clip or blend, and what is over it
    void evaluate() const;                                     // fills m_global if it is out of date
    void turnAbout(int32_t node, const glm::quat& turn) const; // with everything on it
    [[nodiscard]] glm::vec3 travelAt(const Layer& layer) const;

    std::shared_ptr<const Skeleton> m_skeleton;
    std::shared_ptr<const std::vector<SkeletalClip>> m_clips;
    Layer m_current;
    Layer m_previous; // fading OUT while m_current fades in
    float m_fadeTime = 0.0f;
    float m_fadeDuration = 0.0f;
    std::vector<BlendClip> m_blend; // not empty: the base is a blend, m_current is idle
    float m_phase = 0.0f;
    float m_cycles = 0.0f;
    Layer m_over;
    std::vector<float> m_overWeight; // per node
    int32_t m_travelNode = -1;
    glm::vec3 m_travel{0.0f};
    std::vector<std::pair<int32_t, glm::quat>> m_bends;
    std::vector<std::pair<int32_t, glm::vec3>> m_shifts;
    std::vector<int32_t> m_stowed;
    // Scratch and what evaluate() keeps between frames (appendPalette is hot and const).
    mutable std::vector<Pose> m_poseA;
    mutable std::vector<Pose> m_poseB;
    mutable std::vector<glm::mat4> m_global;
    mutable std::vector<Pose> m_last;     // the pose last drawn, before anything was put on top
    mutable std::vector<Pose> m_lastBut1; // and the one before: its speed
    mutable std::vector<Offset> m_offsets;
    mutable std::vector<Swing> m_swings;
    mutable std::vector<Limb> m_limbs;
    mutable std::vector<char> m_below; // turnAbout's scratch
    mutable float m_ease = 0.0f;       // > 0: a change waits to be eased over this long
    mutable float m_halfLife = 0.0f;   // of the offsets; 0 = none left
    mutable float m_sinceEaseStart = 0.0f;
    mutable float m_lastDt = 0.0f;
    mutable float m_pending = 0.0f; // time since the last evaluation
    mutable bool m_stale = true;
};

} // namespace forge::anim
