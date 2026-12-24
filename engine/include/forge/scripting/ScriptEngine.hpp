// engine/include/forge/scripting/ScriptEngine.hpp
//
// The scripting seam (ADR-018): C++ owns everything REAL (memory, GPU,
// physics bodies); Lua owns DECISIONS (when to spawn, what to kick, which
// door opens). Lua/sol2 are implementation details behind this pimpl — the
// same discipline as GLFW/Vulkan/Jolt/Assimp before them.
//
// Error policy, chosen for the hot-reload workflow: a script error NEVER
// crashes the engine. Loads and calls are protected; failures log once and
// the last successfully loaded functions stay live. Combined with the P5
// FileWatcher this means: save a broken script, see the error, fix it, save
// again — the engine never stopped running.
//
// Scope (P6): ONE scene script with onStart()/onUpdate(dt) hooks. Per-entity
// script components arrive with the editor (P7), shaped by VAULT's needs.

#pragma once

#include "forge/scripting/Value.hpp"

#include <glm/vec3.hpp>

#include <cstdint>
#include <functional>
#include <memory>
#include <optional>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

namespace forge {

class PhysicsWorld;
class Input;
class Audio;
struct BodyId;

namespace nav {
class NavGrid;
}
namespace fx {
class ParticleEmitter;
}

// Optional trailing table on forge.scene.spawn (upgrade pass): the physical
// character of a spawned box. Defaults reproduce the pre-upgrade behaviour.
struct SpawnOptions {
    bool kinematic = false;    // scripted mover that pushes riders (platforms)
    bool lockRotation = false; // dynamic but always axis-aligned (prisms)
    float friction = 0.5f;
    float density = 1000.0f;
    float restitution = 0.4f;
    // collider = "mesh" (ADR-032): a STATIC triangle collider from the spawned
    // model's own triangles (import correction + entity scale applied, so it
    // matches what draws). halfExtents then only sizes the box fallback,
    // used (with a warning) for dynamic/kinematic spawns or a model without
    // CPU triangles.
    bool meshCollider = false;
    float yawDeg = 0.0f; // yaw = degrees about +Y at spawn: visual AND collider
    // Surface response (ADR-033), 0..1; nullopt = the material's, or the
    // renderer's defaults (roughness 0.35, metallic 0.15). Rock and soil want
    // ~0.9 roughness.
    std::optional<float> roughness;
    std::optional<float> metallic;
    // draw_distance (ADR-038): metres from the camera to the entity's bounds
    // past which it neither draws nor casts a shadow. 0 = no limit.
    float drawDistance = 0.0f;
    float span = 0.0f; // animated: it never gets further from its origin than this (metres)
    // shadow = false (ADR-038): the entity casts no shadow. For grass and
    // small clutter, whose shadows cost more than they show.
    bool shadow = true;
};

// Optional table on forge.anim.play (ADR-030): {loop=, speed=, fade=,
// restart=}. Replaying the clip that is already playing only updates
// loop/speed unless restart=true.
struct AnimPlayOptions {
    bool loop = true;
    float speed = 1.0f;
    float fade = 0.2f; // seconds of cross-fade (0 = cut)
    bool restart = false;
    bool inertial = false; // ADR-046: the old movement dies away under the new one
};

// forge.render.set_sky(opts) (ADR-030). Every call describes the WHOLE sky:
// fields left out (nullopt) take the renderer's indoor defaults, and
// set_sky() with no table restores the default sky. `texture` names a
// texture in assets/textures (equirectangular); "" = the procedural gradient.
struct SkyOptions {
    std::optional<glm::vec3> zenith, horizon, ground; // linear HDR rgb
    std::optional<float> sunSize;                     // degrees (angular radius); 0 hides the disc
    std::optional<float> sunIntensity;                // x key-light colour
    std::optional<float> sunHalo;
    std::string texture;
    std::optional<float> textureIntensity;
    std::optional<float> textureYaw; // degrees
};

// What UNIT-7 sees while it starts (forge.hud.set_boot, assets/scripts/boot.lua), for one frame.
struct BootView {
    struct Row {
        std::string name, value;
        int state = 0;       // 0: settled, 1: working on it, 2: failed
        float fresh = 0.0f;  // 1: settled this moment .. 0
        bool typing = false; // its name is still being written
    };
    std::string name;     // whose eye it is
    std::vector<Row> rows;
    std::vector<float> cells; // memory; -1: not looked at, 0..1: being read, 2: nothing there
    float clock = 0.0f;   // seconds
    float dark = 1.0f;    // how much the screen hides of the world behind it
    float alpha = 1.0f;   // of everything on it
    float open = 1.0f;    // it comes up from one line
    float leave = 0.0f;   // it folds away
    float torn = 0.0f;    // bands jump sideways
    float power = -1.0f;  // percent; below 0: not there yet
    float hit = 0.0f;     // the figure has just jumped, 1 .. 0
    float fed = 0.0f;     // current arrives from outside
    float sent = 0.0f;    // ...and how many packets have come so far
    float voice = 0.0f;   // how loud KEEPER speaks now, 0..1
    float flash = 0.0f;   // the light of the first moment, over everything
};

// The book (map, body, things, store): what BOOK.view(page) returns. The script
// owns the words and the state; the host draws them and sends the actions back.
struct BookView {
    struct Count {
        std::string name;
        int have = 0;
        int of = 0; // most that can be carried (wallet) or needed (costs)
    };
    struct Row {
        std::string id, label, value, group, mark; // mark: "", "blue" or "amber"
        bool dim = false;
        bool fitted = false; // body page: lights that place
    };
    struct Detail {
        std::string title, maker, text, action, blocked;
        std::vector<Count> costs;
        std::vector<std::string> steps; // "[x] ", "[ ] " or plain, as the mission panel's
    };
    struct Sheet {
        std::string id, name;
    };
    struct Mark {
        std::string kind, label;
        float x = 0.0f, z = 0.0f;
    };
    struct You {
        float x = 0.0f, z = 0.0f, yaw = 0.0f; // yaw in degrees, 0 = north
    };
    std::string title, empty;
    std::vector<std::string> pages;
    std::vector<Count> wallet;
    std::vector<Row> rows;
    std::unordered_map<std::string, Detail> details;
    // map page only
    std::vector<Sheet> sheets;
    std::string sheet, fog;
    std::optional<You> you;
    std::vector<Mark> marks;
};

class ScriptEngine {
public:
    // Opens the VM with base libraries plus forge.log() and vec3.
    ScriptEngine();
    ~ScriptEngine();

    ScriptEngine(const ScriptEngine&) = delete;
    ScriptEngine& operator=(const ScriptEngine&) = delete;
    ScriptEngine(ScriptEngine&&) = delete;
    ScriptEngine& operator=(ScriptEngine&&) = delete;

    // Optional binding modules — call what the host actually has. The
    // referenced systems must outlive this ScriptEngine.
    // forge.physics: spawnBox/kick/position — VAULT's puzzle primitives.
    void bindPhysics(PhysicsWorld& physics);
    // forge.input: pressed("space"|"e"|letters|digits) — edge-triggered.
    void bindInput(const Input& input);
    // forge.audio: play(path, volume) — fire-and-forget.
    void bindAudio(Audio& audio);
    // forge.fx: burst(vec3, count) — scripted spark/dust bursts.
    void bindFx(fx::ParticleEmitter& emitter);
    // forge.nav: walking ways over the host's one grid. `ground` is the host's
    // look downward: the height of what is first hit between top and bottom.
    using GroundAt = std::function<std::optional<float>(float x, float z, float top, float bottom)>;
    void bindNav(nav::NavGrid& grid, GroundAt ground);

    // Fired when a script spawns a body, so the host can register it for
    // drawing. Kept as a hook because rendering is the HOST's business.
    std::function<void(BodyId body, glm::vec3 halfExtents)> onBoxSpawned;

    // Week 2 scene hooks: scripts address entities BY NAME; the host owns
    // what a name means (ECS lookup + collider sync). Set before bindScene().
    std::function<void(const std::string& name, glm::vec3 position)> onSetEntityPosition;
    std::function<glm::vec3(const std::string& name)> onGetEntityPosition;
    std::function<void(const std::string& name, glm::vec3 scale)> onSetEntityScale;
    // Colour language (week 9, master-prompt law: orange=interactable,
    // red=locked, green=solved). Scripts retint entities by swapping the
    // named texture; the host owns what texture names mean. This is the
    // affordable stand-in until HDR + emissive materials land.
    std::function<void(const std::string& name, const std::string& texture)> onSetEntityTexture;
    // Character/prop orientation (ADR-027): drone banking, eye tracking,
    // machinery. Euler degrees; the host applies it to the VISUAL transform
    // only — box colliders stay axis-aligned, so rotate colliderless parts.
    std::function<void(const std::string& name, glm::vec3 eulerDeg)> onSetEntityRotation;
    std::function<void(const std::string& name)> onDestroyEntity; // glass shatters
    // Rooms are Lua data (week 3): scripts spawn NAMED, textured, collidable
    // entities; the host owns meshes/textures/ECS. halfExtents 0 = no body.
    // mesh picks from the host's model registry (ADR-027); the empty string
    // means the unit cube, and unknown names fall back to it host-side.
    std::function<void(const std::string& name, glm::vec3 position, glm::vec3 scale,
                       glm::vec3 halfExtents, const std::string& texture, bool dynamic,
                       const std::string& mesh, const SpawnOptions& options)>
        onSpawnEntity;

    // ---- Upgrade pass seams (ADR-029) ------------------------------------
    // Emissive + tint: the REAL carrier of the colour language now that the
    // renderer has HDR + bloom. emissive is linear HDR radiance (> 1 blooms).
    std::function<void(const std::string& name, glm::vec3 emissive)> onSetEntityEmissive;
    std::function<void(const std::string& name, glm::vec3 tint)> onSetEntityTint;
    // forge.scene.setRoughness / setMetallic (ADR-033): one hook, the field
    // not being set is nullopt.
    std::function<void(const std::string& name, std::optional<float> roughness,
                       std::optional<float> metallic)>
        onSetEntityMaterial;
    std::function<bool(const std::string& name)> onEntityExists;
    // Body <-> name: raycasts return body ids; puzzles think in names. Also
    // retires the fragile "overlap a box and hope it is unambiguous" lookup.
    std::function<std::string(uint32_t body)> onBodyName;      // "" if unknown
    std::function<uint32_t(const std::string& name)> onBodyId; // 0 if none
    // ADR-031: is this name in the model registry (dressing that degrades
    // when an asset fails to import, instead of drawing the cube fallback)?
    std::function<bool(const std::string& model)> onHasModel;
    // Player seams: conveyors push, hazards read velocity, SPARK needs to
    // know what the glove holds (and can make it let go).
    std::function<void(glm::vec3 velocity)> onPushPlayer;
    std::function<glm::vec3()> onPlayerVelocity;
    std::function<bool()> onPlayerGrounded;
    // One frame of walking input in place of the keys (tests, cutscenes).
    std::function<void(glm::vec3 direction, bool jumpHeld, bool sprint)> onDrivePlayer;
    std::function<std::string()> onPlayerHolding; // entity name or ""
    std::function<void()> onPlayerDrop;
    // Local lights by id (the host picks the nearest N each frame), fog,
    // exposure, bloom — the per-room mood kit.
    std::function<void(const std::string& id, glm::vec3 position, glm::vec3 color, float radius)>
        onSetLight;
    std::function<void(const std::string& id)> onClearLight;
    std::function<void(glm::vec3 color, float density)> onSetFog;
    std::function<void(float exposure)> onSetExposure;
    std::function<void(float amount)> onSetGlitch; // forge.render.set_glitch
    std::function<void(float raw, float blur, float tone, float gain)> onSetEye; // ...set_eye
    std::function<void(float intensity)> onSetBloom;
    std::function<void(const SkyOptions& sky)> onSetSky; // ADR-030
    // forge.render.set_ambient (ADR-033): hemisphere ambient, linear HDR;
    // weight 0 = the renderer's key-derived default (what no args sends).
    std::function<void(glm::vec3 sky, glm::vec3 ground, float weight)> onSetAmbient;
    // forge.render.shade_box(id, min, max, ambient [, fade]) (ADR-038): a room the
    // location's ambient light reaches only by `ambient` (0..1).
    std::function<void(const std::string& id, glm::vec3 min, glm::vec3 max, float ambient,
                       float fade)>
        onShadeBox;
    // HUD: transient toasts ("DATA CORE 3/8") and named stat lines the host
    // shows on the pause/win screens. Camera shake for impacts.
    std::function<void(const std::string& text, float seconds)> onToast;
    std::function<void(const std::string& key, const std::string& value)> onSetStat;
    std::function<void(float amount)> onCameraShake;
    // Generic persistence (best time, cores): numbers by key in settings.ini.
    std::function<void(const std::string& key, double value)> onSaveValue;
    std::function<double(const std::string& key)> onLoadValue; // 0 if absent
    std::function<glm::vec3()> onPlayerPosition;
    // Respawn/checkpoint (week 6): scripts warp the player; the host owns the
    // character controller. Pairs with onPlayerPosition.
    std::function<void(glm::vec3 position)> onSetPlayerPosition;
    // Aim seam (week 12): eye position + look direction — the same ray the
    // glove uses. Powers SPARK's Go-There command and any aimed verb.
    std::function<std::pair<glm::vec3, glm::vec3>()> onPlayerLook;
    // Charged launch (week 12). The HOST owns the press-edge disambiguation
    // (a grab-press must never throw on release; a charge-press throws on
    // release): charge() reports seconds since a charge-press began, 0 when
    // idle. The SCRIPT owns the charge CURVE — it maps that time to a speed
    // via set_throw_speed (host clamps, and resets to the 11 m/s legacy tap
    // speed after every throw), keeping feel tuning hot-reloadable.
    std::function<float()> onPlayerCharge;
    std::function<void(float speed)> onSetThrowSpeed;
    // Run complete (week 6): the script fires this once the finale is cleared
    // so the host can raise the win screen. Host owns the menu/game state.
    std::function<void()> onWin;
    // Save seam (week 10): the script reports the furthest checkpoint; the
    // host persists it (settings.ini) and offers Continue on the title menu.
    // The SCRIPT owns what a checkpoint number means; the host just stores it.
    std::function<void(int checkpoint)> onSaveCheckpoint;
    // Save slots (ADR-035): the SCRIPT owns what a save holds (a text blob of
    // key=value lines from saveState()); the HOST owns where it lives (one
    // file per slot) and stamps it. Slot names are [a-z0-9_]{1,16}.
    //   forge.game.write_save(slot, text) -> bool
    //   forge.game.read_save(slot) -> string | nil
    //   forge.game.delete_save(slot) -> bool
    std::function<bool(const std::string& slot, const std::string& text)> onWriteSave;
    std::function<std::optional<std::string>(const std::string& slot)> onReadSave;
    std::function<bool(const std::string& slot)> onDeleteSave;
    // Per-room lighting pass (week 5): scripts set the key-light colour (rgb *
    // HDR intensity) and direction by room; the host owns the renderer. When
    // direction is the zero vector the host keeps its current direction.
    std::function<void(glm::vec3 color, glm::vec3 direction)> onSetLighting;
    // Objective hint line (week 7): the script owns WHAT the hint says (level
    // knowledge); the host owns drawing it on the HUD. Empty string clears.
    std::function<void(const std::string& text)> onSetHint;
    // Reticle seam (week 12): the crosshair answers back. mode "default"
    // blooms with value = charge01; mode "command" is the blue F-command
    // acknowledgment with value = intensity. The host owns the pixels.
    std::function<void(const std::string& mode, float value)> onSetReticle;
    // Skeletal animation (ADR-030): forge.anim.play(entity, clip[, opts]) ->
    // bool (false: no animator or unknown clip), forge.anim.clips(model) ->
    // list of clip names, forge.anim.time(entity) -> seconds, duration (nil
    // when the entity plays nothing).
    std::function<bool(const std::string& entity, const std::string& clip,
                       const AnimPlayOptions& options)>
        onAnimPlay;
    std::function<std::vector<std::string>(const std::string& model)> onAnimClips;
    std::function<std::optional<std::pair<float, float>>(const std::string& entity)> onAnimTime;
    // ---- Location/mission pass (ADR-031). The script owns the words and
    // when they show; the host owns the pixels. "" (or an empty title)
    // clears. set_mission lines starting "[x] " draw as done, "[ ] " open.
    std::function<void(const std::string& text)> onSetPrompt; // "E  Talk"
    std::function<void(const std::string& title, const std::vector<std::string>& lines)>
        onSetMission;
    // forge.hud.set_compass(on) and compass_marks({ {kind=, x=, z=, label=}, ... }):
    // the lands that want one; the host draws it.
    std::function<void(bool on)> onSetCompass;
    std::function<void(std::vector<BookView::Mark> marks)> onCompassMarks;
    // voiced: it is also heard, so the player may have turned the subtitle off.
    std::function<void(const std::string& speaker, const std::string& text, float seconds,
                       bool voiced)>
        onSay; // one subtitle line, bottom-centre
    // The camera for one frame, taken from the player (cutscenes; call it every frame),
    // and the black bars above and below, 0..1, which also hide the interface.
    std::function<void(glm::vec3 eye, glm::vec3 target, float fovDegrees)> onCameraShot;
    std::function<void(float amount)> onSetBars;
    std::function<void(float open)> onSetLids; // the player's own eyelids, 1 = wide open
    // Controls to show now, by action ("move", "jump"...): the host draws the keys or
    // buttons of the device in use. Empty: none.
    std::function<void(const std::vector<std::string>& actions)> onTeach;
    std::function<void(const std::vector<std::string>& lines)> onSetConsole; // in scenes only
    std::function<void(std::optional<BootView> view)> onSetBoot; // the same; nothing = off
    std::function<void(float alpha)> onSetFade;                       // 0..1 black over the scene
    std::function<bool()> onIsDev;                                    // FORGE_DEV set (dev tools)
    std::function<void(const std::string& page)> onOpenBook;          // forge.hud.open_book
    // Dev tools: forge.hud.book_key(name) and forge.hud.book_state() ("closed" or the page).
    std::function<void(const std::string& key)> onBookKey;
    std::function<std::string()> onBookState;
    std::function<void(float meters)> onSetViewDistance;              // camera far plane
    std::function<void(float yawDeg, float pitchDeg)> onSetPlayerYaw; // 0 = facing -z
    // forge.scene.setPosition/getPosition(name), forge.player.position(),
    // forge.render.set_light(color, dir), forge.hud.set_hint(text).
    void bindScene();

    // Protected load/run. Returns false (and logs) on failure; previously
    // loaded functions remain live. Calls onStart() if the script defines it.
    bool runFile(const std::string& path);
    bool runString(const std::string& code); // headless smoke / console use
    // Host queries of script state (ADR-037): evaluates one Lua expression,
    // protected. evalBool: true only if it ran and the value is truthy;
    // evalString: the value through tostring(), "" on error or nil.
    [[nodiscard]] bool evalBool(const std::string& expression);
    [[nodiscard]] std::string evalString(const std::string& expression);

    // Script modules (ADR-031): forge.include(path) runs another file into
    // the SAME state, protected (an error logs and returns false; the
    // including script carries on). Every path ever included is listed
    // here (unique, first-include order) so the host can watch it.
    [[nodiscard]] const std::vector<std::string>& includedFiles() const;

    // Calls the script's onUpdate(dt) if defined. Errors log ONCE per load
    // (not once per frame) and disable the hook until the next runFile.
    void update(float dtSeconds);

    // ---- The book. Every call is protected: a script error is logged.
    // bookMay: the global BOOK is there and BOOK.may() allows opening it.
    [[nodiscard]] bool bookMay();
    // BOOK.view(page); nullopt when it fails or gives no table.
    [[nodiscard]] std::optional<BookView> bookView(const std::string& page);
    // BOOK.act(action, id): what it returned ("" for nothing); nullopt when it fails.
    [[nodiscard]] std::optional<std::string> bookAct(const std::string& action,
                                                     const std::string& id);
    // Dev only: DBG.tick(dt), for test scripts while onUpdate stands still.
    void devTick(float dtSeconds);

    // Gives scripts a function of the host's own: "mob.move" becomes forge.mob.move
    // (ADR-046). An exception in it is logged, the script gets nil.
    void expose(const std::string& path, HostFunction function);
    // Calls a global script function, "NAME" or "TABLE.name"; nil if there is none. Protected.
    Value call(const std::string& path, const std::vector<Value>& arguments = {});

    // Expose a named integer to scripts (body handles, config).
    void setGlobal(const std::string& name, int64_t value);

private:
    struct Impl;
    std::unique_ptr<Impl> m_impl;
};

} // namespace forge
