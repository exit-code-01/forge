// sandbox/src/BookMap.cpp: the book's map. The sheets are vector lines read once
// from assets/maps; what has not been seen is left to the mist. Lines are written
// straight into the draw list, a few vertices a piece, so that fifteen thousand
// of them cost well under a millisecond.
#include "Book.hpp"

#include "GameUi.hpp"
#include "forge/core/Log.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <sstream>

namespace sandbox {

namespace {

constexpr float kDrawSeconds = 0.7f;

// Writes soft-edged lines into a mesh of its own, in batches small enough for
// 16-bit indices: thin lines are three rows of vertices, wide ones four.
class Pen {
public:
    Pen(Book::Mesh& mesh, float pixel)
        : m_mesh(mesh), m_px(pixel), m_uv(ImGui::GetFontTexUvWhitePixel()) {
        m_mesh.v.clear();
        m_mesh.i.clear();
        m_mesh.batches.clear();
    }

    void line(ImVec2 a, ImVec2 b, ImU32 ca, ImU32 cb, float width) {
        const float dx = b.x - a.x;
        const float dy = b.y - a.y;
        const float len2 = dx * dx + dy * dy;
        if (len2 < 1e-6f) {
            return;
        }
        const float inv = 1.0f / std::sqrt(len2);
        const float nx = -dy * inv;
        const float ny = dx * inv;
        const ImU32 za = ca & ~IM_COL32_A_MASK;
        const ImU32 zb = cb & ~IM_COL32_A_MASK;
        const bool thin = width <= 1.6f;
        const int across = thin ? 3 : 4;
        if (m_mesh.batches.empty() || m_mesh.batches.back().vertices > 60000) {
            m_mesh.batches.push_back({0, 0});
        }
        Book::Mesh::Batch& batch = m_mesh.batches.back();
        const auto base = static_cast<uint16_t>(batch.vertices);
        const auto v = [&](ImVec2 p, float off, ImU32 c) {
            m_mesh.v.push_back({{p.x + nx * off, p.y + ny * off}, m_uv, c});
        };
        if (thin) {
            const float out = std::max(width, m_px);
            v(a, out, za);
            v(a, 0.0f, ca);
            v(a, -out, za);
            v(b, out, zb);
            v(b, 0.0f, cb);
            v(b, -out, zb);
        } else {
            const float in = std::max(width - m_px, 0.0f) * 0.5f;
            const float out = in + m_px;
            v(a, out, za);
            v(a, in, ca);
            v(a, -in, ca);
            v(a, -out, za);
            v(b, out, zb);
            v(b, in, cb);
            v(b, -in, cb);
            v(b, -out, zb);
        }
        const size_t at = m_mesh.i.size();
        m_mesh.i.resize(at + static_cast<size_t>(across - 1) * 6);
        uint16_t* out = m_mesh.i.data() + at;
        for (int k = 0; k + 1 < across; ++k) {
            const int q[6] = {k, k + 1, k + across + 1, k, k + across + 1, k + across};
            for (const int n : q) {
                *out++ = static_cast<uint16_t>(base + n);
            }
        }
        batch.vertices += across * 2;
        batch.indices += (across - 1) * 6;
    }

private:
    Book::Mesh& m_mesh;
    float m_px;
    ImVec2 m_uv;
};

// The mesh onto the draw list, as it stands.
void stamp(ImDrawList* d, const Book::Mesh& mesh) {
    const ImDrawVert* v = mesh.v.data();
    const uint16_t* i = mesh.i.data();
    for (const Book::Mesh::Batch& b : mesh.batches) {
        d->PrimReserve(b.indices, b.vertices);
        const auto base = static_cast<ImDrawIdx>(d->_VtxCurrentIdx);
        std::memcpy(d->_VtxWritePtr, v, static_cast<size_t>(b.vertices) * sizeof(ImDrawVert));
        for (int k = 0; k < b.indices; ++k) {
            d->_IdxWritePtr[k] = static_cast<ImDrawIdx>(base + i[k]);
        }
        d->_VtxWritePtr += b.vertices;
        d->_IdxWritePtr += b.indices;
        d->_VtxCurrentIdx += static_cast<unsigned int>(b.vertices);
        v += b.vertices;
        i += b.indices;
    }
}

// A soft round of light: full in the middle, nothing at the edge.
void haze(ImDrawList* d, ImVec2 c, float radius, ImU32 colour) {
    constexpr int kSides = 14;
    static const auto turn = [] {
        std::array<ImVec2, kSides> t{};
        for (int i = 0; i < kSides; ++i) {
            const float a = 6.2831853f * static_cast<float>(i) / kSides;
            t[static_cast<size_t>(i)] = {std::cos(a), std::sin(a)};
        }
        return t;
    }();
    const ImVec2 uv = ImGui::GetFontTexUvWhitePixel();
    d->PrimReserve(kSides * 3, kSides + 1);
    const auto base = static_cast<ImDrawIdx>(d->_VtxCurrentIdx);
    d->PrimWriteVtx(c, uv, colour);
    for (const ImVec2& t : turn) {
        d->PrimWriteVtx({c.x + t.x * radius, c.y + t.y * radius}, uv, colour & ~IM_COL32_A_MASK);
    }
    for (int i = 0; i < kSides; ++i) {
        d->PrimWriteIdx(base);
        d->PrimWriteIdx(static_cast<ImDrawIdx>(base + 1 + i));
        d->PrimWriteIdx(static_cast<ImDrawIdx>(base + 1 + (i + 1) % kSides));
    }
}

void glyph(ImDrawList* d, const std::string& kind, ImVec2 p, ImU32 ink, ImU32 dark, float time) {
    if (kind == "tube" || kind == "tube_free") {
        const ImVec2 a{p.x - 4.5f, p.y - 7.5f};
        const ImVec2 b{p.x + 4.5f, p.y + 7.5f};
        d->AddRectFilled(a, b, kind == "tube" ? ink : dark, 4.5f);
        d->AddRect(a, b, ink, 4.5f, 0, 1.3f);
        if (kind == "tube") {
            d->AddLine({p.x - 2.5f, p.y - 2.0f}, {p.x + 2.5f, p.y - 2.0f}, dark, 1.2f);
        }
    } else if (kind == "body") {
        d->AddRectFilled({p.x - 5.5f, p.y - 5.0f}, {p.x + 5.5f, p.y + 5.0f}, dark, 2.0f);
        d->AddRect({p.x - 5.5f, p.y - 5.0f}, {p.x + 5.5f, p.y + 5.0f}, ink, 2.0f, 0, 1.3f);
        d->AddLine({p.x - 3.0f, p.y - 2.5f}, {p.x + 3.0f, p.y + 2.5f}, ink, 1.1f);
        d->AddLine({p.x + 3.0f, p.y - 2.5f}, {p.x - 3.0f, p.y + 2.5f}, ink, 1.1f);
    } else if (kind == "person") {
        d->AddCircleFilled(p, 6.5f, dark, 20);
        d->AddCircle(p, 6.5f, ink, 20, 1.3f);
        d->AddCircleFilled(p, 2.2f, ink, 12);
    } else if (kind == "pin") {
        d->AddLine(p, {p.x, p.y - 9.0f}, ink, 1.3f);
        d->AddQuadFilled({p.x, p.y - 17.0f}, {p.x + 4.5f, p.y - 12.0f}, {p.x, p.y - 7.0f},
                         {p.x - 4.5f, p.y - 12.0f}, ink);
        d->AddCircle(p, 2.5f, ink, 12, 1.0f);
    } else { // goal
        const float t = std::fmod(time * 0.8f, 1.0f);
        const ImU32 fade = (ink & ~IM_COL32_A_MASK) |
                           (static_cast<ImU32>(static_cast<float>(ink >> IM_COL32_A_SHIFT) *
                                               (1.0f - t) * 0.8f)
                            << IM_COL32_A_SHIFT);
        d->AddCircle(p, 7.0f + 12.0f * t, fade, 28, 1.2f);
        d->AddQuad({p.x, p.y - 7.0f}, {p.x + 7.0f, p.y}, {p.x, p.y + 7.0f}, {p.x - 7.0f, p.y},
                   ink, 1.5f);
        d->AddCircleFilled(p, 2.0f, ink, 10);
    }
}

const char* markName(const std::string& kind) {
    return kind == "tube"        ? "tube"
           : kind == "tube_free" ? "capsule, open"
           : kind == "body"      ? "your things"
           : kind == "person"    ? "someone"
           : kind == "pin"       ? "your pin"
                                 : "where to";
}

} // namespace

void Book::loadMaps(const std::string& folder) {
    namespace fs = std::filesystem;
    std::error_code ec;
    for (const auto& entry : fs::directory_iterator(folder, ec)) {
        if (entry.path().extension() != ".map") {
            continue;
        }
        std::ifstream in(entry.path());
        Sheet s;
        std::string id = entry.path().stem().string();
        std::string row;
        size_t segments = 0;
        while (std::getline(in, row)) {
            std::istringstream words(row);
            std::string word;
            words >> word;
            if (word == "sheet") {
                words >> id;
            } else if (word == "bounds") {
                words >> s.x0 >> s.z0 >> s.x1 >> s.z1;
            } else if (word == "turn") {
                int deg = 0;
                words >> deg;
                s.turned = deg == 90;
            } else if (word == "cell") {
                words >> s.cell;
            } else if (word == "line") {
                static const char* const kinds[] = {"contour", "contour5", "cliff",
                                                    "water",   "wall",     "rail",
                                                    "path",    "cable",    "frame"};
                std::string kind;
                words >> kind;
                Line k = Line::Contour;
                for (int i = 0; i < 9; ++i) {
                    if (kind == kinds[i]) {
                        k = static_cast<Line>(i);
                    }
                }
                std::vector<ImVec2> points;
                ImVec2 p;
                while (words >> p.x >> p.y) {
                    points.push_back(p);
                }
                if (points.size() > 1) {
                    segments += points.size() - 1;
                    s.lines.emplace_back(k, std::move(points));
                }
            } else if (word == "text") {
                Name n{};
                words >> n.x >> n.z >> n.size >> std::ws;
                std::getline(words, n.words);
                if (!n.words.empty() && n.words.back() == '\r') {
                    n.words.pop_back();
                }
                if (!n.words.empty()) {
                    s.names.push_back(std::move(n));
                }
            }
        }
        if (!(s.x1 > s.x0 && s.z1 > s.z0 && s.cell > 0.0f)) {
            FORGE_WARN("map {}: no usable bounds or cell, left out", entry.path().string());
            continue;
        }
        s.cols = std::max(static_cast<int>(std::ceil((s.x1 - s.x0) / s.cell)), 1);
        s.rows = std::max(static_cast<int>(std::ceil((s.z1 - s.z0) / s.cell)), 1);
        FORGE_INFO("map {}: {} segments, {} x {} cells", id, segments, s.cols, s.rows);
        m_sheets[id] = std::move(s);
    }
}

float Book::Sheet::seen(float x, float z) const {
    const float u = (x - x0) / cell - 0.5f;
    const float v = (z - z0) / cell - 0.5f;
    const int i = static_cast<int>(std::floor(u));
    const int j = static_cast<int>(std::floor(v));
    const float fu = u - static_cast<float>(i);
    const float fv = v - static_cast<float>(j);
    const auto at = [&](int c, int r) {
        c = std::clamp(c, 0, cols - 1);
        r = std::clamp(r, 0, rows - 1);
        const auto n = static_cast<size_t>(r) * static_cast<size_t>(cols) + static_cast<size_t>(c);
        return n < fog.size() && fog[n] == '1' ? 1.0f : 0.0f;
    };
    return (at(i, j) * (1 - fu) + at(i + 1, j) * fu) * (1 - fv) +
           (at(i, j + 1) * (1 - fu) + at(i + 1, j + 1) * fu) * fv;
}

void Book::build(Sheet& s, const std::string& fog) {
    s.fog = fog;
    s.built = true;
    s.pieces.clear();
    m_mesh.sheet = nullptr; // new fog: draw afresh
    std::vector<float> seen;
    for (const auto& [kind, points] : s.lines) {
        float along = 0.0f;
        for (size_t k = 0; k + 1 < points.size(); ++k) {
            const ImVec2 a = points[k];
            const ImVec2 b = points[k + 1];
            const float len = std::hypot(b.x - a.x, b.y - a.y);
            // Cut into steps of at most half a cell, so the fog's edge stays soft along it.
            const int n = std::max(static_cast<int>(std::ceil(len / (s.cell * 0.5f))), 1);
            seen.clear();
            for (int i = 0; i <= n; ++i) {
                const float t = static_cast<float>(i) / static_cast<float>(n);
                seen.push_back(kind == Line::Frame
                                   ? 1.0f
                                   : s.seen(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t));
            }
            const auto point = [&](int i) {
                const float t = static_cast<float>(i) / static_cast<float>(n);
                return s.flat(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t);
            };
            for (int i = 0; i < n;) {
                int j = i + 1;
                const float first = seen[static_cast<size_t>(i)];
                while (j < n && seen[static_cast<size_t>(j)] == first &&
                       seen[static_cast<size_t>(j) + 1] == first) {
                    ++j; // an even run stays one piece
                }
                const float last = seen[static_cast<size_t>(j)];
                if (first > 0.01f || last > 0.01f) {
                    s.pieces.push_back(
                        {point(i), point(j), first, last,
                         along + len * static_cast<float>(i) / static_cast<float>(n), 0.0f, kind});
                }
                i = j;
            }
            along += len;
        }
    }
}

void Book::zoomAt(Sheet& s, const Rect& r, ImVec2 at, float factor) {
    const ImVec2 size = s.size();
    const float fit = std::min(r.w / size.x, r.h / size.y) * 0.94f;
    const ImVec2 mid{r.x + r.w * 0.5f, r.y + r.h * 0.5f};
    const float before = fit * s.zoom;
    const ImVec2 under{s.centre.x + (at.x - mid.x) / before, s.centre.y + (at.y - mid.y) / before};
    s.zoom = std::clamp(s.zoom * factor, 1.0f, 6.0f);
    const float after = fit * s.zoom;
    s.centre = {under.x - (at.x - mid.x) / after, under.y - (at.y - mid.y) / after};
}

void Book::drawSheet(ImDrawList* d, const Rect& r, Sheet& s) {
    const ImVec2 size = s.size();
    const float fit = std::min(r.w / size.x, r.h / size.y) * 0.94f;
    const float scale = fit * s.zoom;
    // the sheet stays in view: centred while it is smaller, never dragged off
    const float hw = r.w * 0.5f / scale;
    const float hh = r.h * 0.5f / scale;
    s.centre.x = size.x <= 2.0f * hw ? size.x * 0.5f : std::clamp(s.centre.x, hw, size.x - hw);
    s.centre.y = size.y <= 2.0f * hh ? size.y * 0.5f : std::clamp(s.centre.y, hh, size.y - hh);
    const ImVec2 off{r.x + r.w * 0.5f - s.centre.x * scale, r.y + r.h * 0.5f - s.centre.y * scale};
    const auto screen = [&](ImVec2 p) { return ImVec2{off.x + p.x * scale, off.y + p.y * scale}; };

    // the mist over what nobody has seen
    const float gap = std::max(size.x, size.y) / 15.0f;
    for (float v = gap * 0.5f; v < size.y; v += gap) {
        for (float u = gap * 0.5f; u < size.x; u += gap) {
            // (scattered by a number of its own, so no grid shows)
            float phase = std::sin(u * 12.9898f + v * 78.233f) * 43758.5453f;
            phase = (phase - std::floor(phase)) * 6.28f;
            const ImVec2 drift{u + std::sin(m_time * 0.23f + phase * 7.0f) * gap * 0.55f,
                               v + std::cos(m_time * 0.19f + phase * 5.0f) * gap * 0.55f};
            const ImVec2 p = screen(drift);
            const float radius = gap * scale * (1.3f + 0.12f * phase);
            if (p.x + radius < r.x || p.x - radius > r.x + r.w || p.y + radius < r.y ||
                p.y - radius > r.y + r.h) {
                continue;
            }
            const ImVec2 w = s.world({u, v});
            const float hidden = 1.0f - s.seen(w.x, w.y);
            if (hidden <= 0.01f) {
                continue;
            }
            const float breathe = 0.7f + 0.3f * std::sin(m_time * 0.4f + phase * 11.0f);
            haze(d, p, radius, ink(110, 165, 235, 0.013f * hidden * breathe));
        }
    }

    // the frame: always there, with a tick every tenth
    const ImVec2 a = screen({0, 0});
    const ImVec2 b = screen(size);
    d->AddRect(a, b, ink(170, 205, 255, 0.20f));
    d->AddRect({a.x - 5.0f, a.y - 5.0f}, {b.x + 5.0f, b.y + 5.0f}, ink(170, 205, 255, 0.07f));
    for (int i = 1; i < 10; ++i) {
        const float t = static_cast<float>(i) / 10.0f;
        const float x = a.x + (b.x - a.x) * t;
        const float y = a.y + (b.y - a.y) * t;
        const ImU32 c = ink(170, 205, 255, 0.28f);
        d->AddLine({x, a.y}, {x, a.y + 5.0f}, c);
        d->AddLine({x, b.y}, {x, b.y - 5.0f}, c);
        d->AddLine({a.x, y}, {a.x + 5.0f, y}, c);
        d->AddLine({b.x, y}, {b.x - 5.0f, y}, c);
    }

    // the lines, coming outward from where you stand
    struct Style {
        int r, g, b;
        float a, width;
    };
    static constexpr Style kStyle[9] = {
        {150, 190, 240, 0.30f, 0.9f},  // contour
        {165, 205, 250, 0.52f, 1.15f}, // contour5
        {200, 225, 255, 0.78f, 1.5f},  // cliff
        {80, 160, 255, 0.90f, 1.5f},   // water
        {232, 243, 255, 0.95f, 2.1f},  // wall
        {190, 215, 250, 0.72f, 1.1f},  // rail
        {215, 232, 255, 0.82f, 1.3f},  // path
        {170, 205, 250, 0.60f, 0.9f},  // cable
        {170, 205, 255, 0.40f, 1.0f},  // frame
    };
    const float band = s.reach * 0.10f;
    const float front = m_drawT >= kDrawSeconds
                            ? s.reach * 3.0f
                            : (m_drawT / kDrawSeconds) * (s.reach + band);
    const float pixel = 1.0f / std::max(ImGui::GetIO().DisplayFramebufferScale.x, 0.5f);
    const float x0 = r.x - 8.0f;
    const float y0 = r.y - 8.0f;
    const float x1 = r.x + r.w + 8.0f;
    const float y1 = r.y + r.h + 8.0f;
    // While nothing moves, the lines of the last frame are stamped down again.
    const std::array<float, 8> view{off.x, off.y, scale, r.x, r.y, r.w, r.h, pixel};
    const bool still = m_drawT >= kDrawSeconds && m_alpha >= 1.0f;
    if (still && m_mesh.sheet == &s && m_mesh.view == view) {
        stamp(d, m_mesh);
    } else {
    const auto begun = std::chrono::steady_clock::now();
    int drawn = 0;
    Pen pen(m_mesh, pixel);
    for (const Piece& piece : s.pieces) {
        ImVec2 p = screen(piece.a);
        ImVec2 q = screen(piece.b);
        if ((p.x < x0 && q.x < x0) || (p.x > x1 && q.x > x1) || (p.y < y0 && q.y < y0) ||
            (p.y > y1 && q.y > y1)) {
            continue;
        }
        float show = 1.0f;
        float head = 0.0f;
        if (piece.from > front - band) {
            show = std::clamp((front - piece.from) / band, 0.0f, 1.0f);
            if (show <= 0.0f) {
                continue;
            }
            head = 1.0f - show; // the drawing head is bright
        }
        ++drawn;
        const Style& st = kStyle[static_cast<int>(piece.kind)];
        const float base = std::min(st.a * (1.0f + head), 1.0f) * show;
        const ImU32 ca = ink(st.r, st.g, st.b, base * piece.fa);
        const ImU32 cb = ink(st.r, st.g, st.b, base * piece.fb);
        const float dx = q.x - p.x;
        const float dy = q.y - p.y;
        const float len = std::sqrt(dx * dx + dy * dy);
        const float nx = len > 0.0f ? -dy / len : 0.0f;
        const float ny = len > 0.0f ? dx / len : 0.0f;
        const float along = piece.along * scale;
        // marks at even steps of screen length along the whole polyline
        const auto every = [&](float step, auto&& fn) {
            for (float t = std::ceil(along / step) * step - along; t < len; t += step) {
                fn(ImVec2{p.x + dx * t / len, p.y + dy * t / len});
            }
        };
        switch (piece.kind) {
        case Line::Path: // dashes
            for (float t = std::floor(along / 11.0f) * 11.0f - along; t < len; t += 11.0f) {
                const float from = std::max(t, 0.0f);
                const float to = std::min(t + 6.0f, len);
                if (to > from) {
                    pen.line({p.x + dx * from / len, p.y + dy * from / len},
                             {p.x + dx * to / len, p.y + dy * to / len}, ca, cb, st.width);
                }
            }
            break;
        case Line::Rail: // sleepers
            pen.line(p, q, ca, cb, st.width);
            every(8.0f, [&](ImVec2 m) {
                pen.line({m.x - nx * 3.5f, m.y - ny * 3.5f}, {m.x + nx * 3.5f, m.y + ny * 3.5f},
                         ca, ca, 1.0f);
            });
            break;
        case Line::Cliff: // teeth on the low side
            pen.line(p, q, ca, cb, st.width);
            every(7.0f, [&](ImVec2 m) {
                pen.line(m, {m.x + nx * 5.0f, m.y + ny * 5.0f}, ca, ca & 0x00FFFFFFu, 1.0f);
            });
            break;
        case Line::Cable: // hangers
            pen.line(p, q, ca, cb, st.width);
            every(24.0f, [&](ImVec2 m) {
                pen.line({m.x - 2.0f, m.y}, {m.x + 2.0f, m.y}, ca, ca, 3.2f);
            });
            break;
        case Line::Water:
            pen.line(p, q, ca & 0x40FFFFFFu, cb & 0x40FFFFFFu, 5.0f);
            pen.line(p, q, ca, cb, st.width);
            break;
        default:
            pen.line(p, q, ca, cb, st.width);
            break;
        }
    }
    stamp(d, m_mesh);
    m_mapDrawn = drawn;
    m_redrawMs =
        std::chrono::duration<float, std::milli>(std::chrono::steady_clock::now() - begun).count();
    m_mesh.sheet = still ? &s : nullptr;
    m_mesh.view = view;
    }

    // the names: on a shade of their own, and lifted clear of any sign on them
    std::vector<Rect> written;
    const float grow = std::pow(s.zoom, 0.35f);
    for (const Name& n : s.names) {
        const float shown = std::clamp(s.seen(n.x, n.z) * 2.0f - 0.4f, 0.0f, 1.0f) *
                            std::clamp((m_drawT - 0.2f) / 0.5f, 0.0f, 1.0f);
        if (shown <= 0.0f) {
            continue;
        }
        const float tall = std::clamp((7.0f + 2.5f * n.size) * grow, 8.0f, 34.0f); // size 1 to 3
        const ImVec2 at = screen(s.flat(n.x, n.z));
        const float w = width(m_ui.semibold(), tall, n.words, tall * 0.18f);
        ImVec2 p{at.x - w * 0.5f, at.y - tall * 0.5f};
        for (int again = 0; again < 2; ++again) {
            const auto lift = [&](float x, float z) {
                const ImVec2 q = screen(s.flat(x, z));
                if (q.x > p.x - 9.0f && q.x < p.x + w + 9.0f && q.y > p.y - 9.0f &&
                    q.y < p.y + tall + 9.0f) {
                    p.y = q.y - 12.0f - tall;
                }
            };
            for (const auto& m : m_view.marks) {
                lift(m.x, m.z);
            }
            if (m_view.you) {
                lift(m_view.you->x, m_view.you->z);
            }
        }
        written.push_back({p.x - 5.0f, p.y - 2.0f, w + 7.0f, tall + 4.0f});
        d->AddRectFilled({p.x - 5.0f, p.y - 2.0f}, {p.x + w + 2.0f, p.y + tall + 2.0f},
                         ink(0, 1, 2, 0.72f * shown), 3.0f);
        put(d, m_ui.semibold(), tall, p, ink(196, 220, 252, 0.78f * shown), n.words,
            tall * 0.18f);
    }
    drawMarks(d, r, s, scale, std::move(written));
}

void Book::drawMarks(ImDrawList* d, const Rect& r, const Sheet& s, float scale,
                     std::vector<Rect> taken) {
    const ImGuiIO& io = ImGui::GetIO();
    const ImVec2 off{r.x + r.w * 0.5f - s.centre.x * scale, r.y + r.h * 0.5f - s.centre.y * scale};
    const auto screen = [&](float x, float z) {
        const ImVec2 p = s.flat(x, z);
        return ImVec2{off.x + p.x * scale, off.y + p.y * scale};
    };
    const float appear = std::clamp((m_drawT - 0.25f) / 0.35f, 0.0f, 1.0f);
    const ImU32 dark = ink(0, 1, 3, 0.92f * appear);
    const auto label = [&](ImVec2 p, const std::string& words, bool force) {
        if (words.empty()) {
            return;
        }
        const float w = std::min(width(m_ui.regular(), 12.0f, words), 220.0f);
        const auto clear = [&](const Rect& b) {
            return std::none_of(taken.begin(), taken.end(), [&](const Rect& o) {
                return b.x < o.x + o.w && o.x < b.x + b.w && b.y < o.y + o.h && o.y < b.y + b.h;
            });
        };
        // right of the sign, else left, under or over it
        const Rect places[4] = {{p.x + 11.0f, p.y - 8.0f, w + 8.0f, 16.0f},
                                {p.x - 19.0f - w, p.y - 8.0f, w + 8.0f, 16.0f},
                                {p.x - w * 0.5f - 4.0f, p.y + 11.0f, w + 8.0f, 16.0f},
                                {p.x - w * 0.5f - 4.0f, p.y - 27.0f, w + 8.0f, 16.0f}};
        Rect box = places[0];
        const auto* found = std::find_if(std::begin(places), std::end(places), clear);
        if (found != std::end(places)) {
            box = *found;
        } else if (!force) {
            return;
        }
        taken.push_back(box);
        d->AddRectFilled({box.x, box.y}, {box.x + box.w, box.y + box.h},
                         ink(0, 1, 2, 0.80f * appear), 2.0f);
        fitted(d, m_ui.regular(), 12.0f, 10.0f, {box.x + 4.0f, box.y + 2.0f}, 220.0f,
               ink(232, 242, 255, 0.95f * appear), words);
    };
    // where to first, then people, then the rest
    const std::string* hover = nullptr;
    ImVec2 hoverAt{};
    for (const char* first : {"goal", "person", ""}) {
        for (const auto& m : m_view.marks) {
            const bool mine = *first != '\0' ? m.kind == first
                                             : m.kind != "goal" && m.kind != "person";
            if (!mine) {
                continue;
            }
            const ImVec2 p = screen(m.x, m.z);
            if (p.x < r.x || p.y < r.y || p.x > r.x + r.w || p.y > r.y + r.h) {
                continue;
            }
            glyph(d, m.kind, p, ink(178, 216, 255, appear), dark, m_time);
            taken.push_back({p.x - 8.0f, p.y - 8.0f, 16.0f, 16.0f});
            if (std::hypot(io.MousePos.x - p.x, io.MousePos.y - p.y) < 11.0f) {
                hover = &m.label;
                hoverAt = p;
            } else if (m.kind == "goal" || m.kind == "person" || s.zoom >= 2.0f) {
                label(p, m.label, false);
            }
        }
    }
    if (m_view.you) {
        const ImVec2 p = screen(m_view.you->x, m_view.you->z);
        const float yaw = m_view.you->yaw * 0.01745329f;
        ImVec2 f{std::sin(yaw), -std::cos(yaw)}; // world x, z
        if (s.turned) {
            f = {-f.y, f.x};
        }
        const ImVec2 side{-f.y, f.x};
        const auto at = [&](float ahead, float across) {
            return ImVec2{p.x + f.x * ahead + side.x * across, p.y + f.y * ahead + side.y * across};
        };
        haze(d, p, 24.0f + 3.0f * std::sin(m_time * 2.4f), ink(89, 173, 255, 0.55f * appear));
        d->AddQuadFilled(at(11, 0), at(-7, 7), at(-3, 0), at(-7, -7), ink(240, 248, 255, appear));
        d->AddQuad(at(11, 0), at(-7, 7), at(-3, 0), at(-7, -7), ink(89, 173, 255, appear), 1.2f);
    }
    if (hover != nullptr) {
        label(hoverAt, *hover, true);
    }
}

void Book::mapPage(ImDrawList* d, const Rect& r) {
    const auto start = std::chrono::steady_clock::now();
    const ImGuiIO& io = ImGui::GetIO();
    m_mapRect = r;
    glass(d, r);
    const auto found = m_sheets.find(m_view.sheet);
    Sheet* s = found == m_sheets.end() ? nullptr : &found->second;

    // the sheets' names
    struct Tab {
        Rect box;
        const forge::BookView::Sheet* sheet;
    };
    std::vector<Tab> tabs;
    float tx = r.x + 14.0f;
    for (const auto& sheet : m_view.sheets) {
        const float w =
            std::min(width(m_ui.semibold(), 12.0f, sheet.name, 2.4f), 230.0f) + 24.0f;
        tabs.push_back({{tx, r.y + 12.0f, w, 28.0f}, &sheet});
        tx += w + 6.0f;
    }
    bool overTab = false;
    for (const Tab& t : tabs) {
        overTab = overTab || t.box.has(io.MousePos);
    }

    if (s != nullptr) {
        if (!s->built || s->fog != m_view.fog) {
            build(*s, m_view.fog);
            s->origin = {-1.0f, -1.0f};
        }
        const ImVec2 size = s->size();
        const ImVec2 you =
            m_view.you ? s->flat(m_view.you->x, m_view.you->z) : ImVec2{size.x / 2, size.y / 2};
        if (s->centre.x < 0.0f) {
            s->centre = {size.x * 0.5f, size.y * 0.5f};
        }
        if (s->origin.x != you.x || s->origin.y != you.y) {
            s->origin = you;
            s->reach = 1.0f;
            for (Piece& p : s->pieces) {
                p.from = std::hypot((p.a.x + p.b.x) * 0.5f - you.x, (p.a.y + p.b.y) * 0.5f - you.y);
                s->reach = std::max(s->reach, p.from);
            }
        }
        if (m_shownSheet != m_view.sheet) {
            // It opens on what one has seen, not on a sheet full of mist.
            ImVec2 lo = size;
            ImVec2 hi{0.0f, 0.0f};
            for (size_t i = 0; i < s->fog.size(); ++i) {
                if (s->fog[i] != '1') {
                    continue;
                }
                const auto col = static_cast<float>(i % static_cast<size_t>(s->cols));
                const auto row = static_cast<float>(i / static_cast<size_t>(s->cols));
                const ImVec2 at =
                    s->flat(s->x0 + (col + 0.5f) * s->cell, s->z0 + (row + 0.5f) * s->cell);
                lo = {std::min(lo.x, at.x), std::min(lo.y, at.y)};
                hi = {std::max(hi.x, at.x), std::max(hi.y, at.y)};
            }
            if (hi.x > lo.x && hi.y > lo.y) {
                const float fit = std::min(r.w / size.x, r.h / size.y) * 0.94f;
                const float pad = 2.0f * s->cell;
                s->zoom = std::clamp(std::min(r.w / (fit * (hi.x - lo.x + pad)),
                                              r.h / (fit * (hi.y - lo.y + pad))),
                                     1.0f, 3.0f);
                s->centre = {(lo.x + hi.x) * 0.5f, (lo.y + hi.y) * 0.5f};
            }
            m_shownSheet = m_view.sheet;
            m_drawT = 0.0f;
        } else {
            m_drawT += m_dt;
        }

        // wheel, drag, keys
        const bool over = r.has(io.MousePos) && !overTab;
        if (over && io.MouseWheel != 0.0f) {
            zoomAt(*s, r, io.MousePos, std::pow(1.2f, io.MouseWheel));
        }
        if (over && ImGui::IsMouseClicked(0)) {
            m_dragging = true;
        }
        m_dragging = m_dragging && ImGui::IsMouseDown(0);
        const float scale = std::min(r.w / size.x, r.h / size.y) * 0.94f * s->zoom;
        if (m_dragging) {
            s->centre.x -= io.MouseDelta.x / scale;
            s->centre.y -= io.MouseDelta.y / scale;
        }
        const float pan = 520.0f * m_dt / scale;
        s->centre.x += pan * (static_cast<float>(ImGui::IsKeyDown(ImGuiKey_D)) -
                              static_cast<float>(ImGui::IsKeyDown(ImGuiKey_A)));
        s->centre.y += pan * (static_cast<float>(ImGui::IsKeyDown(ImGuiKey_S)) -
                              static_cast<float>(ImGui::IsKeyDown(ImGuiKey_W)));

        d->PushClipRect({r.x + 1.0f, r.y + 1.0f}, {r.x + r.w - 1.0f, r.y + r.h - 1.0f}, true);
        drawSheet(d, r, *s);
        d->PopClipRect();

        // north, and how far is how far
        const ImVec2 n{r.x + r.w - 32.0f, r.y + 34.0f};
        const ImVec2 up = s->turned ? ImVec2{1, 0} : ImVec2{0, -1};
        const ImVec2 sd{-up.y, up.x};
        d->AddCircle(n, 17.0f, ink(170, 205, 255, 0.25f), 32);
        d->AddTriangleFilled({n.x + up.x * 14, n.y + up.y * 14},
                             {n.x + sd.x * 4, n.y + sd.y * 4}, {n.x - sd.x * 4, n.y - sd.y * 4},
                             ink(232, 242, 255, 0.92f));
        d->AddTriangle({n.x - up.x * 14, n.y - up.y * 14}, {n.x + sd.x * 4, n.y + sd.y * 4},
                       {n.x - sd.x * 4, n.y - sd.y * 4}, ink(170, 205, 255, 0.45f), 1.0f);
        put(d, m_ui.semibold(), 10.0f, {n.x - 3.5f, n.y + 22.0f}, ink(232, 242, 255, 0.75f), "N");

        const float shown = std::min(r.w / size.x, r.h / size.y) * 0.94f * s->zoom;
        float metres = 1.0f;
        for (const float m : {2.0f, 5.0f, 10.0f, 20.0f, 50.0f, 100.0f, 200.0f, 500.0f, 1000.0f}) {
            if (m * shown <= 130.0f) {
                metres = m;
            }
        }
        const ImVec2 at{r.x + 18.0f, r.y + r.h - 20.0f};
        const float len = metres * shown;
        const ImU32 c = ink(210, 230, 255, 0.75f);
        d->AddLine(at, {at.x + len, at.y}, c);
        d->AddLine({at.x, at.y - 4}, {at.x, at.y + 4}, c);
        d->AddLine({at.x + len, at.y - 4}, {at.x + len, at.y + 4}, c);
        put(d, m_ui.regular(), 11.0f, {at.x + len + 8.0f, at.y - 7.0f}, c,
            std::to_string(static_cast<int>(metres)) + " m");
        char zoom[16];
        snprintf(zoom, sizeof zoom, "%.1fx", static_cast<double>(s->zoom));
        put(d, m_ui.semibold(), 11.0f, {at.x, at.y - 24.0f}, ink(170, 205, 255, 0.55f), zoom);

        // what the signs mean: those on this sheet
        std::vector<std::string> kinds;
        for (const auto& m : m_view.marks) {
            if (std::find(kinds.begin(), kinds.end(), m.kind) == kinds.end()) {
                kinds.push_back(m.kind);
            }
        }
        if (!kinds.empty()) {
            const float tall = 22.0f * static_cast<float>(kinds.size()) + 12.0f;
            const Rect key{r.x + r.w - 128.0f, r.y + r.h - tall - 10.0f, 118.0f, tall};
            d->AddRectFilled({key.x, key.y}, {key.x + key.w, key.y + key.h},
                             ink(0, 1, 2, 0.85f), 2.0f);
            d->AddRect({key.x, key.y}, {key.x + key.w, key.y + key.h}, ink(170, 205, 255, 0.14f),
                       2.0f);
            float y = key.y + 17.0f;
            for (const std::string& k : kinds) {
                glyph(d, k, {key.x + 16.0f, k == "pin" ? y + 8.0f : y}, ink(178, 216, 255, 0.95f),
                      ink(0, 1, 3, 0.95f), 0.0f);
                put(d, m_ui.regular(), 12.0f, {key.x + 32.0f, y - 7.0f},
                    ink(214, 229, 250, 0.75f), markName(k));
                y += 22.0f;
            }
        }
        if (over && ImGui::IsMouseClicked(1)) {
            key("p");
            return;
        }
    } else {
        paragraph(d, m_ui.regular(), 16.0f, 12.0f,
                  {r.x + r.w * 0.25f, r.y + r.h * 0.45f, r.w * 0.5f, r.h * 0.3f},
                  ink(214, 229, 250, 0.65f),
                  m_view.empty.empty() ? "No sheet of this place." : m_view.empty, true);
    }

    for (const Tab& t : tabs) {
        const bool on = t.sheet->id == m_view.sheet;
        const bool over = t.box.has(io.MousePos);
        const ImVec2 a{t.box.x, t.box.y};
        const ImVec2 b{t.box.x + t.box.w, t.box.y + t.box.h};
        d->AddRectFilled(a, b, ink(0, 1, 2, 0.88f), 2.0f);
        if (on) {
            d->AddRectFilled(a, b, ink(89, 173, 255, 0.10f), 2.0f);
        }
        d->AddRect(a, b, ink(160, 205, 255, on ? 0.75f : over ? 0.45f : 0.18f), 2.0f);
        fitted(d, m_ui.semibold(), 12.0f, 9.0f, {a.x + 12.0f, a.y + 8.0f}, t.box.w - 24.0f,
               ink(236, 244, 255, on ? 1.0f : 0.55f), t.sheet->name, 2.4f);
        if (over && !on && ImGui::IsMouseClicked(0)) {
            const std::string id = t.sheet->id; // (act replaces the view)
            m_dragging = false;
            act("sheet", id);
            break;
        }
    }
    const float ms = std::chrono::duration<float, std::milli>(std::chrono::steady_clock::now() -
                                                             start)
                         .count();
    m_mapMs = m_mapMs <= 0.0f ? ms : m_mapMs * 0.95f + ms * 0.05f;
}

} // namespace sandbox
