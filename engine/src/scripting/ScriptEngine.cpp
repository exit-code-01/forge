// engine/src/scripting/ScriptEngine.cpp — the ONLY TU that includes Lua/sol2.
#include "forge/scripting/ScriptEngine.hpp"
#include "forge/audio/Audio.hpp"
#include "forge/core/Log.hpp"
#include "forge/fx/Particles.hpp"
#include "forge/nav/NavGrid.hpp"
#include "forge/physics/PhysicsWorld.hpp"
#include "forge/platform/Input.hpp"

#define SOL_ALL_SAFETIES_ON 1
#include <sol/sol.hpp>

#include <glm/geometric.hpp>

#include <algorithm>
#include <cmath>
#include <cctype>
#include <chrono>
#include <memory>
#include <optional>
#include <tuple>
#include <type_traits>
#include <utility>
#include <vector>

namespace forge {

namespace {

// Script-facing key names. Small on purpose: grows with real gameplay
// needs (VAULT's interact keys), not speculatively.
std::optional<Key> nameToKey(const std::string& name) {
    if (name == "space") {
        return Key::Space;
    }
    if (name == "shift") {
        return Key::LeftShift;
    }
    if (name == "ctrl") {
        return Key::LeftControl;
    }
    if (name.size() == 1) {
        const char c = name[0];
        if (c >= 'a' && c <= 'z') { // Key values mirror GLFW: 'A'..'Z'
            return static_cast<Key>(c - 'a' + static_cast<int>(Key::A));
        }
        if (c >= '0' && c <= '9') {
            return static_cast<Key>(c - '0' + static_cast<int>(Key::D0));
        }
    }
    return std::nullopt;
}

void logScriptError(const char* context, const sol::error& err) {
    FORGE_ERROR("script {}: {}", context, err.what());
}

// Readers for the book's tables: a missing or mistyped field is just empty.
std::string text(const sol::table& t, const char* key) {
    const sol::object o = t[key];
    if (o.get_type() == sol::type::string) {
        return o.as<std::string>();
    }
    if (o.get_type() == sol::type::number) {
        const double v = o.as<double>();
        return v == std::floor(v) ? std::to_string(static_cast<long long>(v)) : std::to_string(v);
    }
    return {};
}
float number(const sol::object& o) {
    return o.get_type() == sol::type::number ? static_cast<float>(o.as<double>()) : 0.0f;
}
bool truth(const sol::object& o) {
    return o.get_type() == sol::type::boolean && o.as<bool>();
}
template <class Fn> void each(const sol::table& t, const char* key, Fn&& fn) {
    const sol::object o = t[key];
    if (o.get_type() != sol::type::table) {
        return;
    }
    const sol::table list = o.as<sol::table>();
    for (std::size_t i = 1; i <= list.size(); ++i) {
        const sol::object item = list[i];
        fn(item);
    }
}
std::vector<BookView::Count> counts(const sol::table& t, const char* key) {
    std::vector<BookView::Count> out;
    each(t, key, [&](const sol::object& o) {
        if (o.get_type() == sol::type::table) {
            const sol::table c = o.as<sol::table>();
            const sol::object name = c[1];
            out.push_back({name.get_type() == sol::type::string ? name.as<std::string>() : "",
                           static_cast<int>(number(c[2])), static_cast<int>(number(c[3]))});
        }
    });
    return out;
}
// Lua <-> Value (ADR-046). Functions, threads and foreign userdata read as nil.
Value fromLua(const sol::object& o, int depth = 0) {
    switch (o.get_type()) {
    case sol::type::boolean:
        return Value(o.as<bool>());
    case sol::type::number:
        return Value(o.as<double>());
    case sol::type::string:
        return Value(o.as<std::string>());
    case sol::type::userdata:
        return o.is<glm::vec3>() ? Value(o.as<glm::vec3>()) : Value();
    case sol::type::table: {
        Table out;
        if (depth < 6) {
            const sol::table t = o.as<sol::table>();
            for (std::size_t i = 1, n = t.size(); i <= n; ++i) {
                out.list.push_back(fromLua(t[i].get<sol::object>(), depth + 1));
            }
            t.for_each([&](const sol::object& k, const sol::object& v) {
                if (k.get_type() == sol::type::string) {
                    out.fields[k.as<std::string>()] = fromLua(v, depth + 1);
                }
            });
        }
        return Value(std::move(out));
    }
    default:
        return {};
    }
}
sol::object toLua(sol::state_view lua, const Value& v) {
    if (const auto* b = std::get_if<bool>(&v.held)) {
        return sol::make_object(lua, *b);
    }
    if (const auto* d = std::get_if<double>(&v.held)) {
        return sol::make_object(lua, *d);
    }
    if (const auto* s = std::get_if<std::string>(&v.held)) {
        return sol::make_object(lua, *s);
    }
    if (const auto* p = std::get_if<glm::vec3>(&v.held)) {
        return sol::make_object(lua, *p);
    }
    if (std::holds_alternative<std::shared_ptr<Table>>(v.held)) {
        const Table& t = v.table();
        sol::table out = lua.create_table(static_cast<int>(t.list.size()),
                                          static_cast<int>(t.fields.size()));
        for (std::size_t i = 0; i < t.list.size(); ++i) {
            out[i + 1] = toLua(lua, t.list[i]);
        }
        for (const auto& [key, item] : t.fields) {
            out[key] = toLua(lua, item);
        }
        return out;
    }
    return sol::make_object(lua, sol::lua_nil);
}

// forge.<name>: the table of a module, made by whoever comes first (bind* or expose).
sol::table groupOf(sol::table& forge, const char* name) {
    const sol::object there = forge[name];
    return there.get_type() == sol::type::table ? there.as<sol::table>() : forge.create_named(name);
}

// BOOK[name], if BOOK is a table and that is a function.
sol::protected_function bookFunction(sol::state& lua, const char* name) {
    const sol::object book = lua["BOOK"];
    if (book.get_type() != sol::type::table) {
        return {};
    }
    const sol::object fn = book.as<sol::table>()[name];
    return fn.get_type() == sol::type::function ? fn.as<sol::protected_function>()
                                                : sol::protected_function{};
}

} // namespace

struct ScriptEngine::Impl {
    sol::state lua;
    sol::protected_function onUpdate;   // refreshed after every successful load
    bool updateBroken = false;          // latch: log a runtime error ONCE, not per frame
    std::vector<std::string> includes;  // unique, in first-include order
    std::vector<std::string> including; // the include stack (cycle guard)
};

ScriptEngine::ScriptEngine() : m_impl(std::make_unique<Impl>()) {
    sol::state& lua = m_impl->lua;
    lua.open_libraries(sol::lib::base, sol::lib::math, sol::lib::string, sol::lib::table,
                       sol::lib::coroutine);

    // vec3: scripts speak the same math the engine does.
    lua.new_usertype<glm::vec3>(
        "vec3", sol::call_constructor, sol::constructors<glm::vec3(float, float, float)>(), "x",
        &glm::vec3::x, "y", &glm::vec3::y, "z", &glm::vec3::z, sol::meta_function::addition,
        [](const glm::vec3& a, const glm::vec3& b) { return a + b; },
        sol::meta_function::subtraction,
        [](const glm::vec3& a, const glm::vec3& b) { return a - b; },
        sol::meta_function::multiplication, [](const glm::vec3& a, float k) { return a * k; },
        "length", [](const glm::vec3& a) { return glm::length(a); });
    // sol gives every usertype a __gc. Scripts make hundreds of vec3 per frame,
    // and Lua needs two whole collections to free an object that has one: the
    // garbage of each cycle counted as alive, so the heap DOUBLED every cycle
    // (minutes in, hundreds of MB) and running the finalizers froze a frame for
    // up to 0.4 s. A vec3 has nothing to destroy, so it needs none. (Lua looks
    // for __gc when an object gets its metatable: none exists yet here.)
    static_assert(std::is_trivially_destructible_v<glm::vec3>);
    if (luaL_getmetatable(lua, sol::usertype_traits<glm::vec3>::metatable().c_str()) ==
        LUA_TTABLE) {
        lua_pushnil(lua);
        lua_setfield(lua, -2, "__gc");
    }
    lua_pop(lua, 1);

    sol::table forge = lua.create_named_table("forge");
    forge.set_function("log", [](const std::string& message) { FORGE_INFO("[lua] {}", message); });

    // forge.include(path) -> bool (ADR-031): a script module, loaded into
    // this state like a second chunk of the caller. Protected: a broken
    // module logs and returns false instead of aborting the includer. A
    // file already on the include stack is refused (cycle).
    Impl* impl = m_impl.get();
    forge.set_function("include", [impl](const std::string& path) {
        for (const std::string& open : impl->including) {
            if (open == path) {
                FORGE_ERROR("script include {}: include cycle, skipped", path);
                return false;
            }
        }
        if (std::find(impl->includes.begin(), impl->includes.end(), path) == impl->includes.end()) {
            impl->includes.push_back(path); // watched even if this load fails
        }
        impl->including.push_back(path);
        const sol::protected_function_result result =
            impl->lua.safe_script_file(path, sol::script_pass_on_error);
        impl->including.pop_back();
        if (!result.valid()) {
            const sol::error err = result.get<sol::error>();
            FORGE_ERROR("script include {}: {}", path, err.what());
            return false;
        }
        FORGE_INFO("script include: {}", path);
        return true;
    });
}

void ScriptEngine::expose(const std::string& path, HostFunction function) {
    sol::state& lua = m_impl->lua;
    sol::table at = lua["forge"];
    std::string name = path;
    if (const auto dot = path.find('.'); dot != std::string::npos) {
        const std::string group = path.substr(0, dot);
        name = path.substr(dot + 1);
        at = groupOf(at, group.c_str());
    }
    at.set_function(name, [fn = std::move(function), path](sol::this_state state,
                                                           sol::variadic_args va) -> sol::object {
        Args args;
        args.values.reserve(va.size());
        for (const sol::stack_proxy& a : va) {
            args.values.push_back(fromLua(a.get<sol::object>()));
        }
        try {
            return toLua(state, fn(args));
        } catch (const std::exception& e) {
            FORGE_ERROR("forge.{}: {}", path, e.what());
            return sol::make_object(state, sol::lua_nil);
        }
    });
}

Value ScriptEngine::call(const std::string& path, const std::vector<Value>& arguments) {
    sol::state& lua = m_impl->lua;
    sol::object at;
    if (const auto dot = path.find('.'); dot != std::string::npos) {
        const sol::object table = lua[path.substr(0, dot)];
        if (table.get_type() != sol::type::table) {
            return {};
        }
        at = table.as<sol::table>()[path.substr(dot + 1)];
    } else {
        at = lua[path];
    }
    if (at.get_type() != sol::type::function) {
        return {};
    }
    std::vector<sol::object> args;
    args.reserve(arguments.size());
    for (const Value& v : arguments) {
        args.push_back(toLua(lua, v));
    }
    const sol::protected_function_result result =
        at.as<sol::protected_function>()(sol::as_args(args));
    if (!result.valid()) {
        const sol::error err = result.get<sol::error>();
        logScriptError(path.c_str(), err);
        return {};
    }
    return result.return_count() > 0 ? fromLua(result.get<sol::object>()) : Value();
}

const std::vector<std::string>& ScriptEngine::includedFiles() const { return m_impl->includes; }

ScriptEngine::~ScriptEngine() = default;

void ScriptEngine::bindPhysics(PhysicsWorld& physics) {
    sol::table forge = m_impl->lua["forge"];
    sol::table phys = groupOf(forge, "physics");

    // The VAULT primitives-to-be: spawn things, shove things, ask where
    // things are (pressure plates are "is a body's position inside my box").
    phys.set_function("spawnBox", [this, &physics](const glm::vec3& halfExtents,
                                                   const glm::vec3& position, bool dynamic,
                                                   float restitution) {
        const BodyId id = physics.addBox(
            halfExtents, position, dynamic ? BodyType::Dynamic : BodyType::Static, restitution);
        if (onBoxSpawned) {
            onBoxSpawned(id, halfExtents);
        }
        return id.value;
    });
    phys.set_function("kick", [&physics](uint32_t body, const glm::vec3& velocity) {
        physics.addLinearVelocity(BodyId{body}, velocity);
    });
    // set_velocity is ASSIGNMENT where kick is additive — kick can never zero
    // a body. Powers SPARK's catch snap (week 12): zero on contact, zero per
    // frame while carried, gentle release into a socket.
    phys.set_function("set_velocity", [&physics](uint32_t body, const glm::vec3& velocity) {
        physics.setLinearVelocity(BodyId{body}, velocity);
    });
    phys.set_function("position", [&physics](uint32_t body) {
        const glm::mat4 transform = physics.bodyTransform(BodyId{body});
        return glm::vec3(transform[3]);
    });
    // The pressure-plate primitive: ids of dynamic bodies in a region.
    phys.set_function("overlap", [&physics](const glm::vec3& center, const glm::vec3& half) {
        std::vector<uint32_t> ids;
        for (const BodyId id : physics.overlapBox(center, half)) {
            ids.push_back(id.value);
        }
        return sol::as_table(ids);
    });
    phys.set_function("velocity",
                      [&physics](uint32_t body) { return physics.linearVelocity(BodyId{body}); });
    // Returns (bodyId, distance) or nil: the laser line-of-sight query.
    // raycast(o, d, max, true) sees only static/kinematic bodies (the level).
    phys.set_function(
        "raycast",
        [&physics](const glm::vec3& origin, const glm::vec3& dir, float maxDist,
                   sol::optional<bool> staticOnly) -> std::optional<std::tuple<uint32_t, float>> {
            if (const auto hit =
                    physics.raycast(origin, dir, maxDist, staticOnly.value_or(false))) {
                return std::make_tuple(hit->body.value, hit->distance);
            }
            return std::nullopt;
        });
}

void ScriptEngine::bindInput(const Input& input) {
    sol::table forge = m_impl->lua["forge"];
    sol::table in = groupOf(forge, "input");
    // Edge-triggered by design: scripts poll once per frame in onUpdate,
    // which is exactly the latched-press contract Input already keeps.
    // "lmb"/"rmb" join the key names in week 12 (the charge verb).
    in.set_function("pressed", [&input](const std::string& name) {
        if (name == "lmb") {
            return input.wasMousePressed(MouseButton::Left);
        }
        if (name == "rmb") {
            return input.wasMousePressed(MouseButton::Right);
        }
        if (name == "mmb") {
            return input.wasMousePressed(MouseButton::Middle);
        }
        const auto key = nameToKey(name);
        if (!key) {
            FORGE_WARN("[lua] unknown key name '{}'", name);
            return false;
        }
        return input.wasKeyPressed(*key);
    });
    // Held-state polling (week 12): charge timers want "is it STILL down",
    // which the edge latch deliberately doesn't answer.
    in.set_function("down", [&input](const std::string& name) {
        if (name == "lmb") {
            return input.isMouseDown(MouseButton::Left);
        }
        if (name == "rmb") {
            return input.isMouseDown(MouseButton::Right);
        }
        if (name == "mmb") {
            return input.isMouseDown(MouseButton::Middle);
        }
        const auto key = nameToKey(name);
        if (!key) {
            FORGE_WARN("[lua] unknown key name '{}'", name);
            return false;
        }
        return input.isKeyDown(*key);
    });
}

void ScriptEngine::bindScene() {
    sol::table forge = m_impl->lua["forge"];
    sol::table sceneTable = groupOf(forge, "scene");
    sceneTable.set_function("setPosition", [this](const std::string& name, const glm::vec3& p) {
        if (onSetEntityPosition) {
            onSetEntityPosition(name, p);
        }
    });
    sceneTable.set_function("getPosition", [this](const std::string& name) {
        return onGetEntityPosition ? onGetEntityPosition(name) : glm::vec3(0.0f);
    });
    sceneTable.set_function("setScale", [this](const std::string& name, const glm::vec3& scale) {
        if (onSetEntityScale) {
            onSetEntityScale(name, scale);
        }
    });
    // forge.scene.setRotation(name, eulerDeg): character/prop orientation
    // (ADR-027). Visual transform only — colliders stay axis-aligned.
    sceneTable.set_function("setRotation",
                            [this](const std::string& name, const glm::vec3& eulerDeg) {
                                if (onSetEntityRotation) {
                                    onSetEntityRotation(name, eulerDeg);
                                }
                            });
    // forge.scene.setTexture(name, texture): the colour-language seam (week
    // 9) — doors flip red/green, plates orange/green. Texture names resolve
    // host-side; unknown names are ignored there.
    sceneTable.set_function("setTexture",
                            [this](const std::string& name, const std::string& texture) {
                                if (onSetEntityTexture) {
                                    onSetEntityTexture(name, texture);
                                }
                            });
    sceneTable.set_function("destroy", [this](const std::string& name) {
        if (onDestroyEntity) {
            onDestroyEntity(name);
        }
    });
    // spawn(..., dynamic[, mesh]): mesh is optional so every existing call
    // site keeps meaning "unit cube" (ADR-027 — the model registry seam).
    sceneTable.set_function(
        "spawn", [this](const std::string& name, const glm::vec3& position, const glm::vec3& scale,
                        const glm::vec3& halfExtents, const std::string& texture, bool dynamic,
                        sol::optional<std::string> mesh, sol::optional<sol::table> opts) {
            if (!onSpawnEntity) {
                return;
            }
            SpawnOptions options;
            if (opts) {
                options.kinematic = opts->get_or("kinematic", false);
                options.lockRotation = opts->get_or("lockRotation", false);
                options.friction = opts->get_or("friction", options.friction);
                options.density = opts->get_or("density", options.density);
                options.restitution = opts->get_or("restitution", options.restitution);
                options.yawDeg = opts->get_or("yaw", options.yawDeg);
                options.drawDistance = opts->get_or("draw_distance", options.drawDistance);
                options.span = opts->get_or("span", options.span);
                options.shadow = opts->get_or("shadow", options.shadow);
                if (const sol::optional<float> r = (*opts)["roughness"]) { // ADR-033
                    options.roughness = *r;
                }
                if (const sol::optional<float> m = (*opts)["metallic"]) {
                    options.metallic = *m;
                }
                const std::string collider = opts->get_or("collider", std::string("box"));
                options.meshCollider = collider == "mesh";
                if (collider != "box" && collider != "mesh") {
                    FORGE_WARN("spawn '{}': unknown collider '{}', using box", name, collider);
                }
            }
            onSpawnEntity(name, position, scale, halfExtents, texture, dynamic, mesh.value_or(""),
                          options);
        });
    // ---- Upgrade pass (ADR-029): emissive/tint, body<->name, existence.
    sceneTable.set_function("setEmissive", [this](const std::string& name, const glm::vec3& e) {
        if (onSetEntityEmissive) {
            onSetEntityEmissive(name, e);
        }
    });
    sceneTable.set_function("setTint", [this](const std::string& name, const glm::vec3& t) {
        if (onSetEntityTint) {
            onSetEntityTint(name, t);
        }
    });
    // setRoughness(name, r) / setMetallic(name, m), 0..1 (ADR-033): the
    // whole entity's surface response, in place of its materials' factors.
    sceneTable.set_function("setRoughness", [this](const std::string& name, float roughness) {
        if (onSetEntityMaterial) {
            onSetEntityMaterial(name, roughness, std::nullopt);
        }
    });
    sceneTable.set_function("setMetallic", [this](const std::string& name, float metallic) {
        if (onSetEntityMaterial) {
            onSetEntityMaterial(name, std::nullopt, metallic);
        }
    });
    sceneTable.set_function("exists", [this](const std::string& name) {
        return onEntityExists ? onEntityExists(name) : false;
    });
    sceneTable.set_function("bodyName", [this](uint32_t body) {
        return onBodyName ? onBodyName(body) : std::string();
    });
    sceneTable.set_function(
        "bodyId", [this](const std::string& name) { return onBodyId ? onBodyId(name) : 0U; });
    sceneTable.set_function("has_model", [this](const std::string& model) {
        return onHasModel ? onHasModel(model) : false;
    });
    sol::table playerTable = groupOf(forge, "player");
    playerTable.set_function(
        "position", [this]() { return onPlayerPosition ? onPlayerPosition() : glm::vec3(0.0f); });
    // forge.player.teleport(pos): respawn/checkpoint warp (week 6).
    playerTable.set_function("teleport", [this](const glm::vec3& position) {
        if (onSetPlayerPosition) {
            onSetPlayerPosition(position);
        }
    });
    // forge.player.look() -> eye, dir (week 12): the glove's own ray, now
    // script-visible. Two return values, Lua-style.
    playerTable.set_function("look", [this]() -> std::tuple<glm::vec3, glm::vec3> {
        if (onPlayerLook) {
            const auto [eye, dir] = onPlayerLook();
            return {eye, dir};
        }
        return {glm::vec3(0.0f), glm::vec3(0.0f, 0.0f, -1.0f)};
    });
    // forge.player.charge() -> seconds a charge-press has been held (0 =
    // idle); forge.player.set_throw_speed(v) -> the speed the NEXT release
    // throws at (host clamps, resets after the throw). Split per the seam
    // comment in ScriptEngine.hpp: host owns the edges, script owns the curve.
    playerTable.set_function("charge",
                             [this]() { return onPlayerCharge ? onPlayerCharge() : 0.0f; });
    playerTable.set_function("set_throw_speed", [this](float speed) {
        if (onSetThrowSpeed) {
            onSetThrowSpeed(speed);
        }
    });

    playerTable.set_function("push", [this](const glm::vec3& velocity) {
        if (onPushPlayer) {
            onPushPlayer(velocity);
        }
    });
    playerTable.set_function(
        "velocity", [this]() { return onPlayerVelocity ? onPlayerVelocity() : glm::vec3(0.0f); });
    // drive(direction, jump_held, sprint): walks for one frame as the keys would;
    // call it every frame. The jump fires when jump_held turns true.
    playerTable.set_function("drive", [this](const glm::vec3& direction, sol::optional<bool> jump,
                                             sol::optional<bool> sprint) {
        if (onDrivePlayer) {
            onDrivePlayer(direction, jump.value_or(false), sprint.value_or(false));
        }
    });
    playerTable.set_function("grounded",
                             [this]() { return onPlayerGrounded ? onPlayerGrounded() : true; });
    // holding() -> entity name, or nil when the glove is empty.
    playerTable.set_function("holding", [this]() -> sol::optional<std::string> {
        if (onPlayerHolding) {
            std::string name = onPlayerHolding();
            if (!name.empty()) {
                return name;
            }
        }
        return sol::nullopt;
    });
    playerTable.set_function("drop", [this]() {
        if (onPlayerDrop) {
            onPlayerDrop();
        }
    });
    // set_yaw(deg[, pitchDeg]): face a direction after a location change
    // (yaw 0 = -z; pitch defaults to level).
    playerTable.set_function("set_yaw", [this](float yawDeg, sol::optional<float> pitchDeg) {
        if (onSetPlayerYaw) {
            onSetPlayerYaw(yawDeg, pitchDeg.value_or(0.0f));
        }
    });

    // forge.game.win(): the script signals the run is complete; the host
    // raises the win screen (week 6). Game/menu state is the HOST's business.
    sol::table gameTable = groupOf(forge, "game");
    gameTable.set_function("win", [this]() {
        if (onWin) {
            onWin();
        }
    });
    // forge.game.save_checkpoint(n): persist run progress (week 10). The host
    // writes it to disk; on the next launch the title menu offers Continue.
    gameTable.set_function("save_checkpoint", [this](int checkpoint) {
        if (onSaveCheckpoint) {
            onSaveCheckpoint(checkpoint);
        }
    });

    // forge.game.save(key, number) / load(key): tiny persistent store (best
    // time, collectibles). Keys are [a-z0-9_]; the host owns the file.
    gameTable.set_function("save", [this](const std::string& key, double value) {
        if (onSaveValue) {
            onSaveValue(key, value);
        }
    });
    gameTable.set_function(
        "load", [this](const std::string& key) { return onLoadValue ? onLoadValue(key) : 0.0; });
    // Save slots (ADR-035): text blobs by slot name; the host owns the files.
    gameTable.set_function("write_save", [this](const std::string& slot, const std::string& text) {
        return onWriteSave ? onWriteSave(slot, text) : false;
    });
    gameTable.set_function("read_save",
                           [this](const std::string& slot) -> sol::optional<std::string> {
                               if (onReadSave) {
                                   if (auto text = onReadSave(slot)) {
                                       return std::move(*text);
                                   }
                               }
                               return sol::nullopt;
                           });
    gameTable.set_function("delete_save", [this](const std::string& slot) {
        return onDeleteSave ? onDeleteSave(slot) : false;
    });
    // forge.game.dev() -> bool: FORGE_DEV is set (dev-only verbs, ADR-031).
    gameTable.set_function("dev", [this]() { return onIsDev ? onIsDev() : false; });

    // forge.render.set_light(color[, dir]): per-room mood. dir defaults to the
    // zero vector -> host keeps its current key-light direction.
    sol::table renderTable = groupOf(forge, "render");
    renderTable.set_function("set_light",
                             [this](const glm::vec3& color, sol::optional<glm::vec3> dir) {
                                 if (onSetLighting) {
                                     onSetLighting(color, dir.value_or(glm::vec3(0.0f)));
                                 }
                             });

    // Local lights by id, fog, exposure, bloom (upgrade pass).
    renderTable.set_function("light", [this](const std::string& id, const glm::vec3& position,
                                             const glm::vec3& color, sol::optional<float> radius) {
        if (onSetLight) {
            onSetLight(id, position, color, radius.value_or(6.0f));
        }
    });
    renderTable.set_function("clear_light", [this](const std::string& id) {
        if (onClearLight) {
            onClearLight(id);
        }
    });
    renderTable.set_function("set_fog", [this](const glm::vec3& color, float density) {
        if (onSetFog) {
            onSetFog(color, density);
        }
    });
    renderTable.set_function("set_exposure", [this](float exposure) {
        if (onSetExposure) {
            onSetExposure(exposure);
        }
    });
    // set_glitch(amount 0..1): the player's eyes failing; stays until changed, 0 = off.
    renderTable.set_function("set_glitch", [this](float amount) {
        if (onSetGlitch) {
            onSetGlitch(amount);
        }
    });
    // set_eye(raw, blur, tone, gain): the same eyes starting (Renderer::setEye); set_eye() = off.
    renderTable.set_function("set_eye",
                             [this](sol::optional<float> raw, sol::optional<float> blur,
                                    sol::optional<float> tone, sol::optional<float> gain) {
                                 if (onSetEye) {
                                     onSetEye(raw.value_or(0.0f), blur.value_or(0.0f),
                                              tone.value_or(0.0f), gain.value_or(0.0f));
                                 }
                             });
    renderTable.set_function("set_bloom", [this](float intensity) {
        if (onSetBloom) {
            onSetBloom(intensity);
        }
    });
    // set_ambient([sky, ground[, weight]]) (ADR-033): hemisphere ambient,
    // linear HDR (sky = normals up, ground = normals down; ground defaults
    // to sky). weight 0..1 blends from the renderer's key-derived default
    // (0) to these colours (1, the default) for cross-fades. No arguments
    // restores the default.
    renderTable.set_function("shade_box", [this](const std::string& id, const glm::vec3& min,
                                                 const glm::vec3& max, float ambient,
                                                 sol::optional<float> fade) {
        if (onShadeBox) {
            onShadeBox(id, min, max, ambient, fade.value_or(1.0f));
        }
    });
    renderTable.set_function("set_ambient", [this](sol::optional<glm::vec3> sky,
                                                   sol::optional<glm::vec3> ground,
                                                   sol::optional<float> weight) {
        if (onSetAmbient) {
            if (sky) {
                onSetAmbient(*sky, ground.value_or(*sky), weight.value_or(1.0f));
            } else {
                onSetAmbient(glm::vec3(0.0f), glm::vec3(0.0f), 0.0f);
            }
        }
    });
    // set_view_distance(m): the camera far plane (outdoor locations, ADR-031).
    renderTable.set_function("set_view_distance", [this](float meters) {
        if (onSetViewDistance) {
            onSetViewDistance(meters);
        }
    });
    // set_sky([{zenith=, horizon=, ground=, sun_size=, sun_intensity=,
    // sun_halo=, texture=, texture_intensity=, texture_yaw=}]) — ADR-030.
    renderTable.set_function("set_sky", [this](sol::optional<sol::table> opts) {
        SkyOptions sky;
        if (opts) {
            const auto vec = [&](const char* key) -> std::optional<glm::vec3> {
                if (const sol::optional<glm::vec3> v = (*opts)[key]) {
                    return *v;
                }
                return std::nullopt;
            };
            const auto num = [&](const char* key) -> std::optional<float> {
                if (const sol::optional<float> v = (*opts)[key]) {
                    return *v;
                }
                return std::nullopt;
            };
            sky.zenith = vec("zenith");
            sky.horizon = vec("horizon");
            sky.ground = vec("ground");
            sky.sunSize = num("sun_size");
            sky.sunIntensity = num("sun_intensity");
            sky.sunHalo = num("sun_halo");
            sky.texture = opts->get_or("texture", std::string());
            sky.textureIntensity = num("texture_intensity");
            sky.textureYaw = num("texture_yaw");
        }
        if (onSetSky) {
            onSetSky(sky);
        }
    });
    sol::table cameraTable = groupOf(forge, "camera");
    cameraTable.set_function("shake", [this](float amount) {
        if (onCameraShake) {
            onCameraShake(amount);
        }
    });
    // shot(eye, target[, fov]): the camera is there for this frame (cutscenes).
    cameraTable.set_function(
        "shot", [this](const glm::vec3& eye, const glm::vec3& target, sol::optional<float> fov) {
            if (onCameraShot) {
                onCameraShot(eye, target, fov.value_or(50.0f));
            }
        });

    // forge.hud.set_hint(text): the per-room objective line (week 7). The
    // script decides the words; the host draws them. "" clears the hint.
    sol::table hudTable = groupOf(forge, "hud");
    hudTable.set_function("set_hint", [this](const std::string& text) {
        if (onSetHint) {
            onSetHint(text);
        }
    });
    hudTable.set_function("toast", [this](const std::string& text, sol::optional<float> seconds) {
        if (onToast) {
            onToast(text, seconds.value_or(2.5f));
        }
    });
    hudTable.set_function("set_stat", [this](const std::string& key, const std::string& value) {
        if (onSetStat) {
            onSetStat(key, value);
        }
    });
    // forge.hud.set_reticle(mode, value): crosshair answer-back (week 12).
    // "default" + charge01 blooms the ring; "command" + intensity flashes it
    // SPARK-blue while an F command is acknowledged.
    hudTable.set_function("set_reticle", [this](const std::string& mode, float value) {
        if (onSetReticle) {
            onSetReticle(mode, value);
        }
    });
    // ---- Location/mission pass (ADR-031): interact prompt, mission panel,
    // one subtitle line, a scene fade. Words are the script's; pixels ours.
    hudTable.set_function("set_prompt", [this](const std::string& text) {
        if (onSetPrompt) {
            onSetPrompt(text);
        }
    });
    hudTable.set_function("set_mission",
                          [this](const std::string& title, sol::optional<sol::table> lines) {
                              std::vector<std::string> out;
                              if (lines) {
                                  for (std::size_t i = 1; i <= lines->size(); ++i) {
                                      const sol::optional<std::string> line = (*lines)[i];
                                      if (line) {
                                          out.push_back(*line);
                                      }
                                  }
                              }
                              if (onSetMission) {
                                  onSetMission(title, out);
                              }
                          });
    hudTable.set_function("set_compass", [this](bool on) {
        if (onSetCompass) {
            onSetCompass(on);
        }
    });
    hudTable.set_function("compass_marks", [this](const sol::table& list) {
        std::vector<BookView::Mark> marks;
        for (std::size_t i = 1; i <= list.size(); ++i) {
            const sol::object o = list[i];
            if (o.get_type() == sol::type::table) {
                const sol::table k = o.as<sol::table>();
                marks.push_back(
                    {text(k, "kind"), text(k, "label"), number(k["x"]), number(k["z"])});
            }
        }
        if (onCompassMarks) {
            onCompassMarks(std::move(marks));
        }
    });
    hudTable.set_function("say", [this](const std::string& speaker, const std::string& text,
                                        sol::optional<float> seconds, sol::optional<bool> voiced) {
        if (onSay) {
            onSay(speaker, text, seconds.value_or(3.5f), voiced.value_or(false));
        }
    });
    // The book: a script opens it (at a capsule); the other two are for tests.
    hudTable.set_function("open_book", [this](const std::string& page) {
        if (onOpenBook) {
            onOpenBook(page);
        }
    });
    hudTable.set_function("book_key", [this](const std::string& key) {
        if (onBookKey) {
            onBookKey(key);
        }
    });
    hudTable.set_function("book_state", [this]() {
        return onBookState ? onBookState() : std::string{};
    });
    hudTable.set_function("set_bars", [this](float amount) {
        if (onSetBars) {
            onSetBars(amount);
        }
    });
    hudTable.set_function("set_lids", [this](float open) {
        if (onSetLids) {
            onSetLids(open);
        }
    });
    hudTable.set_function("set_console", [this](const sol::table& rows) {
        std::vector<std::string> lines;
        for (size_t i = 1; i <= rows.size(); ++i) {
            lines.push_back(rows.get<std::string>(i));
        }
        if (onSetConsole) {
            onSetConsole(lines);
        }
    });
    // set_boot{...}: what the eye shows while it starts, this frame (BootView); set_boot() = off.
    hudTable.set_function("set_boot", [this](sol::optional<sol::table> t) {
        if (!onSetBoot) {
            return;
        }
        if (!t) {
            onSetBoot(std::nullopt);
            return;
        }
        BootView v;
        v.name = text(*t, "name");
        const auto read = [&](const char* key, float& into) {
            const sol::object o = (*t)[key];
            into = o.get_type() == sol::type::number ? number(o) : into;
        };
        read("clock", v.clock);
        read("dark", v.dark);
        read("alpha", v.alpha);
        read("open", v.open);
        read("leave", v.leave);
        read("torn", v.torn);
        read("power", v.power);
        read("hit", v.hit);
        read("fed", v.fed);
        read("sent", v.sent);
        read("voice", v.voice);
        read("flash", v.flash);
        each(*t, "rows", [&](const sol::table& r) {
            v.rows.push_back({text(r, "name"), text(r, "value"),
                              static_cast<int>(number(r["state"])), number(r["fresh"]),
                              truth(r["typing"])});
        });
        if (const sol::object cells = (*t)["cells"]; cells.get_type() == sol::type::table) {
            const sol::table c = cells.as<sol::table>();
            for (std::size_t i = 1; i <= c.size(); ++i) {
                v.cells.push_back(number(c[i]));
            }
        }
        onSetBoot(std::move(v));
    });
    hudTable.set_function("teach", [this](const sol::table& names) {
        std::vector<std::string> actions;
        for (size_t i = 1; i <= names.size(); ++i) {
            actions.push_back(names.get<std::string>(i));
        }
        if (onTeach) {
            onTeach(actions);
        }
    });
    hudTable.set_function("set_fade", [this](float alpha) {
        if (onSetFade) {
            onSetFade(alpha);
        }
    });

    // ---- Skeletal animation (ADR-030). Entities spawned from an animated
    // model own an animator; the host resolves names.
    sol::table animTable = groupOf(forge, "anim");
    animTable.set_function("play", [this](const std::string& entity, const std::string& clip,
                                          sol::optional<sol::table> opts) {
        AnimPlayOptions options;
        if (opts) {
            options.loop = opts->get_or("loop", options.loop);
            options.speed = opts->get_or("speed", options.speed);
            options.fade = opts->get_or("fade", options.fade);
            options.restart = opts->get_or("restart", options.restart);
            options.inertial = opts->get_or("inertial", options.inertial);
        }
        return onAnimPlay ? onAnimPlay(entity, clip, options) : false;
    });
    animTable.set_function("clips", [this](const std::string& model) {
        return sol::as_table(onAnimClips ? onAnimClips(model) : std::vector<std::string>{});
    });
    animTable.set_function("time",
                           [this](const std::string& entity)
                               -> std::tuple<sol::optional<float>, sol::optional<float>> {
                               if (onAnimTime) {
                                   if (const auto t = onAnimTime(entity)) {
                                       return {t->first, t->second};
                                   }
                               }
                               return {sol::nullopt, sol::nullopt};
                           });
}

void ScriptEngine::bindNav(nav::NavGrid& grid, GroundAt ground) {
    sol::table forge = m_impl->lua["forge"];
    sol::table lib = forge.create_named("nav");
    const auto flat = [](float x, float z) { return glm::vec2(x, z); };

    // build{x0=, z0=, x1=, z1=, top=, bottom=, cell=, slope=, step=} -> ms
    lib.set_function("build", [&grid, ground = std::move(ground)](const sol::table& t) {
        nav::NavConfig cfg;
        cfg.min = {t.get_or("x0", 0.0f), t.get_or("z0", 0.0f)};
        cfg.max = {t.get_or("x1", 0.0f), t.get_or("z1", 0.0f)};
        cfg.cell = t.get_or("cell", cfg.cell);
        cfg.maxSlopeDeg = t.get_or("slope", cfg.maxSlopeDeg);
        cfg.maxStep = t.get_or("step", cfg.maxStep);
        const float top = t.get_or("top", 60.0f), bottom = t.get_or("bottom", -20.0f);
        const auto begin = std::chrono::steady_clock::now();
        grid.build(cfg, [&](float x, float z) { return ground(x, z, top, bottom); });
        const float ms =
            std::chrono::duration<float, std::milli>(std::chrono::steady_clock::now() - begin)
                .count();
        FORGE_INFO("nav build: {}x{} cells in {:.1f} ms", grid.cellsX(), grid.cellsZ(), ms);
        return ms;
    });
    lib.set_function("block_circle", [&grid, flat](float x, float z, float r) {
        grid.blockCircle(flat(x, z), r);
    });
    lib.set_function("block_box", [&grid, flat](float x, float z, float hx, float hz,
                                                sol::optional<float> yaw) {
        grid.blockBox(flat(x, z), flat(hx, hz), yaw.value_or(0.0f));
    });
    lib.set_function("open_box", [&grid, flat](float x, float z, float hx, float hz,
                                               sol::optional<float> yaw) {
        grid.openBox(flat(x, z), flat(hx, hz), yaw.value_or(0.0f));
    });
    lib.set_function("finish", [&grid]() { grid.finish(); });
    lib.set_function("path", [&grid](const glm::vec3& from, const glm::vec3& to,
                                     sol::optional<float> radius,
                                     sol::this_state s) -> sol::object {
        const std::vector<glm::vec3> way = grid.findPath(from, to, radius.value_or(0.35f));
        if (way.empty()) {
            return sol::make_object(s, sol::lua_nil);
        }
        return sol::make_object(s, sol::as_table(way));
    });
    lib.set_function("walkable", [&grid](const glm::vec3& p, sol::optional<float> r) {
        return grid.walkable(p, r.value_or(0.35f));
    });
    lib.set_function("line", [&grid](const glm::vec3& a, const glm::vec3& b,
                                     sol::optional<float> r) {
        return grid.lineWalkable(a, b, r.value_or(0.35f));
    });
    lib.set_function("nearest", [&grid](const glm::vec3& p, sol::optional<float> r,
                                        sol::optional<float> within) {
        return grid.nearest(p, r.value_or(0.35f), within.value_or(3.0f));
    });
    // random(p, rmin, rmax, r [, seed]): the same seed gives the same place.
    lib.set_function("random", [&grid, rolls = std::make_shared<uint32_t>(1u)](
                                   const glm::vec3& p, float rMin, float rMax,
                                   sol::optional<float> r, sol::optional<uint32_t> seed) {
        uint32_t own = seed.value_or(0u);
        return grid.randomNear(p, rMin, rMax, r.value_or(0.35f), seed ? own : *rolls);
    });
    lib.set_function("flow_to", [&grid](const glm::vec3& goal, float range,
                                        sol::optional<float> r) {
        grid.flowTo(goal, range, r.value_or(0.35f));
    });
    lib.set_function("flow_dir", [&grid](const glm::vec3& p, sol::optional<float> r) {
        return grid.flowDir(p, r.value_or(0.35f));
    });
    lib.set_function("height", [&grid](float x, float z) { return grid.height(x, z); });
}

void ScriptEngine::bindAudio(Audio& audio) {
    sol::table forge = m_impl->lua["forge"];
    sol::table aud = groupOf(forge, "audio");
    aud.set_function("play", [&audio](const std::string& path, sol::optional<float> volume,
                                      sol::optional<float> pitch) {
        audio.play(path, volume.value_or(1.0f), pitch.value_or(1.0f));
    });
    // Positional one-shot: attenuated + panned against the host's listener.
    aud.set_function("play_at", [&audio](const std::string& path, const glm::vec3& position,
                                         sol::optional<float> volume, sol::optional<float> pitch) {
        audio.playAt(path, position, volume.value_or(1.0f), pitch.value_or(1.0f));
    });
    // The one spoken line: everything else gets quieter while it lasts.
    aud.set_function("speak", [&audio](const std::string& path, sol::optional<float> volume) {
        return audio.speak(path, volume.value_or(1.0f));
    });
    aud.set_function("hush",
                     [&audio](sol::optional<float> fade) { audio.hush(fade.value_or(0.15f)); });
    aud.set_function("speaking", [&audio]() { return audio.speaking(); });
    // Persistent looping voices (ambient room tone, music bed). Returns an
    // integer handle scripts can revolume or stop; 0 means "not playing".
    aud.set_function("loop", [&audio](const std::string& path, sol::optional<float> volume) {
        return audio.playLoop(path, volume.value_or(1.0f)).value;
    });
    aud.set_function("set_volume", [&audio](uint32_t handle, float volume) {
        audio.setVolume(SoundHandle{handle}, volume);
    });
    aud.set_function("stop", [&audio](uint32_t handle) { audio.stop(SoundHandle{handle}); });
}

void ScriptEngine::bindFx(fx::ParticleEmitter& emitter) {
    sol::table forge = m_impl->lua["forge"];
    sol::table fxTable = groupOf(forge, "fx");
    // burst(origin, count[, color]): color is emissive HDR radiance.
    fxTable.set_function(
        "burst", [&emitter](const glm::vec3& origin, int count, sol::optional<glm::vec3> color) {
            if (color) {
                emitter.burst(origin, count, *color);
            } else {
                emitter.burst(origin, count);
            }
        });
}

bool ScriptEngine::runFile(const std::string& path) {
    const sol::protected_function_result result =
        m_impl->lua.safe_script_file(path, sol::script_pass_on_error);
    if (!result.valid()) {
        logScriptError("load",
                       result.get<sol::error>()); // old functions stay live — hot-reload safety
        return false;
    }
    m_impl->onUpdate = m_impl->lua["onUpdate"];
    m_impl->updateBroken = false;

    const sol::protected_function onStart = m_impl->lua["onStart"];
    if (onStart.valid()) {
        const sol::protected_function_result started = onStart();
        if (!started.valid()) {
            logScriptError("onStart", started.get<sol::error>());
        }
    }
    return true;
}

bool ScriptEngine::runString(const std::string& code) {
    const sol::protected_function_result result =
        m_impl->lua.safe_script(code, sol::script_pass_on_error);
    if (!result.valid()) {
        logScriptError("run", result.get<sol::error>());
        return false;
    }
    return true;
}

bool ScriptEngine::evalBool(const std::string& expression) {
    const sol::protected_function_result result =
        m_impl->lua.safe_script("return " + expression, sol::script_pass_on_error);
    if (!result.valid()) {
        logScriptError("eval", result.get<sol::error>());
        return false;
    }
    const sol::object value = result;
    return value.valid() && value.get_type() != sol::type::lua_nil &&
           !(value.is<bool>() && !value.as<bool>());
}

std::string ScriptEngine::evalString(const std::string& expression) {
    const sol::protected_function_result result =
        m_impl->lua.safe_script("return " + expression, sol::script_pass_on_error);
    if (!result.valid()) {
        logScriptError("eval", result.get<sol::error>());
        return {};
    }
    const sol::object value = result;
    if (!value.valid() || value.get_type() == sol::type::lua_nil) {
        return {};
    }
    const sol::protected_function toString = m_impl->lua["tostring"];
    const sol::protected_function_result text = toString(value);
    return text.valid() ? text.get<std::string>() : std::string{};
}

void ScriptEngine::update(float dtSeconds) {
    if (m_impl->updateBroken || !m_impl->onUpdate.valid()) {
        return;
    }
    const sol::protected_function_result result = m_impl->onUpdate(dtSeconds);
    if (!result.valid()) {
        logScriptError("onUpdate (hook disabled until next reload)", result.get<sol::error>());
        m_impl->updateBroken = true;
    }
}

bool ScriptEngine::bookMay() {
    const sol::protected_function may = bookFunction(m_impl->lua, "may");
    if (!may.valid()) {
        return false;
    }
    const sol::protected_function_result result = may();
    if (!result.valid()) {
        logScriptError("BOOK.may", result.get<sol::error>());
        return false;
    }
    const sol::object value = result;
    return value.valid() && value.get_type() != sol::type::lua_nil &&
           !(value.get_type() == sol::type::boolean && !value.as<bool>());
}

std::optional<BookView> ScriptEngine::bookView(const std::string& page) {
    const sol::protected_function view = bookFunction(m_impl->lua, "view");
    if (!view.valid()) {
        FORGE_ERROR("script BOOK.view: not a function");
        return std::nullopt;
    }
    const sol::protected_function_result result = view(page);
    if (!result.valid()) {
        logScriptError("BOOK.view", result.get<sol::error>());
        return std::nullopt;
    }
    if (result.get_type() != sol::type::table) {
        FORGE_ERROR("script BOOK.view('{}'): no table", page);
        return std::nullopt;
    }
    const sol::table t = result;
    BookView v;
    v.title = text(t, "title");
    v.empty = text(t, "empty");
    each(t, "pages", [&](const sol::object& o) {
        if (o.get_type() == sol::type::string) {
            v.pages.push_back(o.as<std::string>());
        }
    });
    v.wallet = counts(t, "wallet");
    each(t, "rows", [&](const sol::object& o) {
        if (o.get_type() != sol::type::table) {
            return;
        }
        const sol::table r = o.as<sol::table>();
        v.rows.push_back({text(r, "id"), text(r, "label"), text(r, "value"), text(r, "group"),
                          text(r, "mark"), truth(r["dim"]), truth(r["fitted"])});
    });
    if (const sol::object details = t["details"]; details.get_type() == sol::type::table) {
        for (const auto& [key, value] : details.as<sol::table>()) {
            if (key.get_type() != sol::type::string || value.get_type() != sol::type::table) {
                continue;
            }
            const sol::table d = value.as<sol::table>();
            std::vector<std::string> steps;
            each(d, "steps", [&](const sol::object& o) {
                if (o.get_type() == sol::type::string) {
                    steps.push_back(o.as<std::string>());
                }
            });
            v.details[key.as<std::string>()] = {text(d, "title"),   text(d, "maker"),
                                                text(d, "text"),    text(d, "action"),
                                                text(d, "blocked"), counts(d, "costs"),
                                                std::move(steps)};
        }
    }
    if (const sol::object map = t["map"]; map.get_type() == sol::type::table) {
        const sol::table m = map.as<sol::table>();
        v.sheet = text(m, "sheet");
        v.fog = text(m, "fog");
        each(m, "sheets", [&](const sol::object& o) {
            if (o.get_type() == sol::type::table) {
                const sol::table s = o.as<sol::table>();
                v.sheets.push_back({text(s, "id"), text(s, "name")});
            }
        });
        if (const sol::object you = m["you"]; you.get_type() == sol::type::table) {
            const sol::table y = you.as<sol::table>();
            v.you = BookView::You{number(y["x"]), number(y["z"]), number(y["yaw"])};
        }
        each(m, "marks", [&](const sol::object& o) {
            if (o.get_type() == sol::type::table) {
                const sol::table k = o.as<sol::table>();
                v.marks.push_back({text(k, "kind"), text(k, "label"), number(k["x"]),
                                   number(k["z"])});
            }
        });
    }
    return v;
}

std::optional<std::string> ScriptEngine::bookAct(const std::string& action,
                                                 const std::string& id) {
    const sol::protected_function act = bookFunction(m_impl->lua, "act");
    if (!act.valid()) {
        FORGE_ERROR("script BOOK.act: not a function");
        return std::nullopt;
    }
    const sol::protected_function_result result = act(action, id);
    if (!result.valid()) {
        logScriptError("BOOK.act", result.get<sol::error>());
        return std::nullopt;
    }
    return result.get_type() == sol::type::string ? result.get<std::string>() : std::string{};
}

void ScriptEngine::devTick(float dtSeconds) {
    const sol::object dbg = m_impl->lua["DBG"];
    if (dbg.get_type() != sol::type::table) {
        return;
    }
    const sol::object tick = dbg.as<sol::table>()["tick"];
    if (tick.get_type() != sol::type::function) {
        return;
    }
    const sol::protected_function_result result =
        tick.as<sol::protected_function>()(dtSeconds);
    if (!result.valid()) {
        logScriptError("DBG.tick", result.get<sol::error>());
    }
}

void ScriptEngine::setGlobal(const std::string& name, int64_t value) { m_impl->lua[name] = value; }

} // namespace forge
