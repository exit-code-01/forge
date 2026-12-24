-- assets/scripts/surface_dress.lua — the Surface's dressing (ADR-031), from
-- docs/SURFACE_ASSETS.md (Kenney Nature/Space/Survival kits, CC0, srf_*).
-- Colliderless visuals over the box terrain; a box collider only where the
-- manifest suggests one AND the spot is walkable (trunks, boulders, crates,
-- machines, the ravine fence). Puzzle sightlines and paths are kept clear:
-- nothing stands between the lookout and the mesa, on the stairs, in the arc
-- yard or in the bell's throwing lane.
-- Included by surface.lua; its build calls SURFACE_DRESS(K) once.

local function lcg(seed) -- deterministic scatter
    local s = seed
    return function(a, b)
        s = (s * 1103515245 + 12345) % 2147483648
        return a + (b - a) * (s / 2147483648)
    end
end

function SURFACE_DRESS(K)
    local n = 0
    local missing = {}
    -- col = { hx, hy, hz, cy } in WORLD axes (centre y above the base), or
    -- "mesh" for a triangle collider from the model itself.
    -- A model that failed to import is SKIPPED (spawn would draw the cube
    -- fallback): the placeholder terrain stays and the gap is logged once.
    -- the ramps are 23-27 degrees: at the default 0.5 a dropped crate or cell
    -- slides to the bottom, where it used to rest on a step
    local GRIP = { srf_terr_ramps = 1.8 }
    -- rock, stone and terrain are matte (ADR-033 roughness): at the default
    -- 0.35 their sun-facing faces glared white
    local function rough(model)
        if model:find("rock") or model:find("stone") or model:find("cliff") or model:find("terr_") then
            return 0.9
        end
    end
    local function put(model, x, y, z, yaw, s, col, sy)
        if not forge.scene.has_model(model) then
            missing[model] = (missing[model] or 0) + 1
            return
        end
        n = n + 1
        if col == "mesh" then
            -- ADR-032: the rock's own triangles are the collider, turned with
            -- the visual. Named "Dress Col" so the E prompt's line of sight
            -- (missions.lua) treats it as world geometry.
            forge.scene.spawn("Dress Col " .. n, vec3(x, y, z), vec3(s, sy or s, s), vec3(0, 0, 0), "", false,
                              model, { collider = "mesh", yaw = yaw, friction = GRIP[model] or 0.5,
                                       roughness = rough(model) })
            return
        end
        local name = "Dress " .. n
        forge.scene.spawn(name, vec3(x, y, z), vec3(s, sy or s, s), vec3(0, 0, 0), "", false, model,
                          rough(model) and { roughness = rough(model) } or nil)
        if yaw ~= 0 then forge.scene.setRotation(name, vec3(0, yaw, 0)) end
        if col then
            n = n + 1
            -- (col.turn: the box is given in the model's own axes and turned with it)
            forge.scene.spawn("Dress Col " .. n, vec3(x, y + col[4], z), vec3(0.001, 0.001, 0.001),
                              vec3(col[1], col[2], col[3]), "metal", false, nil, col.turn and { yaw = yaw } or nil)
        end
    end

    -- ---- the valley itself (tools/gen_terrain.py): cliffs, floor, ravine, the raised blocks and their ramps.
    -- Authored in WORLD space around (400, 0, 0): spawn there, scale 1, no yaw. Mesh colliders (ADR-032);
    -- surface.lua keeps unseen boxes behind them.
    for _, m in ipairs({ "ground", "ramps", "ravine", "outcrops", "cliffs", "cliffs_e", "cliffs_s", "cliffs_w" }) do
        put("srf_terr_" .. m, 400, 0, 0, 0, 1, "mesh")
    end
    put("srf_stream", 400, 0, 0, 0, 1)
    if forge.include("assets/scripts/surface_rim.lua") then -- close before the rock, so that no ledge of it leads out of the valley
        for i, r in ipairs(SURFACE_RIM) do
            forge.scene.spawn("Dress Col srf rim " .. i, vec3(r[1], r[2], r[3]), vec3(0.001, 0.001, 0.001), vec3(r[4], r[5], r[6]), "metal", false, nil, { yaw = r[7] })
        end
    end
    -- the height of the ground at a point: the floor rises and falls between the routes
    local function ground(x, z, from)
        local _, d = forge.physics.raycast(vec3(x, from or 7.5, z), vec3(0, -1, 0), 30.0, true)
        return d and (from or 7.5) - d or 0
    end

    -- ---- trees (trunk colliders where you can walk up to them)
    -- (posts, not boxes the size of the crown: the boughs give way)
    local TRUNK = { 0.26, 3.0, 0.26, 3.0 }
    for _, t in ipairs({
        { "srf_tree_pine_b", 384, -40, 0, 1.0, true }, { "srf_tree_pine_a", 391, -41, 40, 1.1, true },
        { "srf_tree_pine_b", 399, -40.5, 80, 0.9, true }, { "srf_tree_pine_a", 406, -41, 10, 1.0, true },
        { "srf_tree_pine_a", 413, -39.5, 60, 1.2, true },
        { "srf_tree_pine_b", 358, -14, 0, 1.0, true }, { "srf_tree_pine_a", 361, 4, 30, 1.1, true },
        { "srf_tree_pine_b", 358, 22, 70, 1.2, true }, { "srf_tree_tall", 362, 36, 0, 1.0, true },
        { "srf_tree_oak", 386.5, 9.5, 20, 1.0, true }, { "srf_tree_oak", 383, 27, 110, 1.15, true },
        { "srf_tree_pine_a", 387, 38, 0, 1.0, true }, { "srf_tree_tall", 381, 34, 45, 0.95, true },
        { "srf_tree_pine_b", 411, 39, 15, 1.1, true }, { "srf_tree_oak", 418, 41, 200, 1.0, true },
        { "srf_tree_dead", 427, 2, 30, 1.0, true }, { "srf_tree_dead", 437, 1.5, 140, 0.9, true },
        { "srf_tree_tall", 395, -18, 0, 1.0, true },
    }) do
        put(t[1], t[2], ground(t[2], t[3]) - 0.05, t[3], t[4], t[5], t[6] and TRUNK or nil)
    end

    -- ---- rocks: mesh colliders (ADR-032), you bump into the rock you see
    put("srf_stone_tall_a", 398.5, ground(398.5, -33.5) - 0.06, -33.5, 20, 1.0, "mesh")
    put("srf_rock_large_a", 382, ground(382, -37) - 0.06, -37, 0, 1.0, "mesh")
    put("srf_rock_large_c", 381.5, ground(381.5, 12) - 0.06, 12, 0, 1.0, "mesh")
    put("srf_rock_tall_b", 412.0, ground(412.0, 6.8) - 0.06, 6.8, 30, 1.0, "mesh")
    put("srf_stone_large_b", 390.5, ground(390.5, 31) - 0.06, 31, 0, 1.0, "mesh")
    put("srf_rock_large_c", 358.5, ground(358.5, 12) - 0.06, 12, 90, 1.0, "mesh")
    put("srf_rock_tall_b", 388.5, ground(388.5, -6) - 0.06, -6, 0, 1.0, "mesh")
    put("srf_stone_tall_a", 440, 4.5, -18, 180, 0.8, "mesh")       -- on the ledge, past the shed
    put("srf_rock_tall_b", 360, 4.5, -32.6, 0, 0.6, "mesh")        -- mesa top, far corner (not in sight of the pad)
    put("srf_stone_small_c", 384.5, ground(384.5, 22) - 0.04, 22, 0, 1.0, "mesh")
    put("srf_stone_small_c", 416, ground(416, -1.6) - 0.04, -1.6, 50, 1.2, "mesh")
    put("srf_stone_small_c", 400, ground(400, -38) - 0.04, -38, 10, 1.0, "mesh")

    -- ---- small places off the path, each with something to find (surface.lua, PACK_SPOTS; models: build_dam_places.py)
    for _, q in ipairs({
        { "spl_shelter", 397.0, -45.4, 8.0, 4 },    -- somebody slept in the cleft of the north wall
        { "spl_handcart", 440.2, 36.2, 4.0, 150 },  -- the south-east corner
        { "spl_lookout", 364.9, 32.6, 4.0, 88 },    -- the far bank: a seat over the ravine
        { "spl_cache", 440.6, -8.4, 5.0, -70 },     -- beside the rubble in the east wall
        { "spl_chest", 355.6, 7.0, 4.0, 84 },       -- and at the foot of the west wall
    }) do
        put(q[1], q[2], ground(q[2], q[3], q[4]) - 0.03, q[3], q[5], 1.0, "mesh")
    end

    -- ---- inside the head-house: the facility's own panels, floor and lamps (the first room up here)
    local function piece(model, x, y, z, yaw, sx, sy, sz)
        if not forge.scene.has_model(model) then return end
        n = n + 1
        forge.scene.spawn("Dress hh " .. n, vec3(x, y, z), vec3(sx, sy, sz), vec3(0, 0, 0), "", false, model,
                          { yaw = yaw, draw_distance = 60 })
    end
    for i = 0, 3 do
        local z, x = 33.125 + i * 2.25, 397 + i * 2
        local side = i % 2 == 0 and "kit_wall_light" or "kit_wall_a"
        piece(side, 396.0, 0, z, 90, 1.125, 1, 1)
        piece(side, 404.0, 0, z, -90, 1.125, 1, 1)
        piece(i % 3 == 0 and "kit_wall_a" or "kit_wall_b", x, 0, 41.0, 180, 1, 1, 1)
        for j = 0, 3 do piece("kit_ceiling", 397 + j * 2, 4.6, z, 0, 1, 1, 1.125) end
    end
    piece("kit_wall_a", 397.0, 0, 32.0, 0, 1, 1, 1)
    piece("kit_wall_a", 403.0, 0, 32.0, 0, 1, 1, 1)
    for _, f in ipairs({ { 396, 398.5, 32, 41 }, { 401.5, 404, 32, 41 }, { 398.5, 401.5, 32, 34 }, { 398.5, 401.5, 39, 41 } }) do
        local w, d = f[2] - f[1], f[4] - f[3]
        local rows = math.max(1, math.floor(d / 2 + 0.5))
        for r = 1, rows do
            piece("kit_floor_tile", (f[1] + f[2]) / 2, 0.02, f[3] + (r - 0.5) * d / rows, 0, w / 2, 1, d / rows / 2)
        end
    end
    for _, l in ipairs({ { 398.0, 34.0 }, { 402.0, 34.0 }, { 398.0, 38.5 }, { 402.0, 38.5 } }) do
        piece("kit_ceiling_light", l[1], 4.05, l[2], 90, 1, 1, 1)
    end
    piece("kit_cabinet", 404.0, 0, 40.2, -90, 1, 1, 1)
    piece("kit_riser", 396.0, 0, 40.3, 90, 1, 1, 1)

    -- ---- the relay station and the camp
    put("srf_relay_unit", 405.5, 0, -6.4, 180, 0.8, { 1.2, 0.96, 0.8, 0.96 })
    -- (the big dish on the tower turns: story.lua)
    put("srf_generator", 410.8, 0, 13.6, 90, 0.8, { 0.84, 0.64, 1.12, 0.64 })
    put("srf_barrels", 388.1, 0, 11.7, 30, 1.0, { 0.76, 0.53, 0.68, 0.53, turn = true })
    put("srf_barrel", 388.8, 0, 13.6, 0, 1.0, { 0.32, 0.47, 0.32, 0.47 })
    put("srf_sign", 396.2, 0, 18.6, 200, 1.0, { 0.59, 0.77, 0.05, 0.77, turn = true })
    put("srf_crate_large", 393.0, 0, 18.4, 90, 1.0, { 0.75, 0.38, 0.38, 0.38 })
    put("srf_log_large", 385.5, ground(385.5, 16.5) - 0.05, 16.5, 70, 1.0, "mesh")
    put("srf_stump_old", 384, ground(384, 5.5) - 0.06, 5.5, 0, 1.0, "mesh")
    -- the head-house yard: freight pods and a crate stack
    put("srf_container", 407.8, 0, 37.5, 0, 1.0, { 0.88, 1.4, 1.75, 1.4 })
    put("srf_container", 411.2, 0, 34.8, 90, 1.0, { 1.75, 1.4, 0.88, 1.4 })
    put("srf_crate", 393.2, 0, 34.5, 15, 1.0, { 0.38, 0.38, 0.38, 0.38, turn = true })
    put("srf_crate", 393.0, 0.75, 34.4, 40, 1.0, { 0.38, 0.38, 0.38, 0.38, turn = true })
    put("srf_stump_tall", 418.5, ground(418.5, 30) - 0.06, 30, 0, 1.0, "mesh")
    -- a fence along the ravine's near edge, either side of the bridge landing
    for _, z in ipairs({ -28.25, -26.75, -25.25, -18.75, -17.25, -15.75 }) do
        put("srf_fence", 378.6, 0, z, 90, 1.0, { 0.1, 0.78, 0.75, 0.78 })
    end
    -- the ore shelf: a mast and a generator up where the belt starts
    put("srf_mast", 438, 6.0, 30, 0, 1.0, { 0.45, 2.5, 0.45, 2.5 })
    put("srf_generator", 439.5, 6.0, 22, 0, 0.8, { 1.12, 0.64, 0.84, 0.64 })

    -- ---- grass (tools/gen_grass.py): a torn turf edge over the paths, and blade patches near the player
    put("srf_terr_fringe", 400, 0, 0, 0, 1)
    put("srf_terr_fringe_soil", 400, 0, 0, 0, 1)
    if forge.include("assets/scripts/surface_grass.lua") and SURFACE_GRASS then
        for model, g in pairs(SURFACE_GRASS) do
            local blades = model:find("srf_grass_[pdr]") ~= nil -- (roots, ferns and bushes on the ravine's edge are in the list too)
            for i = 1, forge.scene.has_model(model) and #g or 0, 5 do
                n = n + 1
                forge.scene.spawn("Grass " .. n, vec3(g[i], g[i + 1], g[i + 2]), vec3(g[i + 4], g[i + 4], g[i + 4]),
                                  vec3(0, 0, 0), "", false, model, { yaw = g[i + 3], draw_distance = blades and 26 or 70, shadow = not blades })
            end
        end
        SURFACE_GRASS = nil
    end

    -- ---- ground cover: clustered bushes, tufts and plants (no colliders)
    local R = lcg(31)
    local COVER = { "srf_bush_a", "srf_bush_large", "srf_bush_detailed", "srf_grass_tuft",
                    "srf_grass_tuft", "srf_grass_leafs", "srf_plant_flat" }
    for _, c in ipairs({ -- cluster centre x, z, radius, count
        { 383, -40, 4, 6 }, { 402, -36, 4, 5 }, { 412, -36, 3, 4 }, { 360, -4, 3, 5 },
        { 360, 28, 3, 5 }, { 384, 31, 4, 6 }, { 414, 37, 4, 5 }, { 386, 2, 3, 5 },
        { 428, 40, 3, 4 }, { 435, -6, 4, 5 }, { 389, -18, 3, 4 }, { 432, -19, 3, 3 },
    }) do
        for _ = 1, c[4] do
            local a, r = R(0, 6.283), R(0.5, c[3])
            local m = COVER[math.floor(R(1, #COVER + 0.999))]
            local x, z = c[1] + math.cos(a) * r, c[2] + math.sin(a) * r
            put(m, x, ground(x, z) - 0.03, z, R(0, 360), R(0.8, 1.25), nil)
        end
    end
    local list, skipped = {}, 0
    for m, k in pairs(missing) do
        list[#list + 1] = m
        skipped = skipped + k
    end
    table.sort(list)
    if #list > 0 then
        forge.log("surface dressing: " .. skipped .. " placements skipped, models not loaded: "
                  .. table.concat(list, ", "))
    end
    forge.log("surface dressing: " .. n .. " entities placed")
    return n
end
