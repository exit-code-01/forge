// engine/src/renderer/Renderer.cpp
#include "AmbientOcclusion.hpp"
#include "LampShadows.hpp"
#include "RendererInternal.hpp"
#include "TemporalAa.hpp"
#include "VulkanBuffer.hpp"
#include "VulkanCommon.hpp" // volk first: gives glfw3.h the Vulkan types below
#include "VulkanDevice.hpp"
#include "VulkanSwapchain.hpp"
#include "VulkanTexture.hpp"

#include "assets/TextureCook.hpp"
#include "forge/core/Log.hpp"
#include "forge/platform/Window.hpp"
#include "forge/renderer/Renderer.hpp"
#include "forge/renderer/VulkanContext.hpp"

// Second (and last) TU that includes GLFW, for exactly one call:
// glfwCreateWindowSurface. Documented as the ADR-004 exception in ADR-010.
#define GLFW_INCLUDE_NONE
#include <GLFW/glfw3.h>

#include "forge/platform/DisplayHdr.hpp"
#include "forge_gen/MeshShaders.hpp" // generated from checked-in .spv (ADR-011)

#include <glm/gtc/matrix_transform.hpp>
#include <glm/gtc/type_ptr.hpp>
#include <glm/packing.hpp>
#include <glm/vec4.hpp>

#include <algorithm>
#include <array>
#include <bit>
#include <chrono>
#include <cfloat>
#include <cmath>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <future>
#include <limits>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace forge {

namespace {

using vkutil::allocateImage;
using vkutil::makeShaderModule;

// CPU records frame N+1 while the GPU draws frame N. Two is the sweet spot:
// three adds latency, one serializes CPU and GPU.
constexpr uint32_t kFramesInFlight = 2;

// Directional shadows (ADR-014, cascaded since ADR-033): one key light, three
// cascades in the layers of one D32 array image, each a square of
// RenderSettings::shadowMapSize texels (ADR-038).
// Each cascade is a sphere around its slice of the view frustum (radius
// depends only on fov/aspect/splits, so the map size in world units never
// changes as the camera turns) snapped to whole texels in light space (so
// it never swims as the camera moves).
constexpr uint32_t kShadowCascades = 3; // must match kCascades in common/frame.glsl
// Shadows reach kShadowFar metres (fading out from kShadowFadeStart), or
// the camera's far plane if that is nearer. The Surface wants >= 60 m.
constexpr float kShadowFar = 72.0f;
constexpr float kShadowFadeStart = 60.0f;
// Practical split scheme: lambda blends logarithmic (1) and uniform (0)
// splits. 0.6 gives ~10 / 24 / 72 m: cascade 0 texels ~1.2 cm, finer than
// the old single 32 m map's 1.6 cm, so rooms keep their crisp shadows.
constexpr float kCascadeSplitLambda = 0.6f;
// GPU timestamps per frame slot (ADR-038): the whole frame, then each zone.
constexpr uint32_t kQueriesPerFrame = 2 + 2 * kZoneCount;
// Casters up to this far TOWARD the light beyond a cascade's sphere still
// land in its map (a 30 m tower under a 35-degree sun is ~55 m up-ray).
constexpr float kCasterReach = 120.0f;
// mesh.frag: cross-fade band at a cascade's map edge (fraction of the map),
// and the normal-offset bias in texels of the cascade sampled.
constexpr float kCascadeBlendBand = 0.06f;
constexpr float kShadowNormalOffsetTexels = 1.0f;

// Scene color target: linear, scene-referred HDR. Half-float keeps emissive
// values far above 1.0 intact for bloom and the tone mapper. (Color
// attachment + blend + linear filtering on this format are spec-mandatory.)
constexpr VkFormat kHdrFormat = VK_FORMAT_R16G16B16A16_SFLOAT;

// Bloom: a mip chain starting at half resolution. Six levels reach a blur
// radius of roughly a tenth of the screen at 720p; fewer are used when the
// window is too small to hold them.
constexpr uint32_t kMaxBloomMips = 6;
constexpr float kBloomThreshold = 1.0f; // scene-referred brightness where bloom starts
constexpr float kBloomKnee = 0.5f;      // soft-knee half-width around the threshold
// The chain is summed and averaged over its mips, which leaves thin emitters
// (most of whose energy lives in the first mips) faint; this gain is tuned so
// setBloom(0.6) gives a 3-pixel, radiance-6 laser beam a clear soft halo.
constexpr float kBloomGain = 2.0f;

// Hard cap on live textures: the size of the texture array every material
// indexes (uTextures in mesh.frag and sky.frag must match). Exhaustion falls
// back to white, logged.
constexpr uint32_t kMaxTextures = Renderer::kMaxTextures;

// Per-draw data in storage buffers (ADR-038). Items past kMaxInstances are
// dropped, with one warning. Every pass writes the indices of the items it
// draws into DrawRefs, one run per (pipeline, material, mesh), and each run is
// one instanced draw.
constexpr uint32_t kMaxInstances = 16384;
constexpr uint32_t kMaxMaterials = 4 * kMaxTextures; // one per texture, and three times as many named
// Each cascade, the prepass, the scene (see-through items twice), the motion pass and
// each tile of the lamps' shadows may draw every instance once.
constexpr uint32_t kMaxDrawRefs =
    kMaxInstances * (kShadowCascades + 4 + LampShadows::kMaxTilesAfterCut);

// Per-frame GPU data (ADR-012). Layout mirrors the std140 block in
// common/frame.glsl: mat4s then vec4s — nothing that std140 would repack.
struct FrameUbo {
    glm::mat4 viewProj;
    glm::mat4 lightViewProj; // world -> light clip (shadow render AND sample)
    glm::vec4 cameraPos;
    glm::vec4 lightDirection; // xyz: surface -> light, normalized
    glm::vec4 lightColor;     // rgb * intensity
    glm::vec4 fogColor;       // rgb linear, a: density per meter (0 = off)
    glm::vec4 ambientSky;     // hemisphere ambient, normal pointing up
    glm::vec4 ambientGround;  // hemisphere ambient, normal pointing down
    glm::vec4 counts;         // x: active point lights, y: shade boxes
    glm::vec4 pointPosRadius[Renderer::kMaxPointLights]; // xyz world pos, w radius
    glm::vec4 pointColor[Renderer::kMaxPointLights];     // rgb * HDR intensity, a: its shadows
    // Sky (ADR-030), read by sky.frag.
    glm::mat4 invViewProj; // clip -> world, for sky view rays
    glm::vec4 skyZenith;   // rgb
    glm::vec4 skyHorizon;  // rgb, a: panorama yaw (radians)
    glm::vec4 skyGround;   // rgb, a: the panorama's index in the texture array
    glm::vec4 skySun;      // rgb: disc radiance, a: cos(angular radius), 2 = no disc
    glm::vec4 skyParams;   // x: panorama on, y: its intensity, z: fog distance, w: halo
    // Shadow cascades (ADR-033), read by mesh.frag. The shadow pass itself
    // takes its cascade's matrix as a push constant.
    glm::mat4 cascadeViewProj[kShadowCascades]; // world -> cascade light clip
    glm::vec4 cascadeTexel;                     // xyz: world size of one texel per cascade
    glm::vec4 shadowParams; // x: fade start, y: fade end (m), z: blend band, w: normal offset
    glm::vec4 screen;       // xy: 1 / the scene's size in pixels, z: 1 = show ambient occlusion
    // Temporal anti-aliasing (R8). viewProj and invViewProj include the jitter.
    glm::mat4 prevViewProj; // world -> clip in the last frame, without its jitter
    glm::vec4 jitter;       // xy: how far this frame's picture is shifted, in pixels, z: a number
                            // for this frame's noise, w: 1 = averaged over time
    glm::vec4 lampShadows;  // x: 1 / rows in the point lights' shadow image
    // Rooms the open sky does not reach (Renderer::ShadeBox).
    glm::vec4 shadeMin[Renderer::kMaxShadeBoxes]; // xyz, w: share of the ambient light
    glm::vec4 shadeMax[Renderer::kMaxShadeBoxes]; // xyz, w: fade in metres
    glm::vec4 walker; // xyz: feet of who walks through the plants, w: radius (setWalker)
};
static_assert(sizeof(FrameUbo) == 240 + 32 * Renderer::kMaxPointLights + 144 +
                                      64 * kShadowCascades + 48 + 96 +
                                      32 * Renderer::kMaxShadeBoxes + 16,
              "must match the std140 block in common/frame.glsl");

// One DrawItem on the GPU, and one material (std430, ADR-038).
struct GpuInstance {
    glm::mat4 model;
    glm::mat4 prevModel; // last frame's, for items the motion pass draws
    glm::vec4 emissive;  // rgb: linear HDR radiance, a: roughness (< 0 = the material's)
    glm::vec4 tint;      // rgb: albedo multiplier, a: metallic (< 0 = the material's)
    glm::vec4 anchor;    // xyz: box-projection anchor (DrawItem::anchor)
    glm::uvec4 ids;      // x: material, y: joint offset, z: last frame's joint offset, w: kInst*
                         // and from bit kInstLightShift on, which point lights reach it
};
static_assert(sizeof(GpuInstance) == 192, "must match GpuInstance in common/draw.glsl");
struct GpuMaterial {
    glm::vec4 baseColor{1.0f, 1.0f, 1.0f, 0.0f}; // rgb: factor, a: alpha cutoff (0 = no test)
    glm::vec4 params{0.0f}; // roughness, metallic, normal scale, occlusion strength
    glm::vec4 emissive{0.0f, 0.0f, 0.0f, 1.0f}; // rgb: factor * strength, a: opacity
    glm::vec4 uv{1.0f, 1.0f, 0.0f, 0.0f};       // xy: uv multiplier or tiles per metre, zw: offset
    glm::uvec4 tex{0u};   // base colour, normal, ORM, emissive (texture array indices)
    glm::uvec4 flags{0u}; // x: kMat* bits, y: macro strength, cells per metre (halves),
                          // z: rim width (float bits)
};
static_assert(sizeof(GpuMaterial) == 96, "must match GpuMaterial in common/draw.glsl");

// GpuMaterial::flags.x, as in common/draw.glsl.
constexpr uint32_t kMatBox = 1;
constexpr uint32_t kMatNormalMap = 2;
constexpr uint32_t kMatOrmMap = 4;
constexpr uint32_t kMatEmissiveMap = 8;
constexpr uint32_t kMatTriplanar = 16;
constexpr uint32_t kMatFlipBack = 32;
constexpr uint32_t kMatMacro = 64;
constexpr uint32_t kMatNoRepeat = 128;
constexpr uint32_t kMatSheet = 256;
constexpr uint32_t kMatGround = 512;
constexpr uint32_t kMatSway = 1024;
// GpuInstance::ids.w, as in common/draw.glsl.
constexpr uint32_t kInstNoAo = 1;
constexpr uint32_t kInstFleeting = 2;
constexpr uint32_t kInstLightShift = 16;
// See-through items look at this many point lights only: what they add is faint, and
// each costs as much as on a wall.
constexpr int kPaneLights = 4;
static_assert(Renderer::kMaxPointLights <= 16 && kMaxInstances <= 1u << 16,
              "mesh.frag gets an item's index and its lights as the two halves of one uint");

// The only scene push constant: the cascade the shadow pass is drawing.
struct ShadowPush {
    glm::mat4 lightViewProj;
};

// Push block shared by the post shaders (bloom_down/up, composite, fxaa), whose
// meaning is documented per shader. The bloom shaders declare only the first.
struct PostPush {
    glm::vec4 params{0.0f};
    glm::vec4 source{0.0f};                    // xy: texel size of the image read, z: sharpening
    glm::vec4 display{1.0f, 0.0f, 0.0f, 0.0f}; // x: headroom over paper white (HDR)
    glm::vec4 eye{0.0f};                       // setEye
};
enum class PostBlend { None, Add, Scale }; // Scale: what is there, times what is drawn

// What FXAA reads: the finished picture, with 8 bits spaced as the eye sees them.
constexpr VkFormat kLdrFormat = VK_FORMAT_R8G8B8A8_SRGB;
// Sharpening after each kind of anti-aliasing (composite.frag, fxaa.frag).
constexpr float kTaaSharpening = 0.6f;
constexpr float kFxaaSharpening = 0.6f;
// The camera moved further than this in one frame: a teleport or a cut, which the
// last frames say nothing about.
constexpr float kCutMetres = 2.0f;
constexpr float kCutCosine = 0.866f; // 30 degrees

// Element `index` (from 1) of the Halton sequence of `base`: 0..1, and any run of
// them is spread evenly.
float halton(uint32_t index, uint32_t base) {
    float result = 0.0f;
    float step = 1.0f;
    for (uint32_t i = index; i > 0; i /= base) {
        step /= static_cast<float>(base);
        result += step * static_cast<float>(i % base);
    }
    return result;
}

// Hemisphere ambient (mesh.frag): a small neutral floor plus a fraction of
// the room's key-light color, so the per-room mood set by setLighting() also
// tints the shadows. Ground = dimmer, slightly warm "bounce".
// Levels are tuned for the ACES curve, whose toe crushes far harder than the
// Reinhard it replaced: these keep key-light shadows about where they were.
constexpr glm::vec3 kAmbientSkyBase{0.040f, 0.046f, 0.060f};
constexpr float kAmbientSkyFromKey = 0.028f;
constexpr glm::vec3 kAmbientGroundBase{0.020f, 0.018f, 0.016f};
constexpr float kAmbientGroundFromKey = 0.012f;

// The REAL pixel size right now (HiDPI-safe, unlike the cached WindowDesc
// size). {0,0} while minimized — the caller must skip the frame.
VkExtent2D framebufferExtent(const Window& window) {
    int width = 0;
    int height = 0;
    glfwGetFramebufferSize(window.nativeHandle(), &width, &height);
    return {static_cast<uint32_t>(width), static_cast<uint32_t>(height)};
}

VkSemaphore makeSemaphore(VkDevice device) {
    VkSemaphoreCreateInfo info{};
    info.sType = VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO;
    VkSemaphore semaphore = VK_NULL_HANDLE;
    if (vkCreateSemaphore(device, &info, nullptr, &semaphore) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateSemaphore failed");
    }
    return semaphore;
}

// D32 is universal on desktop; the fallbacks carry a stencil we don't use yet.
VkFormat findDepthFormat(VkPhysicalDevice gpu) {
    for (const VkFormat format :
         {VK_FORMAT_D32_SFLOAT, VK_FORMAT_D32_SFLOAT_S8_UINT, VK_FORMAT_D24_UNORM_S8_UINT}) {
        VkFormatProperties props{};
        vkGetPhysicalDeviceFormatProperties(gpu, format, &props);
        if ((props.optimalTilingFeatures & VK_FORMAT_FEATURE_DEPTH_STENCIL_ATTACHMENT_BIT) != 0) {
            return format;
        }
    }
    throw std::runtime_error("no supported depth format");
}

bool formatHasStencil(VkFormat format) {
    return format == VK_FORMAT_D32_SFLOAT_S8_UINT || format == VK_FORMAT_D24_UNORM_S8_UINT;
}

// Whole-image transition; the mip-aware version lives in vkutil (shared with
// VulkanTexture's mip-generation cascade).
void transitionImage(VkCommandBuffer cmd, VkImage image, VkImageAspectFlags aspect,
                     VkImageLayout from, VkImageLayout to, VkPipelineStageFlags2 srcStage,
                     VkAccessFlags2 srcAccess, VkPipelineStageFlags2 dstStage,
                     VkAccessFlags2 dstAccess) {
    vkutil::transitionImage(cmd, image, aspect, 0, VK_REMAINING_MIP_LEVELS, from, to, srcStage,
                            srcAccess, dstStage, dstAccess);
}

// The engine's built-in placeholder albedo (ADR-013): an 8x8 checker in warm
// orange / off-white, generated at startup. stb_image + real files are P5's
// job; the sampling machinery is identical either way.
std::vector<uint8_t> makeCheckerTexels(uint32_t size, uint32_t checkSize) {
    std::vector<uint8_t> texels(static_cast<size_t>(size) * size * 4);
    constexpr uint8_t kA[4] = {235, 137, 66, 255};  // warm orange (sRGB)
    constexpr uint8_t kB[4] = {240, 236, 228, 255}; // off-white (sRGB)
    for (uint32_t y = 0; y < size; ++y) {
        for (uint32_t x = 0; x < size; ++x) {
            const bool odd = (((x / checkSize) + (y / checkSize)) & 1u) != 0;
            const uint8_t* c = odd ? kA : kB;
            uint8_t* dst = &texels[(static_cast<size_t>(y) * size + x) * 4];
            dst[0] = c[0];
            dst[1] = c[1];
            dst[2] = c[2];
            dst[3] = c[3];
        }
    }
    return texels;
}

// One shadow cascade for the frame (ADR-033). `viewProj` renders AND
// samples it; the light-space box (centre +- radius in x/y, zBottom..zTop
// in light-view z, larger z = nearer the light) also culls its casters.
struct Cascade {
    glm::mat4 viewProj{1.0f};
    glm::vec3 center{0.0f}; // light-view space, x/y snapped to whole texels
    float radius = 0.0f;
    float zTop = 0.0f;
    float zBottom = 0.0f;
    float texel = 0.0f; // world size of one shadow texel
};

// Rotation-only light view looking along -dir from the origin: fixed for a
// given light direction, so a texel grid in its space ignores the camera.
glm::mat4 lightRotation(glm::vec3 dir) {
    const glm::vec3 up =
        std::abs(dir.y) > 0.99f ? glm::vec3(0.0f, 0.0f, 1.0f) : glm::vec3(0.0f, 1.0f, 0.0f);
    return glm::lookAt(glm::vec3(0.0f), -dir, up);
}

// Bounding sphere of the view-frustum slice between view depths n and f.
// The slice is symmetric about the view axis, so the centre lies on it, at
// the depth equidistant from a near and a far corner — clamped to the far
// plane when the far cross-section alone is wider (wide FOVs). k = the
// cross-section's half-diagonal per metre of depth. Returns {depth, radius}.
std::pair<float, float> sliceSphere(float n, float f, float k) {
    const float depth = std::min((f + n) * (1.0f + k * k) * 0.5f, f);
    const float radius = std::sqrt((f - depth) * (f - depth) + k * k * f * f);
    return {depth, radius};
}

// Fits cascade `c` around the slice [n, f] of the camera's frustum.
Cascade fitCascade(const glm::mat4& lightRot, glm::vec3 camPos, glm::vec3 camForward, float n,
                   float f, float k, uint32_t mapSize) {
    const auto [depth, sphereRadius] = sliceSphere(n, f, k);
    // Quantize the radius UP to 1/8 of its power of two: the sprint FOV
    // change then re-grids a cascade once or twice instead of every frame.
    const float step = std::exp2(std::floor(std::log2(std::max(sphereRadius, 1e-3f))) - 3.0f);
    Cascade out;
    out.radius = std::ceil(sphereRadius / step) * step;
    out.texel = 2.0f * out.radius / static_cast<float>(mapSize);
    out.center = glm::vec3(lightRot * glm::vec4(camPos + camForward * depth, 1.0f));
    out.center.x = std::floor(out.center.x / out.texel) * out.texel;
    out.center.y = std::floor(out.center.y / out.texel) * out.texel;
    out.zTop = out.center.z + out.radius + kCasterReach;
    out.zBottom = out.center.z - out.radius;
    // glm::ortho (RH, zero-to-one): view z = -near -> 0, -far -> 1.
    const glm::mat4 proj =
        glm::ortho(out.center.x - out.radius, out.center.x + out.radius, out.center.y - out.radius,
                   out.center.y + out.radius, -out.zTop, -out.zBottom);
    out.viewProj = proj * lightRot;
    return out;
}

} // namespace

struct Renderer::Impl {
    Window& window;
    VulkanContext& context;
    VkSurfaceKHR surface = VK_NULL_HANDLE;
    std::unique_ptr<VulkanDevice> device;
    std::unique_ptr<VulkanSwapchain> swapchain;
    RenderSettings settings;
    VkSampler materialSampler = VK_NULL_HANDLE; // shared by every texture slot
    VkPipelineCache pipelineCache = VK_NULL_HANDLE;
    std::string pipelineCachePath;

    // Depth buffer: ONE image shared by all frames in flight — the per-frame
    // barrier in record() serializes access, so N copies buy nothing.
    VkImage depthImage = VK_NULL_HANDLE;
    VkDeviceMemory depthMemory = VK_NULL_HANDLE;
    VkImageView depthView = VK_NULL_HANDLE;
    VkImageView depthSampleView = VK_NULL_HANDLE; // depth aspect only, for shaders
    VkFormat depthFormat = VK_FORMAT_UNDEFINED;
    // Null when the GPU cannot run it; without targets while it is off.
    std::unique_ptr<AmbientOcclusion> ao;
    std::unique_ptr<TemporalAa> taa; // without targets while it is off
    std::unique_ptr<LampShadows> lamps;
    std::chrono::steady_clock::time_point lastFrame{}; // when it was drawn

    // Descriptors split by UPDATE FREQUENCY (ADR-017): set 0 = per-frame
    // (UBO, shadow map, per-draw buffers), set 1 = every texture in one array
    // (ADR-038). Both bind once per command buffer.
    VkDescriptorSetLayout frameSetLayout = VK_NULL_HANDLE;
    VkDescriptorSetLayout textureSetLayout = VK_NULL_HANDLE;
    VkDescriptorPool descriptorPool = VK_NULL_HANDLE;
    std::array<VkDescriptorSet, kFramesInFlight> frameSets{};
    VkDescriptorSet textureSet = VK_NULL_HANDLE;
    std::array<GpuBuffer, kFramesInFlight> frameUbos;
    // Joint palettes (ADR-030): per frame in flight, persistently mapped,
    // set 0 binding 2 — same fence-guarded ownership as the frame UBO. The
    // second half repeats the last frame's palette, for the motion pass.
    std::array<GpuBuffer, kFramesInFlight> jointBuffers;
    std::vector<glm::mat4> lastJoints;
    uint32_t jointCount = 0; // matrices uploaded for the frame being recorded
    // Per-draw data (ADR-038), set 0 bindings 3-5. Mapped, and possibly in
    // write-combined GPU memory: only ever written, never read back.
    std::array<GpuBuffer, kFramesInFlight> instanceBuffers; // GpuInstance[kMaxInstances]
    std::array<GpuBuffer, kFramesInFlight> drawRefBuffers;  // uint32_t[kMaxDrawRefs]
    GpuBuffer materialBuffer; // GpuMaterial[kMaxMaterials]; one copy, written at load time
    uint32_t materialCount = 0;
    uint32_t namedMaterials = 0; // ...of which made by addMaterial
    struct MaterialTraits {      // what recording needs to know of a material
        bool glows = false;      // emissive above 1: a light source, casts no shadow
        bool cutout = false;     // has an alpha cutoff: the pipelines that discard
        bool blended = false;    // see-through: drawn last, over the rest
        bool below = false;      // still water (mesh.frag): under every other see-through thing
        bool doubleSided = false;
    };
    std::vector<MaterialTraits> materialTraits;

    // GPU resource tables; handles are indices. Entry 0 of textures is the
    // built-in checker placeholder (ADR-013).
    struct MeshEntry {
        GpuBuffer vertexBuffer;
        GpuBuffer indexBuffer;
        GpuBuffer skinBuffer; // SkinVertex stream; empty for static meshes
        uint32_t indexCount = 0;
        // A mesh of addMeshes: its part of a shared pair of buffers (sharedMeshes).
        uint32_t shared = 0; // 1-based pair, 0 = its own buffers above
        uint32_t firstIndex = 0;
        int32_t firstVertex = 0;
        uint32_t jointSpan = 0; // highest joint index referenced + 1 (skinned only)
        // Model-space bounding sphere (xyz centre, w radius) of the vertices,
        // for per-cascade caster culling (ADR-033). w < 0 = never culled.
        glm::vec4 bounds{0.0f, 0.0f, 0.0f, -1.0f};
    };
    std::vector<MeshEntry> meshes;
    std::vector<std::pair<GpuBuffer, GpuBuffer>> sharedMeshes; // vertices, indices
    struct TextureEntry {
        std::unique_ptr<VulkanTexture> texture;
        uint32_t material = 0; // its implicit material: this texture, default surface
    };
    std::vector<TextureEntry> textures;
    // addImageTexture hands images to the cooker's threads; the entry has no
    // texture (its slot shows texture 0) until finishTextures.
    struct PendingTexture {
        uint32_t handle = 0;
        TextureKind kind = TextureKind::Color;
        float alphaCutoff = 0.5f;
        std::future<assets::CookedTexture> job;
    };
    std::vector<PendingTexture> pendingTextures;
    std::unique_ptr<assets::TextureCooker> cooker; // made on first use
    std::string textureCachePath;
    bool blockCompression = false;

    // Directional shadow map (ADR-014): persistent, NOT tied to the swapchain.
    // One layer per cascade (ADR-033): the array view is sampled, the
    // per-layer views are the depth attachments.
    VkImage shadowImage = VK_NULL_HANDLE;
    VkDeviceMemory shadowMemory = VK_NULL_HANDLE;
    VkImageView shadowView = VK_NULL_HANDLE; // 2D_ARRAY, all cascades
    std::array<VkImageView, kShadowCascades> shadowLayerViews{};
    VkSampler shadowSampler = VK_NULL_HANDLE; // comparison sampler (PCF)
    // This frame's cascades, fitted in drawFrame and read by record().
    std::array<Cascade, kShadowCascades> cascades{};
    glm::mat4 lightRot{1.0f};
    // Light-space AABB of the camera frustum out to the shadow distance:
    // every receiver that can show a shadow lies inside it (caster culling).
    struct {
        glm::vec3 lo{0.0f};
        glm::vec3 hi{0.0f};
    } shadowReceivers;

    // HDR scene target (sceneExtent, RGBA16F): the mesh pass renders here; the
    // composite pass tone-maps it into the swapchain image. ONE image shared by
    // all frames in flight, same reasoning as the depth buffer.
    VkImage hdrImage = VK_NULL_HANDLE;
    VkDeviceMemory hdrMemory = VK_NULL_HANDLE;
    VkImageView hdrView = VK_NULL_HANDLE;

    // The composite's target while FXAA is on: it is as large as the scene, and
    // the FXAA pass draws it into the swapchain image.
    vkutil::Image ldr;
    struct Shot { // Renderer::requestSnapshot
        static constexpr VkExtent2D kSize{640, 360};
        enum class State { None, Asked, Copied } state = State::None;
        vkutil::Image image;
        GpuBuffer buffer;
        uint32_t frame = 0; // the slot whose fence says that the copy is done
        std::optional<Renderer::Snapshot> ready;
    } shot;

    // Bloom chain: one RGBA16F image whose mip 0 is half the size of its source.
    // Each mip has its own view (render target AND sample source) and its
    // own descriptor set (as a source).
    VkImage bloomImage = VK_NULL_HANDLE;
    VkDeviceMemory bloomMemory = VK_NULL_HANDLE;
    std::vector<VkImageView> bloomViews;
    std::vector<VkExtent2D> bloomExtents;
    std::vector<VkDescriptorSet> bloomSets; // [i] samples bloom mip i

    // Post chain plumbing. Sets here reference swapchain-sized targets shared
    // by all frames in flight, so they are (re)written only under waitIdle.
    VkSampler postSampler = VK_NULL_HANDLE;               // linear, clamp-to-edge
    VkDescriptorSetLayout postSetLayout = VK_NULL_HANDLE; // 2 combined image samplers
    VkDescriptorPool postPool = VK_NULL_HANDLE;
    // The lit picture alone (bloom's source), and with bloom mip 0 (composite's):
    // the HDR scene, or with temporal anti-aliasing its result 0 or 1.
    std::array<VkDescriptorSet, 2> sceneSets{};
    std::array<VkDescriptorSet, 2> compositeSets{};
    VkDescriptorSet ldrSet = VK_NULL_HANDLE;
    VkPipelineLayout postLayout = VK_NULL_HANDLE;
    VkPipeline bloomDownPipeline = VK_NULL_HANDLE;
    VkPipeline bloomUpPipeline = VK_NULL_HANDLE;      // additive blend
    VkPipeline compositePipeline = VK_NULL_HANDLE;    // -> swapchain format
    VkPipeline compositeLdrPipeline = VK_NULL_HANDLE; // -> ldr
    VkPipeline fxaaPipeline = VK_NULL_HANDLE;         // ldr -> swapchain format
    VkPipeline hdrScalePipeline = VK_NULL_HANDLE;     // on an HDR surface only
    DisplayHdr screen;                                // at start
    bool wantHdr = false;

    VkPipelineLayout pipelineLayout = VK_NULL_HANDLE;
    // One pass's mesh pipelines, by variant(): skinned (ADR-030: + SkinVertex
    // stream) and cutout (discards by alpha, ADR-038). Kept apart so opaque
    // surfaces never carry a discard, which would cost them the early depth test.
    using MeshPipelines = std::array<VkPipeline, 4>;
    static constexpr size_t variant(bool skinned, bool cutout) {
        return (skinned ? 1u : 0u) + (cutout ? 2u : 0u);
    }
    MeshPipelines scenePipelines{};
    MeshPipelines prepassPipelines{};            // depth-only, the camera's
    MeshPipelines shadowPipelines{};             // depth-only, light's POV
    MeshPipelines lampPipelines{};               // the same for the point lights
    std::array<VkPipeline, 2> motionPipelines{}; // [1] skinned; for temporal anti-aliasing
    std::array<VkPipeline, 2> blendPipelines{};  // [1] skinned; see-through surfaces
    VkPipeline skyPipeline = VK_NULL_HANDLE;     // ADR-030: fullscreen, behind all
    VkCommandPool commandPool = VK_NULL_HANDLE;

    // Per frame-in-flight: recording + acquire sync.
    std::array<VkCommandBuffer, kFramesInFlight> commandBuffers{};
    std::array<VkSemaphore, kFramesInFlight> imageAvailable{};
    std::array<VkFence, kFramesInFlight> inFlight{};
    // Per swapchain IMAGE (not per frame): present waits on the semaphore
    // tied to the image being presented — sidesteps semaphore-reuse hazards.
    std::vector<VkSemaphore> renderFinished;

    uint32_t frameIndex = 0;
    bool needRecreate = false;
    bool vsync = true; // ADR-036: false asks for MAILBOX (see setVsync)

    // ADR-036/038: GPU timing (kQueriesPerFrame timestamps per frame slot; none
    // when the graphics queue has no timestamp bits) and the overlay's counters.
    VkQueryPool timestampPool = VK_NULL_HANDLE;
    float timestampPeriodNs = 0.0f;
    uint64_t timestampMask = 0;
    std::array<bool, kFramesInFlight> timestampsPending{};
    // Which zones each slot's last recording wrote: only those are read back
    // (one unwritten query would fail the whole read).
    std::array<uint32_t, kFramesInFlight> zonesWritten{};
    Renderer::FrameStats stats;
    // Camera frustum planes (xyz inward normal, w offset; world space),
    // fitted in drawFrame, read by record()'s scene-pass culling.
    std::array<glm::vec4, 6> frustum{};
    // Per-frame scratch, kept to reuse capacity (no per-frame allocation).
    struct ItemSphere {
        float x, y, z, r; // world bounding sphere; r < 0 = never culled
    };
    struct Caster {
        uint32_t item; // index into the frame's items (= its GPU instance)
        uint32_t mesh;
        uint32_t material; // cutouts only; 0 for the rest, whose depth it cannot change
        bool cutout;
        bool skinned;
        bool cullable;
        float x, y, z; // light-view space centre
        float radius;
    };
    std::vector<ItemSphere> itemSpheres;
    std::vector<Caster> casters;
    std::vector<Caster> skinnedCasters;
    std::vector<LampShadows::Caster> lampCasters;
    std::vector<uint64_t> drawKeys;
    std::vector<uint64_t> movers;                  // those of drawKeys that moved by themselves
    std::vector<std::pair<float, uint32_t>> panes; // see-through items: distance, index
    // The camera of the last frame drawn, for temporal anti-aliasing. Doubles:
    // the Surface is 400 m from the origin, and a pixel is a fraction of a
    // millimetre close by.
    struct {
        bool valid = false;
        glm::dmat4 projection{1.0}; // without jitter
        glm::dmat4 rotation{1.0};   // world axes -> view axes
        glm::mat4 viewProj{1.0f};
        glm::vec3 position{0.0f};
        glm::vec3 forward{0.0f};
    } last;
    uint32_t jitterStep = 0;
    // The framebuffer size the swapchain was built for. A change (fullscreen
    // toggle, resize) rebuilds it even on drivers that never report
    // OUT_OF_DATE/SUBOPTIMAL for it (ADR-035).
    VkExtent2D swapchainFor{0, 0};
    bool textureCapWarned = false;
    bool materialCapWarned = false;
    bool instanceCapWarned = false;
    uint64_t poses = 0;                       // counts animated casters, so that no two look alike
    internal::UiRenderHook* uiHook = nullptr; // borrowed; EditorUi outlives its use

    // Per-room lighting (week 5): app-settable key light. Defaults match the
    // long-standing warm facility key so scenes that never call setLighting()
    // look exactly as before. Direction is surface -> light.
    glm::vec3 lightDir = glm::normalize(glm::vec3(0.5f, 0.8f, 0.35f));
    glm::vec3 lightColor{3.0f, 2.9f, 2.7f}; // rgb * HDR intensity

    // Local lights / fog / post settings: app-settable, persist until changed.
    std::array<PointLight, Renderer::kMaxPointLights> pointLights{};
    uint32_t pointLightCount = 0;
    std::array<Renderer::ShadeBox, Renderer::kMaxShadeBoxes> shadeBoxes{};
    size_t shadeBoxCount = 0;
    glm::vec3 fogColor{0.0f};
    float fogDensity = 0.0f; // per meter; 0 = off
    float exposure = 1.0f;
    float glitch = 0.0f; // composite.frag: a dying eye, 0..1
    glm::vec4 startingEye{0.0f}; // composite.frag (setEye)
    glm::vec3 mist{0.0f}; // density, base height, thinning (setMist)
    float clock = 0.0f; // seconds, for the wind (frame.lampShadows.y)
    glm::vec4 walker{0.0f}; // setWalker
    float displayPower = 1.0f; // setBrightness
    float paperWhite = 200.0f; // nits, on an HDR screen: setHdrWhite
    float bloomIntensity = 0.6f;
    Sky sky; // ADR-030; defaults = the indoor facility sky
    // Ambient override (ADR-033): weight 0 = the key-derived default.
    glm::vec3 ambientSky{0.0f};
    glm::vec3 ambientGround{0.0f};
    float ambientWeight = 0.0f;

    Impl(Window& win, VulkanContext& ctx) : window(win), context(ctx) {}

    void createDepthResources();
    void destroyDepthResources();
    void createShadowImage();
    void destroyShadowImage();
    void createShadowSampler();
    void createMaterialSampler();
    void writeShadowDescriptors() const;
    void clampSettings();
    void loadPipelineCache();
    void savePipelineCache() const;
    void createDescriptors();
    void createPipelineLayout();
    enum class MeshPass : uint8_t { Depth, Shaded, Blended, Motion };
    [[nodiscard]] VkPipeline makeScenePipeline(MeshPass pass, bool skinned, bool cutout) const;
    // lamp: into the point lights' image, else into a cascade.
    [[nodiscard]] VkPipeline makeShadowPipeline(bool lamp, bool skinned, bool cutout) const;
    [[nodiscard]] VkPipeline makeSkyPipeline() const;
    void createPostResources();
    void destroyPostResources();
    void createPostTargets();
    void destroyPostTargets();
    [[nodiscard]] bool aoOn() const { return ao != nullptr && settings.aoSlices > 0; }
    void createAoTargets();
    void writeAoDescriptors() const;
    [[nodiscard]] bool taaOn() const { return settings.antiAliasing == AntiAliasing::Taa; }
    [[nodiscard]] bool fxaaOn() const { return settings.antiAliasing == AntiAliasing::Fxaa; }
    // What the scene is drawn at: the window's size times the render scale.
    [[nodiscard]] VkExtent2D sceneExtent() const {
        const auto side = [&](uint32_t whole) {
            const float scaled = static_cast<float>(whole) * settings.renderScale;
            return std::max(static_cast<uint32_t>(std::lround(scaled)), 1u);
        };
        return {side(swapchain->extent().width), side(swapchain->extent().height)};
    }
    // What bloom and composite read: temporal anti-aliasing works at window size.
    [[nodiscard]] VkExtent2D litExtent() const {
        return taaOn() ? swapchain->extent() : sceneExtent();
    }
    [[nodiscard]] VkPipeline makePostPipeline(const uint32_t* fragWords, size_t fragBytes,
                                              VkFormat colorFormat, PostBlend mix) const;
    void createFrameObjects();
    void createImageSemaphores();
    [[nodiscard]] bool recreateSwapchain();
    void writeTextureSlots(uint32_t first, uint32_t count) const;
    [[nodiscard]] bool tableFull();
    uint32_t addTextureEntry(std::unique_ptr<VulkanTexture> texture);
    void finishTextures();
    void writeMaterial(uint32_t index, const GpuMaterial& material, bool doubleSided);
    void buildMeshEntry(std::span<const Vertex> vertices, std::span<const uint32_t> indices,
                        std::span<const SkinVertex> skin, MeshEntry& out) const;
    void recordBloom(VkCommandBuffer cmd, VkDescriptorSet sceneSet) const;
    class ZoneScope; // per-pass GPU timer (ADR-038)
    [[nodiscard]] uint32_t strongestLights(uint32_t lit, glm::vec3 point, int most) const;
    void record(VkCommandBuffer cmd, uint32_t imageIndex, uint32_t frame,
                std::span<const DrawItem> items, const AmbientOcclusion::View& view,
                const TemporalAa::View& taaView);
};

void Renderer::Impl::createDepthResources() {
    const VkDevice dev = device->device();
    depthFormat = findDepthFormat(device->physical());
    allocateImage(*device, sceneExtent().width, sceneExtent().height, depthFormat,
                  VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT | VK_IMAGE_USAGE_SAMPLED_BIT,
                  depthImage, depthMemory);

    VkImageAspectFlags aspect = VK_IMAGE_ASPECT_DEPTH_BIT;
    if (formatHasStencil(depthFormat)) {
        aspect |= VK_IMAGE_ASPECT_STENCIL_BIT;
    }
    VkImageViewCreateInfo viewInfo{};
    viewInfo.sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO;
    viewInfo.image = depthImage;
    viewInfo.viewType = VK_IMAGE_VIEW_TYPE_2D;
    viewInfo.format = depthFormat;
    viewInfo.subresourceRange = {aspect, 0, 1, 0, 1};
    if (vkCreateImageView(dev, &viewInfo, nullptr, &depthView) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateImageView (depth) failed");
    }
    viewInfo.subresourceRange.aspectMask = VK_IMAGE_ASPECT_DEPTH_BIT;
    if (vkCreateImageView(dev, &viewInfo, nullptr, &depthSampleView) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateImageView (depth, sampled) failed");
    }
}

void Renderer::Impl::createShadowImage() {
    const VkDevice dev = device->device();
    // D32 unconditionally: findDepthFormat proved depth support exists, and
    // every desktop GPU we admit (1.3+) samples D32.
    allocateImage(*device, settings.shadowMapSize, settings.shadowMapSize, VK_FORMAT_D32_SFLOAT,
                  VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT | VK_IMAGE_USAGE_SAMPLED_BIT,
                  shadowImage, shadowMemory, 1, kShadowCascades);

    VkImageViewCreateInfo viewInfo{};
    viewInfo.sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO;
    viewInfo.image = shadowImage;
    viewInfo.viewType = VK_IMAGE_VIEW_TYPE_2D_ARRAY;
    viewInfo.format = VK_FORMAT_D32_SFLOAT;
    viewInfo.subresourceRange = {VK_IMAGE_ASPECT_DEPTH_BIT, 0, 1, 0, kShadowCascades};
    if (vkCreateImageView(dev, &viewInfo, nullptr, &shadowView) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateImageView (shadow) failed");
    }
    // One single-layer view per cascade: what each cascade's pass renders to.
    viewInfo.viewType = VK_IMAGE_VIEW_TYPE_2D;
    for (uint32_t c = 0; c < kShadowCascades; ++c) {
        viewInfo.subresourceRange = {VK_IMAGE_ASPECT_DEPTH_BIT, 0, 1, c, 1};
        if (vkCreateImageView(dev, &viewInfo, nullptr, &shadowLayerViews[c]) != VK_SUCCESS) {
            throw std::runtime_error("vkCreateImageView (shadow cascade) failed");
        }
    }
}

void Renderer::Impl::destroyShadowImage() {
    const VkDevice dev = device->device();
    vkDestroyImageView(dev, shadowView, nullptr);
    for (const VkImageView view : shadowLayerViews) {
        vkDestroyImageView(dev, view, nullptr);
    }
    vkDestroyImage(dev, shadowImage, nullptr);
    vkFreeMemory(dev, shadowMemory, nullptr);
}

// Points set 0 binding 1 of every frame at the live shadow map, and binding 7 at the
// point lights' (at a cascade while they have none: it is not read then, but
// must be there).
void Renderer::Impl::writeShadowDescriptors() const {
    const VkImageView lampView = lamps->capacity() > 0 ? lamps->view() : shadowLayerViews[0];
    for (const auto& [binding, view] : {std::pair{1u, shadowView}, std::pair{7u, lampView}}) {
        const VkDescriptorImageInfo info{shadowSampler, view,
                                         VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL};
        for (const VkDescriptorSet set : frameSets) {
            VkWriteDescriptorSet write{};
            write.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
            write.dstSet = set;
            write.dstBinding = binding;
            write.descriptorCount = 1;
            write.descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
            write.pImageInfo = &info;
            vkUpdateDescriptorSets(device->device(), 1, &write, 0, nullptr);
        }
    }
}

// Points set 0 binding 6 of every frame at the ambient occlusion, or at plain
// white while there is none. Callers make sure the GPU is idle.
void Renderer::Impl::writeAoDescriptors() const {
    const VkImageView view =
        aoOn() ? ao->result() : textures[Renderer::whiteTexture().value].texture->view();
    const VkDescriptorImageInfo info{postSampler, view, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL};
    for (const VkDescriptorSet set : frameSets) {
        VkWriteDescriptorSet write{};
        write.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
        write.dstSet = set;
        write.dstBinding = 6;
        write.descriptorCount = 1;
        write.descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
        write.pImageInfo = &info;
        vkUpdateDescriptorSets(device->device(), 1, &write, 0, nullptr);
    }
}

// Screen-sized, like the depth buffer it reads: made again with it. Leaves the
// images out while ambient occlusion is off. Callers make sure the GPU is idle.
void Renderer::Impl::createAoTargets() {
    if (ao != nullptr) {
        ao->destroyTargets();
    }
    if (aoOn()) {
        ao->createTargets(sceneExtent(), depthSampleView, settings.aoHalfSize);
    }
    writeAoDescriptors();
}

// The one sampler every material texture is read through: trilinear, repeat,
// anisotropic where the settings and the device allow.
void Renderer::Impl::createMaterialSampler() {
    VkSamplerCreateInfo samplerInfo{};
    samplerInfo.sType = VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO;
    samplerInfo.magFilter = VK_FILTER_LINEAR;
    samplerInfo.minFilter = VK_FILTER_LINEAR;
    samplerInfo.mipmapMode = VK_SAMPLER_MIPMAP_MODE_LINEAR; // trilinear
    samplerInfo.addressModeU = VK_SAMPLER_ADDRESS_MODE_REPEAT;
    samplerInfo.addressModeV = VK_SAMPLER_ADDRESS_MODE_REPEAT;
    samplerInfo.addressModeW = VK_SAMPLER_ADDRESS_MODE_REPEAT;
    samplerInfo.maxLod = VK_LOD_CLAMP_NONE;
    samplerInfo.anisotropyEnable = settings.anisotropy > 1.0f ? VK_TRUE : VK_FALSE;
    samplerInfo.maxAnisotropy = settings.anisotropy;
    // A scene smaller than the window would pick mips for its own size. Temporal
    // anti-aliasing puts the window's detail back together, so it reads finer ones.
    if (taaOn() && settings.renderScale < 1.0f) {
        samplerInfo.mipLodBias = std::log2(settings.renderScale);
    }
    if (vkCreateSampler(device->device(), &samplerInfo, nullptr, &materialSampler) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateSampler (material) failed");
    }
}

void Renderer::Impl::createShadowSampler() {
    const VkDevice dev = device->device();

    // Comparison sampler: LINEAR + compare = hardware 2x2 PCF per tap.
    // CLAMP_TO_BORDER with a WHITE border reads "beyond the map = lit".
    VkSamplerCreateInfo samplerInfo{};
    samplerInfo.sType = VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO;
    samplerInfo.magFilter = VK_FILTER_LINEAR;
    samplerInfo.minFilter = VK_FILTER_LINEAR;
    samplerInfo.mipmapMode = VK_SAMPLER_MIPMAP_MODE_NEAREST;
    samplerInfo.addressModeU = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_BORDER;
    samplerInfo.addressModeV = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_BORDER;
    samplerInfo.addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_BORDER;
    samplerInfo.borderColor = VK_BORDER_COLOR_FLOAT_OPAQUE_WHITE;
    samplerInfo.compareEnable = VK_TRUE;
    samplerInfo.compareOp = VK_COMPARE_OP_LESS_OR_EQUAL; // lit if ref <= stored
    if (vkCreateSampler(dev, &samplerInfo, nullptr, &shadowSampler) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateSampler (shadow) failed");
    }
}

void Renderer::Impl::destroyDepthResources() {
    const VkDevice dev = device->device();
    vkDestroyImageView(dev, depthView, nullptr);
    vkDestroyImageView(dev, depthSampleView, nullptr);
    vkDestroyImage(dev, depthImage, nullptr);
    vkFreeMemory(dev, depthMemory, nullptr);
    depthView = VK_NULL_HANDLE;
    depthSampleView = VK_NULL_HANDLE;
    depthImage = VK_NULL_HANDLE;
    depthMemory = VK_NULL_HANDLE;
}

void Renderer::Impl::createDescriptors() {
    const VkDevice dev = device->device();

    // SET 0 (per-frame): 0 UBO, 1 shadow map, 2 joint palette (skinned vertex
    // stages, ADR-030), 3 instances, 4 materials, 5 draw refs, 6 ambient
    // occlusion, 7 the point lights' shadows (ADR-038).
    constexpr VkShaderStageFlags kVertex = VK_SHADER_STAGE_VERTEX_BIT;
    constexpr VkShaderStageFlags kFragment = VK_SHADER_STAGE_FRAGMENT_BIT;
    constexpr VkShaderStageFlags kBoth = kVertex | kFragment;
    const std::array<VkDescriptorSetLayoutBinding, 8> frameBindings{{
        {0, VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, 1, kBoth, nullptr},
        {1, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1, kFragment, nullptr},
        {2, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, kVertex, nullptr},
        {3, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, kBoth, nullptr},
        {4, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, kBoth, nullptr},
        {5, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, kVertex, nullptr},
        {6, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1, kFragment, nullptr},
        {7, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1, kFragment, nullptr},
    }};
    VkDescriptorSetLayoutCreateInfo frameLayoutInfo{};
    frameLayoutInfo.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO;
    frameLayoutInfo.bindingCount = static_cast<uint32_t>(frameBindings.size());
    frameLayoutInfo.pBindings = frameBindings.data();
    if (vkCreateDescriptorSetLayout(dev, &frameLayoutInfo, nullptr, &frameSetLayout) !=
        VK_SUCCESS) {
        throw std::runtime_error("vkCreateDescriptorSetLayout (frame) failed");
    }

    // SET 1: every texture. The array has a fixed size and every slot always
    // holds a valid image (writeTextureSlots), so no descriptor-indexing
    // feature is needed.
    VkDescriptorSetLayoutBinding textureBinding{};
    textureBinding.binding = 0;
    textureBinding.descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
    textureBinding.descriptorCount = kMaxTextures;
    textureBinding.stageFlags = VK_SHADER_STAGE_FRAGMENT_BIT;
    VkDescriptorSetLayoutCreateInfo textureLayoutInfo{};
    textureLayoutInfo.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO;
    textureLayoutInfo.bindingCount = 1;
    textureLayoutInfo.pBindings = &textureBinding;
    if (vkCreateDescriptorSetLayout(dev, &textureLayoutInfo, nullptr, &textureSetLayout) !=
        VK_SUCCESS) {
        throw std::runtime_error("vkCreateDescriptorSetLayout (textures) failed");
    }

    VkDescriptorPoolSize poolSizes[3]{};
    poolSizes[0] = {VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, kFramesInFlight};
    poolSizes[1] = {VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,
                    3 * kFramesInFlight + kMaxTextures}; // shadow maps + AO, and the array
    poolSizes[2] = {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 4 * kFramesInFlight};
    VkDescriptorPoolCreateInfo poolInfo{};
    poolInfo.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO;
    poolInfo.maxSets = kFramesInFlight + 1;
    poolInfo.poolSizeCount = 3;
    poolInfo.pPoolSizes = poolSizes;
    if (vkCreateDescriptorPool(dev, &poolInfo, nullptr, &descriptorPool) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateDescriptorPool failed");
    }

    std::array<VkDescriptorSetLayout, kFramesInFlight> layouts{};
    layouts.fill(frameSetLayout);
    VkDescriptorSetAllocateInfo allocInfo{};
    allocInfo.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO;
    allocInfo.descriptorPool = descriptorPool;
    allocInfo.descriptorSetCount = kFramesInFlight;
    allocInfo.pSetLayouts = layouts.data();
    if (vkAllocateDescriptorSets(dev, &allocInfo, frameSets.data()) != VK_SUCCESS) {
        throw std::runtime_error("vkAllocateDescriptorSets failed");
    }
    allocInfo.descriptorSetCount = 1;
    allocInfo.pSetLayouts = &textureSetLayout;
    if (vkAllocateDescriptorSets(dev, &allocInfo, &textureSet) != VK_SUCCESS) {
        throw std::runtime_error("vkAllocateDescriptorSets (textures) failed");
    }

    // Mapped storage buffers prefer memory the GPU reads fast and the CPU can
    // still write (resizable BAR or an integrated GPU's own heap).
    const auto mappedStorage = [&](VkDeviceSize bytes) {
        return GpuBuffer(*device, bytes, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,
                         VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT,
                         VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
    };
    materialBuffer = mappedStorage(sizeof(GpuMaterial) * kMaxMaterials);

    // One persistently-mapped copy per frame in flight, so the CPU never
    // writes a buffer the GPU is still reading (the fence guards the slot).
    for (uint32_t i = 0; i < kFramesInFlight; ++i) {
        frameUbos[i] =
            GpuBuffer(*device, sizeof(FrameUbo), VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT,
                      VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
        jointBuffers[i] =
            GpuBuffer(*device, 2 * sizeof(glm::mat4) * Renderer::kMaxJoints,
                      VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,
                      VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
        instanceBuffers[i] = mappedStorage(sizeof(GpuInstance) * kMaxInstances);
        drawRefBuffers[i] = mappedStorage(sizeof(uint32_t) * kMaxDrawRefs);

        const std::array<std::pair<uint32_t, const GpuBuffer*>, 5> buffers{{
            {0u, &frameUbos[i]},
            {2u, &jointBuffers[i]},
            {3u, &instanceBuffers[i]},
            {4u, &materialBuffer},
            {5u, &drawRefBuffers[i]},
        }};
        std::array<VkDescriptorBufferInfo, 5> infos{};
        std::array<VkWriteDescriptorSet, 5> writes{};
        for (size_t b = 0; b < buffers.size(); ++b) {
            const auto& [binding, buffer] = buffers[b];
            infos[b] = {buffer->handle(), 0, VK_WHOLE_SIZE};
            writes[b].sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
            writes[b].dstSet = frameSets[i];
            writes[b].dstBinding = binding;
            writes[b].descriptorCount = 1;
            writes[b].descriptorType = binding == 0 ? VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER
                                                    : VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
            writes[b].pBufferInfo = &infos[b];
        }
        vkUpdateDescriptorSets(dev, static_cast<uint32_t>(writes.size()), writes.data(), 0,
                               nullptr);
    }
    writeShadowDescriptors();
}

// Points slots [first, first + count) of the texture array at their textures.
// Slots with no texture yet show texture 0, so every slot is always valid.
// Callers make sure the GPU is idle (the set is bound by every frame).
void Renderer::Impl::writeTextureSlots(uint32_t first, uint32_t count) const {
    std::vector<VkDescriptorImageInfo> infos(count);
    for (uint32_t i = 0; i < count; ++i) {
        const size_t slot = first + i;
        const bool ready = slot < textures.size() && textures[slot].texture != nullptr;
        const TextureEntry& entry = textures[ready ? slot : 0];
        infos[i] = {materialSampler, entry.texture->view(),
                    VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL};
    }
    VkWriteDescriptorSet write{};
    write.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
    write.dstSet = textureSet;
    write.dstBinding = 0;
    write.dstArrayElement = first;
    write.descriptorCount = count;
    write.descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
    write.pImageInfo = infos.data();
    vkUpdateDescriptorSets(device->device(), 1, &write, 0, nullptr);
}

// Writes material `index`, appending when it is materialCount. Callers check
// the capacity (addMaterial leaves room for one implicit material per texture).
void Renderer::Impl::writeMaterial(uint32_t index, const GpuMaterial& material, bool doubleSided) {
    materialBuffer.writeBytes(&material, sizeof(material), sizeof(material) * index);
    const glm::vec4& e = material.emissive;
    materialTraits.resize(std::max<size_t>(materialTraits.size(), index + 1u));
    materialTraits[index] = {.glows = e.r > 1.0f || e.g > 1.0f || e.b > 1.0f,
                             .cutout = material.baseColor.a > 0.0f,
                             .blended = e.a < 1.0f,
                             .below = e.a < 1.0f && material.params.w > 4.5f,
                             .doubleSided = doubleSided};
    materialCount = std::max(materialCount, index + 1u);
}

// Shared by the scene, shadow and sky pipelines, so the descriptor sets bind
// once for all of them. Per-draw data is in set 0 (ADR-038); the one push
// constant is the shadow pass's cascade matrix.
void Renderer::Impl::createPipelineLayout() {
    VkPushConstantRange pushRange{};
    pushRange.stageFlags = VK_SHADER_STAGE_VERTEX_BIT;
    pushRange.offset = 0;
    pushRange.size = sizeof(ShadowPush);
    const VkDescriptorSetLayout setLayouts[] = {frameSetLayout, textureSetLayout};
    VkPipelineLayoutCreateInfo layoutInfo{};
    layoutInfo.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO;
    layoutInfo.setLayoutCount = 2;
    layoutInfo.pSetLayouts = setLayouts;
    layoutInfo.pushConstantRangeCount = 1;
    layoutInfo.pPushConstantRanges = &pushRange;
    if (vkCreatePipelineLayout(device->device(), &layoutInfo, nullptr, &pipelineLayout) !=
        VK_SUCCESS) {
        throw std::runtime_error("vkCreatePipelineLayout failed");
    }
}

namespace {

// Vertex input for the mesh pipelines: binding 0 = forge::Vertex; skinned
// adds binding 1 = forge::SkinVertex (joints u16x4 at location 3, weights
// at location 4). `positionOnly` = the opaque shadow variant (location 0 only).
struct VertexInputDesc {
    std::array<VkVertexInputBindingDescription, 2> bindings{};
    std::array<VkVertexInputAttributeDescription, 6> attributes{};
    VkPipelineVertexInputStateCreateInfo info{};

    VertexInputDesc(bool skinned, bool positionOnly) {
        bindings[0] = {0, sizeof(Vertex), VK_VERTEX_INPUT_RATE_VERTEX};
        bindings[1] = {1, sizeof(SkinVertex), VK_VERTEX_INPUT_RATE_VERTEX};
        uint32_t count = 0;
        attributes[count++] = {0, 0, VK_FORMAT_R32G32B32_SFLOAT, offsetof(Vertex, position)};
        if (!positionOnly) {
            attributes[count++] = {1, 0, VK_FORMAT_R32G32B32_SFLOAT, offsetof(Vertex, normal)};
            attributes[count++] = {2, 0, VK_FORMAT_R32G32_SFLOAT, offsetof(Vertex, uv)};
            attributes[count++] = {5, 0, VK_FORMAT_R32G32B32A32_SFLOAT, offsetof(Vertex, tangent)};
        }
        if (skinned) {
            attributes[count++] = {3, 1, VK_FORMAT_R16G16B16A16_UINT, offsetof(SkinVertex, joints)};
            attributes[count++] = {4, 1, VK_FORMAT_R32G32B32A32_SFLOAT,
                                   offsetof(SkinVertex, weights)};
        }
        info.sType = VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO;
        info.vertexBindingDescriptionCount = skinned ? 2u : 1u;
        info.pVertexBindingDescriptions = bindings.data();
        info.vertexAttributeDescriptionCount = count;
        info.pVertexAttributeDescriptions = attributes.data();
    }
    VertexInputDesc(const VertexInputDesc&) = delete; // info points into *this
    VertexInputDesc& operator=(const VertexInputDesc&) = delete;
};

} // namespace

// Depth: the prepass, whose depth the ambient occlusion reads and the scene
// pass then only compares with. The SAME vertex shader as Shaded, so both land
// on the same depth to the last bit (gl_Position is invariant), and no fragment
// shader unless there are holes to leave out.
// Blended: see-through surfaces, laid over the finished scene.
// Motion: once more over the finished depth, for how far each point moved. Its
// vertex shaders work the position out in the same steps.
VkPipeline Renderer::Impl::makeScenePipeline(MeshPass pass, bool skinned, bool cutout) const {
    const bool depthOnly = pass == MeshPass::Depth;
    const bool motion = pass == MeshPass::Motion;
    const VkDevice dev = device->device();
    const auto module = [&](const auto& words) {
        return makeShaderModule(dev, words, sizeof(words));
    };
    const VkShaderModule vert =
        motion ? (skinned ? module(shaders::kMotionSkinnedVert) : module(shaders::kMotionVert))
               : (skinned ? module(shaders::kMeshSkinnedVert) : module(shaders::kMeshVert));
    const VkShaderModule frag = depthOnly ? module(shaders::kCutoutFrag)
                                : motion  ? module(shaders::kMotionFrag)
                                          : module(shaders::kMeshFrag);
    const bool blended = pass == MeshPass::Blended;
    // mesh.frag's kAlphaTest and kBlend.
    const std::array<VkBool32, 2> constants{cutout ? VK_TRUE : VK_FALSE,
                                            blended ? VK_TRUE : VK_FALSE};
    constexpr std::array<VkSpecializationMapEntry, 2> kConstantEntries{
        {{0, 0, sizeof(VkBool32)}, {1, sizeof(VkBool32), sizeof(VkBool32)}}};
    const VkSpecializationInfo fragConstants{2, kConstantEntries.data(), sizeof(constants),
                                             constants.data()};

    VkPipelineShaderStageCreateInfo stages[2]{};
    stages[0].sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    stages[0].stage = VK_SHADER_STAGE_VERTEX_BIT;
    stages[0].module = vert;
    stages[0].pName = "main";
    stages[1].sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    stages[1].stage = VK_SHADER_STAGE_FRAGMENT_BIT;
    stages[1].module = frag;
    stages[1].pName = "main";
    stages[1].pSpecializationInfo = pass == MeshPass::Shaded || blended ? &fragConstants : nullptr;

    // Vertex layout: interleaved position, normal, uv, tangent (forge::Vertex),
    // plus the SkinVertex stream for the skinned variant.
    const VertexInputDesc vertexInput(skinned, motion);

    VkPipelineInputAssemblyStateCreateInfo inputAssembly{};
    inputAssembly.sType = VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO;
    inputAssembly.topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;

    // Viewport/scissor are DYNAMIC: resizing never rebuilds the pipeline. So
    // is culling (a double-sided material needs no pipeline of its own), and
    // whether a draw writes its depth or compares with the prepass's.
    VkPipelineViewportStateCreateInfo viewportState{};
    viewportState.sType = VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO;
    viewportState.viewportCount = 1;
    viewportState.scissorCount = 1;
    constexpr VkDynamicState dynamicStates[] = {
        VK_DYNAMIC_STATE_VIEWPORT, VK_DYNAMIC_STATE_SCISSOR, VK_DYNAMIC_STATE_CULL_MODE,
        VK_DYNAMIC_STATE_DEPTH_WRITE_ENABLE, VK_DYNAMIC_STATE_DEPTH_COMPARE_OP};
    VkPipelineDynamicStateCreateInfo dynamic{};
    dynamic.sType = VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO;
    dynamic.dynamicStateCount = 5;
    dynamic.pDynamicStates = dynamicStates;

    VkPipelineRasterizationStateCreateInfo raster{};
    raster.sType = VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO;
    raster.polygonMode = VK_POLYGON_MODE_FILL;
    // Empirically verified with normal-visualization (P3.1 debug session):
    // geometry authored CCW-outward + our projection Y-flip (ADR-012) nets
    // out to COUNTER_CLOCKWISE front faces on screen. Sign bookkeeping across
    // lookAt/Y-flip/viewport is exactly the kind of thing you verify with
    // pixels, not derivations — flip this and every mesh renders inside-out.
    raster.frontFace = VK_FRONT_FACE_COUNTER_CLOCKWISE;
    raster.lineWidth = 1.0f;

    VkPipelineMultisampleStateCreateInfo multisample{};
    multisample.sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO;
    multisample.rasterizationSamples = VK_SAMPLE_COUNT_1_BIT;

    VkPipelineDepthStencilStateCreateInfo depthStencil{};
    depthStencil.sType = VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO;
    depthStencil.depthTestEnable = VK_TRUE; // 0..1 range, near is smaller

    VkPipelineColorBlendAttachmentState blendAttachment{};
    blendAttachment.colorWriteMask = VK_COLOR_COMPONENT_R_BIT | VK_COLOR_COMPONENT_G_BIT |
                                     VK_COLOR_COMPONENT_B_BIT | VK_COLOR_COMPONENT_A_BIT;
    if (blended) { // the shader's colour is premultiplied; 1 - a of what is there stays
        blendAttachment.blendEnable = VK_TRUE;
        blendAttachment.srcColorBlendFactor = VK_BLEND_FACTOR_ONE;
        blendAttachment.dstColorBlendFactor = VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA;
        blendAttachment.colorBlendOp = VK_BLEND_OP_ADD;
        blendAttachment.srcAlphaBlendFactor = VK_BLEND_FACTOR_ZERO;
        blendAttachment.dstAlphaBlendFactor = VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA;
        blendAttachment.alphaBlendOp = VK_BLEND_OP_ADD;
    }
    VkPipelineColorBlendStateCreateInfo blend{};
    blend.sType = VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO;
    blend.attachmentCount = 1;
    blend.pAttachments = &blendAttachment;

    // Dynamic rendering (ADR-010): the pipeline declares attachment formats
    // directly — no VkRenderPass object anywhere in the engine.
    // The mesh pass targets the HDR scene buffer, never the swapchain.
    const VkFormat colorFormat = motion ? TemporalAa::kMotionFormat : kHdrFormat;
    VkPipelineRenderingCreateInfo rendering{};
    rendering.sType = VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO;
    rendering.colorAttachmentCount = depthOnly ? 0u : 1u;
    rendering.pColorAttachmentFormats = &colorFormat;
    rendering.depthAttachmentFormat = depthFormat;

    VkGraphicsPipelineCreateInfo pipelineInfo{};
    pipelineInfo.sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO;
    pipelineInfo.pNext = &rendering;
    pipelineInfo.stageCount = depthOnly && !cutout ? 1u : 2u;
    pipelineInfo.pStages = stages;
    pipelineInfo.pVertexInputState = &vertexInput.info;
    pipelineInfo.pInputAssemblyState = &inputAssembly;
    pipelineInfo.pViewportState = &viewportState;
    pipelineInfo.pRasterizationState = &raster;
    pipelineInfo.pMultisampleState = &multisample;
    pipelineInfo.pDepthStencilState = &depthStencil;
    pipelineInfo.pColorBlendState = depthOnly ? nullptr : &blend;
    pipelineInfo.pDynamicState = &dynamic;
    pipelineInfo.layout = pipelineLayout;

    VkPipeline result = VK_NULL_HANDLE;
    const VkResult created =
        vkCreateGraphicsPipelines(dev, pipelineCache, 1, &pipelineInfo, nullptr, &result);
    vkDestroyShaderModule(dev, vert, nullptr); // safe: pipeline keeps its own copy
    vkDestroyShaderModule(dev, frag, nullptr);
    if (created != VK_SUCCESS) {
        throw std::runtime_error("vkCreateGraphicsPipelines failed");
    }
    return result;
}

VkPipeline Renderer::Impl::makeShadowPipeline(bool lamp, bool skinned, bool cutout) const {
    const VkDevice dev = device->device();
    const auto module = [&](const auto& words) {
        return makeShaderModule(dev, words, sizeof(words));
    };
    const VkShaderModule vert =
        cutout ? (skinned ? module(shaders::kShadowCutoutSkinnedVert)
                          : module(shaders::kShadowCutoutVert))
               : (skinned ? module(shaders::kShadowSkinnedVert) : module(shaders::kShadowVert));
    const VkShaderModule frag = cutout ? module(shaders::kCutoutFrag) : VK_NULL_HANDLE;

    // Opaque: ONE stage, no fragment shader — the depth write is the whole
    // job. Cutouts need one to leave their holes out.
    VkPipelineShaderStageCreateInfo stages[2]{};
    stages[0].sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    stages[0].stage = VK_SHADER_STAGE_VERTEX_BIT;
    stages[0].module = vert;
    stages[0].pName = "main";
    stages[1].sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    stages[1].stage = VK_SHADER_STAGE_FRAGMENT_BIT;
    stages[1].module = frag;
    stages[1].pName = "main";

    // Same vertex buffers; the opaque shader consumes only position (+ skin).
    const VertexInputDesc vertexInput(skinned, !cutout);

    VkPipelineInputAssemblyStateCreateInfo inputAssembly{};
    inputAssembly.sType = VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO;
    inputAssembly.topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;

    VkPipelineViewportStateCreateInfo viewportState{};
    viewportState.sType = VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO;
    viewportState.viewportCount = 1;
    viewportState.scissorCount = 1;
    constexpr VkDynamicState dynamicStates[] = {VK_DYNAMIC_STATE_VIEWPORT,
                                                VK_DYNAMIC_STATE_SCISSOR};
    VkPipelineDynamicStateCreateInfo dynamic{};
    dynamic.sType = VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO;
    dynamic.dynamicStateCount = 2;
    dynamic.pDynamicStates = dynamicStates;

    VkPipelineRasterizationStateCreateInfo raster{};
    raster.sType = VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO;
    raster.polygonMode = VK_POLYGON_MODE_FILL;
    // No culling: thin receivers (the ground slab) leak light if we cull the
    // "wrong" side, and the depth bias below already handles acne.
    raster.cullMode = VK_CULL_MODE_NONE;
    raster.frontFace = VK_FRONT_FACE_COUNTER_CLOCKWISE;
    // Rasterizer-level depth bias: the canonical acne fix. Bias at RENDER
    // time beats shader-side epsilon because it slope-scales per triangle.
    raster.depthBiasEnable = VK_TRUE;
    raster.depthBiasConstantFactor = lamp ? 1.0f : 1.25f;
    raster.depthBiasSlopeFactor = lamp ? 1.25f : 1.75f; // (mesh.frag's lampLight does the rest)
    raster.lineWidth = 1.0f;

    VkPipelineMultisampleStateCreateInfo multisample{};
    multisample.sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO;
    multisample.rasterizationSamples = VK_SAMPLE_COUNT_1_BIT;

    VkPipelineDepthStencilStateCreateInfo depthStencil{};
    depthStencil.sType = VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO;
    depthStencil.depthTestEnable = VK_TRUE;
    depthStencil.depthWriteEnable = VK_TRUE;
    depthStencil.depthCompareOp = VK_COMPARE_OP_LESS;

    // Zero color attachments; same pipelineLayout so descriptor sets bind
    // identically across both passes.
    VkPipelineRenderingCreateInfo rendering{};
    rendering.sType = VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO;
    rendering.depthAttachmentFormat = lamp ? lamps->format() : VK_FORMAT_D32_SFLOAT;

    VkGraphicsPipelineCreateInfo pipelineInfo{};
    pipelineInfo.sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO;
    pipelineInfo.pNext = &rendering;
    pipelineInfo.stageCount = cutout ? 2u : 1u;
    pipelineInfo.pStages = stages;
    pipelineInfo.pVertexInputState = &vertexInput.info;
    pipelineInfo.pInputAssemblyState = &inputAssembly;
    pipelineInfo.pViewportState = &viewportState;
    pipelineInfo.pRasterizationState = &raster;
    pipelineInfo.pMultisampleState = &multisample;
    pipelineInfo.pDepthStencilState = &depthStencil;
    pipelineInfo.pDynamicState = &dynamic;
    pipelineInfo.layout = pipelineLayout;

    VkPipeline result = VK_NULL_HANDLE;
    const VkResult created =
        vkCreateGraphicsPipelines(dev, pipelineCache, 1, &pipelineInfo, nullptr, &result);
    vkDestroyShaderModule(dev, vert, nullptr);
    vkDestroyShaderModule(dev, frag, nullptr);
    if (created != VK_SUCCESS) {
        throw std::runtime_error("vkCreateGraphicsPipelines (shadow) failed");
    }
    return result;
}

// Sky (ADR-030): the fullscreen triangle into the HDR scene pass, before any
// mesh. No depth test or write — meshes simply draw over it — but the
// pipeline still declares the pass's depth format (dynamic rendering must
// match the attachments that are bound). Same layout as the mesh pipelines:
// set 0 = frame UBO, set 1 = the texture array (the panorama is one slot).
VkPipeline Renderer::Impl::makeSkyPipeline() const {
    const VkDevice dev = device->device();
    const VkShaderModule vert =
        makeShaderModule(dev, shaders::kFullscreenVert, sizeof(shaders::kFullscreenVert));
    const VkShaderModule frag = makeShaderModule(dev, shaders::kSkyFrag, sizeof(shaders::kSkyFrag));

    VkPipelineShaderStageCreateInfo stages[2]{};
    stages[0].sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    stages[0].stage = VK_SHADER_STAGE_VERTEX_BIT;
    stages[0].module = vert;
    stages[0].pName = "main";
    stages[1].sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    stages[1].stage = VK_SHADER_STAGE_FRAGMENT_BIT;
    stages[1].module = frag;
    stages[1].pName = "main";

    VkPipelineVertexInputStateCreateInfo vertexInput{}; // gl_VertexIndex only
    vertexInput.sType = VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO;
    VkPipelineInputAssemblyStateCreateInfo inputAssembly{};
    inputAssembly.sType = VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO;
    inputAssembly.topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;
    VkPipelineViewportStateCreateInfo viewportState{};
    viewportState.sType = VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO;
    viewportState.viewportCount = 1;
    viewportState.scissorCount = 1;
    constexpr VkDynamicState dynamicStates[] = {VK_DYNAMIC_STATE_VIEWPORT,
                                                VK_DYNAMIC_STATE_SCISSOR};
    VkPipelineDynamicStateCreateInfo dynamic{};
    dynamic.sType = VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO;
    dynamic.dynamicStateCount = 2;
    dynamic.pDynamicStates = dynamicStates;
    VkPipelineRasterizationStateCreateInfo raster{};
    raster.sType = VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO;
    raster.polygonMode = VK_POLYGON_MODE_FILL;
    raster.cullMode = VK_CULL_MODE_NONE;
    raster.frontFace = VK_FRONT_FACE_COUNTER_CLOCKWISE;
    raster.lineWidth = 1.0f;
    VkPipelineMultisampleStateCreateInfo multisample{};
    multisample.sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO;
    multisample.rasterizationSamples = VK_SAMPLE_COUNT_1_BIT;
    VkPipelineDepthStencilStateCreateInfo depthStencil{};
    depthStencil.sType = VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO;
    depthStencil.depthTestEnable = VK_FALSE;
    depthStencil.depthWriteEnable = VK_FALSE;
    VkPipelineColorBlendAttachmentState blendAttachment{};
    blendAttachment.colorWriteMask = VK_COLOR_COMPONENT_R_BIT | VK_COLOR_COMPONENT_G_BIT |
                                     VK_COLOR_COMPONENT_B_BIT | VK_COLOR_COMPONENT_A_BIT;
    VkPipelineColorBlendStateCreateInfo blend{};
    blend.sType = VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO;
    blend.attachmentCount = 1;
    blend.pAttachments = &blendAttachment;

    const VkFormat colorFormat = kHdrFormat;
    VkPipelineRenderingCreateInfo rendering{};
    rendering.sType = VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO;
    rendering.colorAttachmentCount = 1;
    rendering.pColorAttachmentFormats = &colorFormat;
    rendering.depthAttachmentFormat = depthFormat;

    VkGraphicsPipelineCreateInfo pipelineInfo{};
    pipelineInfo.sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO;
    pipelineInfo.pNext = &rendering;
    pipelineInfo.stageCount = 2;
    pipelineInfo.pStages = stages;
    pipelineInfo.pVertexInputState = &vertexInput;
    pipelineInfo.pInputAssemblyState = &inputAssembly;
    pipelineInfo.pViewportState = &viewportState;
    pipelineInfo.pRasterizationState = &raster;
    pipelineInfo.pMultisampleState = &multisample;
    pipelineInfo.pDepthStencilState = &depthStencil;
    pipelineInfo.pColorBlendState = &blend;
    pipelineInfo.pDynamicState = &dynamic;
    pipelineInfo.layout = pipelineLayout;

    VkPipeline result = VK_NULL_HANDLE;
    const VkResult created =
        vkCreateGraphicsPipelines(dev, pipelineCache, 1, &pipelineInfo, nullptr, &result);
    vkDestroyShaderModule(dev, vert, nullptr);
    vkDestroyShaderModule(dev, frag, nullptr);
    if (created != VK_SUCCESS) {
        throw std::runtime_error("vkCreateGraphicsPipelines (sky) failed");
    }
    return result;
}

// Post pipelines (bloom down/up, composite): a fullscreen triangle, no vertex
// input, no depth, one color attachment. `additive` = ONE/ONE blending (the
// bloom upsample accumulates onto the mip it renders into).
VkPipeline Renderer::Impl::makePostPipeline(const uint32_t* fragWords, size_t fragBytes,
                                            VkFormat colorFormat, PostBlend mix) const {
    const VkDevice dev = device->device();
    const VkShaderModule vert =
        makeShaderModule(dev, shaders::kFullscreenVert, sizeof(shaders::kFullscreenVert));
    const VkShaderModule frag = makeShaderModule(dev, fragWords, fragBytes);

    VkPipelineShaderStageCreateInfo stages[2]{};
    stages[0].sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    stages[0].stage = VK_SHADER_STAGE_VERTEX_BIT;
    stages[0].module = vert;
    stages[0].pName = "main";
    stages[1].sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    stages[1].stage = VK_SHADER_STAGE_FRAGMENT_BIT;
    stages[1].module = frag;
    stages[1].pName = "main";

    VkPipelineVertexInputStateCreateInfo vertexInput{}; // none: gl_VertexIndex only
    vertexInput.sType = VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO;

    VkPipelineInputAssemblyStateCreateInfo inputAssembly{};
    inputAssembly.sType = VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO;
    inputAssembly.topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;

    VkPipelineViewportStateCreateInfo viewportState{};
    viewportState.sType = VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO;
    viewportState.viewportCount = 1;
    viewportState.scissorCount = 1;
    constexpr VkDynamicState dynamicStates[] = {VK_DYNAMIC_STATE_VIEWPORT,
                                                VK_DYNAMIC_STATE_SCISSOR};
    VkPipelineDynamicStateCreateInfo dynamic{};
    dynamic.sType = VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO;
    dynamic.dynamicStateCount = 2;
    dynamic.pDynamicStates = dynamicStates;

    VkPipelineRasterizationStateCreateInfo raster{};
    raster.sType = VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO;
    raster.polygonMode = VK_POLYGON_MODE_FILL;
    raster.cullMode = VK_CULL_MODE_NONE;
    raster.frontFace = VK_FRONT_FACE_COUNTER_CLOCKWISE;
    raster.lineWidth = 1.0f;

    VkPipelineMultisampleStateCreateInfo multisample{};
    multisample.sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO;
    multisample.rasterizationSamples = VK_SAMPLE_COUNT_1_BIT;

    VkPipelineColorBlendAttachmentState blendAttachment{};
    blendAttachment.colorWriteMask = VK_COLOR_COMPONENT_R_BIT | VK_COLOR_COMPONENT_G_BIT |
                                     VK_COLOR_COMPONENT_B_BIT | VK_COLOR_COMPONENT_A_BIT;
    if (mix == PostBlend::Scale) {
        blendAttachment.blendEnable = VK_TRUE;
        blendAttachment.srcColorBlendFactor = VK_BLEND_FACTOR_DST_COLOR;
        blendAttachment.dstColorBlendFactor = VK_BLEND_FACTOR_ZERO;
        blendAttachment.colorBlendOp = VK_BLEND_OP_ADD;
        blendAttachment.srcAlphaBlendFactor = VK_BLEND_FACTOR_ONE;
        blendAttachment.dstAlphaBlendFactor = VK_BLEND_FACTOR_ZERO;
        blendAttachment.alphaBlendOp = VK_BLEND_OP_ADD;
    }
    if (mix == PostBlend::Add) {
        blendAttachment.blendEnable = VK_TRUE;
        blendAttachment.srcColorBlendFactor = VK_BLEND_FACTOR_ONE;
        blendAttachment.dstColorBlendFactor = VK_BLEND_FACTOR_ONE;
        blendAttachment.colorBlendOp = VK_BLEND_OP_ADD;
        blendAttachment.srcAlphaBlendFactor = VK_BLEND_FACTOR_ONE;
        blendAttachment.dstAlphaBlendFactor = VK_BLEND_FACTOR_ZERO;
        blendAttachment.alphaBlendOp = VK_BLEND_OP_ADD;
    }
    VkPipelineColorBlendStateCreateInfo blend{};
    blend.sType = VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO;
    blend.attachmentCount = 1;
    blend.pAttachments = &blendAttachment;

    VkPipelineRenderingCreateInfo rendering{};
    rendering.sType = VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO;
    rendering.colorAttachmentCount = 1;
    rendering.pColorAttachmentFormats = &colorFormat;

    VkGraphicsPipelineCreateInfo pipelineInfo{};
    pipelineInfo.sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO;
    pipelineInfo.pNext = &rendering;
    pipelineInfo.stageCount = 2;
    pipelineInfo.pStages = stages;
    pipelineInfo.pVertexInputState = &vertexInput;
    pipelineInfo.pInputAssemblyState = &inputAssembly;
    pipelineInfo.pViewportState = &viewportState;
    pipelineInfo.pRasterizationState = &raster;
    pipelineInfo.pMultisampleState = &multisample;
    pipelineInfo.pColorBlendState = &blend;
    pipelineInfo.pDynamicState = &dynamic;
    pipelineInfo.layout = postLayout;

    VkPipeline result = VK_NULL_HANDLE;
    const VkResult created =
        vkCreateGraphicsPipelines(dev, pipelineCache, 1, &pipelineInfo, nullptr, &result);
    vkDestroyShaderModule(dev, vert, nullptr);
    vkDestroyShaderModule(dev, frag, nullptr);
    if (created != VK_SUCCESS) {
        throw std::runtime_error("vkCreateGraphicsPipelines (post) failed");
    }
    return result;
}

// Everything in the post chain that does NOT depend on the swapchain size:
// sampler, set layout, pool, pipeline layout, pipelines.
void Renderer::Impl::createPostResources() {
    const VkDevice dev = device->device();

    // Linear + clamp-to-edge: the bloom filters rely on bilinear taps, and
    // clamping stops the screen border from wrapping light across edges.
    VkSamplerCreateInfo samplerInfo{};
    samplerInfo.sType = VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO;
    samplerInfo.magFilter = VK_FILTER_LINEAR;
    samplerInfo.minFilter = VK_FILTER_LINEAR;
    samplerInfo.mipmapMode = VK_SAMPLER_MIPMAP_MODE_NEAREST; // views are single-mip
    samplerInfo.addressModeU = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
    samplerInfo.addressModeV = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
    samplerInfo.addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
    if (vkCreateSampler(dev, &samplerInfo, nullptr, &postSampler) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateSampler (post) failed");
    }

    // One layout for every post pass: binding 0 = primary source, binding 1 =
    // secondary (only composite.frag reads it: the bloom result).
    VkDescriptorSetLayoutBinding bindings[2]{};
    for (uint32_t i = 0; i < 2; ++i) {
        bindings[i].binding = i;
        bindings[i].descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
        bindings[i].descriptorCount = 1;
        bindings[i].stageFlags = VK_SHADER_STAGE_FRAGMENT_BIT;
    }
    VkDescriptorSetLayoutCreateInfo layoutInfo{};
    layoutInfo.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO;
    layoutInfo.bindingCount = 2;
    layoutInfo.pBindings = bindings;
    if (vkCreateDescriptorSetLayout(dev, &layoutInfo, nullptr, &postSetLayout) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateDescriptorSetLayout (post) failed");
    }

    // Own pool: reset wholesale whenever the targets are rebuilt (resize).
    constexpr uint32_t kPostSets = kMaxBloomMips + 5; // bloom mips, scene x2, composite x2, ldr
    const VkDescriptorPoolSize poolSize{VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, kPostSets * 2};
    VkDescriptorPoolCreateInfo poolInfo{};
    poolInfo.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO;
    poolInfo.maxSets = kPostSets;
    poolInfo.poolSizeCount = 1;
    poolInfo.pPoolSizes = &poolSize;
    if (vkCreateDescriptorPool(dev, &poolInfo, nullptr, &postPool) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateDescriptorPool (post) failed");
    }

    VkPushConstantRange pushRange{};
    pushRange.stageFlags = VK_SHADER_STAGE_FRAGMENT_BIT;
    pushRange.offset = 0;
    pushRange.size = sizeof(PostPush);
    VkPipelineLayoutCreateInfo pipelineLayoutInfo{};
    pipelineLayoutInfo.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO;
    pipelineLayoutInfo.setLayoutCount = 1;
    pipelineLayoutInfo.pSetLayouts = &postSetLayout;
    pipelineLayoutInfo.pushConstantRangeCount = 1;
    pipelineLayoutInfo.pPushConstantRanges = &pushRange;
    if (vkCreatePipelineLayout(dev, &pipelineLayoutInfo, nullptr, &postLayout) != VK_SUCCESS) {
        throw std::runtime_error("vkCreatePipelineLayout (post) failed");
    }

    bloomDownPipeline = makePostPipeline(shaders::kBloomDownFrag, sizeof(shaders::kBloomDownFrag),
                                         kHdrFormat, PostBlend::None);
    bloomUpPipeline = makePostPipeline(shaders::kBloomUpFrag, sizeof(shaders::kBloomUpFrag),
                                       kHdrFormat, PostBlend::Add);
    // The swapchain format does not change across recreation in practice
    // (same assumption the UI pipeline makes); if it ever does, rebuild this.
    compositePipeline = makePostPipeline(shaders::kCompositeFrag, sizeof(shaders::kCompositeFrag),
                                         swapchain->format(), PostBlend::None);
    compositeLdrPipeline = makePostPipeline(
        shaders::kCompositeFrag, sizeof(shaders::kCompositeFrag), kLdrFormat, PostBlend::None);
    fxaaPipeline = makePostPipeline(shaders::kFxaaFrag, sizeof(shaders::kFxaaFrag),
                                    swapchain->format(), PostBlend::None);
    if (swapchain->hdr()) {
        hdrScalePipeline = makePostPipeline(shaders::kHdrScaleFrag, sizeof(shaders::kHdrScaleFrag),
                                            swapchain->format(), PostBlend::Scale);
    }
}

void Renderer::Impl::destroyPostResources() {
    const VkDevice dev = device->device();
    vkutil::destroyImage(dev, shot.image);
    shot.buffer = {};
    for (const VkPipeline pipeline : {bloomDownPipeline, bloomUpPipeline, compositePipeline,
                                      compositeLdrPipeline, fxaaPipeline, hdrScalePipeline}) {
        vkDestroyPipeline(dev, pipeline, nullptr);
    }
    vkDestroyPipelineLayout(dev, postLayout, nullptr);
    vkDestroyDescriptorPool(dev, postPool, nullptr);
    vkDestroyDescriptorSetLayout(dev, postSetLayout, nullptr);
    vkDestroySampler(dev, postSampler, nullptr);
}

// The screen-sized half of the post chain: HDR scene target, what the
// anti-aliasing needs, bloom mip chain, and the descriptor sets that point at
// them. Called at startup, after every swapchain recreation, and when the render
// scale or the anti-aliasing changes (always under waitIdle).
void Renderer::Impl::createPostTargets() {
    const VkDevice dev = device->device();
    const VkExtent2D extent = sceneExtent();

    allocateImage(*device, extent.width, extent.height, kHdrFormat,
                  VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_SAMPLED_BIT, hdrImage,
                  hdrMemory);
    VkImageViewCreateInfo viewInfo{};
    viewInfo.sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO;
    viewInfo.image = hdrImage;
    viewInfo.viewType = VK_IMAGE_VIEW_TYPE_2D;
    viewInfo.format = kHdrFormat;
    viewInfo.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
    if (vkCreateImageView(dev, &viewInfo, nullptr, &hdrView) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateImageView (hdr) failed");
    }
    if (taaOn()) {
        taa->createTargets(extent, swapchain->extent(), hdrView, depthSampleView);
    }
    last.valid = false;
    if (fxaaOn()) {
        ldr = vkutil::makeImage(*device, extent, kLdrFormat,
                                VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_SAMPLED_BIT);
    }

    // Bloom chain: mip 0 is half its source's resolution; keep halving while the
    // short side stays at least a few texels (tiny windows get a shorter chain).
    const VkExtent2D lit = litExtent();
    const uint32_t baseWidth = std::max(lit.width / 2, 1u);
    const uint32_t baseHeight = std::max(lit.height / 2, 1u);
    uint32_t mipCount = 1;
    while (mipCount < kMaxBloomMips && (std::min(baseWidth, baseHeight) >> mipCount) >= 4) {
        ++mipCount;
    }
    allocateImage(*device, baseWidth, baseHeight, kHdrFormat,
                  VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_SAMPLED_BIT, bloomImage,
                  bloomMemory, mipCount);
    bloomViews.assign(mipCount, VK_NULL_HANDLE);
    bloomExtents.resize(mipCount);
    for (uint32_t i = 0; i < mipCount; ++i) {
        bloomExtents[i] = {std::max(baseWidth >> i, 1u), std::max(baseHeight >> i, 1u)};
        viewInfo.image = bloomImage;
        viewInfo.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, i, 1, 0, 1};
        if (vkCreateImageView(dev, &viewInfo, nullptr, &bloomViews[i]) != VK_SUCCESS) {
            throw std::runtime_error("vkCreateImageView (bloom) failed");
        }
    }

    // Sets: [0, 1] scene, [2, 3] composite, [4] ldr, [5..] one per bloom mip.
    vkResetDescriptorPool(dev, postPool, 0);
    std::vector<VkDescriptorSetLayout> layouts(mipCount + 5, postSetLayout);
    std::vector<VkDescriptorSet> sets(layouts.size(), VK_NULL_HANDLE);
    VkDescriptorSetAllocateInfo allocInfo{};
    allocInfo.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO;
    allocInfo.descriptorPool = postPool;
    allocInfo.descriptorSetCount = static_cast<uint32_t>(layouts.size());
    allocInfo.pSetLayouts = layouts.data();
    if (vkAllocateDescriptorSets(dev, &allocInfo, sets.data()) != VK_SUCCESS) {
        throw std::runtime_error("vkAllocateDescriptorSets (post) failed");
    }
    sceneSets = {sets[0], sets[1]};
    compositeSets = {sets[2], sets[3]};
    ldrSet = sets[4];
    bloomSets.assign(sets.begin() + 5, sets.end());

    const auto writeSet = [&](VkDescriptorSet set, VkImageView primary, VkImageView secondary) {
        const VkDescriptorImageInfo images[2] = {
            {postSampler, primary, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL},
            {postSampler, secondary, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL},
        };
        VkWriteDescriptorSet write{};
        write.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
        write.dstSet = set;
        write.dstBinding = 0;
        write.descriptorCount = 2; // bindings 0 and 1 are consecutive
        write.descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
        write.pImageInfo = images;
        vkUpdateDescriptorSets(dev, 1, &write, 0, nullptr);
    };
    // Binding 1 is only read by composite.frag; the other sets just need it
    // to hold something valid, so it mirrors binding 0.
    for (size_t i = 0; i < 2; ++i) {
        const VkImageView picture = taaOn() ? taa->result(i) : hdrView;
        writeSet(sceneSets[i], picture, picture);
        writeSet(compositeSets[i], picture, bloomViews[0]);
    }
    if (fxaaOn()) {
        writeSet(ldrSet, ldr.view, ldr.view);
    }
    for (uint32_t i = 0; i < mipCount; ++i) {
        writeSet(bloomSets[i], bloomViews[i], bloomViews[i]);
    }
    createAoTargets();
}

void Renderer::Impl::destroyPostTargets() {
    const VkDevice dev = device->device();
    if (ao != nullptr) {
        ao->destroyTargets(); // reads the depth buffer, which goes next
    }
    taa->destroyTargets(); // the same
    vkutil::destroyImage(dev, ldr);
    for (const VkImageView view : bloomViews) {
        vkDestroyImageView(dev, view, nullptr);
    }
    bloomViews.clear();
    bloomExtents.clear();
    bloomSets.clear(); // the sets themselves die with the pool reset
    vkDestroyImage(dev, bloomImage, nullptr);
    vkFreeMemory(dev, bloomMemory, nullptr);
    vkDestroyImageView(dev, hdrView, nullptr);
    vkDestroyImage(dev, hdrImage, nullptr);
    vkFreeMemory(dev, hdrMemory, nullptr);
    bloomImage = VK_NULL_HANDLE;
    bloomMemory = VK_NULL_HANDLE;
    hdrView = VK_NULL_HANDLE;
    hdrImage = VK_NULL_HANDLE;
    hdrMemory = VK_NULL_HANDLE;
    sceneSets = {};
    compositeSets = {};
    ldrSet = VK_NULL_HANDLE;
}

void Renderer::Impl::createFrameObjects() {
    const VkDevice dev = device->device();

    VkCommandPoolCreateInfo poolInfo{};
    poolInfo.sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO;
    poolInfo.flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT;
    poolInfo.queueFamilyIndex = device->graphicsFamily();
    if (vkCreateCommandPool(dev, &poolInfo, nullptr, &commandPool) != VK_SUCCESS) {
        throw std::runtime_error("vkCreateCommandPool failed");
    }

    VkCommandBufferAllocateInfo allocInfo{};
    allocInfo.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO;
    allocInfo.commandPool = commandPool;
    allocInfo.level = VK_COMMAND_BUFFER_LEVEL_PRIMARY;
    allocInfo.commandBufferCount = kFramesInFlight;
    if (vkAllocateCommandBuffers(dev, &allocInfo, commandBuffers.data()) != VK_SUCCESS) {
        throw std::runtime_error("vkAllocateCommandBuffers failed");
    }

    VkFenceCreateInfo fenceInfo{};
    fenceInfo.sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO;
    fenceInfo.flags = VK_FENCE_CREATE_SIGNALED_BIT; // frame 0 must not wait forever
    for (uint32_t i = 0; i < kFramesInFlight; ++i) {
        imageAvailable[i] = makeSemaphore(dev);
        if (vkCreateFence(dev, &fenceInfo, nullptr, &inFlight[i]) != VK_SUCCESS) {
            throw std::runtime_error("vkCreateFence failed");
        }
    }
    createImageSemaphores();
}

void Renderer::Impl::createImageSemaphores() {
    for (uint32_t i = 0; i < swapchain->imageCount(); ++i) {
        renderFinished.push_back(makeSemaphore(device->device()));
    }
}

// false: the surface is 0x0 (minimised, possibly DURING the wait below) or
// creation failed retryably: needRecreate stays set and the next frame
// retries (after a failed CREATE the swapchain and its targets stay absent
// until then; drawFrame returns early while that is so).
bool Renderer::Impl::recreateSwapchain() {
    device->waitIdle();
    // Re-check AFTER the wait and BEFORE destroying anything: a minimise can
    // land while the GPU drains, and the surface caps (what the swapchain is
    // built from) may read 0x0 even when GLFW's size has not caught up.
    const VkExtent2D extent = framebufferExtent(window);
    VkSurfaceCapabilitiesKHR caps{};
    VkResult capsResult =
        vkGetPhysicalDeviceSurfaceCapabilitiesKHR(device->physical(), surface, &caps);
    if (capsResult == VK_ERROR_SURFACE_LOST_KHR) {
        // The surface itself is gone (not a minimise): the swapchain must die
        // first, then the surface is rebuilt from the window exactly as in the
        // constructor, and the query retried once.
        FORGE_WARN("surface lost; recreating VkSurfaceKHR");
        for (const VkSemaphore s : renderFinished) {
            vkDestroySemaphore(device->device(), s, nullptr);
        }
        renderFinished.clear();
        destroyPostTargets();
        destroyDepthResources();
        swapchain.reset();
        swapchainFor = {0, 0};
        vkDestroySurfaceKHR(context.instance(), surface, nullptr);
        surface = VK_NULL_HANDLE;
        if (glfwCreateWindowSurface(context.instance(), window.nativeHandle(), nullptr, &surface) !=
            VK_SUCCESS) {
            throw std::runtime_error("fatal: surface lost and glfwCreateWindowSurface failed");
        }
        caps = {};
        capsResult = vkGetPhysicalDeviceSurfaceCapabilitiesKHR(device->physical(), surface, &caps);
    }
    if (capsResult != VK_SUCCESS) {
        throw std::runtime_error("fatal: vkGetPhysicalDeviceSurfaceCapabilitiesKHR failed (" +
                                 std::to_string(static_cast<int>(capsResult)) + ")");
    }
    const bool capsZero = caps.currentExtent.width != UINT32_MAX &&
                          (caps.currentExtent.width == 0 || caps.currentExtent.height == 0);
    if (extent.width == 0 || extent.height == 0 || capsZero) {
        needRecreate = true;
        return false;
    }
    for (const VkSemaphore s : renderFinished) {
        vkDestroySemaphore(device->device(), s, nullptr);
    }
    renderFinished.clear();
    destroyPostTargets();
    destroyDepthResources();
    swapchain.reset(); // old swapchain must die before the surface is reused

    try {
        swapchain = std::make_unique<VulkanSwapchain>(*device, window.nativeHandle(), surface,
                                                      extent.width, extent.height, vsync, wantHdr);
    } catch (const SwapchainRetry& e) {
        // Pending rebuild: no swapchain, no targets; drawFrame skips frames
        // (this returns false) until a later attempt succeeds.
        FORGE_WARN("swapchain rebuild deferred: {}", e.what());
        swapchainFor = {0, 0};
        needRecreate = true;
        return false;
    }
    swapchainFor = extent;
    createDepthResources(); // depth must always match the swapchain extent
    createPostTargets();    // ...and so must the HDR scene target + bloom chain
    createImageSemaphores();
    needRecreate = false;
    // Pipeline survives: viewport/scissor are dynamic and the attachment
    // formats do not change in practice (if they ever do, recreate it here).
    return true;
}

// Bloom (dual filter): bright-pass + 13-tap downsample of the HDR scene into
// mip 0, plain 13-tap downsamples down the chain, then 9-tap tent upsamples
// back up, each ADDED onto the mip it lands on. Expects sceneSet's image in
// SHADER_READ_ONLY; leaves bloom mip 0 in SHADER_READ_ONLY for the composite.
void Renderer::Impl::recordBloom(VkCommandBuffer cmd, VkDescriptorSet sceneSet) const {
    const auto mipCount = static_cast<uint32_t>(bloomViews.size());
    // Source scope = the previous frame's last uses of this shared image.
    constexpr VkPipelineStageFlags2 kPrevStages =
        VK_PIPELINE_STAGE_2_COLOR_ATTACHMENT_OUTPUT_BIT | VK_PIPELINE_STAGE_2_FRAGMENT_SHADER_BIT;
    constexpr VkAccessFlags2 kPrevAccess =
        VK_ACCESS_2_COLOR_ATTACHMENT_WRITE_BIT | VK_ACCESS_2_SHADER_SAMPLED_READ_BIT;

    if (bloomIntensity <= 0.0f) {
        // Disabled: composite.frag skips the bloom taps entirely, but the
        // image bound to its sampler must still be in the layout the
        // descriptor promises. Contents stay undefined and unread.
        vkutil::transitionImage(cmd, bloomImage, VK_IMAGE_ASPECT_COLOR_BIT, 0, 1,
                                VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
                                kPrevStages, kPrevAccess, VK_PIPELINE_STAGE_2_FRAGMENT_SHADER_BIT,
                                VK_ACCESS_2_SHADER_SAMPLED_READ_BIT);
        return;
    }

    // Every mip is fully overwritten by its downsample: discard old contents.
    vkutil::transitionImage(
        cmd, bloomImage, VK_IMAGE_ASPECT_COLOR_BIT, 0, mipCount, VK_IMAGE_LAYOUT_UNDEFINED,
        VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, kPrevStages, kPrevAccess,
        VK_PIPELINE_STAGE_2_COLOR_ATTACHMENT_OUTPUT_BIT, VK_ACCESS_2_COLOR_ATTACHMENT_WRITE_BIT);

    const auto toSampled = [&](uint32_t mip) {
        vkutil::transitionImage(
            cmd, bloomImage, VK_IMAGE_ASPECT_COLOR_BIT, mip, 1,
            VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
            VK_PIPELINE_STAGE_2_COLOR_ATTACHMENT_OUTPUT_BIT, VK_ACCESS_2_COLOR_ATTACHMENT_WRITE_BIT,
            VK_PIPELINE_STAGE_2_FRAGMENT_SHADER_BIT, VK_ACCESS_2_SHADER_SAMPLED_READ_BIT);
    };
    // One fullscreen draw into bloom mip `dstMip`, sampling `sourceSet`.
    const auto drawInto = [&](uint32_t dstMip, VkAttachmentLoadOp loadOp, VkDescriptorSet sourceSet,
                              const PostPush& push) {
        VkRenderingAttachmentInfo attachment{};
        attachment.sType = VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO;
        attachment.imageView = bloomViews[dstMip];
        attachment.imageLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;
        attachment.loadOp = loadOp;
        attachment.storeOp = VK_ATTACHMENT_STORE_OP_STORE;
        VkRenderingInfo info{};
        info.sType = VK_STRUCTURE_TYPE_RENDERING_INFO;
        info.renderArea = {{0, 0}, bloomExtents[dstMip]};
        info.layerCount = 1;
        info.colorAttachmentCount = 1;
        info.pColorAttachments = &attachment;
        vkCmdBeginRendering(cmd, &info);
        const VkViewport viewport{0.0f,
                                  0.0f,
                                  static_cast<float>(bloomExtents[dstMip].width),
                                  static_cast<float>(bloomExtents[dstMip].height),
                                  0.0f,
                                  1.0f};
        const VkRect2D scissor{{0, 0}, bloomExtents[dstMip]};
        vkCmdSetViewport(cmd, 0, 1, &viewport);
        vkCmdSetScissor(cmd, 0, 1, &scissor);
        vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, postLayout, 0, 1, &sourceSet,
                                0, nullptr);
        vkCmdPushConstants(cmd, postLayout, VK_SHADER_STAGE_FRAGMENT_BIT, 0, sizeof(PostPush),
                           &push);
        vkCmdDraw(cmd, 3, 1, 0, 0);
        vkCmdEndRendering(cmd);
    };
    const auto texelSize = [](VkExtent2D extent) {
        return glm::vec2(1.0f / static_cast<float>(extent.width),
                         1.0f / static_cast<float>(extent.height));
    };

    // Down: scene -> mip 0 (thresholded), then mip i-1 -> mip i.
    vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, bloomDownPipeline);
    for (uint32_t i = 0; i < mipCount; ++i) {
        const bool prefilter = i == 0;
        const glm::vec2 srcTexel = texelSize(prefilter ? litExtent() : bloomExtents[i - 1]);
        const PostPush push{
            .params = glm::vec4(srcTexel, prefilter ? kBloomThreshold : 0.0f, kBloomKnee)};
        drawInto(i, VK_ATTACHMENT_LOAD_OP_DONT_CARE, prefilter ? sceneSet : bloomSets[i - 1], push);
        toSampled(i);
    }

    // Up: mip i += tent(mip i+1), smallest first.
    vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, bloomUpPipeline);
    for (uint32_t i = mipCount - 1; i-- > 0;) {
        vkutil::transitionImage(
            cmd, bloomImage, VK_IMAGE_ASPECT_COLOR_BIT, i, 1,
            VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,
            VK_PIPELINE_STAGE_2_FRAGMENT_SHADER_BIT, VK_ACCESS_2_SHADER_SAMPLED_READ_BIT,
            VK_PIPELINE_STAGE_2_COLOR_ATTACHMENT_OUTPUT_BIT,
            VK_ACCESS_2_COLOR_ATTACHMENT_READ_BIT | VK_ACCESS_2_COLOR_ATTACHMENT_WRITE_BIT);
        const PostPush push{.params = glm::vec4(texelSize(bloomExtents[i + 1]), 0.0f, 0.0f)};
        drawInto(i, VK_ATTACHMENT_LOAD_OP_LOAD, bloomSets[i + 1], push);
        toSampled(i);
    }
}

// Times one pass: a stamp on construction, one at end() (or destruction).
class Renderer::Impl::ZoneScope {
public:
    ZoneScope(Impl& impl, VkCommandBuffer cmd, uint32_t frame, GpuZone zone)
        : m_cmd(cmd), m_pool(impl.timestampPool), m_query(frame * kQueriesPerFrame + 2 + 2 * zone) {
        if (m_pool != VK_NULL_HANDLE) {
            vkCmdWriteTimestamp(m_cmd, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, m_pool, m_query);
            impl.zonesWritten[frame] |= 1u << zone;
        }
    }
    ~ZoneScope() { end(); }
    ZoneScope(const ZoneScope&) = delete;
    ZoneScope& operator=(const ZoneScope&) = delete;
    ZoneScope(ZoneScope&&) = delete;
    ZoneScope& operator=(ZoneScope&&) = delete;

    void end() {
        if (m_pool != VK_NULL_HANDLE) {
            vkCmdWriteTimestamp(m_cmd, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, m_pool, m_query + 1);
            m_pool = VK_NULL_HANDLE;
        }
    }

private:
    VkCommandBuffer m_cmd;
    VkQueryPool m_pool;
    uint32_t m_query;
};

// Of the point lights in `lit`, the `most` that are brightest at `point`.
uint32_t Renderer::Impl::strongestLights(uint32_t lit, glm::vec3 point, int most) const {
    while (std::popcount(lit) > most) {
        uint32_t weakest = 0;
        float least = std::numeric_limits<float>::max();
        for (uint32_t l = 0; l < pointLightCount; ++l) {
            const PointLight& light = pointLights[l];
            const glm::vec3 away = light.position - point;
            const float strength = std::max({light.color.r, light.color.g, light.color.b}) /
                                   (glm::dot(away, away) + 1.0f);
            if ((lit >> l & 1u) != 0 && strength < least) {
                least = strength;
                weakest = l;
            }
        }
        lit &= ~(1u << weakest);
    }
    return lit;
}

void Renderer::Impl::record(VkCommandBuffer cmd, uint32_t imageIndex, uint32_t frame,
                            std::span<const DrawItem> items, const AmbientOcclusion::View& view,
                            const TemporalAa::View& taaView) {
    VkCommandBufferBeginInfo beginInfo{};
    beginInfo.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO;
    vkBeginCommandBuffer(cmd, &beginInfo);
    // ADR-036/038: GPU frame and pass times. Every stamp is BOTTOM_OF_PIPE
    // ("all earlier work is done"), so the zones divide up the frame's time
    // instead of overlapping each other or the previous frame.
    const uint32_t firstQuery = frame * kQueriesPerFrame;
    zonesWritten[frame] = 0;
    if (timestampPool != VK_NULL_HANDLE) {
        vkCmdResetQueryPool(cmd, timestampPool, firstQuery, kQueriesPerFrame);
        vkCmdWriteTimestamp(cmd, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, timestampPool, firstQuery);
    }

    // Skinned draw = a skinned mesh whose palette slice fits in this frame's
    // upload; anything else (incl. kNoJoints) takes the static path, which
    // draws a skinned mesh in its bind pose.
    const auto isSkinned = [&](const DrawItem& item) {
        const MeshEntry& mesh = meshes[item.mesh.value];
        return mesh.jointSpan > 0 && item.jointOffset != DrawItem::kNoJoints &&
               item.jointOffset <= jointCount && mesh.jointSpan <= jointCount - item.jointOffset;
    };
    // Runs (ADR-038): consecutive entries with the same pipeline, material and
    // mesh become one instanced draw. Each entry appends its item index to
    // this frame's DrawRefs; the draw's firstInstance is where its run starts,
    // so the vertex stage finds the item through drawRefs[gl_InstanceIndex].
    // A run never mixes materials: the fragment stage indexes the texture
    // array with a value that must be the same for the whole draw.
    auto* const refs = static_cast<uint32_t*>(drawRefBuffers[frame].mapped());
    uint32_t refCount = 0;
    uint32_t runFirst = 0;
    uint32_t batches = 0;
    constexpr uint64_t kNoRun = ~0ull;
    uint64_t runKey = kNoRun;
    uint64_t boundMesh = kNoRun;
    VkPipeline boundPipeline = VK_NULL_HANDLE;
    constexpr VkCullModeFlags kCullUnset = VK_CULL_MODE_FLAG_BITS_MAX_ENUM;
    VkCullModeFlags boundCull = kCullUnset;
    const auto flushRun = [&] {
        if (refCount > runFirst) {
            const uint32_t mesh = static_cast<uint32_t>(runKey & 0xFFFFFFFFu);
            const MeshEntry& entry = meshes[mesh];
            vkCmdDrawIndexed(cmd, entry.indexCount, refCount - runFirst, entry.firstIndex,
                             entry.firstVertex, runFirst);
            ++batches;
        }
        runFirst = refCount;
        runKey = kNoRun; // the next entry re-checks its bindings
    };
    // cull: what the run needs of a pipeline whose cull mode is dynamic, or
    // kCullUnset for one with a fixed mode.
    const auto draw = [&](uint32_t itemIndex, uint32_t mesh, bool skinned, uint32_t material,
                          VkPipeline wanted, VkCullModeFlags cull) {
        const uint64_t key =
            (static_cast<uint64_t>(skinned) << 63) | (static_cast<uint64_t>(material) << 32) | mesh;
        if (key != runKey) {
            flushRun();
            runKey = key;
            if (wanted != boundPipeline) {
                vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, wanted);
                boundPipeline = wanted;
                boundCull = kCullUnset; // a pipeline with a fixed mode forgets it
            }
            if (cull != boundCull) {
                vkCmdSetCullMode(cmd, cull);
                boundCull = cull;
            }
            const uint64_t meshKey = (static_cast<uint64_t>(skinned) << 63) | mesh;
            if (meshKey != boundMesh) {
                boundMesh = meshKey;
                const MeshEntry& entry = meshes[mesh];
                const auto* const shared =
                    entry.shared > 0 ? &sharedMeshes[entry.shared - 1] : nullptr;
                const VkBuffer vbs[2] = {shared ? shared->first.handle()
                                                : entry.vertexBuffer.handle(),
                                         skinned ? entry.skinBuffer.handle() : VK_NULL_HANDLE};
                constexpr VkDeviceSize kOffsets[2] = {0, 0};
                vkCmdBindVertexBuffers(cmd, 0, skinned ? 2u : 1u, vbs, kOffsets);
                vkCmdBindIndexBuffer(
                    cmd, shared ? shared->second.handle() : entry.indexBuffer.handle(), 0,
                    VK_INDEX_TYPE_UINT32);
            }
        }
        refs[refCount++] = itemIndex;
    };

    // Items past the instance buffer are dropped (it holds several times the
    // game's worst scene).
    if (items.size() > kMaxInstances) {
        if (!instanceCapWarned) {
            instanceCapWarned = true;
            FORGE_WARN("{} draw items: only the first {} are drawn", items.size(), kMaxInstances);
        }
        items = items.first(kMaxInstances);
    }
    // The material an item draws with: its own, or its texture's implicit one.
    const auto materialOf = [&](const DrawItem& item) {
        if (item.material.value < materialCount) {
            return item.material.value;
        }
        return textures[item.texture.value < textures.size() ? item.texture.value : 0u].material;
    };

    // Light sources: they cast no shadow, and nothing is darker for standing
    // next to one.
    const auto glows = [&](const DrawItem& item) {
        const glm::vec3& e = item.emissive;
        return e.r > 1.0f || e.g > 1.0f || e.b > 1.0f || materialTraits[materialOf(item)].glows;
    };
    const auto seeThrough = [&](const DrawItem& item) {
        return materialTraits[materialOf(item)].blended;
    };
    // Items the scene pass draws with their own depth test, not in the prepass:
    // ambient occlusion then neither sees them nor darkens them.
    const auto outsideAo = [&](const DrawItem& item) {
        return item.viewModel || glows(item) || seeThrough(item);
    };

    const auto instanceFlags = [&](const DrawItem& item) {
        return (outsideAo(item) ? kInstNoAo : 0u) | (item.fleeting ? kInstFleeting : 0u);
    };

    // A skinned draw whose joints in the last frame are known.
    const auto lastPose = [&](const DrawItem& item) {
        return isSkinned(item) && item.previousJointOffset <= lastJoints.size() &&
               meshes[item.mesh.value].jointSpan <= lastJoints.size() - item.previousJointOffset;
    };

    // Both sets serve the shadow, sky and scene passes (one pipeline layout).
    const VkDescriptorSet sets[2] = {frameSets[frame], textureSet};
    vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, pipelineLayout, 0, 2, sets, 0,
                            nullptr);

    // World bounding spheres and GPU instances, once per item for all passes
    // (ADR-036, ADR-038).
    // Plain float math on purpose: this runs per item per frame, and glm's
    // operators are function calls in the debug build. r = -1: never culled
    // (skinned: a pose can leave the bind-pose bounds; or no bounds); r = -2:
    // a stale/foreign mesh handle, drawn by neither pass.
    itemSpheres.resize(items.size());
    auto* const instances = static_cast<GpuInstance*>(instanceBuffers[frame].mapped());
    for (size_t i = 0; i < items.size(); ++i) {
        const DrawItem& item = items[i];
        ItemSphere& sphere = itemSpheres[i];
        sphere = {0.0f, 0.0f, 0.0f, -1.0f};
        if (item.mesh.value >= meshes.size()) {
            sphere.r = -2.0f;
            continue;
        }
        const bool skinned = isSkinned(item);
        const float* m = glm::value_ptr(item.model); // column-major: m[col * 4 + row]
        const uint32_t joints = skinned ? item.jointOffset : 0u;
        const float look[12] = {item.emissive.r, item.emissive.g, item.emissive.b, item.roughness,
                                item.tint.r,     item.tint.g,     item.tint.b,     item.metallic,
                                item.anchor.x,   item.anchor.y,   item.anchor.z,   0.0f};
        const uint32_t ids[4] = {
            materialOf(item), joints,
            lastPose(item) ? Renderer::kMaxJoints + item.previousJointOffset : joints,
            instanceFlags(item)}; // (its lights are added when it turns out to be in view)
        const float* before = item.moved ? glm::value_ptr(item.previousModel) : m;
        GpuInstance& out = instances[i];
        std::memcpy(glm::value_ptr(out.model), m, sizeof(out.model));
        std::memcpy(glm::value_ptr(out.prevModel), before, sizeof(out.prevModel));
        std::memcpy(glm::value_ptr(out.emissive), look, sizeof(look)); // + tint, anchor
        std::memcpy(glm::value_ptr(out.ids), ids, sizeof(ids));
        const float* b = glm::value_ptr(meshes[item.mesh.value].bounds);
        if (skinned && item.span > 0.0f) {
            sphere = {m[12], m[13], m[14], item.span};
            continue;
        }
        if (b[3] < 0.0f || skinned) {
            continue;
        }
        sphere.x = m[0] * b[0] + m[4] * b[1] + m[8] * b[2] + m[12];
        sphere.y = m[1] * b[0] + m[5] * b[1] + m[9] * b[2] + m[13];
        sphere.z = m[2] * b[0] + m[6] * b[1] + m[10] * b[2] + m[14];
        const float sx = m[0] * m[0] + m[1] * m[1] + m[2] * m[2];
        const float sy = m[4] * m[4] + m[5] * m[5] + m[6] * m[6];
        const float sz = m[8] * m[8] + m[9] * m[9] + m[10] * m[10];
        sphere.r = b[3] * std::sqrt(std::max(sx, std::max(sy, sz)));
    }

    // ---- Pass 1: shadow cascades, from the light's point of view (ADR-014,
    // ADR-033). Casters: everything but glass and bright emitters — laser beams
    // and light strips ARE light, and a beam casting a shadow line reads as a
    // bug. Each caster's world bounding sphere (static meshes only: a
    // skinned pose can leave its bind-pose bounds) is culled in light space:
    // first against the light-space box of everything the camera can see
    // shadowed (shadowReceivers: no shadow can land in view from outside
    // it), then per cascade against that cascade's box. Far-off geometry
    // (the other location, 400 m away) costs no shadow draws at all.
    casters.clear();
    skinnedCasters.clear(); // drawn last: one pipeline switch per cascade
    const float* rot = glm::value_ptr(lightRot);
    for (size_t i = 0; i < items.size(); ++i) {
        const DrawItem& item = items[i];
        const ItemSphere& sphere = itemSpheres[i];
        if (sphere.r == -2.0f || !item.castsShadow || glows(item) || seeThrough(item)) {
            continue;
        }
        const uint32_t material = materialOf(item);
        const MaterialTraits& traits = materialTraits[material];
        Caster caster{static_cast<uint32_t>(i),
                      item.mesh.value,
                      traits.cutout ? material : 0u,
                      traits.cutout,
                      isSkinned(item),
                      false,
                      0.0f,
                      0.0f,
                      0.0f,
                      0.0f};
        if (sphere.r < 0.0f) {
            (caster.skinned ? skinnedCasters : casters).push_back(caster);
            continue;
        }
        caster.x = rot[0] * sphere.x + rot[4] * sphere.y + rot[8] * sphere.z + rot[12];
        caster.y = rot[1] * sphere.x + rot[5] * sphere.y + rot[9] * sphere.z + rot[13];
        caster.z = rot[2] * sphere.x + rot[6] * sphere.y + rot[10] * sphere.z + rot[14];
        caster.radius = sphere.r;
        caster.cullable = true;
        const float r = caster.radius;
        if (caster.x + r < shadowReceivers.lo.x || caster.x - r > shadowReceivers.hi.x ||
            caster.y + r < shadowReceivers.lo.y || caster.y - r > shadowReceivers.hi.y ||
            caster.z + r < shadowReceivers.lo.z) {
            continue; // its shadow falls nowhere the camera can see
        }
        casters.push_back(caster);
    }
    // Grouped by mesh: each cascade draws one instanced run per mesh. Cutouts
    // (material not 0) come last, a run per material and mesh.
    std::sort(casters.begin(), casters.end(), [](const Caster& a, const Caster& b) {
        return a.material != b.material ? a.material < b.material : a.mesh < b.mesh;
    });
    casters.insert(casters.end(), skinnedCasters.begin(), skinnedCasters.end());

    ZoneScope shadowZone(*this, cmd, frame, kZoneShadow);
    // UNDEFINED discard is fine (cleared every frame) and doubles as the
    // frame-N/N+1 execution barrier on the shared map (all layers).
    transitionImage(
        cmd, shadowImage, VK_IMAGE_ASPECT_DEPTH_BIT, VK_IMAGE_LAYOUT_UNDEFINED,
        VK_IMAGE_LAYOUT_DEPTH_ATTACHMENT_OPTIMAL,
        VK_PIPELINE_STAGE_2_EARLY_FRAGMENT_TESTS_BIT | VK_PIPELINE_STAGE_2_LATE_FRAGMENT_TESTS_BIT |
            VK_PIPELINE_STAGE_2_FRAGMENT_SHADER_BIT,
        VK_ACCESS_2_NONE,
        VK_PIPELINE_STAGE_2_EARLY_FRAGMENT_TESTS_BIT | VK_PIPELINE_STAGE_2_LATE_FRAGMENT_TESTS_BIT,
        VK_ACCESS_2_DEPTH_STENCIL_ATTACHMENT_READ_BIT |
            VK_ACCESS_2_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT);

    const uint32_t shadowSize = settings.shadowMapSize;
    const VkViewport shadowViewport{
        0.0f, 0.0f, static_cast<float>(shadowSize), static_cast<float>(shadowSize), 0.0f, 1.0f};
    const VkRect2D shadowScissor{{0, 0}, {shadowSize, shadowSize}};
    for (uint32_t c = 0; c < kShadowCascades; ++c) {
        const Cascade& cascade = cascades[c];
        VkRenderingAttachmentInfo shadowDepth{};
        shadowDepth.sType = VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO;
        shadowDepth.imageView = shadowLayerViews[c];
        shadowDepth.imageLayout = VK_IMAGE_LAYOUT_DEPTH_ATTACHMENT_OPTIMAL;
        shadowDepth.loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR;
        shadowDepth.storeOp = VK_ATTACHMENT_STORE_OP_STORE; // sampled by pass 2
        shadowDepth.clearValue.depthStencil = {1.0f, 0};

        VkRenderingInfo shadowRendering{};
        shadowRendering.sType = VK_STRUCTURE_TYPE_RENDERING_INFO;
        shadowRendering.renderArea = {{0, 0}, {shadowSize, shadowSize}};
        shadowRendering.layerCount = 1;
        shadowRendering.pDepthAttachment = &shadowDepth;

        vkCmdBeginRendering(cmd, &shadowRendering);
        vkCmdSetViewport(cmd, 0, 1, &shadowViewport);
        vkCmdSetScissor(cmd, 0, 1, &shadowScissor);
        const ShadowPush push{cascade.viewProj};
        vkCmdPushConstants(cmd, pipelineLayout, VK_SHADER_STAGE_VERTEX_BIT, 0, sizeof(push), &push);
        for (const Caster& caster : casters) {
            if (caster.cullable) {
                const float reach = cascade.radius + caster.radius;
                if (std::abs(caster.x - cascade.center.x) > reach ||
                    std::abs(caster.y - cascade.center.y) > reach ||
                    caster.z - caster.radius > cascade.zTop ||
                    caster.z + caster.radius < cascade.zBottom) {
                    continue;
                }
            }
            draw(caster.item, caster.mesh, caster.skinned, caster.material,
                 shadowPipelines[variant(caster.skinned, caster.cutout)], kCullUnset);
        }
        flushRun();
        vkCmdEndRendering(cmd);
    }
    stats.shadowDraws = refCount;
    stats.shadowBatches = batches;

    // Depth writes done -> fragment shader reads (pass 4 samples the map).
    transitionImage(
        cmd, shadowImage, VK_IMAGE_ASPECT_DEPTH_BIT, VK_IMAGE_LAYOUT_DEPTH_ATTACHMENT_OPTIMAL,
        VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, VK_PIPELINE_STAGE_2_LATE_FRAGMENT_TESTS_BIT,
        VK_ACCESS_2_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT, VK_PIPELINE_STAGE_2_FRAGMENT_SHADER_BIT,
        VK_ACCESS_2_SHADER_SAMPLED_READ_BIT);
    shadowZone.end();

    // ---- Pass 1b: the point lights' shadows (ADR-038, R10): the few tiles of their
    // image that are out of date. The glove casts none, or its lamp's tiles would
    // change with every step; nor do sparks.
    lampCasters.clear();
    if (lamps->capacity() > 0) {
        for (size_t i = 0; i < items.size(); ++i) {
            const DrawItem& item = items[i];
            ItemSphere sphere = itemSpheres[i];
            if (sphere.r == -2.0f) {
                continue;
            }
            const bool skinned = isSkinned(item);
            if (sphere.r < 0.0f) { // its bind pose and half as much again holds most poses
                const glm::vec4& b = meshes[item.mesh.value].bounds;
                const glm::vec3 center = item.model * glm::vec4(glm::vec3(b), 1.0f);
                sphere = {center.x, center.y, center.z,
                          1.5f * std::abs(b.w) * glm::length(glm::vec3(item.model[0]))};
            }
            if (!lamps->reaches(sphere.x, sphere.y, sphere.z, sphere.r) || !item.castsShadow ||
                item.viewModel || item.fleeting || glows(item) || seeThrough(item)) {
                continue;
            }
            const uint32_t material = materialOf(item);
            const uint32_t holes = materialTraits[material].cutout ? material : 0u;
            uint64_t look = LampShadows::look(item.model, item.mesh.value, holes);
            look += skinned ? ++poses : 0u; // an animated one looks different every time
            lampCasters.push_back(
                {sphere.x, sphere.y, sphere.z, sphere.r, look,
                 (static_cast<uint64_t>(holes != 0) << 62) |
                     (static_cast<uint64_t>(skinned) << 61) | (static_cast<uint64_t>(holes) << 48) |
                     ((static_cast<uint64_t>(item.mesh.value) & 0xFFFFFFu) << 24) |
                     static_cast<uint64_t>(i)});
        }
    }
    const std::span<const LampShadows::Tile> tiles = lamps->plan(lampCasters, frustum);
    stats.lampTiles = static_cast<uint32_t>(tiles.size());
    if (lamps->capacity() > 0 && (lamps->fresh() || !tiles.empty())) {
        const ZoneScope lampZone(*this, cmd, frame, kZoneLamps);
        constexpr VkPipelineStageFlags2 kDepthStages =
            VK_PIPELINE_STAGE_2_EARLY_FRAGMENT_TESTS_BIT |
            VK_PIPELINE_STAGE_2_LATE_FRAGMENT_TESTS_BIT;
        // The last frame may still read it. Its other tiles stay as they are.
        transitionImage(cmd, lamps->image(), VK_IMAGE_ASPECT_DEPTH_BIT,
                        lamps->fresh() ? VK_IMAGE_LAYOUT_UNDEFINED
                                       : VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
                        VK_IMAGE_LAYOUT_DEPTH_ATTACHMENT_OPTIMAL,
                        VK_PIPELINE_STAGE_2_FRAGMENT_SHADER_BIT, VK_ACCESS_2_NONE, kDepthStages,
                        VK_ACCESS_2_DEPTH_STENCIL_ATTACHMENT_READ_BIT |
                            VK_ACCESS_2_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT);
        VkRenderingAttachmentInfo depth{};
        depth.sType = VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO;
        depth.imageView = lamps->view();
        depth.imageLayout = VK_IMAGE_LAYOUT_DEPTH_ATTACHMENT_OPTIMAL;
        depth.loadOp = lamps->fresh() ? VK_ATTACHMENT_LOAD_OP_CLEAR : VK_ATTACHMENT_LOAD_OP_LOAD;
        depth.storeOp = VK_ATTACHMENT_STORE_OP_STORE;
        depth.clearValue.depthStencil = {1.0f, 0};
        VkRenderingInfo rendering{};
        rendering.sType = VK_STRUCTURE_TYPE_RENDERING_INFO;
        rendering.renderArea = {{0, 0}, lamps->extent()};
        rendering.layerCount = 1;
        rendering.pDepthAttachment = &depth;
        vkCmdBeginRendering(cmd, &rendering);
        for (const LampShadows::Tile& tile : tiles) {
            const VkViewport viewport{static_cast<float>(tile.area.offset.x),
                                      static_cast<float>(tile.area.offset.y),
                                      static_cast<float>(tile.area.extent.width),
                                      static_cast<float>(tile.area.extent.height),
                                      0.0f,
                                      1.0f};
            vkCmdSetViewport(cmd, 0, 1, &viewport);
            vkCmdSetScissor(cmd, 0, 1, &tile.area);
            const VkClearAttachment clear{VK_IMAGE_ASPECT_DEPTH_BIT, 0, depth.clearValue};
            const VkClearRect clearRect{tile.area, 0, 1};
            vkCmdClearAttachments(cmd, 1, &clear, 1, &clearRect);
            const ShadowPush push{tile.viewProj};
            vkCmdPushConstants(cmd, pipelineLayout, VK_SHADER_STAGE_VERTEX_BIT, 0, sizeof(push),
                               &push);
            for (const uint64_t key : tile.keys) {
                const auto index = static_cast<uint32_t>(key & 0xFFFFFFu);
                const bool skinned = ((key >> 61) & 1u) != 0;
                draw(index, items[index].mesh.value, skinned,
                     static_cast<uint32_t>((key >> 48) & 0x1FFFu),
                     lampPipelines[variant(skinned, (key >> 62) != 0)], kCullUnset);
            }
            flushRun();
        }
        vkCmdEndRendering(cmd);
        transitionImage(
            cmd, lamps->image(), VK_IMAGE_ASPECT_DEPTH_BIT,
            VK_IMAGE_LAYOUT_DEPTH_ATTACHMENT_OPTIMAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
            kDepthStages, VK_ACCESS_2_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT,
            VK_PIPELINE_STAGE_2_FRAGMENT_SHADER_BIT, VK_ACCESS_2_SHADER_SAMPLED_READ_BIT);
        lamps->drawn();
    }
    // Scene-pass culling and ordering (ADR-036): each item's world sphere
    // against the camera frustum, far plane = Camera::farPlane (the other
    // locations, 400 m off, and everything behind the camera cost nothing).
    // Survivors draw sorted by (pipeline, material, mesh): each such group is
    // one instanced run. They are opaque: order only decides which of two
    // exactly coplanar faces wins, and the index tie-break keeps that stable
    // frame to frame. See-through items go to `panes` instead, farthest first. Key: in the prepass
    // 1 (the others come first in the scene pass, and hide what is behind them) | cutout 1 |
    // skinned 1 | material 13 | mesh 24 | item index 24 bits.
    static_assert(kMaxMaterials <= 1u << 13);
    constexpr uint64_t kInPrepass = 1ull << 63;
    drawKeys.clear();
    movers.clear();
    panes.clear();
    const glm::vec3 eye = last.position; // this frame's camera
    for (size_t i = 0; i < items.size(); ++i) {
        const ItemSphere& s = itemSpheres[i];
        if (s.r == -2.0f || items[i].shadowOnly) {
            continue; // stale/foreign handle: draw nothing rather than crash
        }
        if (s.r >= 0.0f) {
            bool outside = false;
            for (const glm::vec4& p : frustum) {
                if (p.x * s.x + p.y * s.y + p.z * s.z + p.w < -s.r) {
                    outside = true;
                    break;
                }
            }
            if (outside) {
                continue;
            }
        }
        const DrawItem& item = items[i];
        const uint32_t material = materialOf(item);
        // Which point lights reach it: no fragment then looks at the others.
        uint32_t lit = (1u << pointLightCount) - 1u;
        if (s.r >= 0.0f) {
            lit = 0;
            for (uint32_t l = 0; l < pointLightCount; ++l) {
                const PointLight& light = pointLights[l];
                const float dx = light.position.x - s.x;
                const float dy = light.position.y - s.y;
                const float dz = light.position.z - s.z;
                const float reach = light.radius + s.r;
                lit |= dx * dx + dy * dy + dz * dz < reach * reach ? 1u << l : 0u;
            }
        }
        if (materialTraits[material].blended && !materialTraits[material].below) {
            lit = strongestLights(lit, glm::vec3(s.x, s.y, s.z), kPaneLights);
        }
        instances[i].ids.w = instanceFlags(item) | (lit << kInstLightShift);
        if (materialTraits[material].blended) {
            const glm::vec3 center =
                s.r < 0.0f ? glm::vec3(item.model[3]) : glm::vec3(s.x, s.y, s.z);
            panes.emplace_back(materialTraits[material].below ? FLT_MAX
                                                              : glm::distance(center, eye),
                               static_cast<uint32_t>(i));
            continue;
        }
        drawKeys.push_back((outsideAo(item) ? 0u : kInPrepass) |
                           (static_cast<uint64_t>(materialTraits[material].cutout) << 62) |
                           (static_cast<uint64_t>(isSkinned(item)) << 61) |
                           (static_cast<uint64_t>(material) << 48) |
                           ((static_cast<uint64_t>(item.mesh.value) & 0xFFFFFFu) << 24) |
                           static_cast<uint64_t>(i));
        if (taaOn() && (item.moved || lastPose(item))) {
            movers.push_back(drawKeys.back());
        }
    }
    std::sort(drawKeys.begin(), drawKeys.end());
    std::sort(movers.begin(), movers.end());
    std::sort(panes.begin(), panes.end(), [](const auto& a, const auto& b) {
        return a.first != b.first ? a.first > b.first : a.second < b.second;
    });
    stats.drawn = static_cast<uint32_t>(drawKeys.size() + panes.size());
    // One item of a pass, by its key.
    const auto drawKey = [&](uint64_t key, const MeshPipelines& pipelines) {
        const auto index = static_cast<uint32_t>(key & 0xFFFFFFu);
        const bool skinned = ((key >> 61) & 1u) != 0;
        const auto material = static_cast<uint32_t>((key >> 48) & 0x1FFFu);
        const MaterialTraits& traits = materialTraits[material];
        // Holes are cut where depth is written; the prepass did it for its items.
        const bool cutout = traits.cutout && (&pipelines == &prepassPipelines || key < kInPrepass);
        draw(index, items[index].mesh.value, skinned, material, pipelines[variant(skinned, cutout)],
             traits.doubleSided ? VK_CULL_MODE_NONE : VK_CULL_MODE_BACK_BIT);
    };

    // Covers a target of this size.
    const auto setArea = [&](VkExtent2D size) {
        const VkViewport viewport{
            0.0f, 0.0f, static_cast<float>(size.width), static_cast<float>(size.height),
            0.0f, 1.0f};
        const VkRect2D scissor{{0, 0}, size};
        vkCmdSetViewport(cmd, 0, 1, &viewport);
        vkCmdSetScissor(cmd, 0, 1, &scissor);
    };
    const VkExtent2D sceneSize = sceneExtent();
    VkImageAspectFlags depthAspect = VK_IMAGE_ASPECT_DEPTH_BIT;
    if (formatHasStencil(depthFormat)) {
        depthAspect |= VK_IMAGE_ASPECT_STENCIL_BIT;
    }
    constexpr VkPipelineStageFlags2 kDepthTests =
        VK_PIPELINE_STAGE_2_EARLY_FRAGMENT_TESTS_BIT | VK_PIPELINE_STAGE_2_LATE_FRAGMENT_TESTS_BIT;
    constexpr VkAccessFlags2 kDepthReadWrite = VK_ACCESS_2_DEPTH_STENCIL_ATTACHMENT_READ_BIT |
                                               VK_ACCESS_2_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT;
    VkRenderingAttachmentInfo depthAttachment{};
    depthAttachment.sType = VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO;
    depthAttachment.imageView = depthView;
    depthAttachment.imageLayout = VK_IMAGE_LAYOUT_DEPTH_ATTACHMENT_OPTIMAL;
    depthAttachment.loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR;
    depthAttachment.storeOp = VK_ATTACHMENT_STORE_OP_STORE;
    depthAttachment.clearValue.depthStencil = {1.0f, 0}; // far plane

    // ---- Pass 2: the scene's depth alone (ADR-038, R5). The ambient occlusion
    // needs all of it before anything is lit; and the scene pass then shades
    // each pixel once.
    {
        const ZoneScope prepassZone(*this, cmd, frame, kZonePrepass);
        // Contents are cleared every frame, so UNDEFINED is honest AND this
        // doubles as the frame-N/N+1 execution barrier on the shared image.
        transitionImage(cmd, depthImage, depthAspect, VK_IMAGE_LAYOUT_UNDEFINED,
                        VK_IMAGE_LAYOUT_DEPTH_ATTACHMENT_OPTIMAL,
                        kDepthTests | VK_PIPELINE_STAGE_2_COMPUTE_SHADER_BIT,
                        VK_ACCESS_2_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT, kDepthTests,
                        kDepthReadWrite);
        VkRenderingInfo prepassInfo{};
        prepassInfo.sType = VK_STRUCTURE_TYPE_RENDERING_INFO;
        prepassInfo.renderArea = {{0, 0}, sceneSize};
        prepassInfo.layerCount = 1;
        prepassInfo.pDepthAttachment = &depthAttachment;
        vkCmdBeginRendering(cmd, &prepassInfo);
        setArea(sceneSize);
        vkCmdSetDepthWriteEnable(cmd, VK_TRUE);
        vkCmdSetDepthCompareOp(cmd, VK_COMPARE_OP_LESS);
        for (const uint64_t key : drawKeys) {
            if (key >= kInPrepass) {
                drawKey(key, prepassPipelines);
            }
        }
        flushRun();
        vkCmdEndRendering(cmd);
    }

    // ---- Pass 3: ambient occlusion, from that depth.
    if (aoOn()) {
        const ZoneScope aoZone(*this, cmd, frame, kZoneAo);
        transitionImage(cmd, depthImage, depthAspect, VK_IMAGE_LAYOUT_DEPTH_ATTACHMENT_OPTIMAL,
                        VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, kDepthTests,
                        VK_ACCESS_2_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT,
                        VK_PIPELINE_STAGE_2_COMPUTE_SHADER_BIT,
                        VK_ACCESS_2_SHADER_SAMPLED_READ_BIT);
        // Temporal anti-aliasing averages frames with different directions in them,
        // so half as many do for each.
        AmbientOcclusion::Quality quality{.slices = settings.aoSlices, .steps = settings.aoSteps};
        if (taaOn()) {
            quality.slices = (quality.slices + 1) / 2;
            quality.phase = halton(jitterStep + 1, 5);
        }
        ao->record(cmd, view, quality);
        transitionImage(cmd, depthImage, depthAspect, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
                        VK_IMAGE_LAYOUT_DEPTH_ATTACHMENT_OPTIMAL,
                        VK_PIPELINE_STAGE_2_COMPUTE_SHADER_BIT, VK_ACCESS_2_NONE, kDepthTests,
                        kDepthReadWrite);
    } else {
        transitionImage(cmd, depthImage, depthAspect, VK_IMAGE_LAYOUT_DEPTH_ATTACHMENT_OPTIMAL,
                        VK_IMAGE_LAYOUT_DEPTH_ATTACHMENT_OPTIMAL, kDepthTests,
                        VK_ACCESS_2_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT, kDepthTests,
                        kDepthReadWrite);
    }
    ZoneScope sceneZone(*this, cmd, frame, kZoneScene);

    // ---- Pass 4: the scene, from the camera, into the HDR target.
    // Cleared every frame, so UNDEFINED is honest; the source scope covers
    // the previous frame's uses of this shared image (attachment writes, then
    // sampling by the post chain), which makes this the frame-N/N+1 barrier.
    constexpr VkPipelineStageFlags2 kPostReads =
        VK_PIPELINE_STAGE_2_FRAGMENT_SHADER_BIT | VK_PIPELINE_STAGE_2_COMPUTE_SHADER_BIT;
    transitionImage(cmd, hdrImage, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_UNDEFINED,
                    VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,
                    VK_PIPELINE_STAGE_2_COLOR_ATTACHMENT_OUTPUT_BIT | kPostReads,
                    VK_ACCESS_2_COLOR_ATTACHMENT_WRITE_BIT,
                    VK_PIPELINE_STAGE_2_COLOR_ATTACHMENT_OUTPUT_BIT,
                    VK_ACCESS_2_COLOR_ATTACHMENT_WRITE_BIT);

    VkRenderingAttachmentInfo colorAttachment{};
    colorAttachment.sType = VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO;
    colorAttachment.imageView = hdrView;
    colorAttachment.imageLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;
    // The sky pass covers every pixel, so the colour target needs no clear.
    colorAttachment.loadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE;
    colorAttachment.storeOp = VK_ATTACHMENT_STORE_OP_STORE;

    depthAttachment.loadOp = VK_ATTACHMENT_LOAD_OP_LOAD;                  // the prepass's
    depthAttachment.storeOp = taaOn() ? VK_ATTACHMENT_STORE_OP_STORE      // read by pass 5
                                      : VK_ATTACHMENT_STORE_OP_DONT_CARE; // by nobody

    VkRenderingInfo renderingInfo{};
    renderingInfo.sType = VK_STRUCTURE_TYPE_RENDERING_INFO;
    renderingInfo.renderArea = {{0, 0}, sceneSize};
    renderingInfo.layerCount = 1;
    renderingInfo.colorAttachmentCount = 1;
    renderingInfo.pColorAttachments = &colorAttachment;
    renderingInfo.pDepthAttachment = &depthAttachment;

    vkCmdBeginRendering(cmd, &renderingInfo);
    setArea(sceneSize);

    // Sky first (ADR-030): every pixel, no depth — the meshes draw over it.
    vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, skyPipeline);
    boundPipeline = skyPipeline;
    vkCmdDraw(cmd, 3, 1, 0, 0);

    // What the prepass left out first, with an ordinary depth test; then the
    // rest, each pixel only where it is what the prepass saw.
    batches = 0;
    bool compared = false;
    vkCmdSetDepthWriteEnable(cmd, VK_TRUE);
    vkCmdSetDepthCompareOp(cmd, VK_COMPARE_OP_LESS_OR_EQUAL);
    for (const uint64_t key : drawKeys) {
        if (key >= kInPrepass && !compared) {
            flushRun();
            vkCmdSetDepthWriteEnable(cmd, VK_FALSE);
            vkCmdSetDepthCompareOp(cmd, VK_COMPARE_OP_EQUAL);
            compared = true;
        }
        drawKey(key, scenePipelines);
    }
    flushRun();
    sceneZone.end();

    // See-through surfaces over the finished scene, farthest first. They leave the
    // depth alone: temporal anti-aliasing follows what is behind them.
    if (!panes.empty()) {
        const ZoneScope blendedZone(*this, cmd, frame, kZoneBlended);
        vkCmdSetDepthWriteEnable(cmd, VK_FALSE);
        vkCmdSetDepthCompareOp(cmd, VK_COMPARE_OP_LESS_OR_EQUAL);
        for (const auto& [distance, index] : panes) {
            const DrawItem& item = items[index];
            const uint32_t material = materialOf(item);
            const bool skinned = isSkinned(item);
            const VkPipeline pipeline = blendPipelines[skinned ? 1u : 0u];
            if (materialTraits[material].doubleSided) { // its far side first
                draw(index, item.mesh.value, skinned, material, pipeline, VK_CULL_MODE_FRONT_BIT);
                flushRun(); // (the cull mode is no part of a run's key)
            }
            draw(index, item.mesh.value, skinned, material, pipeline, VK_CULL_MODE_BACK_BIT);
            flushRun();
        }
    }
    stats.sceneBatches = batches;
    vkCmdEndRendering(cmd);

    // Scene done: the post chain samples it from here on.
    transitionImage(
        cmd, hdrImage, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,
        VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, VK_PIPELINE_STAGE_2_COLOR_ATTACHMENT_OUTPUT_BIT,
        VK_ACCESS_2_COLOR_ATTACHMENT_WRITE_BIT, kPostReads, VK_ACCESS_2_SHADER_SAMPLED_READ_BIT);

    // ---- Pass 5: temporal anti-aliasing. First what moved by itself, again, for
    // where it was: over the finished depth, so that it covers the light sources
    // and the glove too, and only where they can be seen. Then the resolve.
    size_t picture = 0; // which of the scene and composite sets hold this frame
    if (taaOn()) {
        const ZoneScope aaZone(*this, cmd, frame, kZoneAntiAliasing);
        transitionImage(cmd, depthImage, depthAspect, VK_IMAGE_LAYOUT_DEPTH_ATTACHMENT_OPTIMAL,
                        VK_IMAGE_LAYOUT_DEPTH_ATTACHMENT_OPTIMAL, kDepthTests,
                        VK_ACCESS_2_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT, kDepthTests,
                        kDepthReadWrite);
        transitionImage(cmd, taa->motionImage(), VK_IMAGE_ASPECT_COLOR_BIT,
                        VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,
                        VK_PIPELINE_STAGE_2_COMPUTE_SHADER_BIT, VK_ACCESS_2_NONE,
                        VK_PIPELINE_STAGE_2_COLOR_ATTACHMENT_OUTPUT_BIT,
                        VK_ACCESS_2_COLOR_ATTACHMENT_WRITE_BIT);
        colorAttachment.imageView = taa->motionView();
        colorAttachment.loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR;
        colorAttachment.clearValue.color = {
            {TemporalAa::kNoMotion, TemporalAa::kNoMotion, 0.0f, 0.0f}};
        vkCmdBeginRendering(cmd, &renderingInfo);
        setArea(sceneSize);
        vkCmdSetDepthWriteEnable(cmd, VK_FALSE);
        vkCmdSetDepthCompareOp(cmd, VK_COMPARE_OP_EQUAL);
        for (const uint64_t key : movers) {
            const auto index = static_cast<uint32_t>(key & 0xFFFFFFu);
            const bool skinned = ((key >> 61) & 1u) != 0;
            const auto material = static_cast<uint32_t>((key >> 48) & 0x1FFFu);
            draw(index, items[index].mesh.value, skinned, material,
                 motionPipelines[skinned ? 1u : 0u],
                 materialTraits[material].doubleSided ? VK_CULL_MODE_NONE : VK_CULL_MODE_BACK_BIT);
        }
        flushRun();
        vkCmdEndRendering(cmd);
        transitionImage(
            cmd, taa->motionImage(), VK_IMAGE_ASPECT_COLOR_BIT,
            VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
            VK_PIPELINE_STAGE_2_COLOR_ATTACHMENT_OUTPUT_BIT, VK_ACCESS_2_COLOR_ATTACHMENT_WRITE_BIT,
            VK_PIPELINE_STAGE_2_COMPUTE_SHADER_BIT, VK_ACCESS_2_SHADER_SAMPLED_READ_BIT);
        transitionImage(cmd, depthImage, depthAspect, VK_IMAGE_LAYOUT_DEPTH_ATTACHMENT_OPTIMAL,
                        VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, kDepthTests,
                        VK_ACCESS_2_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT,
                        VK_PIPELINE_STAGE_2_COMPUTE_SHADER_BIT,
                        VK_ACCESS_2_SHADER_SAMPLED_READ_BIT);
        picture = taa->record(cmd, taaView);
    }

    // ---- Pass 6: bloom chain (leaves bloom mip 0 sampleable either way).
    {
        const ZoneScope bloomZone(*this, cmd, frame, kZoneBloom);
        recordBloom(cmd, sceneSets[picture]);
    }
    ZoneScope compositeZone(*this, cmd, frame, kZoneComposite);

    // ---- Pass 7: composite — bloom add, exposure, ACES tone map — into the
    // swapchain image, or with FXAA into an image which that pass then draws
    // there. The UI goes on top, un-tonemapped, in the pass that ends in the
    // swapchain image. The fullscreen triangles overwrite every pixel:
    // UNDEFINED + DONT_CARE.
    const auto fill = [&](VkImage image, VkImageView target, VkExtent2D size,
                          VkPipelineStageFlags2 lastUse, VkPipeline pipeline, VkDescriptorSet set,
                          const PostPush& push, bool withUi) {
        transitionImage(cmd, image, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_UNDEFINED,
                        VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, lastUse, VK_ACCESS_2_NONE,
                        VK_PIPELINE_STAGE_2_COLOR_ATTACHMENT_OUTPUT_BIT,
                        VK_ACCESS_2_COLOR_ATTACHMENT_WRITE_BIT);
        VkRenderingAttachmentInfo attachment{};
        attachment.sType = VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO;
        attachment.imageView = target;
        attachment.imageLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;
        attachment.loadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE;
        attachment.storeOp = VK_ATTACHMENT_STORE_OP_STORE;
        VkRenderingInfo info{};
        info.sType = VK_STRUCTURE_TYPE_RENDERING_INFO;
        info.renderArea = {{0, 0}, size};
        info.layerCount = 1;
        info.colorAttachmentCount = 1;
        info.pColorAttachments = &attachment; // NO depth: see queryVkInfo
        vkCmdBeginRendering(cmd, &info);
        setArea(size);
        vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, pipeline);
        vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, postLayout, 0, 1, &set, 0,
                                nullptr);
        vkCmdPushConstants(cmd, postLayout, VK_SHADER_STAGE_FRAGMENT_BIT, 0, sizeof(PostPush),
                           &push);
        vkCmdDraw(cmd, 3, 1, 0, 0);
        if (withUi && uiHook != nullptr) {
            uiHook->record(cmd); // editor UI draws last, crisp, over the tone-mapped scene
        }
        vkCmdEndRendering(cmd);
    };
    // Every mip of the chain was summed into mip 0; dividing by the count
    // keeps "intensity" meaning the same thing at any window size.
    // A strength below 0 asks for the scene as it is: the ambient occlusion view.
    const float bloomStrength =
        settings.showAo ? -1.0f
                        : bloomIntensity * kBloomGain / static_cast<float>(bloomViews.size());
    const auto texelOf = [this](VkExtent2D size, float sharpening) {
        return glm::vec4(1.0f / static_cast<float>(size.width),
                         1.0f / static_cast<float>(size.height), sharpening, displayPower);
    };
    const PostPush compositePush{
        .params = glm::vec4(glm::vec2(texelOf(bloomExtents[0], 0.0f)), bloomStrength, exposure),
        .source = texelOf(litExtent(), taaOn() && !settings.showAo ? kTaaSharpening : 0.0f),
        // (FXAA reads 8 bits: nothing above white gets that far)
        .display = glm::vec4(
            swapchain->hdr() && !fxaaOn() ? std::max(screen.peak / paperWhite, 1.0f) : 1.0f,
            glitch,
            // The glitch's clock: it only steps, so wrapping every ten minutes does not show.
            glitch > 0.0f || startingEye.x > 0.0f
                ? static_cast<float>(std::fmod(
                      std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch())
                          .count(),
                      600.0))
                : 0.0f,
            static_cast<float>(litExtent().width) / static_cast<float>(litExtent().height)),
        .eye = startingEye};
    const VkExtent2D windowSize = swapchain->extent();
    constexpr VkPipelineStageFlags2 kAttachment = VK_PIPELINE_STAGE_2_COLOR_ATTACHMENT_OUTPUT_BIT;
    if (fxaaOn()) {
        fill(ldr.image, ldr.view, sceneSize, VK_PIPELINE_STAGE_2_FRAGMENT_SHADER_BIT,
             compositeLdrPipeline, compositeSets[picture], compositePush, false);
        transitionImage(
            cmd, ldr.image, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,
            VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, kAttachment,
            VK_ACCESS_2_COLOR_ATTACHMENT_WRITE_BIT, VK_PIPELINE_STAGE_2_FRAGMENT_SHADER_BIT,
            VK_ACCESS_2_SHADER_SAMPLED_READ_BIT);
        fill(swapchain->image(imageIndex), swapchain->view(imageIndex), windowSize, kAttachment,
             fxaaPipeline, ldrSet, {.source = texelOf(sceneSize, kFxaaSharpening)}, true);
    } else {
        fill(swapchain->image(imageIndex), swapchain->view(imageIndex), windowSize, kAttachment,
             compositePipeline, compositeSets[picture], compositePush, true);
    }
    if (shot.state == Shot::State::Asked) {
        if (shot.image.image == VK_NULL_HANDLE) {
            shot.image = vkutil::makeImage(*device, Shot::kSize, kLdrFormat,
                                           VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT |
                                               VK_IMAGE_USAGE_TRANSFER_SRC_BIT);
            shot.buffer = GpuBuffer(*device, VkDeviceSize{Shot::kSize.width} * Shot::kSize.height * 4,
                                    VK_BUFFER_USAGE_TRANSFER_DST_BIT,
                                    VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT |
                                        VK_MEMORY_PROPERTY_HOST_COHERENT_BIT,
                                    VK_MEMORY_PROPERTY_HOST_CACHED_BIT);
        }
        PostPush plain = compositePush;
        plain.display.x = 1.0f;
        fill(shot.image.image, shot.image.view, Shot::kSize, VK_PIPELINE_STAGE_2_TRANSFER_BIT,
             compositeLdrPipeline, compositeSets[picture], plain, false);
        transitionImage(cmd, shot.image.image, VK_IMAGE_ASPECT_COLOR_BIT,
                        VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,
                        VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, kAttachment,
                        VK_ACCESS_2_COLOR_ATTACHMENT_WRITE_BIT, VK_PIPELINE_STAGE_2_TRANSFER_BIT,
                        VK_ACCESS_2_TRANSFER_READ_BIT);
        VkBufferImageCopy region{};
        region.imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1};
        region.imageExtent = {Shot::kSize.width, Shot::kSize.height, 1};
        vkCmdCopyImageToBuffer(cmd, shot.image.image, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                               shot.buffer.handle(), 1, &region);
        VkMemoryBarrier2 toHost{};
        toHost.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER_2;
        toHost.srcStageMask = VK_PIPELINE_STAGE_2_TRANSFER_BIT;
        toHost.srcAccessMask = VK_ACCESS_2_TRANSFER_WRITE_BIT;
        toHost.dstStageMask = VK_PIPELINE_STAGE_2_HOST_BIT;
        toHost.dstAccessMask = VK_ACCESS_2_HOST_READ_BIT;
        VkDependencyInfo dependency{};
        dependency.sType = VK_STRUCTURE_TYPE_DEPENDENCY_INFO;
        dependency.memoryBarrierCount = 1;
        dependency.pMemoryBarriers = &toHost;
        vkCmdPipelineBarrier2(cmd, &dependency);
        shot.state = Shot::State::Copied;
        shot.frame = frame;
    }
    if (swapchain->hdr()) { // paper white to where the system has it, interface included
        transitionImage(
            cmd, swapchain->image(imageIndex), VK_IMAGE_ASPECT_COLOR_BIT,
            VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,
            kAttachment, VK_ACCESS_2_COLOR_ATTACHMENT_WRITE_BIT, kAttachment,
            VK_ACCESS_2_COLOR_ATTACHMENT_READ_BIT | VK_ACCESS_2_COLOR_ATTACHMENT_WRITE_BIT);
        VkRenderingAttachmentInfo attachment{};
        attachment.sType = VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO;
        attachment.imageView = swapchain->view(imageIndex);
        attachment.imageLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;
        attachment.loadOp = VK_ATTACHMENT_LOAD_OP_LOAD;
        attachment.storeOp = VK_ATTACHMENT_STORE_OP_STORE;
        VkRenderingInfo info{};
        info.sType = VK_STRUCTURE_TYPE_RENDERING_INFO;
        info.renderArea = {{0, 0}, windowSize};
        info.layerCount = 1;
        info.colorAttachmentCount = 1;
        info.pColorAttachments = &attachment;
        vkCmdBeginRendering(cmd, &info);
        setArea(windowSize);
        vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, hdrScalePipeline);
        const PostPush push{.params = glm::vec4(paperWhite / 80.0f, 0.0f, 0.0f, 0.0f)};
        vkCmdPushConstants(cmd, postLayout, VK_SHADER_STAGE_FRAGMENT_BIT, 0, sizeof(PostPush),
                           &push);
        vkCmdDraw(cmd, 3, 1, 0, 0);
        vkCmdEndRendering(cmd);
    }
    compositeZone.end();

    // Hand the image to the presentation engine.
    transitionImage(cmd, swapchain->image(imageIndex), VK_IMAGE_ASPECT_COLOR_BIT,
                    VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, swapchain->finalLayout(),
                    VK_PIPELINE_STAGE_2_COLOR_ATTACHMENT_OUTPUT_BIT,
                    VK_ACCESS_2_COLOR_ATTACHMENT_WRITE_BIT, VK_PIPELINE_STAGE_2_BOTTOM_OF_PIPE_BIT,
                    VK_ACCESS_2_NONE);

    if (timestampPool != VK_NULL_HANDLE) {
        vkCmdWriteTimestamp(cmd, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, timestampPool,
                            firstQuery + 1);
    }
    vkEndCommandBuffer(cmd);
}

RenderSettings RenderSettings::preset(GraphicsTier tier) {
    switch (tier) {
    case GraphicsTier::Low:
        return {.tier = tier,
                .anisotropy = 4.0f,
                .shadowMapSize = 1024,
                .aoSlices = 1,
                .aoSteps = 5,
                .aoHalfSize = true,
                .lampShadows = 0,
                .antiAliasing = AntiAliasing::Fxaa,
                .renderScale = 0.67f};
    case GraphicsTier::Medium:
        return {.tier = tier,
                .anisotropy = 8.0f,
                .shadowMapSize = 2048,
                .aoSlices = 2,
                .aoSteps = 6,
                .aoHalfSize = true,
                .lampShadows = 2,
                .antiAliasing = AntiAliasing::Taa,
                .renderScale = 0.8f};
    case GraphicsTier::High:
        break;
    }
    return {.tier = GraphicsTier::High,
            .anisotropy = 16.0f,
            .shadowMapSize = 2048,
            .aoSlices = 2,
            .aoSteps = 4,
            .aoHalfSize = false,
            .lampShadows = 6,
            .antiAliasing = AntiAliasing::Taa,
            .renderScale = 1.0f};
}

void Renderer::Impl::clampSettings() {
    const DeviceCaps& caps = device->caps();
    const float maxAniso = caps.samplerAnisotropy ? caps.limits.maxSamplerAnisotropy : 1.0f;
    settings.anisotropy = std::clamp(settings.anisotropy, 1.0f, std::max(maxAniso, 1.0f));
    settings.shadowMapSize =
        std::clamp(settings.shadowMapSize, 256u, std::min(caps.limits.maxImageDimension2D, 8192u));
    settings.aoSlices = std::min(settings.aoSlices, 16u);
    settings.aoSteps = std::clamp(settings.aoSteps, 1u, 16u);
    settings.lampShadows =
        std::min({settings.lampShadows, static_cast<uint32_t>(Renderer::kMaxPointLights),
                  caps.limits.maxImageDimension2D / LampShadows::kTile});
    settings.renderScale = std::clamp(settings.renderScale, 0.5f, 1.0f);
}

GraphicsTier Renderer::recommendedTier() const {
    return m_impl->device->caps().discrete ? GraphicsTier::High : GraphicsTier::Low;
}

void Renderer::setRenderSettings(const RenderSettings& wanted) {
    Impl& impl = *m_impl;
    const RenderSettings old = impl.settings;
    impl.settings = wanted;
    impl.clampSettings();
    const bool resolution = impl.settings.renderScale != old.renderScale ||
                            impl.settings.antiAliasing != old.antiAliasing;
    const bool sampler = impl.settings.anisotropy != old.anisotropy || resolution; // (mip bias)
    const bool shadow = impl.settings.shadowMapSize != old.shadowMapSize;
    const bool ao = (impl.settings.aoSlices > 0) != (old.aoSlices > 0) ||
                    impl.settings.aoHalfSize != old.aoHalfSize;
    const bool lampShadows = impl.settings.lampShadows != old.lampShadows;
    if (sampler || shadow || ao || resolution || lampShadows) {
        impl.device->waitIdle(); // in-flight frames read them
    }
    if (sampler) {
        vkDestroySampler(impl.device->device(), impl.materialSampler, nullptr);
        impl.createMaterialSampler();
        impl.writeTextureSlots(0, kMaxTextures);
    }
    if (shadow) {
        impl.destroyShadowImage();
        impl.createShadowImage();
    }
    if (lampShadows) {
        impl.lamps->resize(impl.settings.lampShadows);
    }
    if (shadow || lampShadows) {
        impl.writeShadowDescriptors();
    }
    if (impl.swapchain) { // (without one, its rebuild makes these)
        if (resolution) {
            impl.destroyPostTargets();
            impl.destroyDepthResources();
            impl.createDepthResources();
            impl.createPostTargets(); // the ambient occlusion's too
        } else if (ao) {
            impl.createAoTargets();
        }
    }
    FORGE_INFO("render settings: tier {}, anisotropy {}x, shadow maps {}, lamps with shadows {}, "
               "ambient occlusion {}, anti-aliasing {}, render scale {:.2f}",
               impl.settings.tier == GraphicsTier::High     ? "high"
               : impl.settings.tier == GraphicsTier::Medium ? "medium"
                                                            : "low",
               impl.settings.anisotropy, impl.settings.shadowMapSize, impl.settings.lampShadows,
               !impl.aoOn()               ? "off"
               : impl.settings.aoHalfSize ? "at half size"
                                          : "at full size",
               impl.taaOn()    ? "taa"
               : impl.fxaaOn() ? "fxaa"
                               : "off",
               impl.settings.renderScale);
}

// The driver validates cache data itself; checking the header first keeps a
// cache from another GPU or driver from being handed over at all.
void Renderer::Impl::loadPipelineCache() {
    std::vector<char> data;
    if (!pipelineCachePath.empty()) {
        std::ifstream in(pipelineCachePath, std::ios::binary);
        data.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    }
    if (!data.empty()) {
        VkPhysicalDeviceProperties props{};
        vkGetPhysicalDeviceProperties(device->physical(), &props);
        VkPipelineCacheHeaderVersionOne header{};
        bool usable = data.size() >= sizeof(header);
        if (usable) {
            std::memcpy(&header, data.data(), sizeof(header));
            usable =
                header.headerSize >= sizeof(header) &&
                header.headerVersion == VK_PIPELINE_CACHE_HEADER_VERSION_ONE &&
                header.vendorID == props.vendorID && header.deviceID == props.deviceID &&
                std::memcmp(header.pipelineCacheUUID, props.pipelineCacheUUID, VK_UUID_SIZE) == 0;
        }
        if (!usable) {
            FORGE_INFO("pipeline cache {}: from another GPU or driver, ignored", pipelineCachePath);
            data.clear();
        }
    }
    VkPipelineCacheCreateInfo info{};
    info.sType = VK_STRUCTURE_TYPE_PIPELINE_CACHE_CREATE_INFO;
    info.initialDataSize = data.size();
    info.pInitialData = data.empty() ? nullptr : data.data();
    if (vkCreatePipelineCache(device->device(), &info, nullptr, &pipelineCache) != VK_SUCCESS) {
        pipelineCache = VK_NULL_HANDLE; // only costs startup time
    } else if (!data.empty()) {
        FORGE_INFO("pipeline cache: loaded {} bytes from {}", data.size(), pipelineCachePath);
    }
}

// Temp file then rename: a killed process never leaves half a cache.
void Renderer::Impl::savePipelineCache() const {
    if (pipelineCache == VK_NULL_HANDLE || pipelineCachePath.empty()) {
        return;
    }
    size_t size = 0;
    if (vkGetPipelineCacheData(device->device(), pipelineCache, &size, nullptr) != VK_SUCCESS ||
        size == 0) {
        return;
    }
    std::vector<char> data(size);
    if (vkGetPipelineCacheData(device->device(), pipelineCache, &size, data.data()) != VK_SUCCESS) {
        return;
    }
    const std::string tmp = pipelineCachePath + ".tmp";
    bool written = false;
    {
        std::ofstream out(tmp, std::ios::binary | std::ios::trunc);
        out.write(data.data(), static_cast<std::streamsize>(size));
        out.close();
        written = !out.fail();
    }
    std::error_code ec;
    if (written) {
        std::filesystem::rename(tmp, pipelineCachePath, ec);
    }
    if (!written || ec) {
        std::filesystem::remove(tmp, ec);
        FORGE_WARN("pipeline cache: could not write {}", pipelineCachePath);
        return;
    }
    FORGE_INFO("pipeline cache: saved {} bytes to {}", size, pipelineCachePath);
}

namespace {

// Block-compressed textures need the feature and the three formats used.
bool supportsBlockTextures(const VulkanDevice& device) {
    constexpr VkFormatFeatureFlags kNeeded = VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT |
                                             VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT |
                                             VK_FORMAT_FEATURE_TRANSFER_DST_BIT;
    bool all = device.caps().textureCompressionBC;
    for (const VkFormat format :
         {VK_FORMAT_BC7_SRGB_BLOCK, VK_FORMAT_BC7_UNORM_BLOCK, VK_FORMAT_BC5_UNORM_BLOCK}) {
        VkFormatProperties properties{};
        vkGetPhysicalDeviceFormatProperties(device.physical(), format, &properties);
        all = all && (properties.optimalTilingFeatures & kNeeded) == kNeeded;
    }
    return all;
}

} // namespace

Renderer::Renderer(Window& window, VulkanContext& context, const RendererConfig& config)
    : m_impl(std::make_unique<Impl>(window, context)) {
    // GLFW picks the right platform surface extension (win32/xlib/wayland/…)
    // so we don't ifdef per OS.
    if (glfwCreateWindowSurface(context.instance(), window.nativeHandle(), nullptr,
                                &m_impl->surface) != VK_SUCCESS) {
        throw std::runtime_error("glfwCreateWindowSurface failed");
    }
    m_impl->device =
        std::make_unique<VulkanDevice>(context.instance(), m_impl->surface, config.preferGpu);
    m_impl->settings = RenderSettings::preset(recommendedTier());
    m_impl->clampSettings();
    m_impl->pipelineCachePath = config.pipelineCachePath;
    m_impl->loadPipelineCache();
    m_impl->textureCachePath = config.textureCachePath;
    m_impl->blockCompression = config.compressTextures && supportsBlockTextures(*m_impl->device);
    FORGE_INFO("textures: {}", m_impl->blockCompression ? "BC7/BC5" : "RGBA8");

    const VkExtent2D extent = framebufferExtent(window);
    m_impl->screen = queryDisplayHdr(window.nativeHandle());
    m_impl->screen.peak = std::max(m_impl->screen.peak, config.hdrPeak);
    m_impl->wantHdr =
        config.hdr == HdrUse::Force || (config.hdr == HdrUse::Auto && m_impl->screen.on);
    m_impl->swapchain = std::make_unique<VulkanSwapchain>(
        *m_impl->device, window.nativeHandle(), m_impl->surface, extent.width, extent.height, true,
        m_impl->wantHdr);
    FORGE_INFO("screen: HDR {} in the system, white {:.0f} nits, peak {:.0f} nits; picture in {}",
               m_impl->screen.on ? "on" : "off", m_impl->screen.white, m_impl->screen.peak,
               m_impl->swapchain->hdr() ? "HDR" : "SDR");
    m_impl->swapchainFor = extent;
    m_impl->createDepthResources();
    m_impl->createFrameObjects(); // command pool first: texture upload needs it
    {                             // ADR-036: GPU timestamps, when the graphics queue has them
        uint32_t familyCount = 0;
        vkGetPhysicalDeviceQueueFamilyProperties(m_impl->device->physical(), &familyCount, nullptr);
        std::vector<VkQueueFamilyProperties> families(familyCount);
        vkGetPhysicalDeviceQueueFamilyProperties(m_impl->device->physical(), &familyCount,
                                                 families.data());
        VkPhysicalDeviceProperties props{};
        vkGetPhysicalDeviceProperties(m_impl->device->physical(), &props);
        const uint32_t bits = m_impl->device->graphicsFamily() < familyCount
                                  ? families[m_impl->device->graphicsFamily()].timestampValidBits
                                  : 0u;
        if (bits > 0 && props.limits.timestampPeriod > 0.0f) {
            VkQueryPoolCreateInfo queryInfo{};
            queryInfo.sType = VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO;
            queryInfo.queryType = VK_QUERY_TYPE_TIMESTAMP;
            queryInfo.queryCount = kFramesInFlight * kQueriesPerFrame;
            if (vkCreateQueryPool(m_impl->device->device(), &queryInfo, nullptr,
                                  &m_impl->timestampPool) != VK_SUCCESS) {
                m_impl->timestampPool = VK_NULL_HANDLE; // overlay shows no GPU time
            }
            m_impl->timestampPeriodNs = props.limits.timestampPeriod;
            m_impl->timestampMask = bits >= 64 ? ~0ull : ((1ull << bits) - 1ull);
        }
    }
    m_impl->createShadowImage();
    m_impl->lamps = std::make_unique<LampShadows>(*m_impl->device);
    m_impl->lamps->resize(m_impl->settings.lampShadows);
    m_impl->createShadowSampler();
    m_impl->createMaterialSampler(); // before any texture slot is written
    m_impl->createDescriptors();
    m_impl->createPipelineLayout();
    for (const bool skinned : {false, true}) {
        for (const bool cutout : {false, true}) {
            const size_t at = Impl::variant(skinned, cutout);
            m_impl->prepassPipelines[at] =
                m_impl->makeScenePipeline(Impl::MeshPass::Depth, skinned, cutout);
            m_impl->scenePipelines[at] =
                m_impl->makeScenePipeline(Impl::MeshPass::Shaded, skinned, cutout);
            m_impl->shadowPipelines[at] = m_impl->makeShadowPipeline(false, skinned, cutout);
            m_impl->lampPipelines[at] = m_impl->makeShadowPipeline(true, skinned, cutout);
        }
        m_impl->motionPipelines[skinned ? 1u : 0u] =
            m_impl->makeScenePipeline(Impl::MeshPass::Motion, skinned, false);
        m_impl->blendPipelines[skinned ? 1u : 0u] =
            m_impl->makeScenePipeline(Impl::MeshPass::Blended, skinned, false);
    }
    m_impl->skyPipeline = m_impl->makeSkyPipeline();
    m_impl->createPostResources();
    if (m_impl->device->caps().storageFormats) {
        m_impl->ao = std::make_unique<AmbientOcclusion>(*m_impl->device, m_impl->pipelineCache);
    } else {
        FORGE_WARN("ambient occlusion off: this GPU cannot write R8 and RG16F images from shaders");
    }
    m_impl->taa = std::make_unique<TemporalAa>(*m_impl->device, m_impl->pipelineCache);
    // Texture 0 = the built-in checker placeholder (ADR-013), created through
    // the same public path every real asset uses.
    const TextureHandle checker = addTexture(256, 256, makeCheckerTexels(256, 32));
    (void)checker; // handle 0 by construction; defaultTexture() documents it
    // Texture 1 = plain white (ADR-030): untextured materials and the
    // texture-table-full fallback. whiteTexture() documents it.
    constexpr uint8_t kWhite[4] = {255, 255, 255, 255};
    const TextureHandle white = addTexture(1, 1, kWhite);
    (void)white;
    // Texture 2 = a flat normal map (ADR-038): "no normal map" in a material.
    constexpr uint8_t kFlatNormal[4] = {128, 128, 255, 255};
    const TextureHandle flatNormal = addTexture(1, 1, kFlatNormal, TextureKind::Normal);
    (void)flatNormal;
    m_impl->createPostTargets(); // after white, which stands in for missing AO
    FORGE_INFO("renderer ready: dynamic rendering, depth {}, {} frames in flight, "
               "{} x {}x{} shadow cascades to {} m, RGBA16F HDR scene + {}-mip bloom + "
               "ACES composite, checker placeholder as texture 0",
               m_impl->depthFormat == VK_FORMAT_D32_SFLOAT ? "D32_SFLOAT" : "D+S fallback",
               kFramesInFlight, kShadowCascades, m_impl->settings.shadowMapSize,
               m_impl->settings.shadowMapSize, kShadowFar, m_impl->bloomViews.size());
}

Renderer::~Renderer() {
    const VkDevice dev = m_impl->device ? m_impl->device->device() : VK_NULL_HANDLE;
    if (dev != VK_NULL_HANDLE) {
        m_impl->device->waitIdle(); // never destroy what the GPU still reads
        m_impl->cooker.reset();
        for (const VkSemaphore s : m_impl->renderFinished) {
            vkDestroySemaphore(dev, s, nullptr);
        }
        for (uint32_t i = 0; i < kFramesInFlight; ++i) {
            vkDestroySemaphore(dev, m_impl->imageAvailable[i], nullptr);
            vkDestroyFence(dev, m_impl->inFlight[i], nullptr);
        }
        vkDestroyCommandPool(dev, m_impl->commandPool, nullptr);
        if (m_impl->timestampPool != VK_NULL_HANDLE) {
            vkDestroyQueryPool(dev, m_impl->timestampPool, nullptr);
        }
        for (const auto* pipelines : {&m_impl->prepassPipelines, &m_impl->scenePipelines,
                                      &m_impl->shadowPipelines, &m_impl->lampPipelines}) {
            for (const VkPipeline pipeline : *pipelines) {
                vkDestroyPipeline(dev, pipeline, nullptr);
            }
        }
        for (const auto* pipelines : {&m_impl->motionPipelines, &m_impl->blendPipelines}) {
            for (const VkPipeline pipeline : *pipelines) {
                vkDestroyPipeline(dev, pipeline, nullptr);
            }
        }
        vkDestroyPipeline(dev, m_impl->skyPipeline, nullptr);
        m_impl->destroyPostTargets();
        m_impl->ao.reset();
        m_impl->taa.reset();
        m_impl->lamps.reset();
        m_impl->destroyPostResources();
        vkDestroyPipelineLayout(dev, m_impl->pipelineLayout, nullptr);
        vkDestroyDescriptorPool(dev, m_impl->descriptorPool, nullptr); // frees ALL sets
        vkDestroyDescriptorSetLayout(dev, m_impl->frameSetLayout, nullptr);
        vkDestroyDescriptorSetLayout(dev, m_impl->textureSetLayout, nullptr);
        vkDestroySampler(dev, m_impl->shadowSampler, nullptr);
        vkDestroySampler(dev, m_impl->materialSampler, nullptr);
        m_impl->destroyShadowImage();
        m_impl->savePipelineCache();
        vkDestroyPipelineCache(dev, m_impl->pipelineCache, nullptr);
        m_impl->textures.clear(); // VulkanTextures need the device alive
        m_impl->sharedMeshes.clear();
        m_impl->meshes.clear();   // ditto for their GpuBuffers
        for (auto& ubo : m_impl->frameUbos) {
            ubo = GpuBuffer{};
        }
        for (auto* perFrame :
             {&m_impl->jointBuffers, &m_impl->instanceBuffers, &m_impl->drawRefBuffers}) {
            for (GpuBuffer& buffer : *perFrame) {
                buffer = GpuBuffer{};
            }
        }
        m_impl->materialBuffer = GpuBuffer{};
        m_impl->destroyDepthResources();
    }
    m_impl->swapchain.reset(); // strict reverse order: swapchain, device, surface
    m_impl->device.reset();
    if (m_impl->surface != VK_NULL_HANDLE) {
        vkDestroySurfaceKHR(m_impl->context.instance(), m_impl->surface, nullptr);
    }
}

// Shared by addMesh and updateMesh: build buffers via staging, in GPU-local
// memory while it lasts.
namespace {
// Bounding sphere for shadow-caster culling (ADR-033): the AABB's centre and the farthest
// vertex from it - loose but cheap, and conservative.
glm::vec4 boundsOf(std::span<const Vertex> vertices) {
    if (vertices.empty()) {
        return {0.0f, 0.0f, 0.0f, -1.0f};
    }
    glm::vec3 lo = vertices.front().position;
    glm::vec3 hi = lo;
    for (const Vertex& v : vertices) {
        lo = glm::min(lo, v.position);
        hi = glm::max(hi, v.position);
    }
    const glm::vec3 center = 0.5f * (lo + hi);
    float radiusSq = 0.0f;
    for (const Vertex& v : vertices) {
        const glm::vec3 d = v.position - center;
        radiusSq = std::max(radiusSq, glm::dot(d, d));
    }
    return {center, std::sqrt(radiusSq)};
}
} // namespace

void Renderer::Impl::buildMeshEntry(std::span<const Vertex> vertices,
                                    std::span<const uint32_t> indices,
                                    std::span<const SkinVertex> skin, MeshEntry& out) const {
    const VkDeviceSize vertexBytes = vertices.size_bytes();
    const VkDeviceSize indexBytes = indices.size_bytes();
    out.vertexBuffer = GpuBuffer(
        *device, vertexBytes, VK_BUFFER_USAGE_TRANSFER_DST_BIT | VK_BUFFER_USAGE_VERTEX_BUFFER_BIT,
        0, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
    out.indexBuffer = GpuBuffer(*device, indexBytes,
                                VK_BUFFER_USAGE_TRANSFER_DST_BIT | VK_BUFFER_USAGE_INDEX_BUFFER_BIT,
                                0, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
    uploadToBuffer(*device, commandPool, out.vertexBuffer.handle(), vertices.data(), vertexBytes);
    uploadToBuffer(*device, commandPool, out.indexBuffer.handle(), indices.data(), indexBytes);
    out.indexCount = static_cast<uint32_t>(indices.size());
    out.bounds = boundsOf(vertices);
    out.skinBuffer = GpuBuffer{};
    out.jointSpan = 0;
    if (!skin.empty()) {
        if (skin.size() != vertices.size()) {
            throw std::runtime_error("skinned mesh: skin stream must match the vertex count");
        }
        out.skinBuffer =
            GpuBuffer(*device, skin.size_bytes(),
                      VK_BUFFER_USAGE_TRANSFER_DST_BIT | VK_BUFFER_USAGE_VERTEX_BUFFER_BIT, 0,
                      VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
        uploadToBuffer(*device, commandPool, out.skinBuffer.handle(), skin.data(),
                       skin.size_bytes());
        for (const SkinVertex& v : skin) {
            for (const uint16_t joint : v.joints) {
                out.jointSpan = std::max(out.jointSpan, static_cast<uint32_t>(joint) + 1u);
            }
        }
    }
}

MeshHandle Renderer::addMesh(std::span<const Vertex> vertices, std::span<const uint32_t> indices) {
    Impl& impl = *m_impl;
    Impl::MeshEntry entry;
    impl.buildMeshEntry(vertices, indices, {}, entry);
    impl.meshes.push_back(std::move(entry));
    const auto handle = static_cast<uint32_t>(impl.meshes.size() - 1);
    FORGE_INFO("mesh[{}] uploaded: {} vertices, {} indices ({} KiB on GPU)", handle,
               vertices.size(), indices.size(),
               (vertices.size_bytes() + indices.size_bytes() + 1023) / 1024);
    return {handle};
}

std::vector<MeshHandle> Renderer::addMeshes(std::span<const MeshData> meshes) {
    Impl& impl = *m_impl;
    std::vector<Vertex> vertices;
    std::vector<uint32_t> indices;
    std::vector<MeshHandle> handles;
    for (const MeshData& mesh : meshes) {
        Impl::MeshEntry entry;
        entry.shared = static_cast<uint32_t>(impl.sharedMeshes.size()) + 1;
        entry.firstIndex = static_cast<uint32_t>(indices.size());
        entry.firstVertex = static_cast<int32_t>(vertices.size());
        entry.indexCount = static_cast<uint32_t>(mesh.indices.size());
        entry.bounds = boundsOf(mesh.vertices);
        vertices.insert(vertices.end(), mesh.vertices.begin(), mesh.vertices.end());
        indices.insert(indices.end(), mesh.indices.begin(), mesh.indices.end());
        impl.meshes.push_back(std::move(entry));
        handles.push_back({static_cast<uint32_t>(impl.meshes.size() - 1)});
    }
    const VkDeviceSize vertexBytes = vertices.size() * sizeof(Vertex);
    const VkDeviceSize indexBytes = indices.size() * sizeof(uint32_t);
    if (vertexBytes == 0 || indexBytes == 0) {
        return handles;
    }
    auto& [vertexBuffer, indexBuffer] = impl.sharedMeshes.emplace_back();
    vertexBuffer = GpuBuffer(*impl.device, vertexBytes,
                             VK_BUFFER_USAGE_TRANSFER_DST_BIT | VK_BUFFER_USAGE_VERTEX_BUFFER_BIT, 0,
                             VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
    indexBuffer = GpuBuffer(*impl.device, indexBytes,
                            VK_BUFFER_USAGE_TRANSFER_DST_BIT | VK_BUFFER_USAGE_INDEX_BUFFER_BIT, 0,
                            VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
    uploadToBuffer(*impl.device, impl.commandPool, vertexBuffer.handle(), vertices.data(),
                   vertexBytes);
    uploadToBuffer(*impl.device, impl.commandPool, indexBuffer.handle(), indices.data(), indexBytes);
    FORGE_INFO("{} meshes uploaded together: {} vertices, {} indices ({} MiB on GPU)", meshes.size(),
               vertices.size(), indices.size(), (vertexBytes + indexBytes) >> 20);
    return handles;
}

MeshHandle Renderer::addSkinnedMesh(std::span<const Vertex> vertices,
                                    std::span<const uint32_t> indices,
                                    std::span<const SkinVertex> skin) {
    Impl& impl = *m_impl;
    Impl::MeshEntry entry;
    impl.buildMeshEntry(vertices, indices, skin, entry);
    impl.meshes.push_back(std::move(entry));
    const auto handle = static_cast<uint32_t>(impl.meshes.size() - 1);
    FORGE_INFO("mesh[{}] uploaded (skinned, {} joints): {} vertices, {} indices", handle,
               impl.meshes.back().jointSpan, vertices.size(), indices.size());
    return {handle};
}

void Renderer::updateMesh(MeshHandle handle, std::span<const Vertex> vertices,
                          std::span<const uint32_t> indices) {
    Impl& impl = *m_impl;
    impl.device->waitIdle(); // in-flight frames may still read the old buffers
    impl.buildMeshEntry(vertices, indices, {}, impl.meshes.at(handle.value));
    FORGE_INFO("mesh[{}] hot-reloaded: {} vertices, {} indices", handle.value, vertices.size(),
               indices.size());
}

// Full table: degrade, never throw (a model pack must not kill a frame).
// Handles 0 and 1 are created in the constructor, so the fallback exists.
bool Renderer::Impl::tableFull() {
    if (textures.size() < kMaxTextures) {
        return false;
    }
    if (!textureCapWarned) {
        textureCapWarned = true;
        FORGE_WARN("texture table full ({} textures): further textures draw as white",
                   kMaxTextures);
    }
    return true;
}

// The next handle, with its implicit material: this texture as authored, with
// the surface every draw had before materials existed (ADR-033's defaults).
uint32_t Renderer::Impl::addTextureEntry(std::unique_ptr<VulkanTexture> texture) {
    const auto handle = static_cast<uint32_t>(textures.size());
    GpuMaterial material;
    material.params =
        glm::vec4(DrawItem::kDefaultRoughness, DrawItem::kDefaultMetallic, 1.0f, 0.0f);
    constexpr uint32_t kWhite = Renderer::whiteTexture().value;
    material.tex = glm::uvec4(handle, kWhite, kWhite, kWhite);
    TextureEntry entry;
    entry.texture = std::move(texture);
    entry.material = materialCount;
    writeMaterial(entry.material, material, false);
    textures.push_back(std::move(entry));
    return handle;
}

TextureHandle Renderer::addTexture(uint32_t width, uint32_t height, std::span<const uint8_t> rgba,
                                   TextureKind kind, float alphaCutoff) {
    Impl& impl = *m_impl;
    if (impl.tableFull()) {
        return whiteTexture();
    }
    const uint32_t handle = impl.addTextureEntry(std::make_unique<VulkanTexture>(
        *impl.device, impl.commandPool, width, height, rgba, kind, alphaCutoff));
    // The upload above ended in a queue wait, so no frame is using the set.
    // Texture 0 fills the whole array: see writeTextureSlots.
    impl.writeTextureSlots(handle, handle == 0 ? kMaxTextures : 1u);
    FORGE_INFO("texture[{}] uploaded: {}x{}", handle, width, height);
    return {handle};
}

TextureHandle Renderer::addImageTexture(assets::ImageData image, std::string name, TextureKind kind,
                                        float alphaCutoff, bool halve) {
    Impl& impl = *m_impl;
    if (impl.tableFull()) {
        return whiteTexture();
    }
    assets::CookOptions options;
    options.kind = kind;
    options.alphaCutoff = alphaCutoff;
    options.halve = halve;
    options.compress = impl.blockCompression;
    options.cacheDir = impl.textureCachePath;
    if (!impl.blockCompression) { // RGBA8, made and uploaded here
        try {
            const assets::CookedTexture cooked =
                assets::cookTexture(std::move(image), name, options);
            return addTexture(cooked.width, cooked.height, cooked.data, kind, alphaCutoff);
        } catch (const std::exception& e) {
            FORGE_WARN("texture {}: {}", name, e.what());
            return kind == TextureKind::Normal ? flatNormalTexture() : whiteTexture();
        }
    }
    if (!impl.cooker) {
        impl.cooker = std::make_unique<assets::TextureCooker>();
    }
    const uint32_t handle = impl.addTextureEntry(nullptr);
    impl.pendingTextures.push_back(
        {handle, kind, alphaCutoff,
         impl.cooker->submit(std::move(image), std::move(name), std::move(options))});
    return {handle};
}

// Waits for the cooked textures and uploads them, many to a submit.
void Renderer::Impl::finishTextures() {
    if (pendingTextures.empty()) {
        return;
    }
    constexpr size_t kStagingPerSubmit = size_t{32} << 20;
    const auto start = std::chrono::steady_clock::now();
    VkCommandBuffer cmd = VK_NULL_HANDLE;
    std::vector<GpuBuffer> staging;
    size_t staged = 0;
    const auto submit = [&] {
        if (cmd != VK_NULL_HANDLE) {
            endOneShot(*device, commandPool, cmd);
            cmd = VK_NULL_HANDLE;
            staging.clear();
            staged = 0;
        }
    };
    uint32_t cached = 0;
    uint64_t bytes = 0;
    for (PendingTexture& pending : pendingTextures) {
        std::unique_ptr<VulkanTexture>& texture = textures[pending.handle].texture;
        assets::CookedTexture cooked;
        try {
            cooked = pending.job.get();
        } catch (const std::exception& e) {
            FORGE_WARN("texture[{}]: {}", pending.handle, e.what());
            const bool normal = pending.kind == TextureKind::Normal;
            const std::array<uint8_t, 4> texel = normal
                                                     ? std::array<uint8_t, 4>{128, 128, 255, 255}
                                                     : std::array<uint8_t, 4>{255, 255, 255, 255};
            texture = std::make_unique<VulkanTexture>(*device, commandPool, 1, 1, texel,
                                                      pending.kind, 0.0f);
            continue;
        }
        cached += cooked.fromCache ? 1u : 0u;
        if (cooked.format == assets::TexelFormat::Rgba8) { // small: the plain path
            texture =
                std::make_unique<VulkanTexture>(*device, commandPool, cooked.width, cooked.height,
                                                cooked.data, pending.kind, pending.alphaCutoff);
        } else {
            if (cmd == VK_NULL_HANDLE) {
                cmd = beginOneShot(*device, commandPool);
            }
            GpuBuffer& buffer = staging.emplace_back(
                *device, cooked.data.size(), VK_BUFFER_USAGE_TRANSFER_SRC_BIT,
                VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
            buffer.writeBytes(cooked.data.data(), cooked.data.size());
            texture = std::make_unique<VulkanTexture>(*device, cooked, pending.kind, cmd,
                                                      buffer.handle());
            staged += cooked.data.size();
            if (staged >= kStagingPerSubmit) {
                submit();
            }
        }
        bytes += texture->bytes();
    }
    submit();
    device->waitIdle(); // frames in flight read the set
    for (const PendingTexture& pending : pendingTextures) {
        writeTextureSlots(pending.handle, 1);
    }
    const std::chrono::duration<double> took = std::chrono::steady_clock::now() - start;
    FORGE_INFO("textures: {} loaded ({} from the cache), {:.1f} MiB, waited {:.2f} s",
               pendingTextures.size(), cached, static_cast<double>(bytes) / (1024.0 * 1024.0),
               took.count());
    pendingTextures.clear();
}

uint64_t Renderer::textureBytes() const {
    m_impl->finishTextures();
    uint64_t total = 0;
    for (const Impl::TextureEntry& entry : m_impl->textures) {
        total += entry.texture->bytes();
    }
    return total;
}

namespace {

// Handles that do not exist (a full table, a stale value) draw as white.
GpuMaterial packMaterial(const MaterialDesc& desc, size_t textureCount) {
    const auto slot = [&](TextureHandle texture) {
        return texture.value < textureCount ? texture.value : Renderer::whiteTexture().value;
    };
    constexpr uint32_t kWhite = Renderer::whiteTexture().value;
    GpuMaterial out;
    out.baseColor = glm::vec4(desc.baseColorFactor, 0.0f);
    if (slot(desc.baseColor) != kWhite && desc.opacity >= 1.0f) { // (no map: nothing to test)
        out.baseColor.a = std::max(desc.alphaCutoff, 0.0f);
    }
    out.params = glm::vec4(desc.roughness, desc.metallic, desc.normalScale, desc.occlusionStrength);
    // (At exactly 1 it is opaque, whatever its map's alpha says.)
    const bool blended = desc.opacity < 1.0f;
    out.emissive = glm::vec4(desc.emissiveFactor, blended ? std::max(desc.opacity, 0.0f) : 1.0f);
    out.uv = glm::vec4(desc.uvScale, 0.0f, 0.0f);
    out.tex =
        glm::uvec4(slot(desc.baseColor), slot(desc.normal), slot(desc.orm), slot(desc.emissive));
    // A normal map that fell back to white is no normal map.
    const bool normalMap = out.tex.y != Renderer::flatNormalTexture().value && out.tex.y != kWhite;
    using Back = MaterialDesc::BackNormal;
    const bool flip = desc.backNormal == Back::Flip ||
                      (desc.backNormal == Back::Auto && desc.alphaCutoff <= 0.0f);
    out.flags.x = (desc.mapping == MaterialDesc::Mapping::Box ? kMatBox : 0u) |
                  (desc.mapping == MaterialDesc::Mapping::Triplanar ? kMatTriplanar : 0u) |
                  (normalMap ? kMatNormalMap : 0u) | (out.tex.z != kWhite ? kMatOrmMap : 0u) |
                  (out.tex.w != kWhite ? kMatEmissiveMap : 0u) |
                  (desc.doubleSided && flip ? kMatFlipBack : 0u) |
                  (desc.macro > 0.0f ? kMatMacro : 0u) | (desc.noRepeat ? kMatNoRepeat : 0u) |
                  (desc.sheet > 1 ? kMatSheet : 0u) | (desc.sway > 0.0f ? kMatSway : 0u);
    out.flags.w = desc.sway > 0.0f ? std::bit_cast<uint32_t>(desc.sway) : desc.sheet;
    if (desc.ground[0].valid() && desc.ground[1].valid() && desc.ground[2].valid() &&
        desc.ground[3].valid()) { // tex then names materials, not textures
        out.flags.x = kMatGround | kMatNormalMap | kMatOrmMap;
        out.tex = {desc.ground[0].value, desc.ground[1].value, desc.ground[2].value,
                   desc.ground[3].value};
        out.params = {desc.roughness, 0.0f, 1.0f, 1.0f};
    }
    // Light, dark and back is two cells of the noise: cells are half of macroTile.
    out.flags.y = glm::packHalf2x16(
        glm::vec2(std::clamp(desc.macro, 0.0f, 1.0f), 2.0f / std::max(desc.macroTile, 0.1f)));
    out.flags.z = blended && desc.rim > 0.0f ? std::bit_cast<uint32_t>(desc.rim) : 0u;
    return out;
}

} // namespace

MaterialHandle Renderer::addMaterial(const MaterialDesc& desc) {
    Impl& impl = *m_impl;
    if (impl.namedMaterials >= kMaxMaterials - kMaxTextures) {
        if (!impl.materialCapWarned) {
            impl.materialCapWarned = true;
            FORGE_WARN("material table full ({}): further materials are ignored",
                       impl.namedMaterials);
        }
        return {};
    }
    ++impl.namedMaterials;
    const MaterialHandle handle{impl.materialCount};
    impl.writeMaterial(handle.value, packMaterial(desc, impl.textures.size()), desc.doubleSided);
    return handle;
}

void Renderer::updateMaterial(MaterialHandle handle, const MaterialDesc& desc) {
    Impl& impl = *m_impl;
    if (handle.value >= impl.materialCount) {
        return;
    }
    impl.device->waitIdle(); // one copy of the table: in-flight frames read it
    impl.writeMaterial(handle.value, packMaterial(desc, impl.textures.size()), desc.doubleSided);
}

void Renderer::updateTexture(TextureHandle handle, uint32_t width, uint32_t height,
                             std::span<const uint8_t> rgba, TextureKind kind, float alphaCutoff) {
    Impl& impl = *m_impl;
    impl.finishTextures(); // a pending one must not land on top of this
    Impl::TextureEntry& entry = impl.textures.at(handle.value);
    impl.device->waitIdle(); // the old image may be mid-sample on the GPU
    entry.texture = std::make_unique<VulkanTexture>(*impl.device, impl.commandPool, width, height,
                                                    rgba, kind, alphaCutoff);
    // Slot 0's image also backs every empty slot.
    impl.writeTextureSlots(handle.value, handle.value == 0 ? kMaxTextures : 1u);
    FORGE_INFO("texture[{}] hot-reloaded: {}x{}", handle.value, width, height);
}

void Renderer::drawFrame(const Camera& camera, std::span<const DrawItem> items,
                         std::span<const glm::mat4> joints) {
    Impl& impl = *m_impl;
    const VkDevice dev = impl.device->device();
    impl.finishTextures(); // nothing to do after the first frame

    // Minimized: zero-sized framebuffer, nothing to render into.
    const VkExtent2D extent = framebufferExtent(impl.window);
    if (extent.width == 0 || extent.height == 0) {
        return;
    }
    if ((impl.needRecreate || extent.width != impl.swapchainFor.width ||
         extent.height != impl.swapchainFor.height) &&
        !impl.recreateSwapchain()) {
        return; // minimised mid-rebuild: deferred, retried after restore
    }

    using Clock = std::chrono::steady_clock;
    const auto msSince = [](Clock::time_point t0) {
        return std::chrono::duration<float, std::milli>(Clock::now() - t0).count();
    };
    const auto waitStart = Clock::now();
    const uint32_t frame = impl.frameIndex;
    vkWaitForFences(dev, 1, &impl.inFlight[frame], VK_TRUE, UINT64_MAX);
    if (impl.shot.state == Impl::Shot::State::Copied && impl.shot.frame == frame) {
        const auto* from = static_cast<const uint8_t*>(impl.shot.buffer.mapped());
        impl.shot.ready = Snapshot{Impl::Shot::kSize.width, Impl::Shot::kSize.height,
                                   std::vector<uint8_t>(from, from + impl.shot.buffer.size())};
        impl.shot.state = Impl::Shot::State::None;
    }
    // This slot's previous submit is done: its timestamps are final.
    if (impl.timestampsPending[frame]) {
        const uint32_t firstQuery = frame * kQueriesPerFrame;
        // Milliseconds between the query pair at `query`, or -1.
        const auto pairMs = [&](uint32_t query) {
            uint64_t stamps[2] = {0, 0};
            if (vkGetQueryPoolResults(dev, impl.timestampPool, query, 2, sizeof(stamps), stamps,
                                      sizeof(uint64_t), VK_QUERY_RESULT_64_BIT) != VK_SUCCESS) {
                return -1.0f;
            }
            return static_cast<float>((stamps[1] - stamps[0]) & impl.timestampMask) *
                   impl.timestampPeriodNs * 1e-6f;
        };
        if (const float total = pairMs(firstQuery); total >= 0.0f) {
            impl.stats.gpuMs = total;
        }
        for (uint32_t z = 0; z < kZoneCount; ++z) {
            const bool written = (impl.zonesWritten[frame] & (1u << z)) != 0;
            impl.stats.zoneMs[z] = written ? pairMs(firstQuery + 2 + 2 * z) : -1.0f;
        }
    }

    uint32_t imageIndex = 0;
    const VkResult acquire =
        impl.swapchain->acquire(impl.imageAvailable[frame], imageIndex);
    impl.stats.waitMs = msSince(waitStart);
    const auto recordStart = Clock::now();
    if (acquire == VK_ERROR_OUT_OF_DATE_KHR) {
        // Rebuilt now, or (0x0) deferred with needRecreate kept set; either
        // way the next frame retries with whatever swapchain exists then.
        (void)impl.recreateSwapchain();
        return;
    }
    if (acquire != VK_SUCCESS && acquire != VK_SUBOPTIMAL_KHR) {
        throw std::runtime_error("acquiring a swapchain image failed");
    }

    // The fence proved the GPU is done with this frame slot — its UBO is
    // safely writable now. Aspect comes from the LIVE swapchain, so resize
    // never stretches the projection.
    const glm::mat4 view = glm::lookAt(camera.position, camera.target, glm::vec3(0.0f, 1.0f, 0.0f));
    const VkExtent2D sceneSize = impl.sceneExtent();
    const float aspect = static_cast<float>(impl.swapchain->extent().width) /
                         static_cast<float>(impl.swapchain->extent().height);
    glm::mat4 proj = glm::perspective(glm::radians(camera.fovYDegrees), aspect, camera.nearPlane,
                                      camera.farPlane);
    proj[1][1] *= -1.0f; // GL's Y-up clip space -> Vulkan's Y-down (ADR-012)
    // Frustum planes from the rows of view-proj (Gribb-Hartmann), normalised
    // so a sphere test is one dot product (ADR-036). The Y flip only swaps
    // top and bottom; near uses w+z (the looser GL form: conservative).
    {
        const glm::mat4 vp = proj * view;
        const auto row = [&](int r) { return glm::vec4(vp[0][r], vp[1][r], vp[2][r], vp[3][r]); };
        const glm::vec4 r0 = row(0);
        const glm::vec4 r1 = row(1);
        const glm::vec4 r2 = row(2);
        const glm::vec4 r3 = row(3);
        impl.frustum = {r3 + r0, r3 - r0, r3 + r1, r3 - r1, r3 + r2, r3 - r2};
        for (glm::vec4& p : impl.frustum) {
            const float len = glm::length(glm::vec3(p));
            p = len > 1e-6f ? p / len : glm::vec4(0.0f, 0.0f, 0.0f, 1.0f);
        }
    }

    // Shadow cascades (ADR-014, ADR-033). The key light comes from Impl
    // (app-settable per room, week 5). The cascades cover the camera's own
    // frustum out to kShadowFar, split by the practical scheme; each one is
    // the bounding sphere of its slice, snapped to whole texels in a light
    // space that only rotates with the light (fitCascade). NO Y-flip — each
    // map is rendered AND sampled through the same matrix, so the convention
    // cancels out; only the swapchain path needs the flip.
    const glm::vec3 lightDir = impl.lightDir;
    impl.lightRot = lightRotation(lightDir);
    {
        glm::vec3 forward = camera.target - camera.position;
        const float forwardLen = glm::length(forward);
        forward = forwardLen > 1e-6f ? forward / forwardLen : glm::vec3(0.0f, 0.0f, -1.0f);
        const float nearZ = std::max(camera.nearPlane, 0.01f);
        const float farZ = std::max(std::min(kShadowFar, camera.farPlane), nearZ + 1.0f);
        const float tanHalfY = std::tan(glm::radians(camera.fovYDegrees) * 0.5f);
        const float k = tanHalfY * std::sqrt(1.0f + aspect * aspect); // half-diagonal / depth
        float sliceNear = nearZ;
        for (uint32_t c = 0; c < kShadowCascades; ++c) {
            const float p = static_cast<float>(c + 1) / static_cast<float>(kShadowCascades);
            const float logSplit = nearZ * std::pow(farZ / nearZ, p);
            const float uniformSplit = nearZ + (farZ - nearZ) * p;
            const float sliceFar =
                kCascadeSplitLambda * logSplit + (1.0f - kCascadeSplitLambda) * uniformSplit;
            impl.cascades[c] = fitCascade(impl.lightRot, camera.position, forward, sliceNear,
                                          sliceFar, k, impl.settings.shadowMapSize);
            sliceNear = sliceFar;
        }
        // The frustum [nearZ, farZ] in light space, as an AABB (caster culling).
        const glm::vec3 worldUp = std::abs(forward.y) > 0.999f ? glm::vec3(0.0f, 0.0f, 1.0f)
                                                               : glm::vec3(0.0f, 1.0f, 0.0f);
        const glm::vec3 right = glm::normalize(glm::cross(forward, worldUp));
        const glm::vec3 up = glm::cross(right, forward);
        impl.shadowReceivers.lo = glm::vec3(std::numeric_limits<float>::max());
        impl.shadowReceivers.hi = glm::vec3(std::numeric_limits<float>::lowest());
        for (const float depth : {nearZ, farZ}) {
            for (const float sx : {-1.0f, 1.0f}) {
                for (const float sy : {-1.0f, 1.0f}) {
                    const glm::vec3 corner = camera.position + forward * depth +
                                             right * (sx * tanHalfY * aspect * depth) +
                                             up * (sy * tanHalfY * depth);
                    const glm::vec3 ls = glm::vec3(impl.lightRot * glm::vec4(corner, 1.0f));
                    impl.shadowReceivers.lo = glm::min(impl.shadowReceivers.lo, ls);
                    impl.shadowReceivers.hi = glm::max(impl.shadowReceivers.hi, ls);
                }
            }
        }
        // 1 m of slack: mesh.frag's normal offset moves lookups a little.
        impl.shadowReceivers.lo -= glm::vec3(1.0f);
        impl.shadowReceivers.hi += glm::vec3(1.0f);
    }

    FrameUbo ubo{};
    ubo.viewProj = proj * view;
    // Temporal anti-aliasing: the picture is shifted by a different fraction of a
    // pixel every frame (here and nowhere else: culling, shadows and the app's own
    // projections never see it), and the pass learns where each point was before.
    TemporalAa::View taaView{
        .nearPlane = camera.nearPlane, .farPlane = camera.farPlane, .exposure = impl.exposure};
    {
        const glm::vec3 forward = -glm::vec3(view[0][2], view[1][2], view[2][2]);
        const glm::dmat4 projection(proj);
        const glm::dmat4 rotation{glm::dmat3(glm::mat3(view))};
        const glm::vec3 moved = camera.position - impl.last.position;
        taaView.cut = !impl.last.valid || glm::length(moved) > kCutMetres ||
                      glm::dot(forward, impl.last.forward) < kCutCosine;
        if (!taaView.cut) {
            const glm::dmat4 shift = glm::translate(
                glm::dmat4(1.0), glm::dvec3(camera.position) - glm::dvec3(impl.last.position));
            taaView.reproject = glm::mat4(impl.last.projection * impl.last.rotation * shift *
                                          glm::transpose(rotation) * glm::inverse(projection));
        }
        ubo.prevViewProj = taaView.cut ? ubo.viewProj : impl.last.viewProj;
        impl.last = {.valid = true,
                     .projection = projection,
                     .rotation = rotation,
                     .viewProj = ubo.viewProj,
                     .position = camera.position,
                     .forward = forward};
    }
    if (impl.taaOn()) {
        // A smaller scene needs more different shifts to fill the window's pixels.
        const float scale = impl.settings.renderScale;
        const auto steps = static_cast<uint32_t>(std::lround(8.0f / (scale * scale)));
        impl.jitterStep = (impl.jitterStep + 1) % steps;
        taaView.jitter = {halton(impl.jitterStep + 1, 2) - 0.5f,
                          halton(impl.jitterStep + 1, 3) - 0.5f};
        ubo.jitter = glm::vec4(taaView.jitter, halton(impl.jitterStep + 1, 7), 1.0f);
        const glm::vec3 shift(2.0f * taaView.jitter.x / static_cast<float>(sceneSize.width),
                              2.0f * taaView.jitter.y / static_cast<float>(sceneSize.height), 0.0f);
        ubo.viewProj = glm::translate(glm::mat4(1.0f), shift) * ubo.viewProj;
    }
    ubo.lightViewProj = impl.cascades[0].viewProj;
    ubo.cameraPos = glm::vec4(camera.position, 1.0f);
    ubo.lightDirection = glm::vec4(lightDir, 0.0f);
    ubo.lightColor = glm::vec4(impl.lightColor, 1.0f); // rgb * HDR intensity
    ubo.fogColor = glm::vec4(impl.fogColor, impl.fogDensity);
    // Hemisphere ambient: the key-derived default, blended toward the
    // script's colours by ambientWeight (0 = exactly the default, ADR-033).
    const glm::vec3 defaultSky = kAmbientSkyBase + impl.lightColor * kAmbientSkyFromKey;
    const glm::vec3 defaultGround = kAmbientGroundBase + impl.lightColor * kAmbientGroundFromKey;
    ubo.ambientSky = glm::vec4(impl.ambientWeight > 0.0f
                                   ? glm::mix(defaultSky, impl.ambientSky, impl.ambientWeight)
                                   : defaultSky,
                               0.0f);
    ubo.ambientGround = glm::vec4(
        impl.ambientWeight > 0.0f ? glm::mix(defaultGround, impl.ambientGround, impl.ambientWeight)
                                  : defaultGround,
        0.0f);
    ubo.counts = glm::vec4(static_cast<float>(impl.pointLightCount),
                           static_cast<float>(impl.shadeBoxCount), impl.mist.x, impl.mist.z);
    for (size_t i = 0; i < impl.shadeBoxCount; ++i) {
        const ShadeBox& box = impl.shadeBoxes[i];
        ubo.shadeMin[i] = glm::vec4(box.min, box.ambient);
        ubo.shadeMax[i] = glm::vec4(box.max, box.fade);
    }
    const float sinceLast =
        std::chrono::duration<float>(recordStart - std::exchange(impl.lastFrame, recordStart))
            .count();
    impl.clock = std::fmod(impl.clock + std::min(sinceLast, 0.1f), 3600.0f); // for the wind
    impl.lamps->choose({impl.pointLights.data(), impl.pointLightCount}, camera.position,
                       taaView.cut, sinceLast);
    ubo.lampShadows = glm::vec4(1.0f / static_cast<float>(std::max(impl.lamps->capacity(), 1u)),
                                impl.clock, impl.mist.y, 0.0f);
    ubo.walker = impl.walker;
    for (uint32_t i = 0; i < impl.pointLightCount; ++i) {
        const PointLight& light = impl.pointLights[i];
        ubo.pointPosRadius[i] = glm::vec4(light.position, light.radius);
        ubo.pointColor[i] = glm::vec4(light.color, impl.lamps->code(i));
    }
    // Sky tail (ADR-030). The sun disc tracks the key light: its direction
    // AND its colour (setLighting), scaled by the sky's sunIntensity.
    const Sky& sky = impl.sky;
    const bool panorama =
        sky.panorama.value != Sky::kNoPanorama && sky.panorama.value < impl.textures.size();
    ubo.invViewProj = glm::inverse(ubo.viewProj);
    ubo.skyZenith = glm::vec4(sky.zenith, 0.0f);
    ubo.skyHorizon = glm::vec4(sky.horizon, glm::radians(sky.panoramaYaw));
    ubo.skyGround = glm::vec4(
        sky.ground, static_cast<float>(panorama ? sky.panorama.value : whiteTexture().value));
    ubo.skySun = glm::vec4(impl.lightColor * sky.sunIntensity,
                           sky.sunSize > 0.0f ? std::cos(glm::radians(sky.sunSize)) : 2.0f);
    ubo.skyParams =
        glm::vec4(panorama ? 1.0f : 0.0f, sky.panoramaIntensity, camera.farPlane, sky.sunHalo);
    // Cascade tail (ADR-033). The fade scales down with a near far plane, so
    // shadows still fade out before the geometry ends.
    for (uint32_t c = 0; c < kShadowCascades; ++c) {
        ubo.cascadeViewProj[c] = impl.cascades[c].viewProj;
        ubo.cascadeTexel[static_cast<glm::length_t>(c)] = impl.cascades[c].texel;
    }
    const float shadowEnd = std::min(kShadowFar, camera.farPlane);
    ubo.shadowParams = glm::vec4(kShadowFadeStart * (shadowEnd / kShadowFar), shadowEnd,
                                 kCascadeBlendBand, kShadowNormalOffsetTexels);
    ubo.screen = glm::vec4(1.0f / static_cast<float>(sceneSize.width),
                           1.0f / static_cast<float>(sceneSize.height),
                           impl.settings.showAo ? 1.0f : 0.0f, 0.0f);
    impl.frameUbos[frame].writeBytes(&ubo, sizeof(ubo));
    // Joint palette (ADR-030): same fence-guarded slot as the UBO. Overflow
    // is clipped; draws whose slice no longer fits fall back to bind pose.
    impl.jointCount = static_cast<uint32_t>(std::min<size_t>(joints.size(), kMaxJoints));
    if (impl.jointCount > 0) {
        impl.jointBuffers[frame].writeBytes(joints.data(), sizeof(glm::mat4) * impl.jointCount);
    }
    if (!impl.lastJoints.empty()) { // where the motion pass finds the poses of the last frame
        impl.jointBuffers[frame].writeBytes(impl.lastJoints.data(),
                                            sizeof(glm::mat4) * impl.lastJoints.size(),
                                            sizeof(glm::mat4) * kMaxJoints);
    }

    // Reset the fence only once we know we WILL submit (else: deadlock).
    vkResetFences(dev, 1, &impl.inFlight[frame]);

    const VkCommandBuffer cmd = impl.commandBuffers[frame];
    vkResetCommandBuffer(cmd, 0);
    impl.stats.items = static_cast<uint32_t>(items.size());
    const float tanHalfFov = std::tan(glm::radians(camera.fovYDegrees) * 0.5f);
    impl.record(cmd, imageIndex, frame, items,
                {.tanHalfFovX = tanHalfFov * aspect,
                 .tanHalfFovY = tanHalfFov,
                 .nearPlane = camera.nearPlane,
                 .farPlane = camera.farPlane},
                taaView);
    if (impl.taaOn()) {
        impl.lastJoints.assign(joints.begin(), joints.begin() + impl.jointCount);
    } else {
        impl.lastJoints.clear();
    }

    const VkSemaphoreSubmitInfo waitInfo =
        impl.swapchain->waitFor(impl.imageAvailable[frame], imageIndex);
    const VkSemaphoreSubmitInfo signalInfo =
        impl.swapchain->signals(impl.renderFinished[imageIndex]);
    VkCommandBufferSubmitInfo cmdInfo{};
    cmdInfo.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_SUBMIT_INFO;
    cmdInfo.commandBuffer = cmd;

    VkSubmitInfo2 submit{};
    submit.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO_2;
    submit.waitSemaphoreInfoCount = 1;
    submit.pWaitSemaphoreInfos = &waitInfo;
    submit.commandBufferInfoCount = 1;
    submit.pCommandBufferInfos = &cmdInfo;
    submit.signalSemaphoreInfoCount = 1;
    submit.pSignalSemaphoreInfos = &signalInfo;
    if (vkQueueSubmit2(impl.device->graphicsQueue(), 1, &submit, impl.inFlight[frame]) !=
        VK_SUCCESS) {
        throw std::runtime_error("vkQueueSubmit2 failed");
    }
    impl.timestampsPending[frame] = impl.timestampPool != VK_NULL_HANDLE;
    impl.stats.recordMs = msSince(recordStart);
    const auto presentStart = Clock::now();

    const VkResult presented = impl.swapchain->present(
        impl.device->presentQueue(), impl.renderFinished[imageIndex], imageIndex);
    impl.stats.presentMs = msSince(presentStart);
    if (presented == VK_ERROR_OUT_OF_DATE_KHR || presented == VK_SUBOPTIMAL_KHR ||
        acquire == VK_SUBOPTIMAL_KHR) {
        impl.needRecreate = true; // rebuild at the TOP of the next frame
    } else if (presented != VK_SUCCESS) {
        throw std::runtime_error("presenting failed");
    }

    impl.frameIndex = (frame + 1) % kFramesInFlight;
}

void Renderer::setUiHook(internal::UiRenderHook* hook) { m_impl->uiHook = hook; }

const Renderer::FrameStats& Renderer::frameStats() const { return m_impl->stats; }

void Renderer::setVsync(bool on) {
    if (on != m_impl->vsync) {
        m_impl->vsync = on;
        m_impl->needRecreate = true; // rebuilt at the top of the next frame
    }
}

float Renderer::shadowDistance() { return kShadowFar; }

const char* Renderer::presentModeName() const {
    return m_impl->swapchain && m_impl->swapchain->presentMode() == VK_PRESENT_MODE_MAILBOX_KHR
               ? "MAILBOX"
               : "FIFO";
}

void Renderer::setLighting(glm::vec3 color, glm::vec3 direction) {
    m_impl->lightColor = color;
    // A zero direction means "keep the current angle" — retint without
    // re-specifying geometry. Normalize here so callers pass a raw direction.
    if (glm::dot(direction, direction) > 1e-6f) {
        m_impl->lightDir = glm::normalize(direction);
    }
}

void Renderer::setPointLights(std::span<const PointLight> lights) {
    Impl& impl = *m_impl;
    const size_t count = std::min(lights.size(), kMaxPointLights);
    uint32_t used = 0;
    for (size_t i = 0; i < count; ++i) {
        if (lights[i].radius > 0.0f) { // a zero-radius light lights nothing
            impl.pointLights[used++] = lights[i];
        }
    }
    impl.pointLightCount = used;
}

void Renderer::setFog(glm::vec3 color, float density) {
    m_impl->fogColor = glm::max(color, glm::vec3(0.0f));
    m_impl->fogDensity = std::max(density, 0.0f);
}

void Renderer::setMist(float density, float base, float thin) {
    m_impl->mist = {std::max(density, 0.0f), base, std::clamp(thin, 0.005f, 5.0f)};
}

void Renderer::setWalker(const glm::vec3& feet, float radius) {
    m_impl->walker = glm::vec4(feet, std::max(radius, 0.0f));
}

bool Renderer::hdr() const { return m_impl->swapchain != nullptr && m_impl->swapchain->hdr(); }

void Renderer::setBrightness(float brightness) {
    m_impl->displayPower = 1.0f / std::clamp(brightness, 0.4f, 2.5f);
}

void Renderer::setHdrWhite(float nits) { m_impl->paperWhite = std::clamp(nits, 80.0f, 500.0f); }

void Renderer::setExposure(float exposure) { m_impl->exposure = std::max(exposure, 0.0f); }
void Renderer::requestSnapshot() {
    if (m_impl->shot.state == Impl::Shot::State::None) {
        m_impl->shot.state = Impl::Shot::State::Asked;
    }
}
std::optional<Renderer::Snapshot> Renderer::takeSnapshot() {
    return std::exchange(m_impl->shot.ready, std::nullopt);
}
void Renderer::setGlitch(float amount) { m_impl->glitch = std::clamp(amount, 0.0f, 1.0f); }

void Renderer::setEye(float raw, float blur, float tone, float gain) {
    m_impl->startingEye = {std::clamp(raw, 0.0f, 1.0f), std::clamp(blur, 0.0f, 0.2f),
                   std::clamp(tone, 0.0f, 3.0f), std::clamp(gain, 0.0f, 16.0f)};
}

void Renderer::setBloom(float intensity) { m_impl->bloomIntensity = std::max(intensity, 0.0f); }

void Renderer::setSky(const Sky& sky) {
    Sky clean = sky;
    clean.zenith = glm::max(clean.zenith, glm::vec3(0.0f));
    clean.horizon = glm::max(clean.horizon, glm::vec3(0.0f));
    clean.ground = glm::max(clean.ground, glm::vec3(0.0f));
    clean.sunSize = std::clamp(clean.sunSize, 0.0f, 45.0f);
    clean.sunIntensity = std::max(clean.sunIntensity, 0.0f);
    clean.sunHalo = std::max(clean.sunHalo, 0.0f);
    clean.panoramaIntensity = std::max(clean.panoramaIntensity, 0.0f);
    m_impl->sky = clean;
}

void Renderer::setAmbient(glm::vec3 sky, glm::vec3 ground, float weight) {
    m_impl->ambientSky = glm::max(sky, glm::vec3(0.0f));
    m_impl->ambientGround = glm::max(ground, glm::vec3(0.0f));
    m_impl->ambientWeight = std::clamp(weight, 0.0f, 1.0f);
}

void Renderer::setShadeBoxes(std::span<const ShadeBox> boxes) {
    m_impl->shadeBoxCount = std::min(boxes.size(), kMaxShadeBoxes);
    std::copy_n(boxes.begin(), m_impl->shadeBoxCount, m_impl->shadeBoxes.begin());
}

void Renderer::resetAmbient() {
    m_impl->ambientSky = glm::vec3(0.0f);
    m_impl->ambientGround = glm::vec3(0.0f);
    m_impl->ambientWeight = 0.0f;
}

namespace internal {
RendererVkInfo queryVkInfo(const Renderer& renderer) {
    const Renderer::Impl& impl = *renderer.m_impl;
    RendererVkInfo info{};
    info.instance = impl.context.instance();
    info.physicalDevice = impl.device->physical();
    info.device = impl.device->device();
    info.graphicsQueue = impl.device->graphicsQueue();
    info.graphicsFamily = impl.device->graphicsFamily();
    info.colorFormat = impl.swapchain->format();
    // The UI draws in the composite pass: swapchain color only, NO depth
    // attachment — its pipeline must be created to match.
    info.depthFormat = VK_FORMAT_UNDEFINED;
    info.imageCount = impl.swapchain->imageCount();
    return info;
}
} // namespace internal

} // namespace forge
