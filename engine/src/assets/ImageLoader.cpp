// engine/src/assets/ImageLoader.cpp — the ONLY TU that includes stb_image.
#include "forge/assets/Assets.hpp"
#include "forge/core/Log.hpp"

// stb_image's IMPLEMENTATION compiles inside this TU, so our warning wall
// would fire on stb's code — shield it; stb's warnings are not our problem.
#if defined(_MSC_VER)
#pragma warning(push)
#pragma warning(disable : 4244 4245 4100 4456 4457)
#elif defined(__GNUC__) || defined(__clang__)
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wconversion"
#pragma GCC diagnostic ignored "-Wsign-conversion"
#pragma GCC diagnostic ignored "-Wdouble-promotion"
#pragma GCC diagnostic ignored "-Wold-style-cast"
#pragma GCC diagnostic ignored "-Wunused-parameter"
#endif

#define STB_IMAGE_IMPLEMENTATION
#define STBI_ONLY_PNG
#define STBI_ONLY_JPEG
#include <stb_image.h>

#if defined(_MSC_VER)
#pragma warning(pop)
#elif defined(__GNUC__) || defined(__clang__)
#pragma GCC diagnostic pop
#endif

#include <algorithm>
#include <array>
#include <cmath>
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <string>

namespace forge::assets {

ImageData loadImage(const std::string& path) {
    int width = 0;
    int height = 0;
    int sourceChannels = 0;
    // Force RGBA8: one texel format through the whole engine (ADR-013).
    stbi_uc* pixels = stbi_load(path.c_str(), &width, &height, &sourceChannels, STBI_rgb_alpha);
    if (pixels == nullptr) {
        throw std::runtime_error("image import failed: " + path + " (" + stbi_failure_reason() +
                                 ")");
    }

    ImageData out;
    out.width = static_cast<uint32_t>(width);
    out.height = static_cast<uint32_t>(height);
    out.rgba.assign(pixels, pixels + static_cast<size_t>(width) * height * 4);
    stbi_image_free(pixels);

    FORGE_INFO("image imported: {} ({}x{}, {} source channels)", path, width, height,
               sourceChannels);
    return out;
}

std::optional<Grey16> loadGrey16(const std::string& path) {
    int width = 0;
    int height = 0;
    int channels = 0;
    stbi_us* pixels = stbi_load_16(path.c_str(), &width, &height, &channels, STBI_grey);
    if (pixels == nullptr) {
        FORGE_ERROR("image import failed: {} ({})", path, stbi_failure_reason());
        return std::nullopt;
    }
    Grey16 out;
    out.width = static_cast<uint32_t>(width);
    out.height = static_cast<uint32_t>(height);
    out.values.assign(pixels, pixels + static_cast<size_t>(width) * static_cast<size_t>(height));
    stbi_image_free(pixels);
    return out;
}

ImageData loadImageFromMemory(const uint8_t* bytes, size_t size, const std::string& name) {
    int width = 0;
    int height = 0;
    int sourceChannels = 0;
    stbi_uc* pixels = stbi_load_from_memory(bytes, static_cast<int>(size), &width, &height,
                                            &sourceChannels, STBI_rgb_alpha);
    if (pixels == nullptr) {
        throw std::runtime_error("image decode failed: " + name + " (" + stbi_failure_reason() +
                                 ")");
    }
    ImageData out;
    out.width = static_cast<uint32_t>(width);
    out.height = static_cast<uint32_t>(height);
    out.rgba.assign(pixels, pixels + static_cast<size_t>(width) * height * 4);
    stbi_image_free(pixels);
    FORGE_INFO("image decoded: {} ({}x{}, {} source channels)", name, width, height,
               sourceChannels);
    return out;
}

namespace {

ImageData openBytes(std::vector<uint8_t> bytes, const std::string& name) {
    int width = 0;
    int height = 0;
    int sourceChannels = 0;
    if (bytes.empty() || stbi_info_from_memory(bytes.data(), static_cast<int>(bytes.size()), &width,
                                               &height, &sourceChannels) == 0) {
        throw std::runtime_error("image import failed: " + name + " (not a readable PNG or JPEG)");
    }
    ImageData out;
    out.width = static_cast<uint32_t>(width);
    out.height = static_cast<uint32_t>(height);
    out.file = std::move(bytes);
    return out;
}

} // namespace

ImageData openImage(const std::string& path) {
    std::ifstream file(path, std::ios::binary);
    std::vector<uint8_t> bytes((std::istreambuf_iterator<char>(file)),
                               std::istreambuf_iterator<char>());
    return openBytes(std::move(bytes), path);
}

ImageData openImageFromMemory(const uint8_t* bytes, size_t size, const std::string& name) {
    return openBytes(std::vector<uint8_t>(bytes, bytes + size), name);
}

void decodeImage(ImageData& image, const std::string& name) {
    if (!image.file.empty()) {
        image = loadImageFromMemory(image.file.data(), image.file.size(), name);
    }
}

ImageData halveImage(const ImageData& image, TextureKind kind) {
    // What a texel byte means, and back. Color averages light, not sRGB codes.
    static const std::array<float, 256> kLinear = [] {
        std::array<float, 256> table{};
        for (size_t i = 0; i < table.size(); ++i) {
            const float c = static_cast<float>(i) / 255.0f;
            table[i] = c <= 0.04045f ? c / 12.92f : std::pow((c + 0.055f) / 1.055f, 2.4f);
        }
        return table;
    }();
    const auto toByte = [](float unit) {
        return static_cast<uint8_t>(std::clamp(unit, 0.0f, 1.0f) * 255.0f + 0.5f);
    };
    const auto encode = [&](float linear) {
        return toByte(linear <= 0.0031308f ? linear * 12.92f
                                           : 1.055f * std::pow(linear, 1.0f / 2.4f) - 0.055f);
    };

    ImageData out;
    out.width = std::max(image.width / 2, 1u);
    out.height = std::max(image.height / 2, 1u);
    out.rgba.resize(size_t{4} * out.width * out.height);
    const size_t stepX = image.width > 1 ? 4 : 0; // to the right-hand source texel
    const size_t stepY = image.height > 1 ? size_t{4} * image.width : 0;
    const uint8_t* const source = image.rgba.data(); // raw pointers: fast in debug builds too
    const float* const linear = kLinear.data();
    const bool cutout = kind == TextureKind::Cutout;
    const bool color = kind == TextureKind::Color || cutout;
    uint8_t* dst = out.rgba.data();
    for (uint32_t y = 0; y < out.height; ++y) {
        const uint8_t* src = source + size_t{y} * 2 * stepY;
        for (uint32_t x = 0; x < out.width; ++x, src += 2 * stepX, dst += 4) {
            float mean[4]; // of the four texels: 0..1, linear light for colour
            for (int c = 0; c < 4; ++c) {
                const uint8_t a = src[c];
                const uint8_t b = src[stepX + static_cast<size_t>(c)];
                const uint8_t d = src[stepY + static_cast<size_t>(c)];
                const uint8_t e = src[stepX + stepY + static_cast<size_t>(c)];
                mean[c] = color && c < 3 ? 0.25f * (linear[a] + linear[b] + linear[d] + linear[e])
                                         : static_cast<float>(a + b + d + e) / (4.0f * 255.0f);
            }
            if (cutout && mean[3] > 0.0f) { // each colour counts by its alpha
                const float wa = src[3];
                const float wb = src[stepX + 3];
                const float wd = src[stepY + 3];
                const float we = src[stepX + stepY + 3];
                const float k = 1.0f / (wa + wb + wd + we);
                for (size_t c = 0; c < 3; ++c) {
                    mean[c] =
                        k * (wa * linear[src[c]] + wb * linear[src[stepX + c]] +
                             wd * linear[src[stepY + c]] + we * linear[src[stepX + stepY + c]]);
                }
            }
            if (kind == TextureKind::Normal) {
                const float nx = mean[0] * 2.0f - 1.0f;
                const float ny = mean[1] * 2.0f - 1.0f;
                const float nz = mean[2] * 2.0f - 1.0f;
                const float length = std::sqrt(nx * nx + ny * ny + nz * nz);
                const float k = length > 1e-4f ? 0.5f / length : 0.0f; // 0: opposite normals
                mean[0] = nx * k + 0.5f;
                mean[1] = ny * k + 0.5f;
                mean[2] = length > 1e-4f ? nz * k + 0.5f : 1.0f;
            }
            for (int c = 0; c < 4; ++c) {
                dst[c] = color && c < 3 ? encode(mean[c]) : toByte(mean[c]);
            }
        }
    }
    return out;
}

namespace {

// The smallest alpha byte that passes `alpha >= cutoff`.
size_t passingByte(float cutoff) {
    return static_cast<size_t>(std::clamp(std::ceil(cutoff * 255.0f), 1.0f, 255.0f));
}

} // namespace

float alphaCoverage(const ImageData& image, float cutoff) {
    const size_t least = passingByte(cutoff);
    size_t passed = 0;
    for (size_t i = 3; i < image.rgba.size(); i += 4) {
        passed += image.rgba[i] >= least ? 1u : 0u;
    }
    return static_cast<float>(passed) /
           static_cast<float>(std::max<size_t>(image.rgba.size() / 4, 1));
}

void restoreAlphaCoverage(ImageData& image, float cutoff, float coverage) {
    std::array<size_t, 256> count{};
    for (size_t i = 3; i < image.rgba.size(); i += 4) {
        ++count[image.rgba[i]];
    }
    // Walk down from full alpha to the value that `coverage` of the texels
    // reach; scaling makes that value the one that just passes.
    const float wanted = coverage * static_cast<float>(image.rgba.size() / 4);
    size_t value = 256;
    size_t reached = 0;
    while (value > 1 && static_cast<float>(reached) < wanted) {
        --value;
        reached += count[value];
    }
    if (value > 255) {
        return; // nothing is meant to pass
    }
    const float scale = static_cast<float>(passingByte(cutoff)) / static_cast<float>(value);
    for (size_t i = 3; i < image.rgba.size(); i += 4) {
        const float scaled = std::ceil(static_cast<float>(image.rgba[i]) * scale - 0.01f);
        image.rgba[i] = static_cast<uint8_t>(std::min(scaled, 255.0f));
    }
}

} // namespace forge::assets
