-- assets/scripts/facility_dress.lua - realistic dressing for the facility (ADR-038).
-- scene.lua records every grey-box slab it builds; FACILITY_DRESS reads that list and works out
-- where wall panels, door frames and floor tiles fit, so no room is dressed by hand and a moved
-- wall takes its dressing along. Pieces come from tools/blender/build_kit.py. They are visual
-- only: the puzzle colliders stay as they are. Only the raised walls and the ceilings are solid
-- (a hard throw cannot leave the room).

local WALL_TOP = 3.4
local FAR = 45          -- metres; the plain slab underneath is still drawn past this
local FRAME = 1.32      -- half width of a door frame over a 2.2 m opening
local PANELS = { "kit_wall_a", "kit_wall_light", "kit_wall_b", "kit_wall_a", "kit_wall_b", "kit_wall_light" }

-- Ceilings: inner x0, x1, z0 (north), z1 (south), height. The throwing rooms are taller.
local ROOMS = {
    { -7, 7, -7, 7, 4.6 },
    { -4.8, 4.8, -19.2, -9.6, 4.6 }, { -4.8, 4.8, -31.2, -21.6, 4.6 }, { -4.8, 4.8, -43.2, -33.6, 5.6 },
    { -4.8, 4.8, -55.2, -45.6, 4.6 }, { -4.8, 4.8, -67.2, -57.6, 4.6 }, { -4.8, 4.8, -79.2, -69.6, 4.6 },
    { -4.8, 4.8, -91.2, -81.6, 5.6 }, { -4.8, 4.8, -103.2, -93.6, 4.6 }, { -6.8, 6.8, -119.2, -105.6, 4.6 },
    { -7.8, 7.8, -137.2, -121.6, 5.6 }, { -5.8, 5.8, -157.2, -139.6, 7.6 }, { -4.8, 4.8, -173.2, -159.6, 5.6 },
    { -5.8, 5.8, -191.2, -175.6, 8.6 }, { -5.8, 5.8, -209.2, -193.6, 7.6 }, { -8.8, 2.8, -229.2, -213.6, 5.6 },
    { -8.8, 2.8, -249.2, -231.6, 6.6 }, { -9.8, 3.8, -267.2, -251.6, 6.6 },
}

FACILITY_ROOMS = ROOMS -- (scene.lua: what lies outside all of them has left the building)

-- Bottomless in the grey box: inner x0, x1, z0, z1. They get a lined shaft and a lit bottom, out of reach.
local PITS = { { -4.8, 4.8, -169.4, -164.4 }, { -5.8, 5.8, -186.4, -179.4 } }
local PIT_BOTTOM = -30
FACILITY_PITS = PITS -- (story.lua: the lamp that goes round down there)

-- Where the ceiling lamps hang, for the real lights: { p = vec3, k = brightness } (scene.lua
-- colours them by room). A higher ceiling gets a brighter lamp, so floors match.
FACILITY_LAMPS = {}

-- rec: { { name, p = vec3, s = vec3, tex, mesh }, ... }
function FACILITY_DRESS(rec)
    local n, missing = 0, {}
    local function put(model, x, y, z, yaw, sx, sy, sz)
        if not forge.scene.has_model(model) then missing[model] = true return end
        n = n + 1
        forge.scene.spawn("Kit " .. n, vec3(x, y, z), vec3(sx or 1, sy or 1, sz or 1), vec3(0, 0, 0), "", false,
                          model, { yaw = yaw or 0, draw_distance = FAR })
    end
    local function solid(x, y, z, sx, sy, sz, tex)
        n = n + 1
        forge.scene.spawn("Kit " .. n, vec3(x, y, z), vec3(sx, sy, sz), vec3(sx / 2, sy / 2, sz / 2), tex, false)
    end

    local function plain(x, y, z, sx, sy, sz, tex, glow) -- a slab with no collider
        n = n + 1
        forge.scene.spawn("Kit " .. n, vec3(x, y, z), vec3(sx, sy, sz), vec3(0, 0, 0), tex, false)
        if glow then forge.scene.setEmissive("Kit " .. n, glow) end
    end

    local walls, floors, doors, blocks = {}, {}, {}, {}
    for _, r in ipairs(rec) do
        local p, s = r.p, r.s
        local b = { x0 = p.x - s.x / 2, x1 = p.x + s.x / 2, y0 = p.y - s.y / 2, y1 = p.y + s.y / 2,
                    z0 = p.z - s.z / 2, z1 = p.z + s.z / 2, name = r.name }
        if r.mesh == "door" then
            b.along = s.x >= s.z and "x" or "z"
            b.w = math.max(s.x, s.z)
            doors[#doors + 1] = b
        elseif r.tex == "floor" or (r.name:find("Ledge") and r.tex == "concrete") then
            floors[#floors + 1] = b
            if r.name:find("Ledge") then blocks[#blocks + 1] = b end
        elseif r.tex == "concrete" then
            blocks[#blocks + 1] = b
            if s.y >= 3.0 and b.y1 >= 3.0 and b.y1 < 5 and not r.name:find("Shaft") then walls[#walls + 1] = b end
        end
    end

    local function floorAt(x, z) -- highest floor under a point, nil over a pit or outside
        local top
        for _, f in ipairs(floors) do
            if x > f.x0 and x < f.x1 and z > f.z0 and z < f.z1 and (not top or f.y1 > top) then top = f.y1 end
        end
        return top
    end

    -- the room's number, stencilled on the bare panel left of its exit
    local function signFor(a, dir, f, t, w)
        if a ~= "x" or dir < 0 then return end
        for i = 2, #ROOMS do
            if math.abs(ROOMS[i][3] - f) < 0.3 then
                for _, d in ipairs(doors) do
                    local c, h = (d.x0 + d.x1) / 2, d.w / 2.2 * FRAME
                    if d.along == "x" and math.abs((d.z0 + d.z1) / 2 - f) < 0.6 and math.abs(c - h - w / 2 - t) < 0.3 then
                        return string.format("kit_sign_%02d", i - 1)
                    end
                end
            end
        end
    end

    -- one vertical face: runs along axis `a` at coordinate `f` on the other axis, facing `dir`
    local function face(wall, a, f, dir)
        local lo, hi = wall[a .. "0"], wall[a .. "1"]
        local o = a == "x" and "z" or "x"
        local cuts = {}
        local probe = f + dir * 0.12
        for _, b in ipairs(blocks) do
            if b ~= wall and b[o .. "0"] < probe and b[o .. "1"] > probe and b.y1 > 1.5 and b.y0 < 1.5 then
                cuts[#cuts + 1] = { b[a .. "0"], b[a .. "1"] }
            end
        end
        for _, d in ipairs(doors) do
            if d.along == a and math.abs((d[o .. "0"] + d[o .. "1"]) / 2 - (wall[o .. "0"] + wall[o .. "1"]) / 2) < 0.3 then
                local c, h = (d[a .. "0"] + d[a .. "1"]) / 2, d.w / 2.2 * FRAME
                cuts[#cuts + 1] = { c - h, c + h }
            end
        end
        table.sort(cuts, function(p, q) return p[1] < q[1] end)
        local at, runs = lo, {}
        for _, c in ipairs(cuts) do
            if c[1] > at then runs[#runs + 1] = { at, math.min(c[1], hi) } end
            at = math.max(at, c[2])
        end
        if at < hi then runs[#runs + 1] = { at, hi } end
        local yaw = a == "x" and (dir > 0 and 0 or 180) or (dir > 0 and 90 or -90)
        for _, r in ipairs(runs) do
            local L = r[2] - r[1]
            if L >= 0.45 then
                local narrow = L < 1.5
                local count = narrow and 1 or math.max(1, math.floor(L / 2 + 0.5))
                local s = narrow and L or L / (2 * count)
                for i = 1, count do
                    local t = r[1] + (i - 0.5) * L / count
                    local x, z = a == "x" and t or f, a == "x" and f or t
                    local fx, fz = a == "x" and t or f + dir * 0.45, a == "x" and f + dir * 0.45 or t
                    local base = floorAt(fx, fz)
                    if base and wall.y1 - base > 2.6 then
                        -- the pattern follows world position, so facing walls match
                        local k = math.floor((t + 1000) / 2) % #PANELS + 1
                        local sign = not narrow and signFor(a, dir, f, t, L / count)
                        put(narrow and "kit_wall_narrow" or sign and "kit_wall_a" or PANELS[k], x, base, z, yaw, s,
                            math.min(wall.y1 - base, 3.4) / 3.4, 1)
                        if sign then put(sign, x, base + 2.15, z + 0.006) end
                    end
                end
            end
        end
    end
    for _, w in ipairs(walls) do
        local dx, dz = w.x1 - w.x0, w.z1 - w.z0
        if dz <= 0.45 or dz > 3 then face(w, "x", w.z0, -1) face(w, "x", w.z1, 1) end
        if dx <= 0.45 or dx > 3 then face(w, "z", w.x0, -1) face(w, "z", w.x1, 1) end
    end

    for _, d in ipairs(doors) do
        put("kit_door_frame", (d.x0 + d.x1) / 2, d.y0, (d.z0 + d.z1) / 2, d.along == "x" and 0 or 90, d.w / 2.2)
    end

    for _, f in ipairs(floors) do -- slabs laid over each floor, sized to fit it
        local w, d = f.x1 - f.x0, f.z1 - f.z0
        if w >= 1.5 and d >= 1.5 then
            local nx, nz = math.max(1, math.floor(w / 2 + 0.5)), math.max(1, math.floor(d / 2 + 0.5))
            for i = 1, nx do
                for j = 1, nz do
                    put("kit_floor_tile", f.x0 + (i - 0.5) * w / nx, f.y1, f.z0 + (j - 0.5) * d / nz, 0,
                        w / (2 * nx), 1, d / (2 * nz))
                end
            end
        end
    end

    for _, r in ipairs(ROOMS) do
        local x0, x1, z0, z1, h = r[1], r[2], r[3], r[4], r[5]
        local cx, cz, w, d = (x0 + x1) / 2, (z0 + z1) / 2, x1 - x0, z1 - z0
        local uy, uh = (WALL_TOP + h) / 2, h - WALL_TOP
        -- (2 cm proud of the grey box: the lift shaft and the glass gates' lintels stand in the same plane)
        solid(x0 - 0.18, uy, cz, 0.4, uh, d + 0.8, "upper_wall")
        solid(x1 + 0.18, uy, cz, 0.4, uh, d + 0.8, "upper_wall")
        solid(cx, uy, z0 - 0.18, w, uh, 0.4, "upper_wall")
        solid(cx, uy, z1 + 0.18, w, uh, 0.4, "upper_wall")
        -- the lid: a collider only, so sunlight still comes through the skylights
        n = n + 1
        forge.scene.spawn("Kit " .. n, vec3(cx, h + 0.3, cz), vec3(0.001, 0.001, 0.001),
                          vec3(w / 2 + 0.4, 0.3, d / 2 + 0.4), "metal", false)
        local nx, nz = math.max(1, math.floor(w / 2 + 0.5)), math.max(1, math.floor(d / 2 + 0.5))
        for i = 1, nx do
            for j = 1, nz do
                local sky = i == math.floor(nx / 2) + 1 and j % 2 == 0
                put(sky and "kit_skylight" or "kit_ceiling", x0 + (i - 0.5) * w / nx, h, z0 + (j - 0.5) * d / nz, 0,
                    w / (2 * nx), 1, d / (2 * nz))
            end
        end
        local rows = math.max(1, math.floor(d / 4.5))
        for _, x in ipairs({ cx - w * 0.29, cx + w * 0.29 }) do
            for j = 1, rows do
                local z = z0 + (j - 0.5) * d / rows
                put("kit_ceiling_light", x, h - 0.6, z, 90)
                FACILITY_LAMPS[#FACILITY_LAMPS + 1] = { p = vec3(x, h - 0.85, z), k = ((h + 1) / 5.6) ^ 1.6 }
            end
        end
    end

    -- ---- equipment in the corners, wherever nothing of the puzzle stands near
    local function clear(x0, x1, z0, z1)
        for _, r in ipairs(rec) do
            local top, bottom = r.p.y + r.s.y / 2, r.p.y - r.s.y / 2
            local wallish = r.tex == "floor" or (r.tex == "concrete" and r.s.y >= 3.0)
            if not wallish and top > 0.02 and bottom < 2.4 and r.p.x + r.s.x / 2 > x0 and r.p.x - r.s.x / 2 < x1
                and r.p.z + r.s.z / 2 > z0 and r.p.z - r.s.z / 2 < z1 then return false end
        end
        return true
    end
    for i, r in ipairs(ROOMS) do
        local x0, x1, z0, z1 = r[1], r[2], r[3], r[4]
        for k, c in ipairs({ { x0, 1, z1, -1 }, { x1, -1, z1, -1 }, { x0, 1, z0, 1 }, { x1, -1, z0, 1 } }) do
            local model = (i + k) % 2 == 0 and "kit_riser" or "kit_cabinet"
            local x, z = c[1], c[3] + c[4] * (model == "kit_riser" and 0.62 or 1.0) -- against the side wall
            local fx, y = x + c[2] * 0.3, nil
            y = floorAt(fx, z)
            if y and y == floorAt(fx + c[2] * 1.2, z + c[4]) and (i + k) % 3 ~= 0
                and clear(math.min(x, x + c[2] * 1.5), math.max(x, x + c[2] * 1.5), z - 1.2, z + 1.2) then
                put(model, x, y, z, c[2] > 0 and 90 or -90)
                n = n + 1 -- its collider
                forge.scene.spawn("Kit " .. n, vec3(x + c[2] * 0.19, y + 1.0, z), vec3(0.001, 0.001, 0.001),
                                  vec3(0.19, 1.0, 0.45), "metal", false)
            end
        end
    end

    for _, f in ipairs(floors) do -- the short passages between rooms get a low lid and a lamp
        if f.name:find("^Cor") or f.name == "End Pad" then
            local x, z, y = (f.x0 + f.x1) / 2, (f.z0 + f.z1) / 2, f.y1 + 3.3
            plain(x, y, z, 2.6, 0.1, f.z1 - f.z0, "upper_wall")
            put("kit_ceiling_light", x, y - 0.12, z, 0)
            FACILITY_LAMPS[#FACILITY_LAMPS + 1] = { p = vec3(x, y - 0.4, z), k = 0.35 }
        end
    end
    for _, r in ipairs(PITS) do
        local cx, cz, w, d, h = (r[1] + r[2]) / 2, (r[3] + r[4]) / 2, r[2] - r[1], r[4] - r[3], -0.2 - PIT_BOTTOM
        local cy = PIT_BOTTOM + h / 2
        plain(r[1] - 0.2, cy, cz, 0.4, h, d + 0.4, "concrete")
        plain(r[2] + 0.2, cy, cz, 0.4, h, d + 0.4, "concrete")
        plain(cx, cy, r[3] - 0.2, w, h, 0.4, "concrete")
        plain(cx, cy, r[4] + 0.2, w, h, 0.4, "concrete")
        plain(cx, PIT_BOTTOM, cz, w, 0.2, d, "metal_dark")
        -- Eleven rows of sleepers behind glass, down into the mist. Nobody explains them (yet).
        if forge.scene.has_model("kit_shaft_cell") then
            local nx, nz = math.floor(w / 2.4 + 0.5), math.floor(d / 2.4 + 0.5)
            local fx, fz = w / (2.4 * nx), d / (2.4 * nz)
            local function cell(x, y, z, yaw, f)
                n = n + 1
                forge.scene.spawn("Kit " .. n, vec3(x, y, z), vec3(f, 1, 1), vec3(0, 0, 0), "", false, "kit_shaft_cell",
                                  { yaw = yaw, draw_distance = 48, shadow = false })
            end
            for row = 1, 11 do
                local y = -0.55 - 2.6 * row
                for i = 1, nx do
                    local x = r[1] + (i - 0.5) * 2.4 * fx
                    cell(x, y, r[3] + 0.42, 180, fx) -- faces +Z
                    cell(x, y, r[4] - 0.42, 0, fx)
                end
                for i = 1, nz do
                    local z = r[3] + (i - 0.5) * 2.4 * fz
                    cell(r[1] + 0.42, y, z, -90, fz)
                    cell(r[2] - 0.42, y, z, 90, fz)
                end
            end
            for i, y in ipairs({ -6.2, -14.0, -21.8 }) do -- catwalks, now this way, now that
                for k = 0, math.floor(w / 5) do put("kit_shaft_walk", r[1] + 2.5 + 5 * k, y, cz + (i - 2) * 1.1, 0, 1, 1, 1) end
                -- one does not fall through them (scene.lua, updateRespawn; reborn.lua finds the strip by this name)
                forge.scene.spawn("Shaft Walk " .. n, vec3(cx, y - 0.02, cz + (i - 2) * 1.1), vec3(0.001, 0.001, 0.001), vec3(w / 2, 0.085, 0.45), "metal", false)
            end
            for i = 1, 9 do -- mist, thicker further down
                n = n + 1
                forge.scene.spawn("Kit " .. n, vec3(cx + ((i * 3.7) % w - w / 2) * 0.6, -8.5 - 2.3 * i, cz + ((i * 2.3) % d - d / 2) * 0.5),
                                  vec3(w * 1.15, w * 1.15, 1), vec3(0, 0, 0), "", false, "fog_puff", { shadow = false, draw_distance = 48 })
                forge.scene.setRotation("Kit " .. n, vec3(-90, i * 47, 0))
            end
        end
        for _, x in ipairs({ r[1] + 0.05, r[2] - 0.05 }) do -- warning strips part way down
            plain(x, -2.2, cz, 0.06, 0.08, d - 0.6, "metal_red", vec3(3.0, 0.25, 0.12))
        end
    end

    for m in pairs(missing) do forge.log("facility_dress: model missing: " .. m) end
    forge.log("facility_dress: " .. n .. " pieces")
end
