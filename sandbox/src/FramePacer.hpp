// sandbox/src/FramePacer.hpp
//
// Even frames under vsync. With a queue of finished images in front of the
// display, the loop can settle into a rhythm of one long frame and one very
// short one (29 ms, 4 ms, 29 ms...): the average says 60 fps and every image
// shows for one refresh, but the mouse is read and the world moved at uneven
// moments, which feels like jitter. A play test showed it lasting for minutes,
// starting or ending with any hiccup (ADR-038).
//
// waitTurn() keeps a frame from starting too soon after the one before, so
// that rhythm cannot last; it costs nothing when frames are even already.
// smooth() hands gameplay the average of the last frame times: images appear
// at even intervals, so the motion between them should be even as well.
#pragma once

#include <array>
#include <chrono>
#include <cstddef>

namespace sandbox {

class FramePacer {
public:
    using Clock = std::chrono::steady_clock;

    FramePacer();
    ~FramePacer();
    FramePacer(const FramePacer&) = delete;
    FramePacer& operator=(const FramePacer&) = delete;

    // Call before reading input. refreshHz: the display's; <= 0 or !vsync: no wait.
    void waitTurn(bool vsync, int refreshHz);
    // Seconds for this frame's simulation from its measured length. Long frames
    // pass through as they are and start the average anew.
    float smooth(float measured, bool vsync);

private:
    void sleepUntil(Clock::time_point when);

    Clock::time_point m_lastStart{};
    std::array<float, 8> m_recent{};
    size_t m_count = 0;
    size_t m_next = 0;
    void* m_timer = nullptr; // Windows: a high-resolution waitable timer
};

} // namespace sandbox
