-- assets/scripts/spillway_dress.lua - the Spillway's dressing (Location 3, ADR-034).
-- The rock is spl_terr_* (tools/gen_dam_rock.py), the dam and the hall's front
-- come from tools/blender/build_dam.py; props are the Surface's srf_*. Everything is
-- colliderless unless a box or "mesh" collider is asked for, and a model that
-- failed to import is SKIPPED (the placeholder boxes in spillway.lua stay).
-- Included by spillway.lua; its build calls SPILLWAY_DRESS(K) once.
-- Puzzle lanes stay clear: nothing stands in the bank strips beside the three
-- sub-areas, the plate square, the gorge lip or the hall door.

forge.include("assets/scripts/spillway_green.lua") -- SPILLWAY_GREEN: what grows, and where

forge.include("assets/scripts/spillway_rim.lua") -- SPILLWAY_RIM: where the canyon stops one

forge.include("assets/scripts/spillway_places.lua") -- SPILLWAY_PLACES: off the path
forge.include("assets/scripts/spillway_camp.lua") -- SPILLWAY_CAMP: what the crew left

local function lcg(seed) -- deterministic scatter
    local s = seed
    return function(a, b)
        s = (s * 1103515245 + 12345) % 2147483648
        return a + (b - a) * (s / 2147483648)
    end
end

-- half the trunk's width at breast height, at scale 1
local TRUNK = { srf_tree_pine_a = 0.42, srf_tree_pine_b = 0.24, srf_tree_tall = 0.30, srf_tree_dead = 0.30, srf_tree_oak = 0.30 }

function SPILLWAY_DRESS(K)
    local n = 0
    local missing = {}
    local GY = 1.0
    local function rough(model)
        if model:find("rock") or model:find("stone") or model:find("cliff") then return 0.9 end
        if model:find("spl_dam") then return 0.85 end
    end
    -- col = { hx, hy, hz, cy } in the model's own axes, "mesh" for the model's own triangles
    local function put(model, x, y, z, yaw, s, col, sy)
        if not forge.scene.has_model(model) then
            missing[model] = (missing[model] or 0) + 1
            return
        end
        n = n + 1
        if col == "mesh" then
            forge.scene.spawn("Dress Col spl " .. n, vec3(x, y, z), vec3(s, sy or s, s), vec3(0, 0, 0), "", false,
                              model, { collider = "mesh", yaw = yaw, friction = 0.5, roughness = rough(model),
                                       shadow = not (model:find("spl_terr_lake") or model == "spl_terr_abut_e") })
            return
        end
        local name = "Dress spl " .. n
        forge.scene.spawn(name, vec3(x, y, z), vec3(s, sy or s, s), vec3(0, 0, 0), "", false, model,
                          rough(model) and { roughness = rough(model) } or nil)
        if yaw ~= 0 then forge.scene.setRotation(name, vec3(0, yaw, 0)) end
        if col then
            n = n + 1
            forge.scene.spawn("Dress Col spl " .. n, vec3(x, y + col[4], z), vec3(0.001, 0.001, 0.001),
                              vec3(col[1], col[2], col[3]), "metal", false, nil, { yaw = yaw })
        end
    end

    -- ---- the canyon: rock, soil and turf are one volume cut into pieces (tools/gen_dam_rock.py); you
    -- bump into the triangles you see
    for _, m in ipairs({ "ground", "gorge", "south", "west", "east", "abut_w", "abut_e", "lake_w", "lake_e" }) do
        put("spl_terr_" .. m, 800, 0, 0, 0, 1, "mesh")
    end
    for i, r in ipairs(SPILLWAY_RIM) do -- close before the rock, so that no ledge of it leads out of the canyon
        forge.scene.spawn("Dress Col spl rim " .. i, vec3(r[1], r[2], r[3]), vec3(0.001, 0.001, 0.001), vec3(r[4], r[5], r[6]), "metal", false, nil, { yaw = r[7] })
    end
    -- what grows on it: placed by the generator, on turf only, never on paving or beside the rails
    for _, g in ipairs(SPILLWAY_GREEN) do
        if forge.scene.has_model(g[1]) then
            n = n + 1
            local tree = g[1]:find("tree") ~= nil
            -- the low sun stands in the south-west: only what grows there throws its shadow into the canyon
            local shades = tree and g[2] < 796 and g[4] > -32 or g[1]:find("bush") and g[3] < 3.5
            forge.scene.spawn("Dress spl " .. n, vec3(g[2], g[3], g[4]), vec3(g[6], g[6], g[6]), vec3(0, 0, 0), "", false, g[1],
                              { yaw = g[5], shadow = shades and true or false,
                                draw_distance = not tree and (g[1]:find("grass") and 45 or 90) or nil })
            local r = TRUNK[g[1]]
            if r and g[4] > -62 then -- (the boughs give way, the trunk does not)
                forge.scene.spawn("Dress Col spl trunk " .. n, vec3(g[2], g[3] + 3.0, g[4]), vec3(0.001, 0.001, 0.001), vec3(r * g[6], 3.4, r * g[6]), "metal", false, nil, { yaw = g[5] })
            end
        end
    end

    -- ---- the dam: an arch with its deck and parapets, gates, hoists, catwalks, and the hall's front
    -- (tools/blender/build_dam.py)
    put("spl_dam", 800, 0, 0, 0, 1, "mesh")
    put("spl_dam_works", 800, 0, 0, 0, 1, "mesh") -- hoists, catwalks, rails: as solid as they look
    put("spl_hall", 800, 0, 0, 0, 1, "mesh")
    forge.scene.spawn("Dress Hall Panes", vec3(800, 0, 0), vec3(1, 1, 1), vec3(0, 0, 0), "", false, "spl_hall_panes") -- they glow once the runner turns
    put("spl_stains", 800, 0, 0, 0, 1)
    -- (one may jump over the crest's rails, on either side; what then happens is spillway.lua's and reborn.lua's)
    for _, p in ipairs({ { 816.0, -23.8 }, { 836.0, -23.8 }, { 816.0, -9.0 }, { 836.0, -9.0 } }) do
        put("spl_pier", p[1], GY, p[2], 0, 1.0, "mesh")
    end
    -- the turbine runner: sunk in the bay so the hub and blades break the water
    -- (named, because it turns: spillway.lua, updateTurbine)
    forge.scene.spawn("Spl Turbine", vec3(828.0, -0.7, -17.0), vec3(1, 1, 1), vec3(0, 0, 0), "", false, "spl_turbine")

    -- ---- the plaza's paving: 4 m slabs with open joints over the flat ground; toward the walls soil and
    -- rubble lie on it. Each pour is turned and shaded a little differently, a few have settled.
    local P = lcg(29)
    for i = 0, 19 do
        for j = 0, 9 do
            local x, z = 762 + i * 4, -4 + j * 4
            n = n + 1
            local name = "Dress spl " .. n
            local sunk = P(0, 1) < 0.16
            forge.scene.spawn(name, vec3(x, GY - (sunk and 0.012 or 0), z), vec3(2, 1.5, 2), vec3(0, 0, 0), "", false,
                              "kit_floor_tile", { draw_distance = 90, shadow = false })
            forge.scene.setRotation(name, vec3(sunk and P(-0.5, 0.5) or 0, 90 * math.floor(P(0, 3.99)), sunk and P(-0.5, 0.5) or 0))
            local b = P(0.80, 1.10)
            forge.scene.setTint(name, vec3(b, b * 0.985, b * 0.95))
        end
    end

    put("spl_winch_frame", 760.7, 1.8, -2.4, 0, 1, "mesh")

    -- ---- the works in the sub-areas: buttresses, drains, rails, lamp posts (they carry the plaza's lights,
    -- spillway.lua, spl_lamp1..6)
    for _, z in ipairs({ -11.5, -17.0, -22.0 }) do -- inside the drain chamber, footed under the water
        put("spl_buttress", 766.0, -4.0, z, 90, 1.0, "mesh", 1.70)
        put("spl_buttress", 782.0, -4.0, z, -90, 1.0, "mesh", 1.70)
    end
    for _, d in ipairs({ { 766.0, -14.2, 90 }, { 782.0, -19.4, -90 } }) do
        put("spl_drains", d[1], 0.2, d[2], d[3], 1.0, nil)
    end
    for _, l in ipairs({ { 786.0, 26.2, 0 }, { 814.0, 26.2, 0 }, { 773.4, -5.4, 0 }, { 808.0, -4.6, 0 },
                         { 832.8, 14.0, -90 }, { 767.2, 15.0, 90 } }) do
        put("spl_lamp_post", l[1], GY, l[2], l[3], 1.0, { 0.16, 2.0, 0.16, 2.0 })
    end
    for _, x in ipairs({ 767.1, 769.1, 771.1, 777.6, 779.6, 781.0 }) do -- the chamber's shore, open where the stones start
        put("spl_railing", x, GY, -8.85, 0, 1.0, { 1.0, 0.53, 0.05, 0.53 })
    end

    SPILLWAY_CAMP.build(put)
    SPILLWAY_PLACES.build(put)
    -- from the skylight a jump clears the bars of the roof's fence: these stand in them and in the wire on top
    for i, f in ipairs({ { 840.10, -17.0, 0.35, 11.9 }, { 835.60, -27.75, 4.25, 0.05 }, { 831.35, -28.45, 0.05, 0.75 } }) do
        forge.scene.spawn("Dress Col spl roof fence " .. i, vec3(f[1], 10.6, f[2]), vec3(0.001, 0.001, 0.001), vec3(f[3], 3.2, f[4]), "metal", false)
    end

    -- ---- the plaza: a salvage yard left by the caravan's last crew
    put("srf_container", 834.6, GY, 27.4, 8, 1.0, { 0.88, 1.4, 1.75, 1.4 })
    put("srf_generator", 811.5, GY, 31.6, 0, 0.8, { 1.14, 0.65, 0.76, 0.65 })
    put("srf_sign", 806.5, GY, 28.0, 180, 1.0, { 0.59, 0.77, 0.05, 0.77 })

    -- ---- the caravan, on the terrace at the dam's far end (y = 9)
    -- (its west and north sides are the cable station's: ending.lua)
    put("srf_container", 847.0, 9.0, -28.6, 94, 1.0, { 0.88, 1.4, 1.75, 1.4 })
    put("srf_barrels", 856.5, 9.0, -29.0, 60, 1.0, { 0.81, 0.53, 0.74, 0.53 })
    put("srf_sign", 843.4, 9.0, -27.6, 200, 1.0, { 0.59, 0.77, 0.05, 0.77 })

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
