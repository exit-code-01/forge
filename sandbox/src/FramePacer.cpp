// sandbox/src/FramePacer.cpp
#include "FramePacer.hpp"

#include <algorithm>
#include <thread>

#if defined(_WIN32)
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#endif

namespace sandbox {

FramePacer::FramePacer() {
#if defined(_WIN32)
    // Plain sleeps wake on a 15.6 ms tick; this timer is good to about 0.5 ms.
    m_timer = CreateWaitableTimerExW(nullptr, nullptr, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION,
                                     TIMER_ALL_ACCESS);
#endif
}

FramePacer::~FramePacer() {
#if defined(_WIN32)
    if (m_timer != nullptr) {
        CloseHandle(m_timer);
    }
#endif
}

void FramePacer::sleepUntil(Clock::time_point when) {
    constexpr auto kSpin = std::chrono::microseconds(700); // the wake-up's own error
    const auto nap = when - kSpin - Clock::now();
    if (nap > Clock::duration::zero()) {
#if defined(_WIN32)
        LARGE_INTEGER due{}; // negative: relative, in 100 ns
        due.QuadPart = -std::chrono::duration_cast<std::chrono::nanoseconds>(nap).count() / 100;
        if (m_timer != nullptr && SetWaitableTimer(m_timer, &due, 0, nullptr, nullptr, FALSE)) {
            WaitForSingleObject(m_timer, 100);
        }
#else
        std::this_thread::sleep_for(nap);
#endif
    }
    while (Clock::now() < when) {
        std::this_thread::yield();
    }
}

void FramePacer::waitTurn(bool vsync, int refreshHz) {
    if (vsync && refreshHz > 0) {
        // 92 %: short of a whole refresh, so the display stays the one to set the pace.
        const auto least = std::chrono::duration_cast<Clock::duration>(
            std::chrono::duration<double>(0.92 / static_cast<double>(refreshHz)));
        const auto turn = m_lastStart + least;
        if (Clock::now() < turn) {
            sleepUntil(turn);
        }
    }
    m_lastStart = Clock::now();
}

float FramePacer::smooth(float measured, bool vsync) {
    if (!vsync) {
        m_count = 0;
        return measured;
    }
    float sum = 0.0f;
    for (size_t i = 0; i < m_count; ++i) {
        sum += m_recent[i];
    }
    if (m_count > 0 && measured > 2.5f * sum / static_cast<float>(m_count)) {
        m_count = m_next = 0; // a hitch: honest time, then a fresh start
        return measured;
    }
    // Every frame time ends up counted in full, spread over the next few frames.
    m_recent[m_next] = measured;
    m_next = (m_next + 1) % m_recent.size();
    m_count = std::min(m_count + 1, m_recent.size());
    sum = 0.0f;
    for (size_t i = 0; i < m_count; ++i) {
        sum += m_recent[i];
    }
    return sum / static_cast<float>(m_count);
}

} // namespace sandbox
