// engine/src/renderer/TemporalAa.hpp  (PRIVATE — never leaves src/)
//
// Temporal anti-aliasing and upscaling (ADR-038, R8): adds each frame, drawn a
// fraction of a pixel off from the last, to the picture built up from the frames
// before it (taa.comp). The scene may be smaller than the window; the result
// has the window's size.
//
// Owns the compute pipeline, the history and the motion image the scene draws
// into. The images are shared by all frames in flight, like the depth buffer:
// the barriers here and in Renderer::Impl::record keep them apart.
#pragma once

#include "VulkanCommon.hpp"
#include "VulkanDevice.hpp"

#include <glm/mat4x4.hpp>
#include <glm/vec2.hpp>

#include <array>
#include <cstdint>

namespace forge {

class TemporalAa {
public:
    // What one frame's pass needs to know.
    struct View {
        glm::mat4 reproject{1.0f}; // clip space now -> in the last frame, both without jitter
        glm::vec2 jitter{0.0f};    // shift of this frame's picture, in scene pixels
        float nearPlane = 0.1f;
        float farPlane = 100.0f;
        float exposure = 1.0f;
        bool cut = false; // the last frames show something else: start again
    };
    // Screen motion of what moved by itself, in screen sizes since the last frame;
    // cleared to kNoMotion elsewhere.
    static constexpr VkFormat kMotionFormat = VK_FORMAT_R16G16_SFLOAT;
    static constexpr float kNoMotion = 1000.0f; // taa.comp tests for more than 500

    TemporalAa(const VulkanDevice& device, VkPipelineCache cache);
    ~TemporalAa();
    TemporalAa(const TemporalAa&) = delete;
    TemporalAa& operator=(const TemporalAa&) = delete;
    TemporalAa(TemporalAa&&) = delete;
    TemporalAa& operator=(TemporalAa&&) = delete;

    // The GPU must be idle for both. color and depth are of the scene's size.
    void createTargets(VkExtent2D scene, VkExtent2D output, VkImageView color, VkImageView depth);
    void destroyTargets();
    [[nodiscard]] bool hasTargets() const { return m_motion.image != VK_NULL_HANDLE; }
    [[nodiscard]] VkImage motionImage() const { return m_motion.image; }
    [[nodiscard]] VkImageView motionView() const { return m_motion.view; }

    // Expects colour, depth and motion in SHADER_READ_ONLY_OPTIMAL, ready for the
    // compute stage. Leaves the result in the same layout, ready for the fragment
    // stage, and returns its index (0 or 1).
    size_t record(VkCommandBuffer cmd, const View& view);
    [[nodiscard]] VkImageView result(size_t index) const { return m_history[index].view; }

private:
    const VulkanDevice& m_device;
    VkSampler m_linear = VK_NULL_HANDLE;  // clamped, for the history
    VkSampler m_nearest = VK_NULL_HANDLE; // clamped, for this frame's images
    VkDescriptorSetLayout m_setLayout = VK_NULL_HANDLE;
    VkDescriptorPool m_pool = VK_NULL_HANDLE;
    VkPipelineLayout m_layout = VK_NULL_HANDLE;
    VkPipeline m_pipeline = VK_NULL_HANDLE;

    VkExtent2D m_scene{0, 0};
    VkExtent2D m_output{0, 0};
    vkutil::Image m_motion;
    std::array<vkutil::Image, 2> m_history;  // one is written while the other is read
    std::array<VkDescriptorSet, 2> m_sets{}; // [i] writes m_history[i]
    size_t m_next = 0;                       // the one to write
    bool m_empty = true;                     // neither was written yet
};

} // namespace forge
