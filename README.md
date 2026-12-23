# Forge

[![CI](https://github.com/exit-code-01/forge/actions/workflows/ci.yml/badge.svg?branch=graphics-upgrade)](https://github.com/exit-code-01/forge/actions/workflows/ci.yml)

**A 3D game engine written from the ground up in C++20 and Vulkan 1.3, and VAULT, the first-person
physics puzzle game that runs on it.**

![The Surface: a relay tower in a rocky valley, seen from the camp](docs/media/surface.jpg)

No Unity, no Unreal. The renderer, the entity system, the level scripts, the editor, the menus and most
of the models were made for this project. Physics, windowing and file parsing come from small,
well-known libraries ([list](#built-with)).

---

## VAULT, the game

You are UNIT-7, starting at the bottom of a sealed facility with a gravity glove. You can pick things up,
throw them hard, and ask for help from SPARK, a small drone that goes where you point, holds down switches
for you, and catches what you throw.

There is no combat. The trigger finger is for playing catch.

| | |
|---|---|
| ![Room 4, a storage room with two pressure plates](docs/media/facility.jpg) | ![Room 17, a red beam crosses the reactor room](docs/media/reactor.jpg) |
| **The facility.** A tutorial and seventeen rooms: crates, pressure plates, beams, glass, bells, belts, lifts, and finally all of them at once. | **The reactor.** The last room wants a beam on a receiver and a battery in a socket you cannot reach. |
| ![A robot by a tent under pine trees](docs/media/camp.jpg) | ![Water running past rock walls at the foot of a dam](docs/media/spillway.jpg) |
| **The Surface.** Above ground, Wren needs three power cells to get a relay tower talking again. | **The Spillway.** A dam at dusk: drain it, ride its current, and light up its turbine hall. |

**What you can expect**

- One rule per room, taught by doing. Later rooms combine what you know.
- Charged throws: hold to charge, release to launch. Glass breaks, bells ring if you hit them hard enough.
- A companion that is a tool, not an escort: send it, park it, let it carry a light, throw it a crate.
- Hidden data cores, a run timer, autosave at every checkpoint, and three save slots.

### Controls

| Key | Action |
|---|---|
| <kbd>W</kbd> <kbd>A</kbd> <kbd>S</kbd> <kbd>D</kbd>, mouse | Move, look |
| <kbd>Shift</kbd>, <kbd>Space</kbd> | Sprint, jump |
| Left mouse | Grab; while holding: hold to charge, release to throw |
| Right mouse | Set down |
| <kbd>F</kbd> | Send SPARK where you are looking, or have it catch your throw |
| <kbd>Q</kbd> | Park SPARK, or call it back |
| <kbd>E</kbd> | Use, talk |
| <kbd>R</kbd> | Respawn and reset the room |
| <kbd>Esc</kbd> | Pause, save, load, options |
| <kbd>F11</kbd> | Fullscreen |
| <kbd>F3</kbd> | Frame-time overlay |

---

## Forge, the engine

**Rendering**
- Vulkan 1.3 with dynamic rendering, instanced draws, a depth prepass, and one bindless-style texture array
- Physically based materials from a plain text library ([`materials.ini`](https://github.com/exit-code-01/forge/blob/graphics-upgrade/assets/materials/materials.ini)):
  normal, roughness, metal and occlusion maps, box and triplanar projection, cut-out foliage
- Texture tiling hidden procedurally: patches of each texture are shuffled and blended in the shader
- Cascaded sun shadows, ambient occlusion (GTAO), HDR with bloom and ACES tone mapping, panorama skies, fog
- Temporal anti-aliasing with motion vectors; on weaker chips, FXAA and a smaller, sharpened picture
- Textures compressed to BC7 and BC5 on first start and cached on disk
- Low, Medium and High settings, chosen automatically for the graphics chip

**Everything else**
- Sparse-set entity component system
- Rigid-body physics through Jolt, on a fixed 60 Hz step with interpolated rendering
- Lua scripting: rooms, puzzles, missions and dressing are scripts, reloaded while the game runs
- glTF and OBJ import, skeletal animation with cross-fades, GPU skinning
- Particles, audio mixing, save files, menus, and an in-game scene editor

### How it performs

Graphics-chip time per frame at 1920x1080, release build, measured on one laptop in four fixed spots:

| | Room 1 | Room 17 | Surface | Spillway |
|---|---|---|---|---|
| NVIDIA RTX 3050 Laptop, High | 5.5 ms | 5.4 ms | 5.7 ms | 5.4 ms |
| AMD integrated graphics, Low | 8.5 ms | 7.2 ms | 7.9 ms | 6.3 ms |

60 frames per second allows 16.7 ms, and both hold it. The game needs about 190 MB of texture memory on High and starts in
about five seconds, after a first start that compresses the textures.

---

## Build and run

There is no download yet, so you build it yourself. You need:

- a graphics card or chip with a **Vulkan 1.3** driver
- CMake, Ninja, Git, and a C++20 compiler (Visual Studio 2022 or newer Build Tools, GCC or Clang)

```sh
git clone https://github.com/exit-code-01/forge.git
cd forge
git checkout graphics-upgrade

cmake --preset release
cmake --build --preset release
./build/release/bin/forge_sandbox      # run it from the repository root
```

On Windows, run these in the "x64 Native Tools" prompt. The first configure downloads the libraries, and
the first start compresses the textures, so both take longer than later ones.

On Linux, install the window system headers first:

```sh
sudo apt install xorg-dev libwayland-dev libxkbcommon-dev wayland-protocols
```

| Platform | State |
|---|---|
| Windows | Developed and played here |
| Linux | Built and smoke-tested without a display on every push; not played |
| macOS | Compiled on every push when a build machine is free; it does not run yet |

The Vulkan SDK is optional. With it, debug builds check every Vulkan call, and you can edit shaders
(compiled shaders are in the repository).

`python tools/package.py` turns a release build into a zip you can send to someone (Windows).

---

## How it is put together

```
engine/       the engine, a static library; public headers in engine/include/forge
sandbox/      the program that hosts VAULT: camera, HUD, menus, editor
assets/       scripts (the game itself), models, textures, sounds, materials
tools/        generators for models, terrain, grass, textures and sounds; packaging
tools/dev/    build helper, automated play-throughs, screenshots, timing
docs/         decisions, known gaps, asset sources
```

**The level art is generated.** Blender and Python scripts in `tools/` build the wall panels, robots,
trees, terrain and grass. Lua reads the plain puzzle geometry of each room and fits panels, lamps and
signs to it, so the puzzles can change without anyone redecorating by hand. Scanned materials, rocks and
skies come from [Poly Haven](https://polyhaven.com) and [ambientCG](https://ambientcg.com).

**The game tests itself.** `tools/dev/gate.sh` plays through all three locations with scripts and checks
338 things on the way (doors, throws, catches, saves, mission steps), with Vulkan validation switched on. It has to pass before code is pushed.

**Design decisions are written down**, with what was rejected and why, in
[docs/DECISIONS.md](https://github.com/exit-code-01/forge/blob/graphics-upgrade/docs/DECISIONS.md).

---

## State of the project

VAULT can be played from the first room to the end of the Spillway.

**Everything described here lives on the
[`graphics-upgrade`](https://github.com/exit-code-01/forge/tree/graphics-upgrade) branch**, where the
original low-poly look is being replaced with a realistic one. `main` still holds an older version of the
code; the build steps above check out the right branch.

Known limits today:
- Glass is drawn solid instead of see-through.
- Only the sun casts shadows; lamps light a room without them.
- Metal and water reflect the sky's colours, not the room around them.
- New areas have been checked by scripts and screenshots more than by human players.

Next up: see-through glass, shadows from lamps, and reflections. The full list of gaps is in
[docs/ENGINE_GAPS.md](https://github.com/exit-code-01/forge/blob/graphics-upgrade/docs/ENGINE_GAPS.md).

## Taking part

Read [CLAUDE.md](https://github.com/exit-code-01/forge/blob/graphics-upgrade/CLAUDE.md) first: the rules there bind people and AI coding agents alike, and both work
on this repository. [docs/COLLAB.md](https://github.com/exit-code-01/forge/blob/graphics-upgrade/docs/COLLAB.md) covers setup on a new machine and the workflow.

## Built with

[Jolt Physics](https://github.com/jrouwe/JoltPhysics) ·
[Lua](https://www.lua.org) and [sol2](https://github.com/ThePhD/sol2) ·
[GLFW](https://www.glfw.org) · [GLM](https://github.com/g-truc/glm) ·
[volk](https://github.com/zeux/volk) · [Dear ImGui](https://github.com/ocornut/imgui) and
[ImGuizmo](https://github.com/CedricGuillemet/ImGuizmo) ·
[miniaudio](https://miniaud.io) · [cgltf](https://github.com/jkuhlmann/cgltf) and
[Assimp](https://github.com/assimp/assimp) · [stb](https://github.com/nothings/stb) ·
[bc7enc](https://github.com/richgel999/bc7enc_rdo)

## Licences

All art, sound and fonts are CC0 or made for this project; each file's origin is listed in
[docs/ASSET_SOURCES.md](https://github.com/exit-code-01/forge/blob/graphics-upgrade/docs/ASSET_SOURCES.md). The libraries keep their own licences, and
`tools/package.py` puts their notices into every build it packs.

No licence has been chosen for the project's own source code yet, so all rights are reserved for now.
