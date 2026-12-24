// sandbox/src/BootScreen.cpp
#include "BootScreen.hpp"

#include <algorithm>
#include <array>
#include <cfloat>
#include <cmath>
#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace sandbox {

namespace {

using Stroke = std::vector<ImVec2>;

struct Digit {
    float width = 0.56f;
    std::vector<Stroke> strokes;
};

float hash(float a, float b) {
    const float s = std::sin(a * 12.9898f + b * 78.233f) * 43758.547f;
    return s - std::floor(s);
}

float smooth(float a, float b, float x) {
    const float u = std::clamp((x - a) / (b - a), 0.0f, 1.0f);
    return u * u * (3.0f - 2.0f * u);
}

ImU32 ink(int r, int g, int b, float alpha) {
    return IM_COL32(r, g, b, static_cast<int>(255.0f * std::clamp(alpha, 0.0f, 1.0f)));
}
// (The window's surface takes these numbers as light, not as sRGB: 116 looks like 180.)
ImU32 amber(float a) { return ink(255, 116, 18, a); }
ImU32 pale(float a) { return ink(255, 188, 96, a); }
ImU32 alarm(float a) { return ink(255, 24, 4, a); }

// A stroke with its corners rounded, as the letters of the game's name have them.
Stroke rounded(const Stroke& p) {
    constexpr float kRadius = 0.17f;
    Stroke out{p.front()};
    for (size_t k = 1; k + 1 < p.size(); ++k) {
        const auto toward = [&](ImVec2 from, ImVec2 to) {
            const float len = std::hypot(to.x - from.x, to.y - from.y);
            const float r = std::min(kRadius, len * 0.5f) / std::max(len, 1e-5f);
            return ImVec2{(to.x - from.x) * r, (to.y - from.y) * r};
        };
        const ImVec2 a = toward(p[k], p[k - 1]);
        const ImVec2 b = toward(p[k], p[k + 1]);
        for (int i = 0; i <= 7; ++i) {
            const float u = static_cast<float>(i) / 7.0f;
            const float x = (1.0f - u) * (1.0f - u);
            const float y = u * u;
            out.push_back({p[k].x + a.x * x + b.x * y, p[k].y + a.y * x + b.y * y});
        }
    }
    out.push_back(p.back());
    return out;
}

// The figures, in the hand of the game's name (GameUi.cpp, nameGlyphs): glowing tubes.
const std::array<Digit, 10>& digits() {
    static const std::array<Digit, 10> kDigits = [] {
        std::array<Digit, 10> d{{
            {0.56f, {{{0.28f, 0}, {0, 0}, {0, 1}, {0.56f, 1}, {0.56f, 0}, {0.28f, 0}}}},
            {0.20f, {{{0, 0}, {0.20f, 0}, {0.20f, 1}}}},
            {0.56f, {{{0, 0}, {0.56f, 0}, {0.56f, 0.5f}, {0, 0.5f}, {0, 1}, {0.56f, 1}}}},
            {0.56f, {{{0, 0}, {0.56f, 0}, {0.56f, 1}, {0, 1}}, {{0.14f, 0.5f}, {0.40f, 0.5f}}}},
            {0.56f, {{{0, 0}, {0, 0.60f}, {0.39f, 0.60f}}, {{0.56f, 0}, {0.56f, 1}}}},
            {0.56f, {{{0.56f, 0}, {0, 0}, {0, 0.5f}, {0.56f, 0.5f}, {0.56f, 1}, {0, 1}}}},
            {0.56f, {{{0.56f, 0}, {0, 0}, {0, 1}, {0.56f, 1}, {0.56f, 0.46f}, {0.17f, 0.46f}}}},
            {0.56f, {{{0, 0}, {0.56f, 0}, {0.56f, 1}}}},
            {0.56f,
             {{{0.28f, 0}, {0, 0}, {0, 1}, {0.56f, 1}, {0.56f, 0}, {0.28f, 0}},
              {{0.0f, 0.5f}, {0.56f, 0.5f}}}},
            {0.56f, {{{0, 1}, {0.56f, 1}, {0.56f, 0}, {0, 0}, {0, 0.54f}, {0.39f, 0.54f}}}},
        }};
        for (Digit& one : d) {
            for (Stroke& s : one.strokes) {
                s = rounded(s);
            }
        }
        return d;
    }();
    return kDigits;
}

// Light that fades to nothing: a round spot, and a band on both sides of a line.
void spot(ImDrawList* draw, ImVec2 c, float radius, ImU32 middle) {
    constexpr int kSides = 18;
    const ImVec2 low = draw->GetClipRectMin();
    const ImVec2 high = draw->GetClipRectMax();
    if (c.x + radius < low.x || c.x - radius > high.x || c.y + radius < low.y ||
        c.y - radius > high.y) {
        return;
    }
    const ImVec2 white = ImGui::GetFontTexUvWhitePixel();
    const ImU32 edge = middle & ~IM_COL32_A_MASK;
    draw->PrimReserve(kSides * 3, kSides + 1);
    const unsigned int first = draw->_VtxCurrentIdx;
    for (int i = 0; i < kSides; ++i) {
        draw->PrimWriteIdx(static_cast<ImDrawIdx>(first));
        draw->PrimWriteIdx(static_cast<ImDrawIdx>(first + 1 + i));
        draw->PrimWriteIdx(static_cast<ImDrawIdx>(first + 1 + (i + 1) % kSides));
    }
    draw->PrimWriteVtx(c, white, middle);
    for (int i = 0; i < kSides; ++i) {
        const float a = 6.2831853f * static_cast<float>(i) / kSides;
        draw->PrimWriteVtx({c.x + radius * std::cos(a), c.y + radius * std::sin(a)}, white, edge);
    }
}
void band(ImDrawList* draw, const Stroke& line, float half, ImU32 middle) {
    const ImVec2 white = ImGui::GetFontTexUvWhitePixel();
    const ImU32 edge = middle & ~IM_COL32_A_MASK;
    const int n = static_cast<int>(line.size());
    draw->PrimReserve((n - 1) * 12, n * 3);
    const unsigned int first = draw->_VtxCurrentIdx;
    for (int i = 0; i + 1 < n; ++i) {
        for (const int side : {0, 1}) {
            const unsigned int a = first + static_cast<unsigned int>(i * 3 + side);
            for (const unsigned int k : {a, a + 1, a + 4, a, a + 4, a + 3}) {
                draw->PrimWriteIdx(static_cast<ImDrawIdx>(k));
            }
        }
    }
    for (const ImVec2 p : line) {
        draw->PrimWriteVtx({p.x, p.y - half}, white, edge);
        draw->PrimWriteVtx(p, white, middle);
        draw->PrimWriteVtx({p.x, p.y + half}, white, edge);
    }
}

struct Painter {
    ImDrawList* draw = nullptr;
    ImVec2 all;
    const GameUi& ui;
    const forge::BootView& v;
    float shift = 0.0f; // sideways, of the torn band being drawn
    float alpha = 1.0f;

    [[nodiscard]] ImVec2 at(float x, float y) const { return {x + shift, y}; }

    void box(float x0, float y0, float x1, float y1, ImU32 c) const {
        draw->AddRectFilled(at(x0, y0), at(x1, y1), c);
    }

    // Capitals, tracked out. Returns where they end.
    float words(float x, float y, float size, const std::string& text, ImU32 c, float spacing,
                bool heavy) const {
        ImFont* font = heavy ? ui.semibold() : ui.regular();
        font = font != nullptr ? font : ImGui::GetFont();
        for (const char ch : text) {
            const char one[2] = {ch, '\0'};
            draw->AddText(font, size, at(x, y), c, one);
            x += font->CalcTextSizeA(size, FLT_MAX, 0.0f, one).x + spacing;
        }
        return x;
    }
    [[nodiscard]] float wide(float size, const std::string& text, float spacing, bool heavy) const {
        ImFont* font = heavy ? ui.semibold() : ui.regular();
        font = font != nullptr ? font : ImGui::GetFont();
        return font->CalcTextSizeA(size, FLT_MAX, 0.0f, text.c_str()).x +
               spacing * static_cast<float>(text.size());
    }

    // One glowing tube: a soft light round it, the colour, a pale middle.
    void tube(const Stroke& s, float x, float y, float tall, float heat) const {
        Stroke line;
        line.reserve(s.size());
        for (const ImVec2 p : s) {
            line.push_back(at(x + p.x * tall, y + p.y * tall));
        }
        const int n = static_cast<int>(line.size());
        const float thick = tall * 0.072f;
        const float step = tall * 0.085f; // the glow: soft spots along the whole stroke
        float left = 0.0f;
        for (size_t k = 1; k < line.size(); ++k) {
            const ImVec2 a = line[k - 1];
            const ImVec2 b = line[k];
            const float len = std::hypot(b.x - a.x, b.y - a.y);
            for (; left < len; left += step) {
                const float u = left / len;
                const ImVec2 c{a.x + (b.x - a.x) * u, a.y + (b.y - a.y) * u};
                spot(draw, c, tall * 0.36f, amber(0.020f * heat * alpha));
                spot(draw, c, tall * 0.13f, amber(0.085f * heat * alpha));
            }
            left -= len;
        }
        draw->AddPolyline(line.data(), n, amber((0.25f + 0.75f * heat) * alpha), 0, thick);
        draw->AddPolyline(line.data(), n, pale(0.85f * heat * alpha), 0, thick * 0.42f);
    }

    float number(int value, float x, float y, float tall, float heat) const {
        for (const char c : std::to_string(std::max(value, 0))) {
            const Digit& d = digits()[static_cast<size_t>(c - '0')];
            for (const Stroke& s : d.strokes) {
                tube(s, x, y, tall, heat);
            }
            x += (d.width + 0.30f) * tall;
        }
        return x;
    }

    void percent(float x, float y, float tall, float heat) const {
        tube({{0.62f, 0.0f}, {0.0f, 1.0f}}, x, y, tall, heat);
        for (const ImVec2 c : {ImVec2{0.12f, 0.17f}, ImVec2{0.50f, 0.83f}}) {
            Stroke ring;
            for (int i = 0; i <= 16; ++i) {
                const float a = 6.2831853f * static_cast<float>(i) / 16.0f;
                ring.push_back({c.x + 0.14f * std::cos(a), c.y + 0.14f * std::sin(a)});
            }
            tube(ring, x, y, tall, heat);
        }
    }

    void paint() const;
    void power(float left, float right) const;
    void rows(float left, float right) const;
    void memory(float left, float right) const;
    void voice() const;
};

// The main figure, and the bar that the current from outside fills.
void Painter::power(float left, float right) const {
    const float t = v.clock;
    const float shown = std::clamp(v.power, 0.0f, 100.0f);
    const float starved = 1.0f - smooth(5.0f, 30.0f, shown);
    // Hungry tubes flicker; fed ones only hum.
    const float tick = std::floor(t * 22.0f);
    float heat = 0.92f + 0.08f * std::sin(t * 31.0f);
    heat -= starved * 0.55f * smooth(0.45f, 1.0f, hash(tick, 3.0f));
    heat = std::max(heat + 0.5f * v.hit, 0.12f);
    const float x0 = left - 60.0f * v.leave;
    words(x0, 112.0f, 17.0f, "POWER", amber(0.80f * alpha), 5.0f, true);
    const float tall = std::min(142.0f, 0.158f * (right - left)); // (a 4:3 picture has less room)
    const float top = 298.0f - tall;
    const float end = number(static_cast<int>(shown + 0.5f), x0 + 7.0f, top, tall, heat);
    percent(end + 2.0f, top + tall * 0.56f, tall * 0.44f, heat * 0.9f);

    // The bar: cells that light one by one, the last of them unsure.
    const float y0 = 338.0f;
    const float y1 = 368.0f;
    constexpr int kCells = 48;
    const float step = (right - left) / static_cast<float>(kCells);
    const float full = shown / 100.0f * static_cast<float>(kCells);
    const float fold = 1.0f - v.leave;
    const float mid = 0.5f * (y0 + y1);
    const float half = 0.5f * (y1 - y0) * fold;
    for (int i = 0; i < kCells; ++i) {
        const float x = left + step * static_cast<float>(i);
        const float k = static_cast<float>(i);
        float on = std::clamp(full - k, 0.0f, 1.0f);
        if (on > 0.0f) {
            const float edge = std::clamp(1.0f - (full - k - 1.0f) / 3.0f, 0.0f, 1.0f);
            on *= 1.0f - edge * 0.65f * hash(tick, k) - starved * 0.35f * hash(tick, k + 50.0f);
        }
        box(x + 1.5f, mid - half, x + step - 1.5f, mid + half, amber(0.075f * alpha));
        if (on > 0.0f) {
            box(x - 1.0f, mid - half - 5.0f, x + step + 1.0f, mid + half + 5.0f,
                amber(0.10f * on * alpha));
            box(x + 1.5f, mid - half, x + step - 1.5f, mid + half, amber(0.92f * on * alpha));
        }
    }
    // What she sends: packets that come in from the left edge of the picture, run along
    // the bar and are swallowed where it ends.
    const float reach = left + std::max(full, 0.6f) * step;
    if (v.fed > 0.01f) {
        constexpr float kGap = 74.0f;
        const int count = static_cast<int>(reach / kGap) + 2;
        const float run = std::fmod(v.sent, 1.0f) * kGap;
        const float lane = std::floor(v.sent);
        for (int i = -1; i < count; ++i) {
            const float x = static_cast<float>(i) * kGap + run;
            const float id = static_cast<float>(i) - lane;
            const float len = 20.0f + 38.0f * hash(id, 7.0f);
            if (hash(id, 9.0f) < 0.22f) {
                continue;
            }
            const float a = std::max(x, 0.0f);
            const float b = std::min(x + len, reach);
            if (b > a) {
                box(a, mid - half * 0.36f - 3.0f, b, mid + half * 0.36f + 3.0f,
                    pale(0.16f * v.fed * alpha));
                box(a, mid - half * 0.36f, b, mid + half * 0.36f, pale(0.95f * v.fed * alpha));
            }
        }
    }
    const float glare = std::max(v.hit, 0.35f * v.fed);
    box(reach - 3.0f, mid - half - 9.0f * glare, reach + 2.0f, mid + half + 9.0f * glare,
        pale((0.35f + 0.6f * glare) * alpha));
}

void Painter::rows(float left, float right) const {
    constexpr float kSize = 19.0f;
    constexpr float kStep = 33.5f;
    const float value = left + 0.60f * (right - left);
    float y = 112.0f;
    int n = 0;
    for (const auto& r : v.rows) {
        ++n;
        const float off = v.leave * (70.0f + 26.0f * static_cast<float>(n));
        const float a = alpha * (1.0f - v.leave);
        if (r.fresh > 0.0f) { // it has just been settled
            box(left - 10.0f + off, y - 4.0f, right + off, y + kSize + 7.0f,
                amber(0.22f * r.fresh * a));
        }
        const float end = words(left + off, y, kSize, r.name, amber(0.95f * a), 2.6f, true);
        const bool lit = std::fmod(v.clock * 3.4f, 1.0f) < 0.55f;
        if (r.typing) {
            box(end + 2.0f, y + 2.0f, end + 12.0f, y + kSize, pale(0.9f * a));
        } else {
            for (float x = end + 8.0f; x < value - 12.0f + off; x += 9.0f) {
                box(x, y + 13.0f, x + 2.0f, y + 15.0f, amber(0.28f * a));
            }
        }
        if (r.state == 2) { // it failed: a block, so that it is seen from the couch
            const float w = wide(kSize, r.value, 2.6f, true);
            box(value - 7.0f + off, y - 2.0f, value + w + 5.0f + off, y + kSize + 4.0f,
                alarm((lit ? 0.95f : 0.30f) * a));
            words(value + off, y, kSize, r.value, lit ? ink(0, 0, 0, a) : alarm(a), 2.6f, true);
        } else if (!r.value.empty()) {
            const float stop = words(value + off, y, kSize, r.value,
                                     r.state == 1 ? amber(0.62f * a) : pale(0.96f * a), 2.6f,
                                     r.state == 0);
            if (r.state == 1 && lit) {
                box(stop + 2.0f, y + 2.0f, stop + 11.0f, y + kSize, amber(0.7f * a));
            }
        }
        y += kStep;
    }
}

// Fourteen cells; whatever was in them is gone. A hole keeps only its corners.
void Painter::memory(float left, float right) const {
    if (v.cells.empty()) {
        return;
    }
    const float n = static_cast<float>(v.cells.size());
    const float step = (right - left) / n;
    const float a = alpha * (1.0f - v.leave);
    const float y0 = 398.0f;
    const float y1 = 446.0f;
    for (size_t i = 0; i < v.cells.size(); ++i) {
        const float x0 = left + step * static_cast<float>(i) + 3.0f;
        const float x1 = x0 + step - 6.0f;
        const float c = v.cells[i]; // -1: not looked at yet, 0..1: being read, 2: nothing there
        if (c < 0.0f) {
            draw->AddRect(at(x0, y0), at(x1, y1), amber(0.30f * a), 0.0f, 0, 1.4f);
            continue;
        }
        if (c < 1.0f) { // the head is on it: what it reads is noise
            constexpr int kAcross = 6;
            constexpr int kDown = 5;
            const float w = (x1 - x0) / kAcross;
            const float h = (y1 - y0) / kDown;
            for (int k = 0; k < kAcross * kDown; ++k) {
                const float x = x0 + w * static_cast<float>(k % kAcross);
                const float y = y0 + h * static_cast<float>(k / kAcross);
                const float s = hash(std::floor(v.clock * 26.0f) + static_cast<float>(i) * 3.1f,
                                     static_cast<float>(k));
                if (s > 0.25f + 0.6f * c) {
                    box(x + 1.0f, y + 1.0f, x + w - 1.0f, y + h - 1.0f, pale(0.85f * s * a));
                }
            }
            const float head = x0 + (x1 - x0) * c;
            box(head - 1.5f, y0 - 9.0f, head + 1.5f, y1 + 9.0f, pale(0.95f * a));
            continue;
        }
        const float worn = 0.34f + 0.12f * hash(std::floor(v.clock * 3.0f), static_cast<float>(i));
        for (const float x : {x0, x1}) {
            const float in = x == x0 ? 9.0f : -9.0f;
            for (const float y : {y0, y1}) {
                const float up = y == y0 ? 9.0f : -9.0f;
                draw->AddLine(at(x, y), at(x + in, y), amber(worn * a), 1.6f);
                draw->AddLine(at(x, y), at(x, y + up), amber(worn * a), 1.6f);
            }
        }
    }
}

// KEEPER's voice: one line across the whole picture. It breathes when she is silent.
void Painter::voice() const {
    const float mid = 520.0f;
    const float t = v.clock;
    const float loud = std::clamp(v.voice, 0.0f, 1.0f);
    const float tall = (2.2f + 1.6f * std::sin(t * 1.9f) + 50.0f * loud) * (1.0f - v.leave);
    constexpr int kPoints = 360;
    Stroke line;
    line.reserve(kPoints + 1);
    for (int i = 0; i <= kPoints; ++i) {
        const float u = static_cast<float>(i) / static_cast<float>(kPoints);
        const float x = u * all.x;
        const float w = (u - 0.5f) * 2.0f;
        const float body = std::exp(-w * w * 4.5f);
        const float y = std::sin(x * 0.050f - t * 11.0f) * 0.55f +
                        std::sin(x * 0.113f + t * 17.0f) * 0.30f * (0.4f + loud) +
                        std::sin(x * 0.021f + t * 4.0f) * 0.45f +
                        std::sin(x * 0.21f - t * 43.0f) * 0.24f * loud;
        line.push_back(at(x, mid + y * body * tall));
    }
    const int n = static_cast<int>(line.size());
    band(draw, line, 30.0f + 34.0f * loud, amber((0.045f + 0.075f * loud) * alpha));
    band(draw, line, 9.0f, amber((0.12f + 0.22f * loud) * alpha));
    draw->AddPolyline(line.data(), n, amber((0.55f + 0.45f * loud) * alpha), 0, 2.4f);
    draw->AddPolyline(line.data(), n, pale(0.8f * loud * alpha), 0, 1.3f);
}

void Painter::paint() const {
    const float margin = std::max(all.x * 0.075f, 58.0f);
    const float left = margin;
    const float right = all.x - margin;
    const float middle = left + 0.47f * (right - left);
    // Whose eye this is, on a line that is measured out again and again.
    words(left, 56.0f, 24.0f, v.name, pale(0.95f * alpha), 5.0f, true);
    const float from = left + wide(24.0f, v.name, 5.0f, true) + 16.0f;
    box(from, 70.0f, right, 71.4f, amber(0.42f * alpha * (1.0f - v.leave)));
    const float run = std::fmod(v.clock * 0.55f, 1.0f);
    box(from + (right - from) * run - 26.0f, 69.0f, from + (right - from) * run, 72.4f,
        pale(0.9f * alpha * (1.0f - v.leave)));
    if (v.power >= 0.0f) {
        power(left, right);
    }
    rows(middle, right);
    memory(left, right);
    voice();
}

} // namespace

void drawBootScreen(ImDrawList* draw, ImVec2 all, const GameUi& ui, const forge::BootView& v) {
    const float dark = std::clamp(v.dark, 0.0f, 1.0f);
    if (dark > 0.0f) {
        draw->AddRectFilled({0.0f, 0.0f}, all, ink(0, 0, 0, dark));
    }
    // It comes up like a tube: a line that runs out to both sides, then opens.
    const float wide = smooth(0.0f, 0.45f, v.open);
    const float tall = smooth(0.40f, 1.0f, v.open);
    if (v.open < 0.999f) {
        const float h = 2.0f + 0.5f * all.y * tall;
        const float w = 0.5f * all.x * wide;
        const ImVec2 c{0.5f * all.x, 0.5f * all.y};
        const float glare = 1.0f - tall;
        draw->AddRectFilled({c.x - w, c.y - h}, {c.x + w, c.y + h}, amber(0.30f * glare * glare));
        for (const float y : {c.y - h, c.y + h}) {
            draw->AddRectFilled({c.x - w, y - 5.0f}, {c.x + w, y + 5.0f}, amber(0.35f * glare));
            draw->AddRectFilled({c.x - w, y - 1.5f}, {c.x + w, y + 1.5f}, pale(glare));
        }
        draw->PushClipRect({c.x - w, c.y - h}, {c.x + w, c.y + h}, true);
    }
    const float tick = std::floor(v.clock * 17.0f);
    Painter p{draw, all, ui, v};
    p.alpha = v.alpha * (0.94f + 0.06f * hash(tick, 1.0f));
    if (v.alpha > 0.004f) {
        if (v.torn > 0.02f) { // bands of uneven height, each drawn where it has jumped to
            float y = 0.0f;
            for (int i = 0; y < all.y && i < 14; ++i) {
                const float k = static_cast<float>(i);
                const float next = std::min(y + all.y * (0.035f + 0.16f * hash(tick, k)), all.y);
                p.shift = hash(tick, k + 20.0f) < 0.25f + 0.5f * v.torn
                              ? (hash(tick, k + 40.0f) - 0.5f) * 0.42f * v.torn * all.x
                              : 0.0f;
                draw->PushClipRect({0.0f, y}, {all.x, next}, true);
                p.paint();
                if (std::abs(p.shift) > 8.0f) {
                    draw->AddRectFilled({0.0f, y}, {all.x, y + 1.5f},
                                        pale(0.5f * v.torn * v.alpha));
                }
                draw->PopClipRect();
                y = next;
            }
        } else {
            p.paint();
        }
        // The tube's own rows, and one brighter band that rolls down.
        for (float y = 0.0f; y < all.y; y += 3.0f) {
            draw->AddRectFilled({0.0f, y}, {all.x, y + 1.0f}, ink(0, 0, 0, 0.26f * v.alpha));
        }
        const float roll = std::fmod(v.clock * 0.31f, 1.0f) * (all.y + 240.0f) - 120.0f;
        const ImU32 none = amber(0.0f);
        const ImU32 some = amber(0.016f * v.alpha);
        draw->AddRectFilledMultiColor({0.0f, roll - 120.0f}, {all.x, roll}, none, none, some, some);
        draw->AddRectFilledMultiColor({0.0f, roll}, {all.x, roll + 26.0f}, some, some, none, none);
    }
    if (v.open < 0.999f) {
        draw->PopClipRect();
    }
    if (v.flash > 0.02f) {
        draw->AddRectFilled({0.0f, 0.0f}, all, ink(255, 150, 44, v.flash));
        const ImVec2 c{0.5f * all.x, 0.5f * all.y};
        const float core = std::max(1.4f * v.flash - 0.4f, 0.0f); // (its rim never shows)
        spot(draw, c, 0.70f * all.x, ink(255, 226, 170, core));
        spot(draw, c, 0.34f * all.x, ink(255, 244, 220, core * core));
    }
}

} // namespace sandbox
