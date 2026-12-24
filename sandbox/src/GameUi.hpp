// sandbox/src/GameUi.hpp
//
// How the HUD and the menus look (ADR-038): fonts, colours and the pieces the
// host draws them from. The words and the state stay in main.cpp and the
// scripts (ADR-031); this owns the pixels. Everything is laid out in points of
// a 720-point-tall screen (ADR-036). Without assets/fonts the pieces fall back
// to ImGui's own font. Developer panels keep the plain ImGui look.
#pragma once

#include <imgui.h>

#include <string>
#include <utility>
#include <vector>

namespace sandbox {

class GameUi {
public:
    // Call once an ImGui context exists.
    void loadFonts(const std::string& folder);

    // For the other screens drawn in the same hand (Book).
    [[nodiscard]] ImFont* regular() const { return m_regular; }
    [[nodiscard]] ImFont* semibold() const { return m_semibold; }
    [[nodiscard]] ImFont* light() const { return m_light; }
    float keyCap(ImDrawList* draw, ImVec2 at, float size, const std::string& key,
                 float alpha) const; // returns the width

    // ---- HUD
    void crosshair(ImDrawList* draw, ImVec2 centre, float radius, ImU32 colour,
                   float thickness) const;
    // How whole the player is: a thin arc round the crosshair, no number. `was`: what was lost
    // just now fades behind it.
    void hullArc(ImDrawList* draw, ImVec2 center, float share, float was, float alpha) const;
    // Lower left, always: how whole the body is, in thirds, and how to mend it when one can.
    void vitals(ImDrawList* draw, ImVec2 display, float share, float was, float alpha, bool mendable,
                float mending, float clock) const;
    // Four small corners round whom the look is locked on.
    void lockMark(ImDrawList* draw, ImVec2 at) const;
    // Top centre: the room's objective, in two lines if it is wider than maxWidth;
    // returns where it ends.
    float hint(ImDrawList* draw, float centreX, float y, float maxWidth,
               const std::string& text) const;
    // Top left: one "LABEL value" pair; returns the height used.
    float stat(ImDrawList* draw, ImVec2 at, const std::string& label,
               const std::string& value) const;
    // "E  Talk": the first word sits in a key cap.
    void prompt(ImDrawList* draw, ImVec2 centreTop, const std::string& text, bool pad) const;

    // Controls by action, side by side: the keys, or with `pad` the Xbox buttons, and
    // what they do.
    void lesson(ImDrawList* draw, ImVec2 centreTop, const std::vector<std::string>& actions,
                float alpha, bool pad) const;
    // Right-aligned at (right, top): title + objective lines ("[x] ", "[ ] " or plain).
    void missionPanel(ImDrawList* draw, float right, float top, const std::string& title,
                      const std::vector<std::string>& lines) const;
    // The compass, top centre: 60 degrees to either side of yawDeg (0 = north, -z; 90 =
    // east). A mark's bearing is in the same degrees; "goal" keeps to the edge when outside.
    struct CompassMark {
        std::string kind; // goal, tube, tube_free, pin, person, body
        float bearing = 0.0f;
    };
    void compass(ImDrawList* draw, float centreX, float y, float yawDeg,
                 const std::vector<CompassMark>& marks) const;
    // One subtitle, bottom centre: the speaker in their colour, then the text, in as many
    // rows as it takes. lift: how much higher than usual (above a cutscene's lower bar).
    void subtitle(ImDrawList* draw, ImVec2 display, const std::string& speaker,
                  const std::string& text, float alpha, float size, float lift) const;
    // Bottom left: key caps with what they do.
    void legend(ImDrawList* draw, ImVec2 at,
                const std::vector<std::pair<const char*, const char*>>& keys) const;
    // A short message that fades; returns the height used.
    float toast(ImDrawList* draw, float centreX, float y, const std::string& text,
                float alpha) const;

    // ---- Menus: style and backdrop around an ordinary ImGui window.
    // bare: no panel, dark only toward the left (the title, over the living picture).
    void beginMenuStyle(ImVec2 display, bool bare) const;
    // The dark behind the title's rows; it melts when a new game begins (strength 1 .. 0).
    void titleShade(ImVec2 display, float strength) const;
    // The game's name as drawn strokes. drawn 0..1: how far the strokes have come; keep
    // 0..1: only the letters KEEP are left, in amber.
    void name(ImDrawList* draw, ImVec2 at, float tall, float drawn, float keep, float alpha) const;
    [[nodiscard]] static float nameWidth(float tall);
    void menuName(float tall) const;
    // What UNIT-7 reads inside its own eye: short lines, lower left.
    void console(ImDrawList* draw, ImVec2 display, const std::vector<std::string>& lines) const;
    // The card before the title; at: 0..1 through its time.
    void nameCard(ImDrawList* draw, ImVec2 display, float at) const;
    // The mark of a save being written, lower right: a tube with light running round it.
    // clock: seconds; label: beside it, or "".
    void savingMark(ImDrawList* draw, ImVec2 centre, float radius, float clock, float alpha,
                    const std::string& label) const;
    // The card about that mark; at: 0..1 through its time.
    void savingCard(ImDrawList* draw, ImVec2 display, float at, float clock) const;
    // Three marks on black, as dark as the game shows them at this brightness (a power).
    void brightnessMarks(float power) const;
    // Every control the player has learnt (their actions, separated by spaces) with its key
    // and its Xbox button; a sealed row for each one still to come.
    void controlList(const std::string& known) const;
    void endMenuStyle() const;
    void menuTitle(const char* text, bool large = false) const;
    void menuSection(const char* text) const;
    // A menu row's own drawing, over a Button with no label of its own: the
    // label left, whatever follows its first four spaces right.
    void menuRowText(const std::string& label, bool selected, bool enabled) const;

private:
    [[nodiscard]] ImVec2 measure(ImFont* font, float size, const std::string& text,
                                 float spacing = 0.0f) const;
    void write(ImDrawList* draw, ImFont* font, float size, ImVec2 at, ImU32 colour,
               const std::string& text, float spacing = 0.0f, bool shadow = true) const;
    // A dark band that fades out to both sides: legible, without a hard box.
    void band(ImDrawList* draw, float centreX, float y, ImVec2 size, float alpha) const;

    ImFont* m_regular = nullptr;
    ImFont* m_semibold = nullptr;
    ImFont* m_light = nullptr;
    mutable bool m_bare = false; // the menu being drawn has no panel
};

} // namespace sandbox
