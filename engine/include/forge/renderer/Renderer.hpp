// engine/include/forge/renderer/Renderer.hpp
//
// Owns the full chain that puts pixels on a Window: surface -> device ->
// swapchain -> depth buffer -> pipeline -> per-frame commands & sync. pimpl
// on purpose — not one Vulkan type reaches consumers, and one pointer hop
// per drawFrame() is free at frame granularity.
//
// Lifetimes (enforce by declaration order in the app): Window and
// VulkanContext MUST outlive the Renderer. drawFrame() is main-thread only
// for now — it queries the window's framebuffer size through GLFW.

#pragma once

#include <glm/mat4x4.hpp>
#include <glm/vec2.hpp>
#include <glm/vec3.hpp>
#include <glm/vec4.hpp>

#include <array>
#include <cstdint>
#include <memory>
#include <span>
#include <string>
#include <optional>
#include <vector>

namespace forge::assets {
struct ImageData; // forge/assets/Assets.hpp
} // namespace forge::assets

namespace forge {

class Window;
class VulkanContext;
class Renderer;

// Engine-internal seam (EditorUi); types are completed only inside the
// engine's src/ tree — see src/renderer/RendererInternal.hpp.
namespace internal {
struct UiRenderHook;
struct RendererVkInfo;
RendererVkInfo queryVkInfo(const Renderer& renderer);
} // namespace internal

// Value-type camera: the app owns WHERE it looks, the renderer owns HOW that
// becomes clip space (aspect from the live swapchain, Vulkan Y-flip, 0..1
// depth). Grows into a scene-graph citizen at P7; stays a dumb struct until.
struct Camera {
    glm::vec3 position{2.0f, 1.5f, 2.5f};
    glm::vec3 target{0.0f};
    float fovYDegrees = 60.0f;
    float nearPlane = 0.1f;
    float farPlane = 100.0f;
};

// P3 vertex: position + normal + uv, and a tangent for normal maps (ADR-038).
// The layout is versioned by the engine, not the app.
struct Vertex {
    glm::vec3 position;
    glm::vec3 normal;
    glm::vec2 uv;
    // xyz: the direction u grows in; w: handedness, +1 or -1 (glTF's rule,
    // bitangent = cross(normal, tangent) * w). w = 0: none, and the shader
    // derives a frame from the UVs when the material has a normal map.
    glm::vec4 tangent{0.0f};
};

// Skinning stream (ADR-030): a SECOND vertex buffer beside Vertex, so static
// meshes keep their layout. Up to 4 influences; weights sum to 1. Joint
// indices are relative to the draw's palette slice (DrawItem::jointOffset).
struct SkinVertex {
    uint16_t joints[4] = {0, 0, 0, 0};
    glm::vec4 weights{1.0f, 0.0f, 0.0f, 0.0f};
};

// Opaque GPU-resource handles (indices into renderer-owned tables).
struct MeshHandle {
    uint32_t value = 0;
};
struct TextureHandle {
    uint32_t value = 0; // 0 is always the built-in checker (ADR-013)
};
// Invalid by default: the draw then uses its texture's implicit material
// (that texture, roughness 0.35, metallic 0.15).
struct MaterialHandle {
    uint32_t value = 0xFFFFFFFFu;
    [[nodiscard]] bool valid() const { return value != 0xFFFFFFFFu; }
};
struct MaterialDesc; // below, after Renderer

// What a texture's numbers mean. Color: sRGB-authored, made linear when
// sampled. Data: plain numbers (occlusion/roughness/metallic). Normal: Data
// holding unit vectors; its mip levels are averaged as vectors and
// re-normalized, so bumps do not flatten with distance. Cutout: Color whose
// alpha is tested against a cutoff; its mip levels keep the share of texels
// that pass, so leaves do not thin out with distance.
enum class TextureKind : uint8_t { Color, Data, Normal, Cutout };

// One draw: THIS mesh, THIS texture, THERE. The scene is a span of these —
// a real scene graph is P7's business; the renderer only needs the list.
struct DrawItem {
    MeshHandle mesh;
    TextureHandle texture;
    glm::mat4 model{1.0f};
    // Emissive (VAULT upgrade pass): linear HDR radiance ADDED after lighting
    // — light strips, lasers, SPARK's eye. Values > 1 bloom. Zero = off.
    glm::vec3 emissive{0.0f};
    // Albedo multiplier (linear rgb). White = the texture as authored.
    glm::vec3 tint{1.0f};
    // Skinned meshes (ADR-030): first matrix of this draw's slice of the
    // frame's joint palette (drawFrame's `joints`). kNoJoints — or a mesh
    // without a skin stream — draws the plain, unskinned path.
    static constexpr uint32_t kNoJoints = 0xFFFFFFFFu;
    uint32_t jointOffset = kNoJoints;
    // Surface response (ADR-033), per draw. A value replaces the material's
    // factor (a map in the material still multiplies it); kInherit keeps the
    // material's. Implicit materials hold the two defaults below.
    // roughness: 0 = mirror-like highlight .. 1 = matte (rock, soil);
    // metallic: 0 = dielectric .. 1 = metal (tints the reflection, no diffuse).
    static constexpr float kInherit = -1.0f;
    static constexpr float kDefaultRoughness = 0.35f;
    static constexpr float kDefaultMetallic = 0.15f;
    float roughness = kInherit;
    float metallic = kInherit;
    // The surface (ADR-038). Valid: `texture` is ignored.
    MaterialHandle material{};
    // Box-projected materials: where the texture's origin sits, in the
    // object's own axes. Give the spawn position turned into those axes and
    // keep it: unmoved neighbours then line up, and a moving object carries
    // its texture along.
    glm::vec3 anchor{0.0f};
    // The first-person tool in front of the camera: it takes no part in
    // ambient occlusion, or it would drag a dark outline over the world.
    bool viewModel = false;
    // Off: in no shadow map (grass, small clutter). It still receives shadows.
    // Light sources never cast one, whatever this says.
    bool castsShadow = true;
    // On: only in the shadow maps (what one is oneself, seen through one's own eyes).
    bool shadowOnly = false;
    // A skinned draw is never culled, for a pose can leave the bounds of the mesh. Whoever knows how
    // far this one ever gets from its origin says so (metres): then it is, in every shadow map too.
    float span = 0.0f;
    // Temporal anti-aliasing must know what moved by itself since the last frame,
    // or it leaves a trail: set `moved` and give the model matrix of the last
    // frame. For a skinned draw, also where its joints were in that frame's
    // palette. (The camera's own motion is the renderer's business.)
    bool moved = false;
    // Too quick and small to be followed (sparks): not smoothed over time.
    bool fleeting = false;
    uint32_t previousJointOffset = kNoJoints;
    glm::mat4 previousModel{1.0f};
};

// A local omni light: inverse-square-ish falloff windowed to zero at `radius`.
// color is linear rgb * HDR intensity. Those that matter most around the camera
// have shadows (RenderSettings::lampShadows), if they stand still and reach 5 m
// or more. A small thing that has the light inside its bounds is its lamp, and
// casts none of that light's shadows.
struct PointLight {
    glm::vec3 position{0.0f};
    float radius = 6.0f;
    glm::vec3 color{1.0f};
};

// The sky (ADR-030): drawn behind the scene into the HDR target — rooms
// have no ceilings, so this is what their open tops show. Procedural
// gradient + a sun disc on the key light's direction (setLighting), or an
// equirectangular panorama texture (8-bit sRGB, added via addTexture). The
// scene's fog applies to the sky as if it stood at the camera's far plane,
// so the horizon and the farthest geometry meet at the same colour.
// Colours are linear HDR radiance (tone-mapped like everything else).
// The defaults are the indoor facility sky: dark, cool, and well below the
// bloom threshold, close to the flat background it replaced.
struct Sky {
    glm::vec3 zenith{0.018f, 0.022f, 0.034f};
    glm::vec3 horizon{0.052f, 0.054f, 0.068f};
    glm::vec3 ground{0.030f, 0.030f, 0.034f};
    float sunSize = 1.5f;       // angular radius in degrees; 0 hides the disc
    float sunIntensity = 0.12f; // disc radiance as a multiple of the key light colour
    float sunHalo = 0.15f;      // faint glow around the disc (fraction of the disc)
    static constexpr uint32_t kNoPanorama = 0xFFFFFFFFu;
    TextureHandle panorama{kNoPanorama}; // equirect; replaces the gradient
    float panoramaIntensity = 1.0f;      // linear multiplier on the texture
    float panoramaYaw = 0.0f;            // degrees, turns the panorama about +Y
};

// Graphics quality (ADR-038). A tier is a preset; the fields can be changed
// after taking it.
enum class GraphicsTier : uint8_t { Low, Medium, High };

// Fxaa smooths the edges it finds in the finished picture. Taa averages many
// frames, each drawn a fraction of a pixel off, so thin and distant things hold
// still too, and a scene smaller than the window comes out at the window's size.
enum class AntiAliasing : uint8_t { Off, Fxaa, Taa };

struct RenderSettings {
    GraphicsTier tier = GraphicsTier::High;
    float anisotropy = 16.0f;      // clamped to the device limit; 1 = off
    uint32_t shadowMapSize = 2048; // per cascade
    // Ambient occlusion: directions per pixel (0 = off) and depth samples along
    // each side of one, at the full or half the resolution.
    uint32_t aoSlices = 2;
    uint32_t aoSteps = 4;
    bool aoHalfSize = false;
    // How many point lights have shadows at once; 0 = none do, and they all shine
    // through walls.
    uint32_t lampShadows = 16;
    bool showAo = false; // debug view: the occlusion alone, white = open
    AntiAliasing antiAliasing = AntiAliasing::Taa;
    // The scene's size as a share of the window's, along each side: 0.5 to 1. The
    // UI always has the window's.
    float renderScale = 1.0f;
    [[nodiscard]] static RenderSettings preset(GraphicsTier tier);
};

// Fixed for the renderer's lifetime.
enum class HdrUse { Off, Auto, Force }; // Auto: when the system runs the screen in HDR

struct RendererConfig {
    std::string preferGpu;         // case-insensitive substring of the device name; "" = best score
    std::string pipelineCachePath; // "" = no disk cache
    std::string textureCachePath;  // folder for encoded textures; "" = no disk cache
    bool compressTextures = true;  // false: RGBA8 even where the GPU does BC7/BC5
    HdrUse hdr = HdrUse::Auto;     // fixed for the renderer's life
    float hdrPeak = 0.0f;          // nits the screen can reach, if known better than it says itself
};

// The timed GPU passes (FrameStats::zoneMs).
enum GpuZone : uint32_t {
    kZoneShadow,
    kZoneLamps,   // shadows of the point lights
    kZonePrepass, // depth of the scene, before it is shaded
    kZoneAo,      // ambient occlusion from that depth
    kZoneScene,
    kZoneBlended,      // see-through surfaces, on top of the scene
    kZoneAntiAliasing, // temporal only; FXAA counts as composite
    kZoneBloom,
    kZoneComposite,
    kZoneCount
};

class Renderer {
public:
    // Throws std::runtime_error if no eligible GPU / surface creation fails.
    // Starts with RenderSettings::preset(recommendedTier()).
    Renderer(Window& window, VulkanContext& context, const RendererConfig& config = {});
    ~Renderer();

    Renderer(const Renderer&) = delete;
    Renderer& operator=(const Renderer&) = delete;
    Renderer(Renderer&&) = delete;
    Renderer& operator=(Renderer&&) = delete;

    // High on a discrete GPU, Low otherwise (ADR-038).
    [[nodiscard]] GraphicsTier recommendedTier() const;
    // Applies quality settings now: waits for the GPU and rebuilds only what
    // changed. Not to be called while drawFrame records (e.g. from a UI hook).
    void setRenderSettings(const RenderSettings& settings);

    // Blocking uploads to GPU-local memory (staging copy). Load-time API.
    [[nodiscard]] MeshHandle addMesh(std::span<const Vertex> vertices,
                                     std::span<const uint32_t> indices);
    // Many static meshes in one upload and one pair of buffers (a landscape's tiles): one by one
    // each costs a trip to the GPU and memory blocks of its own, of which some drivers allow 4096.
    struct MeshData {
        std::vector<Vertex> vertices;
        std::vector<uint32_t> indices;
    };
    [[nodiscard]] std::vector<MeshHandle> addMeshes(std::span<const MeshData> meshes);
    // Same plus the skinning stream (one SkinVertex per vertex). Drawn with
    // the skinned pipelines when a DrawItem gives it a jointOffset.
    [[nodiscard]] MeshHandle addSkinnedMesh(std::span<const Vertex> vertices,
                                            std::span<const uint32_t> indices,
                                            std::span<const SkinVertex> skin);
    // rgba: 8-bit RGBA, row 0 = top (assets::ImageData fits). `kind` says how
    // the numbers are read; see TextureKind. alphaCutoff is only for Cutout:
    // the cutoff of the material that will use the texture.
    [[nodiscard]] TextureHandle addTexture(uint32_t width, uint32_t height,
                                           std::span<const uint8_t> rgba,
                                           TextureKind kind = TextureKind::Color,
                                           float alphaCutoff = 0.5f);
    // An asset image, decoded or still a PNG/JPEG file (assets::openImage),
    // block-compressed where the GPU can (ADR-038): BC7, or BC5 for Normal.
    // halve: load it one mip level down. The handle is good at once; the work
    // runs on threads and the next drawFrame or textureBytes waits for it. An
    // image that turns out unreadable draws as white (Normal: flat). `name` is
    // for messages.
    [[nodiscard]] TextureHandle addImageTexture(assets::ImageData image, std::string name,
                                                TextureKind kind = TextureKind::Color,
                                                float alphaCutoff = 0.5f, bool halve = false);
    // The built-in checker placeholder — valid from construction.
    [[nodiscard]] static constexpr TextureHandle defaultTexture() { return {0}; }
    // Built-in 1x1 white (ADR-030): untextured materials draw it times their
    // base colour, and it is the fallback when the texture table is full.
    [[nodiscard]] static constexpr TextureHandle whiteTexture() { return {1}; }
    // Built-in 1x1 normal map pointing straight out (ADR-038).
    [[nodiscard]] static constexpr TextureHandle flatNormalTexture() { return {2}; }
    // Live-texture capacity. Running out is NOT fatal: addTexture logs once
    // and returns whiteTexture() (the asset draws untextured, tint intact).
    static constexpr uint32_t kMaxTextures = 1024;
    // GPU memory all textures take, mip levels included.
    [[nodiscard]] uint64_t textureBytes() const;

    // Materials (ADR-038): a fixed set of maps and factors a DrawItem names.
    // Full table: logs once and returns an invalid handle (the draw falls
    // back to its texture).
    [[nodiscard]] MaterialHandle addMaterial(const MaterialDesc& desc);
    // Waits for the GPU: for tuning, not for animation.
    void updateMaterial(MaterialHandle handle, const MaterialDesc& desc);

    // Hot-reload path (ADR-016): waits for the GPU, swaps the resource in
    // place — every DrawItem referencing the handle sees the new data next
    // frame. Load-time quality; async streaming is a P8+ topic.
    void updateMesh(MeshHandle handle, std::span<const Vertex> vertices,
                    std::span<const uint32_t> indices);
    void updateTexture(TextureHandle handle, uint32_t width, uint32_t height,
                       std::span<const uint8_t> rgba, TextureKind kind = TextureKind::Color,
                       float alphaCutoff = 0.5f);

    // Per-room lighting (VAULT week 5). color is the key light rgb * HDR
    // intensity; direction is surface -> light (need not be normalized, the
    // renderer normalizes). A zero direction keeps the current direction, so
    // callers can retint without re-specifying the angle. Persists across
    // frames until changed. Defaults to the warm facility key light.
    void setLighting(glm::vec3 color, glm::vec3 direction = glm::vec3(0.0f));

    // Local lights for the NEXT frames (persist until replaced). At most
    // kMaxPointLights are used; extras are dropped (caller sorts by relevance).
    static constexpr size_t kMaxPointLights = 16;
    void setPointLights(std::span<const PointLight> lights);
    // Depth fog: exponential, density per meter (0 disables). color is linear.
    void setFog(glm::vec3 color, float density);
    // Mist that lies on the ground, on top of the haze and in its colour: `density` per metre at
    // height `base` (world y), and `thin` = by how much it thins out per metre up (0.2: gone after
    // some 15 m). density 0 = none.
    void setMist(float density, float base, float thin);
    // Who walks through the plants: swaying ones within `radius` metres bend away from `feet`
    // (common/wind.glsl). radius 0 = nobody.
    void setWalker(const glm::vec3& feet, float radius);
    // Scene exposure multiplier applied before the ACES tone map (default 1).
    [[nodiscard]] bool hdr() const; // the window shows an HDR picture
    // The player's screen: 1 = as made, above lifts the dark parts, below sinks them.
    void setBrightness(float brightness);
    // An HDR screen only: how bright ordinary white is, in nits (default 200, the usual level
    // for games). Not what Windows uses for its own windows: that is often set far lower.
    void setHdrWhite(float nits);
    void setExposure(float exposure);
    // A dying machine eye over the finished scene (composite.frag), 0..1: torn bands, parted
    // colours, lines, dropouts; above 0.85 the picture folds into a line and goes out. 0 = off.
    void setGlitch(float amount);
    // A small picture of the scene as it is shown (without the interface, always in plain SDR).
    // Asked for, it is copied while the next frame is drawn and can be taken some frames later:
    // nothing waits for it. One at a time.
    struct Snapshot {
        uint32_t width = 0, height = 0;
        std::vector<uint8_t> rgba; // rows from the top, sRGB
    };
    void requestSnapshot();
    [[nodiscard]] std::optional<Snapshot> takeSnapshot();
    // The same eye when it starts: raw 0..1 (big blocks, missing and torn lines), blur: how far
    // out of focus, as a share of the picture's height, tone: 0 all colours, 1 only amber,
    // 2 only red, 3 only cold, gain: how much too bright or too dark (0 = as it is). All 0 = off.
    void setEye(float raw, float blur, float tone, float gain);
    // Bloom strength (0 disables; default ~0.6). Bright pixels (emissive, hot
    // speculars) bleed light — the carrier of VAULT's colour language.
    void setBloom(float intensity);
    // The sky behind everything (ADR-030); persists until changed. Pass a
    // default-constructed Sky to restore the indoor default.
    void setSky(const Sky& sky);
    // Hemisphere ambient (ADR-033): the light a face gets from the sky above
    // (normal up) and the ground bounce below (normal down), linear HDR,
    // multiplied by albedo. The DEFAULT is derived from the key light (a
    // small floor plus ~3 % of setLighting's colour) — right for the
    // facility's rooms, near-black outdoors. Metals and smooth surfaces mirror
    // the same two colours instead (ADR-038). `weight` blends from that
    // default (0) to exactly these colours (1), for location cross-fades.
    // Persists until changed; resetAmbient() restores the default.
    void setAmbient(glm::vec3 sky, glm::vec3 ground, float weight = 1.0f);
    void resetAmbient();

    // Rooms that the open sky does not reach, where the location's ambient
    // light (and its haze) counts only by `ambient` (0 = black, 1 = as
    // outside). It fades back to full over `fade` metres past the walls, so
    // light spills in at a doorway. World-aligned; the first kMaxShadeBoxes
    // are used. Persists until changed.
    struct ShadeBox {
        glm::vec3 min{0.0f};
        glm::vec3 max{0.0f};
        float ambient = 1.0f;
        float fade = 1.0f;
    };
    static constexpr size_t kMaxShadeBoxes = 4;
    void setShadeBoxes(std::span<const ShadeBox> boxes);

    // Joint palette capacity per frame (ADR-030): 2048 matrices = 32
    // characters of 64 joints. Extra matrices are dropped; a draw whose slice
    // does not fit falls back to its bind pose.
    static constexpr uint32_t kMaxJoints = 2048;

    // Renders and presents one frame: shadow pass (3 cascades, each drawing
    // the items whose bounds reach it, ADR-033), the scene's depth, ambient
    // occlusion from it, the lit scene, anti-aliasing, bloom and tone mapping
    // (then the UI hook, if set). Safe
    // to call when minimized (no-op) or with an empty span. `joints` is this
    // frame's skinning palette (model-space matrices) that
    // DrawItem::jointOffset indexes.
    void drawFrame(const Camera& camera, std::span<const DrawItem> items,
                   std::span<const glm::mat4> joints = {});

    // What the last drawFrame cost (ADR-036), for the F3 overlay. CPU times
    // in ms; gpuMs is the GPU time of the last frame whose timestamps came
    // back (one or two frames old), < 0 when the queue has no timestamps.
    struct FrameStats {
        float waitMs = 0.0f;    // blocked on the frame fence + swapchain acquire
        float recordMs = 0.0f;  // culling, sorting, recording, submit
        float presentMs = 0.0f; // vkQueuePresentKHR (a FIFO driver may block here)
        float gpuMs = -1.0f;
        // Per-pass GPU time, indexed by GpuZone, from the same frame as gpuMs;
        // -1 = not measured.
        std::array<float, kZoneCount> zoneMs{-1.0f, -1.0f, -1.0f, -1.0f, -1.0f,
                                             -1.0f, -1.0f, -1.0f, -1.0f};
        uint32_t items = 0;         // DrawItems handed in
        uint32_t drawn = 0;         // ...that survived the camera frustum
        uint32_t sceneBatches = 0;  // instanced draw calls those took (ADR-038)
        uint32_t shadowDraws = 0;   // casters drawn, all cascades together
        uint32_t shadowBatches = 0; // instanced draw calls those took
        uint32_t lampTiles = 0;     // sides of point lights whose shadows were drawn again
    };
    [[nodiscard]] const FrameStats& frameStats() const;

    // Present mode (ADR-036). vsync on = FIFO (capped to the display);
    // off = MAILBOX where the surface has it (uncapped, no tearing), else
    // FIFO. Applied by a swapchain rebuild at the next frame.
    void setVsync(bool on);
    // "FIFO" / "MAILBOX": what the live swapchain actually uses.
    [[nodiscard]] const char* presentModeName() const;
    // How far from the camera (view depth) the shadow cascades reach. An
    // app-side pre-cull must keep casters around that range (ADR-037).
    [[nodiscard]] static float shadowDistance();

    // Engine-internal (EditorUi). nullptr to detach. The hook must outlive
    // every drawFrame that runs while it is set.
    void setUiHook(internal::UiRenderHook* hook);

private:
    friend internal::RendererVkInfo internal::queryVkInfo(const Renderer&);
    struct Impl;
    std::unique_ptr<Impl> m_impl;
};

// A physically based surface (ADR-038). Factors multiply the maps; a map left
// at its default is not sampled.
struct MaterialDesc {
    TextureHandle baseColor = Renderer::whiteTexture();   // Color
    TextureHandle normal = Renderer::flatNormalTexture(); // Normal, green up (OpenGL / glTF)
    TextureHandle orm = Renderer::whiteTexture();      // Data: R occlusion, G roughness, B metallic
    TextureHandle emissive = Renderer::whiteTexture(); // Color
    glm::vec3 baseColorFactor{1.0f};
    glm::vec3 emissiveFactor{0.0f}; // linear HDR radiance: above 1 it blooms
    float roughness = DrawItem::kDefaultRoughness;
    float metallic = DrawItem::kDefaultMetallic;
    float normalScale = 1.0f;
    float occlusionStrength = 0.0f; // 0 ignores the map's R; dims ambient light only
    // Uv: the mesh's own UVs. Box: projected along the object's axes, so a
    // stretched box keeps its texel density. Triplanar: the same, but where a
    // smooth surface turns from one axis to the next the projections blend
    // (up to three times Box's texture reads there). Neither is for skinned
    // meshes.
    enum class Mapping : uint8_t { Uv, Box, Triplanar };
    Mapping mapping = Mapping::Uv;
    glm::vec2 uvScale{1.0f}; // Uv: multiplier; Box and Triplanar: tiles per metre
    // Above 0: holes where the base colour map's alpha is below this, in the
    // scene and in shadows. Upload that map as TextureKind::Cutout.
    float alphaCutoff = 0.0f;
    bool doubleSided = false; // drawn from behind too (else culled)
    // Which way the back of a double-sided surface faces. Flip: toward the
    // viewer, as on a sheet of metal. Keep: as authored, for foliage, whose
    // normals are bent outward so a crown shades as one round shape.
    // Auto: Keep with an alphaCutoff, else Flip.
    enum class BackNormal : uint8_t { Auto, Keep, Flip };
    BackNormal backNormal = BackNormal::Auto;
    // Above 0 (to 1): soft light and dark patches, about macroTile metres from one
    // to the next, laid over the base colour so that its repeats do not show on
    // large surfaces. The average brightness stays. Not for skinned meshes.
    float macro = 0.0f;
    float macroTile = 17.0f;
    // Projected maps only: patches about a repeat wide read the maps from random
    // places and blend, so big surfaces show no grid. For irregular textures
    // (rock, soil, grass, plaster), not for ones with a pattern.
    bool noRepeat = false;
    // The base map is a film of sheet x sheet pictures (0: it is one picture). An item then
    // says with emissive.r which one it shows, with emissive.g how strongly.
    uint32_t sheet = 0;
    // Below 1: see-through. The matte part of the surface covers this share of what
    // is behind it (times the base colour map's alpha); highlights and mirrored light
    // stay whole, more of them toward grazing angles, as on glass. Drawn after
    // everything opaque, farthest first; casts no shadow and stands outside ambient
    // occlusion. With doubleSided its far side shows through the near one. Replaces
    // the alphaCutoff.
    float opacity = 1.0f;
    // Open ground (world::Ground): four other materials share the surface, by the weights its
    // mesh carries (uv.x, uv.y, tangent.w, and the rest). Set all four; nothing else here counts
    // but the factors of roughness and occlusion.
    std::array<MaterialHandle, 4> ground{};
    // Moves in the wind: metres at 1 m over its foot (grass 0.08, a tree 0.012). Grows with height.
    float sway = 0.0f;
    // See-through boxes (the unit cube, stretched): a more solid band this many
    // metres wide along every edge, so that a clear pane can be seen. 0 = none.
    float rim = 0.0f;
};

} // namespace forge
