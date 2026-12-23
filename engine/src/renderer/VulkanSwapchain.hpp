// engine/src/renderer/VulkanSwapchain.hpp  (PRIVATE — never leaves src/)
//
// The ring of images we share with the OS compositor: acquire one, render
// into it, present it back. Policy (kept boring on purpose):
//   format:  B8G8R8A8_SRGB when offered (gamma-correct for free), else first
//   present: FIFO — vsync, the only mode Vulkan guarantees to exist
//   count:   driver minimum + 1, so acquire doesn't stall on the driver
// Resize/out-of-date is handled by DESTROYING and REBUILDING this object —
// the Renderer holds it by unique_ptr for exactly that reason.
#pragma once

#include "VulkanCommon.hpp"

#include <cstdint>
#include <memory>
#include <stdexcept>
#include <vector>

struct GLFWwindow;

namespace forge {

class VulkanDevice;
class DxgiPresent;

// Thrown (nothing created) when a swapchain cannot be built right now but
// will be later: a 0x0 surface (minimised) or OUT_OF_DATE / SURFACE_LOST /
// NATIVE_WINDOW_IN_USE at creation. The renderer defers and retries.
class SwapchainRetry : public std::runtime_error {
public:
    using std::runtime_error::runtime_error;
};

class VulkanSwapchain {
public:
    // hdr: a 16-bit float surface, if there is one (see hdr()). If the driver has none, the
    // same picture through a Direct3D window (DxgiPresent), if that works.
    // vsync: FIFO; otherwise MAILBOX when the surface offers it, else FIFO.
    VulkanSwapchain(const VulkanDevice& device, GLFWwindow* window, VkSurfaceKHR surface,
                    uint32_t width, uint32_t height, bool vsync = true, bool hdr = false);
    ~VulkanSwapchain();

    VulkanSwapchain(const VulkanSwapchain&) = delete;
    VulkanSwapchain& operator=(const VulkanSwapchain&) = delete;
    VulkanSwapchain(VulkanSwapchain&&) = delete;
    VulkanSwapchain& operator=(VulkanSwapchain&&) = delete;

    // One frame: acquire (as vkAcquireNextImageKHR), submit with these two semaphores, present
    // (as vkQueuePresentKHR). available and finished are the caller's; Direct3D has its own.
    VkResult acquire(VkSemaphore available, uint32_t& index);
    [[nodiscard]] VkSemaphoreSubmitInfo waitFor(VkSemaphore available, uint32_t index) const;
    [[nodiscard]] VkSemaphoreSubmitInfo signals(VkSemaphore finished);
    VkResult present(VkQueue queue, VkSemaphore finished, uint32_t index);
    // The layout an image has to be left in.
    [[nodiscard]] VkImageLayout finalLayout() const;

    [[nodiscard]] VkFormat format() const { return m_format; }
    [[nodiscard]] bool hdr() const { return m_hdr; } // linear, 1.0 = 80 nits (scRGB)
    [[nodiscard]] VkExtent2D extent() const { return m_extent; }
    [[nodiscard]] uint32_t imageCount() const { return static_cast<uint32_t>(m_images.size()); }
    [[nodiscard]] VkImage image(uint32_t i) const { return m_images[i]; }
    [[nodiscard]] VkImageView view(uint32_t i) const { return m_views[i]; }
    [[nodiscard]] VkPresentModeKHR presentMode() const { return m_presentMode; }

private:
    void makeViews();

    VkDevice m_device = VK_NULL_HANDLE; // borrowed, for the dtor
    std::unique_ptr<DxgiPresent> m_dxgi; // then there is no m_swapchain
    VkSwapchainKHR m_swapchain = VK_NULL_HANDLE;
    VkFormat m_format = VK_FORMAT_UNDEFINED;
    bool m_hdr = false;
    VkExtent2D m_extent{};
    VkPresentModeKHR m_presentMode = VK_PRESENT_MODE_FIFO_KHR;
    std::vector<VkImage> m_images; // owned by the swapchain, not destroyed by us
    std::vector<VkImageView> m_views;
};

} // namespace forge
