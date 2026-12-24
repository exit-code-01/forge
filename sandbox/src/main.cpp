// sandbox/src/main.cpp — P2 demo
// Order matters: ECS first (works on ANY machine, even headless CI), then the
// window (headless CI dies here, gracefully), then the renderer — which is
// OPTIONAL: no Vulkan means warn and keep running windowed.
// Window must precede VulkanContext: the surface extensions come from GLFW.

#include "FramePacer.hpp"
#include "Body.hpp"
#include "Book.hpp"
#include "BootScreen.hpp"
#include "ChaseCamera.hpp"
#include "GameUi.hpp"
#include "PlayLog.hpp"
#include "MaterialLibrary.hpp"
#include "Mobs.hpp"

#include "forge/anim/Clip.hpp"
#include "forge/anim/Skeleton.hpp"
#include "forge/assets/Assets.hpp"
#include "forge/audio/Audio.hpp"
#include "forge/ecs/Registry.hpp"
#include "forge/forge.hpp"
#include "forge/fx/Particles.hpp"
#include "forge/nav/NavGrid.hpp"
#include "forge/physics/PhysicsWorld.hpp"
#include "forge/platform/DisplayHdr.hpp"
#include "forge/platform/Window.hpp"
#include "forge/renderer/Model.hpp"
#include "forge/renderer/Renderer.hpp"
#include "forge/renderer/VulkanContext.hpp"
#include "forge/scripting/ScriptEngine.hpp"
#include "forge/ui/EditorUi.hpp"
#include "forge/world/World.hpp"

#include <imgui.h>

// ImGuizmo requires imgui.h BEFORE it (it includes nothing itself) — the
// blank line keeps clang-format from alphabetizing them into a broken order.
#include <ImGuizmo.h>

#include <glm/gtc/matrix_transform.hpp>
#include <glm/gtc/quaternion.hpp>
#include <glm/vec3.hpp>

#include <algorithm>
#include <array>
#include <cctype>
#include <charconv>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <exception>
#include <filesystem>
#include <fstream>
#include <functional>
#include <initializer_list>
#include <iterator>
#include <map>
#include <memory>
#include <optional>
#include <sstream>
#include <string>
#include <string_view>
#include <thread>
#include <unordered_map>
#include <vector>

#if defined(_WIN32)
#include <process.h>
#define FORGE_GETPID _getpid
#else
#include <unistd.h>
#define FORGE_GETPID getpid
#endif

namespace {

struct Transform {
    glm::vec3 position{0.0f};
};
struct Velocity {
    glm::vec3 value{0.0f};
};

void ecsDemo() {
    forge::ecs::Registry registry;

    const auto a = registry.create();
    const auto b = registry.create();
    const auto c = registry.create();
    registry.emplace<Transform>(a);
    registry.emplace<Velocity>(a, glm::vec3{1.0f, 0.0f, 0.0f});
    registry.emplace<Transform>(b);
    registry.emplace<Velocity>(b, glm::vec3{0.0f, 2.0f, 0.0f});
    registry.emplace<Transform>(c); // no Velocity: must be skipped by the view

    constexpr float dt = 0.1f;
    for (int step = 0; step < 3; ++step) {
        registry.each<Transform, Velocity>(
            [](forge::ecs::Entity, Transform& t, Velocity& v) { t.position += v.value * dt; });
    }
    registry.each<Transform>([](forge::ecs::Entity e, Transform& t) {
        FORGE_INFO("entity {}v{}: pos ({:.1f}, {:.1f}, {:.1f})", e.index, e.generation,
                   t.position.x, t.position.y, t.position.z);
    });

    // Generation safety, demonstrated: destroy b, recycle its slot.
    registry.destroy(b);
    const auto d = registry.create(); // same index as b, NEW generation
    FORGE_INFO("recycled slot: b was {}v{}, d is {}v{}, alive(b)={}", b.index, b.generation,
               d.index, d.generation, registry.alive(b));
}

// Headless physics smoke: proves Jolt init + simulation on ANY machine,
// including CI runners that never get past glfwInit. A cube dropped from
// 3 m must fall and come to rest on the slab (top at y = -0.75, so the
// cube's center settles near -0.25).
void physicsDemo() {
    forge::PhysicsWorld physics;
    physics.addBox({4.0f, 0.1f, 4.0f}, {0.0f, -0.85f, 0.0f}, forge::BodyType::Static);
    const auto cube =
        physics.addBox({0.5f, 0.5f, 0.5f}, {0.0f, 3.0f, 0.0f}, forge::BodyType::Dynamic, 0.4f);

    // Feed update() frame-sized time slices, like a real game loop would —
    // big gulps hit the anti-spiral clamp by design and simulate LESS time
    // than you asked for (found out the honest way; see the P4 devlog).
    const auto simulate = [&physics](float seconds) {
        constexpr float kFrame = 1.0f / 60.0f;
        for (float t = 0.0f; t < seconds; t += kFrame) {
            physics.update(kFrame);
        }
    };

    const float y0 = physics.bodyTransform(cube)[3].y;
    simulate(0.75f); // mid-fall
    const float yMid = physics.bodyTransform(cube)[3].y;
    simulate(3.0f); // bounced and settled
    const float yRest = physics.bodyTransform(cube)[3].y;
    FORGE_INFO("physics drop: y start {:.2f} -> mid-fall {:.2f} -> rest {:.2f}", y0, yMid, yRest);
}

// Headless asset smoke: importers must work on ANY machine, including CI —
// these run before the window and fail LOUDLY if the committed assets or
// the import path regress. Loaders log their own success lines.
void assetDemo() {
    const auto torus = forge::assets::loadMesh("assets/models/torus.obj");
    const auto crate = forge::assets::loadImage("assets/textures/crate.png");
    if (torus.indices.empty() || crate.rgba.empty()) {
        throw std::runtime_error("asset smoke: importer returned empty data");
    }
}

// Headless skeletal-animation smoke (ADR-030): a two-node skeleton and
// hand-built clips exercise STEP and LINEAR sampling, quaternion slerp,
// looping and the timed cross-fade — no file, no GPU, CI-safe.
void animDemo() {
    using namespace forge::anim;
    auto skeleton = std::make_shared<Skeleton>();
    skeleton->nodes.push_back({"root", -1, glm::vec3(0.0f), glm::quat(1, 0, 0, 0), glm::vec3(1)});
    skeleton->nodes.push_back({"tip", 0, glm::vec3(0, 1, 0), glm::quat(1, 0, 0, 0), glm::vec3(1)});
    skeleton->jointNodes = {0, 1};
    skeleton->inverseBind = {glm::mat4(1.0f), glm::translate(glm::mat4(1.0f), glm::vec3(0, -1, 0))};
    auto clips = std::make_shared<std::vector<SkeletalClip>>(2);
    SkeletalClip& slide = (*clips)[0]; // root x: STEP 0 -> 1 -> 2
    slide.name = "slide";
    slide.duration = 2.0f;
    slide.channels.push_back({});
    slide.channels[0].node = 0;
    slide.channels[0].translation = {{0.0f, 1.0f, 2.0f},
                                     {glm::vec3(0), glm::vec3(1, 0, 0), glm::vec3(2, 0, 0)},
                                     Interpolation::Step};
    SkeletalClip& turn = (*clips)[1]; // tip: LINEAR 0 -> 90 deg about Z
    turn.name = "turn";
    turn.duration = 1.0f;
    turn.channels.push_back({});
    turn.channels[0].node = 1;
    turn.channels[0].rotation = {
        {0.0f, 1.0f},
        {glm::quat(1, 0, 0, 0), glm::angleAxis(glm::radians(90.0f), glm::vec3(0, 0, 1))},
        Interpolation::Linear};

    Animator animator(skeleton, clips);
    std::vector<glm::mat4> palette;
    const auto sample = [&]() {
        palette.clear();
        animator.appendPalette(palette);
        return palette;
    };
    const auto expect = [](bool ok, const char* what) {
        if (!ok) {
            throw std::runtime_error(std::string("anim smoke: ") + what);
        }
    };
    const auto near = [](float a, float b) { return std::abs(a - b) < 1e-3f; };
    expect(animator.play("slide", {.loop = true, .speed = 1.0f, .fade = 0.0f}), "play slide");
    animator.update(0.9f);
    expect(near(sample()[0][3].x, 0.0f), "STEP holds the previous key");
    animator.update(0.2f); // t = 1.1
    expect(near(sample()[0][3].x, 1.0f), "STEP jumps at the key");
    animator.update(1.0f); // t = 2.1 -> loops to 0.1
    expect(near(animator.time(), 0.1f) && near(sample()[0][3].x, 0.0f), "loop wraps");
    // Cross-fade 1 s from slide (root x = 0 at t 0.1..0.6) to turn.
    expect(animator.play("turn", {.loop = false, .speed = 1.0f, .fade = 1.0f}), "play turn");
    animator.update(0.5f); // fade 50 %, turn at t = 0.5 -> 45 deg, blended to 22.5 deg
    // Joint 1 maps the bind-space point (0,1,0)+(1,0,0) through the tip's
    // rotation: x = cos(22.5 deg) at 50 % of a fade toward 45 degrees.
    const glm::vec3 p = glm::vec3(sample()[1] * glm::vec4(1, 1, 0, 1));
    expect(near(p.x, std::cos(glm::radians(22.5f))) &&
               near(p.y, 1.0f + std::sin(glm::radians(22.5f))),
           "cross-fade slerps halfway");
    animator.update(1.0f); // fade done; non-looping turn holds its end pose
    const glm::vec3 q = glm::vec3(sample()[1] * glm::vec4(1, 1, 0, 1));
    expect(near(q.x, 0.0f) && near(q.y, 2.0f) && animator.clipName() == "turn", "clamp at end");
    expect(!animator.play("missing"), "unknown clip rejected");
    FORGE_INFO("anim smoke: STEP/LINEAR sampling, slerp, loop and cross-fade OK");
}

// Unit cube, 24 vertices (4 per face so normals are hard), 36 indices.
// Faces are wound CCW seen from OUTSIDE; u cross v == n keeps that true.
void appendFace(std::vector<forge::Vertex>& vertices, std::vector<uint32_t>& indices, glm::vec3 n,
                glm::vec3 u, glm::vec3 v) {
    const auto base = static_cast<uint32_t>(vertices.size());
    vertices.push_back({(n - u - v) * 0.5f, n, {0.0f, 1.0f}});
    vertices.push_back({(n + u - v) * 0.5f, n, {1.0f, 1.0f}});
    vertices.push_back({(n + u + v) * 0.5f, n, {1.0f, 0.0f}});
    vertices.push_back({(n - u + v) * 0.5f, n, {0.0f, 0.0f}});
    indices.insert(indices.end(), {base, base + 1, base + 2, base + 2, base + 3, base});
}

void buildCube(std::vector<forge::Vertex>& vertices, std::vector<uint32_t>& indices) {
    const glm::vec3 x{1, 0, 0};
    const glm::vec3 y{0, 1, 0};
    const glm::vec3 z{0, 0, 1};
    appendFace(vertices, indices, z, x, y);   // +Z
    appendFace(vertices, indices, -z, -x, y); // -Z
    appendFace(vertices, indices, x, -z, y);  // +X
    appendFace(vertices, indices, -x, z, y);  // -X
    appendFace(vertices, indices, y, x, -z);  // +Y
    appendFace(vertices, indices, -y, x, z);  // -Y
}

// ---- Scene components (P7.2): the scene IS the ECS now. The editor's
// hierarchy and inspector operate on these; the renderer consumes the
// DrawItems built from them each frame.
struct Name {
    std::string value;
};
struct TransformC {
    glm::vec3 position{0.0f};
    glm::vec3 eulerDeg{0.0f}; // yaw/pitch/roll editing units; radians internally
    glm::vec3 scale{1.0f};
};
// Draws a MODEL (ADR-030): an index into the host's model table — one part
// for the cube and every legacy OBJ, many for imported glTF. texture/tint/
// emissive layer over the model's own materials by forge::ModelLook's rule.
struct MeshRendererC {
    uint32_t model = 0;
    forge::TextureHandle texture;
    glm::vec3 emissive{0.0f};                    // linear HDR radiance added after lighting
    glm::vec3 tint{1.0f};                        // albedo multiplier
    bool textureOverride = false;                // a named texture replaces authored materials
    float roughness = forge::DrawItem::kInherit; // ADR-033: < 0 = the material's
    float metallic = forge::DrawItem::kInherit;
    // The named surface (ADR-038), in place of `texture` when valid; the
    // second is for state parts (forge::ModelLook).
    forge::MaterialHandle material{};
    forge::MaterialHandle stateMaterial{};
    glm::vec3 anchor{0.0f};    // box projection origin, fixed at spawn
    float drawDistance = 0.0f; // metres; 0 = no limit
    float span = 0.0f;         // DrawItem::span
    bool castsShadow = true;
    bool hidden = false; // not drawn at all, shadow included
    // Where it was drawn last, for temporal anti-aliasing (ADR-038).
    glm::mat4 lastModel{1.0f};
    uint32_t lastJointOffset = forge::DrawItem::kNoJoints;
    uint32_t lastDrawn = 0; // which frame that was (frameNumber)

    void wear(const sandbox::Surface& surface) {
        texture = surface.texture;
        material = surface.material;
        stateMaterial = surface.materialOnUvs;
        textureOverride = surface.named; // explicit: wins over model materials
    }
};
// Entities spawned from an animated model (ADR-030) get one: forge.anim.*
// drives it, the frame loop advances it and uploads its joint palette.
struct AnimatorC {
    forge::anim::Animator animator;
};
struct BodyC {
    forge::BodyId id{};
    bool dynamic = false;
    bool kinematic = false; // scripted mover; physics owns its live transform
};

// std::getenv without MSVC's C4996 noise (read-only use at startup is fine).
const char* envOr(const char* name, const char* fallback) {
#if defined(_MSC_VER)
#pragma warning(push)
#pragma warning(disable : 4996)
#endif
    const char* value = std::getenv(name);
#if defined(_MSC_VER)
#pragma warning(pop)
#endif
    return value != nullptr ? value : fallback;
}

glm::mat4 trs(const TransformC& t) {
    glm::mat4 m = glm::translate(glm::mat4(1.0f), t.position);
    m = glm::rotate(m, glm::radians(t.eulerDeg.y), {0.0f, 1.0f, 0.0f});
    m = glm::rotate(m, glm::radians(t.eulerDeg.x), {1.0f, 0.0f, 0.0f});
    m = glm::rotate(m, glm::radians(t.eulerDeg.z), {0.0f, 0.0f, 1.0f});
    return glm::scale(m, t.scale);
}

// trs()'s rotation (Y, then X, then Z) as a quaternion: colliders that turn
// with the visual (mesh colliders, ADR-032) must use exactly this order.
glm::quat trsRotation(const TransformC& t) {
    return glm::angleAxis(glm::radians(t.eulerDeg.y), glm::vec3(0.0f, 1.0f, 0.0f)) *
           glm::angleAxis(glm::radians(t.eulerDeg.x), glm::vec3(1.0f, 0.0f, 0.0f)) *
           glm::angleAxis(glm::radians(t.eulerDeg.z), glm::vec3(0.0f, 0.0f, 1.0f));
}

// Distance from a point to a model's bounding box under `world` (0 inside).
// Assumes a translate-rotate-scale matrix.
float distanceToBounds(glm::vec3 point, const glm::mat4& world, glm::vec3 lo, glm::vec3 hi) {
    const glm::vec3 offset = point - glm::vec3(world[3]);
    float sum = 0.0f;
    for (int i = 0; i < 3; ++i) {
        const glm::vec3 axis(world[i]);
        const float scale = glm::length(axis);
        if (scale < 1e-6f) {
            continue;
        }
        const float along = glm::dot(offset, axis) / scale; // metres along this box axis
        const float outside = std::max({lo[i] * scale - along, along - hi[i] * scale, 0.0f});
        sum += outside * outside;
    }
    return std::sqrt(sum);
}

// The files in `folder` with one of these extensions, in name order. Assets
// go by their stem: when two files share one, the first is used, with a warning.
std::vector<std::filesystem::path> assetFiles(const std::string& folder,
                                              std::initializer_list<const char*> extensions) {
    std::vector<std::filesystem::path> files;
    for (const auto& entry : std::filesystem::directory_iterator(folder)) {
        std::string ext = entry.path().extension().string();
        std::transform(ext.begin(), ext.end(), ext.begin(),
                       [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
        if (std::find(extensions.begin(), extensions.end(), ext) != extensions.end()) {
            files.push_back(entry.path());
        }
    }
    std::sort(files.begin(), files.end());
    const auto repeated = [&](const std::filesystem::path& path) {
        const auto first = std::find_if(files.begin(), files.end(), [&](const auto& other) {
            return other.stem() == path.stem();
        });
        if (*first == path) {
            return false;
        }
        FORGE_WARN("two files are called '{}': using {}, ignoring {}", path.stem().string(),
                   first->filename().string(), path.filename().string());
        return true;
    };
    std::vector<std::filesystem::path> unique;
    std::copy_if(files.begin(), files.end(), std::back_inserter(unique),
                 [&](const auto& path) { return !repeated(path); });
    return unique;
}

// assets/models/import.ini (ADR-030): per-model import corrections, one
// [stem] section per model — `scale = 0.01`, `rotate = -90 0 0` (degrees,
// X then Y then Z), `hide = NodeA, NodeB` (accessory meshes to skip),
// `pbr = 1` (trust the file's roughness and metallic, ADR-038). Missing
// file or section = identity import. Unknown keys are logged and ignored.
std::unordered_map<std::string, forge::assets::ImportOptions>
loadImportManifest(const std::string& path) {
    std::unordered_map<std::string, forge::assets::ImportOptions> out;
    std::ifstream file(path);
    std::string line;
    std::string section;
    const auto trim = [](const std::string& text) {
        const auto first = text.find_first_not_of(" \t\r");
        const auto last = text.find_last_not_of(" \t\r");
        return first == std::string::npos ? std::string() : text.substr(first, last - first + 1);
    };
    while (std::getline(file, line)) {
        line = trim(line.substr(0, line.find('#')));
        if (line.empty()) {
            continue;
        }
        if (line.front() == '[' && line.back() == ']') {
            section = trim(line.substr(1, line.size() - 2));
            continue;
        }
        const auto eq = line.find('=');
        if (section.empty() || eq == std::string::npos) {
            FORGE_WARN("{}: ignoring line '{}'", path, line);
            continue;
        }
        const std::string key = trim(line.substr(0, eq));
        std::istringstream value(trim(line.substr(eq + 1)));
        auto& options = out[section];
        if (key == "scale") {
            value >> options.scale;
        } else if (key == "rotate") {
            value >> options.rotationDeg.x >> options.rotationDeg.y >> options.rotationDeg.z;
        } else if (key == "pbr") {
            value >> options.pbr;
        } else if (key == "hide") {
            std::string name;
            while (std::getline(value, name, ',')) {
                if (name = trim(name); !name.empty()) {
                    options.hide.push_back(name);
                }
            }
        } else {
            FORGE_WARN("{}: [{}] unknown key '{}'", path, section, key);
        }
    }
    return out;
}

// Headless scripting smoke: VM boot + a C++ <-> Lua round trip, no window
// needed — CI exercises Lua/sol2 on all three OSes.
void scriptDemo() {
    forge::ScriptEngine script;
    script.setGlobal("answer", 21);
    const bool ok =
        script.runString("forge.log('hello from ' .. _VERSION .. ', answer*2 = ' .. (answer * 2))");
    if (!ok) {
        throw std::runtime_error("script smoke failed");
    }
}

// ---- Week 10 (ship): the user's knobs + run progress, one tiny ini.
// key=value lines, no sections, unknown keys ignored — deliberately dumb.
struct GameSettings {
    float mouseSensitivity = 0.14f;
    bool invertY = false;
    float masterVolume = 1.0f;
    bool fullscreen = true;   // ADR-035: a normal launch starts fullscreen
    bool vsync = true;        // ADR-037: on (FIFO) by default; off = MAILBOX where the GPU has it
    bool showFps = false;     // ADR-036: the F3 frame-time overlay
    bool playLog = true;      // ADR-049: pictures and positions of a play-through, kept beside the game
    std::string gfx = "auto"; // ADR-038: auto | low | medium | high
    bool ao = true;           // ADR-038: ambient occlusion; off only by hand in the file
    std::string aa = "auto";  // ADR-038: anti-aliasing: auto | off | fxaa | taa
    // ADR-038: the scene's size in percent of the window's, or auto. Auto: as the
    // graphics tier has it, for both.
    std::string scale = "auto";
    float brightness = 1.0f; // the player's screen, see Renderer::setBrightness
    bool hdr = true;         // use HDR when the system has the screen in it (from the next start)
    float hdrWhite = 1.0f;   // on an HDR screen in place of brightness: 1 = 200 nits for white
    float hdrPeak = 0.0f;    // nits, what the screen said before it was in HDR (0: not asked yet)
    bool hdrRefused = false; // this GPU gave no HDR picture although the system was in it: do not
                             // switch the screen for nothing; the player's switch asks again
    bool setupDone = false;  // the pages shown before the very first title screen
    bool compass = true;     // where a land has one
    bool subtitles = true;   // ADR-039: for lines that are spoken; others always show
    std::string subtitleSize = "normal"; // small | normal | large
    float voiceVolume = 1.0f;
    int savedCheckpoint = 1; // legacy Continue (pre save slots): >1 and no save file
    // Script-owned numbers (best time, data cores...) via forge.game.save.
    std::map<std::string, double> values;
};

constexpr const char* kSettingsPath = "settings.ini";
// Lies there while the game holds the screen in HDR: a run that was killed leaves it
// behind, and the next one knows that the HDR it finds is ours to switch off.
constexpr const char* kHdrNote = "hdr_on.tmp";

// ---- Graphics tiers (ADR-038): the setting's values, in menu order.
constexpr std::array<const char*, 4> kGfxNames{"auto", "low", "medium", "high"};

constexpr std::array<const char*, 3> kSubtitleSizes{"small", "normal", "large"};
constexpr std::array<const char*, 4> kAaNames{"auto", "off", "fxaa", "taa"};
constexpr std::array<const char*, 5> kScaleNames{"auto", "50", "67", "80", "100"};

template <size_t N> bool oneOf(const std::array<const char*, N>& names, const std::string& name) {
    return std::find(names.begin(), names.end(), name) != names.end();
}

// The value `dir` places on from `name`, around the end.
template <size_t N>
std::string stepName(const std::array<const char*, N>& names, const std::string& name, int dir) {
    const int size = static_cast<int>(N);
    const int at =
        static_cast<int>(std::find(names.begin(), names.end(), name) - names.begin()) % size;
    return names[static_cast<size_t>((at + (dir < 0 ? size - 1 : 1)) % size)];
}

forge::GraphicsTier gfxTier(const std::string& name, forge::GraphicsTier recommended) {
    return name == "low"      ? forge::GraphicsTier::Low
           : name == "medium" ? forge::GraphicsTier::Medium
           : name == "high"   ? forge::GraphicsTier::High
                              : recommended;
}

// FORGE_SIZE=1920x1080. False (and untouched outputs) if not of that form.
bool parseSize(const std::string& text, uint32_t& width, uint32_t& height) {
    const char* end = text.data() + text.size();
    uint32_t w = 0;
    uint32_t h = 0;
    const auto first = std::from_chars(text.data(), end, w);
    if (first.ec != std::errc{} || first.ptr == end || *first.ptr != 'x') {
        return false;
    }
    const auto second = std::from_chars(first.ptr + 1, end, h);
    if (second.ec != std::errc{} || second.ptr != end || w < 320 || h < 200 || w > 7680 ||
        h > 4320) {
        return false;
    }
    width = w;
    height = h;
    return true;
}

GameSettings loadSettings(const char* path) {
    GameSettings s;
    std::ifstream in(path);
    std::string line;
    while (std::getline(in, line)) {
        const auto eq = line.find('=');
        if (eq == std::string::npos) {
            continue;
        }
        const std::string key = line.substr(0, eq);
        const std::string value = line.substr(eq + 1);
        try {
            if (key == "sensitivity") {
                s.mouseSensitivity = std::clamp(std::stof(value), 0.02f, 0.5f);
            } else if (key == "invert_y") {
                s.invertY = value == "1";
            } else if (key == "volume") {
                s.masterVolume = std::clamp(std::stof(value), 0.0f, 1.0f);
            } else if (key == "fullscreen") {
                s.fullscreen = value == "1";
            } else if (key == "vsync") {
                s.vsync = value == "1";
            } else if (key == "brightness") {
                s.brightness = std::clamp(std::stof(value), 0.5f, 1.8f);
            } else if (key == "hdr") {
                s.hdr = value == "1";
            } else if (key == "hdr_white") {
                s.hdrWhite = std::clamp(std::stof(value), 0.5f, 2.0f);
            } else if (key == "hdr_peak") {
                s.hdrPeak = std::clamp(std::stof(value), 0.0f, 4000.0f);
            } else if (key == "hdr_refused") {
                s.hdrRefused = value == "1";
            } else if (key == "setup_done") {
                s.setupDone = value == "1";
            } else if (key == "compass") {
                s.compass = value == "1";
            } else if (key == "subtitles") {
                s.subtitles = value == "1";
            } else if (key == "subtitle_size") {
                s.subtitleSize = oneOf(kSubtitleSizes, value) ? value : "normal";
            } else if (key == "voice") {
                s.voiceVolume = std::clamp(std::stof(value), 0.0f, 1.0f);
            } else if (key == "show_fps") {
                s.showFps = value == "1";
            } else if (key == "playlog") {
                s.playLog = value == "1";
            } else if (key == "gfx") {
                if (oneOf(kGfxNames, value)) {
                    s.gfx = value;
                }
            } else if (key == "ao") {
                s.ao = value == "1";
            } else if (key == "aa") {
                if (oneOf(kAaNames, value)) {
                    s.aa = value;
                }
            } else if (key == "scale") {
                if (oneOf(kScaleNames, value)) {
                    s.scale = value;
                }
            } else if (key == "checkpoint") {
                s.savedCheckpoint = std::max(1, std::stoi(value));
            } else if (!key.empty()) {
                s.values[key] = std::stod(value); // script-owned numbers
            }
        } catch (const std::exception&) {
            // Malformed value: keep the default. Settings must never crash.
        }
    }
    return s;
}

void saveSettings(const char* path, const GameSettings& s) {
    std::ofstream out(path, std::ios::trunc);
    out << "sensitivity=" << s.mouseSensitivity << "\n"
        << "invert_y=" << (s.invertY ? 1 : 0) << "\n"
        << "volume=" << s.masterVolume << "\n"
        << "fullscreen=" << (s.fullscreen ? 1 : 0) << "\n"
        << "vsync=" << (s.vsync ? 1 : 0) << "\n"
        << "show_fps=" << (s.showFps ? 1 : 0) << "\n"
        << "playlog=" << (s.playLog ? 1 : 0) << "\n"
        << "brightness=" << s.brightness << "\n"
        << "hdr=" << (s.hdr ? 1 : 0) << "\n"
        << "hdr_white=" << s.hdrWhite << "\n"
        << "hdr_peak=" << s.hdrPeak << "\n"
        << "hdr_refused=" << (s.hdrRefused ? 1 : 0) << "\n"
        << "setup_done=" << (s.setupDone ? 1 : 0) << "\n"
        << "compass=" << (s.compass ? 1 : 0) << "\n"
        << "subtitles=" << (s.subtitles ? 1 : 0) << "\n"
        << "subtitle_size=" << s.subtitleSize << "\n"
        << "voice=" << s.voiceVolume << "\n"
        << "gfx=" << s.gfx << "\n"
        << "ao=" << (s.ao ? 1 : 0) << "\n"
        << "aa=" << s.aa << "\n"
        << "scale=" << s.scale << "\n"
        << "checkpoint=" << s.savedCheckpoint << "\n";
    for (const auto& [key, value] : s.values) {
        out << key << "=" << value << "\n";
    }
}

// ---- Save slots (ADR-035). The SCRIPT owns what a save holds (saveState /
// loadState in scene.lua: checkpoint, cores, run clock, missions as
// key=value lines); the host owns the files, the date stamp and the menu,
// and reads a few keys back to label the slot list. One file per slot:
// saves/<slot>.sav (build/_saves under FORGE_DEV, so automated runs never
// touch the player's saves).
struct SaveInfo {
    bool exists = false;
    bool valid = false; // passes the script's whole-file check (saveValid): loadable
    std::string where;
    int cores = 0;
    int coresTotal = 0;
    double seconds = 0.0;
    std::string stamp;      // local "YYYY-MM-DD HH:MM"
    long long unixTime = 0; // saved_unix (scene.lua continueSlot picks the newest valid)
};

bool validSlotName(const std::string& slot) {
    return !slot.empty() && slot.size() <= 16 && std::all_of(slot.begin(), slot.end(), [](char c) {
        return (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_';
    });
}

std::string localStamp(std::time_t t) {
    std::tm tm{};
#if defined(_WIN32)
    localtime_s(&tm, &t);
#else
    localtime_r(&t, &tm);
#endif
    char buf[32];
    std::strftime(buf, sizeof(buf), "%Y-%m-%d %H:%M", &tm);
    return buf;
}

std::string formatPlayTime(double seconds) {
    const auto s = static_cast<long long>(std::max(seconds, 0.0));
    char buf[32];
    if (s >= 3600) {
        std::snprintf(buf, sizeof(buf), "%lld:%02lld:%02lld", s / 3600, (s / 60) % 60, s % 60);
    } else {
        std::snprintf(buf, sizeof(buf), "%lld:%02lld", s / 60, s % 60);
    }
    return buf;
}

SaveInfo readSaveInfo(const std::filesystem::path& path) {
    SaveInfo info;
    std::ifstream in(path);
    if (!in) {
        return info;
    }
    info.exists = true;
    std::string line;
    while (std::getline(in, line)) {
        const auto eq = line.find('=');
        if (eq == std::string::npos) {
            continue;
        }
        const std::string key = line.substr(0, eq);
        std::string value = line.substr(eq + 1);
        if (!value.empty() && value.back() == '\r') {
            value.pop_back();
        }
        try {
            if (key == "where") {
                info.where = value;
            } else if (key == "cores_n") {
                info.cores = std::stoi(value);
            } else if (key == "cores_total") {
                info.coresTotal = std::stoi(value);
            } else if (key == "time") {
                info.seconds = std::stod(value);
            } else if (key == "saved") {
                info.stamp = value;
            } else if (key == "saved_unix") {
                info.unixTime = std::stoll(value);
            }
        } catch (const std::exception&) {
            // A damaged line: keep the default. Saves must never crash the menu.
        }
    }
    return info;
}

// Menu rows (ADR-035): every row is clickable AND keyboard-driven. A row
// with `value` is a slider (Left/Right step it); the rest are buttons.
struct MenuItem {
    std::string label;
    std::function<void()> activate;
    bool enabled = true;
    float* value = nullptr;
    float minValue = 0.0f;
    float maxValue = 1.0f;
    float step = 0.05f;
    std::function<void(int dir)> adjust; // toggles: Left/Right flip them too
};

// Hot reload (P5.3): poll a file's mtime; on change, run the reload action.
// Polling beats OS file-watch APIs here: 3 platforms, ~zero code, and a
// half-second latency nobody perceives. A failed load is NOT fatal — tools
// write files non-atomically, so we may catch a half-written file; warn and
// retry on the next poll.
class FileWatcher {
public:
    explicit FileWatcher(std::filesystem::path path) : m_path(std::move(path)) {
        std::error_code ec;
        m_lastWrite = std::filesystem::last_write_time(m_path, ec);
    }

    template <typename Fn> void poll(Fn&& reload) {
        std::error_code ec;
        const auto stamp = std::filesystem::last_write_time(m_path, ec);
        if (ec || stamp == m_lastWrite) {
            return;
        }
        try {
            reload(m_path.string());
            m_lastWrite = stamp;
        } catch (const std::exception& e) {
            FORGE_WARN("hot reload deferred ({}): {}", m_path.string(), e.what());
        }
    }

private:
    std::filesystem::path m_path;
    std::filesystem::file_time_type m_lastWrite;
};

} // namespace

int main() {
    const auto processStart = std::chrono::steady_clock::now();
    bool firstFrameLogged = false;
    const auto v = forge::version();
    FORGE_INFO("Forge Engine v{}.{}.{}", v.major, v.minor, v.patch);

    ecsDemo();
    physicsDemo();
    try {
        assetDemo();
        animDemo();
        scriptDemo();
    } catch (const std::exception& e) {
        FORGE_ERROR("fatal: {}", e.what());
        return 1; // broken assets/scripting are a real failure, headless or not
    }

    try {
        // Dev switches (never set for players): FORGE_DEV polls build/_cmd.lua
        // as a file-drop console and leaves the cursor free; FORGE_AUTOPLAY
        // skips the title so scripted checks can run unattended. TAB (the
        // editor) exists only under FORGE_DEV or FORGE_EDITOR=1: in a normal
        // game it freed the cursor mid-play and turned Esc into quit.
        const bool devMode = envOr("FORGE_DEV", "")[0] != '\0';
        const bool autoPlay = envOr("FORGE_AUTOPLAY", "")[0] != '\0';
        const bool editorAllowed = devMode || std::string(envOr("FORGE_EDITOR", "")) == "1";

        const bool reloads = std::string(envOr("FORGE_RELOAD", "")) != "0";

        // Week 10 (ship): user settings + run progress survive restarts.
        GameSettings settings = loadSettings(kSettingsPath);
        bool sessionVsync =
            settings.vsync; // effective this run (FORGE_VSYNC may override; never saved)

        // FORGE_TITLE lets two instances coexist under the GUI-drive helper
        // scripts (they find the window by title). Fullscreen per settings
        // (ADR-035), but dev/autoplay runs are ALWAYS windowed 1280x720: the
        // screenshot + test harness depends on it.
        // FORGE_SIZE=WxH: a window of that size for this run (ADR-038).
        uint32_t windowW = 1280;
        uint32_t windowH = 720;
        const std::string sizeEnv = envOr("FORGE_SIZE", "");
        const bool sized = parseSize(sizeEnv, windowW, windowH);
        if (!sizeEnv.empty() && !sized) {
            FORGE_WARN("FORGE_SIZE '{}' is not WIDTHxHEIGHT; ignored", sizeEnv);
        }
        forge::Window window(
            {.title = envOr("FORGE_TITLE", devMode ? "Forge Sandbox" : "Safekeeping"),
             .width = windowW,
             .height = windowH,
             .fullscreen = settings.fullscreen && !devMode && !autoPlay && !sized,
             .decorated = !sized});
        struct HdrLease { // gives the screen back as it was, however we leave
            GLFWwindow* window = nullptr;
            void take(GLFWwindow* w) {
                window = w;
                std::ofstream(kHdrNote) << "the game has switched the screen to HDR\n";
            }
            void giveBack() {
                if (window == nullptr) {
                    return;
                }
                const bool off = forge::setDisplayHdr(window, false);
                FORGE_INFO("screen: HDR switched {}", off ? "off again" : "off, no answer");
                window = nullptr;
                std::error_code ignored;
                if (off) {
                    std::filesystem::remove(kHdrNote, ignored);
                }
            }
            ~HdrLease() { giveBack(); }
        } hdrLease;
        const bool hdrAble = forge::queryDisplayHdr(window.nativeHandle()).able;

        // FORGE_GFX, FORGE_AA and FORGE_SCALE override those settings for this run
        // only, like FORGE_VSYNC; FORGE_GPU picks a GPU by part of its name (ADR-038).
        const auto sessionOf = [](const std::string& setting, const char* variable,
                                  const auto& names) {
            const std::string wanted = envOr(variable, "");
            if (wanted.empty() || oneOf(names, wanted)) {
                return wanted.empty() ? setting : wanted;
            }
            FORGE_WARN("{} '{}' is not a value of that setting; ignored", variable, wanted);
            return setting;
        };
        std::string sessionGfx = sessionOf(settings.gfx, "FORGE_GFX", kGfxNames);
        std::string sessionAa = sessionOf(settings.aa, "FORGE_AA", kAaNames);
        std::string sessionScale = sessionOf(settings.scale, "FORGE_SCALE", kScaleNames);

        // FORGE_AO=0|1 overrides ambient occlusion for this run; FORGE_AO=only
        // shows nothing else (a debug view).
        const std::string aoEnv = envOr("FORGE_AO", "");
        const bool sessionAo = aoEnv.empty() ? settings.ao : aoEnv != "0";

        // FORGE_LAMPS=<n>: how many point lights have shadows, for this run.
        const std::string lampsEnv = envOr("FORGE_LAMPS", "");

        // Declaration order == destruction order: renderer dies before the
        // context, context before the window. Do not reorder.
        std::unique_ptr<forge::VulkanContext> vulkan;
        std::unique_ptr<forge::Renderer> renderer;
        std::unique_ptr<forge::EditorUi> ui; // declared AFTER renderer: dies first
        sandbox::GameUi gameUi;              // how the HUD and the menus look
        // This run's quality settings, from the graphics tier it is set to.
        const auto renderSettings = [&]() {
            auto wanted =
                forge::RenderSettings::preset(gfxTier(sessionGfx, renderer->recommendedTier()));
            if (!sessionAo) {
                wanted.aoSlices = 0;
            }
            wanted.showAo = aoEnv == "only";
            if (!lampsEnv.empty()) {
                wanted.lampShadows =
                    static_cast<uint32_t>(std::strtoul(lampsEnv.c_str(), nullptr, 10));
            }
            if (sessionAa != "auto") {
                wanted.antiAliasing = sessionAa == "taa"    ? forge::AntiAliasing::Taa
                                      : sessionAa == "fxaa" ? forge::AntiAliasing::Fxaa
                                                            : forge::AntiAliasing::Off;
            }
            if (sessionScale != "auto") {
                wanted.renderScale = std::stof(sessionScale) * 0.01f;
            }
            return wanted;
        };
        try {
            // As other games do: into HDR while we run, back when we leave (only what we switched).
            if (settings.hdr && !devMode && !autoPlay && envOr("FORGE_HDR", "")[0] == '\0') {
                forge::DisplayHdr screen = forge::queryDisplayHdr(window.nativeHandle());
                std::error_code ignored;
                if (screen.on && (std::filesystem::exists(kHdrNote, ignored) ||
                                  forge::hdrCameOnSinceStart())) {
                    hdrLease.take(window.nativeHandle());
                    FORGE_INFO("screen: HDR was left on by a run that was killed; ours to switch off");
                    if (settings.hdrPeak == 0.0f) { // off and on once, to hear the true peak
                        forge::setDisplayHdr(window.nativeHandle(), false);
                        screen = forge::queryDisplayHdr(window.nativeHandle());
                        forge::setDisplayHdr(window.nativeHandle(), true);
                    }
                } else if (screen.able && !screen.on && !settings.hdrRefused) {
                    hdrLease.take(window.nativeHandle());
                    const bool switched = forge::setDisplayHdr(window.nativeHandle(), true);
                    FORGE_INFO("screen: HDR switched {}",
                               switched ? "on for the game" : "on, no answer");
                } else if (screen.on) {
                    FORGE_INFO("screen: HDR was on already, not by us: it stays on when we leave");
                }
                // Once in HDR some screens claim far less than they can do (616 nits before,
                // 123 after, on the owner's OLED): what they said before counts.
                if (!screen.on && screen.able && screen.peak != settings.hdrPeak) {
                    settings.hdrPeak = screen.peak;
                    saveSettings(kSettingsPath, settings);
                }
            }
            vulkan = std::make_unique<forge::VulkanContext>(window.requiredVulkanExtensions());
            const forge::RendererConfig rendererConfig{
                .preferGpu = envOr("FORGE_GPU", ""),
                .pipelineCachePath = devMode ? "build/_pipeline.cache" : "pipeline_cache.bin",
                .textureCachePath = envOr("FORGE_TEXCACHE", "cache/textures"),
                .compressTextures = std::string(envOr("FORGE_BC", "")) != "0",
                // FORGE_HDR=1 asks for an HDR surface whatever the system says, 0 never does
                .hdr = std::string(envOr("FORGE_HDR", "")) == "1" ? forge::HdrUse::Force
                       : std::string(envOr("FORGE_HDR", "")) == "0" || !settings.hdr
                           ? forge::HdrUse::Off
                           : forge::HdrUse::Auto,
                .hdrPeak = settings.hdrPeak};
            renderer = std::make_unique<forge::Renderer>(window, *vulkan, rendererConfig);
            if (hdrLease.window != nullptr && !renderer->hdr()) {
                // Seen on a hybrid laptop: the screen hangs on one GPU, the other draws and
                // offers no HDR surface. An SDR picture on an HDR desktop is only dimmer.
                FORGE_WARN("screen: this GPU gives no HDR picture; the screen goes back to SDR");
                hdrLease.giveBack();
                settings.hdrRefused = true;
                saveSettings(kSettingsPath, settings);
            }
            if (renderer->recommendedTier() == forge::GraphicsTier::Low) {
                FORGE_WARN("running on an integrated GPU. If this machine also has a discrete "
                           "one that is not listed above, its Vulkan driver is not registered "
                           "(reinstalling the GPU driver is the usual fix); FORGE_GPU=<name> "
                           "picks among the listed GPUs");
            }
            renderer->setRenderSettings(renderSettings());
            // ADR-036 (rebuilt at the first frame). FORGE_VSYNC=0|1 overrides the
            // setting for this run only (never written back to settings.ini).
            const std::string vsyncEnv = envOr("FORGE_VSYNC", "");
            sessionVsync = vsyncEnv == "0" ? false : vsyncEnv == "1" ? true : settings.vsync;
            renderer->setVsync(sessionVsync);
            ui = std::make_unique<forge::EditorUi>(window, *renderer);
            gameUi.loadFonts("assets/fonts");
        } catch (const std::exception& e) {
            FORGE_WARN("renderer unavailable: {} — running windowed without rendering", e.what());
        }

        forge::MeshHandle cubeMesh{};
        forge::TextureHandle crateTexture{};
        forge::TextureHandle laserTexture{};
        // Script-facing registries: scene.lua spawns MODELS and retints
        // TEXTURES by name (colour language, week 9; model registry,
        // ADR-027; multi-part models, ADR-030). The host owns what a name
        // means. models[0] is always the built-in unit cube.
        std::vector<forge::Model> models;
        std::unordered_map<std::string, uint32_t> modelByName;
        constexpr uint32_t cubeModel = 0;
        std::unordered_map<std::string, forge::TextureHandle> textureByName;
        // Named surfaces (ADR-038): a name means its materials.ini section, or
        // else the texture file with that name.
        std::unique_ptr<sandbox::MaterialLibrary> materials;
        const auto surfaceOf = [&](const std::string& name) {
            sandbox::Surface surface;
            if (const auto it = textureByName.find(name); it != textureByName.end()) {
                surface.texture = it->second;
                surface.named = true;
            }
            if (materials) {
                materials->apply(name, surface);
            }
            return surface;
        };
        if (renderer) {
            std::vector<forge::Vertex> vertices;
            std::vector<uint32_t> indices;
            buildCube(vertices, indices);
            cubeMesh = renderer->addMesh(vertices, indices);
            models.push_back(forge::singleMeshModel(cubeMesh, "cube"));
            modelByName["cube"] = cubeModel;

            // The import path, end to end: file -> CPU data -> GPU handles.
            // Every OBJ / glTF / GLB in assets/models/ is spawnable by its
            // filename stem (ADR-027, ADR-030) — new art lands with no host
            // edits; import.ini corrects units/up-axis per model. A file that
            // fails to import is logged and skipped, not fatal.
            const auto manifest = loadImportManifest("assets/models/import.ini");
            forge::TextureCache modelTextures; // a pack's shared atlas uploads once
            // Small GPUs load material maps at half size: until they are
            // compressed, full-size sets would fill an integrated GPU's memory.
            const forge::GraphicsTier tier = gfxTier(sessionGfx, renderer->recommendedTier());
            const bool halfMaps = tier == forge::GraphicsTier::Low ||
                                  renderer->recommendedTier() == forge::GraphicsTier::Low;
            materials = std::make_unique<sandbox::MaterialLibrary>(*renderer, "assets/textures/pbr",
                                                                   halfMaps);
            materials->load("assets/materials/materials.ini");
            const auto modelMaterial = [&](const forge::assets::MaterialData& material) {
                return materials->forModel(material);
            };
            for (const auto& path : assetFiles("assets/models", {".obj", ".gltf", ".glb"})) {
                const std::string stem = path.stem().string();
                const auto options = manifest.find(stem);
                try {
                    const auto data = forge::assets::loadModel(
                        path.string(), options != manifest.end() ? options->second
                                                                 : forge::assets::ImportOptions{});
                    auto model =
                        forge::uploadModel(*renderer, data, stem, &modelTextures, modelMaterial);
                    modelByName[stem] = static_cast<uint32_t>(models.size());
                    models.push_back(std::move(model));
                } catch (const std::exception& e) {
                    FORGE_ERROR("model '{}' skipped: {}", stem, e.what());
                }
            }
            // Every PNG or JPG in assets/textures/ is addressable by its stem,
            // like the models (upgrade pass) — new art lands with no host edits.
            for (const auto& path : assetFiles("assets/textures", {".png", ".jpg", ".jpeg"})) {
                textureByName[path.stem().string()] = renderer->addImageTexture(
                    forge::assets::openImage(path.string()), path.string());
            }
            FORGE_INFO("texture memory: {:.1f} MiB on the GPU (material maps at {} size)",
                       static_cast<double>(renderer->textureBytes()) / (1024.0 * 1024.0),
                       halfMaps ? "half" : "full");
            crateTexture = textureByName.at("crate");
            laserTexture = textureByName.at("laser");
        }

        // Physics owns WHERE dynamic things are; the ECS owns WHAT exists.
        forge::PhysicsWorld physics;
        forge::ecs::Registry scene;

        // halfExtents == 0 means "no collider".
        std::function<void(uint32_t, forge::ecs::Entity)> spawnRegisterHook;
        // Name -> entity index: scripts address everything by name, hundreds
        // of times a frame; the old linear scan was the hottest loop in the
        // host. Duplicate names resolve to the most recent spawn.
        std::unordered_map<std::string, forge::ecs::Entity> entityByName;
        const auto spawnEntity = [&](std::string name, glm::vec3 position, glm::vec3 scale,
                                     uint32_t model, const sandbox::Surface& surface,
                                     glm::vec3 halfExtents, bool dynamic, float restitution = 0.3f,
                                     const forge::SpawnOptions* options = nullptr) {
            const auto e = scene.create();
            entityByName[name] = e;
            scene.emplace<Name>(e, Name{std::move(name)});
            auto& t = scene.emplace<TransformC>(e);
            t.position = position;
            t.scale = scale;
            auto& mrc = scene.emplace<MeshRendererC>(e);
            mrc.model = model;
            mrc.wear(surface);
            if (model < models.size() && models[model].skeleton) {
                scene.emplace<AnimatorC>(e, AnimatorC{forge::anim::Animator(models[model].skeleton,
                                                                            models[model].clips)});
            }
            // Laser-textured things (beams, emitters) glow by default: the
            // beam is light, not a painted stick.
            if (renderer && surface.texture.value == laserTexture.value &&
                surface.texture.value != 0) {
                mrc.emissive = {6.0f, 0.5f, 0.35f};
            }
            if (options != nullptr) {
                t.eulerDeg.y = options->yawDeg; // spawn yaw: visual + collider (ADR-032)
                if (options->roughness) {
                    mrc.roughness = std::clamp(*options->roughness, 0.0f, 1.0f);
                }
                if (options->metallic) {
                    mrc.metallic = std::clamp(*options->metallic, 0.0f, 1.0f);
                }
                mrc.drawDistance = options->drawDistance;
                mrc.span = options->span;
                mrc.castsShadow = options->shadow;
            }
            mrc.anchor = glm::conjugate(trsRotation(t)) * position; // spawn point, object axes
            // collider = "mesh" (ADR-032): the model's own triangles, static.
            bool meshBody = false;
            if (options != nullptr && options->meshCollider) {
                const std::string& who = scene.get<Name>(e).value;
                const forge::Model* src = model < models.size() ? &models[model] : nullptr;
                if (dynamic || options->kinematic) {
                    FORGE_WARN("spawn '{}': mesh colliders are static only, using a box", who);
                } else if (src == nullptr || src->collisionIndices.empty()) {
                    FORGE_WARN("spawn '{}': model '{}' has no static triangles, using a box", who,
                               src != nullptr ? src->name : std::string("?"));
                } else if (const auto body = physics.createStaticMesh(
                               src->collisionVertices, src->collisionIndices, position,
                               trsRotation(t), scale, options->friction, restitution)) {
                    scene.emplace<BodyC>(e, BodyC{*body, false, false});
                    if (spawnRegisterHook) {
                        spawnRegisterHook(body->value, e);
                    }
                    meshBody = true;
                } else {
                    FORGE_WARN("spawn '{}': mesh collider failed, using a box", who);
                }
            }
            if (!meshBody && halfExtents != glm::vec3(0.0f)) {
                forge::BoxDesc desc;
                desc.halfExtents = halfExtents;
                desc.position = position;
                desc.restitution = restitution;
                desc.yawDeg = t.eulerDeg.y;
                const bool kinematic = options != nullptr && options->kinematic && !dynamic;
                desc.type = dynamic     ? forge::BodyType::Dynamic
                            : kinematic ? forge::BodyType::Kinematic
                                        : forge::BodyType::Static;
                if (options != nullptr) {
                    desc.friction = options->friction;
                    desc.density = options->density;
                    desc.lockRotation = options->lockRotation;
                }
                const auto body = physics.addBox(desc);
                scene.emplace<BodyC>(e, BodyC{body, dynamic, kinematic});
                if (spawnRegisterHook) {
                    spawnRegisterHook(body.value, e);
                }
            }
            return e;
        };

        // ---- VAULT week 1: the grey-box tutorial room. Floor top at y=0.
        // Week 11 art pass: fixtures resolve real meshes; anything not in the
        // registry (or a renderer-less run) falls back to the unit cube.
        const auto meshOr = [&](const std::string& name) {
            const auto it = modelByName.find(name);
            return it != modelByName.end() ? it->second : cubeModel;
        };
        const sandbox::Surface concrete = surfaceOf("concrete");
        const sandbox::Surface floor = surfaceOf("floor");
        const sandbox::Surface crate = surfaceOf("crate");
        spawnEntity("Floor", {0.0f, -0.2f, 0.0f}, {14.0f, 0.4f, 14.0f}, cubeModel, floor,
                    {7.0f, 0.2f, 7.0f}, false);
        // North wall has the DOORWAY: two segments + a sliding Exit Door.
        spawnEntity("Wall NW", {-4.25f, 1.6f, -7.2f}, {6.3f, 3.6f, 0.4f}, cubeModel, concrete,
                    {3.15f, 1.8f, 0.2f}, false);
        spawnEntity("Wall NE", {4.25f, 1.6f, -7.2f}, {6.3f, 3.6f, 0.4f}, cubeModel, concrete,
                    {3.15f, 1.8f, 0.2f}, false);
        spawnEntity("Wall N Top", {0.0f, 3.0f, -7.2f}, {2.2f, 0.8f, 0.4f}, cubeModel, concrete,
                    {1.1f, 0.4f, 0.2f}, false);
        // Door is 0.32 thick vs the 0.4 wall: recessed 4 cm in its frame so an
        // OPEN door's faces never sit coplanar with "Wall N Top" (z-fighting).
        spawnEntity("Exit Door", {0.0f, 1.25f, -7.2f}, {2.2f, 2.5f, 0.32f}, meshOr("door"), crate,
                    {1.1f, 1.25f, 0.16f}, false);
        spawnEntity("Exit Pad", {0.0f, -0.2f, -8.6f}, {3.0f, 0.4f, 2.6f}, cubeModel, floor,
                    {1.5f, 0.2f, 1.3f}, false);
        // Glass pane just behind the exit door: throw a crate through it.
        spawnEntity("Glass", {0.0f, 1.05f, -7.9f}, {2.2f, 2.1f, 0.12f}, cubeModel,
                    surfaceOf("glass"), {1.1f, 1.05f, 0.06f}, false);
        spawnEntity("Wall S", {0.0f, 1.6f, 7.2f}, {14.8f, 3.6f, 0.4f}, cubeModel, concrete,
                    {7.4f, 1.8f, 0.2f}, false);
        spawnEntity("Wall E", {7.2f, 1.6f, 0.0f}, {0.4f, 3.6f, 14.8f}, cubeModel, concrete,
                    {0.2f, 1.8f, 7.4f}, false);
        spawnEntity("Wall W", {-7.2f, 1.6f, 0.0f}, {0.4f, 3.6f, 14.8f}, cubeModel, concrete,
                    {0.2f, 1.8f, 7.4f}, false);
        // Throwables — Crate A sits dead ahead of the spawn look direction.
        spawnEntity("Crate A", {0.0f, 0.4f, 2.5f}, {0.5f, 0.5f, 0.5f}, meshOr("crate"), crate,
                    {0.25f, 0.25f, 0.25f}, true, 0.3f);
        spawnEntity("Crate B", {-1.2f, 0.4f, 1.2f}, {0.5f, 0.5f, 0.5f}, meshOr("crate"), crate,
                    {0.25f, 0.25f, 0.25f}, true, 0.3f);
        spawnEntity("Crate C", {1.3f, 0.4f, 0.8f}, {0.5f, 0.5f, 0.5f}, meshOr("crate"), crate,
                    {0.25f, 0.25f, 0.25f}, true, 0.3f);
        // Tutorial pressure plate (scene.lua animates it sinking).
        spawnEntity("Plate T", {-3.0f, 0.05f, 2.0f}, {1.4f, 0.1f, 1.4f}, meshOr("plate"), crate,
                    {0.7f, 0.05f, 0.7f}, false);
        // UNIT-7's gravity glove (week 11): the first-person viewmodel. No
        // collider — pure presentation, re-posed every frame from the camera.
        // Orange by the colour law: the glove IS the interact verb.
        forge::ecs::Entity unitEntity = forge::ecs::kNullEntity;
        const auto gloveEntity =
            spawnEntity("Glove", {0.0f, 1.0f, 5.0f}, {0.8f, 0.8f, 0.8f}, meshOr("glove"),
                        surfaceOf("metal_orange"), glm::vec3(0.0f), false);

        // The same UNIT-7 from outside, for the view over the shoulder. Hidden until then.
        if (const auto it = modelByName.find("unit_body"); it != modelByName.end()) {
            unitEntity = spawnEntity("Unit Body", {0.0f, 0.0f, 5.0f}, glm::vec3(1.0f), it->second,
                                     surfaceOf(""), glm::vec3(0.0f), false);
            scene.get<MeshRendererC>(unitEntity).hidden = true;
            scene.get<MeshRendererC>(unitEntity).span = 2.6f; // (arms up, from the feet)
        }

        forge::Audio audio;
        forge::fx::ParticleEmitter sparks;

        // Glove viewmodel clips (week 11): keys live in CAMERA space
        // (x = right, y = up, z = along look) and both clips end back at
        // zero, so finishing a clip IS returning to the idle pose. These are
        // the first consumers of Clip's euler rotation curves (ADR-027).
        forge::anim::Clip gloveThrowClip;
        gloveThrowClip.positionKeys = {
            {0.0f, {0.0f, 0.0f, 0.0f}},
            {0.07f, {0.0f, 0.02f, 0.17f}},    // punch out with the release
            {0.17f, {0.0f, -0.015f, -0.05f}}, // recoil past neutral
            {0.34f, {0.0f, 0.0f, 0.0f}},
        };
        gloveThrowClip.eulerKeys = {
            {0.0f, {0.0f, 0.0f, 0.0f}},
            {0.07f, {-16.0f, 0.0f, 0.0f}}, // wrist snaps down with the punch
            {0.19f, {8.0f, 0.0f, -5.0f}},  // overshoot up, a hint of roll
            {0.34f, {0.0f, 0.0f, 0.0f}},
        };
        forge::anim::Clip gloveGrabClip;
        gloveGrabClip.positionKeys = {
            {0.0f, {0.0f, 0.0f, 0.0f}},
            {0.08f, {0.0f, -0.02f, -0.08f}}, // pull back toward the chest
            {0.22f, {0.0f, 0.0f, 0.0f}},
        };
        gloveGrabClip.eulerKeys = {
            {0.0f, {0.0f, 0.0f, 0.0f}},
            {0.08f, {11.0f, 0.0f, 4.0f}}, // wrist cocks up around the catch
            {0.22f, {0.0f, 0.0f, 0.0f}},
        };
        const forge::anim::Clip* gloveClip = nullptr;
        float gloveClipTime = 0.0f;
        float gloveClipAmp = 1.0f; // week 12: recoil scales with charge
        float gloveSwayTime = 0.0f;
        float gloveUp = 0.0f, gloveBack = 0.0f; // guarding; holding back a blow
        float sprintLean = 0.0f; // week 12 juice: the glove leans into a sprint

        // ---- The player: capsule controller + first-person camera.
        physics.createCharacter({0.0f, 1.0f, 5.0f}, 0.35f, 0.55f);
        struct Player {
            float yaw = 0.0f; // 0 faces -Z (toward the room)
            float pitch = 0.0f;
            forge::BodyId held{};
            bool holding = false;
            bool wasGrounded = true;
            float stepTimer = 0.0f;
            // Charged launch (week 12). The press-edge disambiguation lives
            // here: a press that GRABS must never throw on its release; a
            // press that starts while already holding is a CHARGE-press and
            // throws on release. Lua reads chargeTime and maps it to
            // throwSpeed (clamped below); tap-throws stay legacy 11 m/s.
            bool chargePress = false;
            float chargeTime = 0.0f;
            float throwSpeed = 11.0f;
            // Feel pass (upgrade): buffered jumps, head bob, landing dip.
            float jumpBuffer = 0.0f;
            float bobPhase = 0.0f;
            float bobAmp = 0.0f;
            float landDip = 0.0f; // the knees: a spring the landing pushes down
            float landDipSpeed = 0.0f;
            float armLag = 0.0f; // the glove trails behind the body in the air
            float fallSpeed = 0.0f;
            float stuckTime = 0.0f; // held crate wedged far from the glove
        } player;
        struct ScriptedWalk { // forge.player.drive: stands in for the keys for a frame
            glm::vec3 direction{0.0f};
            bool jumpHeld = false;
            bool jumpWasHeld = false;
            bool sprint = false;
            bool active = false;
        } scripted;
        // ---- UNIT-7 from outside (ADR-046). The body belongs to the third-person view; what it
        // is told to do (forge.body.*) counts in both, or a blow would be a different one.
        forge::world::Ground ground;
        forge::world::Scatter scatter;
        bool worldShown = false;
        sandbox::PlayLog playLog;
        struct DevKey {
            bool mouse;
            int code;
            bool down;
        };
        std::vector<DevKey> devKeys;
        sandbox::Body unit(physics);
        sandbox::ChaseCamera chase(physics);
        constexpr const char* kOwnUnseen[] = {"upper_arm.R", "head", "antenna"}; // through one's own eyes
        struct Sight {
            bool third = false;
            bool sceneBefore = false; // a script held the camera in the last frame
            bool allowed = true; // the V key
            bool hideBody = false;
            bool aims = false;             // script: closer, facing where one looks
            bool faces = false;            // script: facing where one looks
            bool fights = false;           // script: further back
            float walk = 1.0f;             // script: share of the walking speed (guarding, charging)
            float wade = 1.0f;             // script: the same for what one pushes through
            float wadeLeft = 0.0f;         // seconds it still holds
            std::optional<glm::vec3> lock; // script: this one is looked at
            glm::vec3 pace{0.0f};          // the wish, with a body's inertia
            float landing = 0.0f;
        } sight;
        struct Hull { // what a fight shows: how whole we are, whom we have locked
            float share = 1.0f;
            float shown = 1.0f; // follows, so that one sees what was lost
            float alpha = 0.0f;
            float bar = 0.0f;     // the one in the corner
            bool mendable = false; // hurt, and a piece of scrap at hand
            float mending = 0.0f;
            std::optional<glm::vec3> tag;
        } hull;
        struct Slow { // forge.game.slow: a blow that lands holds the world for a moment
            float scale = 1.0f;
            float left = 0.0f; // real seconds
        } slow;
        float cameraShake = 0.0f; // decays; scripts add via forge.camera.shake
        float shakeClock = 0.0f;
        forge::ecs::Entity aimEntity = forge::ecs::kNullEntity; // glove target glow
        // HUD extras (upgrade): toasts + named stat lines, script-driven.
        struct Toast {
            std::string text;
            float left = 0.0f;
        };
        std::vector<Toast> toasts;
        std::vector<std::pair<std::string, std::string>> stats;
        // Local lights by id; the nearest kMaxPointLights reach the renderer.
        std::unordered_map<std::string, forge::PointLight> lights;
        std::map<std::string, forge::Renderer::ShadeBox> shadeBoxes;
        // The player's aim ray, script-visible via forge.player.look().
        glm::vec3 camEye{0.0f, 1.65f, 5.0f};
        glm::vec3 camLook{0.0f, 0.0f, -1.0f};
        // Reticle answer-back (week 12): Lua sets mode+value, we draw.
        std::string reticleMode = "default";
        float reticleValue = 0.0f;
        bool playMode = true; // TAB toggles into the editor

        // ---- Game state (week 6): a tiny menu FSM layered over play mode.
        // Title on launch; Esc pauses; the script signals Won. Gameplay sim
        // only advances in Playing — the other states freeze the world behind
        // the menu. The editor (TAB) is orthogonal: it's a dev tool, not a
        // game state, and keeps its own Esc = quit.
        enum class GameState { Title, Playing, Paused, Won };
        GameState gameState = autoPlay ? GameState::Playing : GameState::Title;
        std::string hudHint; // per-room objective line, set by scene.lua
        // Location/mission pass (ADR-031): interact prompt, mission panel,
        // one subtitle line, a scene fade and the view distance — all
        // script-driven, drawn here.
        std::string hudPrompt;
        std::string missionTitle;
        std::vector<std::string> missionLines;
        struct SayLine {
            std::string speaker;
            std::string text;
            float left = 0.0f;
            float total = 1.0f;
            bool voiced = false;
        } sayLine;
        struct Cinema { // forge.camera.shot and forge.hud.set_bars (ADR-039)
            glm::vec3 eye{0.0f};
            glm::vec3 target{0.0f};
            float fov = 50.0f;
            bool shot = false; // for the next frame
            bool on = false;   // this frame's picture is one
            float bars = 0.0f;
            bool offersSkip = true; // a journey is not a film: nothing to skip
            float lids = 1.0f;
            std::vector<std::string> console; // what UNIT-7 reads inside its eye
            std::optional<forge::BootView> boot; // ...and what it sees while it starts
        } cinema;
        struct Lesson { // controls shown at the bottom, by action (ADR-039)
            std::vector<std::string> wanted, shown;
            float alpha = 0.0f;
        } lesson;
        const bool usingPad = false; // the device touched last; no controller support yet
        float fadeAlpha = 0.0f;
        float viewDistance = 100.0f;
        forge::Camera chaseView; // the last picture over the shoulder: menus stand before it
        struct Thrown {
            uint32_t body = 0;
            float charge = 0.0f;
            uint32_t count = 0;
        } lastThrow; // forge.player.thrown

        audio.setMasterVolume(settings.masterVolume);
        // Captured only while actually playing, focused, outside the editor
        // and outside dev mode. Re-asserted every frame (cheap, idempotent),
        // so no focus round trip or overlay can leave the cursor loose.
        const sandbox::Book* standing = nullptr; // the book, once it exists
        const auto cursorForState = [&]() {
            window.setCursorCaptured(!devMode && playMode && gameState == GameState::Playing &&
                                     (standing == nullptr || !standing->isOpen()) &&
                                     window.isFocused());
        };
        cursorForState(); // start on the title screen: cursor free

        // ---- Menus + save slots (ADR-035).
        // Options leads to its four pages. Setup*: the same settings, shown one page after
        // the other before the first title screen; everything stays changeable later.
        enum class MenuScreen {
            Main,
            Save,
            Load,
            Places,
            Options,
            Picture,
            Sound,
            Subtitles,
            Controls,
            SetupPicture,
            SetupSound,
            SetupControls
        };
        // The name card before the title: seconds it has been up, below 0 = over.
        float cardTime = autoPlay ? -1.0f : 0.0f;
        bool noteCard = false; // the second card: what the mark of a save looks like
        float cardMelt = 0.0f; // 1 .. 0: the black of the card over the menu coming up
        float titleMelt = 0.0f; // 1 .. 0: the title's dark side, once a new game has begun
        MenuScreen menuScreen = MenuScreen::Main;
        int menuSel = 0;
        int confirmSlot = -1;  // Save screen: slot awaiting the overwrite yes/no
        std::string menuToast; // "Game saved", shown over the menu
        float menuToastLeft = 0.0f;
        float clickGuard = 0.0f; // after refocus: the activating click is not a menu click
        bool wasFocused = window.isFocused();
        const std::filesystem::path saveDir = devMode ? "build/_saves" : "saves";
        const std::array<std::string, 4> slotNames{"auto", "slot1", "slot2", "slot3"};
        std::array<SaveInfo, 4> slotInfo{};
        int continueIdx = -1; // the newest VALID save (scene.lua continueSlot), -1: none
        bool slotsDirty = true;
        bool lastWriteOk = false;
        const auto refreshSlots = [&]() {
            for (size_t i = 0; i < slotNames.size(); ++i) {
                slotInfo[i] = readSaveInfo(saveDir / (slotNames[i] + ".sav"));
            }
            slotsDirty = false;
        };
        const auto openMenu = [&](MenuScreen screen) {
            menuScreen = screen;
            menuSel = 0;
            confirmSlot = -1;
        };
        const auto setFullscreen = [&](bool on) {
            window.setFullscreen(on);
            settings.fullscreen = window.isFullscreen();
            saveSettings(kSettingsPath, settings);
        };

        // Scripting: gameplay decisions move to Lua (ADR-018). Script-spawned
        // bodies become full scene entities — they show up in the hierarchy.
        forge::nav::NavGrid navGrid;
        forge::ScriptEngine script;
        script.bindPhysics(physics);
        script.bindInput(window.input());
        script.bindAudio(audio);
        script.bindFx(sparks);
        // Rays see only the level: the player's capsule is not a body.
        script.bindNav(navGrid, [&physics, &ground](float x, float z, float top,
                                                    float bottom) -> std::optional<float> {
            if (const auto h = ground.height(x, z)) { // open country knows itself, no ray needed
                return h;
            }
            const auto hit =
                physics.raycast({x, top, z}, {0.0f, -1.0f, 0.0f}, top - bottom, true);
            return hit ? std::optional<float>(top - hit->distance) : std::nullopt;
        });
        int scriptBoxCount = 0;
        script.onBoxSpawned = [&](forge::BodyId body, glm::vec3 halfExtents) {
            const auto e = scene.create();
            scene.emplace<Name>(e, Name{"Box " + std::to_string(++scriptBoxCount)});
            scene.emplace<TransformC>(e).scale = halfExtents * 2.0f;
            auto& mrc = scene.emplace<MeshRendererC>(e);
            mrc.model = cubeModel;
            mrc.wear(crate);
            const glm::mat4 pose = physics.bodyTransform(body);
            mrc.anchor = glm::transpose(glm::mat3(pose)) * glm::vec3(pose[3]);
            scene.emplace<BodyC>(e, BodyC{body, true});
        };
        // (scene.lua is loaded below, after ALL bindings are installed.)

        // Gravity-glove pickup needs "which ENTITY is this body?".
        std::unordered_map<uint32_t, forge::ecs::Entity> bodyToEntity;
        scene.each<Name>([&](forge::ecs::Entity e, Name&) {
            if (auto* b = scene.tryGet<BodyC>(e)) {
                bodyToEntity[b->id.value] = e;
            }
        });
        // Grab fix: Lua-spawned entities (room crates!) must be glove-visible
        // too — registration now happens for every spawn path.
        spawnRegisterHook = [&bodyToEntity](uint32_t body, forge::ecs::Entity e) {
            bodyToEntity[body] = e;
        };
        const auto onSpawnedOld = script.onBoxSpawned;
        script.onBoxSpawned = [&, onSpawnedOld](forge::BodyId body, glm::vec3 he) {
            onSpawnedOld(body, he);
            scene.each<Name>([&](forge::ecs::Entity e, Name&) {
                if (auto* b = scene.tryGet<BodyC>(e); b != nullptr && b->id.value == body.value) {
                    bodyToEntity[body.value] = e;
                }
            });
        };

        // Week 2 scene hooks: Lua addresses entities by NAME (door logic
        // lives in scene.lua); the host resolves names and keeps colliders
        // synced. Linear lookup is fine at this entity count.
        const auto findByName = [&](const std::string& name) {
            const auto it = entityByName.find(name);
            if (it != entityByName.end() && scene.alive(it->second)) {
                return it->second;
            }
            return forge::ecs::kNullEntity;
        };
        script.onSetEntityPosition = [&](const std::string& name, glm::vec3 p) {
            const auto e = findByName(name);
            if (!scene.alive(e)) {
                return;
            }
            auto& t = scene.get<TransformC>(e);
            auto* b = scene.tryGet<BodyC>(e);
            if (b != nullptr && b->kinematic) {
                // Platforms SWEEP to the target (riders are carried); a big
                // jump (a reset) is a warp, not a 100 m/s shove.
                const glm::vec3 at = glm::vec3(physics.bodyTransform(b->id)[3]);
                if (glm::length(p - at) > 2.0f) {
                    physics.teleport(b->id, p);
                } else {
                    physics.moveKinematic(b->id, p);
                }
                t.position = p;
                return;
            }
            if (b != nullptr && !b->dynamic && t.position == p) {
                return; // static and already there: skip the broadphase churn
            }
            t.position = p;
            if (b != nullptr) {
                physics.teleport(b->id, p);
            }
        };
        // Week 12 fix: dynamic bodies live in PHYSICS — TransformC only holds
        // their spawn pose. getPosition must return the live body transform,
        // or every script read of a moving crate is frozen at its spawn point
        // (this also silently broke the week-6 crate-void respawn check).
        script.onGetEntityPosition = [&](const std::string& name) {
            const auto e = findByName(name);
            if (!scene.alive(e)) {
                return glm::vec3(0.0f);
            }
            if (auto* b = scene.tryGet<BodyC>(e); b != nullptr && (b->dynamic || b->kinematic)) {
                return glm::vec3(physics.bodyTransform(b->id)[3]);
            }
            return scene.get<TransformC>(e).position;
        };
        script.onSetEntityScale = [&](const std::string& name, glm::vec3 sc) {
            const auto e = findByName(name);
            if (scene.alive(e)) {
                scene.get<TransformC>(e).scale = sc;
            }
        };
        // Character/prop orientation (ADR-027): visual transform only —
        // colliders stay axis-aligned, so scripts rotate colliderless parts.
        script.onSetEntityRotation = [&](const std::string& name, glm::vec3 eulerDeg) {
            const auto e = findByName(name);
            if (scene.alive(e)) {
                scene.get<TransformC>(e).eulerDeg = eulerDeg;
            }
        };
        script.onDestroyEntity = [&](const std::string& name) {
            const auto e = findByName(name);
            if (!scene.alive(e)) {
                return;
            }
            if (auto* b = scene.tryGet<BodyC>(e)) {
                if (player.holding && player.held.value == b->id.value) {
                    player.holding = false; // never keep a handle to a dead body
                    player.chargePress = false;
                }
                bodyToEntity.erase(b->id.value);
                physics.removeBody(b->id);
            }
            if (aimEntity == e) {
                aimEntity = forge::ecs::kNullEntity;
            }
            entityByName.erase(name);
            scene.destroy(e);
        };
        script.onSpawnEntity = [&](const std::string& name, glm::vec3 pos, glm::vec3 sc,
                                   glm::vec3 half, const std::string& texture, bool dynamic,
                                   const std::string& mesh, const forge::SpawnOptions& options) {
            const auto mi = modelByName.find(mesh);
            spawnEntity(name, pos, sc, mi != modelByName.end() ? mi->second : cubeModel,
                        surfaceOf(texture), half, dynamic, options.restitution, &options);
        };
        // ---- Upgrade pass seams (ADR-029).
        script.onSetEntityEmissive = [&](const std::string& name, glm::vec3 emissive) {
            if (const auto e = findByName(name); scene.alive(e)) {
                if (auto* mr = scene.tryGet<MeshRendererC>(e)) {
                    mr->emissive = emissive;
                }
            }
        };
        script.onSetEntityTint = [&](const std::string& name, glm::vec3 tint) {
            if (const auto e = findByName(name); scene.alive(e)) {
                if (auto* mr = scene.tryGet<MeshRendererC>(e)) {
                    mr->tint = tint;
                }
            }
        };
        script.onSetEntityMaterial = [&](const std::string& name, std::optional<float> roughness,
                                         std::optional<float> metallic) { // ADR-033
            if (const auto e = findByName(name); scene.alive(e)) {
                if (auto* mr = scene.tryGet<MeshRendererC>(e)) {
                    mr->roughness = roughness ? std::clamp(*roughness, 0.0f, 1.0f) : mr->roughness;
                    mr->metallic = metallic ? std::clamp(*metallic, 0.0f, 1.0f) : mr->metallic;
                }
            }
        };
        // ---- Skeletal animation seams (ADR-030).
        script.onAnimPlay = [&](const std::string& name, const std::string& clip,
                                const forge::AnimPlayOptions& o) {
            const auto e = findByName(name);
            auto* a = scene.alive(e) ? scene.tryGet<AnimatorC>(e) : nullptr;
            if (a == nullptr) {
                return false;
            }
            const bool ok = a->animator.play(
                clip, forge::anim::PlayOptions{o.loop, o.speed, o.fade, o.restart, o.inertial});
            if (!ok) {
                FORGE_WARN("anim.play: '{}' has no clip '{}'", name, clip);
            }
            return ok;
        };
        script.onAnimClips = [&](const std::string& modelName) {
            std::vector<std::string> names;
            const auto it = modelByName.find(modelName);
            if (it != modelByName.end() && models[it->second].clips) {
                for (const auto& clip : *models[it->second].clips) {
                    names.push_back(clip.name);
                }
            }
            return names;
        };
        script.onAnimTime = [&](const std::string& name) -> std::optional<std::pair<float, float>> {
            const auto e = findByName(name);
            const auto* a = scene.alive(e) ? scene.tryGet<AnimatorC>(e) : nullptr;
            if (a == nullptr || !a->animator.playing()) {
                return std::nullopt;
            }
            return std::make_pair(a->animator.time(), a->animator.duration());
        };
        script.onEntityExists = [&](const std::string& name) {
            return scene.alive(findByName(name));
        };
        script.onBodyName = [&](uint32_t body) {
            const auto it = bodyToEntity.find(body);
            if (it == bodyToEntity.end() || !scene.alive(it->second)) {
                return std::string();
            }
            return scene.get<Name>(it->second).value;
        };
        script.onHasModel = [&](const std::string& model) {
            return modelByName.find(model) != modelByName.end();
        };
        script.onBodyId = [&](const std::string& name) -> uint32_t {
            const auto e = findByName(name);
            if (!scene.alive(e)) {
                return 0;
            }
            const auto* b = scene.tryGet<BodyC>(e);
            return b != nullptr ? b->id.value : 0;
        };
        script.onPushPlayer = [&](glm::vec3 velocity) { physics.pushCharacter(velocity); };
        script.onPlayerVelocity = [&]() { return physics.characterVelocity(); };
        script.onPlayerGrounded = [&]() { return physics.characterGrounded(); };
        script.onDrivePlayer = [&](glm::vec3 direction, bool jumpHeld, bool sprint) {
            scripted.direction = {direction.x, 0.0f, direction.z};
            scripted.jumpHeld = jumpHeld;
            scripted.sprint = sprint;
            scripted.active = true;
        };
        script.onPlayerHolding = [&]() {
            if (!player.holding) {
                return std::string();
            }
            const auto it = bodyToEntity.find(player.held.value);
            return it != bodyToEntity.end() && scene.alive(it->second)
                       ? scene.get<Name>(it->second).value
                       : std::string();
        };
        script.onPlayerDrop = [&]() {
            player.holding = false;
            player.chargePress = false;
            player.chargeTime = 0.0f;
            player.throwSpeed = 11.0f;
        };
        script.onSetLight = [&](const std::string& id, glm::vec3 position, glm::vec3 color,
                                float radius) {
            lights[id] = forge::PointLight{position, radius, color};
        };
        script.onClearLight = [&](const std::string& id) { lights.erase(id); };
        // Sky (ADR-030): scripts describe it; the host resolves the panorama
        // name against the texture registry. Unknown names keep the gradient.
        script.onSetSky = [&](const forge::SkyOptions& o) {
            if (!renderer) {
                return;
            }
            forge::Sky sky; // the renderer's defaults, overridden field by field
            sky.zenith = o.zenith.value_or(sky.zenith);
            sky.horizon = o.horizon.value_or(sky.horizon);
            sky.ground = o.ground.value_or(sky.ground);
            sky.sunSize = o.sunSize.value_or(sky.sunSize);
            sky.sunIntensity = o.sunIntensity.value_or(sky.sunIntensity);
            sky.sunHalo = o.sunHalo.value_or(sky.sunHalo);
            sky.panoramaIntensity = o.textureIntensity.value_or(sky.panoramaIntensity);
            sky.panoramaYaw = o.textureYaw.value_or(sky.panoramaYaw);
            if (!o.texture.empty()) {
                if (const auto it = textureByName.find(o.texture); it != textureByName.end()) {
                    sky.panorama = it->second;
                } else {
                    FORGE_WARN("set_sky: no texture '{}', keeping the gradient", o.texture);
                }
            }
            renderer->setSky(sky);
        };
        script.onSetFog = [&](glm::vec3 color, float density) {
            if (renderer) {
                renderer->setFog(color, density);
            }
        };
        script.onSetAmbient = [&](glm::vec3 sky, glm::vec3 ground, float weight) { // ADR-033
            if (renderer) {
                renderer->setAmbient(sky, ground, weight);
            }
        };
        script.onShadeBox = [&](const std::string& id, glm::vec3 min, glm::vec3 max, float ambient,
                                float fade) {
            shadeBoxes[id] = {min, max, ambient, fade};
            if (renderer) {
                std::vector<forge::Renderer::ShadeBox> list;
                for (const auto& [key, box] : shadeBoxes) {
                    list.push_back(box);
                }
                renderer->setShadeBoxes(list);
            }
        };
        script.onSetExposure = [&](float exposure) {
            if (renderer) {
                renderer->setExposure(exposure);
            }
        };
        struct Eyes { // UNIT-7's, failing or starting: only while the game runs, never behind a menu
            float glitch = 0.0f;
            float raw = 0.0f, blur = 0.0f, tone = 0.0f, gain = 0.0f;
        } eyes;
        script.onSetGlitch = [&](float amount) { eyes.glitch = amount; };
        script.onSetEye = [&](float raw, float blur, float tone, float gain) {
            eyes = {eyes.glitch, raw, blur, tone, gain};
        };
        script.onSetBloom = [&](float intensity) {
            if (renderer) {
                renderer->setBloom(intensity);
            }
        };
        script.onToast = [&](const std::string& text, float seconds) {
            if (toasts.size() >= 4) {
                toasts.erase(toasts.begin());
            }
            toasts.push_back({text, seconds});
        };
        script.onSetStat = [&](const std::string& key, const std::string& value) {
            for (auto it = stats.begin(); it != stats.end(); ++it) {
                if (it->first == key) {
                    if (value.empty()) {
                        stats.erase(it);
                    } else {
                        it->second = value;
                    }
                    return;
                }
            }
            if (!value.empty()) {
                stats.emplace_back(key, value);
            }
        };
        script.onCameraShake = [&](float amount) {
            cameraShake = std::min(cameraShake + amount, 1.5f);
        };
        script.onSaveValue = [&](const std::string& key, double value) {
            // Reserved keys belong to the host's own settings.
            if (key == "sensitivity" || key == "invert_y" || key == "volume" ||
                key == "fullscreen" || key == "checkpoint" || key == "vsync" || key == "show_fps" || key == "playlog" ||
                key == "gfx" || key == "ao" || key == "aa" || key == "scale" ||
                key.find('=') != std::string::npos) {
                return;
            }
            const auto it = settings.values.find(key);
            if (it == settings.values.end() || it->second != value) {
                settings.values[key] = value;
                saveSettings(kSettingsPath, settings);
            }
        };
        script.onLoadValue = [&](const std::string& key) {
            const auto it = settings.values.find(key);
            return it != settings.values.end() ? it->second : 0.0;
        };
        // Colour language (week 9): scripts retint by name — doors flip
        // red/green, plates orange/green. Unknown names are a no-op.
        script.onSetEntityTexture = [&](const std::string& name, const std::string& texture) {
            const auto e = findByName(name);
            const sandbox::Surface surface = surfaceOf(texture);
            if (scene.alive(e) && surface.named) {
                if (auto* mr = scene.tryGet<MeshRendererC>(e)) {
                    mr->wear(surface);
                }
            }
        };
        script.onPlayerPosition = [&]() { return physics.characterPosition(); };
        // Aim + charge seams (week 12): the same eye/look the glove uses, the
        // charge-press timer, and the script-tuned launch speed (clamped to
        // the 11..25 design range; reset to legacy after every throw).
        script.onPlayerLook = [&]() { return std::make_pair(camEye, camLook); };
        script.onPlayerCharge = [&]() { return player.chargePress ? player.chargeTime : 0.0f; };
        script.onSetThrowSpeed = [&](float speed) {
            player.throwSpeed = std::clamp(speed, 11.0f, 25.0f);
        };
        // Reticle answer-back (week 12): Lua owns when, we own the pixels.
        script.onSetReticle = [&](const std::string& mode, float value) {
            reticleMode = mode;
            reticleValue = std::clamp(value, 0.0f, 1.0f);
        };
        // Per-room lighting pass (week 5): scene.lua tints the key light by
        // player z. Renderer holds it across frames; zero dir = keep the angle.
        script.onSetLighting = [&](glm::vec3 color, glm::vec3 dir) {
            if (renderer) { // bugfix: no-Vulkan runs crashed on the first frame
                renderer->setLighting(color, dir);
            }
        };
        // Respawn/checkpoint (week 6): the script warps the player; the host
        // owns the character controller (zeroes velocity on the teleport).
        script.onSetPlayerPosition = [&](glm::vec3 p) {
            physics.setCharacterPosition(p);
            player.holding = false; // a warp drops whatever you were carrying
            player.chargePress = false;
            player.chargeTime = 0.0f;
        };
        // Run complete (week 6): the script fires this once the finale clears.
        // The host raises the win screen and frees the cursor for the menu.
        script.onWin = [&]() {
            gameState = GameState::Won;
            openMenu(MenuScreen::Main);
            cursorForState();
        };
        // Objective hint (week 7): the script owns the words, we own the pixels.
        script.onSetHint = [&](const std::string& text) { hudHint = text; };
        // Save seam (week 10): the script reports the furthest checkpoint;
        // we persist it. The title menu turns it into a Continue button.
        script.onSaveCheckpoint = [&](int checkpoint) {
            if (checkpoint != settings.savedCheckpoint) {
                settings.savedCheckpoint = checkpoint;
                saveSettings(kSettingsPath, settings);
            }
        };
        // Save slots (ADR-035): the script hands over the text, we stamp it
        // and write it whole: temp file, flushed and closed with every step
        // checked, and only then renamed over the old save (ADR-037). Any
        // failure removes the temp and leaves the previous save untouched.
        // An autosave failure says so once per failure streak (a toast);
        // the next checkpoint simply tries again.
        bool autosaveFailShown = false;
        constexpr float kSaveMark = 2.6f; // seconds: long enough to be seen, the file is written at once
        float saveMark = 0.0f;
        float saveClock = 0.0f;
        script.onWriteSave = [&](const std::string& slot, const std::string& text) {
            lastWriteOk = false;
            if (!validSlotName(slot)) {
                FORGE_WARN("save: bad slot name '{}'", slot);
                return false;
            }
            std::error_code ec;
            std::filesystem::create_directories(saveDir, ec);
            const auto path = saveDir / (slot + ".sav");
            // a unique temp per write (pid + counter), so overlapping writers
            // or a stale temp never collide
            static unsigned saveTmpCounter = 0;
            auto tmp = path;
            tmp += "." + std::to_string(FORGE_GETPID()) + "." + std::to_string(++saveTmpCounter) +
                   ".tmp";
            const auto fail = [&](const std::string& why) {
                std::error_code rmEc;
                std::filesystem::remove(tmp, rmEc);
                FORGE_WARN("save: {} ({}); the previous save is kept", why, path.string());
                if (slot == "auto" && !autosaveFailShown) {
                    autosaveFailShown = true;
                    script.onToast("Autosave failed", 2.5f);
                }
                return false;
            };
            {
                std::ofstream out(tmp, std::ios::trunc | std::ios::binary);
                if (!out.is_open()) {
                    return fail("could not open " + tmp.string());
                }
                const std::time_t nowT = std::time(nullptr);
                out << "saved=" << localStamp(nowT) << "\n"
                    << "saved_unix=" << static_cast<long long>(nowT) << "\n"
                    << text;
                out.flush();
                if (!out) {
                    out.close(); // Windows cannot delete an open file (fail() removes tmp)
                    return fail("could not write " + tmp.string());
                }
                out.close();
                if (out.fail()) {
                    return fail("could not close " + tmp.string());
                }
            }
            std::filesystem::rename(tmp, path, ec);
            if (ec) {
                return fail("could not replace it: " + ec.message());
            }
            if (slot == "auto") {
                autosaveFailShown = false;
            }
            slotsDirty = true;
            lastWriteOk = true;
            saveMark = kSaveMark;
            FORGE_INFO("game saved: {}", path.string());
            return true;
        };
        script.onReadSave = [&](const std::string& slot) -> std::optional<std::string> {
            if (!validSlotName(slot)) {
                return std::nullopt;
            }
            std::ifstream in(saveDir / (slot + ".sav"), std::ios::binary);
            if (!in) {
                return std::nullopt;
            }
            std::stringstream text;
            text << in.rdbuf();
            return text.str();
        };
        script.onDeleteSave = [&](const std::string& slot) {
            std::error_code ec;
            const bool removed =
                validSlotName(slot) && std::filesystem::remove(saveDir / (slot + ".sav"), ec);
            slotsDirty = true;
            return removed;
        };
        // Location/mission pass (ADR-031).
        script.onSetPrompt = [&](const std::string& text) { hudPrompt = text; };
        bool compassLand = false;
        std::vector<forge::BookView::Mark> compassMarks;
        script.onSetCompass = [&](bool on) { compassLand = on; };
        script.onCompassMarks = [&](std::vector<forge::BookView::Mark> marks) {
            compassMarks = std::move(marks);
        };
        script.onSetMission = [&](const std::string& title, const std::vector<std::string>& lines) {
            missionTitle = title;
            missionLines = lines;
        };
        script.onCameraShot = [&](glm::vec3 eye, glm::vec3 target, float fov) {
            cinema.eye = eye;
            cinema.target = target;
            cinema.fov = std::clamp(fov, 15.0f, 100.0f);
            cinema.shot = true;
        };
        script.onSetLids = [&](float open) { cinema.lids = std::clamp(open, 0.0f, 1.0f); };
        script.onSetConsole = [&](const std::vector<std::string>& lines) {
            cinema.console = lines;
        };
        script.onSetBoot = [&](std::optional<forge::BootView> view) {
            cinema.boot = std::move(view);
        };
        script.onTeach = [&](const std::vector<std::string>& actions) { lesson.wanted = actions; };
        script.onSetBars = [&](float amount) {
            cinema.bars = std::clamp(amount, 0.0f, 1.0f);
            if (cinema.bars <= 0.0f) {
                cinema.offersSkip = true;
            }
        };
        script.onSay = [&](const std::string& speaker, const std::string& text, float seconds,
                           bool voiced) {
            sayLine = {speaker, text, std::max(seconds, 0.1f), std::max(seconds, 0.1f), voiced};
        };
        script.onSetFade = [&](float alpha) { fadeAlpha = std::clamp(alpha, 0.0f, 1.0f); };
        script.onIsDev = [&]() { return devMode; };
        script.onSetViewDistance = [&](float meters) {
            viewDistance = std::clamp(meters, 20.0f, 1000.0f);
        };
        sandbox::Mobs mobs(
            physics,
            {.animator =
                 [&](const std::string& name) -> forge::anim::Animator* {
                 const auto e = findByName(name);
                 auto* c = scene.alive(e) ? scene.tryGet<AnimatorC>(e) : nullptr;
                 return c != nullptr ? &c->animator : nullptr;
             },
             .place =
                 [&](const std::string& name, const glm::vec3& at, const glm::vec3& euler) {
                     if (const auto e = findByName(name); scene.alive(e)) {
                         auto& t = scene.get<TransformC>(e);
                         t.position = at;
                         t.eulerDeg = euler;
                     }
                 },
             .held = [&]() { return player.holding ? player.held : forge::BodyId{}; }});
        // ---- The body, the view, blows (ADR-046): Lua says what and when.
        const auto unitAnimator = [&]() -> forge::anim::Animator* {
            auto* c = scene.alive(unitEntity) ? scene.tryGet<AnimatorC>(unitEntity) : nullptr;
            return c != nullptr ? &c->animator : nullptr;
        };
        using forge::Args;
        using forge::Value;
        script.expose("body.clips", [&](const Args& a) -> Value {
            unit.setClips(a[0].table());
            return unitAnimator() != nullptr;
        });
        // play{clip=, over=, loop=, speed=, fade=, walk=, turn=yaw degrees, slide=vec3, aim=s, travel=}
        script.expose("body.play", [&](const Args& a) -> Value {
            const forge::Table& t = a[0].table();
            auto* an = unitAnimator();
            if (an == nullptr) {
                return false;
            }
            sandbox::Body::Action act;
            act.clip = t["clip"].text();
            act.over = t["over"].truth();
            act.loop = t["loop"].truth();
            act.speed = t["speed"].number(act.speed);
            act.fade = t["fade"].number(act.fade);
            act.walk = t["walk"].number(act.walk);
            act.slide = t["slide"].vector();
            act.aim = t["aim"].number(act.aim);
            act.travel = t["travel"].number(act.travel);
            if (!t["turn"].none()) {
                act.turnTo = glm::radians(t["turn"].number());
            }
            if (!sight.third && !unit.acting() && !act.over) {
                unit.warp(glm::radians(player.yaw)); // it stood idle while nobody saw it
            }
            const bool ok = unit.act(act, *an);
            if (ok && !sight.third && !act.loop) { // through the eyes only the glove tells of it
                const bool blow = !act.over && act.clip.find("Dodge") == std::string::npos;
                gloveClip = blow ? &gloveThrowClip : &gloveGrabClip;
                gloveClipTime = 0.0f;
                gloveClipAmp = blow ? 1.7f : 1.0f;
            }
            if (!ok) {
                FORGE_WARN("body.play: no clip '{}'", act.clip);
            }
            return ok;
        });
        script.expose("body.model", [&](const Args& a) -> Value { // other legs, the same clips
            const auto it = modelByName.find(a[0].text());
            if (!scene.alive(unitEntity) || it == modelByName.end() || !models[it->second].skeleton) {
                return false;
            }
            auto& mr = scene.get<MeshRendererC>(unitEntity);
            if (mr.model != it->second) {
                mr.model = it->second;
                scene.get<AnimatorC>(unitEntity).animator =
                    forge::anim::Animator(models[it->second].skeleton, models[it->second].clips);
                unit.unbind();
                unit.warp(glm::radians(player.yaw));
            }
            return true;
        });
        script.expose("body.stop", [&](const Args& a) -> Value {
            if (auto* an = unitAnimator()) {
                unit.stop(*an, a[0].number(0.18f));
            }
            return {};
        });
        script.expose("body.state", [&](const Args&) -> Value { // clip ("" = free), seconds into it
            forge::Table t;
            t.fields["clip"] = unit.clip();
            t.fields["time"] = unit.clipTime();
            t.fields["yaw"] = glm::degrees(unit.yaw());
            auto* an = unitAnimator();
            t.fields["over"] = an != nullptr && an->overPlaying();
            return t;
        });
        script.expose("body.hit", [&](const Args& a) -> Value { // direction, strength
            if (auto* an = unitAnimator()) {
                unit.hit(a[0].vector(), a[1].number(1.0f), *an);
            }
            return {};
        });
        script.expose("body.bone", [&](const Args& a) -> Value {
            auto* an = unitAnimator();
            return an != nullptr ? Value(unit.bone(a[0].text(), *an)) : Value();
        });
        script.expose("body.hide", [&](const Args& a) -> Value {
            sight.hideBody = a[0].truth(true);
            return {};
        });
        script.expose("view.set", [&](const Args& a) -> Value { // "first" | "third"
            const bool third = a[0].text() == "third";
            if (third != sight.third) {
                sight.third = third;
                chase.cut();
                unit.warp(glm::radians(player.yaw));
            }
            return {};
        });
        script.expose("view.get", [&](const Args&) -> Value { return sight.third ? "third" : "first"; });
        script.expose("view.key", [&](const Args& a) -> Value { // may the player change it (V)?
            sight.allowed = a[0].truth(true);
            return {};
        });
        script.expose("view.mood", [&](const Args& a) -> Value { // {aims=, faces=, fights=}
            const forge::Table& t = a[0].table();
            sight.aims = t["aims"].truth();
            sight.faces = t["faces"].truth();
            sight.fights = t["fights"].truth();
            sight.walk = std::clamp(t["walk"].number(1.0f), 0.0f, 2.0f);
            return {};
        });
        script.expose("view.lock", [&](const Args& a) -> Value { // a point to keep in view, or nil
            sight.lock = a[0].none() ? std::nullopt : std::optional<glm::vec3>(a[0].vector());
            return {};
        });
        script.expose("view.kick", [&](const Args& a) -> Value {
            chase.kick(a[0].vector());
            return {};
        });
        script.expose("game.slow", [&](const Args& a) -> Value { // scale, real seconds
            slow.scale = std::clamp(a[0].number(1.0f), 0.02f, 1.0f);
            slow.left = std::clamp(a[1].number(), 0.0f, 1.0f);
            return {};
        });
        script.expose("player.grab", [&](const Args& a) -> Value { // into the glove, wherever it is
            const auto e = findByName(a[0].text());
            const auto* b = scene.alive(e) ? scene.tryGet<BodyC>(e) : nullptr;
            if (b == nullptr || !b->dynamic) {
                return false;
            }
            player.held = b->id;
            player.holding = true;
            player.chargePress = false;
            player.chargeTime = 0.0f;
            audio.play("assets/sounds/grab.wav");
            return true;
        });
        script.expose("hud.offer_skip", [&](const Args& a) -> Value { // until the bars are gone
            cinema.offersSkip = a[0].truth();
            return {};
        });
        script.expose("hud.hull", [&](const Args& a) -> Value { // 0..1, how visible
            hull.share = a[0].number(1.0f);
            hull.alpha = std::clamp(a[1].number(), 0.0f, 1.0f);
            return {};
        });
        if (devMode) { // {button 0.. | GLFW key code}, down
            script.expose("dev.mouse", [&](const Args& a) -> Value {
                devKeys.push_back({true, static_cast<int>(a[0].number()), a[1].truth()});
                return {};
            });
            script.expose("dev.key", [&](const Args& a) -> Value {
                devKeys.push_back({false, static_cast<int>(a[0].number()), a[1].truth()});
                return {};
            });
        }
        script.expose("play.state", [&](const Args& a) -> Value { // what the play log shall remember
            playLog.say(a[0].text());
            return {};
        });
        script.expose("play.note", [&](const Args& a) -> Value { // something happened: a line and a picture
            playLog.note(a[0].text());
            return {};
        });
        script.expose("hud.vitals", [&](const Args& a) -> Value { // hull, how visible, may be mended, mending
            hull.bar = std::clamp(a[1].number(), 0.0f, 1.0f);
            hull.mendable = a[2].truth();
            hull.mending = std::clamp(a[3].number(), 0.0f, 1.0f);
            return {};
        });
        script.expose("hud.tag", [&](const Args& a) -> Value { // a mark on somebody (world), or nil
            hull.tag = a[0].none() ? std::nullopt : std::optional<glm::vec3>(a[0].vector());
            return {};
        });
        script.expose("player.aims_at", [&](const Args&) -> Value { // what the glove would grab
            const auto* n = scene.alive(aimEntity) ? scene.tryGet<Name>(aimEntity) : nullptr;
            return n != nullptr ? n->value : std::string();
        });
        script.expose("player.thrown", [&](const Args&) -> Value { // body, charge 0..1, how many so far
            forge::Table t;
            t.fields["body"] = lastThrow.body;
            t.fields["charge"] = lastThrow.charge;
            t.fields["count"] = lastThrow.count;
            return t;
        });
        // ---- Open country (World.hpp): one ground and what grows on it, loaded once, on the way there.
        // load{ dir=, at=vec3, size=metres (cell 1 m), low=, high=, layers={4 surfaces}, levels=vec3,
        //       species={ {models={..}, until={..}, shadow=, lean=, trunk=, trunk_high=, shrink=, tint_a=, tint_b=} } }
        script.expose("world.load", [&](const Args& a) -> Value {
            const forge::Table& t = a[0].table();
            if (ground.loaded()) {
                return true;
            }
            forge::world::Ground::Desc d;
            const std::string dir = t["dir"].text();
            d.heights = dir + "/height.png";
            d.cover = dir + "/cover.png";
            d.corner = t["at"].vector();
            d.cell = t["cell"].number(1.0f);
            d.low = t["low"].number();
            d.high = t["high"].number(100.0f);
            d.levels = t["levels"].vector(d.levels);
            if (renderer) {
                forge::MaterialDesc m;
                const auto& layers = t["layers"].table().list;
                for (size_t i = 0; i < 4 && i < layers.size(); ++i) {
                    m.ground[i] = surfaceOf(layers[i].text()).material;
                }
                m.roughness = 1.0f;
                d.material = renderer->addMaterial(m);
            }
            if (!ground.load(d, renderer ? &*renderer : nullptr, physics)) {
                return false;
            }
            std::vector<forge::world::Scatter::Species> species;
            for (const Value& v : t["species"].table().list) {
                const forge::Table& s = v.table();
                forge::world::Scatter::Species one;
                for (const Value& name : s["models"].table().list) {
                    const auto it = modelByName.find(name.text());
                    if (it == modelByName.end()) {
                        FORGE_WARN("world.load: no model '{}'", name.text());
                        continue;
                    }
                    one.models.push_back(&models[it->second]);
                }
                for (const Value& u : s["until"].table().list) {
                    one.until.push_back(u.number());
                }
                one.shadow = s["shadow"].number();
                one.lean = s["lean"].number();
                one.trunk = s["trunk"].number();
                one.trunkHigh = s["trunk_high"].number(3.0f);
                one.shrink = s["shrink"].number();
                one.tintA = s["tint_a"].vector(glm::vec3(1.0f));
                one.tintB = s["tint_b"].vector(one.tintA);
                one.box = s["box"].vector(glm::vec3(0.0f));
                one.boxAt = s["box_at"].vector(glm::vec3(0.0f));
                one.soft = s["soft"].text();
                one.softRadius = s["soft_radius"].number();
                species.push_back(std::move(one));
            }
            return scatter.load(dir + "/scatter.bin", d.corner, std::move(species), ground, physics);
        });
        script.expose("render.set_mist", [&](const Args& a) -> Value { // density at its base, base y, thinning per metre
            if (renderer) {
                renderer->setMist(a[0].number(), a[1].number(), a[2].number(0.2f));
            }
            return {};
        });
        script.expose("world.loaded", [&](const Args&) -> Value { return ground.loaded(); });
        script.expose("world.show", [&](const Args& a) -> Value { // only drawn where one can see it
            worldShown = a[0].truth(true);
            return {};
        });
        script.expose("world.height", [&](const Args& a) -> Value { // x, z -> y, or nil
            const auto h = ground.height(a[0].number(), a[1].number());
            return h ? Value(*h) : Value();
        });
        script.expose("world.normal", [&](const Args& a) -> Value {
            return ground.normal(a[0].number(), a[1].number());
        });
        script.expose("world.cover", [&](const Args& a) -> Value { // x, z, channel 0..3
            return ground.cover(a[0].number(), a[1].number(), static_cast<int>(a[2].number()));
        });
        script.expose("world.trunks", [&](const Args&) -> Value { // {vec3(x, z, radius)...}
            forge::Table out;
            for (const glm::vec3& p : scatter.trunks()) {
                out.list.emplace_back(p);
            }
            return out;
        });
        script.expose("world.boxes", [&](const Args&) -> Value { // {{x=, z=, hx=, hz=, yaw=, at=}...}
            forge::Table out;
            for (const auto& b : scatter.boxes()) {
                forge::Table one;
                one.fields["x"] = b.x;
                one.fields["z"] = b.z;
                one.fields["hx"] = b.halfX;
                one.fields["hz"] = b.halfZ;
                one.fields["yaw"] = b.yawDeg;
                one.fields["at"] = b.copy;
                out.list.emplace_back(std::move(one));
            }
            return out;
        });
        script.expose("world.brush", [&](const Args& a) -> Value { // pos, radius -> soft plant's name or nil
            const std::string name = scatter.brush(a[0].vector(), a[1].number(0.3f));
            return name.empty() ? Value() : Value(name);
        });
        // A plant holds one back for a moment; asked again while one stands in it.
        script.expose("player.wade", [&](const Args& a) -> Value { // share of the walking speed
            sight.wade = std::clamp(a[0].number(1.0f), 0.2f, 1.0f);
            sight.wadeLeft = 0.2f;
            return {};
        });
        script.expose("world.clear", [&](const Args& a) -> Value { // at, radius, species index (1..) or nil
            return scatter.clear(a[0].vector(), a[1].number(1.0f),
                                 static_cast<int>(a[2].number(0.0f)) - 1, physics);
        });
        // ---- Machines that walk (Mobs.hpp).
        script.expose("mob.add", [&](const Args& a) -> Value { return mobs.add(a[0].text(), a[1].table()); });
        script.expose("mob.remove", [&](const Args& a) -> Value {
            if (a.size() == 0) {
                mobs.clear();
            } else {
                mobs.remove(a[0].text());
            }
            return {};
        });
        script.expose("mob.go", [&](const Args& a) -> Value { return mobs.go(a[0].text(), a[1].vector()), Value(); });
        script.expose("mob.face", [&](const Args& a) -> Value { // name, yaw in degrees (0 = +z) or nil
            mobs.face(a[0].text(), a[1].none() ? std::nullopt : std::optional<float>(a[1].number()));
            return {};
        });
        script.expose("mob.shove", [&](const Args& a) -> Value { return mobs.shove(a[0].text(), a[1].vector()), Value(); });
        script.expose("mob.leap", [&](const Args& a) -> Value { return mobs.leap(a[0].text(), a[1].vector()), Value(); });
        script.expose("mob.crouch", [&](const Args& a) -> Value { return mobs.crouch(a[0].text(), a[1].number()), Value(); });
        script.expose("mob.warp", [&](const Args& a) -> Value { return mobs.warp(a[0].text(), a[1].vector(), a[2].number()), Value(); });
        script.expose("mob.state", [&](const Args& a) -> Value { return mobs.state(a[0].text()); });
        script.expose("mob.events", [&](const Args&) -> Value { // since the last call
            forge::Table out;
            for (const sandbox::Mobs::Event& e : mobs.takeEvents()) {
                forge::Table t;
                t.fields = {{"kind", e.kind}, {"mob", e.mob},     {"at", e.at},
                            {"way", e.way},   {"force", e.force}, {"body", e.body}};
                if (const auto it = bodyToEntity.find(e.body); it != bodyToEntity.end()) {
                    t.fields["thing"] = scene.get<Name>(it->second).value;
                }
                out.list.emplace_back(std::move(t));
            }
            return out;
        });
        // A machine comes apart: pieces, each a loose body where its node was.
        // name, { {node=, model=, half=vec3, density=, name=} ... }, push (world), spin
        script.expose("mob.burst", [&](const Args& a) -> Value {
            const auto e = findByName(a[0].text());
            const auto* c = scene.alive(e) ? scene.tryGet<AnimatorC>(e) : nullptr;
            forge::Table names;
            if (c == nullptr) {
                return names;
            }
            const glm::mat4 at = trs(scene.get<TransformC>(e));
            const glm::vec3 push = a[2].vector();
            const bool lies = a[3].truth(); // nothing flies: it only comes apart where it is
            int n = 0;
            for (const Value& v : a[1].table().list) {
                const forge::Table& t = v.table();
                const auto model = modelByName.find(t["model"].text());
                const int32_t node = c->animator.node(t["node"].text());
                if (model == modelByName.end() || node < 0) {
                    continue;
                }
                const glm::mat4 where = at * c->animator.nodeTransform(node);
                forge::BoxDesc desc;
                desc.halfExtents = t["half"].vector(glm::vec3(0.1f));
                desc.position = glm::vec3(where * glm::vec4(t["offset"].vector(), 1.0f));
                desc.type = forge::BodyType::Dynamic;
                desc.density = t["density"].number(900.0f);
                desc.restitution = 0.25f;
                desc.friction = 0.7f;
                desc.rotation = glm::normalize(glm::quat_cast(
                    glm::mat3(glm::normalize(glm::vec3(where[0])), glm::normalize(glm::vec3(where[1])),
                              glm::normalize(glm::vec3(where[2])))));
                const std::string name = t["name"].text(a[0].text() + " piece " + std::to_string(++n));
                const auto piece = spawnEntity(name, desc.position, glm::vec3(1.0f), model->second,
                                               surfaceOf(""), glm::vec3(0.0f), false);
                const auto body = physics.addBox(desc);
                scene.emplace<BodyC>(piece, BodyC{body, true, false});
                bodyToEntity[body.value] = piece;
                // Everyone flies its own way: out from the middle, and tumbling.
                const float k = 0.7f + 0.6f * std::fmod(static_cast<float>(n) * 0.618f, 1.0f);
                const glm::vec3 out = desc.position - glm::vec3(at * glm::vec4(0, 0.4f, 0, 1));
                if (!lies) {
                    physics.setLinearVelocity(body, push * k + out * 3.0f + glm::vec3(0, 1.6f * k, 0));
                    physics.setAngularVelocity(body, glm::vec3(std::sin(n * 2.4f), std::cos(n * 1.7f),
                                                               std::sin(n * 4.1f)) * (5.0f * k));
                }
                names.list.emplace_back(name);
            }
            return names;
        });
        script.expose("anim.knock", [&](const Args& a) -> Value { // entity, node, push (model space)
            const auto e = findByName(a[0].text());
            if (auto* c = scene.alive(e) ? scene.tryGet<AnimatorC>(e) : nullptr) {
                c->animator.knock(c->animator.node(a[1].text()), a[2].vector());
            }
            return {};
        });
        const auto animatorOf = [&](const std::string& name) -> forge::anim::Animator* {
            const auto e = findByName(name);
            auto* c = scene.alive(e) ? scene.tryGet<AnimatorC>(e) : nullptr;
            return c != nullptr ? &c->animator : nullptr;
        };
        script.expose("anim.bend", [&, animatorOf](const Args& a) -> Value { // entity, node, axis, degrees: kept
            if (auto* an = animatorOf(a[0].text())) {
                an->bend(an->node(a[1].text()),
                         glm::angleAxis(glm::radians(a[3].number()), glm::normalize(a[2].vector({0, 1, 0}))));
            }
            return {};
        });
        script.expose("anim.shift", [&, animatorOf](const Args& a) -> Value { // entity, node, by: kept
            if (auto* an = animatorOf(a[0].text())) {
                an->shift(an->node(a[1].text()), a[2].vector());
            }
            return {};
        });
        script.expose("anim.bone", [&](const Args& a) -> Value { // entity, node: where in the world
            const auto e = findByName(a[0].text());
            const auto* c = scene.alive(e) ? scene.tryGet<AnimatorC>(e) : nullptr;
            const int32_t node = c != nullptr ? c->animator.node(a[1].text()) : -1;
            return node < 0 ? Value()
                            : Value(glm::vec3(trs(scene.get<TransformC>(e)) *
                                              c->animator.nodeTransform(node)[3]));
        });
        script.expose("physics.sphere", [&](const Args& a) -> Value { // from, dir, radius, far -> distance, or nil
            const auto hit = physics.sphereCast(a[0].vector(), glm::normalize(a[1].vector()),
                                                a[2].number(0.2f), a[3].number(1.0f));
            return hit ? Value(hit->distance) : Value();
        });
        script.expose("physics.surface", [&](const Args& a) -> Value { // from, dir, far -> {at, normal, name}
            const glm::vec3 dir = glm::normalize(a[1].vector());
            const auto hit = physics.raycastSurface(a[0].vector(), dir, a[2].number(1.0f), a[3].truth(true));
            if (!hit) {
                return {};
            }
            forge::Table t;
            t.fields["at"] = a[0].vector() + dir * hit->distance;
            t.fields["normal"] = hit->normal;
            const auto it = bodyToEntity.find(hit->body.value);
            t.fields["name"] = it != bodyToEntity.end() ? scene.get<Name>(it->second).value : std::string();
            return t;
        });
        script.onSetPlayerYaw = [&](float yawDeg, float pitchDeg) {
            player.yaw = yawDeg;
            player.pitch = std::clamp(pitchDeg, -89.0f, 89.0f);
            if (!unit.acting()) { // turned by a script: the body stands that way as well
                unit.warp(glm::radians(yawDeg));
            }
        };
        // The book (map, body, things, store): open over the standing world.
        sandbox::Book book(script, gameUi);
        book.loadMaps(devMode ? envOr("FORGE_MAPS", "assets/maps") : "assets/maps");
        book.onPageSound = [&]() { audio.play("assets/sounds/beep_ok.wav", 0.22f); };
        std::string bookWanted;            // forge.hud.open_book, until the script returns
        std::vector<std::string> bookKeys; // forge.hud.book_key (dev), for the next frame
        script.onOpenBook = [&](const std::string& page) { bookWanted = page; };
        script.onBookKey = [&](const std::string& key) {
            if (devMode) {
                bookKeys.push_back(key);
            }
        };
        script.onBookState = [&]() {
            return !devMode ? std::string{} : book.isOpen() ? book.page() : std::string{"closed"};
        };
        const auto bookMayOpen = [&]() { // in play, and not in a scene
            return playMode && gameState == GameState::Playing && !cinema.on &&
                   cinema.bars <= 0.001f && ui != nullptr;
        };
        standing = &book;
        script.bindScene();
        const std::string mainScript = "assets/scripts/scene.lua";
        script.runFile(mainScript);

        // Editor state: selection, simulation control, orbit camera.
        forge::ecs::Entity selected = forge::ecs::kNullEntity;
        bool paused = false;
        bool stepOnce = false;
        float camYaw = 39.0f;
        float camPitch = 17.0f;
        float camDist = 7.0f;
        const glm::vec3 camTarget{0.0f, 0.3f, 0.0f};

        // Edit assets/textures/crate.png or assets/scripts/scene.lua while
        // this runs — changes land in ~0.5 s.
        FileWatcher crateWatch{"assets/textures/crate.png"};
        FileWatcher scriptWatch{mainScript};
        // Script modules (ADR-031): every forge.include'd file is watched too.
        // A changed module re-runs the MAIN script, which re-includes it —
        // modules extend the main script's tables, so a lone re-run would
        // append its data twice.
        std::vector<FileWatcher> includeWatches;
        const auto syncIncludeWatches = [&]() {
            const auto& files = script.includedFiles();
            while (includeWatches.size() < files.size()) {
                includeWatches.emplace_back(files[includeWatches.size()]);
            }
        };
        syncIncludeWatches();

        // ADR-037: an armed glove charge dies with any pause or focus loss
        // (the release may never arrive); the held prop stays held, the whine
        // stops now (scripts are frozen behind a menu) and the next throw
        // needs a fresh press.
        const auto disarmCharge = [&]() {
            if (!player.chargePress && player.chargeTime <= 0.0f) {
                return;
            }
            player.chargePress = false;
            player.chargeTime = 0.0f;
            player.throwSpeed = 11.0f;
            script.runString("if cancelCharge then cancelCharge() end");
        };
        bool jointBudgetWarned = false;
        auto lastTime = std::chrono::steady_clock::now();
        auto lastPoll = lastTime;
        auto lastDevPoll = lastTime;
        // ---- ADR-036: frame-time accounting for the F3 overlay. Sums over a
        // half-second window, shown as that window's averages (and max).
        // FORGE_PERFLOG=1 also logs a line every 2 s (the harness reads it).
        struct PerfWindow {
            int frames = 0;
            int uneven = 0; // frames over 5 ms longer or shorter than the one before
            float lastMs = 0;
            float frameMs = 0, maxMs = 0, scriptMs = 0, physicsMs = 0, buildMs = 0, renderMs = 0,
                  waitMs = 0, gpuMs = 0;
            std::array<float, forge::kZoneCount> zoneMs{}; // ADR-038
        };
        PerfWindow perfAcc;
        PerfWindow perfShown;
        float perfClock = 0.0f;
        float perfLogClock = 0.0f;
        PerfWindow perfLogAcc;
        const bool perfLog = std::string(envOr("FORGE_PERFLOG", "")) == "1";
        using PerfClock = std::chrono::steady_clock;
        const auto msSince = [](PerfClock::time_point t0) {
            return std::chrono::duration<float, std::milli>(PerfClock::now() - t0).count();
        };
        float physicsMsFrame = 0.0f; // character move + physics step, this frame
        // Reused every frame (capacity kept: no per-frame allocation).
        std::vector<forge::DrawItem> frameItems;
        std::vector<glm::mat4> frameJoints;
        uint32_t frameNumber = 1; // counts drawn frames (MeshRendererC::lastDrawn)
        std::vector<forge::PointLight> frameLights;
        auto& input = window.input();
        auto capDeadline = lastTime; // ADR-037 menu/unfocused pacing (end of loop)
        sandbox::FramePacer pacer;
        int refreshHz = window.refreshRate();
        const bool pace = std::string(envOr("FORGE_PACE", "1")) != "0"; // 0: to compare
        while (!window.shouldClose()) {
            const auto frameStart = PerfClock::now();
            // Even frames under vsync (ADR-038): wait BEFORE the mouse is read.
            const bool vsynced =
                pace && renderer && std::string_view(renderer->presentModeName()) == "FIFO";
            if (frameNumber % 64 == 1) {
                refreshHz = window.refreshRate(); // it may have moved to another monitor
            }
            pacer.waitTurn(vsynced, refreshHz);
            window.pollEvents();
            for (const auto& [mouse, code, down] : std::exchange(devKeys, {})) { // (tests press real keys)
                if (mouse) {
                    window.input().onMouseButton(code, down ? 1 : 0);
                } else {
                    window.input().onKey(code, down ? 1 : 0);
                }
            }
            // ---- Focus (ADR-035). Losing focus mid-play (alt-tab, the Win
            // key, a click on another monitor) pauses: the cursor is free
            // only with the pause menu up. Regaining focus never resumes by
            // itself, and the click that brought the window back is not a
            // menu click. Dev runs keep simulating unfocused (the harness).
            const bool focused = window.isFocused();
            if (focused && !wasFocused) {
                clickGuard = 0.3f;
            }
            // The latch also catches a loss+regain inside one poll.
            const bool focusLostEvent = window.consumeFocusLost();
            if ((!focused && wasFocused) || focusLostEvent) {
                disarmCharge(); // ADR-037: alt-tab never leaves a throw armed
            }
            wasFocused = focused;
            // (Minimised counts as unfocused: Windows does not always send the
            // focus loss, e.g. a window that never became the foreground one.)
            const bool minimized = window.isMinimized();
            if (!devMode && playMode && gameState == GameState::Playing &&
                (!focused || minimized || focusLostEvent)) {
                gameState = GameState::Paused;
                openMenu(MenuScreen::Main);
                disarmCharge(); // at the state change itself
                FORGE_INFO("{}: paused", minimized ? "minimised" : "focus lost");
            }
            if (playMode && gameState != GameState::Playing) {
                disarmCharge(); // any menu state: a fresh press after resume
            }
            cursorForState();
            // Minimised (fullscreen alt-tab iconifies): 0x0 framebuffer, so
            // sleep on the event queue instead of spinning empty frames.
            // (Dev runs keep ticking, throttled to ~60 Hz, so a test survives it.)
            if (minimized) {
                if (!devMode) {
                    window.waitEvents(0.1);
                    lastTime = std::chrono::steady_clock::now();
                    continue;
                }
                window.waitEvents(1.0 / 60.0);
            }

            // F11 / Alt+Enter: fullscreen toggle, in every state.
            const bool altDown =
                input.isKeyDown(forge::Key::LeftAlt) || input.isKeyDown(forge::Key::RightAlt);
            if (input.wasKeyPressed(forge::Key::F11) ||
                (altDown && input.wasKeyPressed(forge::Key::Enter))) {
                setFullscreen(!window.isFullscreen());
            }
            // F8: "here!" - a mark in the play log, with a picture (ADR-049).
            if (input.wasKeyPressed(forge::Key::F8) && playLog.running()) {
                toasts.push_back({std::format("Marked: {}", playLog.mark()), 2.0f});
            }
            // F3: frame-time overlay (ADR-036), in every state; persisted.
            if (input.wasKeyPressed(forge::Key::F3)) {
                settings.showFps = !settings.showFps;
                saveSettings(kSettingsPath, settings);
            }
            // ---- Menu FSM input. In the editor (TAB, dev only), Esc keeps
            // its old meaning: quit. In play: Playing -> Paused; in a menu,
            // Esc backs out (confirm -> screen -> main); on the pause main
            // menu it resumes. Title/Won main: Esc only selects Quit.
            if (book.isOpen() && (!playMode || gameState != GameState::Playing)) {
                book.close(); // the game was paused under it
            }
            bool bookTookKeys = false; // this frame's presses were the book's
            {
                std::vector<std::string> pressed = std::move(bookKeys);
                bookKeys.clear();
                const bool shift = input.isKeyDown(forge::Key::LeftShift) ||
                                   input.isKeyDown(forge::Key::RightShift);
                const std::pair<forge::Key, const char*> names[] = {
                    {forge::Key::Tab, "tab"},     {forge::Key::M, "m"},
                    {forge::Key::I, "i"},         {forge::Key::Q, "q"},
                    {forge::Key::E, "e"},         {forge::Key::Escape, "esc"},
                    {forge::Key::Enter, "enter"}, {forge::Key::Up, "up"},
                    {forge::Key::Down, "down"},   {forge::Key::Left, "left"},
                    {forge::Key::Right, "right"}, {forge::Key::P, "p"},
                    {forge::Key::Space, "space"},  {forge::Key::J, "j"}};
                for (const auto& [key, name] : names) {
                    if (input.wasKeyPressed(key) && !(key == forge::Key::Enter && altDown)) {
                        pressed.emplace_back(key == forge::Key::Enter && shift ? "shift_enter"
                                                                               : name);
                    }
                }
                for (const std::string& name : pressed) {
                    if (name == "stats") {
                        FORGE_INFO("book: map {:.3f} ms, lines made anew {:.3f} ms, {} pieces",
                                   book.mapMs(), book.redrawMs(), book.mapDrawn());
                    } else if (book.isOpen()) {
                        book.key(name);
                        bookTookKeys = true;
                    } else if (bookMayOpen()) {
                        const char* page = name == "tab" && !editorAllowed ? ""
                                           : name == "m"                   ? "map"
                                           : name == "i"                   ? "things"
                                           : name == "j"                   ? "journal"
                                                                           : nullptr;
                        if (page != nullptr && book.open(page)) {
                            disarmCharge();
                            bookTookKeys = true;
                        }
                    }
                }
                cursorForState();
            }
            if (input.wasKeyPressed(forge::Key::Escape) && !bookTookKeys) {
                if (!playMode) {
                    window.requestClose();
                } else if (gameState == GameState::Playing) {
                    gameState = GameState::Paused;
                    openMenu(MenuScreen::Main);
                    disarmCharge(); // at the state change itself
                } else if (confirmSlot >= 0) {
                    confirmSlot = -1;
                } else if (menuScreen >= MenuScreen::SetupPicture) {
                    // (the first settings end with their last page)
                } else if (menuScreen >= MenuScreen::Picture) {
                    openMenu(MenuScreen::Options);
                } else if (menuScreen != MenuScreen::Main) {
                    openMenu(MenuScreen::Main);
                } else if (gameState == GameState::Paused) {
                    gameState = GameState::Playing;
                } else {
                    menuSel = 1 << 20; // clamped to the last row (Quit) below
                }
                cursorForState();
            }
            if (editorAllowed && input.wasKeyPressed(forge::Key::Tab) && !bookTookKeys) {
                playMode = !playMode;
                player.holding = false; // no stale grabs across mode switches
                player.chargePress = false;
                player.chargeTime = 0.0f;
                cursorForState(); // editor frees the cursor; play recaptures
            }

            // Gameplay simulation runs only while actually playing. In the
            // editor, the old Pause checkbox still governs; the menu states
            // (Title/Paused/Won) freeze the world behind the overlay.
            const bool simRun = playMode ? (gameState == GameState::Playing && !paused &&
                                            !book.isOpen() && !bookTookKeys)
                                         : !paused;

            const auto now = std::chrono::steady_clock::now();
            // Clamp: a hitch (window drag, breakpoint) must not hand gameplay a
            // multi-second step — timers and springs explode on those.
            const float dtRaw = std::chrono::duration<float>(now - lastTime).count();
            const float dtReal = std::min(pacer.smooth(dtRaw, vsynced), 0.1f);
            const float dt = slow.left > 0.0f ? dtReal * slow.scale : dtReal;
            slow.left = std::max(slow.left - dtReal, 0.0f);
            lastTime = now;

            forge::Camera camera{};
            camera.farPlane = viewDistance; // script-set (outdoor locations, ADR-031)
            bool aimGrabbable = false;      // crosshair affordance: "this will grab"
            if (playMode) {
                // ---- First-person: mouse-look + WASD through the capsule.
                // Mouse-look only while actually playing — a frozen menu must
                // not swing the camera. The look vector is still computed each
                // frame so the frozen scene renders from the right pose.
                if (simRun) {
                    const float sens = settings.mouseSensitivity;
                    const float ySign = settings.invertY ? -1.0f : 1.0f;
                    player.yaw += static_cast<float>(input.mouseDeltaX()) * sens;
                    player.pitch = std::clamp(
                        player.pitch - static_cast<float>(input.mouseDeltaY()) * sens * ySign,
                        -89.0f, 89.0f);
                }
                if (simRun && sight.allowed && input.wasKeyPressed(forge::Key::V) && !cinema.shot) {
                    sight.third = !sight.third;
                    chase.rise(); // (from the eyes back over the shoulder, not a jump)
                    unit.warp(glm::radians(player.yaw));
                }
                if (simRun && sight.lock) { // the look follows, the mouse can still pull at it
                    const glm::vec3 to = *sight.lock - physics.characterPosition() -
                                         glm::vec3(0.0f, 0.65f, 0.0f);
                    const float level = std::sqrt(to.x * to.x + to.z * to.z);
                    if (level > 0.3f) {
                        const float by = 1.0f - std::exp2(-dtReal / 0.07f);
                        const float yaw = glm::degrees(std::atan2(to.x, -to.z));
                        // From behind the shoulder one looks over both, not down on the nearer one.
                        const float slope = glm::degrees(std::atan2(to.y, level));
                        const float pitch = sight.third ? std::clamp(0.35f * slope - 6.0f, -20.0f, 14.0f)
                                                        : std::clamp(slope, -50.0f, 40.0f);
                        player.yaw += std::remainder(yaw - player.yaw, 360.0f) * by;
                        player.pitch += (pitch - player.pitch) * by;
                    }
                }
                const float py = glm::radians(player.yaw);
                const float pp = glm::radians(player.pitch);
                const glm::vec3 look{std::cos(pp) * std::sin(py), std::sin(pp),
                                     -std::cos(pp) * std::cos(py)};
                const glm::vec3 forward{std::sin(py), 0.0f, -std::cos(py)};
                const glm::vec3 right{std::cos(py), 0.0f, std::sin(py)};

                // Movement, jumping and footsteps only advance while playing;
                // a paused/title/won world is frozen behind its menu.
                if (simRun) {
                    glm::vec3 move{0.0f};
                    if (input.isKeyDown(forge::Key::W)) {
                        move += forward;
                    }
                    if (input.isKeyDown(forge::Key::S)) {
                        move -= forward;
                    }
                    if (input.isKeyDown(forge::Key::D)) {
                        move += right;
                    }
                    if (input.isKeyDown(forge::Key::A)) {
                        move -= right;
                    }
                    bool sprint = input.isKeyDown(forge::Key::LeftShift);
                    bool jumpHeld = input.isKeyDown(forge::Key::Space);
                    bool jumpPressed = input.wasKeyPressed(forge::Key::Space);
                    if (scripted.active) {
                        move = scripted.direction;
                        sprint = scripted.sprint;
                        jumpHeld = scripted.jumpHeld;
                        jumpPressed = jumpHeld && !scripted.jumpWasHeld;
                        scripted.active = false;
                        scripted.jumpWasHeld = jumpHeld;
                    } else {
                        scripted.jumpWasHeld = false;
                    }
                    if (move != glm::vec3(0.0f)) {
                        move = glm::normalize(move);
                    }
                    const float speed = sprint ? 7.0f : 4.5f;
                    // Jump buffering: a press up to 0.12 s early still fires on
                    // touchdown; coyote time (in PhysicsWorld) covers late ones.
                    if (jumpPressed) {
                        player.jumpBuffer = 0.12f;
                    } else {
                        player.jumpBuffer = std::max(player.jumpBuffer - dt, 0.0f);
                    }
                    const auto moveStart = PerfClock::now();
                    // Seen from outside the body needs a moment to get going and to stop; an
                    // action (forge.body.*) slows the walk and moves us by its own way.
                    sight.wadeLeft = std::max(sight.wadeLeft - dt, 0.0f);
                    sight.wade = sight.wadeLeft > 0.0f ? sight.wade
                                                       : std::min(sight.wade + 2.0f * dt, 1.0f);
                    glm::vec3 stride = move * (speed * sight.walk * sight.wade);
                    if (sight.third) {
                        const glm::vec3 missing = stride * unit.walk() - sight.pace;
                        const float far = glm::length(missing);
                        // (quick enough that a jump carries as far as it does through the eyes)
                        const float grip = !physics.characterGrounded() ? 30.0f
                                           : glm::dot(missing, sight.pace) < 0.0f ? 46.0f
                                                                                 : 40.0f;
                        sight.pace += far > grip * dt ? missing * (grip * dt / far) : missing;
                        stride = sight.pace;
                    } else if (unit.acting()) {
                        stride *= unit.walk();
                    } else {
                        sight.pace = stride;
                    }
                    if (sight.third || unit.acting()) {
                        physics.pushCharacter(unit.push());
                    }
                    const bool canJump = !unit.acting() || unit.walk() > 0.5f;
                    const bool jumpedNow = physics.moveCharacter(
                        stride, canJump && player.jumpBuffer > 0.0f, dt, jumpHeld);
                    physicsMsFrame += msSince(moveStart);
                    if (jumpedNow) {
                        player.jumpBuffer = 0.0f;
                        player.landDipSpeed += 0.8f; // push off
                        audio.play("assets/sounds/jump.wav");
                    }

                    // Landing + footsteps ride the grounded state's edges. The
                    // landing answers in proportion to the fall: louder thud,
                    // deeper camera dip.
                    const bool grounded = physics.characterGrounded();
                    sight.landing = 0.0f;
                    if (grounded && !player.wasGrounded) {
                        sight.landing = player.fallSpeed;
                        if (player.fallSpeed > 5.0f) {
                            chase.kick({0.0f, -0.13f * std::min(player.fallSpeed, 16.0f), 0.0f});
                        }
                        const float hit = std::clamp(player.fallSpeed / 13.0f, 0.0f, 1.0f);
                        if (hit > 0.12f) {
                            audio.play("assets/sounds/land.wav", 0.45f + 0.55f * hit,
                                       1.1f - 0.25f * hit);
                            player.landDipSpeed += 4.2f * hit;
                        }
                    }
                    if (!grounded) {
                        player.fallSpeed = std::max(-physics.characterVelocity().y, 0.0f);
                    } else {
                        player.fallSpeed = 0.0f;
                    }
                    player.wasGrounded = grounded;
                    const bool stepping = grounded && move != glm::vec3(0.0f);
                    if (sight.third) { // in step with the feet one sees
                        if (unit.stepsTaken() > 0 && grounded) {
                            const float jitter =
                                0.94f + 0.12f * std::fmod(shakeClock * 7.31f, 1.0f);
                            audio.play("assets/sounds/step.wav", sprint ? 0.9f : 0.65f, jitter);
                        }
                    } else if (stepping) {
                        player.stepTimer -= dt * (speed > 5.0f ? 1.5f : 1.0f);
                        if (player.stepTimer <= 0.0f) {
                            // +-6% pitch per step: no machine-gun footsteps.
                            const float jitter =
                                0.94f + 0.12f * std::fmod(player.bobPhase * 0.37f + 0.5f, 1.0f);
                            audio.play("assets/sounds/step.wav", 0.8f, jitter);
                            player.stepTimer = 0.38f;
                        }
                        player.bobPhase += dt * (speed > 5.0f ? 12.5f : 8.3f);
                    } else {
                        player.stepTimer = 0.12f; // first step lands quickly
                    }
                    const float blend = std::min(dt * 9.0f, 1.0f);
                    player.bobAmp += ((stepping ? 1.0f : 0.0f) - player.bobAmp) * blend;
                    // The dip bends over ~0.05 s and straightens over ~0.3 s.
                    for (float left = dt; left > 0.0f; left -= 1.0f / 240.0f) {
                        const float h = std::min(left, 1.0f / 240.0f);
                        player.landDipSpeed -=
                            (220.0f * player.landDip + 24.0f * player.landDipSpeed) * h;
                        player.landDip += player.landDipSpeed * h;
                    }
                    const float drift =
                        grounded
                            ? 0.0f
                            : std::clamp(-0.006f * physics.characterVelocity().y, -0.045f, 0.06f);
                    player.armLag += (drift - player.armLag) * std::min(dt * 12.0f, 1.0f);
                    cameraShake *= std::exp(-dt * 7.0f);
                    shakeClock += dt;

                    { // (seen from outside, or looking down at oneself)
                        if (auto* a = scene.alive(unitEntity) ? scene.tryGet<AnimatorC>(unitEntity)
                                                              : nullptr) {
                            sandbox::BodyInput in;
                            in.dt = dt;
                            in.feet = physics.characterPosition() - glm::vec3(0.0f, 0.9f, 0.0f);
                            in.velocity = physics.characterVelocity() - physics.characterCarry();
                            if (unit.acting()) { // its own way is no walk
                                in.velocity -= unit.push();
                            }
                            in.grounded = grounded;
                            in.jumped = jumpedNow;
                            in.landing = sight.landing;
                            in.lookYaw = py;
                            in.lookPitch = pp;
                            in.fights = sight.fights;
                            // (in a fight one who stands still looks where the trouble is)
                            in.faces = !sight.third || sight.aims || sight.faces ||
                                       sight.lock.has_value() || player.holding ||
                                       (sight.fights && move == glm::vec3(0.0f));
                            in.carries = player.holding;
                            if (player.holding) {
                                in.carried = glm::vec3(physics.renderTransform(player.held)[3]);
                            }
                            unit.update(in, a->animator);
                            auto& ut = scene.get<TransformC>(unitEntity);
                            ut.position = in.feet;
                            ut.eulerDeg = {0.0f, unit.modelYawDeg(), 0.0f};
                            // Through the eyes: the head is where the camera is, so the body stands
                            // a little behind it; the right arm is the glove one holds up.
                            for (const char* part : kOwnUnseen) {
                                a->animator.stow(a->animator.node(part), !sight.third);
                            }
                            if (!sight.third) {
                                // (further back the steeper one looks: else the chest hides the legs)
                                const float down = std::clamp(-pp / 1.3f, 0.0f, 1.0f);
                                ut.position -= glm::vec3(std::sin(py), 0.0f, -std::cos(py)) *
                                               (0.14f + 0.25f * down * std::sqrt(down));
                                ut.position.y -= player.landDip;
                            }
                        }
                    }
                }

                // Head bob + landing dip + shake: the camera has a body now.
                // Carrying damps the bob (a steady load reads as weight).
                const float bobScale = player.bobAmp * (player.holding ? 0.55f : 1.0f);
                glm::vec3 eye =
                    physics.characterPosition() + glm::vec3(0.0f, 0.65f - player.landDip, 0.0f);
                eye.y += std::sin(player.bobPhase * 2.0f) * 0.022f * bobScale;
                eye += right * (std::cos(player.bobPhase) * 0.012f * bobScale);
                if (cameraShake > 0.002f) {
                    eye += right * (std::sin(shakeClock * 71.0f) * 0.02f * cameraShake);
                    eye.y += std::sin(shakeClock * 93.0f + 1.3f) * 0.02f * cameraShake;
                }
                camera.position = eye;
                camera.target = eye + look;
                camera.fovYDegrees = 60.0f + 5.0f * sprintLean; // sprint opens the lens
                audio.setListener(eye, right);
                // Where grabbing, throwing and pointing start: the eye, or in third person the
                // point on the crosshair's ray that is as far off as the body.
                glm::vec3 aimFrom = eye;
                if (sight.third) {
                    // A scene that has just ended in one's own eyes: from there, too.
                    if (sight.sceneBefore && !cinema.shot &&
                        glm::length(cinema.eye - eye) < 1.4f) {
                        chase.rise();
                    }
                    if (simRun) {
                        chase.update({.dt = dtReal,
                                      .head = physics.characterPosition() + glm::vec3(0, 0.62f, 0),
                                      .look = look,
                                      .velocity =
                                          physics.characterVelocity() - physics.characterCarry(),
                                      .ride = physics.characterCarry(),
                                      .sprint = sprintLean,
                                      .aims = sight.aims || player.holding,
                                      .fights = sight.fights},
                                     chaseView);
                    }
                    camera.position = chaseView.position;
                    camera.target = chaseView.position + look;
                    camera.fovYDegrees = chaseView.fovYDegrees;
                    if (cameraShake > 0.002f) {
                        camera.position += right * (std::sin(shakeClock * 71.0f) * 0.02f * cameraShake);
                        camera.position.y += std::sin(shakeClock * 93.0f + 1.3f) * 0.02f * cameraShake;
                    }
                    aimFrom = camera.position + look * chase.boom();
                }
                if (auto* um = scene.alive(unitEntity) ? scene.tryGet<MeshRendererC>(unitEntity)
                                                       : nullptr) {
                    um->hidden = sight.hideBody || (sight.third ? chase.boom() < 0.62f : cinema.shot);
                }
                sight.sceneBefore = cinema.shot;
                if (cinema.shot) {
                    camera.position = cinema.eye;
                    camera.target = cinema.target;
                    camera.fovYDegrees = cinema.fov;
                }
                camEye = aimFrom; // script-visible aim ray (forge.player.look)
                camLook = look;

                // QoL (week 7): light up the crosshair when the glove WOULD
                // grab — same raycast + dynamic-body test the click uses.
                aimEntity = forge::ecs::kNullEntity;
                // What the glove would take: whatever the crosshair is on, within its reach. If it
                // is on nothing, the thing nearest to it: a little beside it through the eyes, more
                // from behind, where the body stands in the way and one does not aim that finely.
                const auto wouldGrab = [&]() -> forge::ecs::Entity {
                    constexpr float kReach = 3.5f;
                    const auto loose = [&](forge::BodyId id) {
                        const auto it = bodyToEntity.find(id.value);
                        const auto* bc =
                            it != bodyToEntity.end() ? scene.tryGet<BodyC>(it->second) : nullptr;
                        return bc != nullptr && bc->dynamic ? it->second : forge::ecs::kNullEntity;
                    };
                    if (const auto hit = physics.raycast(aimFrom, look, kReach)) {
                        if (const auto e = loose(hit->body); e != forge::ecs::kNullEntity) {
                            return e;
                        }
                    }
                    const glm::vec3 chest = physics.characterPosition() + glm::vec3(0, 0.3f, 0);
                    const glm::vec3 from = sight.third ? camera.position : eye;
                    const glm::vec3 ahead = glm::normalize(glm::vec3(look.x, 0.0f, look.z) + 1e-5f);
                    forge::ecs::Entity best = forge::ecs::kNullEntity;
                    float least = sight.third ? 0.30f : 0.115f; // radians beside the crosshair
                    for (const forge::BodyId id :
                         physics.overlapBox(chest, glm::vec3(kReach, 1.9f, kReach))) {
                        const auto e = loose(id);
                        if (e == forge::ecs::kNullEntity) {
                            continue;
                        }
                        const glm::vec3 at = glm::vec3(physics.bodyTransform(id)[3]);
                        const glm::vec3 way = at - chest;
                        const float far = glm::length(way);
                        const glm::vec3 seen = at - from;
                        const float dist = glm::length(seen);
                        if (far > kReach || dist < 0.05f) {
                            continue;
                        }
                        float off = std::acos(std::clamp(glm::dot(seen / dist, look), -1.0f, 1.0f));
                        // Right before one's feet it counts wherever the camera happens to look.
                        const glm::vec3 flat{way.x, 0.0f, way.z};
                        if (sight.third && far < 1.9f && glm::length(flat) > 0.05f &&
                            glm::dot(glm::normalize(flat), ahead) > 0.70f) {
                            off = std::min(off, 0.22f + 0.04f * far);
                        }
                        if (off >= least) {
                            continue;
                        }
                        const auto wall = physics.raycast(chest, way / far, far);
                        if (wall && wall->body.value != id.value &&
                            loose(wall->body) == forge::ecs::kNullEntity) {
                            continue; // not through walls
                        }
                        least = off;
                        best = e;
                    }
                    return best;
                };
                if (simRun && !player.holding) {
                    aimEntity = wouldGrab(); // glows in the draw list
                    aimGrabbable = aimEntity != forge::ecs::kNullEntity;
                }

                // ---- Gravity glove: grab / carry / charge / launch / drop.
                // Week 12: the throw moved from press-edge to RELEASE-edge so
                // a held LMB charges. A press while holding arms the charge;
                // the release that ends the GRAB press must never throw.
                if (simRun && !cinema.shot && input.wasMousePressed(forge::MouseButton::Left)) {
                    if (player.holding) { // charge-press: throw arms on release
                        player.chargePress = true;
                        player.chargeTime = 0.0f;
                    } else if (scene.alive(aimEntity) && scene.tryGet<BodyC>(aimEntity) != nullptr) {
                        player.held = scene.get<BodyC>(aimEntity).id;
                        player.holding = true;
                        audio.play("assets/sounds/grab.wav");
                        gloveClip = &gloveGrabClip; // wrist catch on the pull
                        gloveClipTime = 0.0f;
                        FORGE_INFO("glove: grabbed {}", scene.get<Name>(aimEntity).value);
                    } else if (const auto hit = physics.raycast(aimFrom, look, 3.5f)) {
                        const auto it = bodyToEntity.find(hit->body.value);
                        FORGE_INFO("glove: {} is not for grabbing",
                                   it != bodyToEntity.end() && scene.tryGet<Name>(it->second) != nullptr
                                       ? scene.get<Name>(it->second).value
                                       : std::string("this"));
                    } else {
                        FORGE_INFO(
                            "glove: miss (eye {:.1f},{:.1f},{:.1f} look {:.2f},{:.2f},{:.2f})",
                            eye.x, eye.y, eye.z, look.x, look.y, look.z);
                    }
                }
                if (simRun && player.holding && player.chargePress) {
                    player.chargeTime += dt; // Lua maps this to throwSpeed
                }
                if (simRun && player.holding && player.chargePress &&
                    input.wasMouseReleased(forge::MouseButton::Left)) {
                    // Launch at the script-tuned speed. Recoil, sound and the
                    // clip amplitude all scale with how hard the shot was.
                    // The throw is a velocity ASSIGNMENT (mass-independent by
                    // construction), so mass is read back in via size: bigger
                    // held things leave the glove slower. The heavy cube
                    // (scale 1.2) launches at ~0.55x — a full charge barely
                    // clears R13's pit; a tap flops at its feet.
                    const float charge01 = (player.throwSpeed - 11.0f) / 14.0f;
                    float massFactor = 1.0f;
                    if (const auto itH = bodyToEntity.find(player.held.value);
                        itH != bodyToEntity.end()) {
                        const float sx = scene.get<TransformC>(itH->second).scale.x;
                        massFactor = std::clamp(0.5f / std::max(sx, 0.01f), 0.55f, 1.0f);
                    }
                    glm::vec3 way = look;
                    if (sight.third) { // to what the crosshair is on, from where the thing is
                        const auto on = physics.raycast(aimFrom, look, 60.0f, true);
                        const glm::vec3 at = aimFrom + look * (on ? on->distance : 60.0f);
                        way = glm::normalize(
                            at - glm::vec3(physics.bodyTransform(player.held)[3]));
                    }
                    physics.setLinearVelocity(player.held, way * (player.throwSpeed * massFactor));
                    lastThrow = {player.held.value, charge01, ++lastThrow.count};
                    player.holding = false;
                    player.chargePress = false;
                    player.chargeTime = 0.0f;
                    player.throwSpeed = 11.0f; // failsafe: next tap is legacy
                    audio.play("assets/sounds/throw.wav", 0.7f + 0.5f * charge01);
                    sparks.burst(sight.third ? glm::vec3(physics.bodyTransform(player.held)[3]) : eye + look * 1.2f, 12 + static_cast<int>(20.0f * charge01));
                    gloveClip = &gloveThrowClip; // viewmodel punches with it
                    gloveClipTime = 0.0f;
                    gloveClipAmp = 0.5f + 1.1f * charge01; // tap nudges, full charge kicks
                }
                if (simRun && player.holding && input.wasMousePressed(forge::MouseButton::Right)) {
                    physics.setLinearVelocity(player.held, {0.0f, 0.0f, 0.0f}); // gentle drop
                    player.holding = false;
                    player.chargePress = false; // an armed charge dies with the drop
                    player.chargeTime = 0.0f;
                    player.throwSpeed = 11.0f;
                    audio.play("assets/sounds/grab.wav"); // same blip, release direction
                }
                if (simRun && player.holding) {
                    // Velocity spring: mass-independent, fights gravity for
                    // free, and held objects PUSH against obstacles instead
                    // of teleporting through them — that is the whole trick.
                    const glm::vec3 target =
                        sight.third ? physics.characterPosition() + glm::vec3(0.0f, 0.62f, 0.0f) +
                                         right * 0.30f + look * 1.45f // (clears the same rails)
                                   : eye + look * 1.9f;
                    const glm::vec3 at = glm::vec3(physics.bodyTransform(player.held)[3]);
                    glm::vec3 springVel = (target - at) * 12.0f;
                    const float springLen = glm::length(springVel);
                    if (springLen > 14.0f) {
                        springVel *= 14.0f / springLen;
                    }
                    // Bugfix (prop-surfing): a held crate under your own feet
                    // lifted you with it — infinite flight over every wall.
                    // Standing on what you carry makes the glove let go.
                    const glm::vec3 feet = physics.characterPosition() - glm::vec3(0, 0.9f, 0);
                    const glm::vec3 d = at - feet;
                    const bool underFeet =
                        d.y < 0.1f && d.y > -1.0f && d.x * d.x + d.z * d.z < 0.55f * 0.55f;
                    // Bugfix (wedged carry): a crate stuck behind geometry far
                    // from the glove used to strain forever; it drops instead.
                    player.stuckTime =
                        glm::length(target - at) > 2.6f ? player.stuckTime + dt : 0.0f;
                    if (underFeet || player.stuckTime > 0.6f) {
                        physics.setLinearVelocity(player.held, {0.0f, 0.0f, 0.0f});
                        player.holding = false;
                        player.chargePress = false;
                        player.chargeTime = 0.0f;
                        player.throwSpeed = 11.0f;
                        player.stuckTime = 0.0f;
                        audio.play("assets/sounds/grab.wav", 0.7f, 0.8f);
                    } else {
                        physics.setLinearVelocity(player.held, springVel);
                    }
                } else {
                    player.stuckTime = 0.0f;
                }

                // ---- UNIT-7's glove rides the camera (week 11). Offsets are
                // camera-space (right/up/look); the throw/grab clips add their
                // sampled position + euler curves on top of the base pose.
                {
                    const glm::vec3 upv = glm::normalize(glm::cross(right, look));
                    const bool walking =
                        simRun && physics.characterGrounded() &&
                        (input.isKeyDown(forge::Key::W) || input.isKeyDown(forge::Key::A) ||
                         input.isKeyDown(forge::Key::S) || input.isKeyDown(forge::Key::D));
                    if (simRun) {
                        // Sway keeps a faint pulse at rest — a robot idles too.
                        gloveSwayTime += dt * (walking ? 1.0f : 0.35f);
                        gloveClipTime += dt;
                    }
                    const float swayAmp = walking ? 1.0f : 0.35f;
                    glm::vec3 off = player.holding
                                        ? glm::vec3(0.24f, -0.2f, 0.68f) // reach toward the load
                                        : glm::vec3(0.28f, -0.26f, 0.62f);
                    off.x += std::cos(gloveSwayTime * 3.6f) * 0.008f * swayAmp;
                    off.y += std::sin(gloveSwayTime * 7.2f) * 0.010f * swayAmp;
                    // Sprint lean (week 12 juice): the glove drops and rolls
                    // while sprinting — the whole launch pass reads heavier.
                    const bool sprinting = walking && input.isKeyDown(forge::Key::LeftShift);
                    sprintLean +=
                        ((sprinting ? 1.0f : 0.0f) - sprintLean) * std::min(dt * 8.0f, 1.0f);
                    off.y -= 0.05f * sprintLean;
                    off.y += player.armLag - 0.45f * player.landDip;
                    // Charge pose (week 12): wrist coils back with the charge;
                    // at full power the glove trembles — the kinesthetic tell
                    // that pairs with the audio plateau + click.
                    const float charge01 = (player.throwSpeed - 11.0f) / 14.0f;
                    off.z -= 0.08f * charge01;
                    off.y += 0.02f * charge01;
                    if (charge01 > 0.99f) {
                        off.x += std::sin(gloveSwayTime * 90.0f) * 0.002f;
                        off.y += std::cos(gloveSwayTime * 73.0f) * 0.002f;
                    }
                    // Guarding or holding back a blow (seen through the eyes): the glove comes up
                    // before the face, or back to the shoulder.
                    gloveUp += ((sight.faces && !sight.aims ? 1.0f : 0.0f) - gloveUp) *
                               std::min(dt * 14.0f, 1.0f);
                    gloveBack += ((sight.aims ? 1.0f : 0.0f) - gloveBack) * std::min(dt * 9.0f, 1.0f);
                    off += glm::vec3(-0.17f, 0.13f, -0.06f) * gloveUp +
                           glm::vec3(0.05f, 0.05f, -0.16f) * gloveBack;
                    glm::vec3 clipEuler{38.0f * gloveUp + 14.0f * gloveBack, 22.0f * gloveUp, 0.0f};
                    if (gloveClip != nullptr) {
                        off += gloveClip->samplePosition(gloveClipTime, false) * gloveClipAmp;
                        clipEuler += gloveClip->sampleEuler(gloveClipTime, false) * gloveClipAmp;
                        if (gloveClipTime >= gloveClip->duration()) {
                            gloveClip = nullptr; // clips end at zero == idle pose
                            gloveClipAmp = 1.0f;
                        }
                    }
                    auto& gt = scene.get<TransformC>(gloveEntity);
                    gt.position = eye + right * off.x + upv * off.y + look * off.z;
                    cinema.on = cinema.shot;
                    if (cinema.shot || sight.third) { // nobody holds this camera
                        gt.position = glm::vec3(0.0f, -1000.0f, 0.0f);
                        cinema.shot = false;
                    }
                    // Resting pose leans a few degrees in and down — a hand at
                    // ease, not a rifle sight. Clip curves add on top; charge
                    // cocks the wrist up, sprint rolls the forearm in.
                    gt.eulerDeg =
                        glm::vec3(player.pitch - 4.0f + 9.0f * charge01 + 70.0f * player.armLag,
                                  -player.yaw - 10.0f, 8.0f * sprintLean) +
                        clipEuler;
                }
            } else {
                // ---- Editor orbit camera (unchanged from P7).
                if (!(ui && ui->wantCaptureMouse())) {
                    if (input.isMouseDown(forge::MouseButton::Right)) {
                        camYaw += static_cast<float>(input.mouseDeltaX()) * 0.4f;
                        camPitch =
                            std::clamp(camPitch + static_cast<float>(input.mouseDeltaY()) * 0.4f,
                                       -85.0f, 85.0f);
                    }
                    camDist = std::clamp(
                        camDist * std::pow(0.92f, static_cast<float>(input.scrollDeltaY())), 2.0f,
                        30.0f);
                }
                const float yawR = glm::radians(camYaw);
                const float pitchR = glm::radians(camPitch);
                camera.position =
                    camTarget + camDist * glm::vec3(std::sin(yawR) * std::cos(pitchR),
                                                    std::sin(pitchR),
                                                    std::cos(yawR) * std::cos(pitchR));
                camera.target = camTarget;
            }

            if (ui) {
                // ImGui keeps its hands off a captured cursor (no hover, no
                // cursor-shape changes), and ignores the click that refocused
                // the window; menus get the mouse back.
                clickGuard = std::max(clickGuard - dt, 0.0f);
                ImGuiIO& uiIo = ImGui::GetIO();
                constexpr ImGuiConfigFlags kNoMouse =
                    ImGuiConfigFlags_NoMouse | ImGuiConfigFlags_NoMouseCursorChange;
                if (window.isCursorCaptured() || clickGuard > 0.0f) {
                    uiIo.ConfigFlags |= kNoMouse;
                } else {
                    uiIo.ConfigFlags &= ~kNoMouse;
                }
                // ADR-036: HUD + menus are laid out for a 720-px-tall screen
                // and scaled to the framebuffer (1080p = 1.5x, crisp text).
                ui->setScale(std::max(static_cast<float>(window.height()) / 720.0f, 1.0f));
                ui->beginFrame();
                ImGuizmo::BeginFrame();

                if (playMode && gameState == GameState::Playing && !book.isOpen()) {
                    // Minimal HUD: crosshair (filled while holding) + hints.
                    // Only the live game shows it; the menus own the screen.
                    const ImGuiIO& io = ImGui::GetIO();
                    ImDrawList* draw = ImGui::GetForegroundDrawList();
                    const ImVec2 center{io.DisplaySize.x * 0.5f, io.DisplaySize.y * 0.5f};
                    // A cutscene shows its bars and its subtitles; the rest is clipped away.
                    const bool bare = cinema.bars > 0.02f || cinema.on;
                    const float barTall = io.DisplaySize.y * 0.105f * cinema.bars;
                    const auto clipAway = [&]() {
                        draw->PushClipRect({-2.0f, -2.0f}, {-1.0f, -1.0f}, false);
                    };
                    if (bare) {
                        clipAway();
                    }
                    if (reticleMode == "command" && reticleValue > 0.01f) {
                        // SPARK-blue flash: an F command was acknowledged.
                        const auto a = static_cast<int>(230.0f * reticleValue);
                        gameUi.crosshair(draw, center, 8.0f, IM_COL32(90, 170, 255, a), 3.0f);
                    }
                    if (player.holding) {
                        draw->AddCircleFilled(center, 5.0f, IM_COL32(255, 220, 120, 230));
                        if (reticleMode == "default" && reticleValue > 0.01f) {
                            // Charge bloom: the ring grows with the charge and
                            // flares white at full power (the visual click).
                            const bool full = reticleValue >= 0.999f;
                            draw->AddCircle(center, 7.0f + 9.0f * reticleValue,
                                            full ? IM_COL32(255, 255, 255, 255)
                                                 : IM_COL32(255, 200, 90, 220),
                                            0, full ? 3.0f : 2.0f);
                        }
                    } else if (aimGrabbable) { // amber ring: the glove will grab
                        gameUi.crosshair(draw, center, 6.0f, IM_COL32(255, 220, 120, 240), 2.5f);
                    } else {
                        gameUi.crosshair(draw, center, 4.0f, IM_COL32(255, 255, 255, 215), 1.4f);
                    }
                    if (std::max(hull.alpha, hull.bar) > 0.01f && !bare) {
                        hull.shown += (hull.share - hull.shown) * std::min(dtReal * 3.0f, 1.0f);
                        gameUi.vitals(draw, io.DisplaySize, hull.share,
                                      std::max(hull.shown, hull.share), hull.bar, hull.mendable,
                                      hull.mending, shakeClock);
                        gameUi.hullArc(draw, center, hull.share, std::max(hull.shown, hull.share),
                                       hull.alpha);
                    } else {
                        hull.shown = hull.share;
                    }
                    if (hull.tag && !bare) {
                        const glm::vec3 to = *hull.tag - camera.position;
                        const glm::vec3 f = glm::normalize(camera.target - camera.position);
                        const float depth = glm::dot(to, f);
                        if (depth > 0.2f) {
                            const glm::vec3 r = glm::normalize(glm::cross(f, glm::vec3(0, 1, 0)));
                            const glm::vec3 u = glm::cross(r, f);
                            const float k = 0.5f * io.DisplaySize.y /
                                            (std::tan(glm::radians(camera.fovYDegrees) * 0.5f) * depth);
                            gameUi.lockMark(draw, {center.x + glm::dot(to, r) * k,
                                                   center.y - glm::dot(to, u) * k});
                        }
                    }
                    const bool compass = compassLand && settings.compass;
                    if (compass) {
                        std::vector<sandbox::GameUi::CompassMark> marks;
                        const glm::vec3 here = physics.characterPosition();
                        for (const auto& k : compassMarks) {
                            const float east = k.x - here.x;
                            const float north = here.z - k.z;
                            marks.push_back({k.kind, glm::degrees(std::atan2(east, north))});
                        }
                        gameUi.compass(draw, center.x, 14.0f, player.yaw, marks);
                    }
                    // Per-room objective hint (scene.lua sets it), top-centred
                    // (under the compass where there is one).
                    float hintEnd = 48.0f;
                    if (!hudHint.empty()) {
                        hintEnd = gameUi.hint(draw, center.x, compass ? 62.0f : 30.0f,
                                              io.DisplaySize.x * 0.5f, hudHint);
                    }
                    // ---- ADR-031 HUD: fade (behind every HUD element), interact
                    // prompt under the crosshair, mission panel top-right, one
                    // subtitle line bottom-centre.
                    if (fadeAlpha > 0.001f) {
                        ImGui::GetBackgroundDrawList()->AddRectFilled(
                            {0.0f, 0.0f}, io.DisplaySize,
                            IM_COL32(0, 0, 0, static_cast<int>(255.0f * fadeAlpha)));
                    }
                    if (!hudPrompt.empty()) {
                        gameUi.prompt(draw, {center.x, center.y + 44.0f}, hudPrompt, usingPad);
                    }
                    gameUi.missionPanel(draw, io.DisplaySize.x - 16.0f, 16.0f, missionTitle,
                                        missionLines);
                    if (titleMelt > 0.0f) {
                        gameUi.titleShade(io.DisplaySize, titleMelt * titleMelt);
                        titleMelt -= dtReal / 0.45f;
                    }
                    if (bare) {
                        draw->PopClipRect();
                        const ImVec2 all = io.DisplaySize;
                        draw->AddRectFilled({0.0f, 0.0f}, {all.x, barTall}, IM_COL32(0, 0, 0, 255));
                        draw->AddRectFilled({0.0f, all.y - barTall}, all, IM_COL32(0, 0, 0, 255));
                        if (cinema.boot) {
                            sandbox::drawBootScreen(draw, all, gameUi, *cinema.boot);
                        }
                        gameUi.console(draw, all, cinema.console);
                        if (cinema.offersSkip) {
                            gameUi.legend(
                                draw,
                                {all.x - 104.0f, all.y - std::max(0.5f * barTall, 26.0f) - 8.0f},
                                {{"SPACE", "skip"}});
                        }
                    }
                    if (sayLine.left > 0.0f) {
                        if (!sayLine.voiced || settings.subtitles) {
                            const float size = settings.subtitleSize == "small"   ? 15.0f
                                               : settings.subtitleSize == "large" ? 25.0f
                                                                                  : 19.0f;
                            gameUi.subtitle(draw, io.DisplaySize, sayLine.speaker, sayLine.text,
                                            std::clamp(sayLine.left / 0.3f, 0.0f, 1.0f), size,
                                            0.55f * barTall);
                        }
                        sayLine.left -= simRun ? dt : 0.0f;
                    }
                    if (bare) {
                        clipAway();
                    }
                    if (cinema.lids < 0.999f) { // eyelids: a lens-shaped opening, soft at its edge
                        const ImVec2 all = io.DisplaySize;
                        ImDrawList* lids = ImGui::GetBackgroundDrawList();
                        // Smoothed edges would leave a hairline between the columns.
                        const ImDrawListFlags before = lids->Flags;
                        lids->Flags &= ~ImDrawListFlags_AntiAliasedFill;
                        constexpr int kColumns = 48;
                        for (int layer = 0; layer < 6; ++layer) {
                            const float soft = static_cast<float>(layer) * 0.018f * all.y;
                            const auto gap = [&](int i) {
                                const float u =
                                    2.0f * static_cast<float>(i) / static_cast<float>(kColumns) -
                                    1.0f;
                                return cinema.lids * all.y * 0.80f * (1.0f - 0.42f * u * u) - soft;
                            };
                            const ImU32 ink = IM_COL32(0, 0, 0, layer == 5 ? 255 : 70);
                            for (int i = 0; i < kColumns; ++i) {
                                const float x0 =
                                    all.x * static_cast<float>(i) / static_cast<float>(kColumns);
                                const float x1 = all.x * static_cast<float>(i + 1) /
                                                 static_cast<float>(kColumns);
                                const float a = std::max(gap(i), 0.0f);
                                const float b = std::max(gap(i + 1), 0.0f);
                                const float mid = 0.5f * all.y;
                                lids->AddQuadFilled({x0, 0.0f}, {x1, 0.0f}, {x1, mid - b},
                                                    {x0, mid - a}, ink);
                                lids->AddQuadFilled({x0, mid + a}, {x1, mid + b}, {x1, all.y},
                                                    {x0, all.y}, ink);
                            }
                        }
                        lids->Flags = before;
                    }
                    // A control is shown when it is first needed (forge.hud.teach), not always.
                    if (lesson.shown != lesson.wanted) {
                        lesson.alpha -= dt * 5.0f;
                        if (lesson.alpha <= 0.0f) {
                            lesson.alpha = 0.0f;
                            lesson.shown = lesson.wanted;
                        }
                    } else {
                        lesson.alpha = std::min(lesson.alpha + dt * 4.0f, 1.0f);
                    }
                    gameUi.lesson(draw, {center.x, io.DisplaySize.y - 58.0f}, lesson.shown,
                                  lesson.alpha, usingPad);
                    // Stat lines (script-owned: timer, data cores), top-left.
                    float statY = 14.0f;
                    for (const auto& [key, value] : stats) {
                        statY += gameUi.stat(draw, {16.0f, statY}, key, value);
                    }
                    // Toasts: transient, centred under the hint, fade out.
                    float toastY = hintEnd + 22.0f;
                    for (auto& toast : toasts) {
                        const float alpha = std::clamp(toast.left / 0.4f, 0.0f, 1.0f);
                        toastY += gameUi.toast(draw, center.x, toastY, toast.text, alpha);
                        toast.left -= simRun ? dt : 0.0f;
                    }
                    std::erase_if(toasts, [](const Toast& t) { return t.left <= 0.0f; });
                    if (bare) {
                        draw->PopClipRect();
                    }
                }

                if (book.isOpen()) {
                    const ImGuiIO& io = ImGui::GetIO();
                    ImDrawList* draw = ImGui::GetForegroundDrawList();
                    book.draw(draw, io.DisplaySize, dt);
                    // What the script says about an action shows over the book.
                    float toastY = 60.0f; // under the tabs, clear of the panels
                    for (auto& toast : toasts) {
                        const float alpha = std::clamp(toast.left / 0.4f, 0.0f, 1.0f);
                        toastY += gameUi.toast(draw, io.DisplaySize.x * 0.5f, toastY, toast.text,
                                               alpha);
                        toast.left -= dt;
                    }
                    std::erase_if(toasts, [](const Toast& t) { return t.left <= 0.0f; });
                }

                // ---- F3 frame-time overlay (ADR-036), HUD style, bottom-left
                // above the controls legend: last half-second's averages.
                if (settings.showFps && perfShown.frames > 0) {
                    const ImGuiIO& io = ImGui::GetIO();
                    ImDrawList* draw = ImGui::GetForegroundDrawList();
                    const PerfWindow& w = perfShown;
                    const float n = static_cast<float>(w.frames);
                    const float avg = w.frameMs / n;
                    const forge::Renderer::FrameStats* rs =
                        renderer ? &renderer->frameStats() : nullptr;
                    char lines[4][160];
                    std::snprintf(lines[0], sizeof(lines[0]), "%.0f fps   %.1f ms  (max %.1f)   %s",
                                  1000.0f / std::max(avg, 0.01f), avg, w.maxMs,
                                  renderer ? renderer->presentModeName() : "-");
                    std::snprintf(lines[1], sizeof(lines[1]),
                                  "cpu  script %.1f  physics %.1f  draw build %.1f  render %.1f",
                                  w.scriptMs / n, w.physicsMs / n, w.buildMs / n, w.renderMs / n);
                    std::snprintf(lines[2], sizeof(lines[2]),
                                  "gpu %.1f  wait %.1f   items %u/%u in %u draws  shadow %u in %u",
                                  w.gpuMs / n, w.waitMs / n, rs ? rs->drawn : 0u,
                                  rs ? rs->items : 0u, rs ? rs->sceneBatches : 0u,
                                  rs ? rs->shadowDraws : 0u, rs ? rs->shadowBatches : 0u);
                    const auto zone = [&](forge::GpuZone z) {
                        return static_cast<double>(w.zoneMs[z] / n);
                    };
                    std::snprintf(
                        lines[3], sizeof(lines[3]),
                        "gpu  sh %.2f  la %.2f  pre %.2f  ao %.2f  sc %.2f  gl %.2f  aa %.2f  "
                        "bl %.2f  co %.2f",
                        zone(forge::kZoneShadow), zone(forge::kZoneLamps),
                        zone(forge::kZonePrepass), zone(forge::kZoneAo), zone(forge::kZoneScene),
                        zone(forge::kZoneBlended), zone(forge::kZoneAntiAliasing),
                        zone(forge::kZoneBloom), zone(forge::kZoneComposite));
                    float width = 0.0f;
                    for (const char* l : lines) {
                        width = std::max(width, ImGui::CalcTextSize(l).x);
                    }
                    const float lineH = ImGui::GetTextLineHeight() + 3.0f;
                    const ImVec2 a{12.0f, io.DisplaySize.y - 40.0f - 4.0f * lineH - 12.0f};
                    draw->AddRectFilled({a.x - 6.0f, a.y - 6.0f},
                                        {a.x + width + 6.0f, a.y + 4.0f * lineH + 3.0f},
                                        IM_COL32(0, 0, 0, 115), 5.0f);
                    const ImU32 fpsCol = avg <= 17.5f   ? IM_COL32(120, 220, 140, 235)
                                         : avg <= 34.0f ? IM_COL32(255, 200, 110, 235)
                                                        : IM_COL32(255, 120, 100, 235);
                    draw->AddText(a, fpsCol, lines[0]);
                    draw->AddText({a.x, a.y + lineH}, IM_COL32(255, 255, 255, 200), lines[1]);
                    draw->AddText({a.x, a.y + 2.0f * lineH}, IM_COL32(255, 255, 255, 200),
                                  lines[2]);
                    draw->AddText({a.x, a.y + 3.0f * lineH}, IM_COL32(255, 255, 255, 200),
                                  lines[3]);
                }

                // ---- Menu overlays (week 6; save/load + options, ADR-035).
                // A centred window per state/screen, same ImGui look as ever.
                // Every row is clickable AND keyboard driven: Up/Down (W/S)
                // select, Enter activates, Left/Right (A/D) adjust sliders and
                // toggles, Esc backs out (handled at the top of the frame).
                saveClock = std::fmod(saveClock + dt, 1000.0f);
                if (saveMark > 0.0f) {
                    saveMark -= dt;
                    const float a = std::clamp(
                        std::min((kSaveMark - saveMark) / 0.15f, saveMark / 0.5f), 0.0f, 1.0f);
                    const ImVec2 all = ImGui::GetIO().DisplaySize;
                    const bool low = (cinema.bars > 0.02f || cinema.on) && cinema.offersSkip;
                    gameUi.savingMark(ImGui::GetForegroundDrawList(),
                                      {all.x - 40.0f, all.y - (low ? 84.0f : 44.0f)}, 15.0f,
                                      saveClock, a, "SAVING");
                }
                menuToastLeft = std::max(menuToastLeft - dt, 0.0f);
                if (playMode && gameState == GameState::Title) {
                    script.runString("if STORY then STORY.title(" + std::to_string(dt) + ") end");
                    if (cardTime < 0.0f && !settings.setupDone && !devMode &&
                        menuScreen == MenuScreen::Main) {
                        // (an HDR picture needs no brightness of its own)
                        openMenu(renderer && renderer->hdr() ? MenuScreen::SetupSound
                                                             : MenuScreen::SetupPicture);
                    }
                }
                if (playMode && gameState == GameState::Title && cardTime >= 0.0f) {
                    cardTime += dt;
                    // First the engine's name, then what the mark of a save looks like.
                    const float kCard = noteCard ? 5.6f : 4.2f;
                    const bool skip = input.wasKeyPressed(forge::Key::Space) ||
                                      input.wasKeyPressed(forge::Key::Enter) ||
                                      input.wasKeyPressed(forge::Key::Escape) ||
                                      input.wasMousePressed(forge::MouseButton::Left);
                    const ImVec2 all = ImGui::GetIO().DisplaySize;
                    ImGui::GetForegroundDrawList()->AddRectFilled({0.0f, 0.0f}, all,
                                                                  IM_COL32(0, 0, 0, 255));
                    if (noteCard) {
                        gameUi.savingCard(ImGui::GetForegroundDrawList(), all, cardTime / kCard,
                                          saveClock);
                    } else {
                        gameUi.nameCard(ImGui::GetForegroundDrawList(), all, cardTime / kCard);
                    }
                    const bool done =
                        cardTime > kCard || (skip && cardTime > (noteCard ? 1.2f : 0.3f));
                    if (done && !noteCard) {
                        noteCard = true;
                        cardTime = 0.0f;
                    } else if (done) {
                        cardTime = -1.0f;
                        cardMelt = 1.0f;
                    }
                } else if (playMode && gameState != GameState::Playing) {
                    if (cardMelt > 0.0f) {
                        const float dark = cardMelt * cardMelt * (3.0f - 2.0f * cardMelt);
                        ImGui::GetForegroundDrawList()->AddRectFilled(
                            {0.0f, 0.0f}, ImGui::GetIO().DisplaySize,
                            IM_COL32(0, 0, 0, static_cast<int>(255.0f * dark)));
                        cardMelt -= dt / 1.6f;
                    }
                    if (slotsDirty) {
                        refreshSlots();
                        // ADR-037: the script owns the format, so it says
                        // which files are whole (version, sentinel, keys,
                        // numbers, checkpoint range) and which one Continue
                        // takes: the newest valid save.
                        for (size_t i = 0; i < slotNames.size(); ++i) {
                            const std::string query = "saveValid('" + slotNames[i] + "')";
                            slotInfo[i].valid = slotInfo[i].exists && script.evalBool(query);
                        }
                        const std::string cont = script.evalString("continueSlot()");
                        continueIdx = -1;
                        for (size_t i = 0; i < slotNames.size(); ++i) {
                            if (slotNames[i] == cont && slotInfo[i].valid) {
                                continueIdx = static_cast<int>(i);
                            }
                        }
                    }
                    const ImGuiIO& io = ImGui::GetIO();
                    const auto startPlaying = [&]() {
                        gameState = GameState::Playing;
                        openMenu(MenuScreen::Main);
                        toasts.clear();
                        sayLine.left = 0.0f;
                        cursorForState();
                    };
                    const auto newGame = [&]() {
                        titleMelt = gameState == GameState::Title ? 1.0f : 0.0f;
                        script.runString(
                            "resetGame() if STORY then STORY.begin() end"); // soft restart
                        startPlaying();
                    };
                    // Play only on a load that worked (ADR-037): loadGame
                    // validates the whole file before it touches the run.
                    const auto loadSlot = [&](size_t i) {
                        if (script.evalBool("loadGame('" + slotNames[i] + "')")) {
                            startPlaying();
                            return;
                        }
                        menuToast = "That save is damaged and cannot be loaded";
                        menuToastLeft = 2.5f;
                        slotsDirty = true;
                    };
                    const auto saveTo = [&](size_t i) {
                        lastWriteOk = false;
                        script.runString("saveGame('" + slotNames[i] + "')");
                        menuToast = lastWriteOk ? "Game saved" : "Save failed";
                        menuToastLeft = 2.0f;
                        confirmSlot = -1;
                    };
                    const auto quitToTitle = [&]() {
                        script.runString("if STORY then STORY.toTitle() end");
                        gameState = GameState::Title;
                        openMenu(MenuScreen::Main);
                        cursorForState();
                    };
                    // Continue = the newest valid save (auto or a slot);
                    // with none, the pre-slot settings.ini checkpoint once.
                    const int newest = continueIdx;
                    const bool legacyContinue = newest < 0 && settings.savedCheckpoint > 1;
                    const auto slotLabel = [&](size_t i) {
                        const std::string name = i == 0 ? "Autosave" : "Slot " + std::to_string(i);
                        const SaveInfo& s = slotInfo[i];
                        if (!s.exists) {
                            return name + "    Empty";
                        }
                        if (!s.valid) {
                            return name + "    Damaged";
                        }
                        return name + "    " + s.where + "\nCores " + std::to_string(s.cores) +
                               "/" + std::to_string(s.coresTotal) + "    Time " +
                               formatPlayTime(s.seconds) + "    " + s.stamp;
                    };

                    // ---- Rows for this state/screen.
                    std::vector<MenuItem> items;
                    const auto row = [&](std::string label, std::function<void()> fn,
                                         bool enabled = true) -> MenuItem& {
                        MenuItem& it = items.emplace_back();
                        it.label = std::move(label);
                        it.activate = std::move(fn);
                        it.enabled = enabled;
                        return it;
                    };
                    const auto back = [&]() { openMenu(MenuScreen::Main); };
                    float width = 420.0f;
                    if (menuScreen == MenuScreen::Save && gameState == GameState::Paused) {
                        width = 540.0f;
                        if (confirmSlot >= 0) {
                            const auto slot = static_cast<size_t>(confirmSlot);
                            row("Yes, overwrite", [&, slot]() { saveTo(slot); });
                            row("Cancel", [&]() { confirmSlot = -1; });
                        } else {
                            for (size_t i = 1; i < slotNames.size(); ++i) {
                                row(slotLabel(i), [&, i]() {
                                    if (slotInfo[i].exists) {
                                        confirmSlot = static_cast<int>(i);
                                        menuSel = 1; // the safe answer first
                                    } else {
                                        saveTo(i);
                                    }
                                });
                            }
                            row("Back", back);
                        }
                    } else if (menuScreen == MenuScreen::Load) {
                        width = 540.0f;
                        for (size_t i = 0; i < slotNames.size(); ++i) {
                            row(slotLabel(i), [&, i]() { loadSlot(i); }, slotInfo[i].valid);
                        }
                        row("Back", back);
                    } else if (menuScreen == MenuScreen::Options) {
                        row("Picture", [&]() { openMenu(MenuScreen::Picture); });
                        row("Sound", [&]() { openMenu(MenuScreen::Sound); });
                        row("Subtitles", [&]() { openMenu(MenuScreen::Subtitles); });
                        row("Controls", [&]() { openMenu(MenuScreen::Controls); });
                        row("Back", back);
                    } else if (menuScreen >= MenuScreen::Picture) {
                        const bool setup = menuScreen >= MenuScreen::SetupPicture;
                        const auto next = [&](MenuScreen screen) {
                            row("Next", [&, screen]() { openMenu(screen); });
                        };
                        const auto toOptions = [&]() { openMenu(MenuScreen::Options); };
                        if (menuScreen == MenuScreen::Picture ||
                            menuScreen == MenuScreen::SetupPicture) {
                            const bool inHdr = renderer && renderer->hdr();
                            if (!inHdr) {
                                MenuItem& bright = row("Brightness", nullptr);
                                bright.value = &settings.brightness;
                                bright.minValue = 0.5f;
                                bright.maxValue = 1.8f;
                                bright.step = 0.05f;
                            } else {
                                MenuItem& white = row("HDR brightness", nullptr);
                                white.value = &settings.hdrWhite;
                                white.minValue = 0.5f;
                                white.maxValue = 2.0f;
                                white.step = 0.05f;
                            }
                            if (!setup) {
                                const auto toggleHdr = [&]() {
                                    settings.hdr = !settings.hdr; // from the next start
                                    settings.hdrRefused = false;  // and asked anew
                                    saveSettings(kSettingsPath, settings);
                                };
                                row(std::string("HDR    ") +
                                        (settings.hdr ? (inHdr                 ? "On"
                                                          : !hdrAble ? "Not with this screen"
                                                          : settings.hdrRefused ? "Not with this GPU"
                                                                                : "On after a restart")
                                         : inHdr      ? "Off after a restart"
                                                      : "Off"),
                                    toggleHdr)
                                    .adjust = [toggleHdr](int) { toggleHdr(); };
                            }
                            const auto toggleFs = [&]() { setFullscreen(!window.isFullscreen()); };
                            row(std::string("Fullscreen    ") +
                                    (window.isFullscreen() ? "On" : "Off"),
                                toggleFs)
                                .adjust = [toggleFs](int) { toggleFs(); };
                            if (!setup) {
                                // ADR-036: VSync On = FIFO; Off = MAILBOX (no tearing,
                                // lower latency) where the GPU offers it.
                                const auto toggleVsync = [&]() {
                                    sessionVsync = !sessionVsync;
                                    settings.vsync =
                                        sessionVsync; // the player's choice is what persists
                                    if (renderer) {
                                        renderer->setVsync(sessionVsync);
                                    }
                                    saveSettings(kSettingsPath, settings);
                                };
                                row(std::string("VSync    ") + (sessionVsync ? "On" : "Off"),
                                    toggleVsync)
                                    .adjust = [toggleVsync](int) { toggleVsync(); };
                                const auto toggleFps = [&]() {
                                    settings.showFps = !settings.showFps;
                                    saveSettings(kSettingsPath, settings);
                                };
                                row(std::string("Show FPS    ") + (settings.showFps ? "On" : "Off"),
                                    toggleFps)
                                    .adjust = [toggleFps](int) { toggleFps(); };
                                // ADR-038: each cycles through its values.
                                const auto applyGraphics = [&]() {
                                    if (renderer) {
                                        renderer->setRenderSettings(renderSettings());
                                    }
                                    saveSettings(kSettingsPath, settings);
                                };
                                const auto stepGfx = [&, applyGraphics](int dir) {
                                    sessionGfx = stepName(kGfxNames, sessionGfx, dir);
                                    settings.gfx =
                                        sessionGfx; // the player's choice is what persists
                                    applyGraphics();
                                };
                                const auto stepAa = [&, applyGraphics](int dir) {
                                    sessionAa = stepName(kAaNames, sessionAa, dir);
                                    settings.aa = sessionAa;
                                    applyGraphics();
                                };
                                const auto stepScale = [&, applyGraphics](int dir) {
                                    sessionScale = stepName(kScaleNames, sessionScale, dir);
                                    settings.scale = sessionScale;
                                    applyGraphics();
                                };
                                std::string gfxLabel = "Graphics    ";
                                if (sessionGfx == "auto") {
                                    const bool high = renderer && renderer->recommendedTier() ==
                                                                      forge::GraphicsTier::High;
                                    gfxLabel += high ? "Auto (High)" : "Auto (Low)";
                                } else {
                                    gfxLabel += sessionGfx == "low"      ? "Low"
                                                : sessionGfx == "medium" ? "Medium"
                                                                         : "High";
                                }
                                row(gfxLabel, [stepGfx]() { stepGfx(1); }).adjust = stepGfx;
                                if (renderer) { // Auto: what the graphics tier has
                                    const forge::RenderSettings live = renderSettings();
                                    std::string aaLabel =
                                        live.antiAliasing == forge::AntiAliasing::Taa    ? "TAA"
                                        : live.antiAliasing == forge::AntiAliasing::Fxaa ? "FXAA"
                                                                                         : "Off";
                                    std::string scaleLabel =
                                        std::to_string(std::lround(live.renderScale * 100.0f)) +
                                        " %";
                                    if (sessionAa == "auto") {
                                        aaLabel = "Auto (" + aaLabel + ")";
                                    }
                                    if (sessionScale == "auto") {
                                        scaleLabel = "Auto (" + scaleLabel + ")";
                                    }
                                    row("Anti-aliasing    " + aaLabel, [stepAa]() {
                                        stepAa(1);
                                    }).adjust = stepAa;
                                    row("Render scale    " + scaleLabel, [stepScale]() {
                                        stepScale(1);
                                    }).adjust = stepScale;
                                }
                            }
                            if (setup) {
                                next(MenuScreen::SetupSound);
                            }
                        }
                        if (menuScreen == MenuScreen::Sound ||
                            menuScreen == MenuScreen::SetupSound) {
                            MenuItem& vol = row("Volume", nullptr);
                            vol.value = &settings.masterVolume;
                            MenuItem& voice = row("Voice volume", nullptr);
                            voice.value = &settings.voiceVolume;
                        }
                        if (menuScreen == MenuScreen::Subtitles ||
                            menuScreen == MenuScreen::SetupSound) {
                            const auto toggleSubtitles = [&]() {
                                settings.subtitles = !settings.subtitles;
                                saveSettings(kSettingsPath, settings);
                            };
                            row(std::string("Subtitles    ") + (settings.subtitles ? "On" : "Off"),
                                toggleSubtitles)
                                .adjust = [toggleSubtitles](int) { toggleSubtitles(); };
                            const auto stepSubtitles = [&](int dir) {
                                settings.subtitleSize =
                                    stepName(kSubtitleSizes, settings.subtitleSize, dir);
                                saveSettings(kSettingsPath, settings);
                            };
                            if (menuScreen == MenuScreen::Subtitles) {
                                const auto toggleCompass = [&]() {
                                    settings.compass = !settings.compass;
                                    saveSettings(kSettingsPath, settings);
                                };
                                row(std::string("Compass    ") + (settings.compass ? "On" : "Off"),
                                    toggleCompass)
                                    .adjust = [toggleCompass](int) { toggleCompass(); };
                            }
                            row(std::string("Subtitle size    ") +
                                    (settings.subtitleSize == "small"   ? "Small"
                                     : settings.subtitleSize == "large" ? "Large"
                                                                        : "Normal"),
                                [stepSubtitles]() { stepSubtitles(1); })
                                .adjust = stepSubtitles;
                            if (setup) {
                                row("Hear the voice",
                                    [&]() { script.runString("STORY.sample()"); });
                                next(MenuScreen::SetupControls);
                            }
                        }
                        if (menuScreen == MenuScreen::Controls ||
                            menuScreen == MenuScreen::SetupControls) {
                            MenuItem& sens = row("Mouse sensitivity", nullptr);
                            sens.value = &settings.mouseSensitivity;
                            sens.minValue = 0.05f;
                            sens.maxValue = 0.35f;
                            sens.step = 0.01f;
                            const auto toggleInvert = [&]() {
                                settings.invertY = !settings.invertY;
                                saveSettings(kSettingsPath, settings);
                            };
                            row(std::string("Invert Y    ") + (settings.invertY ? "On" : "Off"),
                                toggleInvert)
                                .adjust = [toggleInvert](int) { toggleInvert(); };
                            if (setup) {
                                row("Done", [&]() {
                                    settings.setupDone = true;
                                    saveSettings(kSettingsPath, settings);
                                    openMenu(MenuScreen::Main);
                                });
                            }
                        }
                        if (!setup) {
                            row("Back", toOptions);
                        }
                    } else if (menuScreen == MenuScreen::Places) {
                        // What is being built, open to try out; nothing here is saved.
                        const Value places = script.call("PLACES"); // (kept: the loop reads it)
                        for (const Value& place : places.table().list) {
                            const std::string id = place.table()["id"].text();
                            row(place.table()["name"].text(), [&, id]() {
                                startPlaying();
                                script.call("PLACE_OPEN", {Value(id)});
                            });
                        }
                        row("Back", back);
                    } else if (gameState == GameState::Title) {
                        if (newest >= 0) {
                            row("Continue",
                                [&, newest]() { loadSlot(static_cast<size_t>(newest)); });
                        } else if (legacyContinue) {
                            row("Continue", [&]() {
                                startPlaying(); // the pre-slot path, as before
                                script.runString("resumeAt(" +
                                                 std::to_string(settings.savedCheckpoint) + ")");
                            });
                        }
                        row("New Game", newGame);
                        row("Load Game", [&]() { openMenu(MenuScreen::Load); });
                        row("Test Places", [&]() { openMenu(MenuScreen::Places); });
                        row("Settings", [&]() { openMenu(MenuScreen::Options); });
                        row("Quit", [&]() { window.requestClose(); });
                    } else if (gameState == GameState::Paused) {
                        row("Resume", [&]() {
                            gameState = GameState::Playing;
                            cursorForState();
                        });
                        row("Save Game", [&]() { openMenu(MenuScreen::Save); });
                        row("Load Game", [&]() { openMenu(MenuScreen::Load); });
                        row("Settings", [&]() { openMenu(MenuScreen::Options); });
                        row("Quit to Title", quitToTitle);
                        row("Quit to Desktop", [&]() { window.requestClose(); });
                    } else { // Won
                        row("New Game", newGame);
                        row("Quit to Title", quitToTitle);
                    }

                    // ---- Keyboard: select / adjust / activate.
                    const int count = static_cast<int>(items.size());
                    const auto step = [&](int dir) {
                        for (int k = 1; k <= count; ++k) {
                            const int j = ((menuSel + dir * k) % count + count) % count;
                            if (items[static_cast<size_t>(j)].enabled) {
                                menuSel = j;
                                return;
                            }
                        }
                    };
                    menuSel = std::clamp(menuSel, 0, count - 1);
                    if (!items[static_cast<size_t>(menuSel)].enabled) {
                        step(1);
                    }
                    int activateRow = -1;
                    bool settingsChanged = false;
                    const auto adjustRow = [&](MenuItem& it, int dir) {
                        if (it.value != nullptr) {
                            *it.value = std::clamp(*it.value + it.step * static_cast<float>(dir),
                                                   it.minValue, it.maxValue);
                            settingsChanged = true;
                        } else if (it.adjust) {
                            it.adjust(dir);
                        }
                    };
                    if (!io.WantTextInput) {
                        const auto pressed = [&](forge::Key k) { return input.wasKeyPressed(k); };
                        if (pressed(forge::Key::Up) || pressed(forge::Key::W)) {
                            step(-1);
                        }
                        if (pressed(forge::Key::Down) || pressed(forge::Key::S)) {
                            step(1);
                        }
                        const int dir =
                            (pressed(forge::Key::Right) || pressed(forge::Key::D) ? 1 : 0) -
                            (pressed(forge::Key::Left) || pressed(forge::Key::A) ? 1 : 0);
                        if (dir != 0) {
                            adjustRow(items[static_cast<size_t>(menuSel)], dir);
                        }
                        if (pressed(forge::Key::Enter) && !altDown) {
                            activateRow = menuSel;
                        }
                    }

                    const bool bareTitle =
                        gameState == GameState::Title && menuScreen == MenuScreen::Main;
                    gameUi.beginMenuStyle(io.DisplaySize, bareTitle);
                    if (bareTitle) {
                        width = 420.0f;
                        ImGui::SetNextWindowPos({io.DisplaySize.x * 0.07f, io.DisplaySize.y * 0.5f},
                                                ImGuiCond_Always, {0.0f, 0.5f});
                    } else {
                        ImGui::SetNextWindowPos({io.DisplaySize.x * 0.5f, io.DisplaySize.y * 0.5f},
                                                ImGuiCond_Always, {0.5f, 0.5f});
                    }
                    ImGui::SetNextWindowSize({width, 0.0f}, ImGuiCond_Always);
                    ImGui::Begin("##menu", nullptr,
                                 ImGuiWindowFlags_NoResize | ImGuiWindowFlags_NoMove |
                                     ImGuiWindowFlags_NoCollapse | ImGuiWindowFlags_NoTitleBar);
                    // Header.
                    if (menuScreen == MenuScreen::Save && gameState == GameState::Paused) {
                        gameUi.menuTitle("Save Game");
                        ImGui::TextWrapped("A save keeps your data cores, run time and mission "
                                           "progress. Loading resumes at the last checkpoint "
                                           "reached (the start of the room or area you were in).");
                        ImGui::Spacing();
                        if (confirmSlot >= 0) {
                            ImGui::Text("Overwrite Slot %d?", confirmSlot);
                        }
                    } else if (menuScreen == MenuScreen::Load) {
                        gameUi.menuTitle("Load Game");
                        ImGui::TextWrapped("Loading resumes at the last checkpoint reached in that "
                                           "save. Progress since your last save is lost.");
                        ImGui::Spacing();
                    } else if (menuScreen == MenuScreen::Options) {
                        gameUi.menuTitle("Settings");
                    } else if (menuScreen >= MenuScreen::Picture) {
                        gameUi.menuTitle(menuScreen == MenuScreen::Picture        ? "Picture"
                                         : menuScreen == MenuScreen::Sound        ? "Sound"
                                         : menuScreen == MenuScreen::Subtitles    ? "Subtitles"
                                         : menuScreen == MenuScreen::Controls     ? "Controls"
                                         : menuScreen == MenuScreen::SetupPicture ? "Your screen"
                                         : menuScreen == MenuScreen::SetupSound   ? "Your ears"
                                                                                  : "Your hands");
                        if (menuScreen >= MenuScreen::SetupPicture) {
                            ImGui::TextDisabled(
                                "You can change all of this later, under Settings.");
                            ImGui::Spacing();
                        }
                        if ((menuScreen == MenuScreen::Picture ||
                             menuScreen == MenuScreen::SetupPicture) &&
                            !(renderer && renderer->hdr())) {
                            gameUi.brightnessMarks(1.0f / settings.brightness);
                            ImGui::TextWrapped("Turn the brightness until the left mark is gone "
                                               "and the middle one can only just be seen.");
                            ImGui::Spacing();
                        }
                        if (menuScreen == MenuScreen::Controls) {
                            gameUi.controlList(
                                script.evalString("TEACH and TEACH.knownList() or ''"));
                            ImGui::Spacing();
                        }
                    } else if (gameState == GameState::Title) {
                        gameUi.menuName(34.0f);
                    } else if (gameState == GameState::Paused) {
                        gameUi.menuTitle("Paused");
                    } else { // Won
                        gameUi.menuTitle("SIGNAL SENT");
                        ImGui::TextWrapped("UNIT-7 climbed out of the vault and woke the "
                                           "relay. Thanks for playing.");
                        ImGui::Spacing();
                        for (const auto& [key, value] : stats) {
                            ImGui::Text("%s  %s", key.c_str(), value.c_str());
                        }
                        ImGui::Spacing();
                    }
                    ImGui::Dummy({0.0f, 6.0f});
                    // Rows: the selected one gets the hover colour and an
                    // amber bar (the HUD's prompt colour) on its left.
                    const bool mouseMoved = io.MouseDelta.x != 0.0f || io.MouseDelta.y != 0.0f;
                    for (int i = 0; i < count; ++i) {
                        MenuItem& it = items[static_cast<size_t>(i)];
                        const bool isSel = i == menuSel;
                        ImGui::PushID(i);
                        // Only the selected row lights up (hover alone does not:
                        // moving the mouse onto a row selects it).
                        if (isSel) {
                            ImGui::PushStyleColor(ImGuiCol_Button,
                                                  ImGui::GetStyleColorVec4(ImGuiCol_ButtonHovered));
                            ImGui::PushStyleColor(ImGuiCol_FrameBg, ImGui::GetStyleColorVec4(
                                                                        ImGuiCol_FrameBgHovered));
                        } else {
                            ImGui::PushStyleColor(ImGuiCol_ButtonHovered,
                                                  ImGui::GetStyleColorVec4(ImGuiCol_Button));
                            ImGui::PushStyleColor(ImGuiCol_FrameBgHovered,
                                                  ImGui::GetStyleColorVec4(ImGuiCol_FrameBg));
                        }
                        ImGui::BeginDisabled(!it.enabled);
                        if (it.value != nullptr) {
                            ImGui::BeginGroup();
                            const ImVec2 at = ImGui::GetCursorScreenPos();
                            ImGui::InvisibleButton("##label", {150.0f, ImGui::GetFrameHeight()});
                            gameUi.menuRowText(it.label, isSel, it.enabled);
                            ImGui::SetCursorScreenPos({at.x + 190.0f, at.y});
                            ImGui::SetNextItemWidth(-1.0f);
                            if (ImGui::SliderFloat("##value", it.value, it.minValue, it.maxValue,
                                                   "%.2f")) {
                                settingsChanged = true;
                            }
                            ImGui::EndGroup();
                        } else {
                            // (the label is drawn by hand: name left, value right)
                            const bool twoLines = it.label.find('\n') != std::string::npos;
                            if (ImGui::Button("##row", {-1.0f, twoLines ? 56.0f : 0.0f})) {
                                activateRow = i;
                            }
                            gameUi.menuRowText(it.label, isSel, it.enabled);
                        }
                        ImGui::EndDisabled();
                        if (it.enabled && mouseMoved && ImGui::IsItemHovered()) {
                            menuSel = i;
                        }
                        ImGui::PopStyleColor(2);
                        if (isSel) {
                            const ImVec2 a = ImGui::GetItemRectMin();
                            const ImVec2 b = ImGui::GetItemRectMax();
                            ImGui::GetWindowDrawList()->AddRectFilled(
                                a, {a.x + 3.0f, b.y}, IM_COL32(255, 180, 78, 255), 1.5f);
                        }
                        ImGui::PopID();
                    }
                    // Footer.
                    ImGui::Dummy({0.0f, 10.0f});
                    if (menuScreen == MenuScreen::Main && gameState == GameState::Paused) {
                        if (!missionTitle.empty()) { // ADR-031: the tracked mission
                            gameUi.menuSection("MISSION");
                            ImGui::TextUnformatted(missionTitle.c_str());
                            for (const std::string& line : missionLines) {
                                const bool done = line.rfind("[x] ", 0) == 0;
                                if (done) {
                                    ImGui::TextColored({0.45f, 0.8f, 0.5f, 0.8f}, "%s",
                                                       line.c_str());
                                } else {
                                    ImGui::TextUnformatted(line.c_str());
                                }
                            }
                            ImGui::Spacing();
                        }
                        if (!stats.empty()) {
                            gameUi.menuSection("THIS RUN");
                            for (const auto& [key, value] : stats) {
                                ImGui::Text("%s  %s", key.c_str(), value.c_str());
                            }
                            ImGui::Spacing();
                        }
                        ImGui::TextDisabled("ESC resume   F11 fullscreen   F3 fps");
                    } else if (menuScreen == MenuScreen::Main && gameState == GameState::Title) {
                        if (newest >= 0) {
                            const SaveInfo& s = slotInfo[static_cast<size_t>(newest)];
                            ImGui::TextDisabled("Continue: %s, %s", s.where.c_str(),
                                                formatPlayTime(s.seconds).c_str());
                        }
                    } else if (menuScreen >= MenuScreen::Picture) {
                        ImGui::TextDisabled(menuScreen >= MenuScreen::SetupPicture
                                                ? "LEFT/RIGHT adjust   ENTER choose"
                                                : "LEFT/RIGHT adjust   ESC back");
                    } else if (menuScreen != MenuScreen::Main) {
                        ImGui::TextDisabled(confirmSlot >= 0 ? "ESC cancel" : "ESC back");
                    } else {
                        ImGui::TextDisabled("UP/DOWN select   ENTER confirm");
                    }
                    ImGui::End();
                    gameUi.endMenuStyle();

                    if (settingsChanged) {
                        audio.setMasterVolume(settings.masterVolume);
                        saveSettings(kSettingsPath, settings);
                    }
                    if (activateRow >= 0 && activateRow < count) {
                        const MenuItem& it = items[static_cast<size_t>(activateRow)];
                        if (it.enabled && it.activate) {
                            it.activate();
                        } else if (it.enabled && it.value == nullptr && it.adjust) {
                            it.adjust(1);
                        }
                    }
                }
                // "Game saved": the HUD toast look, over whichever screen is up.
                if (menuToastLeft > 0.0f) {
                    const ImGuiIO& io = ImGui::GetIO();
                    const float alpha = std::clamp(menuToastLeft / 0.4f, 0.0f, 1.0f);
                    gameUi.toast(ImGui::GetForegroundDrawList(), io.DisplaySize.x * 0.5f, 70.0f,
                                 menuToast, alpha);
                }

                if (!playMode) {
                    // ---- Scene panel: simulation control + hierarchy.
                    ImGui::SetNextWindowPos({12.0f, 12.0f}, ImGuiCond_FirstUseEver);
                    ImGui::SetNextWindowSize({250.0f, 400.0f}, ImGuiCond_FirstUseEver);
                    ImGui::Begin("Scene");
                    ImGui::Text("%.1f fps (%.2f ms)", 1.0 / static_cast<double>(dt),
                                static_cast<double>(dt) * 1000.0);
                    ImGui::Checkbox("Pause", &paused);
                    ImGui::SameLine();
                    if (ImGui::Button("Step")) {
                        stepOnce = true;
                    }
                    ImGui::Separator();
                    scene.each<Name>([&](forge::ecs::Entity e, Name& name) {
                        ImGui::PushID(static_cast<int>(e.index));
                        if (ImGui::Selectable(name.value.c_str(), selected == e)) {
                            selected = e;
                        }
                        ImGui::PopID();
                    });
                    ImGui::Separator();
                    ImGui::TextDisabled("RMB drag: orbit / wheel: zoom");
                    ImGui::TextDisabled("E: box rain / SPACE: kick (Lua)");
                    ImGui::End();

                    // ---- Inspector panel: the selected entity's components.
                    ImGui::SetNextWindowPos({1280.0f - 292.0f, 12.0f}, ImGuiCond_FirstUseEver);
                    ImGui::SetNextWindowSize({280.0f, 300.0f}, ImGuiCond_FirstUseEver);
                    ImGui::Begin("Inspector");
                    if (!scene.alive(selected)) {
                        ImGui::TextDisabled("select an entity in Scene");
                    } else {
                        auto& name = scene.get<Name>(selected);
                        char nameBuf[64]{};
                        std::snprintf(nameBuf, sizeof(nameBuf), "%s", name.value.c_str());
                        if (ImGui::InputText("name", nameBuf, sizeof(nameBuf))) {
                            entityByName.erase(name.value);
                            name.value = nameBuf;
                            entityByName[name.value] = selected;
                        }
                        auto& t = scene.get<TransformC>(selected);
                        auto* body = scene.tryGet<BodyC>(selected);
                        if (body != nullptr && (body->dynamic || body->kinematic)) {
                            // Physics owns this transform: edit = teleport.
                            glm::vec3 p = glm::vec3(physics.bodyTransform(body->id)[3]);
                            if (ImGui::DragFloat3("position", &p.x, 0.05f)) {
                                physics.teleport(body->id, p);
                            }
                            ImGui::TextDisabled("rotation/scale: physics-driven");
                            if (ImGui::Button("Kick")) {
                                physics.addLinearVelocity(body->id, {0.6f, 6.0f, 0.4f});
                            }
                        } else {
                            const bool moved = ImGui::DragFloat3("position", &t.position.x, 0.05f);
                            ImGui::DragFloat3("rotation", &t.eulerDeg.x, 0.5f);
                            ImGui::DragFloat3("scale", &t.scale.x, 0.02f);
                            if (moved && body != nullptr) {
                                physics.teleport(body->id, t.position); // collider follows
                            }
                        }
                    }
                    ImGui::End();

                    // ---- Translate gizmo on the selection (P7.3). ImGuizmo
                    // flips Y itself (expects GL-style NDC), so it gets the
                    // UNFLIPPED projection — hand it ours and everything drags
                    // upside-down. Same fov/near/far the renderer uses.
                    if (scene.alive(selected)) {
                        const ImGuiIO& io = ImGui::GetIO();
                        ImGuizmo::SetOrthographic(false);
                        ImGuizmo::SetRect(0.0f, 0.0f, io.DisplaySize.x, io.DisplaySize.y);
                        const glm::mat4 view =
                            glm::lookAt(camera.position, camera.target, glm::vec3(0, 1, 0));
                        const glm::mat4 proj = glm::perspective(glm::radians(camera.fovYDegrees),
                                                                io.DisplaySize.x / io.DisplaySize.y,
                                                                camera.nearPlane, camera.farPlane);

                        auto& t = scene.get<TransformC>(selected);
                        auto* body = scene.tryGet<BodyC>(selected);
                        glm::mat4 model = (body != nullptr && (body->dynamic || body->kinematic))
                                              ? physics.bodyTransform(body->id) *
                                                    glm::scale(glm::mat4(1.0f), t.scale)
                                              : trs(t);
                        if (ImGuizmo::Manipulate(&view[0][0], &proj[0][0], ImGuizmo::TRANSLATE,
                                                 ImGuizmo::WORLD, &model[0][0])) {
                            const glm::vec3 newPosition{model[3]};
                            t.position = newPosition;
                            if (body != nullptr) {
                                physics.teleport(body->id, newPosition);
                            }
                        }
                    }
                } // !playMode (editor panels + gizmo)
            }

            // Simulation control: simRun freezes gameplay+physics behind a
            // menu (or the editor's Pause). Step runs exactly one 60 Hz tick.
            // Typing in the UI suppresses gameplay input (the script polls keys).
            const bool typing = ui && ui->wantCaptureKeyboard();
            float scriptMsFrame = 0.0f;
            if (simRun) {
                if (!typing) {
                    const auto scriptStart = PerfClock::now();
                    script.update(dt); // gameplay decides first...
                    scriptMsFrame = msSince(scriptStart);
                }
                const auto physicsStart = PerfClock::now();
                physics.update(dt); // ...then the world reacts
                physicsMsFrame += msSince(physicsStart);
            } else if (stepOnce) {
                stepOnce = false;
                physics.update(1.0f / 60.0f);
            } else if (playMode && gameState == GameState::Title) {
                physics.update(dt); // what stands behind the title comes to rest
            }
            if (devMode && !simRun && book.isOpen()) {
                script.devTick(dt); // test scripts go on while onUpdate stands still
            }
            if (!bookWanted.empty()) { // asked for by the script (at a capsule)
                if (book.isOpen() || bookMayOpen()) {
                    const bool was = book.isOpen();
                    if (book.open(bookWanted) && !was) {
                        disarmCharge();
                    }
                }
                bookWanted.clear();
            }
            audio.pauseSpeech(!simRun && (gameState == GameState::Paused || book.isOpen()));
            audio.setSpeechVolume(settings.voiceVolume);
            if (renderer) {
                renderer->setBrightness(renderer->hdr() ? 1.0f : settings.brightness);
                renderer->setHdrWhite(200.0f * settings.hdrWhite);
            }
            audio.update(); // reap finished one-shot voices (loops persist)

            sparks.update(simRun ? dt : 0.0f);
            // Skeletal animation advances with the sim (frozen behind menus),
            // after the script had its say this frame.
            if (simRun) {
                mobs.update(dt, physics.characterPosition() - glm::vec3(0.0f, 0.9f, 0.0f));
                scene.each<AnimatorC>(
                    [&](forge::ecs::Entity e, AnimatorC& a) {
                        if (e != unitEntity) { // the player's own goes with their steps
                            a.animator.update(dt);
                        }
                    });
            }

            // (FORGE_RELOAD=0: not in test runs, or an edit meanwhile restarts the scripts)
            if (renderer && reloads && now - lastPoll > std::chrono::milliseconds(500)) {
                lastPoll = now;
                crateWatch.poll([&](const std::string& path) {
                    const auto img = forge::assets::loadImage(path);
                    renderer->updateTexture(crateTexture, img.width, img.height, img.rgba);
                });
                scriptWatch.poll([&](const std::string& path) {
                    if (script.runFile(path)) {
                        FORGE_INFO("script hot-reloaded: {}", path);
                    }
                });
                bool moduleChanged = false;
                for (FileWatcher& w : includeWatches) {
                    w.poll([&](const std::string& path) {
                        FORGE_INFO("script module changed: {}", path);
                        moduleChanged = true;
                    });
                }
                if (moduleChanged && script.runFile(mainScript)) {
                    FORGE_INFO("script hot-reloaded: {} (module change)", mainScript);
                }
                syncIncludeWatches();
            }
            // Dev console (FORGE_DEV): drop Lua into build/_cmd.lua and it runs
            // once — teleports, state dumps, scripted checks without a GUI.
            if (devMode && now - lastDevPoll > std::chrono::milliseconds(200)) {
                lastDevPoll = now;
                const std::filesystem::path cmdPath{"build/_cmd.lua"};
                std::error_code ec;
                if (std::filesystem::exists(cmdPath, ec)) {
                    std::stringstream code;
                    code << std::ifstream(cmdPath).rdbuf();
                    std::filesystem::remove(cmdPath, ec);
                    FORGE_INFO("dev console: running {} bytes", code.str().size());
                    script.runString(code.str());
                }
            }

            float buildMsFrame = 0.0f;
            float renderMsFrame = 0.0f;
            if (renderer) {
                const auto buildStart = PerfClock::now();
                // The frame's draw list, straight from the scene: physics
                // owns dynamic transforms, TransformC owns everything else.
                // Every animated entity's palette, back to back (ADR-030).
                // Culling (ADR-036, made conservative by ADR-037): here, a
                // coarse per-entity pre-cull so the other locations cost no
                // build work; the renderer then culls the survivors against
                // the frustum (scene pass) and per cascade (shadow casters),
                // the precise tests. An entity is KEPT when its bounding
                // sphere is within the shadowed range (the farthest point a
                // cascade can shade: off-screen casters stay), or could touch
                // the view frustum: not wholly past the far plane in VIEW
                // DEPTH and not wholly outside the cone that holds the
                // frustum's corners (half-angle = the half-diagonal FOV).
                // Skinned/animated entities are never pre-culled (a pose can
                // leave its bind-pose bounds).
                frameItems.clear();
                frameJoints.clear();
                ++frameNumber;
                const glm::vec3 camPos = camera.position;
                const float farPlane = camera.farPlane;
                glm::vec3 camFwd = camera.target - camera.position;
                const float camFwdLen = glm::length(camFwd);
                camFwd = camFwdLen > 1e-6f ? camFwd / camFwdLen : glm::vec3(0.0f, 0.0f, -1.0f);
                const float viewAspect =
                    window.width() > 0 && window.height() > 0
                        ? static_cast<float>(window.width()) / static_cast<float>(window.height())
                        : 16.0f / 9.0f;
                // half-diagonal / depth, 5 % slack for an aspect that lags a resize
                const float kDiag = 1.05f * std::tan(glm::radians(camera.fovYDegrees) * 0.5f) *
                                    std::sqrt(1.0f + viewAspect * viewAspect);
                const float coneCos = 1.0f / std::sqrt(1.0f + kDiag * kDiag);
                const float coneSin = kDiag * coneCos;
                // Casters upstream of a visible receiver (low sun, long shadows)
                // can sit well outside the view: keep them out to the shadow
                // distance plus a 100 m caster reach. Hundreds of metres away
                // (other locations) is still culled.
                const float casterReach = forge::Renderer::shadowDistance() + 100.0f;
                const float shadowKeep = std::min(forge::Renderer::shadowDistance(), farPlane) *
                                             std::sqrt(1.0f + kDiag * kDiag) +
                                         casterReach;
                scene.each<TransformC, MeshRendererC>([&](forge::ecs::Entity e, TransformC& t,
                                                          MeshRendererC& mr) {
                    if (mr.hidden || mr.model >= models.size()) {
                        return;
                    }
                    const forge::Model& m = models[mr.model];
                    glm::mat4 model;
                    float px = t.position.x;
                    float py = t.position.y;
                    float pz = t.position.z;
                    const auto* body = scene.tryGet<BodyC>(e);
                    const bool moving = body != nullptr && (body->dynamic || body->kinematic);
                    if (moving) { // the interpolated render pose (ADR-036)
                        model = physics.renderTransform(body->id) *
                                glm::scale(glm::mat4(1.0f), t.scale);
                        px = model[3][0];
                        py = model[3][1];
                        pz = model[3][2];
                    }
                    { // plain floats: this runs per entity per frame (debug build)
                        const float cx = 0.5f * (m.boundsMin.x + m.boundsMax.x);
                        const float cy = 0.5f * (m.boundsMin.y + m.boundsMax.y);
                        const float cz = 0.5f * (m.boundsMin.z + m.boundsMax.z);
                        const float hx = 0.5f * (m.boundsMax.x - m.boundsMin.x);
                        const float hy = 0.5f * (m.boundsMax.y - m.boundsMin.y);
                        const float hz = 0.5f * (m.boundsMax.z - m.boundsMin.z);
                        const float sc =
                            std::max(std::abs(t.scale.x),
                                     std::max(std::abs(t.scale.y), std::abs(t.scale.z)));
                        const float reach = (std::sqrt(cx * cx + cy * cy + cz * cz) +
                                             std::sqrt(hx * hx + hy * hy + hz * hz)) *
                                            sc;
                        const float dx = px - camPos.x;
                        const float dy = py - camPos.y;
                        const float dz = pz - camPos.z;
                        const float dist2 = dx * dx + dy * dy + dz * dz;
                        const float limit = mr.drawDistance + reach;
                        if (mr.drawDistance > 0.0f && dist2 > limit * limit) {
                            return; // too far for this piece, shadow included
                        }
                        // What casts no shadow only matters inside the view.
                        const float keep = mr.castsShadow ? shadowKeep + reach : reach;
                        if (dist2 > keep * keep && scene.tryGet<AnimatorC>(e) == nullptr) {
                            const float depth = dx * camFwd.x + dy * camFwd.y + dz * camFwd.z;
                            if (depth - reach > farPlane) {
                                return; // wholly past the far plane
                            }
                            const float lateral = std::sqrt(std::max(dist2 - depth * depth, 0.0f));
                            if (lateral * coneCos - depth * coneSin > reach) {
                                return; // wholly outside the view cone
                            }
                        }
                    }
                    if (!moving) {
                        model = trs(t);
                    }
                    if (mr.drawDistance > 0.0f && distanceToBounds(camPos, model, m.boundsMin,
                                                                   m.boundsMax) > mr.drawDistance) {
                        return; // the sphere test above is loose for long pieces
                    }
                    uint32_t jointOffset = forge::DrawItem::kNoJoints;
                    if (const auto* a = scene.tryGet<AnimatorC>(e); a != nullptr) {
                        if (frameJoints.size() + a->animator.jointCount() <=
                            forge::Renderer::kMaxJoints) {
                            jointOffset = static_cast<uint32_t>(frameJoints.size());
                            a->animator.appendPalette(frameJoints);
                        } else if (!jointBudgetWarned) {
                            jointBudgetWarned = true; // the rest draw in bind pose
                            FORGE_WARN("joint palette full ({} matrices): extra animated "
                                       "entities draw in bind pose",
                                       forge::Renderer::kMaxJoints);
                        }
                    }
                    forge::ModelLook look;
                    look.texture = mr.texture;
                    look.textureOverride = mr.textureOverride;
                    look.emissive = mr.emissive;
                    look.tint = mr.tint;
                    look.roughness = mr.roughness;
                    look.metallic = mr.metallic;
                    look.material = mr.material;
                    look.stateMaterial = mr.stateMaterial;
                    look.anchor = mr.anchor;
                    look.viewModel = e == gloveEntity;
                    look.span = mr.span;
                    const bool own = e == unitEntity && !sight.third;
                    look.castsShadow = mr.castsShadow && !own;
                    if (e == aimEntity) {
                        look.highlight = {0.13f, 0.082f, 0.02f}; // "the glove will grab"
                    }
                    // Moved since the last frame, if it was drawn in that one.
                    const bool drawnBefore = mr.lastDrawn + 1 == frameNumber;
                    if (drawnBefore && std::memcmp(&model, &mr.lastModel, sizeof(model)) != 0) {
                        look.previousWorld = &mr.lastModel;
                    }
                    if (drawnBefore) {
                        look.previousJointOffset = mr.lastJointOffset;
                    }
                    forge::appendModelDraws(frameItems, m, model, look, jointOffset);
                    if (own && jointOffset != forge::DrawItem::kNoJoints) { // its shadow is whole
                        auto& whole = scene.get<AnimatorC>(e).animator;
                        if (frameJoints.size() + whole.jointCount() <= forge::Renderer::kMaxJoints) {
                            for (const char* part : kOwnUnseen) {
                                whole.stow(whole.node(part), false);
                            }
                            const auto joints = static_cast<uint32_t>(frameJoints.size());
                            whole.appendPalette(frameJoints);
                            for (const char* part : kOwnUnseen) {
                                whole.stow(whole.node(part), true);
                            }
                            forge::ModelLook shade = look;
                            shade.castsShadow = shade.shadowOnly = true;
                            shade.previousWorld = nullptr;
                            shade.previousJointOffset = forge::DrawItem::kNoJoints;
                            forge::appendModelDraws(frameItems, m, model, shade, joints);
                        }
                    }
                    mr.lastModel = model;
                    mr.lastJointOffset = jointOffset;
                    mr.lastDrawn = frameNumber;
                });
                if (worldShown && ground.loaded()) {
                    const forge::GraphicsTier tier =
                        gfxTier(sessionGfx, renderer->recommendedTier());
                    const float detail = tier == forge::GraphicsTier::Low      ? 0.55f
                                         : tier == forge::GraphicsTier::Medium ? 0.80f
                                                                               : 1.0f;
                    const forge::world::Eye seen{.position = camPos,
                                                 .forward = camFwd,
                                                 .coneCos = coneCos,
                                                 .coneSin = coneSin,
                                                 .farPlane = farPlane,
                                                 .detail = detail,
                                                 .shadowReach = forge::Renderer::shadowDistance() + 12.0f};
                    ground.draw(seen, frameItems);
                    scatter.draw(seen, frameItems);
                    renderer->setWalker(physics.characterPosition() - glm::vec3(0, 0.9f, 0), 0.9f);
                }
                // Local lights: nearest-first to the camera, capped.
                frameLights.clear();
                for (const auto& [id, light] : lights) {
                    frameLights.push_back(light);
                }
                const auto distSq = [&](const forge::PointLight& l) {
                    const glm::vec3 d = l.position - camera.position;
                    return glm::dot(d, d);
                };
                if (frameLights.size() > forge::Renderer::kMaxPointLights) {
                    std::partial_sort(frameLights.begin(),
                                      frameLights.begin() + forge::Renderer::kMaxPointLights,
                                      frameLights.end(),
                                      [&](const forge::PointLight& a, const forge::PointLight& b) {
                                          return distSq(a) < distSq(b);
                                      });
                    frameLights.resize(forge::Renderer::kMaxPointLights);
                }
                renderer->setPointLights(frameLights);
                sparks.appendDrawItems(frameItems, cubeMesh, crateTexture);
                buildMsFrame = msSince(buildStart);
                const auto renderStart = PerfClock::now();
                if (playMode && gameState == GameState::Playing && settings.playLog &&
                    (!devMode || envOr("FORGE_PLAYLOG", "")[0] != '\0')) {
                    playLog.begin("playlog");
                    sandbox::PlayLog::Moment moment;
                    moment.at = physics.characterPosition();
                    moment.velocity = physics.characterVelocity();
                    moment.yaw = player.yaw;
                    moment.pitch = player.pitch;
                    moment.third = sight.third;
                    moment.grounded = physics.characterGrounded();
                    moment.frameMs = dtRaw * 1000.0f;
                    if (const auto it = player.holding ? bodyToEntity.find(player.held.value)
                                                       : bodyToEntity.end();
                        it != bodyToEntity.end()) {
                        moment.held = scene.get<Name>(it->second).value;
                    }
                    moment.prompt = hudPrompt;
                    playLog.tick(dtRaw, moment, *renderer);
                }
                const Eyes seen = simRun ? eyes : Eyes{};
                renderer->setGlitch(seen.glitch);
                renderer->setEye(seen.raw, seen.blur, seen.tone, seen.gain);
                renderer->drawFrame(camera, frameItems, frameJoints);

                if (!firstFrameLogged) { // startup cost, mostly asset loading
                    firstFrameLogged = true;
                    const std::chrono::duration<double> took =
                        std::chrono::steady_clock::now() - processStart;
                    FORGE_INFO("first frame {:.2f} s after start", took.count());
                }
                renderMsFrame = msSince(renderStart);
            }

            // ---- ADR-036 frame accounting (shown by the F3 overlay next frame).
            {
                const forge::Renderer::FrameStats* rs =
                    renderer ? &renderer->frameStats() : nullptr;
                const float frameMs = dtRaw * 1000.0f;
                for (PerfWindow* w : {&perfAcc, &perfLogAcc}) {
                    ++w->frames;
                    w->frameMs += frameMs;
                    w->maxMs = std::max(w->maxMs, frameMs);
                    w->uneven += w->lastMs > 0 && std::abs(frameMs - w->lastMs) > 5.0f ? 1 : 0;
                    w->lastMs = frameMs;
                    w->scriptMs += scriptMsFrame;
                    w->physicsMs += physicsMsFrame;
                    w->buildMs += buildMsFrame;
                    w->renderMs += renderMsFrame;
                    w->waitMs += rs ? rs->waitMs + rs->presentMs : 0.0f;
                    w->gpuMs += rs ? std::max(rs->gpuMs, 0.0f) : 0.0f;
                    for (size_t z = 0; rs != nullptr && z < w->zoneMs.size(); ++z) {
                        w->zoneMs[z] += std::max(rs->zoneMs[z], 0.0f);
                    }
                }
                // ADR-038 hitch log: where a long dev-mode frame went.
                if (const float total = msSince(frameStart); devMode && total > 25.0f) {
                    FORGE_INFO("hitch: {:.1f} ms | script {:.1f} physics {:.1f} build {:.1f} "
                               "render {:.1f} wait {:.1f} present {:.1f}",
                               total, scriptMsFrame, physicsMsFrame, buildMsFrame,
                               rs ? rs->recordMs : 0.0f, rs ? rs->waitMs : 0.0f,
                               rs ? rs->presentMs : 0.0f);
                }
                physicsMsFrame = 0.0f;
                perfClock += dtRaw;
                if (perfClock >= 0.5f) {
                    perfShown = perfAcc;
                    perfAcc = PerfWindow{};
                    perfClock = 0.0f;
                }
                perfLogClock += dtRaw;
                if (perfLog && perfLogClock >= 2.0f) {
                    const PerfWindow& w = perfLogAcc;
                    const float n = static_cast<float>(std::max(w.frames, 1));
                    const glm::vec3 eye = camera.position;
                    FORGE_INFO(
                        "perf: {:.2f} ms avg, {:.2f} max, {} frames, {} uneven | script {:.2f} "
                        "physics {:.2f} build {:.2f} render {:.2f} (wait {:.2f}) gpu "
                        "{:.2f} (sh {:.2f} la {:.2f} pre {:.2f} ao {:.2f} sc {:.2f} gl {:.2f} aa "
                        "{:.2f} bl {:.2f} co {:.2f}) | items {} "
                        "drawn {} in {} shadow {} in {} {} | at "
                        "({:.0f} {:.0f} {:.0f})",
                        w.frameMs / n, w.maxMs, w.frames, w.uneven, w.scriptMs / n, w.physicsMs / n,
                        w.buildMs / n, w.renderMs / n, w.waitMs / n, w.gpuMs / n,
                        w.zoneMs[forge::kZoneShadow] / n, w.zoneMs[forge::kZoneLamps] / n,
                        w.zoneMs[forge::kZonePrepass] / n, w.zoneMs[forge::kZoneAo] / n,
                        w.zoneMs[forge::kZoneScene] / n, w.zoneMs[forge::kZoneBlended] / n,
                        w.zoneMs[forge::kZoneAntiAliasing] / n, w.zoneMs[forge::kZoneBloom] / n,
                        w.zoneMs[forge::kZoneComposite] / n, rs ? rs->items : 0u,
                        rs ? rs->drawn : 0u, rs ? rs->sceneBatches : 0u, rs ? rs->shadowDraws : 0u,
                        rs ? rs->shadowBatches : 0u, renderer ? renderer->presentModeName() : "-",
                        eye.x, eye.y, eye.z);
                    perfLogAcc = PerfWindow{};
                    perfLogClock = 0.0f;
                }
            }

            // ADR-037: behind a menu (Title/Paused/Won) or unfocused, render
            // at ~30 fps whatever the present mode (MAILBOX would spin
            // uncapped): sleep out the rest of the frame. (Minimised already
            // sleeps on the event queue above.) Dev/autoplay harness runs are
            // never capped: tests and perf probes run unfocused at full speed.
            const bool idleCap =
                !devMode && !autoPlay &&
                ((playMode && gameState != GameState::Playing) || !window.isFocused());
            // Deadlines on a fixed 33.3 ms grid, so a late wake (Windows
            // sleeps overshoot) is made up by the next, shorter sleep.
            const auto nowEnd = std::chrono::steady_clock::now();
            // (the title has a moving camera: 60 there, while the window is in front)
            const auto kIdleFrame = std::chrono::microseconds(
                gameState == GameState::Title && window.isFocused() ? 16667 : 33333);
            if (!idleCap || nowEnd - capDeadline > kIdleFrame) {
                capDeadline = nowEnd; // not capped, or fell behind: restart the grid
            } else {
                capDeadline += kIdleFrame;
                if (nowEnd < capDeadline) {
                    std::this_thread::sleep_for(capDeadline - nowEnd);
                }
            }
        }
    } catch (const std::exception& e) {
        FORGE_ERROR("fatal: {}", e.what());
        return 1;
    }

    FORGE_INFO("clean shutdown");
    return 0;
}
