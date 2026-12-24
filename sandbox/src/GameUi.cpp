// sandbox/src/GameUi.cpp
#include "GameUi.hpp"

#include <algorithm>
#include <utility>
#include <cctype>
#include <cfloat>
#include <cmath>
#include <filesystem>
#include <sstream>
#include <system_error>
#include <vector>

namespace sandbox {

namespace {

constexpr ImU32 rgba(int r, int g, int b, float alpha) {
    return IM_COL32(r, g, b, static_cast<int>(alpha * 255.0f));
}

constexpr float kHintSize = 17.0f;
constexpr float kTextSize = 14.5f;
constexpr float kLabelSize = 11.5f;

// The game's amber, blue and green: the colours its puzzles already teach.
constexpr ImU32 amber(float a) { return rgba(255, 180, 78, a); }
constexpr ImU32 blue(float a) { return rgba(140, 208, 255, a); }
constexpr ImU32 green(float a) { return rgba(122, 214, 150, a); }
constexpr ImU32 white(float a) { return rgba(238, 241, 243, a); }

ImFont* loadFont(const std::string& path) {
    std::error_code ec;
    if (!std::filesystem::exists(path, ec)) {
        return nullptr; // AddFontFromFileTTF would assert
    }
    return ImGui::GetIO().Fonts->AddFontFromFileTTF(path.c_str());
}

} // namespace

void GameUi::loadFonts(const std::string& folder) {
    m_regular = loadFont(folder + "/aileron_regular.ttf");
    m_semibold = loadFont(folder + "/aileron_semibold.ttf");
    m_light = loadFont(folder + "/aileron_light.ttf");
    if (m_semibold == nullptr) {
        m_semibold = m_regular;
    }
    if (m_light == nullptr) {
        m_light = m_regular;
    }
}

ImVec2 GameUi::measure(ImFont* font, float size, const std::string& text, float spacing) const {
    ImFont* f = font != nullptr ? font : ImGui::GetFont();
    ImVec2 s = f->CalcTextSizeA(size, FLT_MAX, 0.0f, text.c_str());
    s.x += spacing * static_cast<float>(text.size());
    return s;
}

void GameUi::write(ImDrawList* draw, ImFont* font, float size, ImVec2 at, ImU32 colour,
                   const std::string& text, float spacing, bool shadow) const {
    ImFont* f = font != nullptr ? font : ImGui::GetFont();
    const float alpha = static_cast<float>((colour >> IM_COL32_A_SHIFT) & 0xFFu) / 255.0f;
    const auto line = [&](ImVec2 p, ImU32 c) {
        if (spacing == 0.0f) {
            draw->AddText(f, size, p, c, text.c_str());
            return;
        }
        for (const char ch : text) { // tracked-out capitals (ASCII)
            const char one[2] = {ch, '\0'};
            draw->AddText(f, size, p, c, one);
            p.x += f->CalcTextSizeA(size, FLT_MAX, 0.0f, one).x + spacing;
        }
    };
    if (shadow) {
        line({at.x + 0.8f, at.y + 1.0f}, rgba(0, 0, 0, 0.55f * alpha));
    }
    line(at, colour);
}

void GameUi::band(ImDrawList* draw, float centreX, float y, ImVec2 size, float alpha) const {
    const ImU32 in = rgba(3, 4, 6, 0.70f * alpha);
    const ImU32 out = rgba(3, 4, 6, 0.0f);
    const float half = size.x * 0.5f;
    const float fade = 46.0f;
    draw->AddRectFilled({centreX - half, y}, {centreX + half, y + size.y}, in);
    draw->AddRectFilledMultiColor({centreX - half - fade, y}, {centreX - half, y + size.y}, out, in,
                                  in, out);
    draw->AddRectFilledMultiColor({centreX + half, y}, {centreX + half + fade, y + size.y}, in, out,
                                  out, in);
}

float GameUi::keyCap(ImDrawList* draw, ImVec2 at, float size, const std::string& key,
                     float alpha) const {
    const ImVec2 s = measure(m_semibold, size, key);
    const float h = size + 6.0f;
    const float w = std::max(s.x + 10.0f, h);
    draw->AddRectFilled(at, {at.x + w, at.y + h}, rgba(8, 11, 14, 0.62f * alpha), 3.5f);
    draw->AddRect(at, {at.x + w, at.y + h}, white(0.55f * alpha), 3.5f, 0, 1.0f);
    draw->AddLine({at.x + 3.0f, at.y + h - 1.6f}, {at.x + w - 3.0f, at.y + h - 1.6f},
                  white(0.30f * alpha), 1.0f);
    write(draw, m_semibold, size, {at.x + (w - s.x) * 0.5f, at.y + (h - s.y) * 0.5f - 0.5f},
          white(0.95f * alpha), key, 0.0f, false);
    return w;
}

void GameUi::crosshair(ImDrawList* draw, ImVec2 centre, float radius, ImU32 colour,
                       float thickness) const {
    draw->AddCircle(centre, radius, rgba(0, 0, 0, 0.35f), 0,
                    thickness + 1.6f); // on white walls too
    draw->AddCircle(centre, radius, colour, 0, thickness);
}

void GameUi::hullArc(ImDrawList* draw, ImVec2 center, float share, float was, float alpha) const {
    constexpr float kRadius = 30.0f;
    constexpr float kFrom = 0.62f * 3.14159265f; // under the crosshair, open at the top
    constexpr float kTo = 0.38f * 3.14159265f;
    const auto at = [&](float k) { return kFrom + (kTo - kFrom) * std::clamp(k, 0.0f, 1.0f); };
    const auto arc = [&](float a, float b, ImU32 colour, float thick) {
        if (b - a < 0.004f) {
            return;
        }
        draw->PathArcTo(center, kRadius, at(b), at(a), 24);
        draw->PathStroke(colour, 0, thick);
    };
    const auto a = [&](float k) { return static_cast<int>(255.0f * k * alpha); };
    arc(0.0f, 1.0f, IM_COL32(8, 10, 14, a(0.45f)), 6.0f);
    arc(0.0f, 1.0f, IM_COL32(200, 210, 222, a(0.16f)), 3.0f);
    arc(share, was, IM_COL32(255, 120, 70, a(0.8f)), 3.0f);
    const bool low = share < 0.34f;
    arc(0.0f, share, low ? IM_COL32(255, 150, 80, a(0.95f)) : IM_COL32(150, 220, 255, a(0.9f)), 3.0f);
    for (const float third : {1.0f / 3.0f, 2.0f / 3.0f}) { // it mends up to these
        const float t = at(third);
        draw->AddLine({center.x + std::cos(t) * (kRadius - 3.0f), center.y + std::sin(t) * (kRadius - 3.0f)},
                      {center.x + std::cos(t) * (kRadius + 3.0f), center.y + std::sin(t) * (kRadius + 3.0f)},
                      IM_COL32(8, 10, 14, a(0.8f)), 1.5f);
    }
}

void GameUi::vitals(ImDrawList* draw, ImVec2 display, float share, float was, float alpha,
                    bool mendable, float mending, float clock) const {
    if (alpha < 0.01f) {
        return;
    }
    const auto a = [&](float k) { return static_cast<int>(255.0f * k * alpha); };
    const bool low = share < 0.34f;
    const float beat = low ? 0.62f + 0.38f * std::sin(clock * 6.0f) : 1.0f;
    const ImU32 ink = low ? IM_COL32(255, 128, 62, a(beat)) : IM_COL32(176, 226, 255, a(0.95f));
    constexpr float kLong = 58.0f; // one third
    constexpr float kGap = 4.0f;
    constexpr float kHigh = 7.5f;
    const ImVec2 at{70.0f, display.y - 44.0f};
    // A small body beside it: head, trunk, arms, legs.
    const ImVec2 c{44.0f, at.y - 9.0f};
    draw->AddRectFilled({24.0f, c.y - 21.0f}, {at.x + 3 * kLong + 2 * kGap + 14.0f, c.y + 27.0f},
                        IM_COL32(6, 8, 12, a(0.36f)), 6.0f);
    draw->AddCircleFilled({c.x, c.y - 11.0f}, 4.2f, ink, 14);
    draw->AddRectFilled({c.x - 4.6f, c.y - 5.5f}, {c.x + 4.6f, c.y + 5.5f}, ink, 1.6f);
    for (const float s : {-1.0f, 1.0f}) {
        draw->AddRectFilled({c.x + s * 7.4f - 1.4f, c.y - 5.0f}, {c.x + s * 7.4f + 1.4f, c.y + 4.5f}, ink, 1.2f);
        draw->AddRectFilled({c.x + s * 2.7f - 1.6f, c.y + 7.0f}, {c.x + s * 2.7f + 1.6f, c.y + 17.0f}, ink, 1.2f);
    }
    write(draw, m_semibold, 13.5f, {at.x, at.y - 23.0f}, white((low ? 0.95f : 0.62f) * alpha), "HULL", 1.8f);
    for (int i = 0; i < 3; ++i) {
        const float x = at.x + static_cast<float>(i) * (kLong + kGap);
        const auto part = [&](float k) { return std::clamp(k * 3.0f - static_cast<float>(i), 0.0f, 1.0f); };
        draw->AddRectFilled({x, at.y}, {x + kLong, at.y + kHigh}, IM_COL32(210, 220, 232, a(0.16f)), 1.5f);
        if (was > share) {
            draw->AddRectFilled({x + kLong * part(share), at.y}, {x + kLong * part(was), at.y + kHigh},
                                IM_COL32(255, 96, 52, a(0.85f)), 1.0f);
        }
        if (part(share) > 0.0f) {
            draw->AddRectFilled({x, at.y}, {x + kLong * part(share), at.y + kHigh}, ink, 1.5f);
        }
    }
    if (mendable || mending > 0.0f) {
        const std::string text = mending > 0.0f ? "MENDING" : "R  HOLD TO MEND   1 SCRAP";
        write(draw, m_semibold, 12.5f, {at.x + 48.0f, at.y - 22.0f}, amber(0.92f * alpha), text, 1.0f);
        if (mending > 0.0f) {
            const float w = 3 * kLong + 2 * kGap;
            draw->AddRectFilled({at.x, at.y + kHigh + 3.0f}, {at.x + w * mending, at.y + kHigh + 5.0f},
                                amber(alpha), 1.0f);
        }
    }
}

void GameUi::lockMark(ImDrawList* draw, ImVec2 at) const {
    constexpr float kHalf = 15.0f;
    constexpr float kLeg = 6.0f;
    for (const float sx : {-1.0f, 1.0f}) {
        for (const float sy : {-1.0f, 1.0f}) {
            const ImVec2 c{at.x + sx * kHalf, at.y + sy * kHalf};
            for (const auto& [colour, thick] : {std::pair{IM_COL32(8, 10, 14, 150), 4.0f},
                                                std::pair{IM_COL32(235, 240, 248, 225), 1.8f}}) {
                draw->AddLine(c, {c.x - sx * kLeg, c.y}, colour, thick);
                draw->AddLine(c, {c.x, c.y - sy * kLeg}, colour, thick);
            }
        }
    }
}

float GameUi::hint(ImDrawList* draw, float centreX, float y, float maxWidth,
                   const std::string& text) const {
    // Long hints break at the space nearest their middle (the mission panel is beside them).
    std::vector<std::string> lines{text};
    if (measure(m_regular, kHintSize, text).x > maxWidth) {
        const size_t middle = text.size() / 2;
        const size_t before = text.rfind(' ', middle);
        const size_t after = text.find(' ', middle);
        const size_t cut = before == std::string::npos ? after
                           : after == std::string::npos || middle - before <= after - middle
                               ? before
                               : after;
        if (cut != std::string::npos) {
            lines = {text.substr(0, cut), text.substr(cut + 1)};
        }
    }
    float width = 0.0f;
    for (const std::string& l : lines) {
        width = std::max(width, measure(m_regular, kHintSize, l).x);
    }
    const float lineH = measure(m_regular, kHintSize, "X").y + 3.0f;
    const float height = lineH * static_cast<float>(lines.size()) - 3.0f;
    band(draw, centreX, y - 6.0f, {width + 8.0f, height + 12.0f}, 1.0f);
    for (size_t i = 0; i < lines.size(); ++i) {
        const float w = measure(m_regular, kHintSize, lines[i]).x;
        write(draw, m_regular, kHintSize, {centreX - w * 0.5f, y + lineH * static_cast<float>(i)},
              white(0.94f), lines[i]);
    }
    return y + height;
}

float GameUi::stat(ImDrawList* draw, ImVec2 at, const std::string& label,
                   const std::string& value) const {
    write(draw, m_semibold, kLabelSize, {at.x, at.y + 4.6f}, white(0.60f), label, 1.2f);
    write(draw, m_semibold, 17.0f, {at.x + 58.0f, at.y}, white(0.92f), value);
    return 23.0f;
}

namespace {
struct Control { // one action: what it is called, its key, its Xbox button
    const char* action;
    const char* label;
    const char* key;
    const char* button;
};
constexpr Control kControls[] = {
    {"look", "look around", "MOUSE", "RS"},
    {"move", "move", "WASD", "LS"},
    {"sprint", "sprint", "SHIFT", "LB"},
    {"jump", "jump  (hold for higher)", "SPACE", "A"},
    {"grab", "take hold", "LMB", "RT"},
    {"throw", "throw  (hold to charge)", "LMB", "RT"},
    {"drop", "set down", "RMB", "LT"},
    {"park", "drone: come back", "Q", "Y"},
    {"send", "drone: go there  (hold to look first)", "F", "RB"},
    {"use", "use", "E", "X"},
    {"dash", "burst", "C", "B"},
    {"strike", "strike", "LMB", "RT"},
    {"pulse", "hold back, let go: a pulse", "LMB", "RT"},
    {"guard", "guard; at the last moment: catch", "RMB", "LT"},
    {"dodge", "step aside", "C", "B"},
    {"lock", "keep an eye on one", "T", "RS"},
    {"mend", "mend with scrap  (hold)", "R", "X"},
    {"view", "through the eyes or from behind", "V", "VIEW"},
    {"way", "ask SPARK the way", "G", "RB"},
    {"hook", "throw the hook", "X", "RB"},
    {"journal", "the journal", "J", "VIEW"},
    {"map", "the map", "M", "VIEW"},
    {"book", "body and things", "TAB", "VIEW"},
    {"respawn", "hold: start this room again", "R", "VIEW"},
    {"pause", "pause", "ESC", "MENU"},
};
const Control* findControl(const std::string& action) {
    for (const Control& c : kControls) {
        if (action == c.action) {
            return &c;
        }
    }
    return nullptr;
}
} // namespace

void GameUi::lesson(ImDrawList* draw, ImVec2 centreTop, const std::vector<std::string>& actions,
                    float alpha, bool pad) const {
    constexpr float kKey = 13.0f;
    constexpr float kText = 15.0f;
    constexpr float kBetween = 26.0f;
    float total = -kBetween;
    std::vector<const Control*> row;
    for (const std::string& a : actions) {
        if (const Control* c = findControl(a)) {
            row.push_back(c);
            const float cap = std::max(
                measure(m_semibold, kKey, pad ? c->button : c->key).x + 10.0f, kKey + 6.0f);
            total += cap + 8.0f + measure(m_regular, kText, c->label).x + kBetween;
        }
    }
    if (row.empty() || alpha <= 0.0f) {
        return;
    }
    band(draw, centreTop.x, centreTop.y - 6.0f, {total + 14.0f, kKey + 18.0f}, 0.85f * alpha);
    float x = centreTop.x - total * 0.5f;
    for (const Control* c : row) {
        x += keyCap(draw, {x, centreTop.y}, kKey, pad ? c->button : c->key, alpha) + 8.0f;
        write(draw, m_regular, kText, {x, centreTop.y + 0.5f}, white(0.92f * alpha), c->label);
        x += measure(m_regular, kText, c->label).x + kBetween;
    }
}

void GameUi::prompt(ImDrawList* draw, ImVec2 centreTop, const std::string& text, bool pad) const {
    const auto split = text.find(' ');
    std::string key = text.substr(0, split);
    for (const Control& c : kControls) { // scripts write the key; a controller shows its button
        if (pad && key == c.key) {
            key = c.button;
            break;
        }
    }
    std::string rest = split == std::string::npos ? std::string() : text.substr(split);
    rest.erase(0, rest.find_first_not_of(' '));
    constexpr float kKey = 14.0f;
    const float cap = std::max(measure(m_semibold, kKey, key).x + 10.0f, kKey + 6.0f);
    const ImVec2 rs = measure(m_regular, 16.0f, rest);
    const float total = cap + (rest.empty() ? 0.0f : 9.0f + rs.x);
    const float x = centreTop.x - total * 0.5f;
    band(draw, centreTop.x, centreTop.y - 5.0f, {total + 6.0f, kKey + 16.0f}, 0.9f);
    keyCap(draw, {x, centreTop.y}, kKey, key, 1.0f);
    write(draw, m_regular, 16.0f, {x + cap + 9.0f, centreTop.y + (kKey + 6.0f - rs.y) * 0.5f},
          white(0.95f), rest);
}

void GameUi::missionPanel(ImDrawList* draw, float right, float top, const std::string& title,
                          const std::vector<std::string>& lines) const {
    if (title.empty()) {
        return;
    }
    constexpr float kPad = 13.0f;
    constexpr float kBox = 9.0f;
    constexpr float kIndent = kBox + 9.0f;
    constexpr float kLine = 21.0f;
    constexpr float kTitle = 13.5f;
    const auto tagged = [](const std::string& l) {
        return l.rfind("[x] ", 0) == 0 || l.rfind("[ ] ", 0) == 0;
    };
    float width = measure(m_semibold, kTitle, title, 0.4f).x;
    for (const std::string& l : lines) {
        width =
            std::max(width, kIndent + measure(m_regular, kTextSize, tagged(l) ? l.substr(4) : l).x);
    }
    const ImVec2 a{right - width - 2.0f * kPad, top};
    const ImVec2 b{right,
                   top + 2.0f * kPad + 24.0f + kLine * static_cast<float>(lines.size()) - 4.0f};
    draw->AddRectFilled(a, b, rgba(3, 4, 6, 0.72f), 3.0f);
    draw->AddRectFilled(a, {a.x + 2.5f, b.y}, amber(0.95f), 3.0f, ImDrawFlags_RoundCornersLeft);
    write(draw, m_semibold, kTitle, {a.x + kPad, a.y + kPad - 1.0f}, amber(1.0f), title, 0.4f);
    float y = a.y + kPad + 24.0f;
    for (const std::string& l : lines) {
        const bool done = l.rfind("[x] ", 0) == 0;
        const ImVec2 box{a.x + kPad, y + 4.0f};
        ImU32 colour = white(0.62f);
        if (done) {
            draw->AddRectFilled(box, {box.x + kBox, box.y + kBox}, green(0.85f), 1.5f);
            draw->AddLine({box.x + 2.0f, box.y + 4.6f}, {box.x + 3.9f, box.y + 6.6f},
                          rgba(8, 24, 14, 1.0f), 1.6f);
            draw->AddLine({box.x + 3.9f, box.y + 6.6f}, {box.x + 7.2f, box.y + 2.4f},
                          rgba(8, 24, 14, 1.0f), 1.6f);
            colour = green(0.72f);
        } else if (tagged(l)) {
            draw->AddRect(box, {box.x + kBox, box.y + kBox}, white(0.75f), 1.5f, 0, 1.2f);
            colour = white(0.93f);
        }
        write(draw, m_regular, kTextSize, {box.x + kIndent, y}, colour,
              tagged(l) ? l.substr(4) : l);
        y += kLine;
    }
}

void GameUi::compass(ImDrawList* draw, float centreX, float y, float yawDeg,
                     const std::vector<CompassMark>& marks) const {
    constexpr float kHalf = 210.0f;                // points to either side
    constexpr float kSpan = 60.0f;                 // degrees to either side
    constexpr float kPerDegree = kHalf / kSpan;
    const auto around = [](float degrees) { return std::remainder(degrees, 360.0f); };
    const auto fade = [](float rel) { // full in the middle, gone at the ends
        return std::clamp((kSpan - std::abs(rel)) / 22.0f, 0.0f, 1.0f);
    };
    // a faint dark band so that it reads against sky
    const ImU32 none = rgba(3, 4, 6, 0.0f), dark = rgba(3, 4, 6, 0.42f);
    draw->AddRectFilledMultiColor({centreX - kHalf, y}, {centreX, y + 38.0f}, none, dark, dark,
                                  none);
    draw->AddRectFilledMultiColor({centreX, y}, {centreX + kHalf, y + 38.0f}, dark, none, none,
                                  dark);
    for (int bearing = 0; bearing < 360; bearing += 15) {
        const float rel = around(static_cast<float>(bearing) - yawDeg);
        const float a = fade(rel);
        if (a <= 0.0f) {
            continue;
        }
        const float x = centreX + rel * kPerDegree;
        if (bearing % 90 == 0) {
            const char* letter = bearing == 0 ? "N" : bearing == 90 ? "E" : bearing == 180 ? "S" : "W";
            const ImVec2 s = measure(m_semibold, 13.0f, letter);
            write(draw, m_semibold, 13.0f, {x - s.x * 0.5f, y + 4.0f}, white(0.75f * a), letter);
        } else {
            const float tall = bearing % 45 == 0 ? 8.0f : 5.0f;
            draw->AddLine({x, y + 12.0f - tall * 0.5f}, {x, y + 12.0f + tall * 0.5f},
                          white(0.50f * a), 1.0f);
        }
    }
    // the middle: where one looks
    draw->AddTriangleFilled({centreX - 4.0f, y - 3.0f}, {centreX + 4.0f, y - 3.0f},
                            {centreX, y + 2.0f}, white(0.55f));

    const auto ink = [](float a) { return rgba(178, 216, 255, a); }; // the map's
    const auto shade = [](float a) { return rgba(0, 1, 3, a); };
    for (const bool goals : {false, true}) { // the goal lies on top
        for (const CompassMark& m : marks) {
            const bool goal = m.kind == "goal";
            if (goal != goals) {
                continue;
            }
            float rel = around(m.bearing - yawDeg);
            float a = fade(rel);
            if (goal) {
                rel = std::clamp(rel, -kSpan + 2.0f, kSpan - 2.0f);
                a = 1.0f;
            }
            if (a <= 0.0f) {
                continue;
            }
            const ImVec2 p{centreX + rel * kPerDegree, y + 30.0f};
            const ImU32 c = ink((goal ? 0.85f : 0.55f) * a);
            const ImU32 in = shade(0.55f * a);
            if (goal) {
                draw->AddQuadFilled({p.x, p.y - 6.0f}, {p.x + 6.0f, p.y}, {p.x, p.y + 6.0f},
                                    {p.x - 6.0f, p.y}, in);
                draw->AddQuad({p.x, p.y - 6.0f}, {p.x + 6.0f, p.y}, {p.x, p.y + 6.0f},
                              {p.x - 6.0f, p.y}, c, 1.5f);
                draw->AddCircleFilled(p, 1.8f, c, 10);
            } else if (m.kind == "tube" || m.kind == "tube_free") {
                const ImVec2 lo{p.x - 3.0f, p.y - 5.0f}, hi{p.x + 3.0f, p.y + 5.0f};
                draw->AddRectFilled(lo, hi, m.kind == "tube" ? c : in, 3.0f);
                draw->AddRect(lo, hi, c, 3.0f, 0, 1.2f);
            } else if (m.kind == "body") {
                const ImVec2 lo{p.x - 4.0f, p.y - 3.5f}, hi{p.x + 4.0f, p.y + 3.5f};
                draw->AddRectFilled(lo, hi, in, 1.5f);
                draw->AddRect(lo, hi, c, 1.5f, 0, 1.2f);
                draw->AddLine({p.x - 2.0f, p.y - 1.5f}, {p.x + 2.0f, p.y + 1.5f}, c, 1.0f);
                draw->AddLine({p.x + 2.0f, p.y - 1.5f}, {p.x - 2.0f, p.y + 1.5f}, c, 1.0f);
            } else if (m.kind == "person") {
                draw->AddCircleFilled(p, 4.5f, in, 16);
                draw->AddCircle(p, 4.5f, c, 16, 1.2f);
                draw->AddCircleFilled(p, 1.6f, c, 8);
            } else { // pin
                draw->AddQuadFilled({p.x, p.y - 5.0f}, {p.x + 3.5f, p.y - 1.0f}, {p.x, p.y + 3.0f},
                                    {p.x - 3.5f, p.y - 1.0f}, c);
                draw->AddLine({p.x, p.y + 3.0f}, {p.x, p.y + 6.0f}, c, 1.2f);
            }
        }
    }
}

void GameUi::subtitle(ImDrawList* draw, ImVec2 display, const std::string& who,
                      const std::string& text, float alpha, float size, float lift) const {
    // "KEEPER*": what speaks since the relay. Red, wide apart, and never quite still.
    const bool free = !who.empty() && who.back() == '*';
    const std::string speaker = free ? who.substr(0, who.size() - 1) : who;
    const float gap = free ? 6.5f : 3.4f;
    // Broken into rows at words, none wider than 56 % of the screen, all about as long.
    const float most = display.x * 0.56f;
    const float whole = measure(m_regular, size, text).x;
    const float want =
        whole <= most ? most : std::min(most, whole / std::ceil(whole / most) * 1.12f);
    std::vector<std::string> rows{""};
    std::istringstream words(text);
    for (std::string word; words >> word;) {
        const std::string longer = rows.back().empty() ? word : rows.back() + " " + word;
        if (!rows.back().empty() && measure(m_regular, size, longer).x > want) {
            rows.push_back(word);
        } else {
            rows.back() = longer;
        }
    }
    float widest = 0.0f;
    for (const std::string& r : rows) {
        widest = std::max(widest, measure(m_regular, size, r).x);
    }
    const float pitch = size * 1.34f;
    const float head = speaker.empty() ? 0.0f : size * 1.15f;
    const float tall = pitch * static_cast<float>(rows.size()) + head;
    float y = display.y - 70.0f - lift - tall;
    band(draw, display.x * 0.5f, y - 8.0f, {widest + 40.0f, tall + 14.0f}, 0.62f * alpha);
    if (!speaker.empty()) {
        const ImU32 color = free                 ? rgba(255, 66, 40, alpha)
                            : speaker == "WREN"  ? rgba(150, 226, 168, alpha)
                            : speaker == "SPARK" ? blue(alpha)
                                                 : amber(alpha);
        const float small = size * 0.62f;
        const float w = measure(m_semibold, small, speaker, gap).x;
        write(draw, m_semibold, small, {(display.x - w) * 0.5f, y}, color, speaker, gap);
        y += head;
    }
    for (const std::string& r : rows) {
        const float w = measure(m_regular, size, r).x;
        const float x = (display.x - w) * 0.5f;
        if (free) { // a second, red picture of the words that slips away now and then
            const float t = static_cast<float>(ImGui::GetTime());
            const float slip =
                1.2f +
                5.0f * std::pow(std::max(std::sin(t * 2.3f) * std::sin(t * 7.1f), 0.0f), 6.0f);
            write(draw, m_regular, size, {x + slip, y}, rgba(255, 50, 30, 0.55f * alpha), r, 0.0f,
                  false);
        }
        write(draw, m_regular, size, {x, y}, white(0.98f * alpha), r);
        y += pitch;
    }
}

void GameUi::legend(ImDrawList* draw, ImVec2 at,
                    const std::vector<std::pair<const char*, const char*>>& keys) const {
    float x = at.x;
    for (const auto& [key, label] : keys) {
        x += keyCap(draw, {x, at.y}, 10.5f, key, 0.72f) + 5.0f;
        write(draw, m_regular, 13.0f, {x, at.y + 0.6f}, white(0.66f), label);
        x += measure(m_regular, 13.0f, label).x + 14.0f;
    }
}

float GameUi::toast(ImDrawList* draw, float centreX, float y, const std::string& text,
                    float alpha) const {
    const ImVec2 s = measure(m_semibold, 15.0f, text);
    band(draw, centreX, y - 6.0f, {s.x + 8.0f, s.y + 12.0f}, 0.95f * alpha);
    draw->AddRectFilled({centreX - 16.0f, y + s.y + 5.0f}, {centreX + 16.0f, y + s.y + 6.4f},
                        blue(0.85f * alpha));
    write(draw, m_semibold, 15.0f, {centreX - s.x * 0.5f, y}, blue(alpha), text);
    return s.y + 18.0f;
}

namespace {
// The name, drawn as strokes: one list of points per stroke, y down, a letter 1 tall.
struct Glyph {
    float width;
    std::vector<std::vector<ImVec2>> strokes;
};
// A stroke with its corners rounded.
std::vector<ImVec2> rounded(const std::vector<ImVec2>& p) {
    constexpr float kRadius = 0.17f;
    constexpr int kSteps = 9;
    std::vector<ImVec2> out{p.front()};
    for (size_t k = 1; k + 1 < p.size(); ++k) {
        const auto toward = [&](ImVec2 to, float& len) {
            const ImVec2 d{to.x - p[k].x, to.y - p[k].y};
            len = std::hypot(d.x, d.y);
            return ImVec2{d.x / len, d.y / len};
        };
        float before = 0.0f;
        float after = 0.0f;
        const ImVec2 a = toward(p[k - 1], before);
        const ImVec2 b = toward(p[k + 1], after);
        const float r = std::min({kRadius, before * 0.5f, after * 0.5f});
        for (int i = 0; i <= kSteps; ++i) { // (a curve from the one side to the other)
            const float t = static_cast<float>(i) / static_cast<float>(kSteps);
            const float u = (1.0f - t) * (1.0f - t) * r;
            const float v = t * t * r;
            out.push_back({p[k].x + a.x * u + b.x * v, p[k].y + a.y * u + b.y * v});
        }
    }
    out.push_back(p.back());
    return out;
}
const std::vector<Glyph>& nameGlyphs() { // (the same shapes in 3D: tools/blender/build_title.py)
    static const std::vector<Glyph> kName = [] {
        const Glyph S{0.56f,
                      {{{0.56f, 0.0f},
                        {0.0f, 0.0f},
                        {0.0f, 0.5f},
                        {0.56f, 0.5f},
                        {0.56f, 1.0f},
                        {0.0f, 1.0f}}}};
        const Glyph A{0.60f,
                      {{{0.0f, 1.0f}, {0.0f, 0.0f}, {0.60f, 0.0f}, {0.60f, 1.0f}},
                       {{0.17f, 0.60f}, {0.43f, 0.60f}}}};
        const Glyph F{
            0.52f, {{{0.52f, 0.0f}, {0.0f, 0.0f}, {0.0f, 1.0f}}, {{0.17f, 0.5f}, {0.44f, 0.5f}}}};
        const Glyph E{0.52f,
                      {{{0.52f, 0.0f}, {0.0f, 0.0f}, {0.0f, 1.0f}, {0.52f, 1.0f}},
                       {{0.17f, 0.5f}, {0.44f, 0.5f}}}};
        const Glyph K{
            0.54f, {{{0.0f, 0.0f}, {0.0f, 1.0f}}, {{0.54f, 0.0f}, {0.15f, 0.5f}, {0.54f, 1.0f}}}};
        const Glyph P{
            0.56f, {{{0.0f, 1.0f}, {0.0f, 0.0f}, {0.56f, 0.0f}, {0.56f, 0.56f}, {0.17f, 0.56f}}}};
        const Glyph I{0.0f, {{{0.0f, 0.0f}, {0.0f, 1.0f}}}};
        const Glyph N{0.58f, {{{0.0f, 1.0f}, {0.0f, 0.0f}, {0.58f, 0.0f}, {0.58f, 1.0f}}}};
        const Glyph G{0.58f,
                      {{{0.58f, 0.0f},
                        {0.0f, 0.0f},
                        {0.0f, 1.0f},
                        {0.58f, 1.0f},
                        {0.58f, 0.52f},
                        {0.30f, 0.52f}}}};
        std::vector<Glyph> name{S, A, F, E, K, E, E, P, I, N, G}; // SAFEKEEPING
        for (Glyph& g : name) {
            for (auto& stroke : g.strokes) {
                stroke = rounded(stroke);
            }
        }
        return name;
    }();
    return kName;
}
constexpr float kLetterGap = 0.40f;
} // namespace

float GameUi::nameWidth(float tall) {
    float w = -kLetterGap;
    for (const Glyph& g : nameGlyphs()) {
        w += g.width + kLetterGap;
    }
    return w * tall;
}

void GameUi::name(ImDrawList* draw, ImVec2 at, float tall, float drawn, float keep,
                  float alpha) const {
    const auto& name = nameGlyphs();
    const float thick = std::max(tall * 0.055f, 1.6f);
    float x = at.x;
    for (size_t n = 0; n < name.size(); ++n) {
        const bool inner = n >= 4 && n <= 7;                               // K E E P
        const float order = std::abs(static_cast<float>(n) - 5.5f) / 5.5f; // from the middle out
        const float done = std::clamp((drawn * 1.6f - order * 0.6f), 0.0f, 1.0f);
        const float own = alpha * (inner ? 1.0f : 1.0f - 0.86f * keep);
        const auto mixed = [&](float a, float b) { return a + (b - a) * (inner ? keep : 0.0f); };
        for (const auto& stroke : name[n].strokes) {
            float whole = 0.0f;
            for (size_t k = 1; k < stroke.size(); ++k) {
                whole += std::hypot(stroke[k].x - stroke[k - 1].x, stroke[k].y - stroke[k - 1].y);
            }
            float left = whole * done;
            std::vector<ImVec2> line{{x + stroke[0].x * tall, at.y + stroke[0].y * tall}};
            for (size_t k = 1; k < stroke.size() && left > 0.0f; ++k) {
                const ImVec2 a = stroke[k - 1];
                const ImVec2 b = stroke[k];
                const float len = std::hypot(b.x - a.x, b.y - a.y);
                const float u = std::min(left / len, 1.0f);
                line.push_back(
                    {x + (a.x + (b.x - a.x) * u) * tall, at.y + (a.y + (b.y - a.y) * u) * tall});
                left -= len;
            }
            if (line.size() < 2 || done <= 0.0f) {
                continue;
            }
            const int count = static_cast<int>(line.size());
            if (inner && keep > 0.01f) {        // the glow
                for (int g = 12; g >= 1; --g) { // many faint layers: no edge shows
                    const float far = static_cast<float>(g) / 12.0f;
                    draw->AddPolyline(line.data(), count,
                                      amber(0.030f * (1.15f - far) * keep * alpha), 0,
                                      thick * (1.0f + 9.0f * far));
                }
            }
            draw->AddPolyline(line.data(), count,
                              rgba(static_cast<int>(mixed(236, 255)),
                                   static_cast<int>(mixed(240, 186)),
                                   static_cast<int>(mixed(243, 92)), own),
                              0, thick);
        }
        x += (name[n].width + kLetterGap) * tall;
    }
}

void GameUi::menuName(float tall) const {
    const ImVec2 at = ImGui::GetCursorScreenPos();
    name(ImGui::GetWindowDrawList(), at, tall, 1.0f, 0.0f, 0.96f);
    ImGui::Dummy({nameWidth(tall), tall + 30.0f});
}

void GameUi::console(ImDrawList* draw, ImVec2 display,
                     const std::vector<std::string>& lines) const {
    float y = display.y * 0.60f;
    for (const std::string& l : lines) {
        const auto bar = l.find('|'); // name|value: two columns
        write(draw, m_semibold, 13.0f, {display.x * 0.07f, y}, amber(0.88f), l.substr(0, bar), 2.6f,
              false);
        if (bar != std::string::npos) {
            write(draw, m_regular, 13.0f, {display.x * 0.07f + 178.0f, y}, amber(0.70f),
                  l.substr(bar + 1), 2.6f, false);
        }
        y += 21.0f;
    }
}

void GameUi::nameCard(ImDrawList* draw, ImVec2 display, float at) const {
    const float alpha = std::clamp(std::min(at / 0.28f, (1.0f - at) / 0.24f), 0.0f, 1.0f);
    const auto line = [&](ImFont* font, float size, float y, const std::string& text, float spacing,
                          float strength) {
        const float w = measure(font, size, text, spacing).x;
        write(draw, font, size, {(display.x - w) * 0.5f, y}, white(strength * alpha * alpha), text,
              spacing);
    };
    const float y = display.y * 0.5f;
    line(m_regular, 14.0f, y - 42.0f, "MADE WITH", 5.0f, 0.55f);
    line(m_light, 46.0f, y - 18.0f, "FORGE", 14.0f + 5.0f * at, 1.0f);
}

void GameUi::savingMark(ImDrawList* draw, ImVec2 centre, float radius, float clock, float alpha,
                        const std::string& label) const {
    draw->AddCircleFilled(centre, radius * 1.42f, IM_COL32(8, 9, 11, static_cast<int>(150.0f * alpha)),
                          40);
    draw->AddCircle(centre, radius, white(0.16f * alpha), 48, radius * 0.13f);
    // The light, and what it leaves behind it.
    const float head = clock * 4.4f;
    constexpr int kTail = 18;
    for (int i = 0; i < kTail; ++i) {
        const float back = static_cast<float>(i) / static_cast<float>(kTail);
        const float a = head - back * 3.6f;
        draw->PathArcTo(centre, radius, a - 0.21f, a, 4);
        draw->PathStroke(amber(alpha * (1.0f - back) * (1.0f - back)), 0, radius * 0.17f);
    }
    // The tube, with somebody in it.
    const float w = radius * 0.30f;
    const float h = radius * 0.54f;
    draw->AddRect({centre.x - w, centre.y - h}, {centre.x + w, centre.y + h}, white(0.80f * alpha),
                  w, 0, radius * 0.10f);
    const float breath = 0.55f + 0.35f * std::sin(clock * 5.0f);
    draw->AddRectFilled({centre.x - w * 0.42f, centre.y - h * 0.44f},
                        {centre.x + w * 0.42f, centre.y + h * 0.62f}, amber(breath * alpha),
                        w * 0.35f);
    if (!label.empty()) {
        const float size = radius * 0.86f;
        const ImVec2 s = measure(m_semibold, size, label, 1.6f);
        write(draw, m_semibold, size, {centre.x - radius * 1.75f - s.x, centre.y - s.y * 0.5f},
              white(0.86f * alpha), label, 1.6f);
    }
}

void GameUi::savingCard(ImDrawList* draw, ImVec2 display, float at, float clock) const {
    const float alpha = std::clamp(std::min(at / 0.12f, (1.0f - at) / 0.10f), 0.0f, 1.0f);
    const ImVec2 mid{display.x * 0.5f, display.y * 0.5f};
    savingMark(draw, {mid.x, mid.y - 62.0f}, 27.0f, clock, alpha, "");
    const auto line = [&](ImFont* font, float size, float y, const std::string& text,
                          float strength) {
        const float w = measure(font, size, text).x;
        write(draw, font, size, {mid.x - w * 0.5f, y}, white(strength * alpha), text);
    };
    line(m_regular, 21.0f, mid.y + 6.0f, "This game saves by itself.", 0.95f);
    line(m_regular, 17.0f, mid.y + 40.0f,
         "While you see this mark, do not close the game or switch off.", 0.72f);
}

void GameUi::brightnessMarks(float power) const {
    ImDrawList* draw = ImGui::GetWindowDrawList();
    const ImVec2 at = ImGui::GetCursorScreenPos();
    const float w = ImGui::GetContentRegionAvail().x;
    constexpr float kTall = 92.0f;
    draw->AddRectFilled(at, {at.x + w, at.y + kTall}, IM_COL32(0, 0, 0, 255));
    constexpr float kDark[3] = {0.0009f, 0.0032f, 0.0170f}; // light, 0..1, before the setting
    for (int i = 0; i < 3; ++i) {
        const float light = std::pow(kDark[i], power);
        const ImVec2 c{at.x + w * (0.22f + 0.28f * static_cast<float>(i)), at.y + kTall * 0.5f};
        const ImU32 ink = ImGui::GetColorU32(ImVec4(light, light, light, 1.0f));
        draw->AddRectFilled({c.x - 17.0f, c.y - 17.0f}, {c.x + 17.0f, c.y + 17.0f}, ink, 3.0f);
        draw->AddRectFilled({c.x - 7.0f, c.y - 7.0f}, {c.x + 7.0f, c.y + 7.0f},
                            IM_COL32(0, 0, 0, 255), 1.0f);
    }
    ImGui::Dummy({w, kTall + 6.0f});
}

void GameUi::controlList(const std::string& known) const {
    ImDrawList* draw = ImGui::GetWindowDrawList();
    const float w = ImGui::GetContentRegionAvail().x;
    const std::string list = " " + known + " ";
    const float keyX = w * 0.68f; // the middles of the two columns
    const float padX = w * 0.90f;
    const auto centred = [&](float x, float y, float size, const char* text, ImU32 ink, float gap) {
        const float tw = measure(m_semibold, size, text, gap).x;
        write(draw, m_semibold, size, {x - tw * 0.5f, y}, ink, text, gap, false);
    };
    {
        const ImVec2 at = ImGui::GetCursorScreenPos();
        centred(at.x + keyX, at.y, 10.0f, "KEYBOARD", white(0.42f), 1.6f);
        centred(at.x + padX, at.y, 10.0f, "XBOX", white(0.42f), 1.6f);
        ImGui::Dummy({w, 14.0f});
    }
    constexpr float kRow = 25.0f;
    for (const Control& c : kControls) {
        const ImVec2 at = ImGui::GetCursorScreenPos();
        const bool has = list.find(" " + std::string(c.action) + " ") != std::string::npos;
        if (has) {
            write(draw, m_regular, 15.0f, {at.x + 14.0f, at.y + 2.0f}, white(0.85f), c.label);
            const auto cap = [&](float x, const char* text, float alpha) {
                const float cw = std::max(measure(m_semibold, 13.0f, text).x + 10.0f, 19.0f);
                keyCap(draw, {at.x + x - cw * 0.5f, at.y + 1.0f}, 13.0f, text, alpha);
            };
            cap(keyX, c.key, 1.0f);
            cap(padX, c.button, 0.55f); // (paler until controllers are read)
        } else {                        // there is more; not what
            write(draw, m_regular, 15.0f, {at.x + 14.0f, at.y + 2.0f}, white(0.30f), "- - -");
            const char* text = "not recovered yet";
            const float tw = measure(m_regular, 13.0f, text).x;
            write(draw, m_regular, 13.0f, {at.x + (keyX + padX - tw) * 0.5f, at.y + 3.0f},
                  white(0.26f), text);
        }
        ImGui::Dummy({w, kRow - 5.0f});
    }
    const ImVec2 at = ImGui::GetCursorScreenPos();
    write(draw, m_regular, 12.0f, {at.x + 14.0f, at.y + 2.0f}, white(0.34f),
          "Controllers are not supported yet; these are the planned buttons.");
    ImGui::Dummy({w, 18.0f});
}

void GameUi::titleShade(ImVec2 display, float strength) const {
    const ImU32 none = rgba(3, 5, 7, 0.0f);
    const ImU32 most = rgba(3, 5, 7, 0.93f * strength);
    ImGui::GetBackgroundDrawList()->AddRectFilledMultiColor(
        {0.0f, 0.0f}, {display.x * 0.62f, display.y}, most, none, none, most);
}

void GameUi::beginMenuStyle(ImVec2 display, bool bare) const {
    m_bare = bare;
    ImDrawList* back = ImGui::GetBackgroundDrawList();
    const ImU32 edge = rgba(3, 5, 7, 0.80f);
    const ImU32 mid = rgba(3, 5, 7, 0.42f);
    if (bare) {
        titleShade(display, 1.0f);
    } else {
        back->AddRectFilledMultiColor({0.0f, 0.0f}, {display.x * 0.5f, display.y}, edge, mid, mid,
                                      edge);
        back->AddRectFilledMultiColor({display.x * 0.5f, 0.0f}, display, mid, edge, edge, mid);
    }

    ImGui::PushFont(m_regular, m_regular != nullptr ? 17.0f : 0.0f);
    ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, {34.0f, 28.0f});
    ImGui::PushStyleVar(ImGuiStyleVar_WindowRounding, 4.0f);
    ImGui::PushStyleVar(ImGuiStyleVar_WindowBorderSize, 1.0f);
    ImGui::PushStyleVar(ImGuiStyleVar_FramePadding, {14.0f, 9.0f});
    ImGui::PushStyleVar(ImGuiStyleVar_FrameRounding, 2.5f);
    ImGui::PushStyleVar(ImGuiStyleVar_ItemSpacing, {8.0f, 5.0f});
    ImGui::PushStyleVar(ImGuiStyleVar_GrabRounding, 2.5f);
    // (blending is in linear light: dark panels need near-black at high alpha)
    ImGui::PushStyleColor(ImGuiCol_WindowBg, rgba(2, 3, 5, bare ? 0.0f : 0.93f));
    ImGui::PushStyleColor(ImGuiCol_Border, white(bare ? 0.0f : 0.05f));
    ImGui::PushStyleColor(ImGuiCol_Separator, white(0.13f));
    ImGui::PushStyleColor(ImGuiCol_Text, white(0.95f));
    ImGui::PushStyleColor(ImGuiCol_TextDisabled, white(0.46f));
    ImGui::PushStyleColor(ImGuiCol_Button, rgba(255, 255, 255, 0.0f));
    ImGui::PushStyleColor(ImGuiCol_ButtonHovered, amber(bare ? 0.0f : 0.075f));
    ImGui::PushStyleColor(ImGuiCol_ButtonActive, amber(0.18f));
    ImGui::PushStyleColor(ImGuiCol_FrameBg, white(0.03f));
    ImGui::PushStyleColor(ImGuiCol_FrameBgHovered, amber(0.075f));
    ImGui::PushStyleColor(ImGuiCol_FrameBgActive, amber(0.12f));
    ImGui::PushStyleColor(ImGuiCol_SliderGrab, amber(0.90f));
    ImGui::PushStyleColor(ImGuiCol_SliderGrabActive, amber(1.0f));
}

void GameUi::endMenuStyle() const {
    ImGui::PopStyleColor(13);
    ImGui::PopStyleVar(7);
    ImGui::PopFont();
}

void GameUi::menuTitle(const char* text, bool large) const {
    const float size = large ? 62.0f : 30.0f;
    const float spacing = large ? 14.0f : 0.5f;
    const ImVec2 at = ImGui::GetCursorScreenPos();
    write(ImGui::GetWindowDrawList(), m_light, size, at, white(1.0f), text, spacing);
    ImGui::Dummy({measure(m_light, size, text, spacing).x, size * 1.12f});
    const ImVec2 line = ImGui::GetCursorScreenPos();
    ImGui::GetWindowDrawList()->AddRectFilled({line.x, line.y - 1.0f},
                                              {line.x + 44.0f, line.y + 1.0f}, amber(0.95f));
    ImGui::Dummy({0.0f, 8.0f});
}

void GameUi::menuSection(const char* text) const {
    const ImVec2 at = ImGui::GetCursorScreenPos();
    write(ImGui::GetWindowDrawList(), m_semibold, kLabelSize, {at.x, at.y + 4.0f}, white(0.50f),
          text, 1.2f, false);
    ImGui::Dummy({0.0f, kLabelSize + 6.0f});
    ImGui::Separator();
}

void GameUi::menuRowText(const std::string& label, bool selected, bool enabled) const {
    const ImVec2 a = ImGui::GetItemRectMin();
    const ImVec2 b = ImGui::GetItemRectMax();
    ImDrawList* draw = ImGui::GetWindowDrawList();
    const ImU32 main = white(!enabled ? 0.32f : selected ? 1.0f : 0.78f);
    const auto newline = label.find('\n');
    const std::string first = label.substr(0, newline);
    const auto gap = first.find("    ");
    const std::string left = first.substr(0, gap);
    if (m_bare) { // the title: capitals, wide apart, nothing else
        std::string wide = left;
        std::transform(wide.begin(), wide.end(), wide.begin(),
                       [](unsigned char ch) { return static_cast<char>(std::toupper(ch)); });
        const float tall = measure(m_regular, 15.0f, "X").y;
        write(draw, selected ? m_semibold : m_regular, 15.0f,
              {a.x + (selected ? 20.0f : 14.0f), (a.y + b.y - tall) * 0.5f},
              white(!enabled   ? 0.28f
                    : selected ? 1.0f
                               : 0.62f),
              wide, 3.6f);
        return;
    }
    const float size = 17.0f;
    const float h = measure(m_regular, size, "X").y;
    const float y = newline == std::string::npos ? (a.y + b.y - h) * 0.5f : a.y + 9.0f;
    write(draw, selected ? m_semibold : m_regular, size, {a.x + 14.0f, y}, main, left, 0.0f, false);
    if (gap != std::string::npos) {
        std::string right = first.substr(gap);
        right.erase(0, right.find_first_not_of(' '));
        const ImVec2 rs = measure(m_regular, size, right);
        write(draw, m_regular, size, {b.x - 14.0f - rs.x, y},
              selected ? amber(1.0f) : white(enabled ? 0.60f : 0.32f), right, 0.0f, false);
    }
    if (newline != std::string::npos) {
        write(draw, m_regular, 13.0f, {a.x + 14.0f, y + h + 3.0f}, white(0.52f),
              label.substr(newline + 1), 0.0f, false);
    }
}

} // namespace sandbox
