// sandbox/src/Book.hpp
//
// The book: map, body, things and store, drawn as the drone's projection (thin
// blue-white light on dark glass). The scripts own the rules and the state
// (BOOK.view / BOOK.act); this owns the pixels, the selection and the map's
// pan and zoom. The host decides when it may open and stops the simulation
// while it is open.
#pragma once

#include "forge/scripting/ScriptEngine.hpp"

#include <imgui.h>

#include <array>
#include <cstdint>
#include <functional>
#include <map>
#include <string>
#include <unordered_map>
#include <vector>

namespace sandbox {

class GameUi;

class Book {
public:
    // The map's lines as last made: stamped again while nothing moves.
    struct Mesh {
        struct Batch {
            int vertices, indices;
        };
        std::vector<ImDrawVert> v;
        std::vector<uint16_t> i; // from their batch's first vertex
        std::vector<Batch> batches;
        const void* sheet = nullptr; // whose it is, if it may be used again
        std::array<float, 8> view{};
    };

    Book(forge::ScriptEngine& script, const GameUi& ui) : m_script(script), m_ui(ui) {}

    // Every <folder>/<sheet>.map, once.
    void loadMaps(const std::string& folder);
    std::function<void()> onPageSound;

    [[nodiscard]] bool isOpen() const { return m_open; }
    [[nodiscard]] const std::string& page() const { return m_page; }
    // "" opens the last page (or, when open, does nothing). False: the script refused.
    bool open(const std::string& page);
    void close() { m_open = false; }
    // A key while it is open: tab q e esc m i enter shift_enter up down left right p
    // space wheel_in wheel_out.
    void key(const std::string& name);
    void draw(ImDrawList* draw, ImVec2 display, float dt);

    // The map's CPU time (running mean), the lines' share the last time they were made
    // anew (not stamped), and how many pieces of line that was.
    [[nodiscard]] float mapMs() const { return m_mapMs; }
    [[nodiscard]] float redrawMs() const { return m_redrawMs; }
    [[nodiscard]] int mapDrawn() const { return m_mapDrawn; }

private:
    struct Rect {
        float x = 0.0f, y = 0.0f, w = 0.0f, h = 0.0f;
        [[nodiscard]] bool has(ImVec2 p) const {
            return p.x >= x && p.y >= y && p.x < x + w && p.y < y + h;
        }
    };
    enum class Line : uint8_t { Contour, Contour5, Cliff, Water, Wall, Rail, Path, Cable, Frame };
    struct Piece { // a run of line whose fog changes evenly, in sheet metres
        ImVec2 a, b;
        float fa, fb;  // how far seen at either end
        float along;   // metres of its polyline before it
        float from;    // metres from where the drawing starts
        Line kind;
    };
    struct Name {
        float x, z, size;
        std::string words;
    };
    struct Sheet {
        float x0 = 0, z0 = 0, x1 = 1, z1 = 1, cell = 6;
        bool turned = false;
        int cols = 1, rows = 1;
        std::vector<std::pair<Line, std::vector<ImVec2>>> lines; // world x, z
        std::vector<Name> names;
        // as drawn
        std::string fog;
        std::vector<Piece> pieces;
        bool built = false;
        ImVec2 origin{0, 0};
        float reach = 1.0f;
        float zoom = 1.0f;
        ImVec2 centre{-1.0f, -1.0f};

        [[nodiscard]] ImVec2 size() const {
            return turned ? ImVec2{z1 - z0, x1 - x0} : ImVec2{x1 - x0, z1 - z0};
        }
        [[nodiscard]] ImVec2 flat(float x, float z) const { // world -> sheet
            return turned ? ImVec2{z1 - z, x - x0} : ImVec2{x - x0, z - z0};
        }
        [[nodiscard]] ImVec2 world(ImVec2 s) const {
            return turned ? ImVec2{s.y + x0, z1 - s.x} : ImVec2{s.x + x0, s.y + z0};
        }
        [[nodiscard]] float seen(float x, float z) const; // 0..1, soft over a cell
    };
    struct Key {
        const char* keys; // separated by '|'
        const char* pad;
        std::string what;
    };

    [[nodiscard]] bool refresh();
    void turnTo(const std::string& page);
    void act(const std::string& action, const std::string& id);
    void step(int by); // next or previous page
    void move(int by); // selection up or down
    [[nodiscard]] std::vector<int> storeColumn(int column) const;
    [[nodiscard]] std::string selectedId() const;
    [[nodiscard]] const forge::BookView::Detail* detail(const std::string& id) const;

    // pieces of the pages
    void header(ImDrawList* d, const Rect& r);
    void footer(ImDrawList* d, const Rect& r, const std::vector<Key>& keys);
    void thingsPage(ImDrawList* d, const Rect& r);
    void bodyPage(ImDrawList* d, const Rect& r);
    void storePage(ImDrawList* d, const Rect& r);
    void mapPage(ImDrawList* d, const Rect& r);
    void figure(ImDrawList* d, const Rect& r);
    void list(ImDrawList* d, const Rect& r, const std::vector<int>& rows, bool groups,
              int column);
    void detailPanel(ImDrawList* d, const Rect& r);
    void glass(ImDrawList* d, const Rect& r, float bright = 1.0f) const;
    void drawSheet(ImDrawList* d, const Rect& r, Sheet& sheet);
    void drawMarks(ImDrawList* d, const Rect& r, const Sheet& sheet, float scale,
                   std::vector<Rect> taken); // taken: where words already are
    void zoomAt(Sheet& s, const Rect& r, ImVec2 at, float factor);
    void build(Sheet& s, const std::string& fog);

    // words
    [[nodiscard]] ImU32 ink(int r, int g, int b, float a) const;
    [[nodiscard]] float width(ImFont* f, float size, const std::string& s,
                              float gap = 0.0f) const;
    void put(ImDrawList* d, ImFont* f, float size, ImVec2 at, ImU32 colour, const std::string& s,
             float gap = 0.0f) const;
    // One line no wider than `most`: shrunk down to `least`, then cut with "...".
    float fitted(ImDrawList* d, ImFont* f, float size, float least, ImVec2 at, float most,
                 ImU32 colour, const std::string& s, float gap = 0.0f,
                 float align = 0.0f) const;
    [[nodiscard]] std::vector<std::string> wrap(ImFont* f, float size, const std::string& s,
                                                float most) const;
    // Wrapped into the box: shrunk down to `least`, then cut with "...". Returns the height.
    float paragraph(ImDrawList* d, ImFont* f, float size, float least, const Rect& box,
                    ImU32 colour, const std::string& s, bool centred = false) const;

    forge::ScriptEngine& m_script;
    const GameUi& m_ui;
    std::map<std::string, Sheet> m_sheets;
    forge::BookView m_view;
    std::string m_page = "map";
    bool m_open = false;
    float m_openT = 0.0f, m_pageT = 0.0f, m_alpha = 1.0f;
    float m_dt = 0.0f, m_time = 0.0f, m_drawT = 0.0f;
    std::string m_shownSheet;
    std::unordered_map<std::string, std::string> m_selected; // by page
    int m_column = 0, m_index = 0;                           // store
    float m_scroll[2] = {0.0f, 0.0f};
    bool m_follow = true; // scroll to the selection
    bool m_dragging = false;
    Rect m_mapRect;
    Mesh m_mesh;
    float m_mapMs = 0.0f, m_redrawMs = 0.0f;
    int m_mapDrawn = 0;
};

} // namespace sandbox
