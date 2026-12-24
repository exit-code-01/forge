// sandbox/src/PlayLog.hpp - what a play-through looked like, for whoever repairs it afterwards (ADR-049).
//
// While somebody plays, every two seconds a small picture and one line: the time, where the player
// stood, which way they looked, what the scripts say (room, hull, what is held, what is asked of
// them). What is remarkable (a death, a blow, a mark made with F8) gets a line and a picture at
// once. playlog.py lays it beside play.log.
//   playlog/<date_time>/trace.csv, NNNN.jpg       read it with tools/dev/playlog.py
// It stays on this machine. The newest sessions are kept, older ones of its own go.
#pragma once

#include <glm/glm.hpp>

#include <chrono>
#include <cstdint>
#include <deque>
#include <filesystem>
#include <fstream>
#include <future>
#include <string>

namespace forge {
class Renderer;
}

namespace sandbox {

class PlayLog {
public:
    ~PlayLog();

    struct Moment {
        glm::vec3 at{0.0f};
        glm::vec3 velocity{0.0f};
        float yaw = 0.0f, pitch = 0.0f; // degrees
        bool third = false;
        bool grounded = false;
        float frameMs = 0.0f;
        std::string held;
        std::string prompt;
    };

    void begin(const std::filesystem::path& folder); // does nothing the second time
    [[nodiscard]] bool running() const { return m_trace.is_open(); }
    void say(std::string state) { m_state = std::move(state); } // the scripts' own words, every so often
    void note(const std::string& what);                        // now, with a picture
    // Once per drawn frame while the game runs (not in menus). dt: real seconds.
    void tick(float dt, const Moment& now, forge::Renderer& renderer);
    [[nodiscard]] int marks() const { return m_marks; }
    int mark(); // F8: which one it is

private:
    void line(const Moment& now, const std::string& picture, const std::string& event);

    std::filesystem::path m_folder;
    std::ofstream m_trace;
    std::string m_state;
    std::deque<std::string> m_notes; // waiting for their picture
    std::string m_name;              // of the picture that is on its way
    std::future<bool> m_writing;
    float m_clock = 0.0f;
    float m_next = 0.0f;
    int m_count = 0;
    int m_marks = 0;
};

} // namespace sandbox
