// engine/src/renderer/VulkanSwapchain.cpp
#include "VulkanSwapchain.hpp"
#include "VulkanDevice.hpp"
#include "forge/core/Log.hpp"

#include <algorithm>
#include <stdexcept>

namespace forge {

namespace {

VkSurfaceFormatKHR chooseFormat(VkPhysicalDevice gpu, VkSurfaceKHR surface, bool hdr) {
    uint32_t count = 0;
    vkGetPhysicalDeviceSurfaceFormatsKHR(gpu, surface, &count, nullptr);
    std::vector<VkSurfaceFormatKHR> formats(count);
    vkGetPhysicalDeviceSurfaceFormatsKHR(gpu, surface, &count, formats.data());
    for (const auto& f : formats) {
        if (hdr && f.format == VK_FORMAT_R16G16B16A16_SFLOAT &&
            f.colorSpace == VK_COLOR_SPACE_EXTENDED_SRGB_LINEAR_EXT) {
            return f;
        }
    }
    for (const auto& f : formats) {
        if (f.format == VK_FORMAT_B8G8R8A8_SRGB &&
            f.colorSpace == VK_COLOR_SPACE_SRGB_NONLINEAR_KHR) {
            return f; // sRGB: the hardware applies gamma on write, correctly
        }
    }
    return formats.at(0); // spec guarantees at least one
}

VkExtent2D chooseExtent(const VkSurfaceCapabilitiesKHR& caps, uint32_t width, uint32_t height) {
    // Most platforms pin currentExtent to the window size; the UINT32_MAX
    // sentinel means "you choose" (Wayland) — clamp our framebuffer size.
    if (caps.currentExtent.width != UINT32_MAX) {
        return caps.currentExtent;
    }
    return {std::clamp(width, caps.minImageExtent.width, caps.maxImageExtent.width),
            std::clamp(height, caps.minImageExtent.height, caps.maxImageExtent.height)};
}

} // namespace

VulkanSwapchain::VulkanSwapchain(const VulkanDevice& device, VkSurfaceKHR surface, uint32_t width,
                                 uint32_t height, bool vsync, bool hdr)
    : m_device(device.device()) {
    VkSurfaceCapabilitiesKHR caps{};
    vkGetPhysicalDeviceSurfaceCapabilitiesKHR(device.physical(), surface, &caps);

    const VkSurfaceFormatKHR surfaceFormat = chooseFormat(device.physical(), surface, hdr);
    m_format = surfaceFormat.format;
    m_hdr = surfaceFormat.colorSpace == VK_COLOR_SPACE_EXTENDED_SRGB_LINEAR_EXT;
    m_extent = chooseExtent(caps, width, height);
    if (m_extent.width == 0 || m_extent.height == 0) {
        throw SwapchainRetry("surface is 0x0 (minimised)");
    }

    uint32_t imageCount = caps.minImageCount + 1;
    if (caps.maxImageCount > 0) { // 0 means "no maximum"
        imageCount = std::min(imageCount, caps.maxImageCount);
    }

    VkSwapchainCreateInfoKHR createInfo{};
    createInfo.sType = VK_STRUCTURE_TYPE_SWAPCHAIN_CREATE_INFO_KHR;
    createInfo.surface = surface;
    createInfo.minImageCount = imageCount;
    createInfo.imageFormat = m_format;
    createInfo.imageColorSpace = surfaceFormat.colorSpace;
    createInfo.imageExtent = m_extent;
    createInfo.imageArrayLayers = 1;
    createInfo.imageUsage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT;
    createInfo.preTransform = caps.currentTransform;
    createInfo.compositeAlpha = VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR;
    // FIFO is always there (spec). MAILBOX (ADR-036): the GPU renders
    // uncapped and the display takes the newest finished image at each
    // vblank, so input-to-photon latency drops without tearing.
    m_presentMode = VK_PRESENT_MODE_FIFO_KHR;
    if (!vsync) {
        uint32_t modeCount = 0;
        vkGetPhysicalDeviceSurfacePresentModesKHR(device.physical(), surface, &modeCount, nullptr);
        std::vector<VkPresentModeKHR> modes(modeCount);
        vkGetPhysicalDeviceSurfacePresentModesKHR(device.physical(), surface, &modeCount,
                                                  modes.data());
        if (std::find(modes.begin(), modes.end(), VK_PRESENT_MODE_MAILBOX_KHR) != modes.end()) {
            m_presentMode = VK_PRESENT_MODE_MAILBOX_KHR;
        }
    }
    createInfo.presentMode = m_presentMode;
    createInfo.clipped = VK_TRUE;

    // Combined family -> exclusive (fast path, ADR-010). Separate families ->
    // concurrent, trading a little bandwidth for zero ownership transfers.
    const uint32_t families[] = {device.graphicsFamily(), device.presentFamily()};
    if (device.graphicsFamily() != device.presentFamily()) {
        createInfo.imageSharingMode = VK_SHARING_MODE_CONCURRENT;
        createInfo.queueFamilyIndexCount = 2;
        createInfo.pQueueFamilyIndices = families;
    } else {
        createInfo.imageSharingMode = VK_SHARING_MODE_EXCLUSIVE;
    }

    const VkResult created = vkCreateSwapchainKHR(m_device, &createInfo, nullptr, &m_swapchain);
    if (created == VK_ERROR_OUT_OF_DATE_KHR || created == VK_ERROR_SURFACE_LOST_KHR ||
        created == VK_ERROR_NATIVE_WINDOW_IN_USE_KHR) {
        m_swapchain = VK_NULL_HANDLE;
        throw SwapchainRetry("vkCreateSwapchainKHR: surface not ready, will retry");
    }
    if (created != VK_SUCCESS) {
        throw std::runtime_error("vkCreateSwapchainKHR failed");
    }

    uint32_t actualCount = 0;
    vkGetSwapchainImagesKHR(m_device, m_swapchain, &actualCount, nullptr);
    m_images.resize(actualCount);
    vkGetSwapchainImagesKHR(m_device, m_swapchain, &actualCount, m_images.data());

    m_views.resize(actualCount);
    for (uint32_t i = 0; i < actualCount; ++i) {
        VkImageViewCreateInfo viewInfo{};
        viewInfo.sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO;
        viewInfo.image = m_images[i];
        viewInfo.viewType = VK_IMAGE_VIEW_TYPE_2D;
        viewInfo.format = m_format;
        viewInfo.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
        if (vkCreateImageView(m_device, &viewInfo, nullptr, &m_views[i]) != VK_SUCCESS) {
            throw std::runtime_error("vkCreateImageView failed for swapchain image");
        }
    }

    FORGE_INFO("swapchain: {}x{}, {} images, format {}, {}", m_extent.width, m_extent.height,
               actualCount,
               m_hdr                                 ? "R16G16B16A16_SFLOAT, HDR"
               : m_format == VK_FORMAT_B8G8R8A8_SRGB ? "B8G8R8A8_SRGB"
                                                     : "fallback",
               m_presentMode == VK_PRESENT_MODE_MAILBOX_KHR ? "MAILBOX" : "FIFO");
}

VulkanSwapchain::~VulkanSwapchain() {
    for (const VkImageView view : m_views) {
        vkDestroyImageView(m_device, view, nullptr);
    }
    if (m_swapchain != VK_NULL_HANDLE) {
        vkDestroySwapchainKHR(m_device, m_swapchain, nullptr);
    }
}

} // namespace forge
