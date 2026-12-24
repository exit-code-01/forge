// engine/include/forge/world/World.hpp
//
// Open country (ADR-047): one ground from a picture of its heights, and what grows on it.
//
//   Ground    a square of height samples cut into tiles; each tile has four meshes, every one
//             with half the points of the one before, and skirts round its edge so that two
//             neighbours of different detail show no crack. Four surfaces blend on it by weight
//             (a material with MaterialDesc::ground). One height-field collider.
//   Scatter   many copies of few models: trees, bushes, grass, stones. Kept in cells; per frame
//             only the cells in reach and in view are walked, and every copy shows the model
//             that fits its distance (full, light, a picture of it, nothing).
//
// Neither is an entity: they cost the scene nothing, and nobody addresses a single fern.
// Both only ADD DrawItems to the frame's list; the renderer culls and batches as always.

#pragma once

#include "forge/physics/PhysicsWorld.hpp"
#include "forge/renderer/Model.hpp"
#include "forge/renderer/Renderer.hpp"

#include <glm/glm.hpp>

#include <cstdint>
#include <optional>
#include <map>
#include <string>
#include <utility>
#include <vector>

namespace forge::world {

// What the frame sees, for both.
struct Eye {
    glm::vec3 position{0.0f};
    glm::vec3 forward{0.0f, 0.0f, -1.0f};
    float coneCos = 0.5f; // half the angle that holds the picture's corners
    float coneSin = 0.866f;
    float farPlane = 500.0f;
    float detail = 1.0f; // 1 = as made; below it lighter models come sooner and small plants end sooner
    float shadowReach = 100.0f; // what casts within this stays, in view or not
};

class Ground {
public:
    struct Desc {
        std::string heights;    // 16-bit grey PNG, square; row 0 = the smallest z
        std::string cover;      // RGBA PNG, as large: shares of layers 0, 1, 2 (3 is the rest)
        glm::vec3 corner{0.0f}; // world place of sample (0, 0)
        float cell = 1.0f;      // metres between samples
        float low = 0.0f, high = 100.0f;         // what 0 and 65535 mean, metres over corner.y
        MaterialHandle material;                 // one with MaterialDesc::ground
        glm::vec3 levels{52.0f, 110.0f, 230.0f}; // where the 2nd, 3rd, 4th mesh takes over
    };
    // False (logged) when a picture is missing or no square. Uploads some 30 MB for 640 x 640.
    bool load(const Desc& desc, Renderer* renderer, PhysicsWorld& physics);
    [[nodiscard]] bool loaded() const { return m_count > 0; }
    [[nodiscard]] std::optional<float> height(float x, float z) const; // world; nullopt outside
    [[nodiscard]] glm::vec3 normal(float x, float z) const;
    // Share (0..1) of a cover channel 0..3 there (3 = A, free for the level).
    [[nodiscard]] float cover(float x, float z, int channel) const;
    void draw(const Eye& eye, std::vector<DrawItem>& out) const;

private:
    struct Tile {
        glm::vec3 center{0.0f};
        float radius = 0.0f;
        MeshHandle mesh[4];
    };
    [[nodiscard]] float at(int x, int z) const;
    Desc m_desc;
    int m_count = 0; // samples along a side
    std::vector<float> m_heights;
    std::vector<uint8_t> m_cover;
    std::vector<Tile> m_tiles;
    BodyId m_body{};
};

class Scatter {
public:
    struct Species {
        std::vector<const Model*> models;   // near to far
        std::vector<float> until;           // metres; the last = where it ends
        float shadow = 0.0f;                // casts one up to here, metres
        float lean = 0.0f;                  // 0 upright .. 1 square on the ground
        float trunk = 0.0f;                 // radius of its collider at scale 1; 0 = none
        float trunkHigh = 3.0f;
        float shrink = 0.0f;                // the last metres over which it sinks away (grass)
        glm::vec3 tintA{1.0f}, tintB{1.0f}; // each copy somewhere in between
        // A box for what lies (logs, rocks, roots), in the model's space at scale 1: half sizes
        // and middle. It turns, grows and leans with the copy. No half sizes = none.
        glm::vec3 box{0.0f}, boxAt{0.0f};
        std::string soft;        // what one walks through and brushes past: its name, else empty
        float softRadius = 0.0f; // how far from its middle one is in it, at scale 1
    };
    // The ground a box covers, for path finding.
    struct Footprint {
        float x = 0.0f, z = 0.0f, halfX = 0.0f, halfZ = 0.0f, yawDeg = 0.0f;
        glm::vec3 copy{0.0f}; // the copy's own place, as clear() measures it
    };
    struct Copy {
        uint16_t species = 0;
        uint16_t tint = 0; // 0..65535 between tintA and tintB
        float x = 0.0f, z = 0.0f, yaw = 0.0f, scale = 1.0f, sink = 0.0f;
    };
    static_assert(sizeof(Copy) == 24);
    static constexpr float kCell = 24.0f;

    // Copies as written by the generators: "FSC1", uint32 count, then Copy records, x and z
    // relative to `origin`.
    bool load(const std::string& path, const glm::vec3& origin, std::vector<Species> species,
              const Ground& ground, PhysicsWorld& physics);
    [[nodiscard]] size_t count() const { return m_placed.size(); }
    void draw(const Eye& eye, std::vector<DrawItem>& out) const;
    // Every trunk with a collider, for path finding: x, z, radius.
    [[nodiscard]] std::vector<glm::vec3> trunks() const;
    [[nodiscard]] std::vector<Footprint> boxes() const;
    // The name of the soft plant one stands in (a ball of `radius` round `at`), else empty.
    [[nodiscard]] std::string brush(const glm::vec3& at, float radius) const;
    // Takes away what stands within r (a felled tree). onlySpecies < 0: all. Returns how many.
    int clear(const glm::vec3& at, float r, int onlySpecies, PhysicsWorld& physics);

private:
    struct Placed {
        glm::mat4 model{1.0f};
        glm::vec3 tint{1.0f};
        glm::vec3 anchor{0.0f};
        float scale = 1.0f;
        uint16_t species = 0;
        bool gone = false;
        BodyId body{};
    };
    struct Cell {
        glm::vec3 lo{1e9f}, hi{-1e9f};
        std::vector<uint32_t> copies; // sorted by species
    };
    std::map<std::pair<int, int>, size_t> m_grid; // which of m_cells covers a square
    std::vector<Species> m_species;
    std::vector<std::vector<std::vector<DrawItem>>> m_parts; // species, level: its items
    std::vector<float> m_reach;                              // species: radius at scale 1
    std::vector<Placed> m_placed;
    std::vector<Cell> m_cells;
    float m_farthest = 0.0f;
};

} // namespace forge::world
