# Architecture Decisions

An ADR-lite log. Each entry captures a decision, why it was made, and enough
context that future-me doesn't relitigate it without new information.

## ADR-001 — Engine as a static library, executables stay thin

The engine is a static library (`forge::engine`); `sandbox` (and later
`editor`) are thin executables that link it. This forces a real public/private
boundary from day one: anything a consumer needs must be deliberately exposed,
not reached into. It keeps build times honest, makes the API surface reviewable,
and means the same engine binary backs every tool without a shared-object
loader dance. Shared libraries and plugin loading are deferred until there's a
concrete need.

## ADR-002 — Public headers under `engine/include/forge/`, privates under `engine/src/`

Public API headers live in `engine/include/forge/`; implementation and private
headers live in `engine/src/`. CMake exposes `include/` as PUBLIC and `src/` as
PRIVATE on the engine target, so consumers physically cannot include an
internal header — the include path isn't there. If sandbox ever needs an
engine internal, that's a signal to design a public API for it, not to widen
the include path. The `forge/` prefix namespaces our headers against any
dependency we vendor later.

## ADR-003 — Dependencies via pinned FetchContent, added only when first consumed

Third-party libraries come in through CMake FetchContent, pinned to a specific
commit/tag, and are added only when code actually consumes them — not
speculatively. At P0 there are none. This keeps the dependency graph minimal
and auditable, makes builds reproducible without a separate package manager,
and ensures every dependency has a real, traceable reason for being present.
Warning flags stay PRIVATE to our targets so third-party warnings never become
our problem.

## ADR-004 — GLFW over SDL2 for windowing and input

GLFW is our windowing/input library, chosen over SDL2. It has a smaller surface
area, a Vulkan-first design (`GLFW_NO_API` + `glfwCreateWindowSurface` fit our
renderer exactly), and no baggage from audio/gamepad/networking subsystems we
already cover with dedicated libraries. The choice is trivially reversible
because GLFW is fully encapsulated behind `forge::Window` — only `Window.cpp`
includes GLFW headers, and it does so under `#define GLFW_INCLUDE_NONE` (GLFW's
default of pulling in system OpenGL headers breaks on Vulkan-only machines that
lack `GL/gl.h`; the define is mandatory anywhere GLFW is included). Swapping to
SDL2 later would touch exactly one translation unit, not the whole codebase.

## ADR-005 — No `AlignConsecutive*` formatting; code conforms to the tool

Our canonical `.clang-format` deliberately leaves `AlignConsecutiveAssignments`
and `AlignConsecutiveDeclarations` off. Column-aligning consecutive `=` signs or
declarations looks tidy, but editing one line in an aligned block re-spaces its
neighbours, turning a one-line change into a multi-line diff that pollutes
`git blame` — a real cost over an 18–30 month project where blame is a debugging
tool, not decoration. So the formatter stays boring and the code conforms to the
tool rather than the reverse: no hand-aligned columns for clang-format to fight.
The rule and this rationale are cross-referenced in the header comment of
`.clang-format` itself, which is the canonical source. (Process note: an ADR
number only exists once it is a row in this file — referencing a number
elsewhere without logging it here is the violation that created this entry's
retroactive gap.)

## ADR-006 — Input: per-window state, latched edges, GLFW-mirrored keycodes

Input lives as per-window `forge::Input` state that GLFW callbacks write into
(via the window user-pointer) and game/editor code reads through `window.input()`.
Edge detection uses per-frame *latches* rather than the classic current-vs-previous
array diff: a press/release sets a flag that survives until the next `newFrame()`,
so a key tapped and released within a single frame is never lost — the diff
approach silently drops those sub-frame taps. `forge::Key` values numerically
mirror GLFW's keycodes 1:1, eliminating a translation table; the pairing is
enforced by `static_assert`s in `Input.cpp`, so a GLFW renumbering becomes a
compile error instead of a runtime bug. `GLFW_REPEAT` is deliberately ignored:
OS key-repeat is a text-input concern (a P7 char-callback matter), not gameplay
input — which is exactly why holding a key logs once through `wasKeyPressed` but
continuously through `isKeyDown`.

## ADR-007 — Logging: stable `FORGE_*` macros over a single `write()` choke point

Logging is a thin `forge::log::message()` template behind four macros
(`FORGE_TRACE/INFO/WARN/ERROR`) that all funnel through one `write(Level,
string_view)` function. The call-site contract — `FORGE_INFO("x = {}", x)` — has
not changed since P0, yet the backend has since grown timestamps, per-level ANSI
color, a runtime min-level filter, and a mutex: none of that touched a single
call site, which is the entire payoff of the choke point. Three deliberate
properties: (1) the level check happens *before* `std::format` runs, so a
filtered-out message costs one branch and never formats its arguments; (2) colors
and the TTY check are cached per-stream and auto-disabled when output is
redirected, so log files stay plain text; (3) the mutex wraps only the final
`fprintf`, because interleaved half-lines from two threads are worse than the
tiny cost of serializing the write. `std::format` (C++20) means no `printf`
format-string/argument mismatches — the compiler checks them. A file/async sink
is a P5+ concern; it will be another `write()` implementation, not an API change.

## ADR-008 — ECS: sparse-set storage with generational entity handles

The ECS uses sparse-set storage (the EnTT family, sized for readability over
raw speed): each component type `T` gets a `Pool<T>` holding a big holey `sparse`
array (entity index → dense slot) and two small packed arrays (`dense` entity
indices + parallel `data`). Iterating "every Transform" therefore walks one
contiguous array — the cache behavior that is the whole reason ECS exists.
Removal is O(1) swap-and-pop, which is *why* iteration order is unspecified and
why you must never remove a component from inside an `each()` over that same
pool. An `Entity` is not an object but a handle: a 32-bit slot index plus a 32-bit
generation counter. Destroying an entity bumps its slot's generation, so every
outstanding handle to that slot becomes detectably stale (`alive()` returns
false) instead of silently aliasing the slot's next occupant — the ABA bug made
impossible by construction. Freed indices are recycled to keep the arrays dense.
Threading is intentionally absent: the registry is single-threaded until systems
exist (P4+), at which point parallelism happens *across* systems, not inside the
registry. The two-component `each<A,B>()` walks A and filters by B; picking the
smaller pool to drive is a P4 optimization the API is already shaped to absorb.

## ADR-009 — Vulkan via volk; `VkInstance` ownership hidden behind `VulkanContext`

Vulkan entry points are loaded with volk (`volkInitialize` → `volkLoadInstance`),
not linked against `vulkan-1`. This is the decision that lets the engine *build*
on any machine — including CI — with only the pinned Vulkan-Headers and no LunarG
SDK installed: the loader is `dlopen`'d at runtime, so a driver-less box fails
loudly at construction (`"Vulkan loader not found"`) rather than failing to link.
The `VkInstance` lives inside `forge::VulkanContext`, RAII in the same shape as
`Window` (ctor acquires loader → instance → GPU enumeration; dtor destroys). Two
encapsulation choices matter: (1) the public header does *not* include any Vulkan
header — it forward-declares `VkInstance` via the same `typedef struct
VkInstance_T*` that Vulkan itself uses, which is byte-identical and standard-legal,
so `<volk.h>` stays confined to `VulkanContext.cpp`; (2) validation layers are
enabled only in debug builds and only when `VK_LAYER_KHRONOS_validation` is
actually present, so dev builds get the single highest-value Vulkan debugging
tool for free while ship builds and SDK-less machines simply log that it is off.
At P2.0 the context stops at enumeration — it lists GPUs and logs each one;
physical-device selection and queue families are P2.1.

## ADR-010 — Vulkan 1.3 minimum: dynamic rendering + sync2; scored device selection

The engine requires Vulkan 1.3 and renders with *dynamic rendering* plus
*synchronization2* — no `VkRenderPass`, no `VkFramebuffer`, ever. Render-pass
objects exist for tiler GPUs and add ~150 lines of ceremony per pass
configuration; dynamic rendering is the API shape modern engines (and our P3
PBR pass) actually want. Raising the floor to 1.3 is what buys this: hardware
that can't do 1.3 (2015-era GPUs) is not our audience. Device selection is a
scored filter, not a "pick first": a GPU is eligible only if it offers 1.3, a
graphics queue, present support *for our actual surface*, `VK_KHR_swapchain`,
and the two features above — then discrete beats integrated by a wide margin.
Ineligible hardware is skipped with a logged reason, never silently. Queue
policy: prefer one combined graphics+present family (virtually universal, lets
the swapchain use exclusive sharing); separate families are accepted as a
fallback. Process note: `Renderer.cpp` is the second and last TU that includes
GLFW — `glfwCreateWindowSurface` and nothing else — a deliberate, bounded
exception to ADR-004's "exactly one translation unit."

## ADR-011 — Shaders: checked-in SPIR-V, embedded into the binary by pure CMake

GLSL sources live in `engine/shaders/` next to their compiled `.spv`, and the
`.spv` is the *committed* artifact. At configure time, `cmake/EmbedShaders.cmake`
hex-dumps each `.spv` into a generated header of `uint32_t` arrays
(endian-corrected 32-bit words — exactly what `vkCreateShaderModule` wants), so
shaders are compiled into the executable. Three problems die at once: no
runtime shader paths to resolve (the classic "works from my IDE, breaks from
the terminal" bug), no Vulkan SDK required to *build* (CI and fresh clones stay
green — the same philosophy as volk in ADR-009), and no shader/binary version
skew. Committing a build artifact is normally a smell; here it is the
deliberate escape hatch that keeps `glslc` a dev-machine-only tool — the
`forge_shaders` CMake target (which only exists when the SDK is found)
recompiles GLSL → SPIR-V into the source tree, and the result gets committed
like any other change. This scheme is for the engine's own built-in shaders;
P5's asset pipeline owns user/game shaders and hot reload, and will replace
none of it.

## ADR-012 — Shader data policy and clip-space conventions live in ONE place

How data reaches shaders is a policy, not an ad-hoc choice per call site:
*per-frame* data (camera matrix, lights) goes in one persistently-mapped
uniform buffer per frame-in-flight, bound as descriptor set 0 — the fence that
guards the frame slot also makes its UBO safely writable, no extra sync;
*per-draw* data (model matrix) goes in push constants, staying within the
128-byte floor Vulkan guarantees (a mat4 is 64 — relying on the common 256 is
how you ship something that breaks on someone else's GPU); *per-mesh* data
(vertices/indices) is device-local, filled once through a staging buffer at
load time. Vulkan's clip-space differences from OpenGL are centralized in the
Renderer and nowhere else: `GLM_FORCE_DEPTH_ZERO_TO_ONE` is defined on the glm
*target* (a partial define is an ODR bug that renders as subtly-wrong depth),
the projection Y-flip (`proj[1][1] *= -1`) happens inside `drawFrame`, and the
resulting front-face winding (COUNTER_CLOCKWISE for CCW-authored geometry —
*empirically verified by painting normals as colors*, after a confident paper
derivation of CLOCKWISE shipped an inside-out cube) is set in exactly one
pipeline. Apps hand the engine a `Camera` and never learn Vulkan's axes.
Allocation stays raw vkAllocateMemory per buffer; VMA is the documented
trigger point when P5 asset streaming multiplies allocation counts.

## ADR-013 — Texturing lands before image loading: procedural placeholder, stb deferred

P3.2 builds the complete texture pipeline — `VkImage` + staging upload, a
GPU-side `vkCmdBlitImage` mip cascade, trilinear `VkSampler`, combined-image-
sampler descriptor — but feeds it a *procedurally generated* checkerboard, the
engine's built-in placeholder albedo. stb_image is deliberately NOT added yet:
ADR-003 says a dependency arrives with its first real consumer, and decoding
PNGs is P5's job (asset import), not P3's. The lesson of P3.2 is the
*machinery*, which is byte-identical whether texels come from a generator or a
file; deferring stb also keeps CI free of file-path/asset questions. Format
policy: albedo is `R8G8B8A8_SRGB`, so the hardware linearizes on sample and
the shader never hand-rolls `pow(2.2)` — the same "sRGB at the edges, linear
math inside" rule the swapchain already follows. Mips are generated at upload
(blit each level from the one above) rather than shipped, fine for generated
and P5-era imported textures alike until a real asset cooker exists. Sampler
anisotropy is off because it is a device *feature* we have not requested;
that request belongs with P5's oblique-floor test scenes, where it earns its
cost visibly.

## ADR-014 — Shadows: one directional 2048² map, PCF, rasterizer depth bias

Shadow mapping is the classic two-pass scheme: render scene depth from the
light's point of view into an offscreen D32 map (a depth-only pipeline — one
vertex shader, zero fragment stages, zero color attachments), then at shading
time reproject each fragment into light space and hardware-compare its depth
against the map. Policy decisions, each with its reason: (1) rasterizer-level
*depth bias* (constant 1.25, slope 1.75) fixes acne at render time — it
slope-scales per triangle, which no shader-side epsilon can do; (2) the
comparison sampler uses LINEAR filtering (free hardware 2×2 PCF per tap) under
a 3×3 kernel, and CLAMP_TO_BORDER with a *white* border so "beyond the map"
reads as lit, never as a wall of shadow; (3) the shadow pass culls *nothing* —
front-face culling (the usual peter-panning trick) leaks light through thin
receivers like our ground slab, and the bias already covers acne; (4) the
light's ortho box is fixed (±6, 0.1–20) because the demo scene is fixed —
fitting it to a real scene's bounds, and cascades for large worlds, are
documented follow-ups for when such scenes exist (P5+), not speculative code
today; (5) NO Y-flip on the light matrix: the map is rendered and sampled
through the same matrix, so the convention cancels — only the swapchain path
flips (ADR-012). Shadows attenuate *direct* light only; ambient survives,
because a shadow is the absence of one light, not the absence of light.

## ADR-015 — Jolt behind a pimpl seam; fixed 60 Hz steps through an accumulator

Jolt v5.2.0 comes in as pinned FetchContent (`SOURCE_SUBDIR Build` — its CMake
project is not at repo root), with three build-option overrides that each
prevent a real failure mode: `USE_STATIC_MSVC_RUNTIME_LIBRARY OFF` (Jolt
defaults to /MT while the rest of our world is /MD — mixed CRTs are a
link-time bomb), `INTERPROCEDURAL_OPTIMIZATION OFF` (LTO makes dev links
crawl; revisit for P10 packaging), and all sample/test/viewer targets off.
Jolt's headers are SYSTEM includes and the library links PRIVATE: exactly one
translation unit (`src/physics/PhysicsWorld.cpp`) includes Jolt, the same seam
discipline as GLFW behind Window and Vulkan behind Renderer — consumers see
glm types and opaque `BodyId` handles (Jolt's index+sequence packing rides
inside, so stale handles stay detectable). The collision taxonomy is the
canonical two-layer minimum (NonMoving/Moving; static-vs-static never reaches
the narrow phase) — more layers arrive when gameplay needs them, not before.
Simulation advances in FIXED 1/60 s ticks fed by an accumulator with a 0.1 s
frame clamp: variable steps make contacts springy and non-deterministic, and
the clamp turns a debugger pause into one slow frame instead of a 40-tick
catch-up stampede. Documented consequence (learned the honest way): feeding
`update()` bulk time simulates LESS than asked — callers step in frame-sized
slices. Units are meters/kilograms/seconds, Y-up, matching the renderer 1:1.
Render-side interpolation between ticks is deferred to P8 (invisible at
60/60); body-capacity caps (1024) are demo-sized and revisited at P10.

## ADR-016 — Asset import is a border crossing: tool formats in, plain data out

Importers convert tool formats (OBJ/glTF via Assimp v5.4.3, PNG/JPEG via
stb_image) into plain CPU data — `Vertex[]` + `uint32[]`, RGBA8 texels — and
that is the WHOLE contract: loaders never see a Vulkan type, the renderer
never sees a file, and hot reload falls out for free (reload file, walk the
same upload path). Each library owns exactly one TU under `src/assets/`.
Pinning: Assimp by release tag with importers OPT-IN per format (the
all-importers build is enormous; a format is enabled when assets actually
ship in it); stb by exact master commit SHA, dated in `Dependencies.cmake`,
because stb has no release tags. Two Assimp build overrides matter: static
CRT/`BUILD_SHARED_LIBS OFF` alignment, and `ASSIMP_INJECT_DEBUG_POSTFIX OFF`
— Assimp CACHE-writes `CMAKE_DEBUG_POSTFIX` globally, silently renaming OUR
libraries. Conventions crossing the border: `aiProcess_FlipUVs` maps OBJ/GL's
bottom-up V to our image-style UVs (v=0 top, matching stb rows and Vulkan),
and everything is forced to RGBA8 (one texel format engine-wide, ADR-013).
Committed test assets are procedurally GENERATED with provenance
(`tools/gen_torus.py`, scripted crate.png): no license questions, no
downloads, hermetic CI, and deterministic regeneration — a restored asset is
byte-identical to the committed one. Import failure throws and the headless
asset smoke fails CI loudly; a broken asset is a broken build.

## ADR-017 — Renderer resources: handle tables, descriptor sets split by frequency

GPU resources live in renderer-owned tables behind opaque `MeshHandle` /
`TextureHandle` indices, and a frame is `drawFrame(camera, span<DrawItem>)`
where a DrawItem is mesh + texture + model matrix — the scene stays the
app's (later the editor's) business; the renderer just consumes the list.
Descriptor sets are split by UPDATE FREQUENCY, the standard design this
renderer was always growing toward: set 0 is per-frame (UBO + shadow map,
bound once), set 1 is per-material (albedo, rebinds per draw; sorting draws
by material is the P8-era optimization the layout is already shaped for).
The built-in checker is texture 0, created through the same public path real
assets use, so "no assets" is always a renderable state. Hot reload is
`updateMesh`/`updateTexture`: waitIdle, rebuild the resource, rewrite the
SAME descriptor set — handles held by the app stay valid forever, which is
the entire point of handles over pointers. waitIdle is load-time quality by
declared contract; async streaming with per-frame retirement is P8+. The
file WATCHER lives in the app, not the engine: polling mtimes every 500 ms
is 3-platform-portable, imperceptibly latent, and treats a failed reload as
"retry next poll" because tools write files non-atomically.

## ADR-018 — Scripting: C++ owns machinery, Lua owns decisions; errors never kill the engine

Lua 5.4.8 + sol2 v3.5.0 behind `forge::ScriptEngine` (pimpl; one TU includes
Lua — the same seam as every subsystem before it). Lua is pinned to the
OFFICIAL repo and we write the 8-line static-lib target ourselves rather
than trusting a third-party CMake fork; sol2's template weather needs
`/bigobj` on MSVC for exactly that one TU. The division of labor is the
architecture: C++ owns everything real (memory, GPU, bodies), Lua owns
DECISIONS — and the binding surface is chosen by VAULT's future puzzle
vocabulary, not speculation: spawn a body, kick a body, read a body's
position, read input. (A pressure plate is "is that body's position inside
my box" — the primitives are already sufficient.) Error policy is the load-
bearing decision: every load and call is protected; a broken script logs
and the LAST GOOD functions stay live, runtime errors latch after one log
line instead of spamming at 60 Hz, and the P5 FileWatcher makes scripts
hot-swappable — save broken, read the error, save fixed, never restart.
Structure is ONE scene script with onStart/onUpdate hooks; per-entity script
components arrive with the editor (P7) when VAULT's rooms need them.
Rendering of script-spawned bodies stays the HOST's business via a single
onBoxSpawned hook — the engine does not decide what things look like.

## ADR-019 — Editor: embedded EditorUi over an internal hook; the scene IS the ECS

Dear ImGui v1.92.8 + ImGuizmo (master-SHA pinned; no usable release tag since
2021, and its upstream CMake project is deliberately skipped — it builds a
widget zoo without even wiring imgui includes). Architecture in three
decisions. (1) `forge::EditorUi` owns ImGui's lifecycle and GLFW/Vulkan
backends and draws INSIDE `Renderer::drawFrame` through a narrow
engine-internal hook (`src/renderer/RendererInternal.hpp`) — no Vulkan type
enters public headers, and the include-path rule (ADR-002) physically stops
apps from reaching the seam. The widget API itself is deliberately NOT
wrapped: apps include <imgui.h> and build their own panels, because a
wrapped ImGui is a worse ImGui. (2) The editor edits the ECS: entities carry
Name/Transform/MeshRenderer/Body components, the frame's DrawItems are built
by iterating the registry, and script-spawned bodies become entities — one
scene model serves gameplay, rendering, and tooling. Physics stays
authoritative for dynamic transforms; editor edits go through
`PhysicsWorld::teleport` so colliders never desync from meshes. (3) The
editor ships EMBEDDED in the app rather than as the separate `editor/`
executable ADR-001 sketched — a standalone editor earns its keep when scenes
serialize (P10-era); until then two copies of scene setup would be pure
drift risk. Convention traps recorded for posterity: ImGuizmo performs its
own Y-flip (expects GL-style NDC) so it receives the UNFLIPPED projection,
and imgui.h must precede ImGuizmo.h — an include-sorting formatter will
happily break that, hence the block separation. UI drawn under 125% DPI also
exposed that our capture tooling was silently cropping: fixed by making it
DPI-aware, closing the loop on the P3.1 "off-center cube" illusion for good.

## ADR-020 — Lean P8: audio, particles, and keyframe animation sized to VAULT

P8 ships deliberately lean, scoped by what the sample game actually consumes.
AUDIO: miniaudio 0.11.25 behind `forge::Audio` (one TU, warning-shielded
implementation — the stb/Assimp seam pattern). Backends are dlopen'd at
runtime, so building needs no audio SDK and a device-less machine (CI) gets
a disabled-but-valid engine: play() no-ops, nothing throws — volk's
philosophy applied to sound. Engine-level volume is the only knob; a real
mixer with per-voice control belongs to VAULT's week-5 audio pass.
PARTICLES: CPU burst emitter (`fx::ParticleEmitter`, header-only), rendered
as tiny mesh instances through the ordinary DrawItem path — a few hundred
draws is nothing at this scale, and GPU instancing/billboards arrive when a
profiler asks, not a feeling. Deterministic seed: same burst, same sparks,
filmable twice. ANIMATION: keyframe TRANSFORM clips (`anim::Clip`, position
tracks, lerp, looping) — doors, moving platforms, bobbing drones are VAULT's
ENTIRE animation vocabulary, and this sampling layer is the foundation GPU
skinning stands on later. SKINNED MESHES ARE EXPLICITLY DEFERRED: skinning
is the single most expensive renderer feature to do right (per the game
plan's own ranking), and a first-person game with no player character has
nothing to skin until the art pass proves otherwise. The animated platform's
collider follows via teleport; a proper KINEMATIC body type is the noted
follow-up when platforms must push bodies rather than pass through edge
cases. Lua reach: forge.audio.play and forge.fx.burst — sound and sparks
are gameplay decisions (ADR-018), so scripts own them.

## ADR-021 — VAULT week 5: a small mixer and a per-room light seam

The lean-P8 promise (ADR-020) came due: VAULT wanted an ambient bed, a music
underscore, and mood lighting that changes room to room, and the single
engine-volume knob could not carry it. Two minimal seams, both shaped by what
the game asked for, nothing more. AUDIO grew from one fire-and-forget play()
into a small self-owned mixer: every voice is now a `ma_sound` this engine
owns, carrying its OWN volume. This also fixed a latent bug — the old play()
set miniaudio's MASTER volume per call, so the last SFX silently re-leveled
every other voice. One-shots are decoded, played, and reaped by update()
(erase-remove on ma_sound_at_end); looping voices (ambient/music) are
STREAMED, not decoded into RAM, and return a `SoundHandle` for later
setVolume()/stop(). Still no 3D spatialization: VAULT is rooms and corridors,
and positional audio is weight a corridor game never spends. Lua reach:
forge.audio.loop/set_volume/stop. LIGHTING: the key light was a hardcoded
warm constant baked into drawFrame; week 5 lifts it to app-settable state on
the renderer (`Renderer::setLighting(color, dir)`) with the old warm value as
the default, so any scene that never calls it looks byte-identical to before.
A zero direction means "keep the current angle" — retint without re-stating
geometry. Because lighting mood is level data (ADR-018), scene.lua owns it:
`forge.render.set_light` driven by player z, easing between rooms with a
per-frame lerp so crossing a doorway fades colour over ~0.4 s instead of
snapping. The audio beds are two committed, deterministic generators
(tools/gen_music.py — stdlib wave, seamless equal-power crossfade loops), the
same procedural-provenance discipline as gen_sounds.py and gen_textures.py:
nothing in the tree that a script can't rebuild.


## ADR-022 — VAULT week 6: a menu FSM and checkpoint recovery

Week 6 closed the loop VAULT was missing: a way to START a run, PAUSE it, and
be TOLD you won — plus recovery when the corridor void eats you or a crate.
Two seams, both minimal, both shaped by the game and not speculation. MENU
STATE lives in the HOST, not Lua: a four-state machine (Title / Playing /
Paused / Won) layered over the existing play mode. Game/menu state is the
host's business (it owns the window, the cursor, the render loop); the script
only SIGNALS transitions it alone can know — `forge.game.win()` fires once the
finale clears, and the host raises the Won screen. Esc drives the machine in
play mode (Title/Won quit, Playing<->Paused toggle); the editor (Tab) keeps
its old Esc = quit, because the editor is a dev tool orthogonal to game state.
A single `simRun` boolean gates ALL gameplay simulation — movement, glove,
script.update, physics.update, animation, sparks — so the non-playing states
FREEZE the world behind their menu instead of running it blind under an
overlay. The menus are ImGui (already in the tree for the editor/HUD); no new
UI layer for three centred windows. CHECKPOINTS + VOID RECOVERY are Lua, since
they're level logic (ADR-018): scene.lua advances a checkpoint as the player
crosses each room's near wall, and respawns the player (or a fallen crate) to
the last safe spot when it drops below the void plane or on a manual R press —
this closes the flagged corridor-void crate-loss bug. The one engine gap it
needed: `PhysicsWorld::setCharacterPosition` (warp the CharacterVirtual and
zero its velocity — the controller owns position, so Lua can't teleport it
directly), exposed as `forge.player.teleport`. RESTART is a SOFT reset
(`resetGame()` in Lua): it returns every mutable thing — player, crates, plate
and laser latches, drone, and re-spawned shattered glass — to its start
WITHOUT rebuilding geometry, because destroyed entities can't otherwise
return and a full scene rebuild is a bigger hammer than a restart needs. A
hard `rebuild` remains the noted follow-up if a room's geometry ever needs to
change on restart.

## ADR-023 — VAULT week 7: coplanarity, plate feel, and a hint seam

Polish week, driven by playtest notes. Z-FIGHTING: doors were 0.4 m thick —
exactly the wall thickness — and 2.2 m wide — exactly the doorframe top
piece's width — sharing a z-centre, so an OPEN door slid up into perfectly
coplanar faces with its frame and shimmered. Doors are now 0.32 m, recessed
4 cm inside the frame: no coplanar pair exists in any door state, and the
recess reads as a door sitting IN a frame rather than a slab painted on the
wall. Geometry lesson logged: never give two touching boxes the same
face plane unless one hides the other. PLATE FEEL: pressure plates now
visibly sink ~8 cm when pressed and ease back up. The trick that keeps it
cheap: the DETECTION region is a fixed overlap box in space; only the visual
slab animates, so the puzzle logic never chases its own moving sensor. Pure
Lua, no engine change. TIMED PLATES: plates gain an optional holdTime — the
signal persists N seconds after the weight leaves. R4 was redesigned around
it: one crate (was two), two plates; weigh one with the crate, press the
other with your body, sprint the door before the hold expires. First
mechanic where TIME is the resource, built entirely in the generic plate
system. HINT SEAM: one new engine hook, forge.hud.set_hint(text) — the
script owns the WORDS (level knowledge, ADR-018), the host owns the pixels
(top-centred HUD line). Scripts push only on change. QoL alongside: the
crosshair flares amber when the glove's raycast lands on a grabbable body
(same test the click runs, so the affordance never lies), door motion plays
a motor thunk, and the key legend now lists Q/R. Looping-room designs for a
possible week 8 are banked in docs/PUZZLE_IDEAS.md — five candidates, two
picked, engine gaps per idea named up front.

## ADR-024 — VAULT week 8: the loop pass is pure data (and a plate bugfix)

Rooms 9 and 10 — the Relay Ring and the Atrium from docs/PUZZLE_IDEAS.md —
shipped with ZERO C++ changes and no rebuild: the week-7 exe ran the new
content off a scene.lua edit alone. That was the selection criterion paying
out: every generic system (plates with parkId/holdTime, lasers, doors,
glass, crates, checkpoints, lighting, hints) is data-driven, so new rooms
are new TABLE ENTRIES plus geometry. Three small generalisations were the
whole cost: doors2 entries take an optional x (side-facing cage gates sit
off the room axis), lasers2 take an optional maxDist (the ring's beams span
13.2 m; the old 9.2 was silently load-bearing), and glass panes carry their
own respawn scale (Glass 10 faces sideways — the shared z-thin scale no
longer fits all). R9 is the Relay Ring as a C-circuit: knee-high beams a
grounded crate cuts, each gate held open by the beam BEHIND it — place,
walk through, glove-pull the crate after you, and the gate closes at your
heels. R10 is the Atrium: three alcove wings (drone-park cage, timed
body-press cage, glass you spend a retrieved crate on), three hub plates,
one exit. BUGFIX found by design review, not playtest: Jolt's
CharacterVirtual is not a broadphase body, so physics.overlap NEVER saw the
player — every "stand on the plate" beat (R4's sprint, R10's timed cage)
was silently impossible. Fixed in Lua, not the engine: plates also test the
player's position against their region (playerNear, tight 0.15 margin so
the hub's plate row can't be double-pressed from between two plates).
Verified live: standing on R1's plate now opens Door 1 with no crate.
The finish line moved from z -104.4 to -138.4; checkpoints, the lighting
ladder, and the hint ladder each grew two rungs to match.

## ADR-025 — VAULT week 9: the colour language, on a texture budget

Week 9 is the expanded master prompt's art/feel week, mapped onto this
track's build. Two of its laws were unmet and affordable; both shipped.
READABLE PUZZLE LANGUAGE ("colour coding is law: orange = interactable,
red = locked/hazard, green = solved/powered"): the honest carrier is
emissive materials under an HDR pipeline, and that engine week hasn't
happened — so the stand-in is ALBEDO: three deterministic tints of the
metal texture (gen_textures.py, refactored so metal.png stays
byte-identical) and ONE new engine seam, forge.scene.setTexture(name,
texture), behind a host-side texture registry that replaced the
onSpawnEntity if-chain. Doors and cages spawn red and flip green as they
open; plates spawn orange and go green under weight; laser receivers go
green when their circuit condition is met. The seam is deliberately
name-based on both sides: when HDR + emissive land (ENGINE_GAPS.md), the
Lua call sites don't change — the host just resolves the same names to
richer materials. EVERY INTERACTION ANSWERS BACK ("light + sound +
particle within 100ms, no silent state changes"): every plate, door, and
laser state change now fires its retint, its sound, and an fx.burst in
the same frame — door steam at the base, plate puffs, receiver sparks.
AUDIO PASS: chime.wav (checkpoints + the win — reward, not alarm) and the
drone's voice, beep_ok/beep_no — the SPARK principle from the prompt
("personality is animation" and beeps, no text) at our drone's scale: it
now ANSWERS Q commands instead of borrowing the player's grab/jump
sounds. Bookkeeping: ENGINE_GAPS.md created per the prompt's rule 6,
back-filled from ADRs 018-024 so the ledger is complete, with the three
open gaps (kinematic platform, HDR+emissive, skeletal animation) costed.
resetGame retints explicitly — clearing latches skips the change
handlers, so green would otherwise survive a restart.

## ADR-026 — VAULT week 10 (ship): settings, save/continue — and what got cut

The prompt's ship-week list is menus, settings (resolution/quality/
rebinding), checkpoints/save, soft hints. Menus (week 6) and soft hints
(week 7 objective lines) already exist, so week 10 is settings + save.
SETTINGS ship as the three knobs a player of THIS game actually reaches
for — mouse sensitivity, invert Y, master volume — living in the pause
menu, persisted to a deliberately dumb settings.ini (key=value, no
sections, unknown keys ignored, malformed values keep defaults: settings
must never crash the game). Resolution/quality pickers and key rebinding
are CUT with reasons: the renderer has no quality tiers to pick between,
the window is freely resizable already, and rebinding is an input-layer
week the schedule spends better on feel — logged as scope debt, revisit
only if playtesters ask. One engine seam: Audio::setMasterVolume (the
mixer's one missing knob; per-voice volumes compose on top).
SAVE/CONTINUE rides the existing checkpoint ladder instead of inventing a
save system: the script tracks 'furthest' (curCp rewinds on restart,
furthest never does), reports new bests through forge.game.save_checkpoint
-> the host persists it in the same ini and offers Continue (button + C)
on the title, which calls the script's resumeAt(n). The split is
deliberate: the SCRIPT owns what a checkpoint number means, the HOST only
stores it. Resuming is safe-by-construction because every room is
self-contained (its crates spawn in-room) — a fresh-state run that starts
deep, no latch replay. Continue does not reset furthest; Restart does not
erase it — "my best run" survives both.

## ADR-027 — Week 11 character pass: real models + rigid-rig animation, no skinning

The prompt's animation chapter asks for UNIT-7 arms, a SPARK rig, and
skeletal blending. The art direction answers it cheaper: EVERY character
in VAULT is a machine, and machines articulate at joints between RIGID
parts — so the affordable rig is "several entities + orientation", not
skinned meshes. The deferred skeletal gap stays deferred, now with
evidence instead of a hunch. Three small engine seams landed:
(1) MODEL REGISTRY — every OBJ in assets/models/ becomes spawnable under
its filename stem; forge.scene.spawn grows an optional trailing mesh arg
(nil = unit cube, unknown names fall back to it), so no existing call
site changed shape. (2) forge.scene.setRotation(name, eulerDeg) — writes
the VISUAL transform only; box colliders stay axis-aligned, so scripts
rotate colliderless parts (SPARK, the glove, future machinery).
(3) anim::Clip euler tracks (sampleEuler, degrees, linear, both tracks
looping on the clip's shared duration) — rotation curves for rigid rigs;
keep key steps under 180 degrees; quaternion slerp arrives with skinning
if an organic character ever demands it. ASSETS: tools/gen_models.py
composes eight OBJs from boxes and cylinders (hard normals / smooth
sides, CCW-outward per ADR-012) — crate, plate, door, emitter, receiver
in UNIT BOUNDS so spawn scale keeps meaning what it meant, and
drone_body, drone_eye, glove REAL-SIZE because rotated proportions must
survive. metal_blue.png (blue = SPARK, completing the colour law) is
generated LAST so the shared rng stream keeps every earlier texture
byte-identical. CHARACTERS: SPARK is now a body + eye rig — banks into
turns, flies nose-first, watches the player when settled, answers Q with
a decaying barrel-roll waggle ("yes") or a head-shake with a pinched
aperture ("no"); all procedural Lua on the setRotation seam. UNIT-7's
glove is a host-side viewmodel entity riding the camera in right/up/look
space: walk sway, a carry reach, and throw/grab clips that are the first
consumers of the euler curves — both clips end at zero, so finishing IS
the idle pose. Verified live: grab ring -> carry pose -> throw punch with
the crate mid-flight, plus title-scene renders of every new mesh.

## ADR-028 — Week 12 (PITCH & CATCH): the launch pass — charged glove, bells, and a drone that catches

The owner asked for character, animation, more intuitive levels, and "more
interesting mechanics like shooting maybe". A four-designer/three-judge
panel converged (102 vs 87/88/86) on delivering the shooting FANTASY inside
the non-violent language instead of guns: PITCH & CATCH. Positioning thesis:
VAULT is the only first-person puzzler where the shooting loop ends in a
game of catch with your companion — aim, charge, fire, and SPARK catches
the shot, so pulling the trigger builds trust instead of dealing damage.
Rule 5's no-combat line held; the refusal is logged in the plan's cut list.
FIVE ENGINE SEAMS (~1 day, ENGINE_GAPS.md): input.down (lmb/rmb),
player.look, player.charge + set_throw_speed with the throw moved to
RELEASE-edge (the host owns press-edge disambiguation — a grab-press must
never throw on its release; the script owns the charge CURVE, so feel
tuning stays hot-reloadable), physics.set_velocity, hud.set_reticle.
CHARGED LAUNCH: tap = bit-legacy 11 m/s (0.15 s dead zone), hold = ramp to
25 over 0.9 s; three crossfaded whine loops PLATEAU audibly and click at
full (sound teaches first; R11's one text nudge fires only after three
too-soft hits). Viewmodel: wrist coils 8 cm, full-charge tremble, recoil
clip amplitude scales with charge01, sprint lean. Mass is read back in via
size (throws are velocity assignments): the 1.2-scale heavy cube launches
at ~0.55x — a full charge barely crosses R13's pit, a tap flops.
RESONANCE BELLS: pure Lua impact targets — swept-segment vs expanded AABB
(a 25 m/s crate never tunnels a dish), ring >= per-bell speed latches green
+ gong + wobble clip; softer answers a thunk + "harder". relatch bells
re-arm (R14's timed gate). Instruments, not enemies.
SPARK F COMMAND: point + press — aim ray (which passes LISTED see-through
panes: R14's divider glass is the room key), 0.5 m grid snap, no-fly AABBs
+ straight-line flight validity; refusals reuse the shipped head-shake.
Stationed SPARK is plate weight (parkId path untouched, Q unchanged) and
CATCHES light crates (>6 m/s, approaching, >2.6 m from player): velocity
snap + underside carry + sag-and-recovery, deposit into the nearest
socket/plate within 2.8 m. Heavy crates get the sink-drop-headshake — the
mass rule taught as comedy. Trust arc: first catch flips flinches into
brace lean-ins. Catcher stance and bell-curiosity idles are ROOM-FLAGGED so
the game's most trusted signal never fires where it would mislead.
ROOMS R11-R14 (checkpoints 12-15, win moved to -210.6): R11 The Range
(bells taught tap -> charged -> through-glass), R12 Errand (F taught in
total isolation over a chasm; pad + bridge LATCH so recalling SPARK never
strands), R13 Alley-Oop (catch + heavy rule; snap-socket + heavy plate gate
the door), R14 Duet (parallel lanes: firing aperture, through-glass F
errand, over-the-wall catch; Door 14 opening triggers the reunion orbit).
TWO REAL BUGS the verification rig caught: (1) forge.scene.getPosition
returned the SPAWN TransformC for dynamic bodies — every script read of a
moving crate was frozen (also silently broke week-6's crate-void respawn);
now returns the live physics transform. (2) impact speeds must be read as
max(current, previous frame) — by the frame a segment test sees the crate
inside a target's AABB, Jolt has already REFLECTED the velocity (20 m/s in
read as 8 out); wall-clock position deltas also under-read whenever a slow
frame simulates less time than it took, so speeds come from
physics.velocity via a cached body id, not position deltas.
Verified live (log-confirmed): bell bB RUNG at 20.0 / bA too-soft at 6.9,
full charge white-ring click, F go-there acceptance + grid snap, catch ->
delivered -> socket filled in one flow, TOO HEAVY refusal, trust unlock,
continue-into-R11 from the extended checkpoint ladder. Known minor: socket
occupancy can flicker once as a crate settles (hysteresis added); a glove
grab can pin-fight a crate SPARK is carrying (rare, logged as charm debt).

## ADR-029 — Upgrade pass: HDR renderer, kinematic bodies, and the Assembly zone

After ADR-028 the colour law was carried by texture swaps, not light; moving
platforms could only teleport their riders; and rooms had one directional
light. This pass closes the first two, adds the lighting seams, and builds the
Assembly zone that uses them. ENGINE_GAPS.md lists the new seams (week 13).
RENDERER: the scene renders to an offscreen RGBA16F target. A fullscreen
composite applies exposure and an ACES tone map to the sRGB swapchain, replacing
the old in-shader Reinhard. Bloom is a downsample/upsample chain. The UI is
drawn last, un-tonemapped. Per-draw `emissive` and `tint` land on DrawItem;
the scene gains up to 16 unshadowed point lights, exponential fog, a hemisphere
ambient term, and exposure and bloom controls. The directional shadow frustum
now follows the camera, so every room is shadowed rather than only the area
near the origin. Known cost: shadow texels swim as the camera moves, because
texel snapping is not done.
PHYSICS: `BodyType::Kinematic` and `PhysicsWorld::moveKinematic`. Platforms
sweep to a target with real velocity and carry riders; this closes the gap
noted in ADR-020. `BoxDesc` gains friction, density, and lockRotation.
`overlapBox` ignores kinematic bodies. The character rides moving ground, has
0.1 s coyote time and 0.12 s jump buffering (host side), and gets
`pushCharacter` for conveyors. A head bump no longer leaves stale upward
velocity, which had left the player hanging under door frames.
HOST: fixed a first-frame crash when no Vulkan renderer exists (a script
lighting call hit a null renderer), prop-surfing on held crates, a held crate
wedged behind geometry straining forever (it now drops), a stale body handle
after a held object is destroyed, and unclamped frame time after a hitch. A
name-to-entity index replaces the per-call linear scan, and static bodies stop
re-teleporting when unchanged. Every PNG in assets/textures is addressable by
stem. Feel work covers head bob, fall-scaled landing dip, sprint FOV, camera
shake, pitch-varied footsteps, a glow on the grab target, a context-sensitive
control legend, and HUD stats and toasts. Dev switches: FORGE_DEV (file-drop
Lua console at build/_cmd.lua), FORGE_AUTOPLAY (skips the title), FORGE_TITLE.
AUDIO AND FX: `Audio::play` takes a pitch; `Audio::playAt` with `setListener`
gives distance-attenuated, panned one-shots. Particles carry emissive colour,
capped at 1500. Log lines flush individually, so a redirected log survives a
crash.
SCRIPT API: the forge.* additions are listed in ENGINE_GAPS.md. `game.save` and
`game.load` persist numbers in settings.ini, which is how the run timer keeps
a best time.
GAME: VAULT is the tutorial plus seventeen rooms. Colour is carried by emissive
glow (texture swaps set a matching glow), and each room has its own point
lights and fog. Crates make impact sounds, eight hidden data cores are placed,
and R now also resets the current room's props. R12 is fixed: sprint-jumping
the chasm could skip it by landing on the drone pad, which now ignores the
player's weight. The Assembly zone adds R15 The Belt (a conveyor that runs north
only while a plate is weighed, and carries a crate through a slot the player
cannot fit through), R16 The Carousel (a kinematic lift over an electrified pit,
running only while its plate is weighed) and R17 The Reactor (the finale: a
prism turns the laser 90 degrees onto a receiver, and a battery behind glass
powers a socket; both open the last door).
ASSETS: all procedural, from tools/gen_*.py: ten models, seven textures, and
fifteen sounds. tools/check_assets.py validates them.
VERIFICATION, stated plainly. Verified by scripted runs through the dev console
with log assertions: the intended solutions of the three new rooms, the R12
fix, room reset, and the data cores. The game boots with no script errors and
no Vulkan validation warnings. NOT verified: hands-on play of the new rooms,
audio balance, and the R key edge itself. The lamp, strip, barrel, pipe,
console, and roller models are generated but not placed in any room yet.

## ADR-030 — Asset-pack pass: whole-file models, skeletal animation, and a sky

The owner wants more locations, free third-party packs (Kenney, Quaternius,
KayKit, Poly Haven; see ASSET_SOURCES.md) and a visible animated character.
Three gaps blocked that: the importer read only the first mesh of a file and no
materials, nothing could skin, and the background was a flat clear colour.
This pass closes all three, in that order. ENGINE_GAPS.md lists what stays open.
MODELS: `assets::loadModel` imports a whole file. It reads every mesh in the node
hierarchy with its node transform baked in, and each mesh's material: the
base-colour texture (an external file, or embedded in a GLB) and the base-colour
factor. Vertex colours are ignored. `forge::Model` (renderer/Model.hpp) is the
GPU side: a list of parts, each one mesh, texture and tint. `uploadModel`
uploads it, and a shared `TextureCache` uploads a pack's common atlas once. The
host registers every .obj, .gltf and .glb in assets/models by stem, and
`forge.scene.spawn(..., mesh)` draws all of a model's parts under the entity's
transform. THE OVERRIDE RULE lives in one place, `appendModelDraws`. Entity tint
multiplies each part's tint, and entity emissive is added to each part. A part
with no material of its own (an OBJ without MTL, which is every legacy VAULT
asset) shows the entity's texture, as before. A part with an authored material
shows its own texture times its base colour, unless the entity was given a
named texture (a spawn argument that resolves, or setTexture). A named texture
overrides every part and drops the part colours, so colour-language swaps still
work on imported models. Untextured materials draw a new built-in white
texture (handle 1). Per-model import corrections live in
assets/models/import.ini: `scale`, `rotate` (for odd up-axes) and `hide`
(accessory nodes). Every load logs the model's bounds after correction. The
texture cap went from 64 to 256. A full table now logs once and returns white
instead of throwing mid-frame, and a model that fails to import is logged and
skipped.
IMPORTERS: glTF moved from Assimp to cgltf v1.15 (pinned tag, one TU, the
ADR-016 rule). Assimp 5.4.3's glTF importer drops STEP interpolation and maps
joints by node name. cgltf exposes the spec directly: skins by node index,
normalized and sparse accessors, and embedded images through buffer views.
Assimp's glTF importer is switched off, and Assimp now reads OBJ (+ MTL) only,
through the same node walk. The conventions are unchanged: CCW front faces,
v = 0 at the top (glTF needs no flip, and OBJ keeps FlipUVs), metres and +Y up.
A mirroring node transform flips the winding back.
SKELETAL ANIMATION: an animated file (one with any skin or animation) becomes an
`anim::Skeleton` plus `SkeletalClip`s. The skeleton holds every node in
parents-first order with its rest TRS, the joints (each a node plus its inverse
bind matrix), and the import correction as a root matrix. Clips hold per-node
translation, rotation and scale tracks. LINEAR uses quaternion slerp, STEP
holds, and CUBICSPLINE is imported as linear through its key values (the
tangents are dropped). Non-skinned meshes in an animated file become rigid
parts: one joint on their node, weight 1. So a sword parented to a hand bone,
or a node-animated door, uses the same path. `anim::Animator` (one per entity)
loops, scales speed, holds one-shots on their last pose, and cross-fades two
clips over a set time with a per-node slerp. Interrupting a fade keeps
whichever layer dominates. Each vertex takes up to 4 influences (JOINTS_0 and
WEIGHTS_0, renormalized). On the GPU, a skinned mesh has a SECOND vertex stream
(`SkinVertex`: u16x4 joints and float4 weights), so static meshes keep their
layout. Palettes go in a host-visible storage buffer per frame in flight (set
0, binding 2), sized for 2048 matrices, which is 32 characters of 64 joints.
`DrawItem::jointOffset` selects a draw's slice, pushed as a fourth push vec4
(112 of the guaranteed 128 bytes). mesh_skinned.vert and shadow_skinned.vert are
the skinned twins of the static shaders, so animated characters cast posed
shadows. A draw whose slice does not fit falls back to its bind pose. Entity
rotation and scale apply through the model matrix as usual. Script:
`forge.anim.play(entity, clip[, {loop, speed, fade, restart}])`,
`forge.anim.clips(model)`, and `forge.anim.time(entity)`, which returns the time
and the duration. A headless smoke (`animDemo`) checks STEP, LINEAR, slerp,
looping and the cross-fade numerically at every start.
SKY: a sky pass draws the fullscreen triangle into the HDR target before any
mesh, with no depth test or write. It draws a procedural gradient (zenith,
horizon and ground) plus a sun disc and halo on the key light's direction, in
the key light's colour. An optional equirectangular 8-bit panorama replaces the
gradient, with seam-safe derivatives. The sky takes the scene's fog as if it
stood at the far plane, so the horizon and distant geometry meet at one colour.
The default is the indoor facility sky: dark, cool, below the bloom threshold,
and a few 8-bit steps darker than the old clear colour. API: `Renderer::setSky`
and `forge.render.set_sky({zenith, horizon, ground, sun_size, sun_intensity,
sun_halo, texture, texture_intensity, texture_yaw})`. Each call describes the
whole sky, and missing fields take the defaults. The sky's parameters ride in
the frame UBO's tail (ADR-012), which keeps mesh.frag's prefix declaration
valid. .hdr panoramas were not added: they need STBI_ONLY_HDR and a float
texture path.
TEST SUBJECT: KayKit Adventurers "Knight" by Kay Lousberg (CC0), at
assets/models/knight.glb and recorded in the ASSET_SOURCES.md ledger. A demo
block in scene.lua (marked DEMO, with two call sites) stands it on the tutorial
floor in view of the spawn. It idles and cross-fades into a cheer every six
seconds. It has no collider, so no puzzle changes.
VERIFICATION, stated plainly. Observed in dev runs: Phase 1 fixtures (a
synthetic multi-node glTF with factor-only, external-texture, material-less
and mirrored parts plus a hidden node, and an OBJ with MTL) drew correctly. The
GLB's embedded texture loads. The texture-table fallback was exercised with a
temporarily lowered cap. The knight skins, animates, cross-fades (Idle to Cheer
to Idle, seen in its clip durations), rotates, scales and casts its posed
shadow. Day-sky, sun and panorama settings render. The animation smoke passes,
there are no Vulkan validation messages after each phase or after a window
resize, and the rooms 15-17 sequencer passes 48 of 48. NOT verified: STEP and
CUBICSPLINE on a real file (the knight is LINEAR only; STEP is covered by the
smoke), multiple skins in one file, Z-up or centimetre packs, and the sun disc
in the default indoor view, where it sits behind the player's start.

## ADR-031 — The Surface: a second location, missions, and the E verb

On 2026-11-17 the owner lifted the master prompt's scope rules for this pass
(rule 5's "no dialogue system ... no open areas, no extra zones", and "no
quests"): the game should grow past puzzle rooms into locations, missions and
a visible animated character. What was built is the smallest version of each:
one new location, two missions, one character who says one line at a time. No
dialogue trees, inventory, combat or level streaming. ENGINE_GAPS.md lists the
seams (week 15) and the gaps found.
SEAMS: `forge.include(path)` loads another file into the same Lua state,
protected (an error logs and returns false; the includer carries on), with an
include-cycle guard; `ScriptEngine::includedFiles()` lists every included
path. The host watches each one and, when one changes, re-runs the MAIN
script rather than the module, because modules append to the main script's
tables and a lone re-run would append twice. scene.lua clears the module
globals before including, and each module publishes its global on its last
line, so a broken module is off, not half-stale. HUD: `set_prompt` (a key cap
under the crosshair), `set_mission(title, lines)` (top-right; "[x] " lines dim
green, "[ ] " open; repeated on the pause screen), `say(speaker, text,
seconds)` (one subtitle line, replaced by the next) and `set_fade(alpha)`
(black, under the HUD). Also `forge.game.dev()`,
`forge.render.set_view_distance(m)` (the camera far plane: 100 m indoors,
320 m outside), `forge.player.set_yaw(yaw[, pitch])` and
`forge.scene.has_model(name)`. E is now the interact key; the debug crate
rain fires only with FORGE_DEV and nothing in reach.
KIT, NOT A SECOND ENGINE: scene.lua stays the facility. Before onStart it
publishes VAULT, a kit of the shared tables (plates, bells, sockets, crates,
doors, belts, checkpoints, drone, state) plus helpers (box, sendHome, setCp,
addDoor, win). A module appends real entries, so the Surface's plates, bell,
sockets, belt and cells run on the code that runs R1-R17. Generalisations
that made that possible, each inert for the facility: sockets take an
`accepts` predicate and `grabby` (ease any cell not in the glove: seats you
fill by hand), belts take `y`/`pipY`/`hearX`/`humVol` and may stand still,
SPARK's catcher zones take an x range, SPARK's cruise height is a hook
(`ext.cruiseY`), and the z checkpoint ladder runs only at x < 200. The
location is a position test (x > 200 is the Surface). The location owns the
mood: sky, key light colour and direction, fog, exposure, bloom, view
distance and the HVAC/music bed volumes (ducked outside, no new audio). It
blends from the facility's current key over 1.5 s on arrival and snaps back
on reset; while it owns the mood, scene.lua's room-light ease and hint ladder
step aside.
MISSIONS (missions.lua): a mission is data: objectives with a predicate or an
explicit `Missions.complete`, ordered or not, optional or hidden, with
callbacks. Objectives latch. State lives in a global (it survives hot reload)
and is persisted on every change as mis_<id>_st / mis_<id>_obj in the
forge.game number store. ASCEND is retro-fitted onto the facility without
touching a puzzle: five ordered objectives read the existing checkpoint
ladder (Storage done at checkpoint 6, the Reactor wing at 12, the Launch pass
at 16, Assembly on boarding the lift, the last one on arrival), so it
re-derives on any Continue. SIGNAL is the Surface's: three unordered cell
objectives (predicate: that cell sits in a junction seat), a hidden
"transmit" objective completed by E, and optional surface data cores (8 ->
11 in all).
SAVE: still one checkpoint number. Numbers past the facility's 18 are Surface
respawn points (arrival, relay, ravine, ledge, belt), set by area tests; the
latest is saved, not the furthest, because sub-areas are not a line. Only a
Continue onto one of them loads the mission store; the Surface then re-pins
seated cells, re-latches the ravine pad and re-rings the bell, and every
other state follows from those.
TRANSITION: behind Door 17 the end pad is now the floor of a 12 m shaft with
a kinematic freight lift on it. Boarding with the door open shuts the door,
the lift accelerates to 1.8 m/s past light strips for 8.5 m, the screen fades,
and the player (offset on the lift kept, turned to face north) and SPARK
teleport onto the Surface's lift, 3.3 m down a pit in the head-house; it rises
while the fade and the mood blend come in. Both locations are one world,
400 m apart; nothing streams.
THE SURFACE (surface.lua): a 90 x 90 m valley at x 400, ringed by stepped box
cliffs (8/14/21 m), with the head-house in the south and a relay tower (31 m,
seen from everywhere) in a fenced yard at the centre. THE RAVINE (west, 12 m
wide, full length): its bridge is a door entry that answers to a latched,
SPARK-only pad on a 4.5 m mesa. The pad cannot be seen from the near ground,
standing or jumping (the test raycasts it), only from a lookout climbed in 1 m
ledges to 6 m, 6 m back from the edge. F-station SPARK on the pad. THE LEDGE
(north-east, 4.5 m, 0.3 m stairs): a shed whose door answers to a bell on the
north cliff, 15 m across a drop. Only a full charge (about 24 m/s) rings it;
a tap falls short, a 9 m/s hit thunks, and the missed crate comes home. THE ORE
BELT (east, a 2.5 m terrace): standing on the plate runs a belt 8.5 m up that
drops its cell into an electrified yard. The yard zaps the cell home, and the
player back to the respawn point. Stationed on the blue drop mark, SPARK
catches the cell and sets it in a cradle on the terrace edge (the existing
findDeposit). A cell set by the junction eases into a seat and locks: it is
pinned, and the glove lets go of it. All three seats filled power the tower
(light, emissive, sound, particles and SPARK's reunion orbit) and open the
gate. E at the transmitter ends the run 2.2 s later through the old finish
(best time, fanfare). R resets the current area's loose props, and every area
has a respawn point. WREN is a salvager who keeps the relay to call her
caravan: the KayKit knight (no manifest character qualified), with a box
collider. She idles, turns to you within 8 m, plays Interact when spoken to and
Cheer at the end. E starts or advances her lines: the offer (which starts
SIGNAL), progress with a rotating tip for a missing cell, then a closing line.
DRESSING (surface_dress.lua) is a placement list taken from
docs/SURFACE_ASSETS.md: cliff faces, trees, rocks, props and ground cover,
with box colliders only where the manifest suggests one and the spot is
walkable. Each placement asks `has_model` first. When this was written, 37 of
the 42 srf_ GLBs failed cgltf validation ("invalid glTF"). In each one, the mesh
node is a child of both the source root and the inserted srf_root, because
tools/srf_build.py re-parents the node without removing the old link. Only the five
Survival-kit files load. So the dressing places 19 entities and logs the 159
placements it skipped by model; the rest appear without a code change once
the GLBs are rebuilt (about 330 Surface entities, under the 450 budget).
VERIFICATION, stated plainly. build/_test_surface.lua plays the Surface by
script and passes 122 of 122. It covers both passes, separated by
resetGame(), and a Continue onto the Surface from a simulated fresh launch. It
moves things by teleport and setPosition, and it stands in for two inputs: F
(by setting SPARK's station) and the throw (by setting a velocity). Every
plate, bell, socket, catch, deposit, door, the lift ride, the E path
(`Interact.press`) and the win run for real. While it plays, the host's win
screen is intercepted until the final step. build/_test_all.lua passes 51 of
51. Two expectations changed: the cores check counts 11, and the closing "win
fires" became three checks (the end pad boards the lift, the lift reaches the
Surface, and arrival is not the win). Frame time in the debug build with validation on: 47.1 ms on
average in the facility and 46.3 ms on the Surface, so no collapse. There
were no script errors and no validation messages. NOT verified: hands-on feel
of any of it (the lookout jumps, aiming F at the pad from 26 m, the charged
throw at the bell, the belt timing), audio balance outdoors, the dressing with the real models, and a
release-build frame time. A hot reload of an included module while on the
Surface was checked (module tables were not duplicated, and the mood held).

## ADR-032 — Static triangle-mesh colliders and spawn yaw

The Surface reads as slabs because every collider was an axis-aligned box
(ENGINE_GAPS, "Slopes, rotated colliders, terrain"). This adds the smallest
thing that lets real terrain carry the player: a STATIC triangle-mesh body
built from the triangles a model already draws.

- `PhysicsWorld::createStaticMesh(vertices, indices, position, rotation, scale,
  friction, restitution)` wraps Jolt `MeshShape`. Scale is baked into the
  vertices (a mirroring scale re-winds the triangles). Coincident vertices are
  welded on a 0.1 mm grid first: exporters duplicate a vertex per face, and
  Jolt only finds inactive internal edges through shared indices, so an
  unwelded mesh trips a sliding character on flat seams. Returns nullopt
  (logged) for an empty or rejected mesh.
- `forge::Model` keeps a CPU copy (`collisionVertices`/`collisionIndices`) of
  every non-skinned part, import correction baked in: the collider is exactly
  what draws. Cost: one position per vertex per loaded model, kept for all
  models whether or not a collider is ever asked for.
- Lua: `forge.scene.spawn(..., { collider = "mesh", yaw = degrees })`. `yaw`
  turns the visual and the collider together (boxes too, via `BoxDesc::yawDeg`).
  Dynamic or kinematic spawns, and models without CPU triangles (skinned
  models, the built-in cube), fall back to the box from `halfExtents` with a
  warning. Removal and raycasts work as for any static body.

Why not a heightfield: the terrain pieces already exist as models (cliffs,
slopes, steps), overhangs and vertical faces are needed, and one code path
serves props and terrain. A heightfield stays open if a large rolling ground
is ever wanted. Why static only: Jolt mesh shapes cannot be dynamic, and
moving platforms are boxes today.

Known limits: triangles are one-sided for dynamic bodies (wind CCW toward the
walkable side); a thin shell can be tunnelled by a fast small body; no
per-triangle material; pitch/roll at spawn is not exposed (yaw only).

VERIFICATION, stated plainly. `tools/dev/test_mesh.lua` passes 16 of 16: a
45 degree slope model spawned with a mesh collider is hit by 25 downward rays
at heights that follow the triangles (1.00 to 5.00 m, not one box top); the
same model at yaw 90 gives the rotated height field (error 0.000 m); the
player capsule lands and rests on it; a dropped crate is deflected downhill;
the model squashed to 30 % height (non-uniform scale) gives a 17 degree ramp
the player is pushed 3 m up with a 0.93 m rise and no airborne frame; both box
fallbacks warn and work; destroy removes the body. USE in the game: the
seven ground rocks of the Surface dressing (72 to 172 triangles each) collide
as their own triangles instead of 85 % bounds boxes, and the three generated
terrain skins (cliffs 10,592 triangles, ravine 3,528, outcrops 1,470) are
mesh colliders in front of the terrain boxes, which stay behind them as
backing. `test_all` 51 of 51 and `test_surface` 126 of 126 (four new checks:
a static wall between the eye and Wren hides the E prompt, and it returns
when the wall goes), clean build, no validation messages, Surface frame
43.8 ms average in the debug build with validation on (46.3 ms before,
ADR-031). KEYBOARD, by a real W key through tools/dev/gui.py: the player
stops at a rock head-on, slides round it when 0.8 m off centre, stops at the
north and west cliff skins, and slides 11.7 m and 11.6 m along them at a
steady distance with no snag. NOT verified: jumping onto the rocks or the
skins' sloped parts by hand, a mirrored scale, thrown props against the
skins beyond what the sequencer's bell and crate steps cover, and the ground
itself: floors, stairs and ledges are still boxes.

ADDENDUM to ADR-032, same day: the floor and the stairs. `srf_terr_ground`
(tools/gen_ground.py, 7,890 triangles) is now the valley floor's collider and
visual: exactly y = 0 inside the play area, so nothing that stands on the
ground moved, with scree banks up to 0.85 m in the last 4 m before the cliff
ring (suppressed at the bell lane, the east terraces, the head-house, the
mesa and both ravine edges), holes for the ravine and the lift pit, and dirt
paths between the landmarks. When it is loaded, surface.lua sinks its five
ground boxes 6 cm to act as backing. `srf_terr_ramps` (tools/gen_ramps.py,
360 triangles) lays a walkable ramp over each stair run (26.6 and 22.6
degrees); the step boxes stay underneath. Both fall back to the old boxes if
the model is missing. Verified: `test_surface` 126 of 126 on the mesh floor,
no validation messages, Surface frame 42.6 ms average; a real W key walks up
and down the ledge ramp and up the terrace ramp and onto a scree bank. NOT
verified: props thrown or dropped on the ramps (they will slide on a 26
degree slope where they used to rest on a step), SPARK's flight over the
banks, and the lookout, whose 1 m jump ledges are deliberately still boxes.

SECOND ADDENDUM to ADR-032, same day. (1) Platform tops: `srf_terr_tops`
(tools/gen_tops.py, 1,622 triangles) is the walking surface of the mesa, the
lookout, the ledge, terrace C and the ore shelf, exactly at 4.5 / 6.0 / 4.5 /
2.5 / 6.0 m, with a 0.15 m rim skirt; surface.lua sinks those five boxes 6 cm
when it is loaded. Built structures (head-house, shed, fences, tower, belt)
stay boxes on purpose: they are boxes. (2) The ground mesh's vertices are
jittered up to 0.5 m and its colour is chosen per triangle, so patches no
longer follow the grid; the flat zone and the hole edges are unchanged.
(3) The ramps spawn with friction 1.8: at the default 0.5 a crate set down
on the 27 degree ramp slid to the foot. Verified in the engine: rays find the
tops mesh at 4.500, 2.500, 6.000 and 6.000 m (the mesa ray hits SPARK's pad
plate at 4.600, as it should); a crate placed on each ramp moves under 0.2 m
and stops; SPARK stationed over a 0.51 m scree bank settles with 0.92 m
clearance. NOT verified: a crate THROWN at a ramp still tumbles down it
(dropped from 0.7 m it bounced to the foot), which is physics, not a bug;
flat faces toward the sun show a strong specular glare from mesh.frag's fixed
roughness (ENGINE_GAPS), more visible now that the tops are pale rock.

## ADR-033 — Cascaded shadows, script-set ambient, per-entity roughness

The Surface needs shadows past 16 m, sky light in its shade, and matte rock.
Three renderer changes, all defaults reproducing the old look indoors.

- **Cascaded shadow maps.** One D32 image with 3 array layers of 2048²
  (48 MB, was one 2048² map covering +-16 m around the camera). Splits by the
  practical scheme (lambda 0.6) over the camera frustum to 72 m: about 10 /
  24 / 72 m. Each cascade is the bounding SPHERE of its frustum slice (radius
  depends only on fov, aspect and splits, quantized up to 1/8 of its power of
  two so the sprint FOV change re-grids rarely), centred in a light space that
  only rotates with the light, its x/y snapped to whole texels: texels no
  longer swim as the camera moves or turns. Texels: ~1.2 cm in cascade 0
  (finer than the old 1.6 cm), ~2.9 cm, ~8.6 cm. Casters up to 120 m toward
  the light beyond a sphere still land in its map. mesh.frag picks the finest
  cascade whose map holds the point (map-based, so cascade 0 serves most of a
  room), cross-fades into the next over the outer 6 % of the map, adds a
  one-texel normal-offset bias scaled per cascade (the rasterizer's slope
  bias already scales with the texel), and fades to lit from 60 to 72 m (or
  before the far plane if that is nearer). The shadow pass draws each caster
  once per cascade with `cascade view-proj * model` in the push constant, so
  the shadow vertex shaders need no cascade index. Static casters are culled
  by a model-space bounding sphere computed at upload: first against the
  light-space box of the camera frustum out to the shadow distance (a shadow
  cast from outside it lands nowhere visible), then per cascade against its
  box. Skinned casters are never culled (their pose can leave the bind-pose
  bounds) and are drawn last, so each cascade switches pipeline once. The
  other location, 400 m away, now costs no shadow draws at all. Facing-away
  fragments skip the cascade lookups.
- **Ambient.** `Renderer::setAmbient(sky, ground, weight)` / `resetAmbient()`
  and `forge.render.set_ambient([sky, ground[, weight]])`. The default stays
  the key-derived hemisphere term; weight blends from it (0) to the given
  colours (1), so a location cross-fade calls it with its blend factor and
  leaving restores the default exactly. surface.lua does that in applyMood.
- **Roughness/metallic per entity.** `DrawItem::roughness/metallic` (defaults
  0.35 / 0.15, the old mesh.frag constants) ride in the w channels of the
  existing emissive/tint push constants: no layout change. Lua:
  `forge.scene.setRoughness(name, r)`, `forge.scene.setMetallic(name, m)`,
  spawn options `roughness =`, `metallic =`. A `forge.render.set_sun` was not
  added: `set_light(color, dir)` already is one.
- **Use on the Surface.** applyMood blends `set_ambient(sky (0.46, 0.52,
  0.62), ground (0.32, 0.29, 0.24), k)` with the sky/fog/key; k = 0 (the
  facility, also on reset) is exactly the default. Terrain (concrete blocks,
  the rock/stone/cliff/terrain models) is roughness 0.9, and its emissive
  shade fill (SHADE_FILL, ROCKFILL, the ground/ramp fills) is gone. Tinted
  built shells on metal/panel textures keep half the old fill (STRUCT_FILL
  0.08): their textures are dark, and without it the tower read black
  against the sky.

Why not an atlas: array layers clamp per layer, so PCF never bleeds between
cascades. Why spheres, not tight boxes: tight boxes change size every frame
and shimmer; the price is resolution (wide FOV puts the sphere's centre on the
slice's far plane). Not done: per-material roughness from glTF, sky occlusion
(a face under an overhang gets the full sky ambient), thin-caster aliasing in
the far cascade (an unpowered cable's shadow reads as a dashed line at 40 m).

VERIFICATION, as run on the owner machine (RTX 3050 Laptop, debug build,
validation on): clean build, no new warnings; `test_all` 51/51,
`test_surface` 126/126, `test_mesh` 16/16, no validation messages; the three
.spv recompiled with glslc and checked byte-equal to a fresh compile.
Frame time, test_surface's PERF lines, HEAD vs this change built back to
back: facility 42.5 -> 39.0 ms, Surface 42.6 -> 43.3 ms (+1.5 %; another
agent was using the machine, so +-2 ms is noise). A first version without
the frustum cull, with glm math per caster, measured Surface +12 %; the cost
is CPU draw recording under the validation layer (fence wait 0.1 ms: not
GPU-bound), hence the cull and the raw-float caster math. Seen in
screenshots (build/_shots/c1_{before,after}_{arrival,valley,room}.png):
shadows of trees, walls and the tower to ~60 m across the valley; a cascade
tint debug view (not committed) showed cascade 0 covering a whole facility
room and the near Surface, 1 and 2 beyond, no seam visible in the normal
render; no acne or peter-panning seen on the terrain; the R5 room differs
from before by 1.6/255 mean. NOT verified: shimmer while moving (stills
only; snapping is by construction), the sprint FOV re-grid, a sun near
vertical, keyboard play on the Surface.

## ADR-034 — The Spillway: a third location, water as a Lua rule, and the crossing

The run now ends on a third location. After the Surface transmitter, Wren's
caravan answers: it is stranded on the far side of an old hydro dam whose gates
jammed. SIGNAL no longer wins; its completion starts the mission CROSSING and
lights a rail cart in the relay yard. Winning the Spillway calls `VAULT.win`
(best time and fanfare unchanged). No C++ changed.

- **Module, not engine.** `assets/scripts/spillway.lua` (+ `spillway_dress.lua`)
  is a location module on the VAULT kit exactly like surface.lua: its
  checkpoints (6, after the Surface's five), key sockets, crates, doors
  (`Spl Crown`, `Spl Cage Door`), the mission and the three data cores (11 ->
  14) are real entries in the shared tables. It is published as `SPILLWAY`
  at the END of its file. Hooks: scene.lua includes it and forwards
  onStart/update/reset; surface.lua's SIGNAL `onComplete` calls
  `SPILLWAY.onSignal`, its resume/resetArea delegate for Spillway
  checkpoints, and its update stops at x > 600.
- **Placed far away.** Centred on world x = 800, z = 0: 80 x 70 m, plaza top
  y = 1.0, water at rest y = 0, the dam on the north edge (crest y = 9). The
  Surface's `locAt` (x > 200) still answers "surface"; the Spillway applies its
  own dusk mood (sky, fog, key light, ambient, HUM ducking) on top, re-applying
  while the Surface's own blend runs, and eases a dark hall mood in and out
  by the player's position.
- **Water is a slab and a rule (no engine change).** A flat, opaque, slightly
  emissive non-solid slab per body, moved with `setPosition`. The player is
  "in the water" when feet are 0.35 m under the surface inside the body's
  rectangle: splash, shake, `K.respawn()` to the last checkpoint. Props that
  stay under 0.6 s go home. Currents: `forge.player.push` over a lane (hard
  in the air, a nudge on a stone), `forge.physics.set_velocity` on crates
  (hover at the surface, +z), animated foam strips and rate-limited
  `forge.fx.burst`s. `forge.player.push` and `set_velocity` are the only
  engine seams used.
- **Three sub-challenges, three verb mixes.**
  - THE SLUICE (west): a counterweight plate weighs the player and crates
    (3 crates, or the player + 2); the water falls in notches (0 / -0.7 /
    -1.4 / -2.8) revealing stones (tops 0.3 / -0.5 / -1.3 / -2.2) and a stair.
    At 3 the sluice latches for 35 s (beeps for the last 10); water returning
    over a stone drowns whoever is on it.
  - THE CURRENT (centre): the gorge runs toward a drop. Crates float and lodge
    at a grate in three slots in a row upstream; the key is on the platform
    behind them, against the current. A crate with no slot goes round the row,
    over the drop and home.
  - THE TURBINE HALL (east): dark. SPARK's lamp is a `forge.render.light`
    that follows the drone only inside the hall, so SPARK must be sent ahead
    (F). A beam, a prism and a receiver (R17's raycast scheme, re-implemented
    - the original is local to scene.lua) restart the runner; the cage lifts.
- **Finish.** Three keys (the battery model, tinted per sub-area) seat in the
  crown winch (three kit sockets, any key any seat, pinned once seated); the
  crown gate (kinematic door) lifts; stairs and an 80 m crest lead to the
  caravan terrace; E at Wren (a second `wren_bot`, Cheer clip) completes
  CROSSING and, 4.5 s later, calls `VAULT.win`.
- **Hints.** Each sub-area has a label line, then one vague hint after ~40 s
  without progress and a plainer one 60 s later; none before the clock.
- **Assets.** Three procedural models (`tools/gen_spillway.py`: spl_turbine,
  spl_pier, spl_dam_face) and three procedural sounds
  (`tools/gen_spillway_sounds.py`: water_loop, splash, turbine_start); the
  rest reuses the Surface's CC0 srf_* props. Ledger rows added.
- **Verification.** `tools/dev/test_spillway.lua` (sequencer, see its header
  for what is real and what is teleported) and `tools/dev/shot_spillway.lua`
  (screenshots). Run: test_spillway 111/111; frame time on the plaza 55 ms avg (debug + validation; the Surface is ~43 ms). Also in this ADR: a kit "socket magnet" (`magnet` on a grabby socket: a released prop within that reach of a FREE seat is drawn in; set to 1.2 m for the Surface junction and the crown winch).
- **Faked / open** (docs/ENGINE_GAPS.md): water (no volume, transparency or
  buoyancy), lodged crates (teleported bodies), the beam rig (copied), light
  attachment, trigger volumes, culling.

## ADR-035 — Save slots, a real pause/options menu, fullscreen, and a cursor that stays put

The owner's playtest: "the mouse comes out during play", "fullscreen is not
proper full screen", "no save mechanic in menu, no load mechanic". All three
are shell problems, not game rules, so the split stays the usual one: the
SCRIPT owns what a save means, the HOST owns files, windows and menus.

- **Cursor.** Root causes found: TAB toggled the dev editor in a normal game
  (cursor freed mid-play, and Esc in the editor quits), and nothing reacted to
  losing focus (alt-tab/Win key: the run kept going with the cursor out, in a
  window that never filled the screen). Now: TAB exists only under `FORGE_DEV`
  or `FORGE_EDITOR=1`; losing focus OR being minimised while Playing pauses
  (menu up, cursor free; minimised counts because Windows does not always
  deliver the focus loss: in testing a minimised window stayed the foreground
  window); the capture is re-asserted every frame from the state (Playing +
  focused + not dev), so no focus round trip or overlay can leave it loose;
  `Window::setCursorCaptured` is idempotent. ImGui gets
  `NoMouse | NoMouseCursorChange` whenever the cursor is captured (its GLFW
  backend already skips DISABLED, this makes it explicit) and for 0.3 s after
  the window regains focus, so the click that brings the window back never
  presses a menu button. Dev runs (`FORGE_DEV`) never auto-pause: the test
  harness runs unfocused.
- **Fullscreen.** `Window::setFullscreen/isFullscreen`: `glfwSetWindowMonitor`
  on the monitor holding most of the window, at its native mode and refresh;
  leaving restores the windowed rect. A launch in fullscreen creates the
  window straight on the primary monitor (no windowed flash). F11 and
  Alt+Enter toggle in every state; `fullscreen=1|0` lives in settings.ini,
  default ON. `FORGE_DEV`/`FORGE_AUTOPLAY` always start windowed 1280x720 (the
  screenshot/test harness depends on it). Minimised (GLFW iconifies a
  fullscreen window on alt-tab) means a 0x0 framebuffer: the loop now sleeps
  on `glfwWaitEventsTimeout` instead of spinning (dev runs keep ticking at
  ~60 Hz). The renderer also rebuilds the swapchain whenever the framebuffer
  size differs from the one it was built for, not only on OUT_OF_DATE.
- **Saves are script text, host files.** `saveState()` / `loadState(text)` in
  scene.lua (plus `saveGame(slot)` / `loadGame(slot)`): `key=value` lines with
  the checkpoint, furthest, a place name, the run clock (and best-time
  eligibility), the data cores by id, and every mission's status + objective
  bits (`Missions.bits`). A load is `resetGame()` + the mission store + the
  existing Continue path (`resumeAt`, which hands Surface/Spillway checkpoints
  to their modules' `resume`), then cores and clock. So a load resumes at the
  checkpoint (that room/area starts fresh) with the same cores, time and
  missions; the menus say so. New `forge.game.write_save(slot, text)`,
  `read_save(slot)`, `delete_save(slot)` (ScriptEngine hooks, rule 8): the
  host validates the slot name (`[a-z0-9_]{1,16}`), stamps `saved=` /
  `saved_unix=`, writes temp-then-rename. Files: `saves/auto.sav` and
  `saves/slot1..3.sav` (gitignored); under `FORGE_DEV` they go to
  `build/_saves/` so automated runs never touch the player's saves.
- **Autosave** on every checkpoint change (facility ladder: once per crossing;
  module areas: every `setCp`), never during a load or after the win. Continue
  on the title loads the newest valid save (auto or slot). The pre-slot
  `checkpoint=` key in settings.ini still drives Continue while no save file
  exists, so earlier progress is not lost; it is still written.
- **Menus.** Title: Continue (only with a save) / New Game / Load Game /
  Options / Quit. Pause: Resume / Save Game / Load Game / Options / Quit to
  Title / Quit to Desktop (the mission and run stats stay under it). Won: New
  Game / Quit to Title. Save/Load list three slots (+ Autosave on Load) with
  place, cores x/14, play time and date; empty slots say Empty; overwriting
  asks a one-line yes/no (Cancel first); "Game saved" toast. Options:
  fullscreen, sensitivity, invert Y, volume. Every row is clickable and
  keyboard-driven (Up/Down or W/S, Enter, Left/Right or A/D for sliders and
  toggles, Esc backs out; Esc on the title/won main menu only selects Quit).
  Same ImGui window style as before plus an amber selection bar; only the
  selected row lights up (moving the mouse onto a row selects it).
- **Verification.** test_all gains 10 checks (autosave holds the latest
  checkpoint; save to slot "test", reset, load: checkpoint, position, cores,
  clock, missions restored; slot deleted). Screenshots of the menus and of
  fullscreen were taken and looked at; see the COLLAB_LOG entry for what was
  not verified with real hands.

## ADR-036 — Frame rate: two-level culling, bind-sorted draws, location-gated scripts, MAILBOX, render interpolation, UI scale

The owner's playtest: "the fps also feels laggy". Measured first
(`tools/dev/perf_probe.lua`, RTX 3050 Laptop, 1280x720, FIFO): debug 65 / 65 /
70 / 74 ms per frame at facility R1 / R17 / Surface arrival / Spillway plaza;
release 33.3 ms (30 fps) at all four. Nothing was culled: ~1150 draw items
(all 17 rooms and both outdoor locations) went through both passes every
frame, the scene pass rebound the texture set per item, and the facility's
per-frame scripts ran for every room and location wherever the player stood.
Debug split once culling was in: script 19 ms (sockets alone 7.8: a name
lookup per crate per socket), draw build 10.5 ms, render 4-9 ms.

- **Culling, two levels.** The draw build (sandbox) skips any entity whose
  bounding sphere (model bounds x max scale, around its transform or physics
  pose) lies wholly past the camera far plane: another location never becomes
  a DrawItem. The renderer then tests each item's world sphere (the per-mesh
  sphere of ADR-033, now computed once per item for both passes) against the
  six camera-frustum planes (Gribb-Hartmann from view-proj; far =
  `Camera::farPlane`). Skinned items and items without bounds are never
  culled. R1 went from 1143 items to 158 (156 drawn); R17 208 (42 drawn).
- **Bind-sorted scene pass.** Survivors draw sorted by one 64-bit key
  (skinned | texture | mesh | item index): pipeline, material set and
  vertex/index buffers rebind only on change (R1: 10 texture binds, was one
  per item). Opaque pass, depth LESS: order only picks the winner between
  exactly coplanar faces, stable through the index tie-break. Shadow casters
  are grouped by mesh too. Per-frame vectors (spheres, casters, keys, the
  app's item/joint/light lists) keep their capacity.
- **Scripts idle elsewhere.** scene.lua's per-entry systems skip entries in
  another location (`ELSEWHERE_X`, 150 m off in x): plates, beams, panes and
  door motion hold their state until the player is back (door conditions
  still evaluate). Crate tracking reads every position each frame but skips
  the physics read for crates elsewhere. Sockets use the frame's tracked
  positions with a reach prefilter; void recovery and the R16 pit read
  tracked positions; settled plate slabs and doors at rest are not re-written;
  cores more than 60 m off keep their last bob. Debug script time 19 -> 7 ms.
- **Present mode.** `Renderer::setVsync(bool)`: off (the default) asks for
  MAILBOX where the surface has it, else FIFO; on is FIFO. Options > VSync,
  `vsync=` in settings.ini; the swapchain rebuilds at the next frame.
- **Render interpolation.** Mouse look and the character controller already
  run once per rendered frame with that frame's dt, so the camera never
  stepped. Dynamic and kinematic bodies did: drawn at the last 60 Hz tick, a
  held crate stepped against a faster camera. `PhysicsWorld::renderTransform`
  draws each awake body between its pose before the latest tick and its
  current pose by the accumulator fraction (one tick behind; gameplay keeps
  `bodyTransform`); a teleport drops the stored pose, so warps never slide.
- **Low-fps hit checks.** At 15 fps the physics runs four ticks per script
  update, so a crate can reach a bell or a pane and bounce off between two
  samples (test_all "Glass 17 shatters" ~1 in 2; the cliff bell rang 14/20).
  `sweptHitsBox` also tests the segment the crate's approach velocity
  predicts (last position + last velocity x (dt + one tick)); a real segment
  longer than any speed could cover (a warp) is ignored. Bells use it; panes
  break on a tracked crate's swept strike as well as the old in-pane test.
- **Frame stats + F3.** `Renderer::frameStats()`: fence+acquire wait, record,
  present, GPU time (two timestamps per frame slot, read after the slot's
  fence), items in / drawn, shadow draws, texture binds. The host times
  script, physics (character + step), draw build and render (drawFrame,
  waits included). F3 or Options > Show FPS (`show_fps=`) shows the last
  half-second bottom-left in the HUD style; `FORGE_PERFLOG=1` logs it every
  2 s for the harness.
- **UI scale.** `EditorUi::setScale(s)`: ImGui lays out in points of a
  720-px-tall screen (`DisplaySize / s`, `FramebufferScale x s`) and bakes
  glyphs at that density, so text is rasterised at the scaled size, not
  stretched; queued mouse positions are converted to points. The host passes
  framebuffer height / 720 (at least 1). Above 1 the embedded ProggyVector
  font replaces ProggyClean, which stays pixel-exact at 1. HUD offsets are
  unchanged: they are 720p points now.
- **Room 1 (the tutorial)** lost the engine-demo leftovers (P5 hot-reload
  torus and its watcher, the P8 elevator/ledge/step, the indicator laser) and
  gained the facility floor texture; data core 1 moved from the old ledge to
  the path to the door.
- **Measured after** (1280x720, MAILBOX, on mains power): debug 15.5 / 13.5 /
  19.5 / 16.6 ms; release at the 60 Hz display rate (16.7 ms) at all four,
  CPU 1.6-1.9 ms a frame, R1 ~2 ms a frame when not display-bound. On
  battery this laptop's NVIDIA driver holds every mode (FIFO, MAILBOX, even
  IMMEDIATE) at exactly 33.3 ms; release at 1920x1080 then shows CPU
  1.4-1.9 ms and GPU 2-10 ms per frame.

## ADR-037 — Review fixes to ADR-035/036: whole-file saves, the outro save, conservative culling, VSync on, menu frame cap

An external review of ADR-035 (saves/menus) and ADR-036 (frame rate) found
eight problems; each was confirmed in the code and fixed. Amends ADR-036
(2026-12-11): the present-mode default and the CPU cull below replace what
ADR-036 says about them.

- **Saves are written whole.** The temp file is flushed and closed with each
  step checked, then renamed over the old save; any failure deletes the temp,
  keeps the previous file and returns false. A failed autosave shows one
  "Autosave failed" toast per failure streak; the next checkpoint retries.
- **Saves are checked whole before a load touches the run.** The payload
  (after the host's `saved=`/`saved_unix=` stamp) starts `version=1` and ends
  with the sentinel `end=1`; `parseSave` (scene.lua) also needs every
  required key, parseable numbers and a checkpoint this build has.
  `loadGame` returns false and changes nothing on a bad file. The host asks
  the script (`ScriptEngine::evalBool/evalString`, new): `saveValid(slot)`
  labels a slot "Damaged", `continueSlot()` names the newest VALID save
  (none: the legacy settings.ini `checkpoint=` Continue, as before), and the
  menu enters Playing only when `loadGame` returned true (else a toast).
  ADR-035 saves without `end=1` count as damaged (no player has any).
- **The outro save.** Talking to the caravan completes CROSSING and starts a
  4.5 s timer to the win screen; a save made inside those seconds loaded into
  a run with nothing left to do. `SPILLWAY.resume` now re-arms the finale
  when CROSSING is complete and the run is not won.
- **Hit sweeps respect the level.** `sweptHitsBox` no longer counts a segment
  (real or extrapolated) whose path to the target's box is blocked by a
  static/kinematic body: `forge.physics.raycast(o, d, max, true)` (new
  optional argument, `PhysicsWorld::raycast(..., ignoreDynamic)`) sees only
  the level, so the crate itself and other props never block. Tracking drops
  a crate's history on a warp (a jump no seen speed covers, `sendHome`, void
  recovery) and on a pickup, so nothing is extrapolated across either.
- **The CPU pre-cull is conservative.** ADR-036 compared radial distance with
  the far plane, which drops things near the screen corners. An entity is now
  kept if it lies within the shadowed range (min(shadow distance, far) x
  sqrt(1 + k^2), k = tan(half vFOV) x sqrt(1 + aspect^2): the farthest point
  a cascade shades, so off-screen casters stay), or if its sphere is not
  wholly past the far plane in view depth and not wholly outside the cone of
  half-angle atan(k) that holds the frustum. Animated entities are never
  pre-culled. The renderer's frustum and per-cascade caster culls stay the
  precise tests. `Renderer::shadowDistance()` (new) exposes the range.
- **Swapchain rebuild at 0x0.** `recreateSwapchain` re-checks the framebuffer
  and the surface's current extent after `vkDeviceWaitIdle` and before
  destroying anything; at 0x0 it returns false with `needRecreate` kept, and
  the frame retries after restore.
- **A charge never survives a pause.** Focus loss and every menu state disarm
  the glove charge (`chargePress`, `chargeTime`, throw speed) and call
  scene.lua `cancelCharge()` (the whine stops now: scripts are frozen behind
  a menu). The held prop stays held; the next throw needs a fresh press.
- **Present mode and frame cap.** VSync is ON by default (FIFO); Options >
  VSync Off asks for MAILBOX where available. Whatever the mode, the
  Title/Paused/Won menus and an unfocused window render at ~30 fps (the rest
  of each 33 ms is slept, not spun); minimised already sleeps on the event
  queue. Dev/autoplay harness runs are never capped and keep simulating
  unfocused. A settings.ini written by the ADR-036 build already holds
  `vsync=0`; that file keeps MAILBOX until changed in Options.

## ADR-038 — Graphics upgrade groundwork: tiers, per-pass timers, and (R2, R3) draw data and materials

This record covers the first three steps of the renderer upgrade. R1 is
written below; R2 and R3 add their parts under their own headings.

### R1: instrumentation, tiers, anisotropy

**Context.** One timestamp pair per frame could not say which pass a new effect
costs; the GPUs in use differ widely (integrated and discrete), with no quality
choice; anisotropic filtering was off, which smears floors.

**Decision.**
- `RenderSettings` (tier, anisotropy, shadow map size) with presets: Low 4x /
  1024, Medium 8x / 2048, High 16x / 2048. `recommendedTier()` is High on a
  discrete GPU, else Low. `setRenderSettings` waits for the GPU and rebuilds only
  what changed. Host: `gfx=auto|low|medium|high` in settings.ini and an Options
  row; `FORGE_GFX` overrides for one run. Later steps hang render scale, AO and
  anti-aliasing off the same tiers.
- One material sampler owned by the renderer; textures no longer own samplers.
- `DeviceCaps`: anisotropy, BC compression and sampled-image-array dynamic
  indexing are enabled where offered. None is required by R1.
- `RendererConfig`: `preferGpu` (host: `FORGE_GPU`, a case-insensitive part of
  the device name; no match falls back to the best score) and a disk pipeline
  cache (header checked against the device; temp file then rename on shutdown).
- GPU zones (shadow, scene, bloom, composite) in `FrameStats::zoneMs`, on F3 and
  the `perf:` line. All stamps are BOTTOM_OF_PIPE, so zones partition the frame;
  `gpuMs` now starts when earlier work has finished, not at top of pipe.
- Dev mode logs a `hitch:` line for every frame over 25 ms. `FORGE_SIZE=WxH`
  opens an undecorated window of exactly that size.

**Consequences.** On High, textured surfaces seen at an angle are sharper; with
anisotropy forced to 1 the ten `shot_gfx` views match the old build (mean
difference at most 0.09 of 255 outside masks). The composite zone can include the
wait for the swapchain image under FIFO, as the old whole-frame figure did. A
killed process saves no pipeline cache (only startup time is lost).

**Tools.** `tools/dev/gate.sh` runs the four sequencers in parallel, each in its
own folder under `build/_run/`; `shot_gfx.sh` + `shot_gfx.lua` capture ten fixed
views; `imgdiff.py` compares two sets.

### R2: per-draw data in buffers, one texture array, instancing

**Context.** Push constants held a draw's matrix, tint, emissive, roughness,
metallic and joint offset: 112 of the 128 bytes every GPU guarantees (one GPU in
use stops there), so a draw had no room for a material, a previous matrix or
anything later steps need. One descriptor set per texture also forced a rebind per
texture, and every item was its own draw call.

**Decision.**
- Set 0 gains three storage buffers: `Instances` (192 bytes per draw item, 8192
  per frame), `Materials` (96 bytes each, one copy) and `DrawRefs` (item indices).
  Set 1 is one array of 1024 textures, bound once. Every slot is always a valid
  image (empty slots show texture 0), so no descriptor-indexing feature is needed;
  `shaderSampledImageArrayDynamicIndexing` and room for the array are now required
  of a GPU. The cap on textures goes from 256 to 1024.
- Each pass walks its sorted items and turns every run with the same pipeline,
  material and mesh into one instanced draw; `drawRefs[gl_InstanceIndex]` finds the
  item. A run never mixes materials, so the array index is the same for a whole
  draw. The only push constant left is the shadow cascade's matrix.
- Each texture gets an implicit material (that texture, the ADR-033 defaults), so
  draws that name a texture look as before.
- The GLSL side of the shared layouts lives once, in `engine/shaders/common/`.
  Shaders are one list in `engine/CMakeLists.txt`.
- Mapped per-draw buffers prefer memory that is both device-local and
  host-visible, else plain host-visible (`VulkanDevice::allocateMemory`).
- `FrameStats`: `sceneBatches` and `shadowBatches` replace `textureBinds`.

**Consequences.** No visual change: the ten `shot_gfx` views match R1 within 0.12
of 255 on average outside masks. Draw calls fall from 166 to 27 (scene) and 369 to
81 (shadows) in R1, and from 314 to 122 and 789 to 300 on the Surface. GPU time is
unchanged on the discrete GPU; on the integrated one the scene pass costs about
10-15 % more, because fragments now read their material from a buffer (R3 looks at
this). More than 8192 items in a frame are dropped, with one warning.

### R3: physically based materials

**Context.** A surface was one colour texture stretched over the mesh's UVs (a
unit cube, so tens of metres of wall per repeat) plus one roughness and metallic
value per entity. The importer dropped every other map in a glTF file. Normals
were wrong on stretched models.

**Decision.**
- `Renderer::addMaterial(MaterialDesc)`: base colour, normal (green up), ORM (R
  occlusion, G roughness, B metallic) and emissive maps with factors.
  `DrawItem::material` names one; without it a draw keeps its texture's implicit
  material. A draw's own roughness or metallic replaces the material's factor and
  still multiplies the map; the default is now `kInherit`.
- `Mapping::Box` projects the maps in metres along the object's own axes, from an
  anchor fixed at spawn: unmoved neighbours line up, and a door, lift or crate
  carries its texture along. Not for skinned meshes.
- `TextureKind`: Color is `_SRGB`, Data and Normal are `_UNORM`. Normal maps get
  their mip levels from the CPU, averaged as vectors and made unit length again.
- `Vertex` gains a tangent (w = 0: none, the shader derives a frame from the UVs).
  Stretched models now get correct normals.
- The glTF importer reads tangents and the normal, metallic-roughness, occlusion
  and emissive maps and factors. A file's own roughness and metallic only count
  when a material has such maps, or with `pbr = 1` in import.ini, because most
  packs export placeholders. An emissive factor without a stated strength is
  multiplied by 4, so it blooms. Separate occlusion maps are copied into the ORM.
- `assets/materials/materials.ini` (host: `sandbox/src/MaterialLibrary.*`, which
  documents the keys) gives scripts and models their surfaces. `[concrete]` is
  what a script means by that name; `[model:NAME]` replaces the material NAME
  inside any model. `like` copies any section above. Without the file everything
  draws as before.
- State parts: if a part's material name ends in `.state`, an entity's named
  surface and its emissive reach only such parts, on the mesh's own UVs.
- `forge.scene.spawn` option `draw_distance`: metres to the entity's bounds past
  which it neither draws nor casts a shadow.
- Until textures are compressed (R4), an integrated GPU or the Low tier loads
  material maps at half size, decided at startup. Buffers and images prefer GPU
  memory but fall back to any type they can live in. Total texture memory is
  logged once at startup.
- `assets/textures` also takes JPG. When two asset files share a stem, the first
  in name order is used, with a warning.

**Consequences.** With no `materials.ini` the ten views match R2 within 0.14 of 255
on average. Passing the instance's tint and glow as flat varyings, instead of
reading them per pixel, keeps plain surfaces at R2's cost. Metals have no
environment to reflect yet (R6), so they look dark in shade. Rooms need their
ambient and exposure retuned as surfaces are converted.

GPU ms at 1920x1080, release build, repeated interleaved runs of
`perf_probe.lua` (RTX 3050 Laptop / AMD integrated). R2 also costs the discrete
GPU about 0.1 ms; its record above says unchanged.

| Spot | R1 | R2 | R3, plain textures | R3, first material set |
|---|---|---|---|---|
| Facility R1 | 1.6 / 4.0 | 1.7 / 4.4 | 1.7 / 4.4 | 2.7 / 6.1 |
| Facility R17 | 1.6 / 4.3 | 1.6 / 4.4 | 1.7 / 4.5 | 2.4 / 5.8 |
| Surface | 3.0 / 6.4 | 3.1 / 6.7 | 3.2 / 7.0 | 3.3 / 7.6 |
| Spillway | 2.0 / 4.5 | 2.1 / 4.7 | 2.2 / 4.9 | 3.1 / 6.5 |

The first material set (nine texture sets, new models) takes 259 MiB of texture memory at
full size, 89 MiB at half size.

### Alpha cutout, double-sided surfaces, triplanar projection

**Context.** glTF `alphaMode` MASK and `doubleSided` were ignored, so foliage cards
drew as solid sheets that vanished from behind. Box projection switches plane in
one step, which shows as a cut across smooth rock and terrain.

**Decision.**
- `MaterialDesc::alphaCutoff` leaves holes where the base colour map's alpha is below
  it, in the scene and in the shadow maps, static and skinned. Cutouts have their own
  pipelines (a specialization constant in `mesh.frag`, `cutout.frag` for depth-only
  passes), so opaque draws never carry a discard and keep the early depth test.
  They draw last, a run per material.
- `common/surface.glsl` holds where the maps lie on a fragment, shared by `mesh.frag`
  and `cutout.frag`: a hole is the same hole in every pass, projected maps included.
- `TextureKind::Cutout`: mip levels made on the CPU. Each level's alpha is scaled until
  the share of texels that pass the cutoff is that of the full image, so a tree keeps
  its leaves at a distance; colours count by their alpha, so holes do not bleed.
- `MaterialDesc::doubleSided` turns culling off (dynamic state, no extra pipelines).
  Seen from behind, the normal flips toward the viewer, except on cutouts, where it
  stays as authored: foliage normals are bent outward so a crown shades as one shape.
  `backNormal` (`back_normals` in materials.ini) overrides that.
- The glTF importer reads all of this. A MASK material uses the file's own roughness
  and metallic (the engine's defaults are for painted boxes). BLEND still draws opaque.
- `Mapping::Triplanar` (`mapping = triplanar`): box projection's metres and anchor, but
  up to three planes blended by the 8th power of the normal. A plane under 4 % is not
  sampled, so a face within 34 degrees of an axis costs what box costs. Each plane's
  normal map bends the surface's own normal, in that plane's directions.

**Consequences.** Without such materials the ten `shot_gfx` views match the old build
within 0.07 of 255 on average. GPU time at 1920x1080 is unchanged on the discrete GPU
(within 0.05 ms) and 0.1 to 0.3 ms higher on the integrated one. Half the props in the
repo are exported as double-sided although they are closed; their hidden back faces
are now drawn. Alpha-tested edges shimmer a little until anti-aliasing (R8).

### R5: depth prepass, ambient occlusion, mirrored ambient light

**Context.** Ambient light reached every corner alike, so crates and walls did not
sit on the floor, and it was matte only: metals had nothing to mirror.

**Decision.**
- A depth-only prepass of everything the scene pass draws, with the scene pass's own
  vertex shaders (`invariant gl_Position`). The scene pass then compares with EQUAL and
  writes no depth: each pixel is shaded once, and cutouts need no discard there.
- Light sources (emissive above 1) and the first-person glove (`DrawItem::viewModel`)
  stay out of the prepass and draw first in the scene pass with an ordinary depth
  test. Ambient occlusion neither sees them nor darkens them, so a beam casts no dark
  line and the glove no outline, without special cases in the AO itself.
- Ambient occlusion is GTAO (Jimenez et al. 2016; after Intel's XeGTAO, MIT) in
  the engine's first compute shaders: `depth_mips.comp`, `gtao.comp`,
  `gtao_blur.comp` twice, and `gtao_upsample.comp` for half-size grids, all in
  `AmbientOcclusion.*`. Radius 0.8 m; it fades out where that is only a few pixels.
- No temporal filter exists yet, so the noise must go within the frame: a 4x4 pattern
  turns the samples, and the blur's weights hold each of its texels equally often, so
  the pattern cancels. Clamping and contrast come after the blur; before it, they
  made flat floors grey with one slice.
- `depth_mips.comp` makes only the smaller copies; near samples and normals read the
  depth buffer itself.
- A half-size grid reads every second pixel, not an average: its place is exact, and
  no surface shadows itself.
- Tiers: High full size, 2 slices x 4 steps; Medium half size, 2 x 6; Low half size,
  1 x 5. `ao=0` in settings.ini or `FORGE_AO=0` turns it off (the prepass stays);
  `FORGE_AO=only` shows the occlusion alone. A GPU that cannot write R8 or RG16F images
  from shaders runs without it.
- It dims ambient light only, never direct light or emissive. The material's own
  occlusion map and the scene's do not multiply: the darker one counts. Pale surfaces
  get some light back in corners (multi-bounce fit).
- Ambient light gains a mirrored part: the same two hemisphere colours, seen along the
  reflection, through Karis' analytic environment BRDF with energy compensation, and
  its own occlusion. Metals lose their matte ambient in exchange.
- GPU zones `pre` and `ao` on F3 and the `perf:` line. A device's graphics queue family
  must offer compute (every Vulkan GPU has such a family).

**Consequences.** Contact shadows in corners and under props wherever ambient light
counts; in rooms lit mostly by unshadowed point lights they stay faint until those
lights cast shadows (R10). Average brightness of the ten `shot_gfx` views moves by -2 to
+5 %, and +8 % in the near-black turbine hall. Rails a pixel or two wide show a dashed
edge in the occlusion on the half-size tiers.
Memory at 1920x1080: 19 MiB on High, 7 MiB on Medium and Low.

GPU ms at 1920x1080, release build, `perf_probe.lua`: whole frame before -> after,
and what the two new passes take of it. The scene pass gets 0.4 to 1.0 ms cheaper on
the discrete GPU and 0.1 to 0.9 on the integrated one, because it shades each pixel
once.

| Spot | RTX 3050 Laptop (High) | prepass / AO | AMD integrated (Low) | prepass / AO |
|---|---|---|---|---|
| Facility R1 | 2.8 -> 3.9 | 0.16 / 1.78 | 6.3 -> 7.3 | 0.21 / 1.15 |
| Facility R17 | 2.5 -> 3.7 | 0.06 / 1.81 | 6.0 -> 7.1 | 0.16 / 1.18 |
| Surface | 3.4 -> 4.6 | 0.15 / 1.65 | 7.8 -> 8.8 | 0.62 / 1.29 |
| Spillway | 3.1 -> 3.9 | 0.08 / 1.64 | 6.8 -> 7.2 | 0.17 / 1.17 |

On High the occlusion costs more than the 0.6 to 1.1 ms planned for it; Medium takes
about 0.7 ms on the same GPU.

### R4: block-compressed textures

**Context.** Every texture was RGBA8: 651 MiB at full size, on an integrated GPU whose
device-local heap holds 256 MB, and most of a slow start went into decoding PNG and
JPEG and making mips. Shipping encoded files (the plan's DDS) would put more than
100 MB of generated data in the repository.

**Decision.**
- Textures are encoded at load time and cached on disk. `Renderer::addImageTexture`
  takes an image that may still be the PNG/JPEG file (`assets::openImage`; `loadModel`
  now returns images that way, and `assets::decodeImage` fills the texels) and returns
  the handle at once. `assets/TextureCook.*` does the rest on worker threads; the next
  `drawFrame` or `textureBytes` waits and uploads, about 32 MiB of staging to a submit.
- Colour, cutout, emissive and ORM maps are BC7 (`_SRGB` or `_UNORM`), normal maps BC5;
  `mesh.frag` already read only red and green and rebuilt Z. All mip levels are made on
  the CPU with `halveImage`, so cut-outs keep their coverage.
- Encoders: `bc7enc.cpp` from bc7enc_rdo (MIT or public domain) and `stb_dxt.h`, built
  as one unit, optimized in Debug too. BC7 uses plain RGB error and 4 partition
  patterns: on six of the game's maps it reached 41.7 dB PSNR, against 40.8 dB for the
  encoder's perceptual default at a third of the speed. BC1 was not needed.
- Images under 64 px, the built-in textures and `updateTexture` stay RGBA8. So does
  everything on a GPU without BC7/BC5, or with `FORGE_BC=0`.
- Cache: `cache/textures` under the working directory (`FORGE_TEXCACHE` moves it;
  `gate.sh` and `shot_gfx.sh` share `build/_texcache`). The name is a hash of the
  source's bytes, the kind, the half-size option, a cutout's cutoff and the encoder
  version; a start that finds it decodes nothing. Files are written under a temporary
  name and renamed; a header or checksum that does not match is encoded again. Nothing
  removes stale files.
- Allocation already fell back to any memory type when device-local memory is full (R3).
- Material maps stay half size on integrated GPUs and the Low tier. Compressed, full
  size would now be about 160 MiB; lifting the rule changes the picture and the cost,
  so it is left to a later decision.

**Consequences.** Texture memory: 651 -> 163 MiB (discrete, full size), 336 -> 85 MiB
(integrated, half size). Seconds from process start to the first frame, release build,
same laptop before -> first start (empty cache) / later starts:

| GPU | before | first | later |
|---|---|---|---|
| RTX 3050 Laptop | 8.5 to 8.8 | 8.1 | 4.8 to 5.0 |
| AMD integrated | 6.6 to 7.1 | 6.6 | 5.0 to 5.7 |

The first start encodes on up to 12 threads (16-thread CPU here) and is slower on fewer
cores. The cache takes 153 MiB at full size. The ten `shot_gfx` views on the discrete
GPU differ from the RGBA8 build by 0.15 to 1.48 of 255 on average (the most on the
rock and grass of the valley).

### Entities without shadows, macro variation

**Decision.**
- `forge.scene.spawn` option `shadow = false` (`DrawItem::castsShadow`): the entity is in no
  shadow map. For grass and small clutter. The host also drops such an entity from the draw
  list as soon as it is out of view, which a shadow caster may not be.
- `MaterialDesc::macro` and `macroTile` (`macro`, `macro_tile` in materials.ini): soft light
  and dark patches over the base colour, so that a texture's repeats do not show on
  terrain, cliffs and big walls. Two octaves of value noise, computed in the shader in metres
  along the object's axes, like box projection: a moving object carries its patches along,
  and unmoved, unturned neighbours match. Noise and not a second sample of the base map: its
  strength then means the same for every texture. The noise is 0.5 on average, so the mean
  brightness stays. Skinned meshes ignore it.

### Content on top of it: dressing, sky, interface

**Context.** With materials in place the levels were still boxes with props, a two-colour
sky and ImGui's debug font.

**Decision.**
- The puzzle geometry and its colliders stay as they were. Dressing is generated, never
  placed by hand room by room: `facility_dress.lua` reads the recorded grey-box slabs and
  fits wall panels, frames, tiles, ceilings, lamps, room numbers and corner equipment to
  them; `tools/gen_grass.py` reads the terrain's materials and `surface.lua`'s boxes and
  writes `surface_grass.lua`; `tools/gen_spl_cliffs.py` skins the Spillway's box walls.
  New visual pieces have no collider, except raised walls and ceilings, equipment, lamp
  posts, buttresses, railings and rocks, which would look wrong to walk through.
- Two materials meet along a torn strip of the upper one (a cutout on the lower one's
  side, `srf_terr_fringe`), so terrain needs no blend weights in the vertex format.
- Skies are Poly Haven panoramas packed to 8 bits (`tools/pbr/pack_sky.py`), turned so
  that their sun stands on the key light's side.
- `no_repeat = 1` (projected maps, `common/surface.glsl`): a grid of triangles about one
  repeat wide lies over each plane, every corner reads the maps from a random place, and a
  fragment blends its three corners sharply (6th power, shares under 5 % dropped), so most
  read one or two. Shifts only, no turns, so normal maps need no fixing. With `macro`
  patches on top, cliffs and turf show no grid. For irregular textures only: a pattern
  (sheet metal, hazard stripes) would break at the seams.
- Sky fog is a layer over the ground: a ray that climbs leaves it early (`sky.frag`).
  Before, the whole sky faded toward the fog colour alike.
- `sandbox/src/GameUi.*` owns how the HUD and the menus look (fonts in `assets/fonts`,
  colours, key caps); words and state stay in main.cpp and the scripts (ADR-031).
  Developer panels keep the plain ImGui look. Without the fonts it falls back to ImGui's.

**Consequences.** About 2,000 grass patches on the Surface cost 0.4 ms of CPU time per
frame there (each is an entity). Glass still draws opaque.

**Consequences.** On all terrain at once (`macro = 0.6`), 0.03 to 0.05 ms on the discrete GPU
and 0.05 to 0.07 ms on the integrated one at 1920x1080; materials without it cost what they
did.

### R8: motion, temporal anti-aliasing, render scale

**Context.** Nothing smoothed edges: rails, leaves, distant steps and bumpy metal crawled
with every movement. And the integrated GPU had to draw every pixel of the window.

**Decision.**
- `RenderSettings::antiAliasing` (Off, Fxaa, Taa) and `renderScale` (0.5 to 1): the depth
  buffer, the ambient occlusion and the lit scene have the scaled size (`sceneExtent()`),
  the window, its UI and what TAA makes have the full one. Tiers: High TAA at 1.0, Medium
  TAA at 0.8, Low FXAA at 0.67. Host: `aa=auto|off|fxaa|taa`, `scale=auto|50|67|80|100` in
  settings.ini, two Options rows, and `FORGE_AA` / `FORGE_SCALE` for one run.
- **TAA** (`taa.comp`, `TemporalAa.*`): every frame is shifted by a part of a pixel (Halton,
  8 steps, more for a smaller scene) and added to a history of the window's size, so the
  same pass smooths and upscales. The shift is applied inside `drawFrame` alone; culling,
  shadows and the gizmo's own projection never see it.
- Camera motion comes from the depth buffer and one matrix, worked out in doubles. Only what
  moved by itself is drawn into a motion image (RG16F), in a small pass **after** the scene
  pass, over the finished depth with an EQUAL test. Drawing motion in the prepass, as
  planned, would have cost every pixel a write and missed the glove and the light
  sources, which are not in the prepass.
- `DrawItem::moved` and `previousModel`: the app says what moved and from where; the sandbox
  keeps each entity's last matrix beside its mesh. Skinned draws also name their joints in
  the last frame's palette, which the renderer keeps in the second half of the joint buffer.
- The history is read with a Catmull-Rom filter, moved by the motion of the nearest surface
  around, and pulled to the mean +- one deviation of this frame's 3x3 pixels (YCoCg, squeezed
  brightness). Not all the way: a wire thinner than a pixel is missing from some frames,
  and a full clip makes it flicker.
- Its alpha holds a view depth and an age. The depth tells what was hidden behind something
  nearer (the glove, a crate, a tree): there the history is dropped, or the thing's outline
  stays behind as a ghost. Young history counts for less.
- Sparks (`DrawItem::fleeting`) are not smoothed and leave no history.
- A camera jump of 2 m or 30 degrees in one frame, a new window size or new settings start
  the history again.
- Bloom reads the smoothed picture, so thin lamps no longer make it flicker. The composite
  sharpens what the averaging softens (after AMD's RCAS, MIT). Below full scale the
  material sampler takes finer mip levels.
- **FXAA** (`fxaa.frag`, after Lottes 2009): the composite draws into an sRGB image of the
  scene's size, and this pass brings it to the window, smoothing edges and sharpening the
  rest. No history, no motion pass.
- Ambient occlusion under TAA takes half the directions and turns its noise pattern every
  frame; the averaging puts them together. On High it falls from about 1.6 to 1.0 ms.
- `vkutil::Image`, `makeImage` and `makeComputePipeline` replace private copies in
  `AmbientOcclusion`.

**Why FXAA on Low.** TAA works at the window's size whatever the scene's: on the integrated
GPU its pass takes 2.6 ms and the full-size bloom 0.4 more. TAA at 0.5 scale costs about
2.6 ms more per frame than FXAA at 0.67. That is about what the tier cost before this
step, and it looks better: a player with time to spare can choose it in Options.

**Consequences.** Still and moving captures show closed rails and smooth leaves where there
were dashes and steps. The ten `shot_gfx` views are 0 to 1.6 % darker on average (4 % in
the near-black turbine hall): single bright pixels now count for the share of the pixel they
cover. Left over: the pixels a moving thing just uncovered are soft for a
frame or two; at 0.5 scale such edges look grainy while moving. FXAA cannot repair a wire
the smaller scene never drew. Memory at 1920x1080 for TAA: 40 MiB (32 history, 8 motion).

GPU ms at 1920x1080, release build, `perf_probe.lua`, before -> after:

| Spot | RTX 3050 Laptop, High | TAA / AO | the same, Medium | AMD integrated, Low (FXAA) | the same, TAA at 0.5 |
|---|---|---|---|---|---|
| Facility R1 | 5.4 -> 5.4 | 0.67 / 1.44 -> 0.93 | 5.4 -> 5.3 | 11.9 -> 7.9 | 10.3 |
| Facility R17 | 5.3 -> 5.3 | 0.76 / 1.67 -> 1.06 | 5.2 -> 5.1 | 10.4 -> 6.6 | 9.1 |
| Surface | 5.6 -> 5.5 | 0.77 / 1.66 -> 1.05 | 5.4 -> 5.4 | 10.1 -> 6.6 | 9.6 |
| Spillway | 5.2 -> 5.2 | 0.92 / 1.65 -> 1.04 | 5.1 -> 5.1 | 7.5 -> 5.1 | 7.9 |

(The levels have more in them than when the tables above were made.)

**Synchronization validation** needs environment variables, not a settings file (the file is
read, but this setting in it had no effect, so the check recorded under R5 proved nothing):
`VK_KHRONOS_VALIDATION_VALIDATE_SYNC=1`,
`VK_KHRONOS_VALIDATION_SYNCVAL_SHADER_ACCESSES_HEURISTIC=1` and
`VK_LAYER_ENABLES=VK_VALIDATION_FEATURE_ENABLE_SYNCHRONIZATION_VALIDATION_EXT`. With them a
barrier removed on purpose is reported, and all passes, R5's included, run clean.

### Script memory: vec3 without a finalizer

**Context.** In a 21-minute play session the game froze seven times, for 65 ms at first
and up to 415 ms later, at moments when nothing happened. Lua's heap doubled with every
collection (20, 39, 78, 154, 252 MB in seven simulated minutes); with the collector
stopped the freezes were gone.

**Decision.** sol2 gives every usertype a `__gc`. Lua frees an object with a finalizer
only in the collection after the one that ran it, so each cycle's garbage (hundreds of
`vec3` per frame) counted as alive and the next cycle started at twice the size, with all
those finalizers called at once. `ScriptEngine` removes `__gc` from `vec3`'s metatable:
the type is trivially destructible. A new value type that scripts create per frame needs
the same.

**Consequences.** The same seven minutes: heap at most 2 MB, worst frame 18 ms, no freeze.
The bug is older than the graphics upgrade (vec3 has been a usertype since ADR-018).

### After the first full play-through by hand

**Context.** A player finished the game from Room 16 on. Jittery motion, a turbine hall
that turned the whole world dark, rafts that popped up as boxes, a flat lava floor and a
weak ride to the dam were on their list.

**Decision.**
- *Even frames* (`sandbox/src/FramePacer.*`): under FIFO the loop could settle into long
  and short frames in turn (29 ms, 4 ms) after any hiccup and stay there for minutes: 60
  fps on average, but input and motion were sampled unevenly. A frame now starts no
  sooner than 92 % of a refresh after the last one, and gameplay gets the mean of the
  last eight frame times. `perf:` counts `uneven` frames. With a hiccup forced every 3 s:
  220 to 233 uneven frames and two bad stretches per run before, 47 and none after.
  `FORGE_PACE=0` switches it off.
- *Shade boxes* (`Renderer::setShadeBoxes`, `forge.render.shade_box`): up to four boxes in
  which the location's ambient light and haze count only in part. The turbine hall and the
  new rail tunnel are dark by themselves; the mood no longer changes with the player's
  position.
- The channel puzzle no longer makes rafts out of thin air: three docks hang from beams,
  each hook has a plate, a thrown crate knocks it open and the dock drops along its guide
  poles. Body and model move together.
- *Floors with depth* are meshes (`tools/gen_crust.py`): loose slabs over a glowing bed.
- The ride to the Spillway is a real one: 110 m of tunnel, then the plaza. The rider may
  look and step around; rails hold them on the car.

**Consequences.** The ride takes about 14 s instead of 5. Any crate counts on the sluice
plate now, not only the three beside it.

### The jump

Asked for after the first play-through. The old jump was one fixed arc under 9.81 m/s^2:
1.12 s in the air, no way to jump lower, full speed and full stop within a frame.
- Same height as before (1.55 m: the levels' ledges are built for it), 0.84 s long: gravity
  15 on the way up, 21 on the way down, 30 while rising with the button let go (a tap: 1 m).
  A walking jump covers 3.8 m (was 5.0), a sprinting one 5.9 m (was 7.8).
- The stride has inertia: 60 m/s^2 on the ground, 22 steering in the air, 7 with no input.
  A jump keeps the speed of the platform it leaves.
- The arc uses the mean speed of each step, so the height no longer depends on frame rate.
- Two old faults: the ceiling check read Jolt's velocity, which is only ever what we asked
  for, so it never fired and the player hung under door frames (it now measures the distance
  covered); and stick-to-floor worked in the air and could snap the player down 0.5 m.
- The camera dips on a spring instead of dropping in one frame; the glove trails in the air.
- `forge.player.drive(direction, jump_held, sprint)` walks for one frame as the keys would;
  Lua coroutines are on. `tools/dev/test_jump.lua` (17 checks, not part of the gate) uses
  both and crosses the Spillway's docks on foot.

### R12, first part: see-through surfaces

**Context.** glTF `alphaMode` BLEND was ignored, and the glass panes of the puzzles were solid
teal slabs: what stood behind them, which is the puzzle, could not be seen.

**Decision.**
- `MaterialDesc::opacity` (`opacity` in materials.ini, BLEND in glTF: the factor's alpha times the
  map's) below 1 makes a material see-through. Such items are drawn after everything opaque,
  farthest first, tested against the depth and leaving it alone. With `doubleSided` the far side
  of each is drawn before its near side.
- The shader's colour is premultiplied (`kBlend`, a specialization constant of `mesh.frag`): the
  opacity scales only the matte part. Highlights and mirrored ambient light stay whole and take
  the place of as much light from behind, more toward grazing angles. A map's alpha near 0 means
  that nothing is there at all. Fog lies only on the share a pane covers.
- `MaterialDesc::rim` (`rim`, metres): a more solid band along the edges of a see-through box,
  worked out from its size, so a stretched pane has an even rim. The players must see a pane
  before they throw at it; a clear one shows nothing else head-on.
- They stay out of the shadow maps, the prepass, the ambient occlusion and the motion pass.
- Temporal anti-aliasing knows only how the surface behind a pane moves. The blending multiplies
  the scene's alpha by what the pane lets through, so `taa.comp` learns how much of a pixel is
  what the depth says, and trusts its history less there while the picture moves. Standing still
  nothing changes. (The alpha was 0 for sparks and 1 for all else; those keep their meaning.)
- Panes are lit in a cheaper way (`lightPane`): one tap of the sun's shadow, a light's highlight
  only where it shows, and nothing at all for the open part of the far side.
- An item knows which point lights reach it (16 bits beside its flags, set by the CPU for what is
  in view), and a fragment looks at those alone. A see-through item gets the four strongest: what
  they add to a faint surface is small, and they were most of its cost. For opaque surfaces it
  saves little in rooms, where nearly every lamp reaches everything.
- `[glass]` in materials.ini, with a map of dust, wipes and scratches made by
  `tools/pbr/make_glass.py`.

**Consequences.** The battery, the bell and the plate behind the panes can be seen. A red door
behind a pane goes from (146, 34, 36) to (139, 49, 50) on screen. Two panes that cross would sort
wrongly; the levels have none. Water stays opaque: it covers much of the Spillway's screen, and
would lose its ambient occlusion and the prepass's saving. Nothing is refracted.

GPU ms of the pass at 1920x1080, release build:

| Spot | RTX 3050 Laptop, High | AMD integrated, Low |
|---|---|---|
| R7, R11: the pane at a normal distance | 0.20, 0.18 | 0.24, 0.22 |
| R14: an 8 m pane across half the screen | 0.33 | 0.39 |
| R17: beside the pane of the alcove | 0.30 | 0.35 |
| Nose to a pane that fills the screen | 0.89 | 0.99 |

Of the last, 0.22 is the blending of the pane's two sides alone.

### R10: shadows from lamps

- One 16-bit depth image, six 384-texel tiles per light. A tile is drawn again only when
  something in it changed, at most 6 a frame (12 after a camera jump), so still rooms
  cost no drawing. A light that moves (the drone's) gets none.
- `lampShadows` in the render settings: 6 on High, 2 on Medium, 0 on Low (`FORGE_LAMPS`).
  The lights that matter most around the camera get them; a change fades over 0.25 s.
- 16 lamps with 4 samples cost about 1.7 ms in the scene pass on the RTX 3050. Now: 6
  lamps, 2 samples turned per pixel and frame (TAA evens them out; 9 fixed ones without
  TAA), and no lookup where a lamp adds less than 0.02, with a fade up to 0.05.
  Measured at 1080p, RTX 3050, full clock: R2 5.79 -> 6.47 ms, R7 6.09 -> 6.90, R14 5.60
  -> 6.19, plus 0.35 to 0.5 ms of CPU. Not measured on the AMD GPU.
- Nothing within 0.35 m of a lamp casts: its own housing threw a blob on the wall.
- What one sees: crates, posts and pipes stand on the floor in rooms the sun does not
  reach. Rooms get slightly darker, since light no longer passes through walls.

GPU ms of the pass at 1920x1080 (RTX 3050 Laptop, High): 0.22 in R7 and 0.20 in R11 with the pane
at a normal distance, 0.35 in R14 (an 8 m pane across half the screen), 0.32 in R17, and 1.0 with
the nose to a pane that fills the screen, of which 0.22 is the blending of its two sides alone.

### The valley as one volume, and what ties it together

**Context.** The first player called the Surface boxy: a straight trench with turf sheets over its rim,
props one could walk through, a painted slab for a bridge, and three puzzles that seemed unrelated.

**Decision.**
- *Terrain.* `tools/gen_terrain.py` describes the whole valley as one function F(x, y, z), negative in
  rock, and takes its zero surface (marching cubes at 0.5 m, Blender's edge collapse to 80,000
  triangles). It replaces the skins over boxes, `gen_ground.py`, `gen_ramps.py` and `gen_tops.py`.
  Steep places are roughened by one stack of rock beds for the whole valley, split by upright joints,
  so cliffs, blocks and both banks of the ravine read as the same rock. Turf, earth and rock are cut
  into the triangles along smooth lines after the reduction; `gen_grass.py` drapes the torn edges along
  the surface and places a grass patch only where the ground under all of it is flat enough. The
  triangles are the colliders (friction 1.8 on the ramps); surface.lua keeps unseen boxes behind them.
- *The generator holds the contract.* Heights scripts and tests rely on, air that must stay clear (bell
  lane, belt, bridge), a gap of at least 9.4 m across the ravine, and a walk over all standable cells:
  the routes must connect, and the far bank, the mesa, the ore shelf and the rim must not be reachable on
  foot. It exits non-zero otherwise. Move something in surface.lua: change it there and regenerate.
- *The bridge.* "Srf Bridge" is still the moving 12 m box (ADR-031); two telescoping truss sections are
  laid over it by `updateBridge`, which also sets the door's speed: a warning, a soft start and stop.
- *One system.* The cells belong to three numbered feeds (`tools/gen_srf_lines.py`): cabinet, poles and
  wires to the bench, boards, and lamps. Lamps read only existing state (pinned cells, plates, the
  bell), so saves, seats and the free order did not change. The same three lamps stand on each side of the
  tower: what is still dark can be seen from anywhere.
- *The lift.* surface.lua swaps the facility's four shaft walls for unseen colliders and a wider shaft with
  things that move (counterweight, sheaves, lamps that pass). The head-house door is shut only while
  the lift comes up. The ride takes as long as before.

**Consequences.** Checked on foot with `forge.player.drive`: each of 27 props stops the player or sends them
round or over it. GPU time at 1920x1080 (RTX 3050 Laptop, High), before and after: arrival view 5.46
and 5.89 ms, along the ravine 5.76 and 6.60, at the bridge 5.52 and 5.95, from the lookout 5.92 and 6.39.
The integrated GPU was not timed. The terrain is 177,000 triangles (25,000 before) in eight pieces.
A change to the terrain rewrites about 9 MB of models. Ground is no longer level everywhere: place things
with surface_dress.lua's `ground(x, z)`.

### The dam: the same rock, and water that moves

**Context.** After the valley, the Spillway looked like the first grey box: flat rock skins on boxes, a
straight wall for a dam, still water, and a turbine whose script turned an entity that did not exist.

**Decision.**
- *Rock.* `tools/gen_dam_rock.py` imports the valley's generator (noise, beds, reduction, material cuts) and
  describes the canyon, the gorge's sides, the caravan's terrace and the reservoir's shores. The triangles are
  the colliders. It checks heights, free air and that nobody can walk out, and writes what grows to
  `spillway_green.lua`: on turf only, never on paving. The concrete of the three puzzles did not move.
- *Dam.* `tools/blender/build_dam.py`: an arch, 2.4 m deep in plan at the crest and still the old plane at the
  foot, so all sub-areas meet it as before. Low parapet with rails; an unseen collider keeps the player on it.
- *Water.* The frame data has no clock and the engine was not to change, so materials with `occlusion` above 1
  are running water in `mesh.frag`: 2 a surface (three ripple layers, froth, the sky's own reflection), 3 a
  sheet (foam, falls). A script passes the time in the instance's metallic, 0..1 in 20 s, and the pace in its
  roughness; every layer moves by whole repeats in a cycle, so the wrap does not show. Surfaces stay opaque:
  see-through ones are sorted by their middle and would cover their own foam. `spillway_water.lua` drives it.
- *Turbine.* `Spl Turbine` is the visible runner. Lamps, gauges, windows and the pool follow its speed.
- *The crew.* `spillway_camp.lua`: a watch post, a boat half repaired, the trunk cable cut on a block, painted
  warning lamps, gates wedged open, 47 days counted on a wall. No text.

**Consequences.** Move a sub-area in spillway.lua: change it in the generators too. A clock in the frame data
would let two water bodies run at different speeds without whole repeats; not needed so far. Falling into the
reservoir now counts as falling into water.

## ADR-039: A voice, taught controls, and scenes that take the camera

**Why.** The first play-through by hand: written hints go unnoticed, and the key list at the
bottom both clutters the screen and gives away abilities the player does not have yet.

**Voice.**
- Lines live in `tools/voice/lines.txt` and are recorded ahead of time by
  `tools/voice/record.py` (Kokoro-82M, offline) into `assets/voice/`. The game plays files;
  no speech model ships with it. One number, the mood, moves KEEPER's voice from calm to
  deep; it rises from room to room and turns inside one scene at the relay.
- `forge.audio.speak/hush/speaking`: one spoken line at a time, outside the group that all
  other sounds are in, so that they can be turned down to 40 % while it lasts. It waits with
  the pause menu.
- `voice.lua`: priorities (small talk, hint, story), waiting lines that lapse, once per run.
  Its hint director watches progress in a room (plates, bells, sockets, beams, glass) and
  speaks up after 38 s without any, then every 30 s: a nudge, a direction, plainly how. Only
  with the last does the written hint appear.
- Subtitles wrap, have the speaker's colour, three sizes, and can be turned off for lines
  that are heard. Lines without a recording always show.

**Controls.** `forge.hud.teach({"jump"})` takes actions; the host draws the key, and later the
controller's button. `teach.lua` shows each control once, when it is first needed. An ordered
mission shows what is done and what is next, then only "- - -".

**Scenes.** `forge.camera.shot(eye, target, fov)` holds the camera for a frame,
`forge.hud.set_bars` and `set_lids` draw bars and eyelids. `cinema.lua` plays written scenes
(shots and cues, SPACE skips, cues marked `always` run even then) and live ones, which start
in the player's eyes, look for a free side of a thing and return. `story.lua` has the first
two: waking up (New Game) and the relay.

**The way in.** A name card (4 s, any key skips it); on the very first start three pages of
settings (screen with brightness marks, sound with a spoken sample, mouse), which are the
same rows as later under Settings; then the title over the first room, with a slow camera
(`STORY.title`) while only physics runs. New Game wakes the player up. `setup_done` in
settings.ini remembers the first start; dev and autoplay runs skip card and pages.
Settings has four pages. The Controls page names what the player has learnt and shows a
sealed row for the rest. Brightness is a power applied last in `composite.frag`; the
interface is drawn after it and does not change, so its test marks apply it themselves.

**Name and first scene.** The game is called SAFEKEEPING (working title; VAULT stays the name
in the code). Its lettering is drawn stroke by stroke, so it can write itself and let the
letters KEEP glow alone. UNIT-7 wakes in the middle one of seven glass tubes on the back
wall of the first room: boot lines (`forge.hud.set_console`), eyes, glass, fog, two steps.
Fog is a soft card (`fog_puff`): see-through surfaces rougher than 0.98 mirror nothing, or
the card's empty corners would show.

**Round the valley.** Two rings of mountains, fog banks between them and a rough far dam
(`tools/gen_far.py`), only in place while the player is in the valley, since the rail tunnel
of the next level runs through the same space. View distance there is 400 m. When the relay
is sent, KEEPER runs as packets of light through a trunk cable, the dish turns and the fog
opens on the dam: each level is meant to end by opening the view toward the next.

**Not done.** Controller input (prompts already know the Xbox buttons), HDR output, a live
scene in use, a title scene that follows the player's progress.

## ADR-040: After the second play-through: HDR, simulated smoke, rebirth, a simpler drone

**HDR.** `DisplayHdr` asks Windows whether the window's screen can do HDR and is in it. A
normal start switches it on and gives it back on exit (`hdr=0` or `FORGE_HDR=0`: never). The
window is then a 16-bit float scRGB surface. `composite.frag` gives the same picture up to
paper white; what glows goes on above it, up to the peak the screen reports. The interface is
drawn on top as before, and one last full-screen pass multiplies everything by paper white
/ 80 nits. The NVIDIA driver offers such surfaces only while Windows is in HDR. FXAA works on
8 bits, so with it nothing gets brighter than white. **Not seen on an HDR screen by the
author**: checked with validation on the AMD GPU with a forced surface.

**Smoke.** Playing volume files is far too dear. `tools/blender/sim_smoke.py` runs a gas
simulation in Blender and renders 64 pictures; `tools/pack_smoke.py` packs them into one
sheet. A material with `sheet = 8` plays it: an item's emissive says which picture (r, may be
between two) and how dense (g). A see-through material needs opacity below 1, or it is drawn
as a solid one. Cards fade out close to the eye.

**Dying** (`reborn.lua`). In each room of the Vault and once in the valley stands a glass tube
with a spare body. The checkpoints did not change: the player is put on them at once, and a
4 s scene shows the mind leaving the old body for the tube. The last four bodies stay lying.
R only resets the room, without the scene.

**SPARK.** F used to ask whether the drone had a straight line to the spot from wherever it
floated, so it refused things in plain sight. Now what the player can see it can reach (over
the player's head if need be). Holding F shows a ring and a word for what it would do there;
a refusal names its reason. Q always calls it back. It speeds up when far behind and follows
by itself when left in an earlier room. `tools/dev/test_drone.lua`.

**Crates.** Dynamic bodies are swept (`LinearCast`). Room 9's inner walls reach the ceiling,
since a crate thrown over them onto the last beam opened the exit. Whatever still gets
outside comes home. `tools/dev/test_walls.lua` throws 864 crates.

**Tests** run with `FORGE_RELOAD=0`: an edited script no longer restarts a run in progress.

## ADR-041: The dam as a place, a ride out, and people who look like themselves

**The dam.** Its canyon is one volume cut into pieces (`tools/gen_dam_rock.py`, like the valley):
one bumps into the triangles one sees. An arch dam, gates and the hall's front come from
`tools/blender/build_dam.py`, what the last crew left from `build_dam_story.py`.

**Running water.** A material with `occlusion = 2` (a surface) or `3` (a sheet: foam, falls) is
drawn by its own branch of `mesh.frag`. The frame data has no clock, so a script passes the time
in the instance's metallic, 0..1 in 20 s, and how lively it is in its roughness; every layer moves
by whole repeats in that time, so the jump back does not show (`spillway_water.lua`).

**The finish.** `ending.lua` owns what follows the crown gate: Bram, the cable station, the
cabin, the forest, the card. It wraps the Spillway's hooks. The second Wren at the caravan and
the countdown to the win screen are gone from `spillway.lua`. Half way, in mist, the line jumps
to a place of its own, so that dam and forest never have to stand side by side. A save made
after the talk loads with the cabin open. Suite `ending` (21) in `gate.sh`.

**Wren and the tubes.** The spare bodies (`kit_unit.glb`) keep the first model and its material
names; Wren's paint has names of its own, or changing him would repaint them.

**HDR, corrected.** ADR-040 says the NVIDIA driver offers HDR surfaces once Windows is in HDR.
On the owner's hybrid laptop (the panel hangs on the AMD GPU) it does not: five SDR formats,
Windows in HDR or not. The game used to switch the screen and then draw a dim SDR picture on it.
Now it hands the screen back at once, notes `hdr_refused=1` in settings.ini and does not try
again until the player touches the HDR switch. While it holds the screen, `hdr_on.tmp` lies next
to the settings: a run that was killed leaves it, and the next one knows whose HDR it finds. An
HDR picture on such a laptop needs another way to present (through DXGI); not done.

## ADR-042: Every death its own picture, then the line, then a tube

Replaces the point of light of ADR-040 that flew through the rooms: it needed a free way from
every place of death to every tube, and would have needed one more for each new level.

**Four steps, the same everywhere** (`reborn.lua`): the death seen from outside, by cause; the
light goes out and the picture glitches; a ride through the inside of a data cable
(`cable.lua`); the tube. The ride takes place far away from every level, so nothing of it
depends on where one died or wakes. A new level adds a tube, a row in `R.tubeFor` and its lines.

**Causes.** `K.respawn(how, level)` names it: hit, void, lava, short, water, stuck. The clips are
baked into one model (`unit_dies`): the spare body cut into shards, one bone each, below the
bones of its limbs. "hit" comes out of a rigid-body simulation in Blender. Baked, because loose
physics bodies would have to be stored somewhere while nobody dies, and would get stuck in walls.

**The catwalks in the shafts are solid now.** Whoever lands on one dies of "hit". A crate that
lies on one comes home after a second (it never falls below `voidY` any more).

**The dam** has three tubes of its own (`spl_tube_shed`), dark until SPARK has used them.
Suite `deaths` (29) in `gate.sh`.

## ADR-043: HDR through a Direct3D window, and a curve that keeps its colours

**Why.** On laptops where one GPU draws and the screen hangs on the other, the drawing GPU's
Vulkan driver offers no HDR surface, whatever Windows is set to. Direct3D windows have no such
limit: Windows itself carries the picture across.

**How.** `DxgiPresent` (private to the renderer, Windows only) opens a Direct3D 11 swapchain
(16-bit float, scRGB) on the SAME GPU, shares three textures with Vulkan
(`VK_KHR_external_memory_win32`) and one fence, a timeline semaphore on our side. Vulkan draws
into a texture, Direct3D copies it into the window. `VulkanSwapchain` picks it only if HDR is
wanted and the driver has no HDR surface; everything else goes the old way, and so does a
machine where any step of it fails. Measured on the owner's laptop: 60 fps, highlights of 554
nits in the window over a scene of 5; resize, minimise, fullscreen, no validation messages.

**The curve** (`composite.frag`). Up to the middle greys as in SDR. Above, the same ACES curve
with the headroom of the screen, so an amber lamp gets brighter instead of white (608, 505, 283
nits; before 616, 588, 502). What glows is read as Display P3. White is 200 nits by default
("HDR brightness" in the options), not Windows' own SDR white, which may stand at 80.

**The peak** is asked before the switch and kept (`hdr_peak`): the owner's OLED says 616 nits
in SDR mode and 123 once in HDR.

**Handing the screen back.** Some virus scanners run a new program once, hidden, and kill it
before the real start; that copy switched the screen to HDR and never back, and the real run
then took HDR for the user's own setting. Windows notes when HDR was switched: if that was
after our process was made, but before it ran, it was such a copy, and we switch it off when we
leave (`hdrCameOnSinceStart`). "Is the window in front" does not tell the two apart.

**Molten ground.** The arc yard has a death of its own ("scorch"): struck in mid-air, limp, then
the ground takes the body. The melt under the arcs is what years of them have made of it.

## ADR-044: Going from one location to the next without a cut

The rail cart used to roll a metre, fade out, and be elsewhere. Now it leaves the valley on real
rails: a gate in the yard's fence, a ramp cut into the terrain (`gen_terrain.py`), a portal, a
tunnel. The dam's tunnel stays where it is, 210 m further on: both have, metre for metre, the
same 18 m between two steel shutters. One drops behind the cart, everything jumps, the one
ahead winds up. Dark alone was not enough, one would have seen the daylight behind. This is
the pattern for the next locations, and the place where they can load.

While it rides, the cart's collider is put away and the player is carried by script at their own
offset from it: on a slope the character controller drifted on the moving body.

## ADR-045: Things, plans and bodies one can change

**Rules in Lua, pixels in C++.** `pack.lua` knows what one has, `book.lua` says what stands on each
page (`BOOK.view(page)` returns a table, `BOOK.act(action, id)` does something), `sandbox/src/Book*`
draws it and owns keys, mouse and opening. While it is open the world stands still, as in the menu.
Tests drive the rules without the screen (`test_pack.lua`) and the screen without the rules
(`test_book.lua`, with a made-up BOOK).

**The ledger.** What every plan still open costs must always be within reach: carried, stored, with
the body that waits, or lying in the land one is in. What was destroyed beyond that is owed and comes
back, one or two at a time, at an empty spot more than 22 m from the player. So nobody can get
stuck, and nobody can farm for ever: once nothing is owed, nothing comes back. Checked with two
thousand turns of chance. Things left in another land count as out of reach.

**What dying takes** depends on the death (`FATE`): fire, the void and the shafts take everything,
arcs leave it with the body, water carries it ashore. Great parts, plans and their one-time pieces
are never lost. Gear is, and one piece of it can take a death for you (`PACK.guard`).

**Maps** are text files of lines in world metres (`assets/maps`, `tools/gen_maps.py`), drawn as
lines at any size; the fog is one bit per cell, kept in the save as hex. SPARK's position lifts it too.

**The dam's crest** has given way between x 822 and 830.5. The legs that carry one across are printed
in a capsule by the stairs, once KEEPER's lock on it is broken (`capsule.lua`). A burst is a push for
0.3 s, renewed every frame, that also holds one up; without it the gap is too wide (tested).
A save from before all this that is past the crossing is given the legs.

Named materials: 3,072 now (the table was full at 1,024: each part of a model takes one).

## ADR-046: UNIT-7 from outside, fights, and machines that step

**One controller, two views.** The character controller is the same in first and third person (V).
`sandbox/src/Body.*` turns what it does into a body: loops of one gait family share one phase, their
speed follows the ground covered, the hips sink to the lower foot, soles turn to the slope, the whole
body leans into changes of speed. `ChaseCamera.*` hangs behind it: a ball is cast to the shoulder and
back, in at once and out slowly; a thin thing that only passes by is let pass. In third person the
player's speed has a body's inertia (21 m/s^2 instead of 60), in first person nothing changed.

**No pops.** `anim::Animator` got inertial changes (what the old movement had left, in place and
speed, dies away under the new clip), blends at one phase, a clip on the upper body only, travel of
the root handed to the caller, springs for blows and two-bone IK. All of it costs nothing unless used.

**Blows.** Lua says what and when (`combat.lua`, numbers in COMBAT.TUNE; clip times in the generated
`body_clips.lua`), C++ moves. In the wind-up the body slides and turns to whom it means, so that fists
meet metal; a hit stops the world for 0.05 to 0.11 s and kicks the camera along the blow.

**Machines** (`foes.lua`, `sandbox/src/Mobs.*`) have clips for head and tools only. Their legs step:
each foot stands where it was put until the body leaves it behind. Never more than two attack at once.
Broken, they fall into loose bodies (`foe_parts.lua`). What flies at them is noticed one frame ahead,
or a crate could strike and lie still between two frames.

**The boss** (`harvester.lua`) can only be hurt by what it throws: a whistle fixes the lane, a trunk that
flies into a cradle stays there, and the player lets it fly back. Its turret is turned by the script
(`forge.anim.bend`), its pins are bones moved out of sight (`forge.anim.shift`).

**Verbs from the host.** `ScriptEngine::expose("mob.go", fn)` gives scripts a function with plain values
(`scripting/Value.hpp`). New systems of the game use it instead of one hook per verb.

**A place to try it:** title menu, "Test Places". Suite `combat` (32). Nothing in a test place is saved by itself.

## ADR-047: Open country, and the Hollow Wood

**Ground and plants are no entities.** `engine/world`: one height map (640 x 640 m) as 400 tiles with four
meshes each, all in ONE pair of buffers (`Renderer::addMeshes`: one by one they took 5 s and 3,200 memory
blocks, and some drivers allow 4,096), four surfaces blended by weight in `mesh.frag`, one height-field
collider. 40,000 plants in cells of 24 m; each shows the model that fits its distance (full, light at a third
of the triangles, a picture on crossed cards). They only add draw items; the renderer batches them.
Measured at 1920 x 1080 on the owner's laptop: 8.5 to 9.8 ms of GPU, 1.7 ms to build the list.

**Generated.** `tools/gen_wood.py` makes heights, cover, plants, places and paths from fixed seeds, and
`gen_maps.py` the map sheet from the same data. A change of the land means running both.

**Mist** lies on the ground: density at a base height that thins out upward, integrated along the ray
(`common/haze.glsl`), for ground, plants and sky alike. **Wind** bends what has `sway` in materials.ini,
the same in the picture, its depth and its shadow.

**Lands.** `land.lua` says who owns light, rules and update beyond the three old places. The wood is loaded
the first time one goes there (under 1 s), behind the card of the cabin ride.

**Paths for machines** (`engine/nav`): a grid with clearance, A* pulled tight, a shared field toward one goal.
Heights come from the ground itself; rays through 8,000 tree trunks took 52 s.

**Quests** (`quests.lua`) are data on top of the missions; the journal lists people first and never says main or
side. A thin compass and the distance to the next known place show in open lands only.
Suites `nav` (28), `quests` (34), `wood`.

## ADR-048: After the first play-through: one journey, one voice, things that are there

**The cabin ride is a journey, not a film.** It cannot be skipped (`forge.hud.offer_skip(false)`), shows no title
card, and goes dark only while the wood is built. `ENDING.hang` then carries the same cabin over the last 52 m of
the wood's own line (`wood_home.lua`), by night, with the player in it. The body, the steps and the chase camera
use the character's velocity WITHOUT that of the ground it stands on (`PhysicsWorld::characterCarry`): it walked
on the spot in every moving cabin before.

**Hours.** The wood has a night, a morning and an evening (`WOOD.setHour`); the hour is in the save. The chair by
the stove goes from one to the next, mends the hull and saves. Saves from before this start in the morning.

**The game says when it saves.** A mark at the lower right for 2.6 s after each file, and a card at the start that
shows it. Files were and are written whole and then renamed, so the mark warns more than it must. New: a save after
every rebirth and every rest.

**A drone that wants something.** `drone.lure = { at, look, station, word }`: SPARK flies there by himself when he
has nothing to do, and a look near it is enough for F. The lock on the crest uses it for four states (look at the
cell, look at the cradle, let me in, once more); G in the wood uses it to lead three hops of ten metres instead of
drawing the way on the ground. The compass shows a goal in the wood only while he does.

**The broken crest** is a shaft: the lake runs over what is left of its side (`spl_breach_slick`, dark, and
`spl_breach_fall`, white, `tools/gen_dam_water.py`) and a row of sheet piles keeps it off the hall. The piles also
do what an invisible wall did before: nobody walks round the gap over the roof. The other invisible walls on the
crest are gone; rails, hoists and catwalks collide with their own triangles. A fall of more than 6.2 m onto
something hard ends a body, at the dam and beyond (`reborn.lua`).

**The wood is solid.** Scattered logs, root plates and rocks have boxes (`Species.box`), props their own triangles.
Plants bend away from the player (one vec4 in the frame uniform, `wind.glsl`), rustle, and bushes slow one down
(`forge.world.brush`, `forge.player.wade`).

**KEEPER's voice** changes once, at the tower, and never back: the kind voice in the wood read as a mistake.
Suites `pack` (49) and `wood` (69) hold the checks for all this.

## ADR-049: After the second play-through: fewer rooms, one body, a companion

**Eleven rooms instead of seventeen.** Rooms 1, 3, 6, 7, 9 and 10 taught what a neighbour taught already and are gone;
the rest moved together (their numbers in the code stay, on the walls they count 1 to 11). Room 14 is no puzzle any more
but the bay where bodies are mended: the use key, things that lie about, damage and mending, and SPARK going INTO a cut
line, which the dam's lock asks for later. Saves say `version=2`; version 1 is still read (`fromV1` in scene.lua).

**One reach, one body in both views.** The glove takes what the crosshair is on; if that is nothing, the loose thing
nearest to it within 3.5 m of the body, a little beside it through the eyes, more from behind (`wouldGrab`, main.cpp).
From behind, walking starts and turns as fast as through the eyes, so jumps carry equally far. Looking down one sees
one's own body: the same animated one, its head and right arm not drawn (`Animator::stow`; the arm is the glove one
holds up), while the shadow keeps them (`DrawItem::shadowOnly`).

**One hull for everything** (hull.lua). Falls cost by height (free up to 3.6 m, deadly from 10.4 m), cables and machines
take from the same. It mends by itself to the next third; a piece of scrap (R held) mends more, anywhere. So R as "start
this room again" has to be held, too. The bar stands at the lower left, always.

**A death knows its story** (words.lua, reborn.lua). `WORDS.pick` chooses a line by facts: land, area of the last
checkpoint, cause, how often here, what became of one's things. A land, cause or checkpoint without lines of its own gets
the general ones. Which land somebody is in has one answer (`LAND.placeOf`). What is left of a body is loose parts with
physics (`unit_parts.lua`, `build_deaths.py --parts`); three bodies stay, whoever walks into them sends them rolling.
One falls to the ground one sees (`DROPS`, drops.lua); only what has no visible bottom ends in mid-air.

**The ledger counts what can be reached.** A spot with `past = "strider"` counts from the day the part is made. It had
counted two pieces of scrap beyond the gap that the part is needed for, and so owed the player nothing.

**SPARK is somebody** (spark.lua, `build_spark.py`, `gen_spark.py`). A body with an eye, two lids and two fins, ten small
sounds, and while nobody sends him anywhere one act at a time, picked from what just happened: he meets us from behind a
crate, hides when KEEPER speaks, copies lifting a crate, cheers, shows each skill where it is first needed, points at
things that lie about, falls asleep. He flies on a soft spring beside one, never above the lamps as before.

**The play log** (PlayLog, playlog.lua, `tools/dev/playlog.py`). Every two seconds a small picture (copied on the GPU,
nothing waits for it) and a line: where, what, which room; at once for deaths, blows and F8 marks. It stays on the
machine (`playlog/`, eight sessions, `playlog=0` in settings.ini turns it off). "It broke at about 21:43" can be looked at.

**A robot plays the Vault** (`test_play.lua`, suites play1 and play3): real key and mouse events, first through the eyes,
then from behind, every room to its end.

## ADR-050: The opening is seen from inside the machine

**One picture without a seam.** New Game goes on from the menu's own picture: the lamps of the first room go out one
by one (`title.lua` finds them by place: `FACILITY_LAMPS` and the `Kit` pieces near each), the picture tears, the
word stands over water, its light runs into our tube, and that flash is the first moment of `boot.lua`. No fade to
black lies between them. `STORY.wake` keeps its meaning: skipped at any point, it leaves the same state behind
(`tools/dev/test_opening.lua`).

**Water that mirrors one thing.** The engine has no reflections of the scene. In the hall everything that stands or
runs above the water is simply there twice, mirrored below a see-through surface; only the word is worked out in
the shader (`stillWater`, material `still_water`, `occlusion` 5), as a picture on a plane, so that the swell and the
rings of drops bend it and its light draws out into streaks. The numbers it needs (letters, drops, time) travel in
the instance's emissive, tint, roughness and metallic, 8 bits each. It is drawn before all other see-through things.

**An eye that starts.** `forge.render.set_eye(raw, blur, tone, gain)` (composite.frag) shows the real room in blocks,
one colour, torn rows, out of focus or wrongly exposed; the screen over it is `forge.hud.set_boot` (BootScreen.cpp):
the script says what it shows, the host how it looks. The script sees both a frame apart (the interface is drawn
from the last frame), so `boot.lua` keeps the eye bad for one frame longer. Neither that nor the glitch is applied
behind a menu.

**KEEPER's voice as a line** follows values measured beforehand (`tools/voice/levels.py`), not the sound device: the
picture is the same without one.

**`BOOT.calm`** is asked by everything that flashes, tears or shakes. No setting shows it yet.
