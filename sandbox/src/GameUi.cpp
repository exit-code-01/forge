// sandbox/src/GameUi.cpp
#include "GameUi.hpp"

#include <algorithm>
#include <cfloat>
#include <cmath>
#include <filesystem>
#include <system_error>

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

void GameUi::prompt(ImDrawList* draw, ImVec2 centreTop, const std::string& text) const {
    const auto split = text.find(' ');
    const std::string key = text.substr(0, split);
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

void GameUi::subtitle(ImDrawList* draw, ImVec2 display, const std::string& speaker,
                      const std::string& text, float alpha) const {
    constexpr float kSize = 18.0f;
    const ImVec2 ws =
        speaker.empty() ? ImVec2{0.0f, 0.0f} : measure(m_semibold, kSize, speaker + "   ");
    const ImVec2 ts = measure(m_regular, kSize, text);
    const float x = (display.x - ws.x - ts.x) * 0.5f;
    const float y = display.y - 96.0f;
    band(draw, display.x * 0.5f, y - 7.0f, {ws.x + ts.x + 10.0f, ts.y + 14.0f}, alpha);
    if (!speaker.empty()) {
        write(draw, m_semibold, kSize, {x, y}, amber(alpha), speaker);
    }
    write(draw, m_regular, kSize, {x + ws.x, y}, white(0.97f * alpha), text);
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

void GameUi::beginMenuStyle(ImVec2 display) const {
    ImDrawList* back = ImGui::GetBackgroundDrawList();
    const ImU32 edge = rgba(3, 5, 7, 0.80f);
    const ImU32 mid = rgba(3, 5, 7, 0.42f);
    back->AddRectFilledMultiColor({0.0f, 0.0f}, {display.x * 0.5f, display.y}, edge, mid, mid,
                                  edge);
    back->AddRectFilledMultiColor({display.x * 0.5f, 0.0f}, display, mid, edge, edge, mid);

    ImGui::PushFont(m_regular, m_regular != nullptr ? 17.0f : 0.0f);
    ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, {34.0f, 28.0f});
    ImGui::PushStyleVar(ImGuiStyleVar_WindowRounding, 4.0f);
    ImGui::PushStyleVar(ImGuiStyleVar_WindowBorderSize, 1.0f);
    ImGui::PushStyleVar(ImGuiStyleVar_FramePadding, {14.0f, 9.0f});
    ImGui::PushStyleVar(ImGuiStyleVar_FrameRounding, 2.5f);
    ImGui::PushStyleVar(ImGuiStyleVar_ItemSpacing, {8.0f, 5.0f});
    ImGui::PushStyleVar(ImGuiStyleVar_GrabRounding, 2.5f);
    // (blending is in linear light: dark panels need near-black at high alpha)
    ImGui::PushStyleColor(ImGuiCol_WindowBg, rgba(2, 3, 5, 0.93f));
    ImGui::PushStyleColor(ImGuiCol_Border, white(0.05f));
    ImGui::PushStyleColor(ImGuiCol_Separator, white(0.13f));
    ImGui::PushStyleColor(ImGuiCol_Text, white(0.95f));
    ImGui::PushStyleColor(ImGuiCol_TextDisabled, white(0.46f));
    ImGui::PushStyleColor(ImGuiCol_Button, rgba(255, 255, 255, 0.0f));
    ImGui::PushStyleColor(ImGuiCol_ButtonHovered, amber(0.075f));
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
