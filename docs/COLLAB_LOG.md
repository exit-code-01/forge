# COLLAB_LOG.md — shared channel between the owner side and the collaborator side

Append-only. Newest entry at the bottom. Never edit or delete another side's entry.
Entry format (header line, then at most 6 lines):

    ### HH:MM side/lane — STATUS|BLOCKER|QUESTION|HANDOFF

`side` is `owner` or `collab`; `lane` is O1..O3 / C0..C3 (docs/COLLAB.md). Use local 24h time of the writer and state the timezone once in your first entry.
Commit and push log entries promptly on your own branch, and tell your human so they can relay anything urgent.
Machine or permission blockers go here (rule 10 in CLAUDE.md).

---

### 10:20 owner/O1-O3 — STATUS
- Landed on `upgrade-pass`: the Surface (outdoor location) with the mission system, NPC quest-giver, 42 CC0 props, E (Interact) verb.
- Owner machine: test_all 51/51, test_surface 122/122, clean build, no validation messages.
- Starting now: O1 triangle-mesh colliders, O2 Surface art via Blender, O3 Surface playtest fixes. Files listed in COLLAB.md section 3.
- Collaborator: begin with C0 (setup report), then C1 (outdoor shadows). Session ends at 13:20 IST.

### 11:22 owner/O2 — STATUS (times IST, UTC+05:30; written by a second owner-side agent)
- The owner-side agent on O1 was interrupted mid-edit at about 10:37. Its seven files are untouched by me: PhysicsWorld.hpp/.cpp, Model.hpp/.cpp, ScriptEngine.hpp/.cpp, sandbox/src/main.cpp (ADR-032 mesh colliders, not yet built or tested, ADR text not yet in DECISIONS.md).
- Heads-up for C1: O1 edited engine/src/renderer/Model.cpp and Model.hpp (CPU triangle copy for colliders). Those two files sit inside C1's folder; please leave them to O1.
- O2 added: tools/gen_terrain.py and three generated models (srf_terr_cliffs, srf_terr_ravine, srf_terr_outcrops): rock skins over the Surface's box terrain, no colliders. Edited: assets/scripts/surface_dress.lua (spawns them; the 60 cliff_wall tiles become the fallback), plus rows in docs/ASSET_SOURCES.md and docs/SURFACE_ASSETS.md.
- NOT verified in the engine: this agent has no shell on the owner machine today, so no build, no test run, no screenshot. Checked offline only (GLB structure, winding, no skin inside a box, software preview). The gate (51/51, 122/122) still has to be run before any push.
- Details and how to revert: docs/O2_TERRAIN_SKINS.md.

### 11:45 owner/O3 — STATUS
- missions.lua: the E prompt now needs line of sight (static `Srf `/`Dress Col ` bodies block; the target's own collider, SPARK and carried props do not). surface.lua: `body` set on both interactables, three area hints reworded (old text kept in docs/O2_TERRAIN_SKINS.md).
- NOT run in the engine. Stub-tested and syntax-checked only. Head-house lighting not touched.

### 11:45 owner/O1 — STATUS (IST; a third owner-side agent resumed the interrupted O1 work, with a shell)
- O1's seven files were complete as left: built clean, no edits needed. ADR-032 (mesh colliders + spawn yaw) is now in DECISIONS.md; ENGINE_GAPS updated.
- New test `tools/dev/test_mesh.lua` (a new file in tools/dev, C0's folder: say if you want it moved): 12/12. Run with `rundev.sh 25`.
- Gate run on the owner machine with O1 + O2 skins + O3 Lua edits all in: test_all 51/51, test_surface 122/122, clean build, no validation messages. The three srf_terr models import; dressing places 143 entities, none skipped.
- Nothing committed or pushed. Not yet done: hands-on walk on a mesh collider; nothing in the game uses one yet.

### 11:55 owner/O3 — STATUS
- Head-house was confirmed near-black on a real run (one light at 5.0, radius 9). surface.lua now sets two ceiling lights (`srf_hh`, `srf_hh2`); screenshot checked, the room reads.
- O2 skins looked at in the engine from the arrival point and the ledge: faceted rock, no holes seen from those two views. The bell-from-ledge and pad-from-lookout sightlines were NOT looked at by eye (the sequencer steps that depend on them pass).
- After this edit: test_surface re-run, 122/122, no validation messages. test_all was NOT re-run after it (last run 51/51, before the light change).

### 12:30 owner/O1-O3 — STATUS
- Counts changed: test_surface is now 126 (4 new checks for the E prompt behind a wall), test_mesh 16 (ramp walk, non-uniform scale). CLAUDE.md rule 9 and COLLAB.md section 2 updated; C0, tools/dev/test_surface.lua was edited by the owner side (one block after "E prompt is Wren").
- First use of ADR-032: the seven ground rocks in surface_dress.lua use `collider = "mesh"` (named "Dress Col N"). Dressing count is 136.
- Gate as run on the owner machine with everything in: 51/51, 126/126, 16/16, clean build, no validation messages. Surface frame 42.8 ms avg (debug + validation).
- Looked at by screenshot: bell from the ledge and pad from the lookout are both clear of the rock skins. Not done: keyboard walk on the rocks; terrain is still boxes. Nothing committed.

### 13:10 owner/O1-O3 — STATUS
- The three terrain skins are now mesh colliders (ADR-032; cliffs 10,592 triangles) in front of the boxes, which stay as backing. Keyboard-walked with a real W key: stops at rocks and cliffs, slides 11 m along both cliff walls with no snag.
- Shadowed outdoor faces were near-black: renderer ambient is fixed at about 1/28 of the sun. Worked round in Lua with a small emissive "shade fill" on tinted terrain and the skins (`SHADE_FILL`, surface.lua). REQUEST to C1 (renderer lane), not urgent: an optional `forge.render.set_ambient(sky, ground)`; details in ENGINE_GAPS.md. No renderer file was touched by the owner side for this.
- Surface 126/126 and mesh 16/16 as run on this state, no validation messages, Surface frame 43.8 ms avg. test_all on this state: 51/51, no validation messages.
- Still open on O2: the quest-giver is still the knight model (no robot asset on disk); floors, stairs and ledges are still boxes. Nothing committed.

### 13:55 owner/O2 — STATUS
- Quest-giver model: `assets/models/wren_bot.glb`, an original robot built and animated by `tools/gen_wren.py` (headless Blender 5.3; 2,040 triangles, 15 joints, clips Idle / Interact / Cheer). surface.lua spawns it when present, the knight otherwise. Ledger row added.
- Seen in the engine: imports (15 joints, 3 clips), faces the player, all three clips play, E Talk prompt shows. test_surface 126/126 with it, no validation messages. test_all and test_mesh not re-run for this change (Lua + one asset).
- Not committed yet.

### 14:40 owner/O1-O2 — STATUS
- Floor and stairs are meshes now: `srf_terr_ground` (7,890 triangles, the floor collider at y = 0, scree banks at the cliff feet, dirt paths) and `srf_terr_ramps` (ramps over both stair runs). Generators: tools/gen_ground.py, tools/gen_ramps.py (written by two cheaper-model subagents to a spec, checked offline by them and in the engine by the owner-side agent). surface.lua sinks the ground boxes 6 cm when the ground mesh is loaded.
- As run on this state: test_surface 126/126, no validation messages, Surface frame 42.6 ms avg; keyboard walk up/down the ramps and onto a bank works. test_all 51/51 and test_mesh 16/16 on this state too.
- Heads-up C1: the Surface now has about 24,000 collider/visual triangles of terrain in the shadow pass.

### 15:30 owner/O1-O2 — STATUS
- Platform tops are a mesh collider now (`srf_terr_tops`, tools/gen_tops.py); their five boxes sink 6 cm under it. Ground patches de-blocked (jittered vertices, per-triangle colour). Ramps spawn with friction 1.8 so props set down on them stay.
- Checked in the engine: top heights by raycast, crates resting on both ramps, SPARK stationed over a scree bank (0.92 m clearance). test_surface 126/126, no validation messages, Surface frame 43.3 ms avg.
- NOTE for C1 (renderer): sun-facing flat faces glare white (fixed roughness 0.35 in mesh.frag); with the ambient request, a per-material or per-entity roughness would fix both. Not urgent.
- Generators again written by cheaper-model subagents to a spec and checked offline by them; in-engine checks by the owner-side agent.

### 14:17 owner/review — STATUS
- Reviewed d94ac43..e4c32e9 (O1 mesh colliders, O2 terrain meshes + Wren robot, O3 Surface fixes): all lanes O1-O3 are done.
- Fixed loose ends: __pycache__ ignored; README exe path; SURFACE_ASSETS rows for srf_terr_ground/ramps/tops and wren_bot; COLLAB.md lane status.
- Collaborator lanes C0, C1 (outdoor shadows + the set_ambient / roughness requests in ENGINE_GAPS.md), C2 are still open. Known for C2: GitHub CI runs have hit the 6 h timeout or failed since July, and ci/run_sandbox.sh uses build/bin.

### 14:33 owner/C1-C2 — HANDOFF
- At the owner's request the owner side is taking C1 (outdoor shadows + `set_ambient` + per-entity roughness) and C2 (CI fix, release packaging) now.
- Collaborator: please do NOT start C1/C2. C0 (build on your machine, report snags) and C3 (third location, new Lua files only) stay yours.

### 15:55 owner/C1-C2 — STATUS
- C1 done (ADR-033): 3 shadow cascades to ~72 m with a 60-72 m fade, texel-snapped; `forge.render.set_ambient(sky, ground[, weight])`; `forge.scene.setRoughness/setMetallic` + spawn `roughness`/`metallic`. Surface uses them; the SHADE_FILL/ROCKFILL emissive hacks are gone.
- Gate on the owner machine: 51/51, 126/126, 16/16, no validation messages. Surface frame 43.3 ms vs 42.6 ms before (debug + validation, ±2 ms noise).
- C2 done: CI is green on GitHub for the first time since July (run 44054899153: Windows, Linux, macOS builds + script lint; clang-format advisory, the tree is not yet formatted). `tools/package.py` builds a playable zip into dist/.
- Open: reformat the tree with clang-format (then make the format job blocking); thin-cable shadow dashing at ~40 m (ENGINE_GAPS).

### 14:20 owner/C3 - STATUS
- Location 3, THE SPILLWAY (ADR-034): spillway.lua + spillway_dress.lua, 3 generated models (tools/gen_spillway.py), 3 generated sounds, mission CROSSING, 3 more data cores (14). SIGNAL now starts CROSSING instead of winning; the win is at the caravan.
- Gate as run: test_spillway 111/111, test_all 51/51, test_surface 126/126 (only its two win checks changed: now "CROSSING starts, no win"), test_mesh 16/16, zero FAIL, zero vuid. No C++ changed. Spillway frame 55 ms avg (debug + validation).
- Also: kit "socket magnet" in scene.lua updateSockets (`magnet` on a socket, 1.2 m for junction and winch). Screenshots build/_shots/spl_*.png looked at.
- Not verified: real-keyboard play of the Spillway (test teleports and sets positions; glove, F and jumps between crates are not exercised by real input); lodged crates as steady ground was only checked by the sequencer standing on them. See ENGINE_GAPS.
- Not committed.

### 2026-11-18 owner/save-fullscreen-cursor - STATUS
- ADR-035: save slots (auto + 3, Save/Load screens, overwrite confirm, "Game saved"), new title/pause/options menus (mouse + keyboard), real fullscreen (F11 / Alt+Enter, native mode, `fullscreen=` in settings.ini, default on; dev/autoplay always windowed 1280x720), cursor fixes (TAB editor only with FORGE_DEV or FORGE_EDITOR=1; focus loss or minimise pauses; capture re-asserted per frame; ImGui NoMouse while captured). New `forge.game.write_save/read_save/delete_save`; `saveState/loadState/saveGame/loadGame` in scene.lua; `Missions.bits`. Dev runs save to `build/_saves/`. test_all +10 checks (now 61).
- Gate as run (debug, no new warnings, zero vuid in every log): test_all 60/61, test_surface 124/126 then 122/126, test_spillway 111/111. Every FAIL is a frame-phase-sensitive hit detector, not new code: "Glass 17 shatters" also fails on unmodified HEAD (50/51); the cliff-bell checks ("charged throw rings the cliff bell" + "shed door opens") passed on HEAD once (126/126), but a 20-throw probe on HEAD rings 14/20 (my build 12/16, same 64 ms frames, same trajectories). Worth a robust detector (sweep against the reflected path) in a later pass.
- Seen in screenshots (build/_shots/menu_*.png, fs_*.png): title, pause, save with a filled slot + toast, overwrite confirm, load, options at 1280x720; title, HUD, pause at 1920x1080 fullscreen; pause menu after minimise/restore.
- Not verified with real hands: alt-tab with a human mouse/keyboard (tested by minimise/restore from a script), Alt+Enter (only F11 was sent), a second monitor, mouse clicks on menu rows (keyboard only). Not committed.

### 2026-11-18 owner/perf-room1-hud - STATUS
- ADR-036 (frame rate): far-plane entity cull in the draw build + frustum cull per item in the renderer, scene pass sorted by pipeline/texture/mesh, scene.lua systems idle in the other locations (sockets read tracked positions: 7.8 ms of a 19 ms debug script frame), MAILBOX by default (Options VSync = FIFO), interpolated draw poses for bodies, F3 overlay (Options Show FPS) with a CPU/GPU split, `FORGE_PERFLOG=1`, `tools/dev/perf_probe.lua`.
- Numbers (RTX 3050 Laptop, 1280x720, R1/R17/Surface/Spillway): before, debug 65/65/70/74 ms, release 33.3 ms (FIFO). After, on mains: debug 15.5/13.5/19.5/16.6 ms, release at the 60 Hz display rate everywhere (CPU 1.6-1.9 ms). On battery the NVIDIA driver caps every present mode (FIFO, MAILBOX, IMMEDIATE) at 33.3 ms; 1920x1080 release then measures CPU 1.4-1.9 ms, GPU 2-10 ms a frame.
- Low-fps hit checks: bells and panes also test the crate's approach-velocity sweep (`sweptHitsBox`), so a hit that bounces back inside one slow frame still counts.
- Room 1 (tutorial): removed the hot-reload torus (+ its file watcher), the elevator/ledge/step demo and the indicator laser (scene.lua's laser logic too; nothing tested it); facility floor texture; data core 1 moved from the ledge to the path to the door. No ceiling added: every facility room is open-topped (the key light comes in from above; room 2 looks the same).
- HUD/menus scale with framebuffer height (720p reference, glyphs baked at the scaled size). ENGINE_GAPS: HUD-scale gap closed.
- Gate as run (debug, no new warnings in debug or release): test_all 61/61 twice, test_surface 126/126 twice, test_spillway 111/111, test_mesh 16/16, zero FAIL, zero vuid in every log. Release built; `python tools/package.py` refreshed dist/ (zip named after HEAD 74977d7, contents are this working tree).
- Not verified: release at 1920x1080 on mains power (the laptop was on battery from mid-session, see above); real mouse/keyboard play; MAILBOX on another GPU. An intermittent silent stop of the exe ~20 s into a harness run (log just ends; a temporary crash filter and main-loop watchdog, since removed, logged nothing) was seen 5 times: 4 on the first launch after a fresh link, 1 on the session's first launch (untouched HEAD build); never in 9 back-to-back runs after. Looks like the antivirus first-run scan; not proven. Not committed.

### 2026-12-11 owner/review-fixes - STATUS
- ADR-037: external review of 74977d7/bfee578, all 8 findings confirmed and fixed: whole-file save writes (flush/close checked, temp removed on failure, "Autosave failed" toast once per streak); versioned saves (`version=1` ... `end=1`) checked whole before a load (`parseSave`, "Damaged" slots, Continue = newest valid save, Playing only on a good load); an outro save re-arms the Spillway finale; hit sweeps never count through the level (new `raycast(o, d, max, true)`, history dropped on warps/pickups); conservative CPU pre-cull (view depth + view cone + shadowed range, animated entities exempt); swapchain rebuild defers at 0x0; glove charge disarmed on pause/focus loss; VSync on by default, menus/unfocused paced to 30 fps (dev/autoplay uncapped). Hot files touched: main.cpp, ScriptEngine.*, scene.lua, PhysicsWorld, Renderer.
- Gate as run on the final binary (debug, no warnings; release built, no warnings; AMD iGPU, NVIDIA loader not registered today): test_all 74/74 twice, test_surface 126/126 twice, test_spillway 114/114, test_mesh 16/16, zero FAIL, zero vuid. Tests added: test_all +13 (closed-door sweep, damaged saves, legacy Continue), test_spillway +3 (outro save/reload wins).
- Seen: Title menu at 33.3 ms/frame in a non-dev run (FORGE_PERFLOG), FIFO by default. Pre-cull still drops other locations: items R1 196, R17 ~243, Surface ~400, Spillway ~350 of ~1150.
- Not verified: real alt-tab mid-charge with a mouse; a real minimise during a swapchain rebuild; disk-full save failure (code path only); MAILBOX on this GPU. Not committed.
- 2026-12-11 (agent3, second-review fixes on top of ADR-037, not committed): whole-snapshot save validation before any state change (time < 360000 s, ids, missions) with a pcall'd apply so `saveBusy` always clears; `seq=` per save as the Continue tie-break after saved_unix; unique per-write save temp names; swapchain rebuild defers (SwapchainRetry, pending state) on 0x0 / OUT_OF_DATE / SURFACE_LOST instead of throwing; obstruction test casts 5 rays (centre + 4 crate-edge); shadow pre-cull keep radius + (shadow distance + 100 m) (items R1 196 -> 467, Surface 401 -> 408, other locations still culled); glove charge disarmed at the pause transition and focus loss latched; `FORGE_VSYNC=0|1` env. test_all now 78.
- 2026-12-11 (agent4, Codex-review fixes, not committed): pinned clang-format 23.1.5 pass; Room 11 order (crate tracking, then glass, then bells) so a pane the crate breaks does not block its own bell sweep; surface-lost recreates the VkSurfaceKHR (fatal error on other caps failures); parseSave rejects contradictory mission records and seq >= 2^31; failed save closes the stream before removing the temp; Options VSync follows the FORGE_VSYNC session value (never saved); test_all isolates all dev slots. test_all now 82/82.

### 2026-12-23 owner/graphics-upgrade - STATUS
- ADR-038 added (graphics upgrade; R1 written: GPU pass timers, graphics tiers, anisotropy, FORGE_GFX/GPU/SIZE, pipeline cache, tools/dev/gate.sh). Touches engine renderer + Window and sandbox/src/main.cpp. Not committed.
- ADR-038 R2: per-draw data in storage buffers, one 1024-texture array, instanced runs, shared GLSL in `engine/shaders/common/` (compile with `glslc -O -I engine/shaders`). Touches engine renderer, engine/CMakeLists.txt and two label lines in main.cpp. Gate as run (debug): 82/82, 126/126, 114/114, 16/16, vuid 0 on the RTX 3050; test_all and test_mesh also on the AMD iGPU, vuid 0. Views match R1 (mean at most 0.12 of 255). Crate texture hot reload checked.
- ADR-038 R3: PBR materials. New: `Renderer::addMaterial`, box projection, tangents, glTF maps, `sandbox/src/MaterialLibrary.*` reading `assets/materials/materials.ini`, `.state` parts, spawn option `draw_distance`, JPG textures, half-size material maps on integrated GPUs or the Low tier. Touches engine renderer and assets, ScriptEngine (one option), main.cpp (surfaces by name, asset scan, draw list). Engine only: the texture sets, models and materials.ini land separately.
  Gate as run (debug): 82/82, 126/126, 114/114, 16/16, vuid 0, on the RTX 3050 without and with the first material set, and on the AMD iGPU with it.
- ADR-038, alpha cutout and triplanar. For the level and art lanes: glTF MASK + doubleSided materials now work as exported; materials.ini gains `alpha_cutoff`, `double_sided`, `back_normals` and `mapping = triplanar` (see `sandbox/src/MaterialLibrary.hpp`). A `[model:NAME]` section still replaces the file's maps, so give foliage none, or name its PNG as `base`. A release build of this commit is in `build/_stable/forge_sandbox_alpha.exe`. `tools/dev/gui.py` honours `FORGE_TITLE`; `shot_gfx.sh` uses its own title and takes `FORGE_SHOT_LUA` / `FORGE_SHOT_ASSETS`. Touches engine renderer and assets, MaterialLibrary; no main.cpp.
  Gate as run (debug): 82/82, 126/126, 114/114, 16/16, vuid 0 on the RTX 3050. A test scene (trees, a skinned cutout, projected gratings, double-sided cards, the new cliffs) also ran clean under synchronization validation, and on the AMD iGPU.
- ADR-038 R5: depth prepass, ambient occlusion (first compute shaders), mirrored ambient light for metals. For the level lane: shaded corners get darker and metals now mirror the ambient sky and ground colours, so retune `set_ambient` after this commit, not before. `ao=0` in settings.ini or `FORGE_AO=0` switches it off, `FORGE_AO=only` shows it alone. F3 and the `perf:` line gain `pre` and `ao`. Synchronization validation needs a layer settings file with `khronos_validation.validate_sync = true`, plus `syncval_shader_accesses_heuristic = true` for what shaders read and write. Touches engine renderer, engine/CMakeLists.txt, main.cpp (settings, overlay, one glove flag).
  Gate as run (debug): 82/82, 126/126, 114/114, 16/16, vuid 0 on the RTX 3050. Synchronization validation clean on every tier and with `ao=0`, and on the AMD iGPU (Low); it did not notice when one compute-to-compute barrier was removed on purpose, so those were checked by reading. Resize, F11, minimise/restore clean.

- ADR-038 R4: textures are BC7/BC5, encoded at load and cached in `cache/textures` (git-ignored; `FORGE_TEXCACHE`, `FORGE_BC=0`). For all lanes: load asset images with `renderer.addImageTexture(assets::openImage(path), path, kind)`; `ModelData` images are undecoded until `assets::decodeImage`. New dependency bc7enc (first configure downloads it).
  Gate as run (debug, RTX 3050): 82/82, 126/126, 114/114, 16/16, vuid 0; `mesh` 16/16 on the AMD iGPU. First run of the four in parallel had 81/82 (the timed r11 crate check, under load); `all` alone then passed. AMD screenshots could not be captured (old build too). GCC and Apple clang not built locally.
- For the level lane: spawn option `shadow = false` and the materials.ini keys `macro` (0..1, start at 0.4 to 0.6 on terrain and cliffs) and `macro_tile` (metres, default 17) are in commit 105c4a9; a release build of it is `build/_stable/forge_sandbox_macro.exe`. Touches ScriptEngine, MaterialLibrary, mesh.frag, one line each in main.cpp's draw list and spawn.
  Gate as run (debug): 82/82, 126/126, 114/114, 16/16, vuid 0 on the RTX 3050. The ten views without the keys match the commit before (mean at most 0.38 of 255).
- ADR-038, content: realistic facility, Surface and Spillway (generated dressing, grass, canyon rock, panorama skies), new HUD and menu look (`sandbox/src/GameUi.*`, `assets/fonts`). Regenerate with `tools/gen_grass.py`, `tools/gen_spl_cliffs.py`, `tools/gen_signs.py`, `tools/blender/build_*.py`, `tools/pbr/*.py`; if a wall or floor moves in a level script, rerun the generator that reads it.
- ADR-038 R8: temporal anti-aliasing with upscaling (High, Medium at 80 %), FXAA at 67 % on Low, Options rows "Anti-aliasing" and "Render scale", `aa=` / `scale=` in settings.ini, `FORGE_AA` / `FORGE_SCALE`. Nothing to do in scripts or materials. New host code that builds `DrawItem`s for things that move must set `moved` and `previousModel`, or they smear (the draw list in main.cpp does it for every entity). F3 and the `perf:` line gain `aa`. Touches engine renderer, engine/CMakeLists.txt, Particles.hpp, main.cpp (settings, Options rows, draw list).
  Gate as run (debug): 82/82, 126/126, 114/114, 16/16, vuid 0 on the RTX 3050. Synchronization validation clean on every tier and on the AMD iGPU (Low and Medium), this time switched on by environment variables: the settings file named under R5 does not switch it on. Resize, minimise/restore and F11 clean. Looked at in motion: strafing past trees and a fence, turning, a carried crate, a crate flying across the view, SPARK in flight, sparks, beams, teleports every third frame.
- ADR-038 R12, first part: see-through surfaces. `opacity` (0..1) and `rim` (metres of a solid edge, boxes only) in materials.ini, glTF BLEND as exported; drawn after the opaque scene, farthest first, no shadow. For the level lane: the texture name `glass` is now the new `[glass]` section with `pbr_glass.png`, so every pane is see-through with a rim and needs no frame; no script was touched. Release build: `build/_stable/forge_sandbox_glass.exe`. F3 and the `perf:` line gain `gl`. Touches engine renderer and shaders, GltfLoader, MaterialLibrary, main.cpp (overlay lines), materials.ini (`[glass]` only).
  Gate as run (debug, RTX 3050): 82/82, 126/126, 114/114, 16/16, vuid 0. Synchronization validation clean on High, Medium, Low and on the AMD iGPU (Low). Looked at: panes in R7, R11, R14, R17 at rest, R7's while strafing, turning, with a crate moving behind it and shattering, and two BLEND cards with a pane between them. Not looked at: a skinned BLEND model (none exists).

- ADR-038, the valley: terrain from one volume (`tools/gen_terrain.py`; `gen_ground.py`, `gen_ramps.py`, `gen_tops.py` and the `srf_terr_tops*` models are gone), a truss bridge, colliders on every prop from knee height, three power feeds to the bench (`tools/gen_srf_lines.py`, `gen_srf_signs.py`), the arc yard's crust, and a dressed freight lift. Regenerate in this order: `gen_terrain.py` (3 minutes, needs scipy, scikit-image and Blender), `gen_grass.py`, `gen_srf_lines.py`. Tests unchanged.
