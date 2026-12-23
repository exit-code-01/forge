// engine/src/assets/TextureCook.hpp  (PRIVATE)
//
// Turns an image into what the GPU samples (ADR-038, R4): BC7 (colour and
// data) or BC5 (normal maps) blocks with every mip level, or plain RGBA8 for
// small images and GPUs without block compression. Encoding is slow, so the
// result is kept on disk, keyed by the source's bytes; a later start reads it
// back without decoding the image at all. No Vulkan here: everything runs on
// worker threads.
#pragma once

#include "forge/assets/Assets.hpp"

#include <condition_variable>
#include <cstddef>
#include <cstdint>
#include <deque>
#include <future>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

namespace forge::assets {

enum class TexelFormat : uint32_t { Rgba8, Bc7, Bc5 };

struct CookedTexture {
    TexelFormat format = TexelFormat::Rgba8;
    uint32_t width = 0;
    uint32_t height = 0;
    // Bc7/Bc5: every mip level, largest first, tightly packed. Rgba8: the base
    // level only (VulkanTexture makes the rest).
    std::vector<uint8_t> data;
    bool fromCache = false;
};

struct CookOptions {
    TextureKind kind = TextureKind::Color;
    float alphaCutoff = 0.5f; // Cutout only
    bool halve = false;       // load one mip level down
    bool compress = true;     // false: the GPU has no block compression
    std::string cacheDir;     // "" = no disk cache
};

// GPU bytes of one mip level.
[[nodiscard]] size_t levelBytes(TexelFormat format, uint32_t width, uint32_t height);

// Throws if the image cannot be decoded. A cache file that does not check out
// is encoded again.
[[nodiscard]] CookedTexture cookTexture(ImageData image, const std::string& name,
                                        const CookOptions& options);

// A few threads that cook textures in the order they were handed in.
class TextureCooker {
public:
    TextureCooker();
    ~TextureCooker(); // finishes what is running, drops what is queued

    TextureCooker(const TextureCooker&) = delete;
    TextureCooker& operator=(const TextureCooker&) = delete;
    TextureCooker(TextureCooker&&) = delete;
    TextureCooker& operator=(TextureCooker&&) = delete;

    [[nodiscard]] std::future<CookedTexture> submit(ImageData image, std::string name,
                                                    CookOptions options);

private:
    void work();

    std::mutex m_mutex;
    std::condition_variable m_wake;
    std::deque<std::packaged_task<CookedTexture()>> m_jobs;
    bool m_stop = false;
    std::vector<std::thread> m_threads;
};

} // namespace forge::assets
