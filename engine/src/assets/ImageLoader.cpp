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
    const bool color = kind == TextureKind::Color;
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

} // namespace forge::assets
