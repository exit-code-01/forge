# Free asset sources survey

Date of survey: 2026-11-17. "Verified" means I fetched the licence/pack page during this survey. Pack pages usually do not state glTF scene structure, so the "needs" column is an estimate until a file is opened in Blender.

## 1. How the source list was obtained

I could NOT read the Reddit post. Both `old.reddit.com` and `www.reddit.com/.json` were blocked by the fetch tool, and a web search for the title did not find the post. This survey is built from well-known free-asset sites. I fetched each site's own pack and licence pages. Nothing here comes from the Reddit post or its comments. A web search only surfaced generic roundups, such as the itch.io "giant list of free assets" thread, which I did not rely on.

## 2. Shortlist

| # | Source / URL | Offers | Licence (verified?) | Formats | Fit |
|---|---|---|---|---|---|
| 1 | Kenney, https://kenney.nl/assets/category:3D | Many coherent low-poly 3D kits (space, factory, cave, nature, characters) | CC0 (verified on pack pages; https://kenney.nl/support says all assets CC0, attribution optional). The support page does not explicitly address redistribution, but CC0 permits it. | Pack pages did not list formats. In my experience GLB/FBX/OBJ are bundled, unverified | Best fit: single shared colour-map atlas per kit, so mostly drop-in |
| 2 | Quaternius, https://quaternius.com/ | Large sci-fi, nature and animated-character packs | Pack pages say CC0. BUT https://quaternius.com/license.html ("Quaternius Asset License v1.0") says no resale or redistribution of the assets themselves, even free or bundled. See Section 6. | OBJ/FBX/glTF (Standard tier, free), Blend (Source tier) | Great, but do not commit raw files to a public repo until the contradiction is resolved |
| 3 | Poly Haven, https://polyhaven.com/license | HDRIs, PBR textures, models | CC0, redistribution explicitly allowed (verified). Bulk scraping prohibited by ToS. | HDRI, textures, glTF models | HDRIs need skybox support. Textures usable as PNG albedo |
| 4 | ambientCG, https://docs.ambientcg.com/license/ | PBR materials, HDRIs | CC0, can include raw files in a game, attribution not required (verified) | PNG/JPG texture sets | Good for 8-bit PNG albedo (use the Color map only) |
| 5 | Kenney audio, https://kenney.nl/assets/category:Audio | Sci-fi sounds, impact sounds, interface sounds | CC0 (Sci-fi Sounds verified) | Formats not stated on page (unverified) | Drop-in (if WAV/OGG; check, because the engine takes WAV/MP3/FLAC) |
| 6 | Kenney UI/fonts, https://kenney.nl/assets/category:2D | UI Pack Sci-Fi, fonts, input prompts | CC0 (verified) | PNG, TTF-style | Drop-in |
| 7 | Freesound, https://freesound.org/help/faq/ | Ambience and SFX, per-sound licences | CC0, CC-BY or CC-BY-NC per sound (verified). Filter to CC0/CC-BY only. | WAV/FLAC/MP3 | Good for ambience. Needs a per-sound ledger entry |
| 8 | Incompetech (Kevin MacLeod), https://incompetech.com/music/royalty-free/faq.html | Music | CC-BY 4.0, credit required and easy to find, e.g. credits screen (verified) | MP3 | Drop-in. Attribution needed. Redistribution in repo: check each track page (unverified) |
| 9 | Mixamo, https://www.mixamo.com/ | Humanoid characters and animations | Custom Adobe terms. The page would not load, so unverified. | FBX only, Adobe account required | Needs Blender FBX to glTF conversion and an engine skinning feature. Redistribution of files in a repo is probably not allowed (unverified) |
| 10 | OpenGameArt, https://opengameart.org/ | Mixed 2D/3D/audio | Mixed per item (CC0, CC-BY, CC-BY-SA, GPL). My fetch of the FAQ returned 403, so unverified. | Varies | Use only after per-item licence check. Styles are inconsistent |

I excluded sites I did not fetch (Sketchfab, itch.io, Sonniss, CGTrader, etc.). They may be useful, but I did not verify them.

## 3. Specific recommended packs

All "verified" facts below come from the pack's own page. "Convert" notes are my estimate.

### 3a. Modular sci-fi / industrial interiors (existing facility)

| Pack | Licence | Format / style | Conversion |
|---|---|---|---|
| Kenney Modular Space Kit, https://kenney.nl/assets/modular-space-kit | CC0 | 40 files, low-poly, flat colour atlas, has variations and animation | Likely drop-in per piece. Animated doors need rigid-part animation |
| Kenney Factory Kit, https://kenney.nl/assets/factory-kit | CC0 | 140 files, conveyors, industrial/warehouse tags, colour variations | Likely drop-in per piece |
| Quaternius Modular Sci-Fi Megakit, https://quaternius.com/packs/modularscifimegakit.html | CC0 on page (see licence caveat) | 277 models, FBX/OBJ/glTF, textured. About 60-70% is in the free tier | Textures/materials unknown. May need merge + atlas bake |
| Quaternius Ultimate Modular Sci-Fi Pack, https://quaternius.com/packs/ultimatemodularscifi.html | CC0 on page (caveat) | 46 models, FBX/OBJ/Blend (no glTF listed). **Not textured** | Needs colour/texture work. Lower value |
| Quaternius Sci-Fi Essentials Kit, https://quaternius.com/packs/scifiessentialskit.html | CC0 on page (caveat) | 65 models, robots, guns, screens, crates. Textured, FBX/OBJ/glTF | Good props. Check texture count |

Style note: Kenney and Quaternius are different hands. Pick one as the base. Kenney is the safest for single-atlas import.

### 3b. Candidate new locations

1. **Overgrown surface exterior.** Kenney Nature Kit (https://kenney.nl/assets/nature-kit, CC0, 330 files, trees/rocks/foliage). Alternative: Quaternius Stylized Nature MegaKit (https://quaternius.com/packs/stylizednaturemegakit.html, CC0 on page, 116 textured models, Ghibli-like style). The Quaternius kit is stylistically softer than the industrial kits. Needs a skybox (see 3f).
2. **Cavern / flooded level.** Kenney Modular Cave Kit (https://kenney.nl/assets/modular-cave-kit, CC0, 40 files, with variations). Water needs an engine shader or plane. Textures from ambientCG for rock look are optional.
3. **Reactor / industrial exterior.** Kenney Factory Kit plus Kenney City Kit (Industrial) (https://kenney.nl/assets/city-kit-industrial). I saw the City Kit (Industrial) name in the listing but did not fetch its page, so its licence is unverified (likely CC0, unconfirmed).
4. **Orbital / space section.** Kenney Space Kit (https://kenney.nl/assets/space-kit, CC0, 150 files, planets/ships). Quaternius Ultimate Space Kit (https://quaternius.com/packs/ultimatespacekit.html, CC0 on page, 92 textured models including animated ones). Pair with Modular Space Kit corridors. Needs a space skybox.

### 3c. Characters and animation

| Option | Licence | Format / animation | Needs |
|---|---|---|---|
| Quaternius Animated Mech Pack, https://quaternius.com/packs/animatedmech.html | CC0 on page (caveat) | 4 mechs, FBX/OBJ/Blend/glTF, textured, skeletal animations | Skeletal animation. Could serve as a robot NPC |
| Quaternius Animated Robot Pack, https://quaternius.com/packs/animatedrobot.html | CC0 on page (caveat) | 1 cute robot, FBX/OBJ/Blend, **not textured** | Skinning and texture work. No glTF listed |
| Quaternius Universal Base Characters, https://quaternius.com/packs/universalbasecharacters.html | CC0 on page (caveat) | Humanoid rig, ~13k tris each, FBX/OBJ/glTF. No animations included | Skinning. Pair with the animation library |
| Quaternius Universal Animation Library, https://quaternius.com/packs/universalanimationlibrary.html | CC0 on page (caveat) | 120+ animations: jog, sprint, push, crawl, swim, sit, emotes. GLB/FBX/Blend. Retargetable | Skinning plus a retargeting/clip system. Best format for a future glTF skinning feature |
| Quaternius Universal Animation Library 2, https://quaternius.com/packs/universalanimationlibrary2.html | CC0 on page (caveat) | 130+ animations: combat combos, parkour, farming, zombie locomotion | Same as above |
| Kenney Mini Characters, https://kenney.nl/assets/mini-characters | CC0 | 40 files, listed as animated, formats not stated | Unverified details. Skinning probable |
| Mixamo, https://www.mixamo.com/ | Unverified (Adobe terms) | FBX only, retargetable auto-rig | Blender conversion plus skinning. Licence uncertain for committing files |

Idle/walk/run/jump/interact: the Universal Animation Library page names jog, sprint and push explicitly. I could not confirm idle, jump or interact clips from the page. Check the downloaded clip list.

For a first-person game with a visible robot only in shadows/reflections, the rigid multi-part robot route (no skinning) works today.

### 3d. Props, textures, skyboxes

- Props: Quaternius Sci-Fi Essentials Kit (above), Kenney Factory Kit (crates/conveyors), Kenney Modular Space Kit.
- Textures/materials: ambientCG, https://docs.ambientcg.com/license/ (CC0). Poly Haven, https://polyhaven.com/ (CC0).
- Skyboxes/HDRIs (needs engine feature): Poly Haven HDRIs, https://polyhaven.com/hdris (CC0; 12 categories; format/resolution not confirmed from the page).

### 3e. Audio and music

- SFX: Kenney Sci-fi Sounds https://kenney.nl/assets/sci-fi-sounds (CC0, 70 files); Impact Sounds https://kenney.nl/assets/impact-sounds; Interface Sounds https://kenney.nl/assets/interface-sounds (both listed, licences not individually fetched).
- Ambience: Freesound (CC0/CC-BY filter). No ambience pack found on Kenney.
- Music: Incompetech (CC-BY 4.0).

### 3f. UI

- Kenney UI Pack Sci-Fi, https://kenney.nl/assets/ui-pack-sci-fi (CC0, 130 files, buttons/panels/sliders).
- Kenney Fonts, https://kenney.nl/assets/kenney-fonts (CC0, 11 files, tagged pixel fonts).
- Kenney Input Prompts, https://kenney.nl/assets/input-prompts (seen in listing, licence not fetched).

## 4. Attribution ledger template

Keep as `docs/ASSET_LEDGER.md`. Fill in for every file committed, even CC0 ones.

| Asset (file/pack) | Author | Source URL | Licence (+ link) | Date fetched | Modified? | Redistribution OK in repo? |
|---|---|---|---|---|---|---|
| assets/models/knight.glb (KayKit Character Pack: Adventurers 1.0, `Characters/gltf/Knight.glb`; 3.6 MB, 1 embedded 1024x1024 atlas, 41-joint rig, 76 clips) | Kay Lousberg (KayKit) | https://github.com/KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0 (the author's GitHub account, linked from https://kaylousberg.itch.io/kaykit-adventurers) | CC0 1.0 Universal: the repo's LICENSE.txt ("License: (Creative Commons Zero, CC0)", created/distributed by Kay Lousberg), and the itch page lists "Creative Commons Zero v1.0 Universal". Attribution optional | 2026-11-17 | Renamed Knight.glb to knight.glb; bytes unmodified. Accessory variants are hidden at import (assets/models/import.ini), not edited out | Yes (CC0) |
| assets/models/srf_grass_tuft, srf_ground_grass, srf_cliff_* (8 GLB; Kenney Nature Kit 2.1; the pack's trees, bushes, rocks, stumps, log and sign were replaced on 2026-12-23, rows below) | Kenney (kenney.nl) | https://kenney.nl/assets/nature-kit | CC0 1.0, https://creativecommons.org/publicdomain/zero/1.0/ (shown on the pack page and in the archive License.txt) | 2026-11-17 | Yes: pivot moved, flat colours remapped, images embedded (tools/srf_build.py); source files untouched | Yes (CC0) |
| assets/models/srf_terr_ground, srf_terr_ramps, srf_terr_ravine, srf_terr_outcrops, srf_terr_cliffs, srf_terr_cliffs_e, srf_terr_cliffs_s, srf_terr_cliffs_w, srf_stream (9 GLB; the Surface's whole terrain as one rock surface, about 177,000 triangles, and the stream in the ravine) | Generated in this repo by `tools/gen_terrain.py` (procedural, numpy, scipy, scikit-image and Blender's reducer, no external input) | none (not downloaded) | Project's own work | 2026-12-23 | n/a | Yes |
| assets/models/wren_bot.glb (the Surface quest-giver: original robot, about 48,000 triangles, 17 joints, clips Idle / Interact / Cheer; its surfaces come from the engine's material library) | Generated in this repo by `tools/gen_wren.py` (Blender primitives built and animated by script; no external geometry, textures or motion data) | none (not downloaded). A third-party character library was looked at for the general jointed-mannequin idea only; nothing was downloaded or traced | Project's own work, same provenance rule as `tools/gen_terrain.py`; no third-party content | 2026-11-17 (generated) | n/a: regenerate with `blender -b --factory-startup -P tools/gen_wren.py` | Yes |
| assets/models/spl_dam.glb, spl_dam_works.glb, spl_hall.glb, spl_hall_panes.glb (the arch dam with gates, hoists and catwalks; the turbine hall's front) | Generated in this repo by `tools/blender/build_dam.py` (project-authored, no external input) | n/a | CC0 | 2026-12-23 | n/a | Yes |
| assets/sounds/water_loop.wav (4 s seamless running-water loop), assets/sounds/splash.wav, assets/sounds/turbine_start.wav | Generated in this repo by `tools/gen_spillway_sounds.py` (filtered noise and sine stacks, stdlib Python, no samples used) | none (not downloaded) | Project's own work, same terms as the repo | 2026-11-17 (generated) | n/a (original) | Yes |
| assets/textures/pbr/pbr_wall_concrete_*, pbr_floor_concrete_* (2048), pbr_corrugated_* (1024): base colour, normal (GL) and packed AO/roughness/metallic JPGs | Poly Haven contributors | https://polyhaven.com/a/concrete_wall_007, https://polyhaven.com/a/concrete_floor_worn_001, https://polyhaven.com/a/factory_wall | CC0 1.0, https://polyhaven.com/license | 2026-12-23 | Yes: resized, maps packed, concrete desaturated, corrugated sheet made neutral grey (`tools/pbr/fetch_pack.py`) | Yes |
| assets/textures/pbr/pbr_wood_floor_*, pbr_wood_moss_*, pbr_wood_path_* (1024): base colour, normal (GL) and packed AO/roughness/metallic JPGs | Poly Haven contributors | https://polyhaven.com/a/forrest_ground_01, https://polyhaven.com/a/leaves_forest_ground, https://polyhaven.com/a/brown_mud_leaves_01 | CC0 1.0 | https://polyhaven.com/license | 2026-12-24 | Yes: resized, maps packed (`tools/pbr/fetch_pack.py`) | Yes |
| assets/textures/pbr/pbr_wall_plaster_*, pbr_metal_*, pbr_diamond_plate_*, pbr_painted_metal_*, pbr_rubber_* (1024) | ambientCG (Lennart Demes) | https://ambientcg.com/a/Concrete034, .../Metal032, .../DiamondPlate008C, .../PaintedMetal004, .../Rubber004 | CC0 1.0, https://docs.ambientcg.com/license/ | 2026-12-23 | Yes: maps packed; painted metal made neutral grey so a material can tint it (`tools/pbr/fetch_pack.py`) | Yes |
| assets/textures/pbr/pbr_hazard_* (1024) | Stripes generated in this repo by `tools/pbr/fetch_pack.py`; the wear comes from ambientCG PaintedMetal004 | https://ambientcg.com/a/PaintedMetal004 | CC0 1.0 | 2026-12-23 | Yes | Yes |
| assets/models/kit_*.glb, door, crate, plate, glove (the facility kit: wall panels, ceiling, skylight, door frame, floor pieces, blast door, cargo crate, pressure plate, gauntlet, platform, pedestal, rail, floor marker, control cabinet, pipe riser) | Generated in this repo by `tools/blender/build_kit.py` (Blender, no external input) | n/a | CC0 | 2026-12-23 | n/a | Yes |
| assets/models/emitter, receiver, bell, socket, prism, battery, core, drone_body, drone_eye, tesla, lamp, console, srf_tent, srf_junction, spl_winch_base, spl_winch_drum, spl_winch_frame (GLB; replace the earlier .obj files of the same names) | Generated in this repo by `tools/blender/build_fixtures.py` (Blender, no external input) | n/a | CC0 | 2026-12-23 | n/a | Yes |
| assets/models/srf_rock_large_a, srf_rock_large_c, srf_rock_tall_b, srf_stone_large_b, srf_stone_tall_a, srf_stone_small_c (GLB, textures embedded) | Poly Haven contributors | https://polyhaven.com/a/rock_09, https://polyhaven.com/a/rock_07, https://polyhaven.com/a/namaqualand_boulder_04, https://polyhaven.com/a/boulder_01, https://polyhaven.com/a/rock_moss_set_01 | CC0 1.0, https://polyhaven.com/license | 2026-12-23 | Yes: reduced to about 2,400 triangles, resized, base colour graded, maps at 1024 (`tools/blender/build_outdoor.py`) | Yes |
| assets/models/srf_barrel, srf_barrels, srf_crate, srf_crate_large, srf_stump_old, srf_stump_tall, srf_log_large (GLB, textures embedded) | Poly Haven contributors | https://polyhaven.com/a/barrel_03, https://polyhaven.com/a/Barrel_01, https://polyhaven.com/a/wooden_crate_02, https://polyhaven.com/a/old_military_crate, https://polyhaven.com/a/tree_stump_01, https://polyhaven.com/a/dead_tree_trunk | CC0 1.0, https://polyhaven.com/license | 2026-12-23 | Yes: reduced, resized, arranged, maps at 512 (`tools/blender/build_outdoor.py`) | Yes |
| assets/models/srf_plant_flat, srf_bush_a, srf_bush_detailed, srf_bush_large, srf_grass_leafs (GLB, textures embedded, alpha cutout) | Poly Haven contributors | https://polyhaven.com/a/fern_02, https://polyhaven.com/a/shrub_03, https://polyhaven.com/a/weed_plant_02 | CC0 1.0, https://polyhaven.com/license | 2026-12-23 | Yes: rebuilt as low-polygon leaf strips, alpha packed, maps at 512 (`tools/blender/build_outdoor.py`) | Yes |
| assets/models/srf_tree_pine_a, srf_tree_pine_b, srf_tree_tall, srf_tree_oak (GLB, leaf atlas embedded, alpha cutout) | Leaves: Poly Haven contributors; trunks, branches and layout generated in this repo | https://polyhaven.com/a/fir_sapling, https://polyhaven.com/a/shrub_03 | CC0 1.0, https://polyhaven.com/license | 2026-12-23 | Yes: leaves baked into an atlas, trees built by `tools/blender/build_outdoor.py` | Yes |
| assets/models/srf_tree_dead, srf_generator, srf_relay_unit, srf_container, srf_shed, srf_module, srf_mast, srf_tower, srf_dish, srf_sign, srf_fence, srf_fence_fortified, spl_turbine, spl_pier, spl_lamp_post, spl_railing, spl_buttress, spl_drains, spl_gantry, spl_dock, spl_striker, spl_tunnel, spl_portal, spl_railcar (GLB) | Generated in this repo by `tools/blender/build_outdoor.py` (Blender, no external input) | n/a | CC0 | 2026-12-23 | n/a | Yes |
| assets/models/srf_bridge_a, srf_bridge_b, srf_bridge_west, srf_bridge_east (the ravine's telescoping bridge and its two seats), srf_lamp_lens, srf_roots_a, srf_roots_b, srf_pole, srf_feeder, srf_bench_frame (the power feeds), srf_shaft, srf_sheave, srf_counterweight, srf_yard_door (the freight lift) (GLB) | Generated in this repo by `tools/blender/build_outdoor.py` (Blender primitives, the project's material library, no external input) | n/a | CC0 | 2026-12-23 | n/a | Yes |
| assets/models/spl_valley_cut, spl_tgate, spl_shutter, spl_shutter_frame (GLB: the rail cut to the tunnel, its gate, the tunnel's shutters) | Generated in this repo by `tools/blender/build_outdoor.py` (Blender primitives, the project's material library, no external input) | n/a | CC0 | 2026-12-23 | n/a | Yes |
| assets/models/srf_lines.glb (feed wires and signal cables) | Generated in this repo by `tools/gen_srf_lines.py` (procedural, no external input) | n/a | CC0 | 2026-12-23 | n/a | Yes |
| assets/models/srf_sign_map, srf_sign_feed_1..3, srf_sign_plate_1..3, srf_sign_bench (GLB), assets/textures/pbr/pbr_srf_signs.png | Generated in this repo by `tools/gen_srf_signs.py`; lettering in Aileron (Sora Sagano), the CC0 font bundled with Pillow | https://dotcolon.net/fonts/aileron | CC0 1.0 | 2026-12-23 | Yes | Yes |
| assets/sounds/valley_loop.wav, birds.wav, lift_groan.wav, door_roll.wav | Generated in this repo by `tools/gen_srf_sounds.py` (filtered noise and sine sweeps, no samples used) | n/a | CC0 | 2026-12-23 | n/a | Yes |
| assets/sounds/rustle_1.wav .. rustle_3.wav | Generated in this repo by `tools/gen_rustle.py` (filtered noise, no samples used) | n/a | CC0 | 2026-12-24 | n/a | Yes |
| assets/models/spl_terr_*.glb (the Spillway's canyon and the shores of its reservoir), assets/scripts/spillway_green.lua | Generated in this repo by `tools/gen_dam_rock.py` (procedural, no external input) | n/a | CC0 | 2026-12-23 | n/a | Yes |
| assets/models/spl_stains.glb, assets/textures/pbr/pbr_spl_stains.png (what water leaves on the dam's concrete) | Generated in this repo by `tools/gen_dam_water.py` (procedural, no external input) | n/a | CC0 | 2026-12-23 | n/a | Yes |
| assets/models/spl_fall.glb, spl_breach_fall.glb, spl_breach_slick.glb, spl_foam_*.glb, assets/textures/pbr/pbr_spl_froth.png (falls, foam along the shores, wakes, the turbine's wash) | Generated in this repo by `tools/gen_dam_water.py` (procedural, no external input) | n/a | CC0 | 2026-12-23 | n/a | Yes |
| assets/models/spl_gauge_board.glb, spl_needle.glb, spl_pendant.glb, spl_pendant_bulb.glb (inside the turbine hall) | Generated in this repo by `tools/blender/build_dam.py` (project-authored, no external input) | n/a | CC0 | 2026-12-23 | n/a | Yes |
| assets/models/spl_camp.glb, spl_camp_small.glb, spl_boat.glb, spl_signal.glb, spl_trunk.glb, spl_lines.glb, spl_hut_kit.glb, spl_tally.glb, spl_smear.glb (what the dam's crew left) | Generated in this repo by `tools/blender/build_dam_story.py` and `tools/gen_dam_props.py` (project-authored, no external input) | n/a | CC0 | 2026-12-23 | n/a | Yes |
| assets/textures/pbr/pbr_spl_planks_*.jpg, pbr_spl_blanket_*.jpg, pbr_spl_marks.png | Generated in this repo by `tools/gen_dam_props.py` (procedural, no external input) | n/a | CC0 | 2026-12-23 | n/a | Yes |
| assets/models/kit_crust_pit, srf_crust_yard (GLB), assets/textures/pbr/pbr_molten.jpg, pbr_crust_flank.jpg (molten floors) | Generated in this repo by `tools/gen_crust.py` (procedural, no external input) | n/a | CC0 | 2026-12-23 | n/a | Yes |
| assets/models/srf_grass_patch_a/b/c, srf_grass_dry_a/b, srf_grass_rim_a/b, srf_terr_fringe (GLB), assets/textures/pbr/pbr_grass_blade.png | Generated in this repo by `tools/gen_grass.py` (procedural, no external input) | n/a | CC0 | 2026-12-23 | n/a | Yes |
| assets/models/srf_terr_fringe_soil (GLB), assets/textures/pbr/pbr_soil_fringe.png (torn earth edge over rock) | Shapes generated in this repo by `tools/gen_grass.py`; the soil in the texture is Poly Haven brown_mud_dry | https://polyhaven.com/a/brown_mud_dry | CC0 1.0, https://polyhaven.com/license | 2026-12-23 | Yes | Yes |
| assets/textures/pbr/pbr_glass.png (dust, wipes and scratches on a pane) | Generated in this repo by `tools/pbr/make_glass.py` (procedural, no external input) | n/a | CC0 | 2026-12-23 | n/a | Yes |
| assets/voice/*.mp3 (KEEPER, WREN) | Recorded by `tools/voice/record.py` from our own text with the open speech model [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) v1.0 (weights Apache-2.0, commercial use allowed), then coloured by our own filters. Synthetic speech: stores that ask for it need a disclosure. The model is not in this repo. | our own work |
| assets/models/kit_pod, kit_pod_glass, kit_pod_glass_broken, kit_pod_mist, kit_pod_ring, kit_pod_n1..n7 (GLB: the glass tubes of the first room) | Modelled in this repo by `tools/blender/build_outdoor.py` | our own work (CC0) |
| assets/models/fog_puff, fog_bank (GLB), assets/textures/pbr/pbr_fog_puff.png | Generated in this repo by `tools/gen_fog.py` | our own work (CC0) |
| assets/models/srf_far_near, srf_far_mid, srf_far_dam, srf_trunk (GLB: mountains, far dam and trunk cable round the valley) | Generated in this repo by `tools/gen_far.py`; surfaces from the material library | our own work (CC0) |
| assets/models/title_A..title_S, title_cable (GLB: the letters of SAFEKEEPING and their cable) | Modelled in this repo by `tools/blender/build_title.py` and `tools/gen_far.py`; the flat version is drawn in `sandbox/src/GameUi.cpp`. No font | our own work (CC0) |
| assets/models/title_cable_below (GLB: the title's cable as its water mirrors it), assets/textures/pbr/pbr_title_glow.png (the word as light) | Generated in this repo by `tools/gen_far.py` and `tools/gen_title_glow.py` | our own work (CC0) |
| assets/models/glove_wakes (GLB: the glove with its three fingers on joints, clip try) | Made from glove.glb by `tools/blender/build_waking_hand.py` | our own work (CC0) |
| assets/sounds/lamp_out, tear, drop, surge, sizzle, boot_in, tick, feed, search, focus, glass_stick, servo (WAV: the opening) | Generated in this repo by `tools/gen_opening_sounds.py` (filtered noise, sines and an echo made of noise; no samples used) | our own work (CC0) |
| assets/voice/levels.lua (how loud two of the spoken lines are, 30 values a second) | Measured by `tools/voice/levels.py` from our own recordings | our own work (CC0) |
| assets/models/cable_sheath, cable_fibres, cable_rings, cable_inlay, cable_end (GLB: the data cable of the ride to the next body) | Modelled in this repo by `tools/blender/build_cable.py` | our own work (CC0) |
| assets/models/kit_shaft_cell, kit_shaft_walk, kit_shaft_eye, spark_mark (GLB) | Modelled in this repo by `tools/blender/build_outdoor.py` | our own work (CC0) |
| assets/models/spl_tube_shed.glb (the boarded-up tubes at the dam) | Modelled in this repo by `tools/blender/build_dam_story.py` | our own work (CC0) |
| assets/models/spl_lookout.glb, spl_skiff.glb, spl_handcart.glb, spl_lineman.glb, spl_shelter.glb, spl_rod.glb, spl_cache.glb, spl_trolley.glb, spl_chest.glb, spl_fence_a.glb, spl_fence_b.glb (small places off the path at the dam and in the valley) | Modelled in this repo by `tools/blender/build_dam_places.py` | our own work (CC0) |
| assets/models/kit_unit.glb (the spare body in the tubes) | The first version of the robot from `tools/gen_wren.py`, restored as `tools/gen_unit.py` | our own work (CC0) |
| assets/models/unit_dies.glb (the same body dying: cut into shards, clips Hit / HitFlat / Shatter / Melt / Short / Scorch) | Generated in this repo by `tools/blender/build_deaths.py` from `tools/gen_unit.py` | our own work (CC0) |
| assets/models/smoke_puff.glb, assets/textures/pbr/pbr_smoke_puff.png | Simulated and rendered in Blender by `tools/blender/sim_smoke.py`, packed by `tools/pack_smoke.py` | our own work (CC0) |
| assets/models/bram_bot (GLB: Bram, the ferryman; original machine, about 37,000 triangles, 25 joints, clips Idle / Talk / Look / Pull / Wave) | Modelled, rigged and animated in this repo by `tools/gen_bram.py`; surfaces from the material library | our own work (CC0) |
| assets/models/end_station, end_wheel, end_weight, end_lever, end_lamp, end_cabin, end_cabin_glass, end_door, end_door_glass, end_pylon, end_cable (GLB: the cable station at the end of the dam, its cabin and line) | Modelled in this repo by `tools/blender/build_station.py`; surfaces from the material library | our own work (CC0) |
| assets/models/end_wood_a..d, end_forest_far, end_spark (GLB: the forest under the cable line, its hills, far lights) | Generated in this repo by `tools/gen_forest_far.py`; surfaces from the material library | our own work (CC0) |
| assets/textures/pbr/pbr_grass_fringe.png (torn turf edge) | Shape generated in this repo by `tools/gen_grass.py`; the turf in it is ambientCG Grass004 | https://ambientcg.com/a/Grass004 | CC0 1.0, https://docs.ambientcg.com/license/ | 2026-12-23 | Yes | Yes |
| assets/textures/pbr/pbr_grass_*, pbr_panel_metal_* (2048) | Poly Haven contributors | https://polyhaven.com/a/leafy_grass, https://polyhaven.com/a/blue_metal_plate | CC0 1.0, https://polyhaven.com/license | 2026-12-23 | Yes: resized, maps packed, panel metal made neutral grey (`tools/pbr/fetch_pack.py`) | Yes |
| assets/textures/pbr/pbr_soil_* (1024) | Poly Haven contributors | https://polyhaven.com/a/brown_mud_dry | CC0 1.0, https://polyhaven.com/license | 2026-12-23 | Yes: resized, maps packed (`tools/pbr/fetch_pack.py`) | Yes |
| assets/textures/pbr/pbr_rock_*, pbr_grass_short_*, pbr_gravel_*, pbr_dam_concrete_*, pbr_bark_* (1024) | ambientCG (Lennart Demes) | https://ambientcg.com/a/Rock058, .../Grass004, .../Gravel022, .../Concrete042A, .../Bark012 | CC0 1.0, https://docs.ambientcg.com/license/ | 2026-12-23 | Yes: maps packed; rock mostly desaturated (`tools/pbr/fetch_pack.py`) | Yes |
| assets/textures/sky_day.jpg, sky_dusk.jpg (4096x2048 sky panoramas) | Poly Haven contributors | https://polyhaven.com/a/kloofendal_48d_partly_cloudy_puresky, https://polyhaven.com/a/belfast_sunset_puresky | CC0 1.0, https://polyhaven.com/license | 2026-12-23 | Yes: exposure set, highlights compressed to 8 bits, lower half replaced by a flat colour (`tools/pbr/pack_sky.py`) | Yes |
| assets/fonts/aileron_light.ttf, aileron_regular.ttf, aileron_semibold.ttf (HUD and menu text, Latin subset) | Sora Sagano (dot colon) | https://dotcolon.net/fonts/aileron, files from https://www.npmjs.com/package/@fontsource/aileron 5.3.1 | CC0 1.0, copy in assets/fonts/LICENSE-aileron.txt | 2026-12-23 | Renamed only | Yes (CC0) |
| assets/models/kit_sign_01..17 (GLB: kit_sign_*), assets/textures/pbr/pbr_stencils.png (room numbers) | Generated in this repo by `tools/gen_signs.py`; lettering in Aileron (Sora Sagano), the CC0 font bundled with Pillow | https://dotcolon.net/fonts/aileron | CC0 1.0 (https://www.fontsquirrel.com/license/aileron; Pillow's ImageFont.load_default names the font and its source) | 2026-12-23 | Yes: cut and worn as a paint stencil | Yes |
| assets/textures/pbr/pbr_water_normal.jpg, pbr_foam.png, pbr_crust_* (cracked glowing floor) | Generated in this repo by `tools/pbr/fetch_pack.py` (sums of waves, no external input) | n/a | CC0 | 2026-12-23 | n/a | Yes |
| assets/maps/vault.map, valley.map, dam.map, lands.map (line sheets for the in-game map) | Generated in this repo by `tools/gen_maps.py` from the terrain models and the scripts | our own work (CC0) |
| assets/models/itm_scrap, itm_wire, itm_glass, itm_plan, itm_heart_legs, itm_heart_legs_glow, itm_case, itm_case_lid, itm_pack, itm_pack_lamp, tube_lock, tube_lock_eye (GLB: things to pick up, the transport case, the lock on a glass tube) | Modelled in this repo by `tools/blender/build_items.py`; surfaces from the material library | our own work (CC0) |
| assets/models/unit_strider, strider_legs (GLB: the spare body with its second pair of legs, and the legs alone) | Modelled and rigged in this repo by `tools/gen_unit.py --strider` | our own work (CC0) |
| assets/models/unit_body, unit_body_strider (GLB: the third-person body with its clips) | Modelled, rigged and animated in this repo by `tools/blender/build_body.py` (body from `tools/gen_unit.py` and `glove.glb`; all motion written by script) | our own work (CC0) |
| assets/models/unit_body_drum (GLB: the third-person body on its third pair of legs, about 44,000 triangles) | Legs modelled by `tools/gen_unit.py` (`drum_leg`), rigged and animated by `tools/blender/build_body.py` | our own work (CC0) |
| assets/models/unit_drum (GLB: the standing body with the drum legs; clips Idle / Interact / Cheer) | Modelled and rigged in this repo by `tools/gen_unit.py --drum` | our own work (CC0) |
| assets/models/till_bot (GLB: TILL, a feller without its saw; about 23,000 triangles, clips Idle / Talk / Dig / Look) | Modelled, rigged and animated in this repo by `tools/blender/build_till.py` (body from `foe_feller.py`) | our own work (CC0) |
| assets/models/wood_ring (GLB: the painted steel ring the hook takes, 768 triangles) | Modelled in this repo by `tools/blender/build_ring.py` | our own work (CC0) |
| assets/models/foe_*.glb (KEEPER's foresters: rigged machines with clips, and their loose pieces); assets/scripts/foe_parts.lua | Modelled, rigged and animated by script in this repo (`tools/blender/build_foes.py` and `foe_*.py`) | our own work (CC0) |
| assets/models/boss_harvester.glb (the machine in the Hollow Wood's yard: rigged, 11 clips), assets/models/boss_pin.glb | Modelled, rigged and animated by script in this repo (`tools/blender/build_harvester.py`, `harvester_clips.py`) | our own work (CC0) |
| assets/models/wood_cradle.glb, wood_trunk_thrown.glb, wood_yard_ring.glb | Modelled by script in this repo (`tools/blender/harvester_props.py`) | our own work (CC0) |
| assets/models/wood_* (GLB: firs, beech, dead tree, sapling, fern, bramble, grass, litter, rocks, stump, log, root plate; levels `_l1`, `_far`), assets/textures/pbr/pbr_wood_leaves, _far, _bark_*, _props_* | Generated in this repo by `tools/blender/build_wood.py` (modelled and rendered by script); bark graded from pbr_bark and rocks from pbr_rock (ambientCG, CC0) | our own work (CC0) |
| assets/models/wood_hall*, wood furniture, wood_lamp*, wood_fuse, wood_gate*, wood_mill, wood_deck, wood_flume, wood_glasshouse*, wood_potting, wood_soil, wood_mast, wood_boot, wood_lookout, wood_basket, wood_ballast, wood_fallen (GLB: the places of the Hollow Wood), assets/textures/pbr/pbr_wp_brick.jpg | Generated in this repo by `tools/blender/build_wood_places.py` (modelled by script; lettering in Blender's built-in font; surfaces from the material library) | our own work (CC0) |
| assets/models/spark.glb (SPARK: body, eye, lids, fins, hooks) | Generated in this repo by `tools/blender/build_spark.py` (project-authored, no outside assets) | n/a | CC0 | 2026-12-24 | n/a | Yes |
| assets/sounds/spark_*.wav (ten sounds: SPARK's voice) | Generated in this repo by `tools/gen_spark.py` (synthesised, no samples used) | n/a | CC0 | 2026-12-24 | n/a | Yes |
| assets/models/bay_*.glb (lever, cut line, repair frame, locker, rack of limbs, hanging cable) | Generated in this repo by `tools/blender/build_bay.py` (project-authored, no outside assets) | n/a | CC0 | 2026-12-24 | n/a | Yes |
| assets/models/unit_p_*.glb (nineteen loose parts of a dead body) | Generated in this repo by `tools/blender/build_deaths.py --parts` (project-authored, no outside assets) | n/a | CC0 | 2026-12-24 | n/a | Yes |

Licences to avoid:
- CC-BY-NC, CC-BY-ND, "free for personal use", and "non-commercial only". These block later release or sale.
- CC-BY-SA and GPL for art: share-alike can propagate to your game assets.
- AI-generated packs with unclear training/rights.
- Ripped game assets and fan assets.
- Mixamo or Adobe files, unless you confirm the terms allow committing them to a public repo.
- Freesound CC-BY-NC sounds.
- CC-BY is fine, but needs a visible credits screen entry.

## 5. Engine work, ranked by assets unlocked

1. **Multi-mesh + per-mesh material import (embedded or multiple textures).** Unlocks most Quaternius multi-material kits without Blender baking. *Landed (ADR-030): base colour only.*
2. **Skeletal animation from glTF (skinning, clip playback).** Unlocks Universal Animation Library, Universal Base Characters, Animated Mech/Robot, Kenney Mini Characters, and a visible player model. *Landed (ADR-030).*
3. **Skybox / HDRI environment.** Unlocks surface and space locations. Poly Haven HDRIs. *Landed (ADR-030) for 8-bit equirect PNGs and a procedural sky; .hdr still open.*
4. **Normal/roughness maps and vertex colours.** Unlocks ambientCG/Poly Haven PBR sets and untextured colour-only kits.
5. **Rigid node-hierarchy animation (doors, fans).** Cheap, uses animated Kenney pieces. *Covered by ADR-030's rigid parts (any animated glTF), but not yet tried on a real pack file.*
6. **Water shader / transparency.** For a flooded level.

## 6. Open questions / not verified

- Reddit post: unread (blocked). Its 50 sites are unknown to me.
- **Quaternius licence contradiction.** Pack pages say CC0, but https://quaternius.com/license.html (v1.0) forbids redistributing the assets themselves, even free. If the repo is public, either contact the author or keep Quaternius files out of the repo (git-ignore plus a fetch script) until clarified.
- Kenney: licence confirmed CC0, but file formats and per-model material layout are not shown on the pack pages. Download one pack manually to confirm.
- OpenGameArt: FAQ blocked (403). Mixamo: terms page would not load.
- Poly Haven HDRI resolutions/formats unconfirmed. Kenney audio file formats unconfirmed (engine reads WAV/MP3/FLAC; OGG would need conversion).
- Which Quaternius files are in the free "Standard" tier vs paid "Pro" (about 60-70% free by the page). Exact prices were not readable.
- Not looked at: Sketchfab, itch.io, Sonniss GDC audio, Kay Lousberg, Synty, Unity/Unreal marketplaces. Their licences vary and would need checking.
- Idle/walk/run/jump/interact coverage of each animation set is not confirmed.
