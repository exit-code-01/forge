// forge/platform/DisplayHdr.hpp - does the screen a window is on run in HDR? And switch it. (ADR-040)
#pragma once

struct GLFWwindow;

namespace forge {

struct DisplayHdr {
    bool able = false;    // the screen can do it
    bool on = false;      // the system drives it in HDR at the moment
    float white = 200.0f; // nits the system shows ordinary white at
    float peak = 400.0f;  // nits the screen can reach
};

// (Elsewhere than on Windows nothing is asked yet: always off.)
[[nodiscard]] DisplayHdr queryDisplayHdr(GLFWwindow* window);
// Asks the system to drive the window's screen in HDR, or not. True: it is so now (waits up to
// about 3 s, the screen goes dark for a moment).
bool setDisplayHdr(GLFWwindow* window, bool on);
// Did HDR come on after this process was made? Asked at the start, that means: by a copy of us.
// Some virus scanners hold a new program back and run it once, hidden, before it may start; the
// hidden run switches the screen, is killed, and never gets to switch it back.
[[nodiscard]] bool hdrCameOnSinceStart();

} // namespace forge
