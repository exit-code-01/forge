// engine/src/renderer/VulkanTexture.cpp
#include "VulkanTexture.hpp"
#include "VulkanBuffer.hpp"
#include "VulkanDevice.hpp"

#include "forge/assets/Assets.hpp" // halveImage

#include <algorithm>
#include <bit>
#include <stdexcept>
#include <vector>

namespace forge {

namespace {

// Every level of a normal map or cut-out, largest first, tightly packed.
std::vector<uint8_t> mipChain(uint32_t width, uint32_t height, std::span<const uint8_t> rgba,
                              TextureKind kind, float alphaCutoff) {
    std::vector<uint8_t> out(rgba.begin(), rgba.end());
    assets::ImageData level{width, height, out};
    const bool cutout = kind == TextureKind::Cutout;
    const float coverage = cutout ? assets::alphaCoverage(level, alphaCutoff) : 0.0f;
    while (level.width > 1 || level.height > 1) {
        level = assets::halveImage(level, kind);
        if (cutout) { // on a copy: the next level averages the true alpha
            assets::ImageData scaled = level;
            assets::restoreAlphaCoverage(scaled, alphaCutoff, coverage);
            out.insert(out.end(), scaled.rgba.begin(), scaled.rgba.end());
        } else {
            out.insert(out.end(), level.rgba.begin(), level.rgba.end());
        }
    }
    return out;
}

} // namespace

VulkanTexture::VulkanTexture(const VulkanDevice& device, VkCommandPool pool, uint32_t width,
                             uint32_t height, std::span<const uint8_t> rgba, TextureKind kind,
                             float alphaCutoff)
    : m_device(device.device()) {
    if (rgba.size() != static_cast<size_t>(width) * height * 4) {
        throw std::runtime_error("texture data size does not match dimensions");
    }
    // floor(log2(maxDim)) + 1: every level halves until 1x1.
    m_mipLevels = std::bit_width(std::max(width, height));

    const bool cutout = kind == TextureKind::Cutout;
    const VkFormat format =
        kind == TextureKind::Color || cutout ? VK_FORMAT_R8G8B8A8_SRGB : VK_FORMAT_R8G8B8A8_UNORM;

    // TRANSFER_SRC because mip generation blits FROM each level.
    create(device, width, height, format,
           VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT |
               VK_IMAGE_USAGE_SAMPLED_BIT);

    // ---- Upload mip 0, then blit the chain down; or upload every level.
    std::vector<uint8_t> chain; // all levels back to back (made on the CPU only)
    if ((kind == TextureKind::Normal || cutout) && m_mipLevels > 1) {
        chain = mipChain(width, height, rgba, kind, alphaCutoff);
    }
    const std::span<const uint8_t> texels = chain.empty() ? rgba : std::span<const uint8_t>(chain);
    GpuBuffer staging(device, texels.size(), VK_BUFFER_USAGE_TRANSFER_SRC_BIT,
                      VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
    staging.writeBytes(texels.data(), texels.size());

    const VkCommandBuffer cmd = beginOneShot(device, pool);

    vkutil::transitionImage(cmd, m_image, VK_IMAGE_ASPECT_COLOR_BIT, 0, m_mipLevels,
                            VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                            VK_PIPELINE_STAGE_2_TOP_OF_PIPE_BIT, VK_ACCESS_2_NONE,
                            VK_PIPELINE_STAGE_2_TRANSFER_BIT, VK_ACCESS_2_TRANSFER_WRITE_BIT);

    std::vector<VkBufferImageCopy> copies(chain.empty() ? 1u : m_mipLevels);
    VkDeviceSize offset = 0;
    for (uint32_t i = 0; i < copies.size(); ++i) {
        const uint32_t w = std::max(width >> i, 1u);
        const uint32_t h = std::max(height >> i, 1u);
        copies[i].bufferOffset = offset;
        copies[i].imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, i, 0, 1};
        copies[i].imageExtent = {w, h, 1};
        offset += VkDeviceSize{4} * w * h;
    }
    vkCmdCopyBufferToImage(cmd, staging.handle(), m_image, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                           static_cast<uint32_t>(copies.size()), copies.data());

    // Cascade: level i (TRANSFER_SRC) --blit--> level i+1 (TRANSFER_DST).
    int32_t mipW = static_cast<int32_t>(width);
    int32_t mipH = static_cast<int32_t>(height);
    const uint32_t blitLevels = chain.empty() ? m_mipLevels : 1u;
    for (uint32_t i = 1; i < blitLevels; ++i) {
        // The level we blit FROM was just written; make it readable.
        vkutil::transitionImage(cmd, m_image, VK_IMAGE_ASPECT_COLOR_BIT, i - 1, 1,
                                VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                                VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                                VK_PIPELINE_STAGE_2_TRANSFER_BIT, VK_ACCESS_2_TRANSFER_WRITE_BIT,
                                VK_PIPELINE_STAGE_2_TRANSFER_BIT, VK_ACCESS_2_TRANSFER_READ_BIT);

        const int32_t nextW = std::max(mipW / 2, 1);
        const int32_t nextH = std::max(mipH / 2, 1);
        VkImageBlit blit{};
        blit.srcSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, i - 1, 0, 1};
        blit.srcOffsets[1] = {mipW, mipH, 1};
        blit.dstSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, i, 0, 1};
        blit.dstOffsets[1] = {nextW, nextH, 1};
        vkCmdBlitImage(cmd, m_image, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, m_image,
                       VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &blit, VK_FILTER_LINEAR);
        mipW = nextW;
        mipH = nextH;
    }

    // Everything to SHADER_READ_ONLY: the levels blitted FROM are TRANSFER_SRC
    // by now, the rest still TRANSFER_DST — transition the two groups apart.
    const uint32_t sourceLevels = blitLevels - 1;
    if (sourceLevels > 0) {
        vkutil::transitionImage(
            cmd, m_image, VK_IMAGE_ASPECT_COLOR_BIT, 0, sourceLevels,
            VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
            VK_PIPELINE_STAGE_2_TRANSFER_BIT, VK_ACCESS_2_TRANSFER_READ_BIT,
            VK_PIPELINE_STAGE_2_FRAGMENT_SHADER_BIT, VK_ACCESS_2_SHADER_SAMPLED_READ_BIT);
    }
    vkutil::transitionImage(
        cmd, m_image, VK_IMAGE_ASPECT_COLOR_BIT, sourceLevels, m_mipLevels - sourceLevels,
        VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
        VK_PIPELINE_STAGE_2_TRANSFER_BIT, VK_ACCESS_2_TRANSFER_WRITE_BIT,
        VK_PIPELINE_STAGE_2_FRAGMENT_SHADER_BIT, VK_ACCESS_2_SHADER_SAMPLED_READ_BIT);

    endOneShot(device, pool, cmd);
}

VulkanTexture::VulkanTexture(const VulkanDevice& device, const assets::CookedTexture& cooked,
                             TextureKind kind, VkCommandBuffer cmd, VkBuffer staging)
    : m_device(device.device()) {
    m_mipLevels = std::bit_width(std::max(cooked.width, cooked.height));
    const VkFormat format = cooked.format == assets::TexelFormat::Bc5 ? VK_FORMAT_BC5_UNORM_BLOCK
                            : kind == TextureKind::Color || kind == TextureKind::Cutout
                                ? VK_FORMAT_BC7_SRGB_BLOCK
                                : VK_FORMAT_BC7_UNORM_BLOCK;
    create(device, cooked.width, cooked.height, format,
           VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT);

    vkutil::transitionImage(cmd, m_image, VK_IMAGE_ASPECT_COLOR_BIT, 0, m_mipLevels,
                            VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                            VK_PIPELINE_STAGE_2_TOP_OF_PIPE_BIT, VK_ACCESS_2_NONE,
                            VK_PIPELINE_STAGE_2_TRANSFER_BIT, VK_ACCESS_2_TRANSFER_WRITE_BIT);
    std::vector<VkBufferImageCopy> copies(m_mipLevels);
    VkDeviceSize offset = 0;
    for (uint32_t i = 0; i < m_mipLevels; ++i) {
        const uint32_t w = std::max(cooked.width >> i, 1u);
        const uint32_t h = std::max(cooked.height >> i, 1u);
        copies[i].bufferOffset = offset;
        copies[i].imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, i, 0, 1};
        copies[i].imageExtent = {w, h, 1}; // the level's size, not rounded to blocks
        offset += assets::levelBytes(cooked.format, w, h);
    }
    vkCmdCopyBufferToImage(cmd, staging, m_image, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, m_mipLevels,
                           copies.data());
    vkutil::transitionImage(
        cmd, m_image, VK_IMAGE_ASPECT_COLOR_BIT, 0, m_mipLevels,
        VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
        VK_PIPELINE_STAGE_2_TRANSFER_BIT, VK_ACCESS_2_TRANSFER_WRITE_BIT,
        VK_PIPELINE_STAGE_2_FRAGMENT_SHADER_BIT, VK_ACCESS_2_SHADER_SAMPLED_READ_BIT);
}

void VulkanTexture::create(const VulkanDevice& device, uint32_t width, uint32_t height,
                           VkFormat format, VkImageUsageFlags usage) {
    VkImageCreateInfo imageInfo{};
    imageInfo.sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO;
    imageInfo.imageType = VK_IMAGE_TYPE_2D;
    imageInfo.format = format;
    imageInfo.extent = {width, height, 1};
    imageInfo.mipLevels = m_mipLevels;
    imageInfo.arrayLayers = 1;
    imageInfo.samples = VK_SAMPLE_COUNT_1_BIT;
    imageInfo.tiling = VK_IMAGE_TILING_OPTIMAL;
    imageInfo.usage = usage;
    imageInfo.initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
    if (vkCreateImage(m_device, &imageInfo, nullptr, &m_image) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateImage (texture) failed");
    }

    VkMemoryRequirements requirements{};
    vkGetImageMemoryRequirements(m_device, m_image, &requirements);
    m_memory = device.allocateMemory(requirements, 0, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
    if (m_memory == VK_NULL_HANDLE) {
        vkDestroyImage(m_device, m_image, nullptr);
        throw std::runtime_error("no memory for a texture");
    }
    m_bytes = requirements.size;
    vkBindImageMemory(m_device, m_image, m_memory, 0);

    VkImageViewCreateInfo viewInfo{};
    viewInfo.sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO;
    viewInfo.image = m_image;
    viewInfo.viewType = VK_IMAGE_VIEW_TYPE_2D;
    viewInfo.format = format;
    viewInfo.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, m_mipLevels, 0, 1};
    if (vkCreateImageView(m_device, &viewInfo, nullptr, &m_view) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateImageView (texture) failed");
    }
}

VulkanTexture::~VulkanTexture() {
    vkDestroyImageView(m_device, m_view, nullptr);
    vkDestroyImage(m_device, m_image, nullptr);
    vkFreeMemory(m_device, m_memory, nullptr);
}

} // namespace forge
