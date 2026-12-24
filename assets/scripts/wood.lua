-- wood.lua - the Hollow Wood (ADR-047): the land itself, its light and mist. What one does there: wood_quests.lua.
WOOD = {}
local W = WOOD
forge.include("assets/scripts/wood_data.lua") -- WOOD_DATA: places, paths, species (generated)
local D = WOOD_DATA
local none = vec3(0, 0, 0)
W.places, W.lamps = D.places, D.lamps

-- Name in the generator -> models near to far, where each ends, and how the copies differ. A better kit takes the
-- place of the first ones as soon as its files are there.
local function species()
    local green, dark = vec3(1.0, 1.0, 1.0), vec3(0.72, 0.80, 0.74)
    local list = {
        fir_a = { kit = "wood_fir_a", old = "srf_tree_tall", near = 30, mid = 78, far = 330, shadow = 60, trunk = 0.30, a = green, b = dark },
        fir_b = { kit = "wood_fir_b", old = "srf_tree_pine_b", near = 30, mid = 78, far = 330, shadow = 60, trunk = 0.26, a = green, b = dark },
        fir_young = { kit = "wood_fir_young", old = "srf_tree_pine_a", near = 24, mid = 55, far = 170, shadow = 40, trunk = 0.12, a = vec3(1.05, 1.08, 0.95), b = dark },
        beech = { kit = "wood_beech", old = "srf_tree_oak", near = 30, mid = 75, far = 280, shadow = 60, trunk = 0.28, a = vec3(1.1, 1.0, 0.75), b = vec3(0.95, 0.85, 0.6) },
        dead = { kit = "wood_dead", old = "srf_tree_dead", near = 32, mid = 80, far = 260, shadow = 60, trunk = 0.22, a = green, b = vec3(0.8, 0.78, 0.76) },
        sapling = { kit = "wood_sapling", old = "srf_bush_a", near = 60, shadow = 25, soft = 0.45, a = green, b = dark },
        fern = { kit = "wood_fern", old = "srf_plant_flat", soft = 0.4, near = 46, shrink = 8, shadow = 14, lean = 0.6, a = vec3(1.0, 1.0, 0.9), b = vec3(0.72, 0.78, 0.55) },
        bush = { kit = "wood_bush", old = "srf_bush_a", soft = 0.55, near = 70, shrink = 6, shadow = 26, lean = 0.3, a = green, b = dark },
        rock_big = { kit = "wood_rock_big", old = "srf_rock_large_a", near = 150, shadow = 50, lean = 0.5, box = { 0.95, 0.6, 0.78, 0, 0.45, 0 }, a = vec3(1, 1, 1), b = vec3(0.75, 0.8, 0.72) },
        rock_small = { kit = "wood_rock_small", old = "srf_stone_small_c", box = { 0.3, 0.22, 0.24, 0, 0.15, 0 }, near = 60, shadow = 18, lean = 0.6, a = vec3(1, 1, 1), b = vec3(0.7, 0.74, 0.66) },
        stump = { kit = "wood_stump", old = "srf_stump_old", near = 80, shadow = 26, lean = 0.2, trunk = 0.35, high = 0.8, a = vec3(1, 1, 1), b = vec3(0.8, 0.8, 0.75) },
        log = { kit = "wood_log", old = "srf_log_large", box = { 2.1, 0.28, 0.27, 0.15, 0.22, 0 }, near = 90, shadow = 30, lean = 0.9, a = vec3(1, 1, 1), b = vec3(0.75, 0.8, 0.7) },
        grass = { kit = "wood_grass", old = "srf_grass_patch_a", near = 34, shrink = 7, lean = 0.8, a = vec3(0.95, 1.0, 0.75), b = vec3(0.70, 0.85, 0.55) },
        weed = { kit = "wood_weed", old = "srf_grass_leafs", soft = 0.3, near = 34, shrink = 7, lean = 0.6, a = vec3(1, 1, 1), b = vec3(0.75, 0.8, 0.6) },
        root = { kit = "wood_root", old = "srf_roots_a", box = { 0.75, 0.5, 0.55, 0, 0.45, -0.2 }, near = 60, shadow = 20, lean = 0.6, a = vec3(1, 1, 1), b = vec3(0.8, 0.85, 0.75) },
    }
    local grow = { fir_a = 2.6, fir_b = 2.2, beech = 1.9, dead = 1.4 } -- the old models are small trees
    local out = {}
    for i, name in ipairs(D.species) do
        local s = list[name]
        local kit = forge.scene.has_model(s.kit)
        local m, u = { kit and s.kit or s.old }, { s.mid and (kit and s.near or s.far) or s.near }
        if kit and s.mid then
            if forge.scene.has_model(s.kit .. "_l1") then m[#m + 1] = s.kit .. "_l1" u[#u + 1] = s.mid end
            if forge.scene.has_model(s.kit .. "_far") then m[#m + 1] = s.kit .. "_far" u[#u + 1] = s.far end
            u[#u] = s.far
        end
        out[i] = { models = m, ["until"] = u, shadow = s.shadow or 0, lean = s.lean or 0, trunk = s.trunk or 0, trunk_high = s.high or 5.0, shrink = s.shrink or 0, tint_a = s.a, tint_b = s.b }
        local b = s.box
        if b then out[i].box, out[i].box_at = vec3(b[1], b[2], b[3]), vec3(b[4], b[5], b[6]) end
        if s.soft then out[i].soft, out[i].soft_radius = name, s.soft end
    end
    return out
end

function W.build() -- some seconds, once: behind the mist of the ride, or a black screen
    if W.built then return true end
    if not forge.world.load({ dir = "assets/worlds/wood", at = D.corner, low = D.low, high = D.high, layers = { "wood_floor", "wood_moss", "wood_path", "wood_rock" },
                              species = species() }) then return false end
    W.built = true
    if W.clearLines then W.clearLines() end
    W.clearPaths()
    if forge.nav then
        forge.nav.build({ x0 = D.corner.x + 70, z0 = D.corner.z + 70, x1 = D.corner.x + 570, z1 = D.corner.z + 580, top = 110, bottom = -25, cell = 1.0 })
        for _, t in ipairs(forge.world.trunks()) do forge.nav.block_circle(t.x, t.y, t.z + 0.15) end
        for _, b in ipairs(forge.world.boxes()) do forge.nav.block_box(b.x, b.z, b.hx, b.hz, b.yaw) end
        forge.nav.finish()
    end
    forge.scene.spawn("Wood Lake", vec3(D.corner.x + 320, D.water, D.corner.z + 610), vec3(640, 0.02, 180), none, "water", false, "", { shadow = false })
    if W.dress then W.dress() end
    forge.log("wood: built")
    return true
end

-- nothing that lies (log, rock, root) across a path or in the way of one of the places
function W.clearPaths()
    local function near(x, z, ax, az, bx, bz)
        local dx, dz = bx - ax, bz - az
        local k = math.max(0, math.min(1, ((x - ax) * dx + (z - az) * dz) / math.max(dx * dx + dz * dz, 1e-6)))
        return (x - ax - dx * k) ^ 2 + (z - az - dz * k) ^ 2
    end
    for _, b in ipairs(forge.world.boxes()) do
        local a = math.rad(b.yaw)
        local hit = false
        for k = -1, 1, 0.25 do -- along its length
            local x, z = b.x + math.cos(a) * b.hx * k, b.z - math.sin(a) * b.hx * k
            for _, path in pairs(D.paths) do
                for i = 2, #path do
                    if near(x, z, path[i - 1][1], path[i - 1][2], path[i][1], path[i][2]) < (b.hz + 0.7) ^ 2 then hit = true end
                end
            end
            if hit then break end
        end
        if hit then forge.world.clear(b.at, 0.05) end
    end
end

function W.y(x, z) return forge.world.height(x, z) or 0 end
function W.stand(p, up) return vec3(p.x, W.y(p.x, p.z) + (up or 1.0), p.z) end

-- ---- light and mist: a pale autumn morning; the mist goes with the lamps ------------------------------------
local shown = nil
function W.dark() local n = 0 for _ in pairs(WOOD_MEM.lamps) do n = n + 1 end return n end
local function mix(a, b, k) return a * (1 - k) + b * k end
-- Three hours of the day; W.hour() says which it is (wood_home.lua), and one goes over into the next.
local HOURS = {
    morning = { key = vec3(5.2, 4.3, 3.1), dir = vec3(0.62, 0.42, 0.52), zenith = vec3(0.20, 0.28, 0.42), horizon = vec3(0.70, 0.68, 0.62), ground = vec3(0.10, 0.11, 0.09),
                up = vec3(0.36, 0.42, 0.48), down = vec3(0.10, 0.10, 0.07), fog = vec3(0.46, 0.49, 0.50), sun = 5.0, thick = 1.0 },
    evening = { key = vec3(2.3, 0.95, 0.34), dir = vec3(-0.80, 0.20, 0.45), zenith = vec3(0.035, 0.055, 0.13), horizon = vec3(0.52, 0.24, 0.13), ground = vec3(0.03, 0.033, 0.027),
                up = vec3(0.085, 0.11, 0.19), down = vec3(0.03, 0.025, 0.025), fog = vec3(0.155, 0.125, 0.145), sun = 5.0, thick = 1.0 },
    night = { key = vec3(0.66, 0.86, 1.32), dir = vec3(0.45, 0.62, -0.50), zenith = vec3(0.012, 0.020, 0.044), horizon = vec3(0.078, 0.100, 0.150), ground = vec3(0.014, 0.018, 0.027),
              up = vec3(0.130, 0.172, 0.275), down = vec3(0.036, 0.046, 0.064), fog = vec3(0.052, 0.068, 0.100), sun = 0.8, thick = 0.80 },
}
local was, goes, turn = "night", "night", 1.0 -- from which hour to which, 0..1
local function mood(k) -- k: 0 all lamps burn .. 1 all dark
    local e = turn * turn * (3 - 2 * turn)
    local A, B = HOURS[was], HOURS[goes]
    local function m(n) return mix(A[n], B[n], e) end
    forge.render.set_light(m("key") * (goes == "night" and 1.0 or 0.75 + 0.45 * k), m("dir"))
    forge.render.set_sky({ zenith = m("zenith"), horizon = m("horizon"), ground = m("ground"), sun_size = 1.6, sun_intensity = m("sun"), sun_halo = 0.5 })
    forge.render.set_ambient(m("up"), m("down"))
    forge.render.set_fog(m("fog"), (0.0075 - 0.0035 * k) * m("thick"))
    local mine = PACK and PACK.wears("lantern") and 0.5 or 1.0 -- (it keeps off whoever carries one)
    forge.render.set_mist((0.050 * (1 - k) + 0.004) * mine * m("thick"), -4.0, 0.16)
    forge.render.set_view_distance(340 + 160 * k)
end
function W.setHour(h, atOnce) -- the light follows in some twelve seconds, or at once
    if h == goes and not atOnce then return end
    was, goes, turn = atOnce and h or goes, h, atOnce and 1.0 or 0.0
    W.moodDue = true
end

LAND.define({ id = "wood",
    inside = function(pp) return pp.x > D.corner.x - 40 and pp.x < D.corner.x + 680 end,
    enter = function()
        W.build()
        forge.world.show(true)
        shown = W.dark() / 3
        W.setHour(W.hour(), true)
        mood(shown)
        if forge.nav then forge.nav.ready = true end
        COMBAT.enter()
        if W.enter then W.enter() end
    end,
    leave = function()
        forge.world.show(false)
        forge.render.set_mist(0, 0, 0.2)
        if forge.nav then forge.nav.ready = false end
        FOES.clear() COMBAT.leave()
        if W.leave then W.leave() end
    end,
    reset = function() if W.reset then W.reset() end end,
    tube = function(from) return W.tube and W.tube(from) end,
    update = function(dt, pp)
        local want = W.dark() / 3
        if math.abs(want - shown) > 0.001 or turn < 1 or W.moodDue then
            W.moodDue = nil
            shown = shown + (want > shown and 1 or -1) * math.min(dt * 0.12, math.abs(want - shown))
            turn = math.min(1, turn + dt * 0.085)
            mood(shown)
        end
        if W.update then W.update(dt, pp) end
    end })

forge.include("assets/scripts/wood_life.lua") -- lamps, machines, people
forge.include("assets/scripts/wood_home.lua") -- the end of the line: coming in, the hall's doors, resting

function W.open(place) -- from the title's test places
    W.build()
    if place == "cabin" then W.comeIn() forge.view.set("third") return end
    if not place then return W.arrive() end
    forge.player.teleport(W.stand(D.places[place or "station"]))
    forge.player.set_yaw(0, 0)
    forge.view.set("third")
end
