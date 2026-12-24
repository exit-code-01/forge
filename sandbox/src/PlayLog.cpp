// sandbox/src/PlayLog.cpp - see PlayLog.hpp.
#include "PlayLog.hpp"

#include "forge/assets/ImageWriter.hpp"
#include "forge/core/Log.hpp"
#include "forge/renderer/Renderer.hpp"

#include <algorithm>
#include <cmath>
#include <ctime>
#include <format>
#include <regex>
#include <vector>

namespace sandbox {

namespace {
constexpr float kEvery = 2.0f; // seconds
constexpr size_t kKeep = 8;    // sessions

std::string clockText(const char* format) {
    const std::time_t t = std::chrono::system_clock::to_time_t(std::chrono::system_clock::now());
    std::tm local{};
#ifdef _WIN32
    localtime_s(&local, &t); // (the player's own clock; play.log runs on UTC, playlog.py knows)
#else
    localtime_r(&t, &local);
#endif
    char text[32];
    std::strftime(text, sizeof(text), format, &local);
    return text;
}

std::string clean(std::string s) { // one field of a table
    std::ranges::replace(s, '"', '\'');
    std::ranges::replace(s, '\n', ' ');
    return '"' + s + '"';
}

// Only folders this class has made itself (their names say so), oldest first.
void prune(const std::filesystem::path& root) {
    static const std::regex kOurs(R"(\d{4}-\d{2}-\d{2}_\d{6})");
    std::error_code ec;
    std::vector<std::filesystem::path> old;
    for (const auto& e : std::filesystem::directory_iterator(root, ec)) {
        if (e.is_directory(ec) && std::regex_match(e.path().filename().string(), kOurs) &&
            std::filesystem::exists(e.path() / "trace.csv", ec)) {
            old.push_back(e.path());
        }
    }
    std::ranges::sort(old);
    for (size_t i = 0; i + kKeep <= old.size(); ++i) {
        std::filesystem::remove_all(old[i], ec);
    }
}
} // namespace

PlayLog::~PlayLog() {
    if (m_writing.valid()) {
        m_writing.wait();
    }
}

void PlayLog::begin(const std::filesystem::path& folder) {
    if (running()) {
        return;
    }
    std::error_code ec;
    std::filesystem::create_directories(folder, ec);
    prune(folder);
    m_folder = folder / clockText("%Y-%m-%d_%H%M%S");
    std::filesystem::create_directories(m_folder, ec);
    m_trace.open(m_folder / "trace.csv", std::ios::trunc);
    if (!m_trace) {
        FORGE_WARN("playlog: cannot write to {}", m_folder.string());
        return;
    }
    m_trace << "clock,seconds,picture,x,y,z,yaw,pitch,view,ground,speed,ms,held,prompt,state,event\n";
    FORGE_INFO("playlog: {}", m_folder.string());
}

void PlayLog::note(const std::string& what) {
    if (running() && m_notes.size() < 16) {
        m_notes.push_back(what);
        m_next = 0.0f; // its picture is the next one
    }
}

int PlayLog::mark() {
    if (!running()) {
        return 0;
    }
    ++m_marks;
    note(std::format("MARK {}", m_marks));
    return m_marks;
}

void PlayLog::line(const Moment& now, const std::string& picture, const std::string& event) {
    m_trace << clockText("%H:%M:%S") << ','
            << std::format("{:.1f},{},{:.2f},{:.2f},{:.2f},{:.0f},{:.0f},{},{},{:.1f},{:.1f},", m_clock,
                           picture, now.at.x, now.at.y, now.at.z, now.yaw, now.pitch,
                           now.third ? "third" : "first", now.grounded ? 1 : 0,
                           std::hypot(now.velocity.x, now.velocity.z), now.frameMs)
            << clean(now.held) << ',' << clean(now.prompt) << ',' << clean(m_state) << ',' << clean(event)
            << '\n';
    m_trace.flush(); // whatever happens next, this is kept
}

void PlayLog::tick(float dt, const Moment& now, forge::Renderer& renderer) {
    if (!running()) {
        return;
    }
    m_clock += dt;
    m_next -= dt;
    if (auto shot = renderer.takeSnapshot(); shot && !m_name.empty()) {
        const std::string path = (m_folder / m_name).string();
        m_name.clear();
        // (a picture takes some milliseconds to pack: not in this frame)
        m_writing = std::async(std::launch::async, [path, s = std::move(*shot)] {
            return forge::writeJpeg(path, s.width, s.height, s.rgba);
        });
    }
    const bool free = m_name.empty() &&
                      (!m_writing.valid() ||
                       m_writing.wait_for(std::chrono::seconds(0)) == std::future_status::ready);
    if (m_next <= 0.0f && free) {
        m_next = kEvery;
        m_name = std::format("{:04}.jpg", ++m_count);
        renderer.requestSnapshot();
        std::string event;
        for (; !m_notes.empty(); m_notes.pop_front()) {
            event += (event.empty() ? "" : " | ") + m_notes.front();
        }
        line(now, m_name, event);
    }
}

} // namespace sandbox
