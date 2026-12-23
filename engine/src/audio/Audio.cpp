// engine/src/audio/Audio.cpp — the ONLY TU that includes miniaudio.
#include "forge/audio/Audio.hpp"
#include "forge/core/Log.hpp"

#include <glm/geometric.hpp>

#include <algorithm>
#include <filesystem>
#include <memory>
#include <unordered_map>
#include <vector>

// miniaudio's implementation compiles inside this TU; shield it from our
// warning wall (its warnings are not our problem — ADR-016 precedent).
#if defined(_MSC_VER)
#pragma warning(push)
#pragma warning(disable : 4244 4245 4100 4456 4457 4701 4702)
#elif defined(__GNUC__) || defined(__clang__)
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wconversion"
#pragma GCC diagnostic ignored "-Wsign-conversion"
#pragma GCC diagnostic ignored "-Wdouble-promotion"
#pragma GCC diagnostic ignored "-Wold-style-cast"
#pragma GCC diagnostic ignored "-Wunused-parameter"
#pragma GCC diagnostic ignored "-Wunused-function"
#endif

#define MINIAUDIO_IMPLEMENTATION
#define MA_NO_ENCODING // we play sounds, we don't write files
#include <miniaudio.h>

#if defined(_MSC_VER)
#pragma warning(pop)
#elif defined(__GNUC__) || defined(__clang__)
#pragma GCC diagnostic pop
#endif

namespace forge {

struct Audio::Impl {
    ma_engine engine{};
    bool ok = false;
    // One-shots: owned until they finish, then reaped by update(). Owning by
    // unique_ptr keeps each ma_sound at a stable address (miniaudio stores
    // internal pointers into the voice, so it must not move).
    std::vector<std::unique_ptr<ma_sound>> oneShots;
    // Looping voices keyed by handle (ambient/music). Persist until stop().
    std::unordered_map<uint32_t, std::unique_ptr<ma_sound>> loops;
    uint32_t nextHandle = 1; // 0 stays reserved for the null handle
    // Everything but speech goes through here, so that speech can turn it down.
    ma_sound_group world{};
    std::unique_ptr<ma_sound> speech;
    float speechVolume = 1.0f; // of this line,
    float speechKnob = 1.0f;   // and as the player set it
    bool speechPaused = false;
    bool speechEnding = false; // fading out: gone once it stopped
    glm::vec3 listenerPos{0.0f};
    glm::vec3 listenerRight{1.0f, 0.0f, 0.0f};

    void start(const std::string& path, float volume, float pitch, float pan) {
        // A self-owned voice with its OWN volume — overlapping plays mix, and
        // one quiet SFX no longer drags the whole mix down.
        auto snd = std::make_unique<ma_sound>();
        const ma_result r = ma_sound_init_from_file(&engine, path.c_str(), MA_SOUND_FLAG_DECODE,
                                                    &world, nullptr, snd.get());
        if (r != MA_SUCCESS) {
            FORGE_WARN("audio: failed to load {} (result {})", path, static_cast<int>(r));
            return;
        }
        ma_sound_set_volume(snd.get(), volume);
        ma_sound_set_pitch(snd.get(), std::clamp(pitch, 0.25f, 4.0f));
        ma_sound_set_pan(snd.get(), std::clamp(pan, -1.0f, 1.0f));
        ma_sound_start(snd.get());
        oneShots.push_back(std::move(snd));
    }

    void duck(bool on) {
        constexpr float kDucked = 0.40f;
        ma_sound_group_set_fade_in_milliseconds(&world, -1.0f, on ? kDucked : 1.0f,
                                                on ? 220 : 900); // -1: from where it is now
    }
    void dropSpeech() {
        if (speech) {
            ma_sound_uninit(speech.get());
            speech.reset();
        }
        speechEnding = false;
    }
};

Audio::Audio() : m_impl(std::make_unique<Impl>()) {
    ma_result result = ma_engine_init(nullptr, &m_impl->engine);
    if (result == MA_SUCCESS) {
        result = ma_sound_group_init(&m_impl->engine, 0, nullptr, &m_impl->world);
        if (result != MA_SUCCESS) {
            ma_engine_uninit(&m_impl->engine);
        }
    }
    if (result == MA_SUCCESS) {
        m_impl->ok = true;
        FORGE_INFO("audio: miniaudio engine up ({} Hz)",
                   ma_engine_get_sample_rate(&m_impl->engine));
    } else {
        // Headless/CI or exotic hardware: sound off, engine alive.
        FORGE_WARN("audio: no usable device (miniaudio result {}), sound disabled",
                   static_cast<int>(result));
    }
}

Audio::~Audio() {
    if (!m_impl->ok) {
        return;
    }
    // Voices must die before the engine that owns their data path.
    for (auto& s : m_impl->oneShots) {
        ma_sound_uninit(s.get());
    }
    for (auto& [id, s] : m_impl->loops) {
        ma_sound_uninit(s.get());
    }
    m_impl->dropSpeech();
    ma_sound_group_uninit(&m_impl->world);
    ma_engine_uninit(&m_impl->engine);
}

bool Audio::available() const { return m_impl->ok; }

void Audio::setMasterVolume(float volume) {
    if (m_impl->ok) {
        ma_engine_set_volume(&m_impl->engine, volume);
    }
}

void Audio::play(const std::string& path, float volume, float pitch) {
    if (m_impl->ok) {
        m_impl->start(path, volume, pitch, 0.0f);
    }
}

void Audio::playAt(const std::string& path, const glm::vec3& position, float volume, float pitch) {
    if (!m_impl->ok) {
        return;
    }
    const glm::vec3 to = position - m_impl->listenerPos;
    const float dist = glm::length(to);
    // Inverse-square-ish rolloff with a 5 m knee; inaudible things don't
    // cost a voice.
    const float gain = volume / (1.0f + (dist / 5.0f) * (dist / 5.0f));
    if (gain < 0.01f) {
        return;
    }
    const float pan = dist > 0.2f ? glm::dot(to / dist, m_impl->listenerRight) * 0.8f : 0.0f;
    m_impl->start(path, gain, pitch, pan);
}

void Audio::setListener(const glm::vec3& position, const glm::vec3& right) {
    m_impl->listenerPos = position;
    m_impl->listenerRight = right;
}

SoundHandle Audio::playLoop(const std::string& path, float volume) {
    if (!m_impl->ok) {
        return {};
    }
    auto snd = std::make_unique<ma_sound>();
    // STREAM: ambient/music are long; don't decode minutes of audio into RAM.
    const ma_result r = ma_sound_init_from_file(&m_impl->engine, path.c_str(), MA_SOUND_FLAG_STREAM,
                                                &m_impl->world, nullptr, snd.get());
    if (r != MA_SUCCESS) {
        FORGE_WARN("audio: failed to load loop {} (result {})", path, static_cast<int>(r));
        return {};
    }
    ma_sound_set_looping(snd.get(), MA_TRUE);
    ma_sound_set_volume(snd.get(), volume);
    ma_sound_start(snd.get());
    const uint32_t id = m_impl->nextHandle++;
    m_impl->loops.emplace(id, std::move(snd));
    return {id};
}

void Audio::setVolume(SoundHandle handle, float volume) {
    if (!m_impl->ok || !handle.valid()) {
        return;
    }
    const auto it = m_impl->loops.find(handle.value);
    if (it != m_impl->loops.end()) {
        ma_sound_set_volume(it->second.get(), volume);
    }
}

void Audio::stop(SoundHandle handle) {
    if (!m_impl->ok || !handle.valid()) {
        return;
    }
    const auto it = m_impl->loops.find(handle.value);
    if (it != m_impl->loops.end()) {
        ma_sound_uninit(it->second.get());
        m_impl->loops.erase(it);
    }
}

bool Audio::speak(const std::string& path, float volume) {
    if (!m_impl->ok) {
        return false;
    }
    m_impl->dropSpeech();
    std::error_code ec;
    if (!std::filesystem::exists(path, ec)) { // (loading in the background would not say so)
        FORGE_WARN("audio: no spoken line {}", path);
        m_impl->duck(false);
        return false;
    }
    auto snd = std::make_unique<ma_sound>();
    if (ma_sound_init_from_file(&m_impl->engine, path.c_str(),
                                MA_SOUND_FLAG_DECODE | MA_SOUND_FLAG_ASYNC, nullptr, nullptr,
                                snd.get()) != MA_SUCCESS) {
        FORGE_WARN("audio: failed to load {}", path);
        m_impl->duck(false);
        return false;
    }
    m_impl->speechVolume = volume;
    ma_sound_set_volume(snd.get(), volume * m_impl->speechKnob);
    ma_sound_start(snd.get());
    m_impl->speech = std::move(snd);
    m_impl->speechPaused = false;
    m_impl->duck(true);
    return true;
}

void Audio::setSpeechVolume(float volume) {
    if (volume != m_impl->speechKnob) {
        m_impl->speechKnob = volume;
        if (m_impl->speech) {
            ma_sound_set_volume(m_impl->speech.get(), m_impl->speechVolume * volume);
        }
    }
}

void Audio::hush(float fadeSeconds) {
    if (m_impl->speech && !m_impl->speechEnding) {
        ma_sound_stop_with_fade_in_milliseconds(
            m_impl->speech.get(), static_cast<ma_uint64>((std::max)(fadeSeconds, 0.0f) * 1000.0f));
        m_impl->speechEnding = true;
        m_impl->speechPaused = false;
        m_impl->duck(false);
    }
}

bool Audio::speaking() const { return m_impl->speech != nullptr && !m_impl->speechEnding; }

void Audio::pauseSpeech(bool paused) {
    if (m_impl->speech && !m_impl->speechEnding && paused != m_impl->speechPaused) {
        m_impl->speechPaused = paused;
        if (paused) {
            ma_sound_stop(m_impl->speech.get()); // keeps its place
        } else {
            ma_sound_start(m_impl->speech.get());
        }
    }
}

void Audio::update() {
    if (!m_impl->ok) {
        return;
    }
    if (m_impl->speech) {
        if (m_impl->speechEnding ? !ma_sound_is_playing(m_impl->speech.get())
                                 : ma_sound_at_end(m_impl->speech.get()) == MA_TRUE) {
            const bool turnUp = !m_impl->speechEnding;
            m_impl->dropSpeech();
            if (turnUp) {
                m_impl->duck(false);
            }
        }
    }
    // Reap finished one-shots. erase-remove: uninit the dead voices, then drop.
    auto& v = m_impl->oneShots;
    for (auto it = v.begin(); it != v.end();) {
        if (ma_sound_at_end(it->get())) {
            ma_sound_uninit(it->get());
            it = v.erase(it);
        } else {
            ++it;
        }
    }
}

} // namespace forge
