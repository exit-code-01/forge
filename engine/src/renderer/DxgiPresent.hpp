// engine/src/renderer/DxgiPresent.hpp  (PRIVATE — never leaves src/)
//
// Shows our pictures through DXGI instead of a Vulkan swapchain (ADR-043). For HDR on
// machines whose Vulkan driver offers no HDR surface: laptops where one GPU draws and the
// screen hangs on the other. Windows itself carries the picture across there, but only for
// Direct3D windows. So a small Direct3D 11 device on OUR GPU owns the window's swapchain and
// a few 16-bit float textures; Vulkan imports those and draws into them, and each finished
// one is copied into the window. One shared fence orders the two.
//
// Used by VulkanSwapchain only. Without Windows, or if anything is missing, create() is null.
#pragma once

#include "VulkanCommon.hpp"

#include <cstdint>
#include <memory>

struct GLFWwindow;

namespace forge {

class VulkanDevice;

class DxgiPresent {
public:
    static constexpr uint32_t kImages = 3;
    static constexpr VkFormat kFormat = VK_FORMAT_R16G16B16A16_SFLOAT; // scRGB: 1.0 = 80 nits

    static std::unique_ptr<DxgiPresent> create(const VulkanDevice& device, GLFWwindow* window,
                                               VkExtent2D extent, bool vsync);
    ~DxgiPresent();
    DxgiPresent(const DxgiPresent&) = delete;
    DxgiPresent& operator=(const DxgiPresent&) = delete;

    [[nodiscard]] VkImage image(uint32_t i) const;
    // Waits until the window takes another picture; which image to draw into.
    uint32_t acquire();
    // For the submit that draws image i: wait for / signal the fence at these values.
    [[nodiscard]] VkSemaphore fence() const;
    [[nodiscard]] uint64_t freeAt(uint32_t i) const; // its last copy into the window is done
    uint64_t drawnAt();                              // a new value, for present() to wait for
    // false: the window's swapchain has to be rebuilt.
    bool present(uint32_t i);

private:
    struct Impl;
    explicit DxgiPresent(std::unique_ptr<Impl> impl);
    std::unique_ptr<Impl> m_impl;
};

} // namespace forge
