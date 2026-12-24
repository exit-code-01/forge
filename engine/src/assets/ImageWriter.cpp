// engine/src/assets/ImageWriter.cpp - the ONLY TU that includes stb_image_write.
#include "forge/assets/ImageWriter.hpp"

#if defined(_MSC_VER)
#pragma warning(push)
#pragma warning(disable : 4244 4245 4100 4456 4457 4996)
#elif defined(__GNUC__) || defined(__clang__)
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wconversion"
#pragma GCC diagnostic ignored "-Wsign-conversion"
#pragma GCC diagnostic ignored "-Wdouble-promotion"
#pragma GCC diagnostic ignored "-Wold-style-cast"
#pragma GCC diagnostic ignored "-Wunused-parameter"
#endif

#define STB_IMAGE_WRITE_IMPLEMENTATION
#define STBI_WRITE_NO_STDIO // (the file is ours: paths and errors the C++ way)
#include <stb_image_write.h>

#if defined(_MSC_VER)
#pragma warning(pop)
#elif defined(__GNUC__) || defined(__clang__)
#pragma GCC diagnostic pop
#endif

#include <fstream>

namespace forge {

bool writeJpeg(const std::string& path, uint32_t width, uint32_t height,
               std::span<const uint8_t> rgba, int quality) {
    if (width == 0 || height == 0 || rgba.size() < size_t{width} * height * 4) {
        return false;
    }
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out) {
        return false;
    }
    const auto put = [](void* to, void* data, int size) {
        static_cast<std::ofstream*>(to)->write(static_cast<const char*>(data), size);
    };
    const int done = stbi_write_jpg_to_func(put, &out, static_cast<int>(width),
                                            static_cast<int>(height), 4, rgba.data(), quality);
    return done != 0 && out.good();
}

} // namespace forge
