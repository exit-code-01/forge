-- assets/scripts/spillway_dress.lua - the Spillway's dressing (Location 3, ADR-034).
-- Reuses the Surface's CC0 Kenney props (srf_*, tools/srf_build.py) and the
-- three generated spl_* models (tools/gen_spillway.py). Everything is
-- colliderless unless a box or "mesh" collider is asked for, and a model that
-- failed to import is SKIPPED (the placeholder boxes in spillway.lua stay).
-- Included by spillway.lua; its build calls SPILLWAY_DRESS(K) once.
-- Puzzle lanes stay clear: nothing stands in the bank strips beside the three
-- sub-areas, the plate square, the gorge lip or the hall door.

local function lcg(seed) -- deterministic scatter
    local s = seed
    return function(a, b)
        s = (s * 1103515245 + 12345) % 2147483648
        return a + (b - a) * (s / 2147483648)
    end
end

function SPILLWAY_DRESS(K)
    local n = 0
    local missing = {}
    local GY = 1.0
    local function rough(model)
        if model:find("rock") or model:find("stone") or model:find("cliff") then return 0.9 end
        if model:find("spl_dam") then return 0.85 end
    end
    -- col = { hx, hy, hz, cy } world axes, "mesh" for the model's own triangles
    local function put(model, x, y, z, yaw, s, col, sy)
        if not forge.scene.has_model(model) then
            missing[model] = (missing[model] or 0) + 1
            return
        end
        n = n + 1
        if col == "mesh" then
            forge.scene.spawn("Dress Col spl " .. n, vec3(x, y, z), vec3(s, sy or s, s), vec3(0, 0, 0), "", false,
                              model, { collider = "mesh", yaw = yaw, friction = 0.5, roughness = rough(model) })
            return
        end
        local name = "Dress spl " .. n
        forge.scene.spawn(name, vec3(x, y, z), vec3(s, sy or s, s), vec3(0, 0, 0), "", false, model,
                          rough(model) and { roughness = rough(model) } or nil)
        if yaw ~= 0 then forge.scene.setRotation(name, vec3(0, yaw, 0)) end
        if col then
            n = n + 1
            forge.scene.spawn("Dress Col spl " .. n, vec3(x, y + col[4], z), vec3(0.001, 0.001, 0.001),
                              vec3(col[1], col[2], col[3]), "metal", false)
        end
    end

    -- ---- the dam's face dressing and the hall's piers (generated models)
    put("spl_dam_face", 800, 0, 0, 0, 1)
    for _, p in ipairs({ { 816.0, -23.8 }, { 836.0, -23.8 }, { 816.0, -9.0 }, { 836.0, -9.0 } }) do
        put("spl_pier", p[1], GY, p[2], 0, 1.0, { 0.46, 3.0, 0.46, 3.0 })
    end
    -- the turbine runner: sunk in the bay so the hub and blades break the water
    put("spl_turbine", 828.0, -0.7, -17.0, 0, 1)

    -- ---- the plaza's paving: 4 m slabs with open joints, laid over the flat ground (ADR-038)
    for i = 0, 25 do
        for j = 0, 10 do
            local x, z = 762 + i * 4, -4 + j * 4
            if x < 840 or z > -26 then
                n = n + 1
                forge.scene.spawn("Dress spl " .. n, vec3(x, GY, z), vec3(2, 1.5, 2), vec3(0, 0, 0), "", false,
                                  "kit_floor_tile", { draw_distance = 90 })
                local b = 0.80 + 0.32 * ((i * 7 + j * 13 + i * j * 5) % 11) / 10 -- each pour a little different
                forge.scene.setTint("Dress spl " .. n, vec3(b, b * 0.985, b * 0.95))
            end
        end
    end

    -- ---- the canyon's rock (tools/gen_spl_cliffs.py), in front of the box walls: visual only
    put("spl_terr_cliffs", 800, 0, 0, 0, 1)

    put("spl_winch_frame", 760.7, 1.8, -2.4, 0, 1)

    -- ---- the dam's works: buttresses and drains break up the poured walls, lamp posts carry the plaza's
    -- lights (spillway.lua, spl_lamp1..6)
    for _, b in ipairs({ { 815.0, -6.0, 1.25 }, { 820.2, -6.0, 1.25 }, { 829.8, -6.0, 1.25 }, { 836.8, -6.0, 1.25 },
                         { 783.0, -6.0, 1.0 }, { 795.0, -28.0, 1.0 }, { 805.0, -28.0, 1.0 } }) do
        put("spl_buttress", b[1], GY, b[2], 0, 1.0, { 0.58, 2.8 * b[3], 0.40, 2.8 * b[3] }, b[3])
    end
    for _, z in ipairs({ -11.5, -17.0, -22.0 }) do -- inside the drain chamber, footed under the water
        put("spl_buttress", 766.0, -4.0, z, 90, 1.0, nil, 1.70)
        put("spl_buttress", 782.0, -4.0, z, -90, 1.0, nil, 1.70)
    end
    for _, d in ipairs({ { 817.6, -6.0, 0 }, { 833.4, -6.0, 0 }, { 797.6, -28.0, 0 }, { 766.0, -14.2, 90 }, { 782.0, -19.4, -90 } }) do
        put("spl_drains", d[1], (d[3] == 0) and GY or 0.2, d[2], d[3], 1.0, nil)
    end
    for _, l in ipairs({ { 786.0, 26.2, 0 }, { 814.0, 26.2, 0 }, { 773.4, -5.4, 0 }, { 808.0, -5.2, 0 },
                         { 832.8, 14.0, -90 }, { 767.2, 15.0, 90 } }) do
        put("spl_lamp_post", l[1], GY, l[2], l[3], 1.0, { 0.16, 2.0, 0.16, 2.0 })
    end
    for _, x in ipairs({ 767.1, 769.1, 771.1, 777.6, 779.6, 781.0 }) do -- the chamber's shore, open where the stones start
        put("spl_railing", x, GY, -8.85, 0, 1.0, { 1.0, 0.53, 0.05, 0.53 })
    end

    -- ---- what grows back: grass and weeds in the joints, thick along the walls, thin toward the middle
    local G = lcg(91)
    local BLADES = { "srf_grass_patch_a", "srf_grass_patch_b", "srf_grass_dry_a", "srf_grass_dry_b", "srf_grass_dry_b" }
    local function grass(x, z)
        local model = BLADES[math.floor(G(1, #BLADES + 0.999))]
        if not forge.scene.has_model(model) then return end
        n = n + 1
        local s = G(0.6, 1.25)
        forge.scene.spawn("Dress spl " .. n, vec3(x, GY, z), vec3(s, s, s), vec3(0, 0, 0), "", false, model,
                          { yaw = G(0, 360), draw_distance = 40, shadow = false })
    end
    for _ = 1, 90 do
        grass(G(765, 838), 35.6 - G(0, 1.7) * G(0, 1)) -- south wall
        if G(0, 1) < 0.55 then grass(760.4 + G(0, 1.8) * G(0, 1), G(2, 34)) end
        if G(0, 1) < 0.60 then grass(839.6 - G(0, 1.8) * G(0, 1), G(-4, 35)) end
        if G(0, 1) < 0.45 then -- a tuft in a paving joint
            local x, z = 762 + 4 * math.floor(G(0, 19)) + 2, G(2, 34)
            if G(0, 1) < 0.5 then x, z = G(764, 836), -2 + 4 * math.floor(G(1, 9)) end
            if math.abs(z - 31.5) > 2.4 then grass(x, z) end
        end
    end

    -- ---- trees on the canyon rims (above the walls: seen from the plaza as a skyline)
    for _, t in ipairs({
        { "srf_tree_pine_a", 744, 14, 22, 1.3 }, { "srf_tree_pine_b", 750, 14, 38, 1.2 },
        { "srf_tree_dead", 746, 14, 4, 1.0 }, { "srf_tree_pine_a", 752, 14, -14, 1.4 },
        { "srf_tree_pine_b", 770, 16, 46, 1.3 }, { "srf_tree_pine_a", 790, 16, 49, 1.5 },
        { "srf_tree_tall", 812, 16, 47, 1.2 }, { "srf_tree_pine_b", 830, 16, 50, 1.3 },
        { "srf_tree_pine_a", 848, 14, 40, 1.2 }, { "srf_tree_dead", 852, 14, 20, 1.1 },
        { "srf_tree_pine_b", 846, 14, 2, 1.3 }, { "srf_tree_pine_a", 856, 14, 28, 1.4 },
    }) do
        put(t[1], t[2], t[3], t[4], 0, t[5])
    end

    -- ---- rocks at the canyon feet (mesh colliders: you bump into the rock you see)
    put("srf_rock_large_a", 766.5, GY, 20.5, 25, 1.0, "mesh")
    put("srf_rock_tall_b", 835.5, GY, 12.0, 200, 1.0, "mesh")
    put("srf_stone_large_b", 776.0, GY, 34.0, 0, 1.0, "mesh")
    put("srf_rock_large_c", 842.0, GY, 26.0, 70, 1.0, "mesh")
    put("srf_stone_tall_a", 826.0, GY, 34.5, 160, 1.0, "mesh")
    put("srf_stone_small_c", 788.0, GY, 3.5, 40, 1.2, nil)
    put("srf_stone_small_c", 812.5, GY, 6.0, 120, 1.0, nil)
    put("srf_stone_small_c", 770.0, GY, 9.0, 0, 1.1, nil)
    for _, r in ipairs({ { "srf_rock_large_c", 762.4, 24.5, 80, 1.0 }, { "srf_stone_large_b", 792.5, 35.0, 10, 1.0 },
                         { "srf_rock_large_a", 807.5, 35.2, 200, 1.1 }, { "srf_rock_tall_b", 761.6, 8.6, 90, 0.8 },
                         { "srf_rock_large_c", 838.6, 17.5, 95, 0.9 }, { "srf_stone_large_b", 838.4, 2.0, 80, 0.9 } }) do
        put(r[1], r[2], GY, r[3], r[4], r[5], "mesh")
    end
    put("srf_rock_large_a", 744.0, GY, -10.0, 90, 1.0, nil) -- behind the stair wall, seen from the crest
    put("srf_rock_tall_b", 858.0, 9.0, -24.0, 40, 1.0, nil) -- the caravan terrace edge

    -- ---- the plaza: a salvage yard left by the caravan's last crew
    put("srf_container", 836.5, GY, 29.0, 0, 1.0, { 0.88, 1.4, 1.75, 1.4 })
    put("srf_container", 833.0, GY, 33.5, 90, 1.0, { 1.75, 1.4, 0.88, 1.4 })
    put("srf_barrels", 765.5, GY, 28.0, 20, 1.0, { 0.82, 0.53, 0.74, 0.53 })
    put("srf_barrel", 767.4, GY, 29.6, 0, 1.0, { 0.32, 0.47, 0.32, 0.47 })
    put("srf_crate_large", 838.2, GY, 24.0, 90, 1.0, { 0.75, 0.38, 0.38, 0.38 })
    put("srf_crate", 836.8, GY, 23.2, 15, 1.0, { 0.38, 0.38, 0.38, 0.38 })
    put("srf_generator", 812.0, GY, 33.8, 0, 0.8, { 0.84, 0.64, 1.12, 0.64 })
    put("srf_sign", 806.5, GY, 28.0, 180, 1.0, nil)
    put("srf_mast", 761.5, GY, 14.0, 0, 1.0, nil)
    put("srf_log_large", 783.0, GY, 35.0, 80, 1.0, nil)
    put("srf_stump_old", 822.0, GY, 18.0, 0, 1.0, nil)
    -- the gorge lip and the chamber mouth: fences so the edges read as edges
    for _, x in ipairs({ 788.0, 790.4 }) do put("srf_fence", x, GY, -4.5, 0, 1.0, nil) end
    for _, x in ipairs({ 809.6, 812.0 }) do put("srf_fence", x, GY, -4.5, 0, 1.0, nil) end

    -- ---- the caravan, on the terrace at the dam's far end (y = 9)
    put("srf_container", 847.0, 9.0, -34.0, 90, 1.0, { 1.75, 1.4, 0.88, 1.4 })
    put("srf_container", 847.0, 9.0, -30.2, 90, 1.0, { 1.75, 1.4, 0.88, 1.4 })
    put("srf_crate_large", 855.0, 9.0, -35.0, 20, 1.0, { 0.75, 0.38, 0.38, 0.38 })
    put("srf_barrels", 856.5, 9.0, -29.0, 60, 1.0, { 0.82, 0.53, 0.74, 0.53 })
    put("srf_generator", 853.5, 9.0, -35.5, 270, 0.8, nil)
    put("srf_sign", 843.4, 9.0, -27.6, 200, 1.0, nil)

    -- ---- ground cover along the plaza's south edge and the rims (no colliders)
    local R = lcg(47)
    local COVER = { "srf_bush_a", "srf_bush_large", "srf_bush_detailed", "srf_grass_tuft", "srf_grass_tuft",
                    "srf_grass_leafs", "srf_plant_flat" }
    for _, c in ipairs({ { 778, 32, 4, 5 }, { 820, 31, 4, 5 }, { 800, 35, 6, 6 }, { 764, 12, 3, 4 },
                         { 838, 6, 3, 4 }, { 786, 18, 3, 3 }, { 816, 14, 3, 3 } }) do
        for _ = 1, c[4] do
            local a, r = R(0, 6.283), R(0.5, c[3])
            local m = COVER[math.floor(R(1, #COVER + 0.999))]
            put(m, c[1] + math.cos(a) * r, GY, c[2] + math.sin(a) * r, R(0, 360), R(0.8, 1.25), nil)
        end
    end

    local list, skipped = {}, 0
    for m, k in pairs(missing) do
        list[#list + 1] = m
        skipped = skipped + k
    end
    table.sort(list)
    if #list > 0 then
        forge.log("spillway dressing: " .. skipped .. " placements skipped, models not loaded: "
                  .. table.concat(list, ", "))
    end
    forge.log("spillway dressing: " .. n .. " entities placed")
    return n
end
