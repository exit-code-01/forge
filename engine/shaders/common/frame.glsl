// common/frame.glsl - per-frame data (set 0, binding 0): the ONE GLSL copy of
// FrameUbo in Renderer.cpp (std140). Keep the two in step.

const int kMaxPointLights = 16; // must match Renderer::kMaxPointLights (and fit a half uint)
const int kMaxShadeBoxes = 4;    // must match Renderer::kMaxShadeBoxes
const int kCascades = 3;        // must match kShadowCascades in Renderer.cpp

// The shadow image of the point lights: must match LampShadows.hpp.
const float kLampTile = 384.0;
const float kLampBorder = 4.0;
const float kLampNear = 0.35;

layout(set = 0, binding = 0) uniform FrameData {
    mat4 viewProj;
    mat4 lightViewProj;  // cascade 0
    vec4 cameraPos;      // xyz used
    vec4 lightDirection; // xyz: surface -> light, normalized
    vec4 lightColor;     // rgb * intensity
    vec4 fogColor;       // rgb: linear fog color, a: density per meter (0 = off)
    vec4 ambientSky;     // rgb: irradiance-ish tint for normals pointing up
    vec4 ambientGround;  // rgb: same, for normals pointing down
    vec4 counts;         // x: number of active point lights, y: of shade boxes,
                         // z: ground mist per metre at its base, w: how it thins out upward
    vec4 pointPosRadius[kMaxPointLights]; // xyz: world position, w: radius
    vec4 pointColor[kMaxPointLights];     // rgb * HDR intensity, a: its shadows (LampShadows::code)
    // Sky (ADR-030), read by sky.frag.
    mat4 invViewProj;    // clip -> world (sky view rays)
    vec4 skyZenith;      // rgb
    vec4 skyHorizon;     // rgb, a: panorama yaw (radians)
    vec4 skyGround;      // rgb, a: panorama's index in uTextures (ADR-038)
    vec4 skySun;         // rgb: disc radiance, a: cos(angular radius) (> 1 = no disc)
    vec4 skyParams;      // x: panorama on, y: panorama intensity, z: fog distance, w: halo
    // Shadow cascades (ADR-033), read by mesh.frag.
    mat4 cascadeViewProj[kCascades]; // world -> cascade light clip (xy -1..1, z 0..1)
    vec4 cascadeTexel;   // xyz: world size of one shadow texel per cascade
    vec4 shadowParams;   // x: fade start (m), y: fade end (m), z: blend band (uv), w: normal offset (texels)
    vec4 screen;         // xy: 1 / the scene's size in pixels, z: 1 = show ambient occlusion
    // Temporal anti-aliasing (R8). viewProj and invViewProj include the jitter.
    mat4 prevViewProj;   // world -> clip in the last frame, without its jitter
    vec4 jitter;         // xy: how far this frame's picture is shifted, in pixels, z: a different
                         // number in each frame, 0..1, w: 1 = frames are averaged over time
    vec4 lampShadows;    // x: 1 / how many lights have a row of tiles in the shadow image,
                         // y: seconds, for the wind, z: height of the mist's base
    // Rooms the open sky does not reach (ADR-038), read by mesh.frag.
    vec4 shadeMin[kMaxShadeBoxes]; // xyz: world corner, w: share of the ambient light inside
    vec4 shadeMax[kMaxShadeBoxes]; // xyz: world corner, w: metres over which it fades outside
    vec4 walker; // xyz: feet of who walks through the plants, w: radius (0 = nobody)
}
frame;
