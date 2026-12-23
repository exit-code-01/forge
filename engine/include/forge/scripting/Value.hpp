// engine/include/forge/scripting/Value.hpp
//
// What passes between a script and a C++ function the HOST gives it (ADR-046).
// ScriptEngine's hooks (one std::function per verb) stay for what every game needs;
// a game's own systems - bodies, machines, a landscape - expose their verbs with
//     script.expose("mob.move", [&](const Args& a) -> Value { ... a.text(0) ... });
// and a script calls forge.mob.move(name, velocity). No Lua type reaches the host.

#pragma once

#include <glm/vec3.hpp>

#include <functional>
#include <memory>
#include <string>
#include <unordered_map>
#include <variant>
#include <vector>

namespace forge {

struct Table;

struct Value {
    std::variant<std::monostate, bool, double, std::string, glm::vec3, std::shared_ptr<Table>> held;

    Value() = default;
    Value(bool b) : held(b) {}
    Value(double d) : held(d) {}
    Value(float f) : held(static_cast<double>(f)) {}
    Value(int i) : held(static_cast<double>(i)) {}
    Value(uint32_t i) : held(static_cast<double>(i)) {}
    Value(const char* s) : held(std::string(s)) {}
    Value(std::string s) : held(std::move(s)) {}
    Value(glm::vec3 v) : held(v) {}
    Value(Table t);

    [[nodiscard]] bool none() const { return held.index() == 0; }
    // Each reads its kind, or gives back `otherwise`.
    [[nodiscard]] float number(float otherwise = 0.0f) const {
        const auto* d = std::get_if<double>(&held);
        return d != nullptr ? static_cast<float>(*d) : otherwise;
    }
    [[nodiscard]] bool truth(bool otherwise = false) const {
        const auto* b = std::get_if<bool>(&held);
        return b != nullptr ? *b : none() ? otherwise : true;
    }
    [[nodiscard]] std::string text(const std::string& otherwise = {}) const {
        const auto* s = std::get_if<std::string>(&held);
        return s != nullptr ? *s : otherwise;
    }
    [[nodiscard]] glm::vec3 vector(glm::vec3 otherwise = glm::vec3(0.0f)) const {
        const auto* v = std::get_if<glm::vec3>(&held);
        return v != nullptr ? *v : otherwise;
    }
    [[nodiscard]] const Table& table() const; // an empty one if it is none
};

struct Table {
    std::vector<Value> list; // [1], [2]...
    std::unordered_map<std::string, Value> fields;

    [[nodiscard]] const Value& operator[](const std::string& key) const {
        static const Value nothing;
        const auto it = fields.find(key);
        return it != fields.end() ? it->second : nothing;
    }
};

inline Value::Value(Table t) : held(std::make_shared<Table>(std::move(t))) {}
inline const Table& Value::table() const {
    static const Table empty;
    const auto* t = std::get_if<std::shared_ptr<Table>>(&held);
    return t != nullptr && *t ? **t : empty;
}

struct Args {
    std::vector<Value> values;

    [[nodiscard]] const Value& operator[](size_t i) const {
        static const Value nothing;
        return i < values.size() ? values[i] : nothing;
    }
    [[nodiscard]] size_t size() const { return values.size(); }
};

using HostFunction = std::function<Value(const Args&)>;

} // namespace forge
