// sandbox/src/BootScreen.hpp
//
// What UNIT-7 sees while it starts: its power, its self-test, its empty memory and KEEPER's
// voice as a line, over the whole screen. The script owns the words, the numbers and the time
// (assets/scripts/boot.lua, forge.hud.set_boot); this owns the pixels. Laid out in points of a
// 720-point-tall screen, like GameUi, and inside a 4:3 picture as well.
#pragma once

#include "GameUi.hpp"

#include "forge/scripting/ScriptEngine.hpp"

#include <imgui.h>

namespace sandbox {

void drawBootScreen(ImDrawList* draw, ImVec2 display, const GameUi& ui,
                    const forge::BootView& view);

} // namespace sandbox
