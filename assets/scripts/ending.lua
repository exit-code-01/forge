-- ending.lua - the cable station at the end of the dam, Bram, and the ride out (ADR-039).
--
-- Included after spillway.lua it puts itself round SPILLWAY's onStart, update, reset and resume; without
-- the include nothing of it exists, and CROSSING has no end. Its steps:
--   wait -> talk -> open (the cabin's door) -> shut -> ride (dusk, mist, forest) -> black -> the wood's own
--   station (wood_home.lua). Without the wood: black -> card -> win. A journey, not a film: it cannot be skipped.
-- One local frame for everything, as in tools/blender/build_station.py: x across the pier, h over the
-- terrace, f the way the cable runs. Half way, in mist where nothing can be seen, the whole line jumps
-- to a place of its own (FAR): what lies round the dam and what lies round the forest never meet.
ENDING = {}
local E = ENDING
local Z, K = SPILLWAY, VAULT

local ORIGIN, YAW = vec3(852.0, 9.0, -36.2), 24.0 -- the pier's middle at the terrace's edge; it points NNW over the lake
local DECK, OVER = 1.6, 4.3                        -- floor of the pier; the cable over any floor
local FAR = vec3(0.0, 6.0, -1500.0)
local GROUND_Y = -14.0                             -- the forest floor under the far line
local CAB = { x = -2.97, f = 3.9 }                 -- the cabin at rest
local WHEEL = { x = -1.52, f = -0.5, r = 1.45 }
local SUPPORT = { { -0.5, 5.9 }, { 42, 11.5 }, { 92, 18.5 }, { 142, 25.0 }, { 195, 29.5 }, { 255, 32.0 } }
local SAG = 0.019
local BRAM = { x = 0.75, f = 2.10 }
local LEVER = { x = -0.09, f = 3.26, from = -24.0, to = 22.0, t0 = 1.20, t1 = 2.27 } -- as in tools/gen_bram.py
local LAMP = { x = -0.55, f = 2.70, h = 6.37 }
local JUMP = 68.0                                  -- metres of ride: everything moves to FAR
local BEGIN_DARK = 22.0                            -- seconds of ride: the lights in the forest start going out

-- What is said: assets/voice/lines.lua, b.* (Bram) and e.* (KEEPER, at the far end).
local TALK = { "b.1", "b.2", "b.3", "b.4", "b.5", "b.6" }
local function line(id)
    VOICE.clear(0.1)
    VOICE.say(id, { p = 3 })
    return VOICE.length(id) + 0.4
end

local rad, sin, cos, min, max = math.rad, math.sin, math.cos, math.min, math.max
local CY, SY = cos(rad(YAW)), sin(rad(YAW))
local NONE, ONE = vec3(0, 0, 0), vec3(1, 1, 1)
local AWAY = vec3(852, -900, 0)
local function clamp(k) return max(0.0, min(1.0, k)) end
local function smooth(a, b, x) local k = clamp((x - a) / (b - a)) return k * k * (3 - 2 * k) end
local function mix(a, b, k) return a + (b - a) * k end
local function mix3(a, b, k) return vec3(mix(a.x, b.x, k), mix(a.y, b.y, k), mix(a.z, b.z, k)) end
local base = ORIGIN -- + FAR after the jump
local function at(x, h, f) return vec3(base.x + CY * x - SY * f, base.y + h, base.z - SY * x - CY * f) end
local function near(x, h, f) return vec3(ORIGIN.x + CY * x - SY * f, ORIGIN.y + h, ORIGIN.z - SY * x - CY * f) end
local function localOf(p) -- of a point of the world: x, h, f
    local dx, dz = p.x - base.x, p.z - base.z
    return CY * dx - SY * dz, p.y - base.y, -SY * dx - CY * dz
end
local function cable(f) -- its height at f
    for i = 1, #SUPPORT - 1 do
        local a, b = SUPPORT[i], SUPPORT[i + 1]
        if f <= b[1] or i == #SUPPORT - 1 then
            local k = (f - a[1]) / (b[1] - a[1])
            return a[2] + (b[2] - a[2]) * k - 4 * SAG * (b[1] - a[1]) * k * (1 - k)
        end
    end
end

local function fresh()
    return {
        phase = "wait", t = 0.0, line = 0, lineT = 0.0, said = {}, nag = 0.0,
        doorK = 0.0, doorWant = 0.0, wheel = 0.0, spin = 0.0, lever = 0.0, drop = 0.0,
        s = 0.0, v = 0.0, a = 0.0, far = false, ptch = 0.0, ptchV = 0.0, roll = 0.0, rollV = 0.0,
        bramYaw = YAW + 180.0, clip = "Idle", clipT = 0.0, idleT = 6.0, inside = 0.0, lampA = 0.0, clock = 0.0, lights = 0, pylon = 1,
    }
end
ENDING_MEM = ENDING_MEM or fresh()
local function M() return ENDING_MEM end
E.mem = M

-- ---- Build, once per process -----------------------------------------------------------
local PYLONS, BANKS = #SUPPORT - 1, 9
local FOREST = {} -- { name, x, h, f, yaw, pitch, roll }
local LIGHTS = { -- x, f, over the ground, size; they go out in this order. The last is the amber one.
    { 92, 330, 15, 0.9 }, { -120, 300, 14, 0.8 }, { 35, 372, 16, 0.9 }, { -58, 268, 13, 0.7 }, { 150, 420, 24, 1.0 }, { -34, 455, 46, 2.8 },
}
local function groundAt(x, z) -- round the middle of the forest; as ground() in tools/gen_forest_far.py
    return 5.5 * sin(x * 0.0131 + 1.0) * cos(z * 0.0113) + 3.4 * sin(x * 0.027 + z * 0.021) + 2.0 * cos(z * 0.047 - x * 0.016)
end
local MIDDLE = nil -- of the forest, in the world: under the line, half way along the ride's second part

-- Solid things: middle x, h, f; half sizes. Boxes, turned with the pier.
local SOLID = {
    { 0.0, 0.70, -2.55, 1.86, 0.90, 2.06 },      -- plinth
    { 0.0, 1.50, 3.15, 1.80, 0.10, 3.65 },       -- planks
    { -2.95, 1.35, -4.20, 1.10, 1.35, 0.06 }, { -2.95, 1.35, -2.20, 1.10, 1.35, 0.06 }, -- the steps' sides
    { -1.74, 2.70, 0.09, 0.05, 1.10, 2.21 }, { -1.74, 2.70, 6.15, 0.05, 1.10, 0.62 },   -- rails, higher than they look
    { 0.0, 2.70, 6.74, 1.80, 1.10, 0.05 }, { 1.76, 2.90, 1.15, 0.06, 1.30, 5.65 }, { 0.0, 2.90, -4.50, 1.85, 1.30, 0.07 },
    { -1.66, 3.00, -1.90, 0.10, 1.40, 0.10 }, { -1.66, 3.00, 0.90, 0.10, 1.40, 0.10 },
    { 0.72, 1.83, -4.16, 0.88, 0.23, 0.26 }, { 1.18, 1.96, -2.85, 0.33, 0.36, 0.36 }, { -1.30, 1.81, -1.45, 0.17, 0.21, 0.17 },
    { -0.09, 2.20, 3.26, 0.16, 0.60, 0.26 },     -- the lever
    { 2.68, 2.40, -3.00, 0.75, 2.50, 0.45 },     -- the counterweight's guides
}
local WALLS = { -- of the cabin, from the middle of its floor; kinematic
    { "Floor", 0.02, -0.11, 0.0, 1.10, 0.11, 1.50 }, { "West", -1.05, 1.15, 0.0, 0.06, 1.15, 1.55 },
    { "Front", 0.0, 1.15, 1.51, 1.08, 1.15, 0.06 }, { "Back", 0.0, 1.15, -1.51, 1.08, 1.15, 0.06 },
    { "East A", 1.05, 1.15, 1.02, 0.06, 1.15, 0.52 }, { "East B", 1.05, 1.15, -1.02, 0.06, 1.15, 0.52 },
    { "Bench", -0.16, 0.22, -1.22, 0.80, 0.22, 0.22 }, { "Door", 1.07, 1.15, 0.0, 0.05, 1.15, 0.52 },
}
local HULL = { "End Cabin", "End Cabin Glass", "End Door", "End Door Glass" }

local function lcg(seed)
    local s = seed
    return function(a, b) s = (s * 1103515245 + 12345) % 2147483648 return a + (b - a) * (s / 2147483648) end
end

local function spawn(name, model, p, opts)
    opts = opts or {}
    opts.yaw = opts.yaw or YAW
    forge.scene.spawn(name, p, ONE, NONE, "", false, model, opts)
end
local function build()
    if ENDING_BUILT or not forge.scene.has_model("end_station") then return end
    ENDING_BUILT = true
    spawn("End Station", "end_station", near(0, 0, 0))
    spawn("End Wheel", "end_wheel", near(WHEEL.x, SUPPORT[1][2], WHEEL.f))
    spawn("End Weight", "end_weight", near(2.68, 4.6, -3.0))
    forge.scene.spawn("End Rope", near(2.68, 5.4, -3.0), vec3(0.024, 1.6, 0.024), NONE, "metal_dark", false)
    spawn("End Lever", "end_lever", near(LEVER.x, DECK + 0.06, LEVER.f))
    spawn("End Lamp", "end_lamp", near(LAMP.x, LAMP.h, LAMP.f), { shadow = false })
    spawn("End Cable", "end_cable", near(0, 0, 0), { shadow = false })
    for i = 1, PYLONS do spawn("End Pylon " .. i, "end_pylon", AWAY, { shadow = false }) end
    for i, m in ipairs({ "end_cabin", "end_cabin_glass", "end_door", "end_door_glass" }) do
        spawn(HULL[i], m, near(CAB.x, DECK, CAB.f), { shadow = (i == 1 or i == 3) })
    end
    for i, b in ipairs(SOLID) do
        forge.scene.spawn("End Solid " .. i, near(b[1], b[2], b[3]), vec3(0.001, 0.001, 0.001), vec3(b[4], b[5], b[6]), "metal", false, nil, { yaw = YAW, shadow = false })
    end
    for i = 1, 7 do
        local h = 0.1 * i
        forge.scene.spawn("End Step " .. i, near(-1.86 - 0.30 * (7 - i) - 0.14, h, -3.2), vec3(0.001, 0.001, 0.001), vec3(0.16, h, 0.95), "metal", false, nil,
                          { yaw = YAW, shadow = false })
    end
    for _, w in ipairs(WALLS) do
        forge.scene.spawn("End Cab " .. w[1], near(CAB.x + w[2], DECK + w[3], CAB.f + w[4]), vec3(0.001, 0.001, 0.001), vec3(w[5], w[6], w[7]), "metal", false,
                          nil, { kinematic = true, yaw = YAW, shadow = false })
    end
    forge.scene.spawn("End Bram", near(BRAM.x, DECK, BRAM.f), ONE, NONE, "", false, "bram_bot", { yaw = YAW + 180 })
    forge.scene.spawn("End Bram Body", near(BRAM.x + 0.05, DECK + 1.2, BRAM.f - 0.1), vec3(0.001, 0.001, 0.001), vec3(0.80, 1.2, 0.55), "metal", false, nil,
                      { yaw = YAW, shadow = false })
    forge.anim.play("End Bram", "Idle", { fade = 0 })
    for i = 1, BANKS do forge.scene.spawn("End Fog " .. i, AWAY, ONE, NONE, "", false, "fog_bank", { shadow = false }) end

    -- the forest: tiles of trees round the line, quarter turns, each leaning with the ground under it
    base = vec3(ORIGIN.x + FAR.x, ORIGIN.y + FAR.y, ORIGIN.z + FAR.z)
    MIDDLE = at(CAB.x, 0, 150)
    base = ORIGIN
    local R = lcg(77)
    local function plant(model, size, x, z)
        local d = size * 0.35
        local gx = (groundAt(x + d, z) - groundAt(x - d, z)) / (2 * d)
        local gz = (groundAt(x, z + d) - groundAt(x, z - d)) / (2 * d)
        local n = #FOREST + 1
        local yaw = 90 * math.floor(R(0, 3.999))
        -- pitch and roll come before the turn (x, then y, then z): put the slope into the tile's own axes
        local c, s = cos(rad(yaw)), sin(rad(yaw))
        local px, pz = gx * c - gz * s, gx * s + gz * c
        local name = "End Wood " .. n
        forge.scene.spawn(name, AWAY, ONE, NONE, "", false, model, { shadow = false })
        FOREST[n] = { name = name, p = vec3(MIDDLE.x + x, GROUND_Y + groundAt(x, z) - 0.6, MIDDLE.z + z),
                      r = vec3(math.deg(math.atan(-pz)) * -1, yaw, 0), lean = px }
    end
    for i = -4, 4 do
        for j = -4, 4 do
            if i * i + j * j <= 8 or math.max(math.abs(i), math.abs(j)) <= 2 then plant(R(0, 1) < 0.5 and "end_wood_a" or "end_wood_b", 48, i * 48, j * 48) end
        end
    end
    for i = -4, 4 do
        for j = -4, 4 do
            local x, z = i * 96, j * 96
            local d2 = i * i + j * j
            if d2 > 2 and d2 <= 13 then plant(R(0, 1) < 0.5 and "end_wood_c" or "end_wood_d", 96, x, z) end
        end
    end
    spawn("End Forest", "end_forest_far", AWAY, { shadow = false, yaw = 0 })
    for i = 1, #LIGHTS do
        local s = LIGHTS[i][4]
        forge.scene.spawn("End Light " .. i, AWAY, vec3(s, s, s), NONE, "", false, "end_spark", { shadow = false })
    end
end

-- ---- Where everything stands -----------------------------------------------------------
local function bram(clip, loop, fade)
    local m = M()
    if m.clip == clip and loop then return end
    if forge.anim.play("End Bram", clip, { loop = loop, fade = fade or 0.35, restart = true }) then m.clip, m.clipT = clip, 0.0 end
end

local function placeLine() -- the cable, the pylons and the mist: once here, once out there
    local m = M()
    base = m.far and vec3(ORIGIN.x + FAR.x, ORIGIN.y + FAR.y, ORIGIN.z + FAR.z) or ORIGIN
    forge.scene.setPosition("End Cable", at(0, 0, 0))
    for i = 1, PYLONS do
        local s = SUPPORT[i + 1]
        forge.scene.setPosition("End Pylon " .. i, (m.far or i <= 3) and at(WHEEL.x, s[2], s[1]) or AWAY)
    end
end
local function placeForest(on)
    for _, t in ipairs(FOREST) do
        forge.scene.setPosition(t.name, on and t.p or AWAY)
        if on then forge.scene.setRotation(t.name, t.r) end
    end
    forge.scene.setPosition("End Forest", on and vec3(MIDDLE.x, GROUND_Y, MIDDLE.z) or AWAY)
    for i, l in ipairs(LIGHTS) do
        local p = AWAY
        if on then
            p = at(CAB.x + l[1], 0, l[2])
            p.y = GROUND_Y + groundAt(p.x - MIDDLE.x, p.z - MIDDLE.z) + l[3]
        end
        l.p = p
        forge.scene.setPosition("End Light " .. i, p)
        local a = i == #LIGHTS
        forge.scene.setEmissive("End Light " .. i, a and vec3(22, 9.2, 1.3) or vec3(9, 8.2, 6.4))
    end
    if not on then forge.render.clear_light("end_amber") end
end

local function placeCabin(dt)
    local m = M()
    local f = CAB.f + m.s
    local top = cable(f)
    local px, pr = rad(m.ptch), rad(m.roll)
    -- it hangs from the cable: the floor swings out under the wheel, not the roof over the floor
    local x, h, ff = CAB.x + OVER * sin(pr), top - OVER * cos(px) * cos(pr), f + OVER * sin(px)
    local p = at(x, h, ff)
    local rot = vec3(m.ptch + m.roll * math.tan(rad(YAW)), YAW, m.roll / CY)
    for i, n in ipairs(HULL) do
        forge.scene.setPosition(n, i > 2 and at(x, h, ff - 1.02 * m.doorK) or p)
        forge.scene.setRotation(n, rot)
    end
    for _, w in ipairs(WALLS) do
        local solid = w[1] ~= "Door" or m.doorK < 0.95
        forge.scene.setPosition("End Cab " .. w[1], solid and at(x + w[2], h + w[3], ff + w[4]) or near(CAB.x, -60, CAB.f))
    end
    local b = m.phase == "wait" and 0.35 or 1.0 - 0.72 * smooth(68, 90, m.s) -- it burns low over the forest
    forge.render.light("end_cab", at(x, h + 2.0, ff + 0.1), vec3(3.6 * b, 2.5 * b, 1.25 * b), 4.2)
    return x, h, ff
end

-- ---- The sky from dusk through mist to night ------------------------------------------------
local DUSK = { fog = vec3(0.56, 0.38, 0.38), d = 0.0034, key = vec3(6.0, 3.5, 2.0), dir = vec3(-0.78, 0.40, 0.48),
               up = vec3(0.34, 0.35, 0.56), down = vec3(0.34, 0.25, 0.20) }
local MIST = { fog = vec3(0.250, 0.225, 0.275), key = vec3(0.5, 0.42, 0.42), up = vec3(0.24, 0.23, 0.30), down = vec3(0.17, 0.15, 0.17) }
local NIGHT = { fog = vec3(0.062, 0.080, 0.118), d = 0.0030, horizon = vec3(0.150, 0.165, 0.200), zenith = vec3(0.007, 0.011, 0.026), key = vec3(0.26, 0.32, 0.50), dir = vec3(0.35, 0.75, -0.50),
                up = vec3(0.085, 0.110, 0.185), down = vec3(0.022, 0.028, 0.042) }
local THICK = 0.115
local function tunnel(open) -- the rail tunnel is a dark box (spillway.lua): haze inside stays black, a hole in the mist
    forge.render.shade_box("spl_tunnel", vec3(630.0, 0.0, 29.9), vec3(756.0, 4.6, 33.1), open, 1.2)
end
local function sky(s)
    local m = M()
    local a, b = smooth(24, 60, s), smooth(66, 90, s)
    local dens = b <= 0 and mix(DUSK.d, THICK, a ^ 3) or THICK * (NIGHT.d / THICK) ^ smooth(72, 98, s)
    local fog = mix3(mix3(DUSK.fog, MIST.fog, a), NIGHT.fog, b)
    if not m.far then
        tunnel(mix(0.05, 1.0, a))
        forge.render.set_light(mix3(DUSK.key, MIST.key, a), DUSK.dir)
        forge.render.set_ambient(mix3(DUSK.up, MIST.up, a), mix3(DUSK.down, MIST.down, a), 1.0)
    else
        forge.render.set_sky({ zenith = NIGHT.zenith, horizon = NIGHT.horizon, ground = vec3(0.008, 0.011, 0.018),
                               sun_size = 0, sun_intensity = 0.5, sun_halo = 0.0 })
        forge.render.set_light(mix3(MIST.key, NIGHT.key, b), NIGHT.dir)
        forge.render.set_ambient(mix3(MIST.up, NIGHT.up, b), mix3(MIST.down, NIGHT.down, b), 1.0)
        forge.render.set_view_distance(760)
    end
    forge.render.set_fog(fog, dens)
end

local HOLLOWS = { -- mist between the trees: x, f, over the ground, wide, tall. The last two stand by the amber light
    { -95, 215, 13, 150, 26 }, { 85, 235, 13, 140, 24 }, { 5, 300, 15, 190, 26 }, { -190, 280, 15, 190, 30 }, { 190, 310, 16, 200, 30 },
    { -52, 436, 30, 120, 44 }, { -14, 474, 38, 150, 56 },
}
local function banks(pp) -- mist lies on the lake; the cards look at whoever looks at them
    local m = M()
    for i = 1, BANKS do
        local row, k = (i - 1) // 3, (i - 1) % 3 - 1
        local p = AWAY
        if not m.far then p = near(CAB.x + k * 34 + 9 * row - 8, 6.0 + 3.0 * row + 2.0 * sin(m.clock * 0.06 + i), 92 + 17 * row) end
        local w, h = 56 + 6 * row, 26 + 7 * row
        if m.far then
            local c = HOLLOWS[i] or HOLLOWS[1]
            p = not HOLLOWS[i] and AWAY or at(CAB.x + c[1] + 4 * sin(m.clock * 0.05 + i), 0, c[2])
            if HOLLOWS[i] then p.y, w, h = GROUND_Y + groundAt(p.x - MIDDLE.x, p.z - MIDDLE.z) + c[3], c[4], c[5] end
        end
        forge.scene.setPosition("End Fog " .. i, p)
        forge.scene.setScale("End Fog " .. i, vec3(w, h, 1))
        forge.scene.setRotation("End Fog " .. i, vec3(0, math.deg(math.atan(pp.x - p.x, pp.z - p.z)), 0))
    end
end

-- ---- The scene, step by step ----------------------------------------------------------------
local function go(phase) local m = M() m.phase, m.t = phase, 0.0 forge.log("ending: " .. phase) end
local function speakOnce(id) local m = M() if not m.said[id] then m.said[id] = true return line(id) end end

local function open(quiet)
    local m = M()
    go("open")
    m.doorWant, m.nag = 1.0, 0.0
    if not quiet then
        forge.audio.play_at("assets/sounds/door_roll.wav", near(CAB.x + 1, 2.6, CAB.f), 0.8, 0.9)
        forge.audio.play_at("assets/sounds/clunk.wav", near(CAB.x + 1, 2.6, CAB.f), 0.5, 1.2)
    end
end
local function nextLine()
    local m = M()
    m.line = m.line + 1
    local id = TALK[m.line]
    if not id then
        bram("Idle", true)
        if Missions.status("crossing") == 1 then Missions.complete("crossing", "caravan") end
        open(false)
        return
    end
    m.lineT = line(id)
    bram((id == "b.4" or id == "b.5") and "Look" or "Talk", id ~= "b.4" and id ~= "b.5")
end

local function onE()
    local m = M()
    if m.phase == "wait" then
        if not Z.mem().crownOpen then return end
        go("talk")
        m.line = 0
        nextLine()
    elseif m.phase == "talk" then nextLine()
    elseif m.phase == "open" then m.nag = 0.0 m.lineT = line("b.7") bram("Talk", true) end
end

local function updateBram(dt, pp)
    local m = M()
    local want, me = YAW + 180.0, near(BRAM.x, DECK, BRAM.f)
    local dx, dz = pp.x - me.x, pp.z - me.z
    local d = math.sqrt(dx * dx + dz * dz)
    if m.phase == "wait" or m.phase == "talk" or m.phase == "open" then
        if d < 14 then want = math.deg(math.atan(dx, dz)) end
    elseif m.phase == "ride" and not m.far and m.clip ~= "Pull" then want = math.deg(math.atan(dx, dz)) end
    local turn = (want - m.bramYaw + 180) % 360 - 180
    local step = 42 * dt
    m.bramYaw = m.bramYaw + max(-step, min(step, turn))
    forge.scene.setRotation("End Bram", vec3(0, m.bramYaw, 0))
    m.clipT = m.clipT + dt
    local t, len = forge.anim.time("End Bram")
    if m.clip ~= "Idle" and m.clip ~= "Talk" and t and len and t >= len - 0.36 then bram("Idle", true) end
    if m.clip == "Talk" and m.phase ~= "talk" then
        m.lineT = m.lineT - dt
        if m.lineT <= 0.3 then bram("Idle", true) end
    end
    if m.clip == "Idle" and (m.phase == "wait" or m.phase == "open") then
        m.idleT = m.idleT - dt
        if m.idleT <= 0 then m.idleT = 15.0 bram("Look", false) end
    end
    local y = rad(m.bramYaw)
    forge.render.light("end_bram", vec3(me.x + 1.15 * sin(y), me.y + 2.0, me.z + 1.15 * cos(y)), vec3(3.4, 2.8, 1.8), 5.0)
end

local function hintText(m)
    if m.phase == "open" then return "The cabin is open" end
    if m.phase == "talk" or m.phase == "wait" then return nil end
    return ""
end

local function keepInside(pp, x, h, f, vf, vh, dt) -- the rider stays in, whatever the physics thinks
    local lx, lh, lf = localOf(pp)
    local dx, dh, df = lx - x, lh - h, lf - f
    if math.abs(dx) > 0.85 or math.abs(df) > 1.30 or dh < 0.55 or dh > 1.9 then
        forge.player.teleport(at(x + max(-0.6, min(0.6, dx)), h + max(0.92, min(1.5, dh)) + vh * dt, f + max(-0.8, min(1.05, df)) + vf * dt))
        return true
    end
end

local function ride(dt, pp)
    local m = M()
    if m.freeze then dt = 0.0 end
    local want = 6.6 * smooth(-0.4, 9.0, m.t)
    local a = max(-1.2, min(1.05, (want - m.v) / max(dt, 0.001)))
    m.v = m.v + a * dt
    m.s = m.s + m.v * dt
    -- it hangs, so it swings: two damped pendulums, pushed by starting, by the pylons' sheaves and by the wind
    local f0 = CAB.f + m.s
    for i = m.pylon, PYLONS do
        if f0 >= SUPPORT[i + 1][1] then
            m.pylon = i + 1
            m.ptchV, m.rollV = m.ptchV - 2.6, m.rollV + 2.2
            forge.audio.play("assets/sounds/clunk.wav", 0.8, 0.6)
            forge.audio.play("assets/sounds/hum_belt.wav", 0.25, 0.8)
            forge.camera.shake(0.10)
        end
    end
    local wind = 0.55 * sin(m.t * 0.83) + 0.35 * sin(m.t * 1.37 + 1.0)
    m.ptchV = m.ptchV + (-2.9 * m.ptch - 0.34 * m.ptchV + a * 3.4 + 0.30 * wind) * dt
    m.rollV = m.rollV + (-2.9 * m.roll - 0.30 * m.rollV + 1.5 * wind + (m.t < 0.5 and 5.0 or 0)) * dt
    m.ptch, m.roll = m.ptch + m.ptchV * dt, m.roll + m.rollV * dt

    if not m.far and m.s >= JUMP then -- nothing to be seen for metres: from here on it is another place
        local lx, lh, lf = localOf(pp)
        m.far = true
        placeLine()
        placeForest(true)
        local slope = (cable(f0 + 1) - cable(f0))
        forge.player.teleport(at(lx, lh + slope * m.v * dt, lf + m.v * dt))
        pp = at(lx, lh, lf)
        forge.log("ending: over the forest")
    end
    local h0 = cable(f0)
    local x, h, f = placeCabin(dt)
    keepInside(pp, x, h, f, m.v, (cable(f0 + 1) - h0) * m.v, dt)
    -- SPARK flies beside it, on the side without pylons
    local dr = K.drone
    dr.station, dr.parkedAt, dr.carrying, dr.deposit = nil, nil, nil, nil
    forge.scene.setPosition(dr.name, at(x - 2.3 + 0.15 * sin(m.t * 0.7), h + 1.55 + 0.12 * sin(m.t * 1.9), f + 0.9 + 0.3 * sin(m.t * 0.43)))
    if HUM.end_line then forge.audio.set_volume(HUM.end_line, 0.42 * clamp(m.v / 6.0) * (1 - smooth(28.0, 32.4, m.t))) end
    if HUM.water then forge.audio.set_volume(HUM.water, 0) end
end

local function forestLights()
    local m = M()
    local n = #LIGHTS
    for i = 1, n - 1 do
        local gone = BEGIN_DARK + (i - 1) * 1.05
        local b = 1.0
        if m.t > gone - 0.5 then b = m.t < gone and ((math.floor(m.t * 14) % 2 == 0) and 0.9 or 0.25) or 0.0 end
        b = b * (0.9 + 0.1 * sin(m.t * 5 + i * 2.1))
        forge.scene.setEmissive("End Light " .. i, vec3(9 * b, 8.2 * b, 6.4 * b))
        if b == 0 then forge.scene.setPosition("End Light " .. i, AWAY) end
    end
    local wake = smooth(BEGIN_DARK + 3.5, BEGIN_DARK + 7.5, m.t)
    local b = (0.62 + 0.38 * sin(m.t * 1.7)) * (0.8 + 2.4 * wake)
    forge.scene.setEmissive("End Light " .. n, vec3(24 * b, 10.0 * b, 1.4 * b))
    local p = LIGHTS[n].p
    forge.render.light("end_amber", vec3(p.x, p.y + 6, p.z), vec3(5200 * b, 2100 * b, 260 * b), 130.0)
end

local function update(dt, pp)
    local m = M()
    if pp.x < 600 then return end
    m.clock = m.clock + dt
    if not m.freeze then m.t = m.t + dt end
    local sm = Z.mem()
    updateBram(dt, pp)

    -- hints: ours over the spillway's
    local h = hintText(m)
    if h and (m.hint ~= h or m.hintSeen ~= sm.hint) then m.hint, m.hintSeen = h, sm.hint forge.hud.set_hint(h) end

    -- the lamp on its chain, the door, the wheel, the weight
    local gust = m.phase == "ride" and 2.2 or 1.0
    m.lampA = 2.4 * gust * sin(m.clock * 1.45) + 0.8 * sin(m.clock * 2.3)
    if not m.far then
        forge.scene.setRotation("End Lamp", vec3(m.lampA, YAW, 1.3 * sin(m.clock * 1.1 + 0.6)))
        forge.render.light("end_lamp", near(LAMP.x, LAMP.h - 0.95, LAMP.f + 0.75 * sin(rad(m.lampA))), vec3(15.0, 9.6, 4.6), 9.5)
        forge.render.light("end_bench", near(0.3, 4.2, -3.0), vec3(3.4, 2.1, 1.0), 5.5)
    end
    banks(pp)
    local dk = m.doorWant - m.doorK
    if dk ~= 0 then
        m.doorK = m.doorK + max(-dt / 1.5, min(dt / 1.5, dk))
        if m.doorK == m.doorWant and m.doorWant == 0 then
            forge.audio.play("assets/sounds/clunk.wav", 0.9, 0.7)
            forge.camera.shake(0.05)
        end
    end
    m.wheel = m.wheel + (m.spin - m.wheel) * min(dt * 0.6, 1)
    if not m.far then
        m.turned = ((m.turned or 0) + m.wheel * dt) % 360
        forge.scene.setRotation("End Wheel", vec3(0, YAW + m.turned, 0))
        forge.scene.setRotation("End Lever", vec3(mix(LEVER.from, LEVER.to, m.lever), YAW, 0))
        local top = 4.6 - 1.3 * m.drop
        forge.scene.setPosition("End Weight", near(2.68, top, -3.0))
        forge.scene.setPosition("End Rope", near(2.68, (top + 6.15) / 2, -3.0))
        forge.scene.setScale("End Rope", vec3(0.024, 6.15 - top, 0.024))
    end

    if m.phase == "talk" then
        m.lineT = m.lineT - dt
        if m.lineT <= 0 then nextLine() end
    elseif m.phase == "open" then
        local lx, lh, lf = localOf(pp)
        local inside = math.abs(lx - CAB.x) < 0.70 and math.abs(lf - CAB.f) < 1.4 and math.abs(lh - DECK - 0.95) < 0.5
        m.inside = inside and m.inside + dt or 0.0
        if not inside then
            m.nag = m.nag + dt
            if m.nag > 22.0 then m.nag = -20.0 m.lineT = line("b.7") bram("Talk", true) end
        end
        if m.inside > 0.55 and m.doorK > 0.98 then
            go("shut")
            m.doorWant = 0.0
            if forge.player.holding() then forge.player.drop() end
            forge.audio.play("assets/sounds/door_roll.wav", 0.8, 0.85)
        end
    elseif m.phase == "shut" then
        if m.t > 1.7 then speakOnce("b.8") end
        if m.t > 3.4 and m.clip ~= "Pull" and not m.pulled then
            m.pulled = true
            m.bramYaw = YAW + 180
            bram("Pull", false, 0.3)
        end
        if m.pulled then
            local t = m.t - 3.4
            m.lever = smooth(LEVER.t0, LEVER.t1, t)
            if t > LEVER.t1 - 0.15 and m.spin == 0 then
                m.spin, m.drop = 160.0, 0.0
                forge.audio.play("assets/sounds/clunk.wav", 1.0, 0.55)
                forge.audio.play("assets/sounds/turbine_start.wav", 0.5, 0.8)
                forge.audio.play("assets/sounds/lift_groan.wav", 0.6, 0.9)
                HUM.end_line = HUM.end_line or forge.audio.loop("assets/sounds/hum_belt.wav", 0.0)
            end
            if t > LEVER.t1 + 0.7 then
                go("ride")
                forge.camera.shake(0.12)
            end
        end
    elseif m.phase == "ride" then
        m.drop = smooth(0, 9, m.t)
        m.spin = 160.0 + 100 * smooth(0, 8, m.t)
        forge.hud.offer_skip(false)
        forge.hud.set_bars(0.42 * smooth(0.4, 2.4, m.t)) -- the task list and the counters are over
        if m.t > 1.6 then speakOnce("b.9") end
        if m.t > 1.5 and not m.waved and m.clip ~= "Pull" then m.waved = true bram("Wave", false, 0.5) end
        ride(dt, pp)
        if m.far then forestLights() end
        if m.t > 24.2 then speakOnce("e.1") end
        if m.t > 29.7 then speakOnce("e.2") end -- (the last of it over black)
        local fade = smooth(28.4, 32.6, m.t)
        if fade > 0 then forge.hud.set_fade(fade) end
        if m.t > (WOOD and not E.stop and 32.8 or 35.8) then go("card") forge.hud.set_fade(1.0) end
    elseif m.phase == "card" then
        ride(dt, pp)
        forge.hud.set_fade(1.0)
        if WOOD and not E.stop then -- the line goes on: in the dark, while she is still speaking, the wood is made ready
            if m.t > 0.3 and not m.made then m.made = true WOOD.build() end
            if m.t > 2.4 then
                go("won") -- (this ride is over, the next one is the end of the same)
                local lx, lh, lf = localOf(forge.player.position())
                local f = CAB.f + m.s
                WOOD.comeIn(vec3(lx - CAB.x, lh - (cable(f) - OVER), lf - f))
            end
            return
        end
        if m.t > 0.6 and not m.carded then
            m.carded = true
            forge.audio.play("assets/sounds/gong.wav", 0.7, 0.5)
            forge.hud.say("", "S A F E K E E P I N G", 2.6)
        end
        if m.t > 3.5 and not m.carded2 then m.carded2 = true forge.hud.say("", "TO BE CONTINUED", 3.8) end
        if m.t > 7.6 or (m.t > 2.6 and forge.input.pressed("space")) then
            go("won")
            forge.hud.set_bars(0.0)
            K.win()
        end
    end
    if m.phase ~= "ride" and m.phase ~= "card" and m.phase ~= "won" then placeCabin(dt) end
    if m.s > 0 then sky(m.s) end
end

-- ---- Round the spillway's own hooks -------------------------------------------------------------
local function still()
    placeLine()
    placeForest(false)
    placeCabin(0)
    M().clip = ""
    bram("Idle", true, 0)
    if HUM.end_line then forge.audio.set_volume(HUM.end_line, 0) end
end

local onStart0, update0, reset0, resume0 = Z.onStart, Z.update, Z.reset, Z.resume
function Z.onStart()
    onStart0()
    build()
    if not ENDING_BUILT then return end
    still()
    Interact.add({ id = "caravan", pos = near(BRAM.x - 0.5, DECK + 1.2, BRAM.f + 0.1), radius = 3.4, body = "End Bram Body",
        prompt = function() return M().phase == "talk" and "E  Next" or "E  Talk" end,
        enabled = function()
            local p = M().phase
            return Z.mem().here and Z.mem().crownOpen and Missions.status("crossing") ~= 0 and (p == "wait" or p == "talk" or p == "open")
        end, use = onE })
end
function Z.update(dt, pp)
    update0(dt, pp)
    if ENDING_BUILT then update(dt, pp) end
end
function Z.reset()
    reset0()
    if M().phase == "ride" or M().phase == "card" then forge.hud.set_bars(0.0) end
    ENDING_MEM = fresh()
    if ENDING_BUILT then still() tunnel(0.05) end
end
function Z.resume(cp)
    resume0(cp)
    if not ENDING_BUILT then return end
    ENDING_MEM = fresh()
    still()
    if Missions.status("crossing") == 2 then open(true) M().doorK = 1.0 end -- he has said it all; the cabin waits
end

-- The same cabin on another line (wood_home.lua): o the middle of that pier at its floor's height less DECK, yaw its
-- direction, f along it, top the cable's height over o. Returns its own frame: at(x, h, f) of its floor.
function E.hang(o, yaw, f, top, ptch, roll, doorK, lamp)
    local c, s = cos(rad(yaw)), sin(rad(yaw))
    local function there(x, h, g) return vec3(o.x + c * x - s * g, o.y + h, o.z - s * x - c * g) end
    local px, pr = rad(ptch), rad(roll)
    local x, h, ff = CAB.x + OVER * sin(pr), top - OVER * cos(px) * cos(pr), f + OVER * sin(px)
    local rot = vec3(ptch + roll * math.tan(rad(yaw)), yaw, roll / c)
    for i, n in ipairs(HULL) do
        forge.scene.setPosition(n, there(x, h, i > 2 and ff - 1.02 * doorK or ff))
        forge.scene.setRotation(n, rot)
    end
    for _, w in ipairs(WALLS) do
        local solid = w[1] ~= "Door" or doorK < 0.95
        forge.scene.setPosition("End Cab " .. w[1], solid and there(x + w[2], h + w[3], ff + w[4]) or near(CAB.x, -60, CAB.f))
        forge.scene.setRotation("End Cab " .. w[1], vec3(0, yaw, 0))
    end
    forge.render.light("end_cab", there(x, h + 2.0, ff + 0.1), vec3(3.6, 2.5, 1.25) * lamp, 4.2)
    return function(a, b, g) return there(x + a, h + b, ff + g) end
end
function E.unhang() -- the cabin back at the dam, or out of the way
    for _, w in ipairs(WALLS) do forge.scene.setRotation("End Cab " .. w[1], vec3(0, YAW, 0)) end
    forge.render.clear_light("end_cab")
    if M().phase ~= "won" then placeCabin(0) return end
    for _, n in ipairs(HULL) do forge.scene.setPosition(n, AWAY) end
    for _, w in ipairs(WALLS) do forge.scene.setPosition("End Cab " .. w[1], near(CAB.x, -60, CAB.f)) end
end
E.CAB, E.DECK, E.OVER = CAB, DECK, OVER

-- For tests: into the cabin and `secs` into the ride at once (freeze: stay there).
function E.rideAt(secs, freeze)
    local m = M()
    m.phase, m.doorK, m.doorWant, m.pulled, m.waved, m.spin, m.lever = "ride", 0.0, 0.0, true, true, 200.0, 1.0
    m.said["b.9"], m.freeze, m.t, m.s, m.v = true, nil, 0.0, 0.0, 0.0
    while m.t < secs do ride(0.02, at(CAB.x, DECK + 0.95, CAB.f + m.s)) m.t = m.t + 0.02 end
    m.freeze = freeze
    forge.player.teleport(at(CAB.x, cable(CAB.f + m.s) - OVER + 0.95, CAB.f + m.s))
end
E.at, E.near, E.NIGHT, E.MIST = at, near, NIGHT, MIST
