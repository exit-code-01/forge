// engine/src/renderer/VulkanTexture.hpp  (PRIVATE — never leaves src/)
//
// A sampled 2D texture: VkImage + memory + view, RAII (samplers are shared and
// belong to the Renderer, ADR-038). RGBA8 texels go in through a staging
// buffer, then the FULL mip chain is generated on the GPU with a
// vkCmdBlitImage cascade (each level filtered down from the one above; an
// _SRGB format is averaged in linear light). Normal maps and cut-outs get their
// chain from the CPU instead: averaged normals must be made unit length again,
// and averaged alpha must keep the share of texels that pass the alpha test.
// Trilinear sampling across those levels is what kills the shimmer on
// minified detail — the classic checkerboard-in-the-distance artifact.
//
// Load-time API (blocking one-shot submits), same contract as uploadToBuffer.
// P5's asset pipeline will feed this from files; the machinery won't change.
#pragma once

#include "VulkanCommon.hpp"

#include "assets/TextureCook.hpp"
#include "forge/renderer/Renderer.hpp" // TextureKind

#include <cstdint>
#include <span>

namespace forge {

class VulkanDevice;

class VulkanTexture {
public:
    // rgba: tightly packed 8-bit RGBA. Color and Cutout textures are
    // sRGB-authored (the format is _SRGB, so the hardware linearizes on
    // sample); Data and Normal are _UNORM. alphaCutoff: Cutout only. Throws on
    // any Vulkan failure.
    VulkanTexture(const VulkanDevice& device, VkCommandPool pool, uint32_t width, uint32_t height,
                  std::span<const uint8_t> rgba, TextureKind kind, float alphaCutoff);
    // Block-compressed levels (cooked, not Rgba8), already copied into
    // `staging` from offset 0. Only records the upload into `cmd`: submit it,
    // and keep `staging` alive until it has run.
    VulkanTexture(const VulkanDevice& device, const assets::CookedTexture& cooked, TextureKind kind,
                  VkCommandBuffer cmd, VkBuffer staging);
    ~VulkanTexture();

    VulkanTexture(const VulkanTexture&) = delete;
    VulkanTexture& operator=(const VulkanTexture&) = delete;
    VulkanTexture(VulkanTexture&&) = delete;
    VulkanTexture& operator=(VulkanTexture&&) = delete;

    [[nodiscard]] VkImageView view() const { return m_view; }
    [[nodiscard]] VkDeviceSize bytes() const { return m_bytes; } // GPU memory, all levels

private:
    // m_mipLevels levels of `format`, its memory and its view.
    void create(const VulkanDevice& device, uint32_t width, uint32_t height, VkFormat format,
                VkImageUsageFlags usage);

    VkDevice m_device = VK_NULL_HANDLE; // borrowed
    VkImage m_image = VK_NULL_HANDLE;
    VkDeviceMemory m_memory = VK_NULL_HANDLE;
    VkImageView m_view = VK_NULL_HANDLE;
    VkDeviceSize m_bytes = 0;
    uint32_t m_mipLevels = 1;
};

} // namespace forge
