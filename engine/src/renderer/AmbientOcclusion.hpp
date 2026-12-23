// engine/src/renderer/AmbientOcclusion.hpp  (PRIVATE — never leaves src/)
//
// Screen-space ambient occlusion (ADR-038, R5): how much of the light from all
// around reaches each pixel, worked out from the depth prepass by compute
// shaders (gtao.comp and its neighbours). One value per screen pixel (red),
// 1 = open, for mesh.frag to dim ambient light with.
//
// Owns its pipelines and its screen-sized images. The images are shared by all
// frames in flight, like the depth buffer: record()'s barriers keep them apart.
#pragma once

#include "VulkanCommon.hpp"
#include "VulkanDevice.hpp"

#include <array>
#include <cstdint>

namespace forge {

class AmbientOcclusion {
public:
    // The camera the depth buffer was drawn with.
    struct View {
        float tanHalfFovX = 1.0f;
        float tanHalfFovY = 1.0f;
        float nearPlane = 0.1f;
        float farPlane = 100.0f;
    };
    struct Quality {
        uint32_t slices = 2; // directions per texel
        uint32_t steps = 4;  // samples along each side of one
        float phase = 0.0f;  // 0..1: another one every frame, if the frames get averaged
    };

    AmbientOcclusion(const VulkanDevice& device, VkPipelineCache cache);
    ~AmbientOcclusion();
    AmbientOcclusion(const AmbientOcclusion&) = delete;
    AmbientOcclusion& operator=(const AmbientOcclusion&) = delete;
    AmbientOcclusion(AmbientOcclusion&&) = delete;
    AmbientOcclusion& operator=(AmbientOcclusion&&) = delete;

    // The GPU must be idle for both. depth: a depth-only view of the screen's
    // depth buffer, in SHADER_READ_ONLY_OPTIMAL when record() runs. halfSize:
    // work on every second pixel of every second row, then upsample.
    void createTargets(VkExtent2D screen, VkImageView depth, bool halfSize);
    void destroyTargets();

    void record(VkCommandBuffer cmd, const View& view, Quality quality) const;

    // Null without targets. In SHADER_READ_ONLY_OPTIMAL after record(), ready
    // for the fragment stage.
    [[nodiscard]] VkImageView result() const;

private:
    static constexpr uint32_t kDepthLevels = 4; // what one depth_mips.comp dispatch makes

    const VulkanDevice& m_device;
    VkSampler m_sampler = VK_NULL_HANDLE; // nearest, clamped
    VkDescriptorSetLayout m_setLayout = VK_NULL_HANDLE;
    VkDescriptorPool m_pool = VK_NULL_HANDLE;
    VkPipelineLayout m_layout = VK_NULL_HANDLE;
    VkPipeline m_depthPipeline = VK_NULL_HANDLE;
    VkPipeline m_gtaoPipeline = VK_NULL_HANDLE;
    VkPipeline m_blurPipeline = VK_NULL_HANDLE;
    VkPipeline m_upsamplePipeline = VK_NULL_HANDLE;

    VkExtent2D m_screen{0, 0};
    VkExtent2D m_grid{0, 0};
    bool m_halfSize = false;
    vkutil::Image m_viewDepth;         // R32F, kDepthLevels levels from half the AO grid down
    std::array<vkutil::Image, 2> m_ao; // RG16F, AO grid: [0] raw, then blurred; [1] between
    vkutil::Image m_full;              // R8, screen size; half-size grids only
    std::array<VkImageView, kDepthLevels> m_levelViews{};
    // Sets, in the order record() uses them: depth levels, gtao, blur x, blur y,
    // upsample.
    std::array<VkDescriptorSet, 5> m_sets{};
};

} // namespace forge
