// engine/src/assets/TextureCook.cpp - see TextureCook.hpp.
#include "assets/TextureCook.hpp"

#include "forge/core/Log.hpp"

#include <bc7enc.h>
#include <stb_dxt.h>

#include <algorithm>
#include <array>
#include <bit>
#include <chrono>
#include <cstring>
#include <exception>
#include <filesystem>
#include <format>
#include <fstream>
#include <system_error>
#include <utility>

namespace forge::assets {

namespace {

// Raise it whenever the same source would cook to different bytes (encoder,
// its settings, mip filtering): old cache files are then left unread.
constexpr uint32_t kCookVersion = 1;
// Smaller images gain nothing worth a cache file and may be pixel art.
constexpr uint32_t kSmallestCompressed = 64;

struct CacheHeader {
    char magic[4];
    uint32_t version;
    uint32_t format;
    uint32_t width;
    uint32_t height;
    uint32_t reserved;
    uint64_t dataBytes;
    uint64_t dataHash;
};
constexpr char kMagic[4] = {'F', 'T', 'E', 'X'};

// A fast 64-bit hash, eight bytes at a time. Not for hostile input: it names
// cache files and catches damaged ones.
uint64_t hashBytes(const void* data, size_t size, uint64_t seed) {
    const auto* bytes = static_cast<const uint8_t*>(data);
    uint64_t hash = seed ^ (size * 0x9E3779B97F4A7C15ull);
    const auto mix = [&](uint64_t word) {
        hash = (hash ^ word) * 0xFF51AFD7ED558CCDull;
        hash ^= hash >> 32;
    };
    size_t i = 0;
    for (; i + 8 <= size; i += 8) {
        uint64_t word = 0;
        std::memcpy(&word, bytes + i, 8);
        mix(word);
    }
    if (i < size) {
        uint64_t word = 0;
        std::memcpy(&word, bytes + i, size - i);
        mix(word);
    }
    return hash;
}

size_t chainBytes(TexelFormat format, uint32_t width, uint32_t height) {
    size_t total = 0;
    for (int i = 0, levels = std::bit_width(std::max(width, height)); i < levels; ++i) {
        total += levelBytes(format, std::max(width >> i, 1u), std::max(height >> i, 1u));
    }
    return total;
}

// Appends the 16-byte blocks of one level. Blocks past the edge repeat it.
void encodeLevel(const ImageData& level, TexelFormat format,
                 const bc7enc_compress_block_params& params, std::vector<uint8_t>& out) {
    std::array<uint8_t, 64> texels{}; // 4x4 RGBA
    std::array<uint8_t, 32> rg{};     // 4x4 RG
    size_t at = out.size();
    out.resize(at + levelBytes(format, level.width, level.height));
    for (uint32_t y = 0; y < level.height; y += 4) {
        for (uint32_t x = 0; x < level.width; x += 4, at += 16) {
            for (uint32_t row = 0; row < 4; ++row) {
                const size_t sy = std::min(y + row, level.height - 1);
                for (uint32_t column = 0; column < 4; ++column) {
                    const size_t sx = std::min(x + column, level.width - 1);
                    std::memcpy(&texels[(row * 4 + column) * 4],
                                &level.rgba[(sy * level.width + sx) * 4], 4);
                }
            }
            if (format == TexelFormat::Bc5) {
                for (size_t i = 0; i < 16; ++i) {
                    rg[i * 2] = texels[i * 4];
                    rg[i * 2 + 1] = texels[i * 4 + 1];
                }
                stb_compress_bc5_block(&out[at], rg.data());
            } else {
                bc7enc_compress_block(&out[at], texels.data(), &params);
            }
        }
    }
}

// The whole mip chain of `base` as blocks.
std::vector<uint8_t> encodeChain(ImageData base, TexelFormat format, TextureKind kind,
                                 float alphaCutoff) {
    static std::once_flag once;
    std::call_once(once, bc7enc_compress_block_init);
    bc7enc_compress_block_params params;
    bc7enc_compress_block_params_init(&params);
    // Plain RGB error for every map: it came out closer to the source than the
    // perceptual weights (on albedo and ORM alike) and a third faster. Four
    // partition patterns lose 0.3 dB against all of them at twice the speed.
    bc7enc_compress_block_params_init_linear_weights(&params);
    params.m_max_partitions = 4;

    const bool cutout = kind == TextureKind::Cutout;
    const float coverage = cutout ? alphaCoverage(base, alphaCutoff) : 0.0f;
    std::vector<uint8_t> out;
    out.reserve(chainBytes(format, base.width, base.height));
    encodeLevel(base, format, params, out);
    ImageData level = std::move(base);
    while (level.width > 1 || level.height > 1) {
        level = halveImage(level, kind);
        if (cutout) { // on a copy: the next level averages the true alpha
            ImageData scaled = level;
            restoreAlphaCoverage(scaled, alphaCutoff, coverage);
            encodeLevel(scaled, format, params, out);
        } else {
            encodeLevel(level, format, params, out);
        }
    }
    return out;
}

// False (and an untouched `out`) if there is no file or it is not exactly what
// `out` describes.
bool readCache(const std::filesystem::path& path, size_t dataBytes, CookedTexture& out) {
    std::ifstream file(path, std::ios::binary);
    if (!file) {
        return false;
    }
    CacheHeader header{};
    std::vector<uint8_t> data(dataBytes);
    const bool ok =
        file.read(reinterpret_cast<char*>(&header), sizeof(header)) &&
        std::memcmp(header.magic, kMagic, sizeof(kMagic)) == 0 && header.version == kCookVersion &&
        header.format == static_cast<uint32_t>(out.format) && header.width == out.width &&
        header.height == out.height && header.dataBytes == dataBytes &&
        file.read(reinterpret_cast<char*>(data.data()), static_cast<std::streamsize>(dataBytes)) &&
        file.peek() == std::ifstream::traits_type::eof() &&
        hashBytes(data.data(), data.size(), kCookVersion) == header.dataHash;
    if (!ok) {
        FORGE_WARN("texture cache: {} is damaged; encoding again", path.filename().string());
        return false;
    }
    out.data = std::move(data);
    out.fromCache = true;
    return true;
}

// Under a temporary name first, then renamed: several games may start at once.
// A failure only costs the next start some time.
void writeCache(const std::filesystem::path& path, const CookedTexture& texture) {
    std::error_code error;
    std::filesystem::create_directories(path.parent_path(), error);
    std::filesystem::path temporary = path;
    // Unique among processes and threads: a clock stamp and a stack address.
    const auto stamp = std::chrono::steady_clock::now().time_since_epoch().count();
    temporary += std::format(".{:x}.{:x}.tmp", static_cast<uint64_t>(stamp),
                             reinterpret_cast<uintptr_t>(&error));
    CacheHeader header{};
    std::memcpy(header.magic, kMagic, sizeof(kMagic));
    header.version = kCookVersion;
    header.format = static_cast<uint32_t>(texture.format);
    header.width = texture.width;
    header.height = texture.height;
    header.dataBytes = texture.data.size();
    header.dataHash = hashBytes(texture.data.data(), texture.data.size(), kCookVersion);
    bool written = false;
    {
        std::ofstream file(temporary, std::ios::binary | std::ios::trunc);
        file.write(reinterpret_cast<const char*>(&header), sizeof(header));
        file.write(reinterpret_cast<const char*>(texture.data.data()),
                   static_cast<std::streamsize>(texture.data.size()));
        file.close();
        written = !file.fail();
    }
    if (written) {
        std::filesystem::rename(temporary, path, error);
    }
    if (!written || error) {
        std::filesystem::remove(temporary, error);
    }
}

// One mip level down, keeping the share of a cut-out that passes its test.
ImageData halved(const ImageData& image, TextureKind kind, float alphaCutoff) {
    ImageData out = halveImage(image, kind);
    if (kind == TextureKind::Cutout) {
        restoreAlphaCoverage(out, alphaCutoff, alphaCoverage(image, alphaCutoff));
    }
    return out;
}

} // namespace

size_t levelBytes(TexelFormat format, uint32_t width, uint32_t height) {
    if (format == TexelFormat::Rgba8) {
        return size_t{4} * width * height;
    }
    return size_t{16} * ((width + 3) / 4) * ((height + 3) / 4);
}

CookedTexture cookTexture(ImageData image, const std::string& name, const CookOptions& options) {
    CookedTexture out;
    out.width = options.halve ? std::max(image.width / 2, 1u) : image.width;
    out.height = options.halve ? std::max(image.height / 2, 1u) : image.height;
    const bool compress =
        options.compress && std::min(out.width, out.height) >= kSmallestCompressed;
    if (compress) {
        out.format = options.kind == TextureKind::Normal ? TexelFormat::Bc5 : TexelFormat::Bc7;
    }

    std::filesystem::path cached;
    if (compress && !options.cacheDir.empty()) {
        // Everything the result depends on.
        const uint32_t settings[5] = {
            kCookVersion, static_cast<uint32_t>(options.kind), options.halve ? 1u : 0u,
            options.kind == TextureKind::Cutout ? std::bit_cast<uint32_t>(options.alphaCutoff) : 0u,
            image.file.empty() ? image.width : 0u}; // raw texels: their shape too
        const std::vector<uint8_t>& source = image.file.empty() ? image.rgba : image.file;
        const uint64_t key =
            hashBytes(source.data(), source.size(), hashBytes(settings, sizeof(settings), 0));
        cached = std::filesystem::path(options.cacheDir) / std::format("{:016x}.ftex", key);
        if (readCache(cached, chainBytes(out.format, out.width, out.height), out)) {
            return out;
        }
    }

    decodeImage(image, name);
    if (options.halve) {
        image = halved(image, options.kind, options.alphaCutoff);
    }
    out.data = compress
                   ? encodeChain(std::move(image), out.format, options.kind, options.alphaCutoff)
                   : std::move(image.rgba);
    if (!cached.empty()) {
        writeCache(cached, out);
    }
    return out;
}

TextureCooker::TextureCooker() {
    // Leave the main thread and the driver a core each.
    const uint32_t cores = std::thread::hardware_concurrency();
    const uint32_t count = std::clamp(cores > 2 ? cores - 2 : 1u, 1u, 12u);
    for (uint32_t i = 0; i < count; ++i) {
        m_threads.emplace_back([this] { work(); });
    }
}

TextureCooker::~TextureCooker() {
    {
        const std::lock_guard lock(m_mutex);
        m_stop = true;
    }
    m_wake.notify_all();
    for (std::thread& thread : m_threads) {
        thread.join();
    }
}

std::future<CookedTexture> TextureCooker::submit(ImageData image, std::string name,
                                                 CookOptions options) {
    std::packaged_task<CookedTexture()> job(
        [image = std::move(image), name = std::move(name), options = std::move(options)]() mutable {
            return cookTexture(std::move(image), name, options);
        });
    std::future<CookedTexture> result = job.get_future();
    {
        const std::lock_guard lock(m_mutex);
        m_jobs.push_back(std::move(job));
    }
    m_wake.notify_one();
    return result;
}

void TextureCooker::work() {
    for (;;) {
        std::packaged_task<CookedTexture()> job;
        {
            std::unique_lock lock(m_mutex);
            m_wake.wait(lock, [this] { return m_stop || !m_jobs.empty(); });
            if (m_stop) {
                return;
            }
            job = std::move(m_jobs.front());
            m_jobs.pop_front();
        }
        job(); // an exception goes to whoever waits for the result
    }
}

} // namespace forge::assets
