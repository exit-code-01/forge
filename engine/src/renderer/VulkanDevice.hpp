// engine/src/renderer/VulkanDevice.hpp  (PRIVATE — never leaves src/)
//
// Physical-device choice + logical device + queues, one RAII object.
// Selection policy (ADR-010): a GPU is eligible only if it offers Vulkan 1.3,
// a graphics queue, present support for OUR surface, VK_KHR_swapchain, and
// the dynamicRendering + synchronization2 features, and dynamic indexing of
// the texture array (ADR-038). Among eligible GPUs, discrete beats integrated. Ineligible hardware
// is skipped with a log line, never silently.
#pragma once

#include "VulkanCommon.hpp"

#include <cstddef>
#include <cstdint>
#include <string>

namespace forge {

// What the chosen GPU offers, and which optional features were enabled.
struct DeviceCaps {
    bool discrete = false;
    bool samplerAnisotropy = false;
    bool textureCompressionBC = false;
    bool storageFormats = false; // shaders can write R8 and RG16F images, among others (for AO)
    bool sharesWithDirect3d = false; // images and fences made by Direct3D (DxgiPresent)
    VkPhysicalDeviceLimits limits{};
};

class VulkanDevice {
public:
    // Throws if no eligible GPU. preferGpu: case-insensitive substring of the
    // device name that wins over the score when an eligible GPU matches.
    VulkanDevice(VkInstance instance, VkSurfaceKHR surface, const std::string& preferGpu = {});
    ~VulkanDevice();

    VulkanDevice(const VulkanDevice&) = delete;
    VulkanDevice& operator=(const VulkanDevice&) = delete;
    VulkanDevice(VulkanDevice&&) = delete;
    VulkanDevice& operator=(VulkanDevice&&) = delete;

    [[nodiscard]] VkPhysicalDevice physical() const { return m_physical; }
    [[nodiscard]] VkDevice device() const { return m_device; }
    [[nodiscard]] VkQueue graphicsQueue() const { return m_graphicsQueue; }
    [[nodiscard]] VkQueue presentQueue() const { return m_presentQueue; }
    [[nodiscard]] uint32_t graphicsFamily() const { return m_graphicsFamily; }
    [[nodiscard]] uint32_t presentFamily() const { return m_presentFamily; }

    [[nodiscard]] const DeviceCaps& caps() const { return m_caps; }

    void waitIdle() const;

    // Memory of a type with all `required` properties, and the `preferred`
    // ones too where such a type exists and has room; else the next best type.
    // Null when nothing fits. The caller owns (frees) the result.
    [[nodiscard]] VkDeviceMemory allocateMemory(const VkMemoryRequirements& requirements,
                                                VkMemoryPropertyFlags required,
                                                VkMemoryPropertyFlags preferred = 0) const;

private:
    VkPhysicalDevice m_physical = VK_NULL_HANDLE; // owned by the instance, not us
    VkDevice m_device = VK_NULL_HANDLE;
    VkQueue m_graphicsQueue = VK_NULL_HANDLE;
    VkQueue m_presentQueue = VK_NULL_HANDLE;
    uint32_t m_graphicsFamily = 0;
    uint32_t m_presentFamily = 0;
    DeviceCaps m_caps;
    VkPhysicalDeviceMemoryProperties m_memory{};
};

namespace vkutil {

// Throws on failure. Destroy it once the pipelines that use it exist.
[[nodiscard]] VkShaderModule makeShaderModule(VkDevice device, const uint32_t* words,
                                              size_t byteSize);

// 2D image + memory (depth buffer, shadow map, HDR and AO targets):
// device-local, or any other memory the image can live in when that is full.
// Throws on failure.
void allocateImage(const VulkanDevice& device, uint32_t width, uint32_t height, VkFormat format,
                   VkImageUsageFlags usage, VkImage& outImage, VkDeviceMemory& outMemory,
                   uint32_t mipLevels = 1, uint32_t arrayLayers = 1);

[[nodiscard]] VkImageView makeImageView(VkDevice device, VkImage image, VkFormat format,
                                        uint32_t level = 0, uint32_t levels = 1);

// A colour image of the screen passes, with a view of all its levels.
struct Image {
    VkImage image = VK_NULL_HANDLE;
    VkDeviceMemory memory = VK_NULL_HANDLE;
    VkImageView view = VK_NULL_HANDLE;
};
[[nodiscard]] Image makeImage(const VulkanDevice& device, VkExtent2D size, VkFormat format,
                              VkImageUsageFlags usage, uint32_t levels = 1);
void destroyImage(VkDevice device, Image& image); // fine with an empty one

[[nodiscard]] VkPipeline makeComputePipeline(VkDevice device, VkPipelineCache cache,
                                             VkPipelineLayout layout, const uint32_t* words,
                                             size_t byteSize);

} // namespace vkutil

} // namespace forge
