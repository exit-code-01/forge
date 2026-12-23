// engine/src/renderer/VulkanDevice.cpp
#include "VulkanDevice.hpp"
#include "forge/core/Log.hpp"
#include "forge/renderer/Renderer.hpp" // Renderer::kMaxTextures

#include <algorithm>
#include <cctype>
#include <cstring>
#include <limits>
#include <set>
#include <stdexcept>
#include <vector>

namespace forge {

namespace {

constexpr uint32_t kNoFamily = std::numeric_limits<uint32_t>::max();

struct QueueFamilies {
    uint32_t graphics = kNoFamily;
    uint32_t present = kNoFamily;
    [[nodiscard]] bool complete() const { return graphics != kNoFamily && present != kNoFamily; }
};

// Prefer ONE family that does both graphics and present (true on virtually
// all hardware): it lets the swapchain use exclusive sharing, no ownership
// transfers. Separate families are still accepted as a fallback.
QueueFamilies findQueueFamilies(VkPhysicalDevice gpu, VkSurfaceKHR surface) {
    uint32_t count = 0;
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &count, nullptr);
    std::vector<VkQueueFamilyProperties> families(count);
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &count, families.data());

    QueueFamilies out;
    for (uint32_t i = 0; i < count; ++i) {
        // Compute passes are recorded between the draws (ADR-038). Vulkan
        // promises a family that does both wherever there is graphics at all.
        constexpr VkQueueFlags kNeeded = VK_QUEUE_GRAPHICS_BIT | VK_QUEUE_COMPUTE_BIT;
        const bool graphics = (families[i].queueFlags & kNeeded) == kNeeded;
        VkBool32 present = VK_FALSE;
        vkGetPhysicalDeviceSurfaceSupportKHR(gpu, i, surface, &present);
        if (graphics && present == VK_TRUE) {
            return {.graphics = i, .present = i};
        }
        if (graphics && out.graphics == kNoFamily) {
            out.graphics = i;
        }
        if (present == VK_TRUE && out.present == kNoFamily) {
            out.present = i;
        }
    }
    return out;
}

bool hasExtension(VkPhysicalDevice gpu, const char* name) {
    uint32_t count = 0;
    vkEnumerateDeviceExtensionProperties(gpu, nullptr, &count, nullptr);
    std::vector<VkExtensionProperties> extensions(count);
    vkEnumerateDeviceExtensionProperties(gpu, nullptr, &count, extensions.data());
    for (const auto& ext : extensions) {
        if (std::strcmp(ext.extensionName, name) == 0) {
            return true;
        }
    }
    return false;
}

bool hasRequired13Features(VkPhysicalDevice gpu) {
    VkPhysicalDeviceVulkan13Features features13{};
    features13.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES;
    VkPhysicalDeviceFeatures2 features2{};
    features2.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2;
    features2.pNext = &features13;
    vkGetPhysicalDeviceFeatures2(gpu, &features2);
    return features13.dynamicRendering == VK_TRUE && features13.synchronization2 == VK_TRUE;
}

// Every texture sits in one descriptor array indexed by the draw's material
// (ADR-038): needs dynamic indexing and room for the array in one stage.
bool canIndexTextureArray(VkPhysicalDevice gpu, const VkPhysicalDeviceLimits& limits) {
    VkPhysicalDeviceFeatures features{};
    vkGetPhysicalDeviceFeatures(gpu, &features);
    constexpr uint32_t kNeeded = Renderer::kMaxTextures + 1; // + the shadow map
    return features.shaderSampledImageArrayDynamicIndexing == VK_TRUE &&
           limits.maxPerStageDescriptorSamplers >= kNeeded &&
           limits.maxPerStageDescriptorSampledImages >= kNeeded &&
           limits.maxDescriptorSetSamplers >= Renderer::kMaxTextures &&
           limits.maxDescriptorSetSampledImages >= Renderer::kMaxTextures;
}

// Negative = ineligible (with the reason logged). Otherwise higher wins.
int scoreGpu(VkPhysicalDevice gpu, VkSurfaceKHR surface, const VkPhysicalDeviceProperties& props) {
    if (props.apiVersion < VK_API_VERSION_1_3) {
        FORGE_TRACE("skipping {}: Vulkan < 1.3", props.deviceName);
        return -1;
    }
    if (!findQueueFamilies(gpu, surface).complete()) {
        FORGE_TRACE("skipping {}: no graphics+present queues for our surface", props.deviceName);
        return -1;
    }
    if (!hasExtension(gpu, VK_KHR_SWAPCHAIN_EXTENSION_NAME)) {
        FORGE_TRACE("skipping {}: no VK_KHR_swapchain", props.deviceName);
        return -1;
    }
    if (!hasRequired13Features(gpu)) {
        FORGE_TRACE("skipping {}: missing dynamicRendering/synchronization2", props.deviceName);
        return -1;
    }
    if (!canIndexTextureArray(gpu, props.limits)) {
        FORGE_TRACE("skipping {}: cannot index an array of {} textures", props.deviceName,
                    Renderer::kMaxTextures);
        return -1;
    }
    int score = 1;
    if (props.deviceType == VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU) {
        score += 1000; // discrete beats integrated; everything else is a tiebreak
    }
    return score;
}

bool containsNoCase(const std::string& text, const std::string& part) {
    const auto same = [](char a, char b) {
        return std::tolower(static_cast<unsigned char>(a)) ==
               std::tolower(static_cast<unsigned char>(b));
    };
    return std::search(text.begin(), text.end(), part.begin(), part.end(), same) != text.end();
}

} // namespace

VulkanDevice::VulkanDevice(VkInstance instance, VkSurfaceKHR surface,
                           const std::string& preferGpu) {
    uint32_t gpuCount = 0;
    vkEnumeratePhysicalDevices(instance, &gpuCount, nullptr);
    std::vector<VkPhysicalDevice> gpus(gpuCount);
    vkEnumeratePhysicalDevices(instance, &gpuCount, gpus.data());

    constexpr int kPreferred = 10000; // beats any score
    int bestScore = -1;
    VkPhysicalDeviceProperties bestProps{};
    for (const VkPhysicalDevice gpu : gpus) {
        VkPhysicalDeviceProperties props{};
        vkGetPhysicalDeviceProperties(gpu, &props);
        int score = scoreGpu(gpu, surface, props);
        if (score >= 0 && !preferGpu.empty() && containsNoCase(props.deviceName, preferGpu)) {
            score += kPreferred;
        }
        if (score > bestScore) {
            bestScore = score;
            m_physical = gpu;
            bestProps = props;
        }
    }
    if (bestScore < 0 || m_physical == VK_NULL_HANDLE) {
        throw std::runtime_error("no Vulkan 1.3 GPU with graphics+present+swapchain support");
    }
    if (bestScore >= kPreferred) {
        bestScore -= kPreferred;
    } else if (!preferGpu.empty()) {
        FORGE_WARN("no eligible GPU matches '{}'; using the best one", preferGpu);
    }

    const QueueFamilies families = findQueueFamilies(m_physical, surface);
    m_graphicsFamily = families.graphics;
    m_presentFamily = families.present;

    // One queue per UNIQUE family (usually just one total).
    const std::set<uint32_t> uniqueFamilies{m_graphicsFamily, m_presentFamily};
    const float priority = 1.0f;
    std::vector<VkDeviceQueueCreateInfo> queueInfos;
    for (const uint32_t family : uniqueFamilies) {
        VkDeviceQueueCreateInfo queueInfo{};
        queueInfo.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO;
        queueInfo.queueFamilyIndex = family;
        queueInfo.queueCount = 1;
        queueInfo.pQueuePriorities = &priority;
        queueInfos.push_back(queueInfo);
    }

    // Enable exactly the 1.3 features we depend on — nothing speculative.
    VkPhysicalDeviceVulkan13Features features13{};
    features13.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES;
    features13.dynamicRendering = VK_TRUE;
    features13.synchronization2 = VK_TRUE;
    VkPhysicalDeviceFeatures2 features2{};
    features2.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2;
    features2.pNext = &features13;
    // Optional features (ADR-038): enabled where the GPU has them, recorded in
    // caps so callers never assume one. (Texture-array indexing is not optional:
    // scoreGpu rejects a GPU without it.)
    VkPhysicalDeviceFeatures supported{};
    vkGetPhysicalDeviceFeatures(m_physical, &supported);
    features2.features.samplerAnisotropy = supported.samplerAnisotropy;
    features2.features.textureCompressionBC = supported.textureCompressionBC;
    features2.features.shaderSampledImageArrayDynamicIndexing = VK_TRUE;
    features2.features.shaderStorageImageExtendedFormats =
        supported.shaderStorageImageExtendedFormats;
    m_caps.discrete = bestProps.deviceType == VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU;
    m_caps.samplerAnisotropy = supported.samplerAnisotropy == VK_TRUE;
    m_caps.textureCompressionBC = supported.textureCompressionBC == VK_TRUE;
    m_caps.storageFormats = supported.shaderStorageImageExtendedFormats == VK_TRUE;
    m_caps.limits = bestProps.limits;
    vkGetPhysicalDeviceMemoryProperties(m_physical, &m_memory);

    std::vector<const char*> extensions{VK_KHR_SWAPCHAIN_EXTENSION_NAME};
    // Pictures shared with Direct3D (ADR-043), where the driver can: the names are written
    // out because their header wants windows.h. The shared fence is a timeline semaphore.
    VkPhysicalDeviceVulkan12Features features12{};
    features12.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES;
#ifdef _WIN32
    if (hasExtension(m_physical, "VK_KHR_external_memory_win32") &&
        hasExtension(m_physical, "VK_KHR_external_semaphore_win32")) {
        extensions.push_back("VK_KHR_external_memory_win32");
        extensions.push_back("VK_KHR_external_semaphore_win32");
        features12.timelineSemaphore = VK_TRUE; // (every Vulkan 1.2 GPU has it)
        features13.pNext = &features12;
        m_caps.sharesWithDirect3d = true;
    }
#endif
    VkDeviceCreateInfo createInfo{};
    createInfo.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO;
    createInfo.pNext = &features2; // features go through pNext in the 1.1+ style
    createInfo.queueCreateInfoCount = static_cast<uint32_t>(queueInfos.size());
    createInfo.pQueueCreateInfos = queueInfos.data();
    createInfo.enabledExtensionCount = static_cast<uint32_t>(extensions.size());
    createInfo.ppEnabledExtensionNames = extensions.data();

    if (vkCreateDevice(m_physical, &createInfo, nullptr, &m_device) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateDevice failed");
    }
    // Single-device engine: load device-level entry points directly (skips
    // the loader's per-call dispatch trampoline).
    volkLoadDevice(m_device);

    vkGetDeviceQueue(m_device, m_graphicsFamily, 0, &m_graphicsQueue);
    vkGetDeviceQueue(m_device, m_presentFamily, 0, &m_presentQueue);

    FORGE_INFO("selected GPU: {} (score {}), graphics family {}, present family {}{}",
               bestProps.deviceName, bestScore, m_graphicsFamily, m_presentFamily,
               m_graphicsFamily == m_presentFamily ? " (combined)" : "");
}

VulkanDevice::~VulkanDevice() {
    if (m_device != VK_NULL_HANDLE) {
        vkDestroyDevice(m_device, nullptr);
    }
}

void VulkanDevice::waitIdle() const { vkDeviceWaitIdle(m_device); }

VkDeviceMemory VulkanDevice::allocateMemory(const VkMemoryRequirements& requirements,
                                            VkMemoryPropertyFlags required,
                                            VkMemoryPropertyFlags preferred) const {
    // Types with a special meaning (or needing a feature we do not enable) are
    // never picked by accident.
    constexpr VkMemoryPropertyFlags kSpecial =
        VK_MEMORY_PROPERTY_LAZILY_ALLOCATED_BIT | VK_MEMORY_PROPERTY_PROTECTED_BIT |
        VK_MEMORY_PROPERTY_DEVICE_COHERENT_BIT_AMD | VK_MEMORY_PROPERTY_DEVICE_UNCACHED_BIT_AMD |
        VK_MEMORY_PROPERTY_RDMA_CAPABLE_BIT_NV;
    // First the types that have everything, then those with only what is
    // required; within a group the driver lists the best type first. A full
    // heap moves on to the next type.
    for (const bool wantPreferred : {true, false}) {
        for (uint32_t i = 0; i < m_memory.memoryTypeCount; ++i) {
            const VkMemoryType& type = m_memory.memoryTypes[i];
            const bool allowed = (requirements.memoryTypeBits & (1u << i)) != 0 &&
                                 (type.propertyFlags & required) == required &&
                                 (type.propertyFlags & kSpecial) == 0 &&
                                 m_memory.memoryHeaps[type.heapIndex].size >= requirements.size;
            const bool hasPreferred = (type.propertyFlags & preferred) == preferred;
            if (!allowed || hasPreferred != wantPreferred) {
                continue;
            }
            VkMemoryAllocateInfo info{};
            info.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO;
            info.allocationSize = requirements.size;
            info.memoryTypeIndex = i;
            VkDeviceMemory memory = VK_NULL_HANDLE;
            if (vkAllocateMemory(m_device, &info, nullptr, &memory) == VK_SUCCESS) {
                return memory;
            }
        }
    }
    return VK_NULL_HANDLE;
}

namespace vkutil {

VkShaderModule makeShaderModule(VkDevice device, const uint32_t* words, size_t byteSize) {
    VkShaderModuleCreateInfo info{};
    info.sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO;
    info.codeSize = byteSize;
    info.pCode = words;
    VkShaderModule module = VK_NULL_HANDLE;
    if (vkCreateShaderModule(device, &info, nullptr, &module) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateShaderModule failed");
    }
    return module;
}

void allocateImage(const VulkanDevice& device, uint32_t width, uint32_t height, VkFormat format,
                   VkImageUsageFlags usage, VkImage& outImage, VkDeviceMemory& outMemory,
                   uint32_t mipLevels, uint32_t arrayLayers) {
    const VkDevice dev = device.device();
    VkImageCreateInfo imageInfo{};
    imageInfo.sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO;
    imageInfo.imageType = VK_IMAGE_TYPE_2D;
    imageInfo.format = format;
    imageInfo.extent = {width, height, 1};
    imageInfo.mipLevels = mipLevels;
    imageInfo.arrayLayers = arrayLayers;
    imageInfo.samples = VK_SAMPLE_COUNT_1_BIT;
    imageInfo.tiling = VK_IMAGE_TILING_OPTIMAL;
    imageInfo.usage = usage;
    imageInfo.initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
    if (vkCreateImage(dev, &imageInfo, nullptr, &outImage) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateImage failed");
    }

    VkMemoryRequirements requirements{};
    vkGetImageMemoryRequirements(dev, outImage, &requirements);
    outMemory = device.allocateMemory(requirements, 0, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
    if (outMemory == VK_NULL_HANDLE) {
        vkDestroyImage(dev, outImage, nullptr);
        throw std::runtime_error("no memory for a render target");
    }
    vkBindImageMemory(dev, outImage, outMemory, 0);
}

VkImageView makeImageView(VkDevice device, VkImage image, VkFormat format, uint32_t level,
                          uint32_t levels) {
    VkImageViewCreateInfo info{};
    info.sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO;
    info.image = image;
    info.viewType = VK_IMAGE_VIEW_TYPE_2D;
    info.format = format;
    info.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, level, levels, 0, 1};
    VkImageView view = VK_NULL_HANDLE;
    if (vkCreateImageView(device, &info, nullptr, &view) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateImageView failed");
    }
    return view;
}

Image makeImage(const VulkanDevice& device, VkExtent2D size, VkFormat format,
                VkImageUsageFlags usage, uint32_t levels) {
    Image out;
    allocateImage(device, size.width, size.height, format, usage, out.image, out.memory, levels);
    out.view = makeImageView(device.device(), out.image, format, 0, levels);
    return out;
}

void destroyImage(VkDevice device, Image& image) {
    vkDestroyImageView(device, image.view, nullptr);
    vkDestroyImage(device, image.image, nullptr);
    vkFreeMemory(device, image.memory, nullptr);
    image = {};
}

VkPipeline makeComputePipeline(VkDevice device, VkPipelineCache cache, VkPipelineLayout layout,
                               const uint32_t* words, size_t byteSize) {
    VkComputePipelineCreateInfo info{};
    info.sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO;
    info.stage.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    info.stage.stage = VK_SHADER_STAGE_COMPUTE_BIT;
    info.stage.module = makeShaderModule(device, words, byteSize);
    info.stage.pName = "main";
    info.layout = layout;
    VkPipeline pipeline = VK_NULL_HANDLE;
    const VkResult created = vkCreateComputePipelines(device, cache, 1, &info, nullptr, &pipeline);
    vkDestroyShaderModule(device, info.stage.module, nullptr);
    if (created != VK_SUCCESS) {
        throw std::runtime_error("vkCreateComputePipelines failed");
    }
    return pipeline;
}

} // namespace vkutil

} // namespace forge
