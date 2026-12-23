// engine/src/renderer/TemporalAa.cpp
#include "TemporalAa.hpp"

#include "forge_gen/MeshShaders.hpp" // generated from checked-in .spv (ADR-011)

#include <stdexcept>

namespace forge {

namespace {

// Push block of taa.comp.
struct TaaPush {
    glm::mat4 reproject;
    glm::vec2 jitter;
    glm::vec2 depthTerms;
    glm::ivec2 sceneSize;
    glm::ivec2 size;
    float exposure;
    float history;
};
static_assert(sizeof(TaaPush) == 104, "must match Push in taa.comp");

// The history needs more than 8 bits a channel (it is linear HDR), and every GPU
// can write this format from a shader.
constexpr VkFormat kHistoryFormat = VK_FORMAT_R16G16B16A16_SFLOAT;
constexpr uint32_t kReads = 4; // scene, depth, motion, history

glm::ivec2 toVec(VkExtent2D size) {
    return {static_cast<int32_t>(size.width), static_cast<int32_t>(size.height)};
}

} // namespace

TemporalAa::TemporalAa(const VulkanDevice& device, VkPipelineCache cache) : m_device(device) {
    const VkDevice dev = device.device();

    VkSamplerCreateInfo samplerInfo{};
    samplerInfo.sType = VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO;
    samplerInfo.magFilter = VK_FILTER_LINEAR;
    samplerInfo.minFilter = VK_FILTER_LINEAR;
    samplerInfo.mipmapMode = VK_SAMPLER_MIPMAP_MODE_NEAREST;
    samplerInfo.addressModeU = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
    samplerInfo.addressModeV = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
    samplerInfo.addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
    VkSamplerCreateInfo nearestInfo = samplerInfo;
    nearestInfo.magFilter = VK_FILTER_NEAREST;
    nearestInfo.minFilter = VK_FILTER_NEAREST;
    if (vkCreateSampler(dev, &samplerInfo, nullptr, &m_linear) != VK_SUCCESS ||
        vkCreateSampler(dev, &nearestInfo, nullptr, &m_nearest) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateSampler (taa) failed");
    }

    std::array<VkDescriptorSetLayoutBinding, kReads + 1> bindings{};
    for (uint32_t i = 0; i <= kReads; ++i) {
        bindings[i] = {i,
                       i < kReads ? VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER
                                  : VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,
                       1, VK_SHADER_STAGE_COMPUTE_BIT, nullptr};
    }
    VkDescriptorSetLayoutCreateInfo setInfo{};
    setInfo.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO;
    setInfo.bindingCount = static_cast<uint32_t>(bindings.size());
    setInfo.pBindings = bindings.data();
    if (vkCreateDescriptorSetLayout(dev, &setInfo, nullptr, &m_setLayout) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateDescriptorSetLayout (taa) failed");
    }

    constexpr auto kSets = static_cast<uint32_t>(std::tuple_size_v<decltype(m_sets)>);
    const std::array<VkDescriptorPoolSize, 2> poolSizes{{
        {VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, kReads * kSets},
        {VK_DESCRIPTOR_TYPE_STORAGE_IMAGE, kSets},
    }};
    VkDescriptorPoolCreateInfo poolInfo{};
    poolInfo.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO;
    poolInfo.maxSets = kSets;
    poolInfo.poolSizeCount = static_cast<uint32_t>(poolSizes.size());
    poolInfo.pPoolSizes = poolSizes.data();
    if (vkCreateDescriptorPool(dev, &poolInfo, nullptr, &m_pool) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateDescriptorPool (taa) failed");
    }

    const VkPushConstantRange pushRange{VK_SHADER_STAGE_COMPUTE_BIT, 0, sizeof(TaaPush)};
    VkPipelineLayoutCreateInfo layoutInfo{};
    layoutInfo.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO;
    layoutInfo.setLayoutCount = 1;
    layoutInfo.pSetLayouts = &m_setLayout;
    layoutInfo.pushConstantRangeCount = 1;
    layoutInfo.pPushConstantRanges = &pushRange;
    if (vkCreatePipelineLayout(dev, &layoutInfo, nullptr, &m_layout) != VK_SUCCESS) {
        throw std::runtime_error("vkCreatePipelineLayout (taa) failed");
    }
    m_pipeline = vkutil::makeComputePipeline(dev, cache, m_layout, shaders::kTaaComp,
                                             sizeof(shaders::kTaaComp));
}

TemporalAa::~TemporalAa() {
    destroyTargets();
    const VkDevice dev = m_device.device();
    vkDestroyPipeline(dev, m_pipeline, nullptr);
    vkDestroyPipelineLayout(dev, m_layout, nullptr);
    vkDestroyDescriptorPool(dev, m_pool, nullptr);
    vkDestroyDescriptorSetLayout(dev, m_setLayout, nullptr);
    vkDestroySampler(dev, m_linear, nullptr);
    vkDestroySampler(dev, m_nearest, nullptr);
}

void TemporalAa::createTargets(VkExtent2D scene, VkExtent2D output, VkImageView color,
                               VkImageView depth) {
    const VkDevice dev = m_device.device();
    m_scene = scene;
    m_output = output;
    m_motion = vkutil::makeImage(m_device, scene, kMotionFormat,
                                 VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_SAMPLED_BIT);
    for (vkutil::Image& image : m_history) {
        image = vkutil::makeImage(m_device, output, kHistoryFormat,
                                  VK_IMAGE_USAGE_STORAGE_BIT | VK_IMAGE_USAGE_SAMPLED_BIT);
    }
    m_next = 0;
    m_empty = true;

    vkResetDescriptorPool(dev, m_pool, 0);
    const std::array<VkDescriptorSetLayout, 2> layouts{m_setLayout, m_setLayout};
    VkDescriptorSetAllocateInfo allocInfo{};
    allocInfo.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO;
    allocInfo.descriptorPool = m_pool;
    allocInfo.descriptorSetCount = static_cast<uint32_t>(layouts.size());
    allocInfo.pSetLayouts = layouts.data();
    if (vkAllocateDescriptorSets(dev, &allocInfo, m_sets.data()) != VK_SUCCESS) {
        throw std::runtime_error("vkAllocateDescriptorSets (taa) failed");
    }
    for (size_t i = 0; i < m_sets.size(); ++i) {
        std::array<VkDescriptorImageInfo, kReads + 1> images{};
        const std::array<VkImageView, kReads> reads{color, depth, m_motion.view,
                                                    m_history[1 - i].view};
        for (uint32_t b = 0; b < kReads; ++b) {
            images[b] = {b + 1 == kReads ? m_linear : m_nearest, reads[b],
                         VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL};
        }
        images[kReads] = {VK_NULL_HANDLE, m_history[i].view, VK_IMAGE_LAYOUT_GENERAL};
        std::array<VkWriteDescriptorSet, kReads + 1> writes{};
        for (uint32_t b = 0; b <= kReads; ++b) {
            writes[b].sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
            writes[b].dstSet = m_sets[i];
            writes[b].dstBinding = b;
            writes[b].descriptorCount = 1;
            writes[b].descriptorType = b < kReads ? VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER
                                                  : VK_DESCRIPTOR_TYPE_STORAGE_IMAGE;
            writes[b].pImageInfo = &images[b];
        }
        vkUpdateDescriptorSets(dev, static_cast<uint32_t>(writes.size()), writes.data(), 0,
                               nullptr);
    }
}

void TemporalAa::destroyTargets() {
    vkutil::destroyImage(m_device.device(), m_motion);
    for (vkutil::Image& image : m_history) {
        vkutil::destroyImage(m_device.device(), image);
    }
}

size_t TemporalAa::record(VkCommandBuffer cmd, const View& view) {
    const size_t index = m_next;
    // Who touched the history images before: the last two frames' passes, and
    // the fragment shaders that read their results.
    constexpr VkPipelineStageFlags2 kUsers =
        VK_PIPELINE_STAGE_2_COMPUTE_SHADER_BIT | VK_PIPELINE_STAGE_2_FRAGMENT_SHADER_BIT;
    const auto claim = [&](VkImage image, VkImageLayout to, VkAccessFlags2 access) {
        vkutil::transitionImage(
            cmd, image, VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, VK_IMAGE_LAYOUT_UNDEFINED, to, kUsers,
            VK_ACCESS_2_SHADER_STORAGE_WRITE_BIT, VK_PIPELINE_STAGE_2_COMPUTE_SHADER_BIT, access);
    };
    if (m_empty) { // nothing in it, but it is bound
        claim(m_history[1 - index].image, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
              VK_ACCESS_2_SHADER_SAMPLED_READ_BIT);
    }
    claim(m_history[index].image, VK_IMAGE_LAYOUT_GENERAL, VK_ACCESS_2_SHADER_STORAGE_WRITE_BIT);

    TaaPush push{};
    push.reproject = view.reproject;
    push.jitter = view.jitter;
    // Inverse of the projection's depth, as in AmbientOcclusion::record.
    const float range = view.farPlane - view.nearPlane;
    push.depthTerms = {view.nearPlane * view.farPlane / range, view.farPlane / range};
    push.sceneSize = toVec(m_scene);
    push.size = toVec(m_output);
    push.exposure = view.exposure;
    push.history = view.cut || m_empty ? 0.0f : 1.0f;
    vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, m_pipeline);
    vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, m_layout, 0, 1, &m_sets[index], 0,
                            nullptr);
    vkCmdPushConstants(cmd, m_layout, VK_SHADER_STAGE_COMPUTE_BIT, 0, sizeof(push), &push);
    vkCmdDispatch(cmd, (m_output.width + 7) / 8, (m_output.height + 7) / 8, 1);

    // For bloom and composite now, and for this pass in the next frame.
    vkutil::transitionImage(
        cmd, m_history[index].image, VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, VK_IMAGE_LAYOUT_GENERAL,
        VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, VK_PIPELINE_STAGE_2_COMPUTE_SHADER_BIT,
        VK_ACCESS_2_SHADER_STORAGE_WRITE_BIT, kUsers, VK_ACCESS_2_SHADER_SAMPLED_READ_BIT);
    m_empty = false;
    m_next = 1 - index;
    return index;
}

} // namespace forge
