// engine/src/renderer/AmbientOcclusion.cpp
#include "AmbientOcclusion.hpp"
#include "VulkanDevice.hpp"

#include "forge_gen/MeshShaders.hpp" // generated from checked-in .spv (ADR-011)

#include <algorithm>
#include <stdexcept>

namespace forge {

namespace {

// How far away something can still darken a surface, and the contrast of the
// result. A room's corners and the foot of a crate, not whole walls.
constexpr float kRadius = 0.8f; // metres
constexpr float kPower = 1.6f;

// Smallest side of the depth levels: depth_mips.comp always writes them all, and
// an image can only have as many as its size allows.
constexpr uint32_t kMinSide = 8;

// Push block of common/ao.glsl.
struct AoPush {
    float tanHalf[2];
    float texelFull[2];
    int32_t sizeFull[2];
    int32_t size[2];
    float depthTerms[2];
    int32_t direction[2];
    int32_t stride;
    int32_t slices;
    int32_t steps;
    float radius;
    float power;
    float farDepth;
    int32_t finish;
};
static_assert(sizeof(AoPush) == 76, "must match Push in common/ao.glsl");

constexpr VkFormat kDepthFormat = VK_FORMAT_R32_SFLOAT;
// Occlusion with the view depth beside it: the blur needs both of every texel,
// and one fetch is cheaper than two.
constexpr VkFormat kAoFormat = VK_FORMAT_R16G16_SFLOAT;
constexpr VkFormat kFullFormat = VK_FORMAT_R8_UNORM;

} // namespace

AmbientOcclusion::AmbientOcclusion(const VulkanDevice& device, VkPipelineCache cache)
    : m_device(device) {
    const VkDevice dev = device.device();

    VkSamplerCreateInfo samplerInfo{};
    samplerInfo.sType = VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO;
    samplerInfo.magFilter = VK_FILTER_NEAREST;
    samplerInfo.minFilter = VK_FILTER_NEAREST;
    samplerInfo.mipmapMode = VK_SAMPLER_MIPMAP_MODE_NEAREST;
    samplerInfo.addressModeU = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
    samplerInfo.addressModeV = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
    samplerInfo.addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
    samplerInfo.maxLod = VK_LOD_CLAMP_NONE;
    if (vkCreateSampler(dev, &samplerInfo, nullptr, &m_sampler) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateSampler (ao) failed");
    }

    // One layout for all four shaders: 0 the depth buffer, 1 what else they
    // read, 3 what they write.
    constexpr VkShaderStageFlags kCompute = VK_SHADER_STAGE_COMPUTE_BIT;
    const std::array<VkDescriptorSetLayoutBinding, 3> bindings{{
        {0, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1, kCompute, nullptr},
        {1, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1, kCompute, nullptr},
        {3, VK_DESCRIPTOR_TYPE_STORAGE_IMAGE, kDepthLevels, kCompute, nullptr},
    }};
    VkDescriptorSetLayoutCreateInfo setInfo{};
    setInfo.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO;
    setInfo.bindingCount = static_cast<uint32_t>(bindings.size());
    setInfo.pBindings = bindings.data();
    if (vkCreateDescriptorSetLayout(dev, &setInfo, nullptr, &m_setLayout) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateDescriptorSetLayout (ao) failed");
    }

    constexpr auto kSets = static_cast<uint32_t>(std::tuple_size_v<decltype(m_sets)>);
    const std::array<VkDescriptorPoolSize, 2> poolSizes{{
        {VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 2 * kSets},
        {VK_DESCRIPTOR_TYPE_STORAGE_IMAGE, kDepthLevels * kSets},
    }};
    VkDescriptorPoolCreateInfo poolInfo{};
    poolInfo.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO;
    poolInfo.maxSets = kSets;
    poolInfo.poolSizeCount = static_cast<uint32_t>(poolSizes.size());
    poolInfo.pPoolSizes = poolSizes.data();
    if (vkCreateDescriptorPool(dev, &poolInfo, nullptr, &m_pool) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateDescriptorPool (ao) failed");
    }

    const VkPushConstantRange pushRange{kCompute, 0, sizeof(AoPush)};
    VkPipelineLayoutCreateInfo layoutInfo{};
    layoutInfo.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO;
    layoutInfo.setLayoutCount = 1;
    layoutInfo.pSetLayouts = &m_setLayout;
    layoutInfo.pushConstantRangeCount = 1;
    layoutInfo.pPushConstantRanges = &pushRange;
    if (vkCreatePipelineLayout(dev, &layoutInfo, nullptr, &m_layout) != VK_SUCCESS) {
        throw std::runtime_error("vkCreatePipelineLayout (ao) failed");
    }

    m_depthPipeline = makePipeline(shaders::kDepthMipsComp, sizeof(shaders::kDepthMipsComp), cache);
    m_gtaoPipeline = makePipeline(shaders::kGtaoComp, sizeof(shaders::kGtaoComp), cache);
    m_blurPipeline = makePipeline(shaders::kGtaoBlurComp, sizeof(shaders::kGtaoBlurComp), cache);
    m_upsamplePipeline =
        makePipeline(shaders::kGtaoUpsampleComp, sizeof(shaders::kGtaoUpsampleComp), cache);
}

AmbientOcclusion::~AmbientOcclusion() {
    destroyTargets();
    const VkDevice dev = m_device.device();
    for (const VkPipeline pipeline :
         {m_depthPipeline, m_gtaoPipeline, m_blurPipeline, m_upsamplePipeline}) {
        vkDestroyPipeline(dev, pipeline, nullptr);
    }
    vkDestroyPipelineLayout(dev, m_layout, nullptr);
    vkDestroyDescriptorPool(dev, m_pool, nullptr);
    vkDestroyDescriptorSetLayout(dev, m_setLayout, nullptr);
    vkDestroySampler(dev, m_sampler, nullptr);
}

VkPipeline AmbientOcclusion::makePipeline(const uint32_t* words, size_t bytes,
                                          VkPipelineCache cache) const {
    const VkDevice dev = m_device.device();
    VkComputePipelineCreateInfo info{};
    info.sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO;
    info.stage.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    info.stage.stage = VK_SHADER_STAGE_COMPUTE_BIT;
    info.stage.module = vkutil::makeShaderModule(dev, words, bytes);
    info.stage.pName = "main";
    info.layout = m_layout;
    VkPipeline pipeline = VK_NULL_HANDLE;
    const VkResult created = vkCreateComputePipelines(dev, cache, 1, &info, nullptr, &pipeline);
    vkDestroyShaderModule(dev, info.stage.module, nullptr);
    if (created != VK_SUCCESS) {
        throw std::runtime_error("vkCreateComputePipelines (ao) failed");
    }
    return pipeline;
}

VkImageView AmbientOcclusion::makeView(VkImage image, VkFormat format, uint32_t level,
                                       uint32_t levels) const {
    VkImageViewCreateInfo info{};
    info.sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO;
    info.image = image;
    info.viewType = VK_IMAGE_VIEW_TYPE_2D;
    info.format = format;
    info.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, level, levels, 0, 1};
    VkImageView view = VK_NULL_HANDLE;
    if (vkCreateImageView(m_device.device(), &info, nullptr, &view) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateImageView (ao) failed");
    }
    return view;
}

AmbientOcclusion::Image AmbientOcclusion::makeImage(VkExtent2D size, VkFormat format,
                                                    uint32_t levels) const {
    Image out;
    vkutil::allocateImage(m_device, size.width, size.height, format,
                          VK_IMAGE_USAGE_STORAGE_BIT | VK_IMAGE_USAGE_SAMPLED_BIT, out.image,
                          out.memory, levels);
    out.view = makeView(out.image, format, 0, levels);
    return out;
}

void AmbientOcclusion::destroyImage(Image& image) const {
    const VkDevice dev = m_device.device();
    vkDestroyImageView(dev, image.view, nullptr);
    vkDestroyImage(dev, image.image, nullptr);
    vkFreeMemory(dev, image.memory, nullptr);
    image = {};
}

void AmbientOcclusion::createTargets(VkExtent2D screen, VkImageView depth, bool halfSize) {
    const VkDevice dev = m_device.device();
    m_screen = screen;
    m_halfSize = halfSize;
    m_grid = halfSize ? VkExtent2D{(screen.width + 1) / 2, (screen.height + 1) / 2} : screen;
    m_viewDepth = makeImage(
        {std::max((m_grid.width + 1) / 2, kMinSide), std::max((m_grid.height + 1) / 2, kMinSide)},
        kDepthFormat, kDepthLevels);
    for (uint32_t i = 0; i < kDepthLevels; ++i) {
        m_levelViews[i] = makeView(m_viewDepth.image, kDepthFormat, i, 1);
    }
    for (Image& image : m_ao) {
        image = makeImage(m_grid, kAoFormat, 1);
    }
    if (halfSize) {
        m_full = makeImage(screen, kFullFormat, 1);
    }

    vkResetDescriptorPool(dev, m_pool, 0);
    std::array<VkDescriptorSetLayout, std::tuple_size_v<decltype(m_sets)>> layouts{};
    layouts.fill(m_setLayout);
    VkDescriptorSetAllocateInfo allocInfo{};
    allocInfo.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO;
    allocInfo.descriptorPool = m_pool;
    allocInfo.descriptorSetCount = static_cast<uint32_t>(layouts.size());
    allocInfo.pSetLayouts = layouts.data();
    if (vkAllocateDescriptorSets(dev, &allocInfo, m_sets.data()) != VK_SUCCESS) {
        throw std::runtime_error("vkAllocateDescriptorSets (ao) failed");
    }

    const auto write = [&](VkDescriptorSet set, uint32_t binding, VkDescriptorType type,
                           const VkDescriptorImageInfo* images, uint32_t count) {
        VkWriteDescriptorSet info{};
        info.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
        info.dstSet = set;
        info.dstBinding = binding;
        info.descriptorCount = count;
        info.descriptorType = type;
        info.pImageInfo = images;
        vkUpdateDescriptorSets(dev, 1, &info, 0, nullptr);
    };
    // Our own images stay in GENERAL while the passes run.
    const auto reads = [&](VkDescriptorSet set, uint32_t binding, VkImageView view,
                           VkImageLayout layout = VK_IMAGE_LAYOUT_GENERAL) {
        const VkDescriptorImageInfo info{m_sampler, view, layout};
        write(set, binding, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, &info, 1);
    };
    const auto writes = [&](VkDescriptorSet set, VkImageView view) {
        // (The whole binding has to hold something, though only [0] is used.)
        std::array<VkDescriptorImageInfo, kDepthLevels> infos{};
        infos.fill({VK_NULL_HANDLE, view, VK_IMAGE_LAYOUT_GENERAL});
        write(set, 3, VK_DESCRIPTOR_TYPE_STORAGE_IMAGE, infos.data(), kDepthLevels);
    };
    for (const VkDescriptorSet set : m_sets) {
        reads(set, 0, depth, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
    }
    std::array<VkDescriptorImageInfo, kDepthLevels> levels{};
    for (uint32_t i = 0; i < kDepthLevels; ++i) {
        levels[i] = {VK_NULL_HANDLE, m_levelViews[i], VK_IMAGE_LAYOUT_GENERAL};
    }
    write(m_sets[0], 3, VK_DESCRIPTOR_TYPE_STORAGE_IMAGE, levels.data(), kDepthLevels);
    reads(m_sets[1], 1, m_viewDepth.view);
    writes(m_sets[1], m_ao[0].view);
    for (size_t axis = 0; axis < 2; ++axis) { // there and back
        reads(m_sets[2 + axis], 1, m_ao[axis].view);
        writes(m_sets[2 + axis], m_ao[1 - axis].view);
    }
    if (halfSize) {
        reads(m_sets[4], 1, m_ao[0].view);
        writes(m_sets[4], m_full.view);
    }
}

void AmbientOcclusion::destroyTargets() {
    for (VkImageView& view : m_levelViews) {
        vkDestroyImageView(m_device.device(), view, nullptr);
        view = VK_NULL_HANDLE;
    }
    destroyImage(m_viewDepth);
    for (Image& image : m_ao) {
        destroyImage(image);
    }
    destroyImage(m_full);
}

VkImageView AmbientOcclusion::result() const { return m_halfSize ? m_full.view : m_ao[0].view; }

void AmbientOcclusion::record(VkCommandBuffer cmd, const View& view, Quality quality) const {
    // Everything is written before it is read, so old contents go. The source
    // scope is the previous frame's use of these shared images.
    const auto claim = [&](VkImage image) {
        vkutil::transitionImage(
            cmd, image, VK_IMAGE_ASPECT_COLOR_BIT, 0, VK_REMAINING_MIP_LEVELS,
            VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_GENERAL,
            VK_PIPELINE_STAGE_2_COMPUTE_SHADER_BIT | VK_PIPELINE_STAGE_2_FRAGMENT_SHADER_BIT,
            VK_ACCESS_2_SHADER_STORAGE_WRITE_BIT, VK_PIPELINE_STAGE_2_COMPUTE_SHADER_BIT,
            VK_ACCESS_2_SHADER_STORAGE_WRITE_BIT);
    };
    claim(m_viewDepth.image);
    claim(m_ao[0].image);
    claim(m_ao[1].image);
    if (m_halfSize) {
        claim(m_full.image);
    }

    AoPush push{};
    push.tanHalf[0] = view.tanHalfFovX;
    push.tanHalf[1] = view.tanHalfFovY;
    push.texelFull[0] = 1.0f / static_cast<float>(m_screen.width);
    push.texelFull[1] = 1.0f / static_cast<float>(m_screen.height);
    push.sizeFull[0] = static_cast<int32_t>(m_screen.width);
    push.sizeFull[1] = static_cast<int32_t>(m_screen.height);
    push.size[0] = static_cast<int32_t>(m_grid.width);
    push.size[1] = static_cast<int32_t>(m_grid.height);
    // Inverse of the projection's depth: d = (f - n f / z) / (f - n).
    const float range = view.farPlane - view.nearPlane;
    push.depthTerms[0] = view.nearPlane * view.farPlane / range;
    push.depthTerms[1] = view.farPlane / range;
    push.stride = m_halfSize ? 2 : 1;
    push.slices = static_cast<int32_t>(quality.slices);
    push.steps = static_cast<int32_t>(quality.steps);
    push.radius = kRadius;
    push.power = kPower;
    push.farDepth = view.farPlane;

    // tile: how many texels one 8x8 workgroup covers along each side.
    const auto dispatch = [&](VkPipeline pipeline, VkDescriptorSet set, VkExtent2D size,
                              uint32_t tile) {
        vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline);
        vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, m_layout, 0, 1, &set, 0,
                                nullptr);
        vkCmdPushConstants(cmd, m_layout, VK_SHADER_STAGE_COMPUTE_BIT, 0, sizeof(push), &push);
        vkCmdDispatch(cmd, (size.width + tile - 1) / tile, (size.height + tile - 1) / tile, 1);
    };
    // What a pass wrote is there for the next one to read (and to overwrite:
    // the second blur writes where the first one read).
    const auto settle = [&] {
        VkMemoryBarrier2 barrier{};
        barrier.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER_2;
        barrier.srcStageMask = VK_PIPELINE_STAGE_2_COMPUTE_SHADER_BIT;
        barrier.srcAccessMask = VK_ACCESS_2_SHADER_STORAGE_WRITE_BIT;
        barrier.dstStageMask = VK_PIPELINE_STAGE_2_COMPUTE_SHADER_BIT;
        barrier.dstAccessMask =
            VK_ACCESS_2_SHADER_SAMPLED_READ_BIT | VK_ACCESS_2_SHADER_STORAGE_WRITE_BIT;
        VkDependencyInfo dependency{};
        dependency.sType = VK_STRUCTURE_TYPE_DEPENDENCY_INFO;
        dependency.memoryBarrierCount = 1;
        dependency.pMemoryBarriers = &barrier;
        vkCmdPipelineBarrier2(cmd, &dependency);
    };
    dispatch(m_depthPipeline, m_sets[0], m_grid, 16);
    settle();
    dispatch(m_gtaoPipeline, m_sets[1], m_grid, 8);
    settle();
    push.direction[0] = 1;
    dispatch(m_blurPipeline, m_sets[2], m_grid, 8);
    settle();
    push.direction[0] = 0;
    push.direction[1] = 1;
    push.finish = m_halfSize ? 0 : 1;
    dispatch(m_blurPipeline, m_sets[3], m_grid, 8);
    if (m_halfSize) {
        settle();
        dispatch(m_upsamplePipeline, m_sets[4], m_screen, 8);
    }
    vkutil::transitionImage(
        cmd, m_halfSize ? m_full.image : m_ao[0].image, VK_IMAGE_ASPECT_COLOR_BIT, 0, 1,
        VK_IMAGE_LAYOUT_GENERAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
        VK_PIPELINE_STAGE_2_COMPUTE_SHADER_BIT, VK_ACCESS_2_SHADER_STORAGE_WRITE_BIT,
        VK_PIPELINE_STAGE_2_FRAGMENT_SHADER_BIT, VK_ACCESS_2_SHADER_SAMPLED_READ_BIT);
}

} // namespace forge
