// engine/include/forge/assets/ImageWriter.hpp - a picture onto disk (ADR-049).
#pragma once

#include <cstdint>
#include <span>
#include <string>

namespace forge {

// 8-bit RGBA, rows from the top, as a JPEG (alpha is dropped). False when it could not be written.
// Safe to call from any thread.
[[nodiscard]] bool writeJpeg(const std::string& path, uint32_t width, uint32_t height,
                             std::span<const uint8_t> rgba, int quality = 78);

} // namespace forge
