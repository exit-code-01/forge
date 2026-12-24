-- story.lua - the scenes the plot hangs on (ADR-039).
STORY = {}
local S = STORY
local AMBER = vec3(6.0, 2.7, 0.45)

-- ---- Behind the title: the first room, seen by someone who is not there. The world stands
-- still in the menus; only the camera moves, and SPARK's lamp breathes. ----
local titleT = 0.0
function S.title(dt)
    titleT = titleT + dt
    local a = 0.16 * math.sin(titleT * 0.11)
    -- the seven tubes, ours alight: from low on the floor, looking back at the wall
    lit = 1.0
    S.update(dt, vec3(0, 1, 0))
    local eye = vec3(-3.0 + 0.5 * math.sin(titleT * 0.07), 0.75 + 0.10 * math.sin(titleT * 0.09), -0.9)
    forge.camera.shot(eye, vec3(-0.9 + 3 * a, 1.62, 6.3), 50)
end
function S.toTitle() -- from wherever the run stood: the first room, in its own light
    VOICE.clear(0.1)
    forge.player.teleport(vec3(0, 1, 5))
    if SURFACE and SURFACE.ownsMood() then SURFACE.leave() end
end
function S.sample() VOICE.clear(0.05) VOICE.say("r0.in", { p = 3 }) end -- first settings: how loud is she?

-- ---- Seven tubes stand on the back wall of the first room; UNIT-7 wakes in the middle one.
-- 1 and 6 are broken, 2 is dark, 4 and 5 still hold someone, 3 is empty and clean (Wren's). ----
local PODS = { { 1, -4.65, "broken" }, { 3, -3.10, "empty" }, { 5, -1.55, "held" }, { 7, 0.0, "ours" },
               { 6, 1.55, "broken" }, { 4, 3.10, "held" }, { 2, 4.65, "dark" } }
local POD_Z = 6.28
local FOG = 22
local fog = { t = nil, puffs = {} }
local lit = 0.0      -- 0..1, the light in our tube
local lingered = 0.0 -- seconds spent near the others
function S.build()
    S.buildAround()
    REBORN.build()
    if S.podsBuilt or not forge.scene.has_model("kit_pod") then return end
    S.podsBuilt = true
    local none = vec3(0, 0, 0)
    for _, d in ipairs(PODS) do
        local k, x, how = d[1], d[2], d[3]
        local at = vec3(x, 0, POD_Z)
        forge.scene.spawn("Pod " .. k, at, vec3(1, 1, 1), none, "", false, "kit_pod")
        forge.scene.spawn("Pod Number " .. k, at, vec3(1, 1, 1), none, "", false, "kit_pod_n" .. k)
        forge.scene.spawn("Pod Ring " .. k, at, vec3(1, 1, 1), none, "metal_orange", false, "kit_pod_ring")
        forge.scene.setEmissive("Pod Ring " .. k, none)
        local glass = how == "broken" and "kit_pod_glass_broken" or "kit_pod_glass"
        forge.scene.spawn("Pod Glass " .. k, vec3(x, (how == "ours" or how == "empty") and -2.42 or 0, POD_Z), vec3(1, 1, 1), none, "", false, glass)
        if how == "held" then
            forge.scene.spawn("Pod Body " .. k, vec3(x, 0.16, POD_Z + 0.05), vec3(1, 1, 1), none, "", false, "kit_unit")
            forge.scene.setRotation("Pod Body " .. k, vec3(0, 180, 0))
            forge.scene.spawn("Pod Mist " .. k, at, vec3(1, 1, 1), none, "", false, "kit_pod_mist")
        end
        -- solid: the back and the foot; a closed one all over
        if how == "ours" or how == "empty" then
            forge.scene.spawn("Pod Back " .. k, vec3(x, 1.4, POD_Z + 0.55), vec3(0.001, 0.001, 0.001), vec3(0.55, 1.4, 0.16), "metal", false)
        else
            forge.scene.spawn("Pod Back " .. k, vec3(x, 1.4, POD_Z), vec3(0.001, 0.001, 0.001), vec3(0.52, 1.4, 0.52), "metal", false)
        end
    end
    for i = 1, FOG do forge.scene.spawn("Fog " .. i, vec3(0, -20, 0), vec3(1, 1, 1), none, "", false, "smoke_puff", { shadow = false }) end
end

-- Fog pours out of our tube, runs along the floor and sinks into it.
local function pour()
    fog.t = 0.0
    for i = 1, FOG do
        local a = ((i * 0.618) % 1 - 0.5) * 2.7
        fog.puffs[i] = { late = 0.055 * i, dir = a, speed = 0.75 + 0.75 * ((i * 7) % 10) / 10, high = 1.5 - 0.16 * (i % 8),
                         size = 1.5 + 0.22 * (i % 6), turn = (i % 2 == 0) and 1 or -1, pace = 8.0 + 0.5 * (i % 5) }
    end
end

function S.update(dt, pp)
    S.updateAround(dt, pp)
    S.updateDam(dt, pp)
    REBORN.update(dt, pp)
    S.updateShafts(dt, pp)
    if not S.podsBuilt then return end
    if fog.t then
        fog.t = fog.t + dt
        -- Each lump is a film of simulated smoke (it swells, tears and thins out by itself) that
        -- falls to the floor and runs away from the tube. Close to the eye it fades: no card shows.
        local eye = CINEMA.active and vec3(0, 1.55, CINEMA.eyeZ or 5.6) or vec3(pp.x, pp.y + 0.65, pp.z)
        for i, f in ipairs(fog.puffs) do
            local t = fog.t - f.late
            local frame = 9 + t * f.pace -- (its first moments are only a ball)
            local at, thick = vec3(0, -20, 0), 0.0
            if t > 0 and frame < 63 then
                local out = f.speed * 2.6 * (1 - math.exp(-t * 0.7))
                local w = f.size * (0.8 + 0.5 * math.min(t / 3.0, 1.0))
                local y = 0.30 * w + (f.high - 0.30 * w) * math.exp(-t * 2.2)
                at = vec3(math.sin(f.dir) * out * 1.25, y, POD_Z - 0.75 - math.cos(f.dir) * out)
                local dx, dy, dz = at.x - eye.x, at.y - eye.y, at.z - eye.z
                local near = math.sqrt(dx * dx + dy * dy + dz * dz)
                thick = 0.62 * math.min(1, t / 0.7) * math.max(0, math.min(1, (near - 0.75) / 1.0))
                forge.scene.setScale("Fog " .. i, vec3(w * f.turn, w, 1))
                forge.scene.setRotation("Fog " .. i, vec3(0, math.deg(math.atan(-dx, -dz)), 0))
                forge.scene.setEmissive("Fog " .. i, vec3(frame, thick, 0))
            end
            forge.scene.setPosition("Fog " .. i, at)
        end
        if fog.t > 11.0 then fog.t = nil end
    end
    local breath = 0.86 + 0.14 * math.sin((VOICE.clock or 0) * 1.7)
    local k = lit * breath
    forge.scene.setEmissive("Pod Ring 7", vec3(4.6 * k, 1.9 * k, 0.28 * k))
    if k > 0.01 and pp.z > -9.0 then
        forge.render.light("pod7", vec3(0, 2.1, POD_Z - 0.15), vec3(6.5 * k, 3.2 * k, 0.8 * k), 4.0)
        forge.render.light("pod4", vec3(3.10, 2.2, POD_Z - 0.55), vec3(0.5, 1.7, 2.3), 2.6)
        forge.render.light("pod5", vec3(-1.55, 2.2, POD_Z - 0.55), vec3(0.5, 1.7, 2.3), 2.6)
    else
        for _, id in ipairs({ "pod7", "pod4", "pod5" }) do forge.render.clear_light(id) end
    end
    if pp.z > 4.4 and pp.z < 8 and math.abs(pp.x) > 1.0 and pp.y < 4 and not CINEMA.active then
        lingered = lingered + dt
        if lingered > 2.2 then VOICE.say("r0.pods", { p = 2, once = true, after = 0.3 }) end
    end
end

-- New Game: the name, and by its cable into our tube, without a seam.
function S.begin()
    S.build()
    if not TITLE or not forge.scene.has_model("title_K") then S.wake() return end
    VOICE.reset()
    TITLE.running = true
    local far = vec3(0, -300, 9)
    CINEMA.play({ bars = 0.0, shots = { { t = TITLE.seconds, from = far, to = far, a = vec3(0, -300, 0) } },
        frame = function(t) TITLE.film(t) end,
        done = function() TITLE.over() S.wake() end })
end

-- ---- Waking up: dark, a hum, what the eye reads while it starts; then misted glass that
-- slides away, fog, and two steps out. ----
local BOOT = { { 0.9, "UNIT 7" }, { 1.5, "POWER|4 %" }, { 2.3, "MOTOR CONTROL|OK" }, { 3.0, "GRAVITY GLOVE|OK" },
               { 3.9, "MEMORY|- - -" }, { 4.7, "OPTICS|STARTING" } }
function S.wake()
    S.build()
    VOICE.reset()
    forge.player.set_yaw(0, 0)
    lit, lingered = 0.0, 0.0
    local talk = VOICE.length("r0.in")
    local speaks = 3.2                       -- she speaks into the dark
    local opens = speaks + talk * 0.62       -- eyes
    local slides = speaks + talk + 1.0       -- glass
    local walks = slides + 1.7
    local inside, standing = vec3(0, 1.60, POD_Z + 0.06), vec3(0, 1.55, 5.0)
    local ahead = vec3(0, 1.45, -6.0)
    local open = { { 0, 0 }, { opens, 0 }, { opens + 0.45, 0.13 }, { opens + 0.8, 0.0 }, { opens + 1.35, 0.0 },
                   { opens + 2.1, 0.40 }, { opens + 2.35, 0.12 }, { opens + 3.2, 1.0 } }
    forge.player.teleport(vec3(0, 1.0, 5.0))
    forge.hud.set_lids(0.0)
    forge.scene.setPosition("Pod Glass 7", vec3(0, 0, POD_Z))
    CINEMA.play({ bars = 0.0,
        shots = {
            { t = walks, from = inside, to = inside, a = vec3(0.10, 1.30, 0), b = ahead, fov = 64, fov2 = 62, sway = 0.004 },
            { t = 1.5, from = inside, to = vec3(0.05, 1.50, 5.62), a = ahead, b = vec3(0.35, 1.30, -4), fov = 62, fov2 = 61, ease = true, sway = 0.004 },
            { t = 1.5, from = vec3(0.05, 1.50, 5.62), to = standing, a = vec3(0.35, 1.30, -4), b = vec3(0, 1.55, -6.0), fov = 61, fov2 = 60, ease = true, sway = 0.0 },
        },
        cues = {
            { at = 0.3, fn = function(sk) if not sk then forge.audio.play("assets/sounds/whine_low.wav", 0.45, 0.5) end end },
            { at = speaks, fn = function(sk) if not sk then VOICE.say("r0.in", { p = 3, once = true }) end end },
            { at = opens - 0.5, fn = function(sk) if not sk then forge.audio.play("assets/sounds/power_up.wav", 0.5, 0.6) end end },
            { at = slides, always = true, fn = function(sk)
                pour()
                if not sk then
                    forge.audio.play("assets/sounds/door_hiss.wav", 1.0, 0.75)
                    forge.audio.play("assets/sounds/clunk.wav", 0.7, 0.6)
                end
            end },
            { at = slides + 0.5, fn = function(sk) if not sk then VOICE.say("r0.step", { p = 3 }) end end },
            { at = walks + 0.55, fn = function(sk) if not sk then forge.audio.play("assets/sounds/step.wav", 0.8, 0.8) end end },
            { at = walks + 1.75, fn = function(sk) if not sk then forge.audio.play("assets/sounds/step.wav", 0.9, 0.85) end end },
        },
        frame = function(t)
            local k = 1.0
            for i = 1, #open - 1 do
                local a, b = open[i], open[i + 1]
                if t >= a[1] and t < b[1] then
                    local u = (t - a[1]) / (b[1] - a[1])
                    k = a[2] + (b[2] - a[2]) * u * u * (3 - 2 * u)
                end
            end
            forge.hud.set_lids(k)
            local rows = {}
            for _, b in ipairs(BOOT) do if t >= b[1] and t < slides + 0.3 then rows[#rows + 1] = b[2] end end
            forge.hud.set_console(rows)
            lit = math.max(0, math.min((t - opens + 0.4) / 1.2, 1))
            local u = math.max(0, math.min((t - slides) / 1.5, 1))
            forge.scene.setPosition("Pod Glass 7", vec3(0, -2.42 * u * u * (3 - 2 * u), POD_Z))
        end,
        done = function()
            forge.hud.set_console({})
            forge.scene.setPosition("Pod Glass 7", vec3(0, -2.42, POD_Z))
            lit = 1.0
            VOICE.markSaid("r0.in")
        end })
end

-- ---- Round the valley: hills in the haze, banks of fog between them, and toward the
-- north-east a far dam that nobody sees until the fog opens. Only there while the player is
-- in the valley (the rail tunnel of the next level runs through the same place). ----
local AIM = math.rad(-40)                       -- bearing of the dam, as in tools/gen_far.py
local ax, az = math.cos(AIM), math.sin(AIM)
local BANKS, GATE = 24, 12
local around = nil   -- placed or not
local parted = 0.0   -- 0..1, how far the fog has opened
local function bank(i)
    if i <= BANKS then
        local a = 2 * math.pi * i / BANKS + 0.13 * (i % 3)
        local r = 112 + 23 * ((i * 5) % 4)
        return vec3(r * math.cos(a), 6 + 5 * (i % 3), r * math.sin(a)), 95 + 9 * (i % 4), 40 + 5 * (i % 3)
    end
    local k = i - BANKS                          -- in front of the dam: these open
    local side = (k % 2 == 0) and 1 or -1
    local row = math.floor((k - 1) / 3)
    local off = ((k - 1) % 3 - 1) * 46 + side * (16 + 105 * parted)
    local r = 176 + 20 * row
    return vec3(r * ax - off * az, 30 + 13 * row - 34 * parted, r * az + off * ax), 104, 62
end
local function placeBanks()
    for i = 1, BANKS + GATE do
        local at, w, h = bank(i)
        forge.scene.setPosition("Far Fog " .. i, around and vec3(400 + at.x, at.y, at.z) or vec3(400, -2000, 0))
        forge.scene.setScale("Far Fog " .. i, vec3(w, h, 1))
        forge.scene.setRotation("Far Fog " .. i, vec3(0, math.deg(math.atan(-at.x, -at.z)), 0))
    end
end
local FAR = { "srf_far_near", "srf_far_mid", "srf_far_dam" }
function S.buildAround()
    if S.aroundBuilt or not forge.scene.has_model("srf_far_mid") then return end
    S.aroundBuilt = true
    local none = vec3(0, 0, 0)
    for _, m in ipairs(FAR) do forge.scene.spawn("Far " .. m, vec3(400, -2000, 0), vec3(1, 1, 1), none, "", false, m, { shadow = false }) end
    for i = 1, BANKS + GATE do forge.scene.spawn("Far Fog " .. i, vec3(400, -2000, 0), vec3(1, 1, 1), none, "", false, "fog_bank", { shadow = false }) end
    forge.scene.spawn("Far Lamp", vec3(400, -2000, 0), vec3(2.6, 2.6, 2.6), none, "", false, nil, { shadow = false })
    forge.scene.spawn("Srf Trunk", vec3(400, 0, 0), vec3(1, 1, 1), none, "", false, "srf_trunk")
    forge.scene.spawn("Srf Big Dish", vec3(401.4, 24.5, -4.3), vec3(0.78, 0.78, 0.78), none, "", false, "srf_dish")
    forge.scene.setRotation("Srf Big Dish", vec3(0, 160, 0))
end
local lampT = 0.0
function S.updateAround(dt, pp)
    if not S.aroundBuilt then return end
    local want = pp.x > 250 and pp.x < 560
    if want ~= around then
        around = want
        for _, m in ipairs(FAR) do forge.scene.setPosition("Far " .. m, vec3(400, want and 0 or -2000, 0)) end
        placeBanks()
    end
    if around and parted > 0 then
        lampT = lampT + dt
        local b = parted * (0.55 + 0.45 * math.sin(lampT * 2.2)) * 16
        forge.scene.setPosition("Far Lamp", vec3(400 + 271 * ax + 31 * az, 78, 271 * az - 31 * ax))
        forge.scene.setEmissive("Far Lamp", vec3(b, 0.42 * b, 0.06 * b))
    end
end

-- ---- KEEPER leaves through the relay: as current. Packets of light run through the trunk
-- cable from the lift house, up a leg of the tower; the dish wakes, searches, locks; the beam
-- opens the fog. The voice drops from sentence to sentence. ----
local PACKETS, ARCS = 44, 12
local BITS = { 1, 1, 0, 1, 0, 0, 1, 1, 1, 0, 1, 0, 1, 1, 0, 0, 1, 0, 1, 1, 1, 1, 0, 1, 0, 1, 1, 0, 1 }
-- (TRUNK in tools/gen_far.py)
local PATH = {}
for _, p in ipairs({ { 1.75, 0.09, 34.2 }, { 1.95, 0.08, 29.0 }, { 1.62, 0.07, 22.5 }, { 1.90, 0.08, 16.0 }, { 1.42, 0.07, 9.4 },
                     { 1.40, 0.08, 4.6 }, { 1.62, 0.10, 1.4 }, { 1.92, 0.35, -0.62 }, { 1.92, 11.9, -0.62 }, { 1.92, 23.6, -0.62 },
                     { 1.95, 24.75, -1.6 }, { 1.75, 24.72, -3.4 } }) do PATH[#PATH + 1] = vec3(400 + p[1], p[2], p[3]) end
local LENS, LONG = {}, 0.0
for i = 1, #PATH - 1 do
    local a, b = PATH[i], PATH[i + 1]
    LENS[i] = math.sqrt((b.x - a.x) ^ 2 + (b.y - a.y) ^ 2 + (b.z - a.z) ^ 2)
    LONG = LONG + LENS[i]
end
local function along(d) -- metres from the lift house: where, and which way it runs
    d = math.max(0, math.min(LONG, d))
    for i = 1, #LENS do
        if d <= LENS[i] or i == #LENS then
            local a, b, k = PATH[i], PATH[i + 1], math.min(d / LENS[i], 1)
            local t = vec3((b.x - a.x) / LENS[i], (b.y - a.y) / LENS[i], (b.z - a.z) / LENS[i])
            return vec3(a.x + (b.x - a.x) * k, a.y + (b.y - a.y) * k, a.z + (b.z - a.z) * k), t
        end
        d = d - LENS[i]
    end
end
local AWAY = vec3(400, -60, 0)
local function current()
    if S.currentBuilt then return end
    S.currentBuilt = true
    local none = vec3(0, 0, 0)
    for i = 1, PACKETS do
        forge.scene.spawn("St Packet " .. i, AWAY, vec3(0.15, 0.15, 0.46), none, "", false, nil, { shadow = false })
        forge.scene.setEmissive("St Packet " .. i, vec3(15, 7.4, 1.5))
    end
    for i = 1, ARCS do
        forge.scene.spawn("St Arc " .. i, AWAY, vec3(0.02, 0.02, 0.3), none, "", false, nil, { shadow = false })
        forge.scene.setEmissive("St Arc " .. i, vec3(20, 14, 7))
    end
    for i, c in ipairs({ vec3(26, 14, 4), vec3(4.5, 1.9, 0.28) }) do
        forge.scene.spawn("St Beam " .. i, AWAY, vec3(1, 1, 1), none, "", false, nil, { shadow = false })
        forge.scene.setEmissive("St Beam " .. i, c)
    end
end

function S.towerAmber() -- what stays behind (also after loading)
    for i = 1, 4 do forge.scene.setEmissive("Srf Tower Strip " .. i, vec3(1.3, 0.55, 0.08)) end
    forge.scene.setEmissive("Srf Beacon", vec3(2.6, 1.1, 0.15))
    forge.render.light("srf_beacon", vec3(400, 31, -3), vec3(2.4, 1.1, 0.2), 10.0)
    forge.scene.setRotation("Srf Big Dish", vec3(0, 310, 0))
    parted = 1.0
    if around then placeBanks() end
end

local rnd = 7
local function dice() rnd = (rnd * 16807) % 2147483647 return rnd / 2147483647 end

function S.escape()
    current()
    VOICE.clear(0.2)
    local L = VOICE.length
    local t1 = 0.6
    local t2 = t1 + L("k.1") + 0.3
    local t3 = t2 + L("k.2") + 0.35
    local t4 = t3 + L("k.3") + 0.4
    local gone = t4 + 1.0                     -- it leaves inside the last sentence
    local stop = math.max(t4 + L("k.4") + 0.8, gone + 5.2)
    local gateAt = LENS[1] + LENS[2] + LENS[3] + LENS[4]
    local passed, sparkT = 0, 0.0
    forge.audio.play("assets/sounds/power_up.wav", 0.8, 0.55)
    CINEMA.play({ bars = 1.0,
        shots = {
            { t = t2, from = vec3(404.9, 0.95, 31.0), to = vec3(404.3, 0.62, 13.0), a = vec3(401.7, 0.35, 28.0), b = vec3(401.6, 0.30, 9.0), fov = 50, fov2 = 46 },
            { t = t3 - t2, from = vec3(405.3, 1.0, 3.8), to = vec3(405.9, 2.4, 4.6), a = vec3(401.9, 1.6, -0.6), b = vec3(401.7, 25.5, -1.6), fov = 56, fov2 = 46, ease = true },
            { t = t4 - t3, from = vec3(394.6, 27.0, 1.8), to = vec3(394.0, 27.6, -0.8), a = vec3(401.3, 26.2, -4.2), b = vec3(401.3, 26.4, -4.3), fov = 48, fov2 = 42 },
            { t = stop - t4, from = vec3(398.6, 30.2, 11.5), to = vec3(396.8, 33.6, 16.5), a = vec3(408, 27.6, -9.0), b = vec3(446, 40.5, -33), fov = 52, fov2 = 54, ease = true },
        },
        cues = {
            { at = t1, fn = function(sk) if not sk then VOICE.say("k.1", { p = 3 }) end end },
            { at = t2, fn = function(sk) if not sk then VOICE.say("k.2", { p = 3 }) forge.audio.play("assets/sounds/whine_low.wav", 0.5, 0.7) end end },
            { at = t3, fn = function(sk) if not sk then VOICE.say("k.3", { p = 3 }) forge.audio.play("assets/sounds/hum_platform.wav", 0.8, 0.7) end end },
            { at = t3 + 1.9, fn = function(sk) if not sk then forge.audio.play("assets/sounds/clunk.wav", 0.8, 0.6) end end },
            { at = t3 + 3.1, fn = function(sk) if not sk then forge.audio.play("assets/sounds/clunk.wav", 1.0, 0.45) end end },
            { at = t4, fn = function(sk) if not sk then VOICE.say("k.4", { p = 3 }) forge.audio.play("assets/sounds/tesla_charge.wav", 0.8, 0.5) end end },
            { at = gone, fn = function(sk)
                if sk then return end
                forge.audio.play("assets/sounds/gong.wav", 1.0, 0.42)
                forge.audio.play("assets/sounds/zap.wav", 1.0, 0.5)
                forge.fx.burst(vec3(402.4, 26.4, -5.2), 90, vec3(4.0, 1.8, 0.3))
            end },
        },
        frame = function(t, dt)
            -- the first packet: at the gate when the first shot ends, at the dish with the second
            local head
            if t < t2 then head = (gateAt + 6) * (math.max(t - 0.15, 0) / (t2 - 0.15)) ^ 0.8
            else head = gateAt + 6 + (LONG + 2 - gateAt) * ((t - t2) / (t3 - 0.3 - t2)) ^ 1.15 end
            for i = 1, PACKETS do
                local d, on = head - 0.72 * i, false
                if d > 0 and d < LONG and BITS[(i - 1) % #BITS + 1] == 1 then
                    local at, dir = along(d)
                    on = true
                    forge.scene.setPosition("St Packet " .. i, at)
                    forge.scene.setRotation("St Packet " .. i, vec3(-math.deg(math.asin(math.max(-1, math.min(1, dir.y)))), math.deg(math.atan(dir.x, dir.z)), 0))
                end
                if not on then forge.scene.setPosition("St Packet " .. i, AWAY) end
            end
            -- crackling round the front of it, then round the dish
            local at = along(math.max(head - 0.7, 0))
            local wide = 0.45
            if t > t3 then at, wide = vec3(401.8, 26.2, -4.7), 1.1 + 0.9 * math.max(0, math.min((t - t3) / (gone - t3), 1)) end
            local alive = (t > 0.4 and t < gone + 0.25)
            for i = 1, ARCS do
                if alive and dice() < 0.55 then
                    forge.scene.setPosition("St Arc " .. i, vec3(at.x + (dice() - 0.5) * wide, at.y + (dice() - 0.35) * wide, at.z + (dice() - 0.5) * wide))
                    forge.scene.setRotation("St Arc " .. i, vec3(dice() * 180, dice() * 360, 0))
                    forge.scene.setScale("St Arc " .. i, vec3(0.016, 0.016, 0.12 + 0.5 * wide * dice()))
                else
                    forge.scene.setPosition("St Arc " .. i, AWAY)
                end
            end
            if alive then
                local b = 5 + 5 * dice()
                forge.render.light("st_orb", vec3(at.x + 0.3, at.y + 0.5, at.z + 0.3), vec3(b, 0.52 * b, 0.14 * b), t > t3 and 14.0 or 7.0)
            else
                forge.render.clear_light("st_orb")
            end
            sparkT = sparkT - dt
            if alive and sparkT <= 0 then
                sparkT = 0.16 + 0.2 * dice()
                forge.fx.burst(at, 5, vec3(4.0, 2.2, 0.7))
                if dice() < 0.5 then forge.audio.play_at("assets/sounds/zap.wav", at, 0.35, 0.9 + 0.5 * dice()) end
            end
            -- a joint on the way flashes when it goes through
            local joint = 0
            for i = 1, #LENS do joint = joint + LENS[i] if i > passed and head > joint and i < #LENS then passed = i forge.fx.burst(PATH[i + 1], 22, vec3(5.0, 2.6, 0.8)) end end
            -- the dish: wakes, looks past, comes back, locks
            local yaw = 160
            local function turn(a, b, from, to) if t >= a then local k = math.min((t - a) / (b - a), 1) yaw = from + (to - from) * k * k * (3 - 2 * k) end end
            turn(t3 + 0.2, t3 + 1.9, 160, 346)
            turn(t3 + 2.2, t3 + 3.1, 346, 310)
            forge.scene.setRotation("Srf Big Dish", vec3(0, yaw, 0))
            if t > t3 - 0.3 then
                local b = (t < gone and 1.5 + 9.0 * math.max(0, (t - t3) / (gone - t3)) or 2.6) * (0.75 + 0.25 * dice())
                forge.scene.setEmissive("Srf Beacon", vec3(b, 0.42 * b, 0.06 * b))
                for i = 1, 4 do forge.scene.setEmissive("Srf Tower Strip " .. i, vec3(0.4 * b, 0.17 * b, 0.02 * b)) end
            end
            -- the beam, and the fog that opens where it went
            local k = t > gone and math.max(0, math.min((t - gone) / 0.10, 1.0, (gone + 2.6 - t) / 1.4)) or 0
            for i = 1, 2 do
                if k > 0 then
                    local w = (i == 1 and 0.30 or 0.95) * k
                    forge.scene.setPosition("St Beam " .. i, vec3(402.2 + 100 * 0.766, 26.4 + 17.6, -5.0 - 100 * 0.643))
                    forge.scene.setRotation("St Beam " .. i, vec3(0, 40, 10))
                    forge.scene.setScale("St Beam " .. i, vec3(203, w, w))
                else
                    forge.scene.setPosition("St Beam " .. i, AWAY)
                end
            end
            if t > gone + 0.15 then
                local u = math.min((t - gone - 0.15) / 3.0, 1)
                parted = 1 - (1 - u) ^ 3
                placeBanks()
            end
        end,
        done = function(skipped)
            for i = 1, PACKETS do forge.scene.setPosition("St Packet " .. i, AWAY) end
            for i = 1, ARCS do forge.scene.setPosition("St Arc " .. i, AWAY) end
            for i = 1, 2 do forge.scene.setPosition("St Beam " .. i, AWAY) end
            forge.render.clear_light("st_orb")
            S.towerAmber()
            if skipped then VOICE.clear(0.2) end
            forge.audio.play("assets/sounds/chirp_sad.wav", 0.6)
            VOICE.say("w.k1", { p = 3, after = 0.9 })
            VOICE.say("w.k2", { p = 3, after = 1.0 + L("w.k1") + 0.5 })
        end })
end

-- ---- At the dam KEEPER is free, and has time. It comments, and asks one to turn round. ----
local dam = { hallT = 0.0, idle = 0.0 }
local function remarks(dt, pp, say)
    local m = SPILLWAY.mem()
    if pp.x > 780 then say("d.in", 2.5) end
    if m.sl and m.sl.latched then say("d.w", 1.0) end
    if SPILLWAY.lodgedCount() >= 1 then say("d.c", 1.4) end
    dam.hallT = (m.hallK or 0) > 0.8 and dam.hallT + dt or 0.0
    if dam.hallT > 1.5 then say("d.e", 0.2) end
    local keys = 0
    for _, id in ipairs({ "sluice", "current", "turbine" }) do if Missions.isDone("crossing", id) then keys = keys + 1 end end
    if keys >= 1 then say("d.k1", 3.0) end
    if keys >= 2 then say("d.k2", 3.0) end
    if m.crownOpen then say("d.out", 4.0) end
end
function S.updateDam(dt, pp)
    if pp.x < 700 or not SPILLWAY or LAND and LAND.at(pp) then dam.hallT = 0.0 return end -- (what lies beyond has words of its own)
    local ride = SPILLWAY.mem().ride
    if ride and ride.phase and ride.phase ~= "idle" and ride.phase ~= "done" then return end
    remarks(dt, pp, function(id, after) VOICE.say(id, { p = 2, once = true, after = after or 0.6, ttl = 25.0 }) end)
end
-- A saved game goes on: what was so before was talked about before.
function S.resumed(pp)
    if SPILLWAY and pp.x >= 700 then remarks(0, vec3(800, pp.y, pp.z), function(id) VOICE.markSaid(id) end) end
end

-- ---- The shafts under Rooms 12 and 13: a lamp on rails goes round and looks after the
-- sleepers. It never stops, and it never looks up. ----
local eyes = { { t = 0.0 }, { t = 31.0 } }
function S.updateShafts(dt, pp)
    if not FACILITY_PITS or pp.x > 200 then return end
    for i, r in ipairs(FACILITY_PITS) do
        local e, cz = eyes[i], (r[3] + r[4]) / 2
        local near = math.abs(pp.z - cz) < 22
        if not e.built and near and forge.scene.has_model("kit_shaft_eye") then
            e.built = true
            forge.scene.spawn("Shaft Eye " .. i, vec3(0, -9, cz), vec3(1, 1, 1), vec3(0, 0, 0), "", false, "kit_shaft_eye", { shadow = false })
            forge.scene.setEmissive("Shaft Eye " .. i, vec3(7, 3.0, 0.4))
        end
        if near and e.built then
            e.t = e.t + dt
            -- along one long wall, a row down, back along the other; eight rows, then up again
            local w, lap = r[2] - r[1] - 1.6, 9.0
            local leg = math.floor(e.t / lap)
            local k = (e.t % lap) / lap
            local go = math.min(k / 0.86, 1.0) -- it runs, then changes rows
            local row = 2 + leg % 8
            local side = leg % 2 == 0
            local x = side and r[1] + 0.8 + w * go or r[2] - 0.8 - w * go
            local y = -0.55 - 2.6 * (row + math.max(0, (k - 0.86) / 0.14)) + 1.4
            local z = side and r[3] + 0.95 or r[4] - 0.95
            forge.scene.setPosition("Shaft Eye " .. i, vec3(x, y, z))
            forge.scene.setRotation("Shaft Eye " .. i, vec3(0, side and 180 or 0, 0))
            forge.render.light("shaft_eye" .. i, vec3(x, y, side and z + 0.5 or z - 0.5), vec3(5.0, 2.2, 0.35), 5.5)
            forge.render.light("shaft_glow" .. i, vec3(0, -5.0, cz), vec3(0.5, 1.6, 2.1), 11.0)
            forge.render.light("shaft_deep" .. i, vec3(0, -15.0, cz), vec3(0.5, 1.7, 2.3), 13.0)
            local l = forge.player.look()
            if i == 1 and l.y < -0.5 and pp.y > 0 and pp.z < r[4] + 2.2 and pp.z > r[3] - 2.2 then VOICE.say("r12.pit", { p = 2, once = true, after = 0.5 }) end
        elseif e.built and not near then
            for _, id in ipairs({ "shaft_eye", "shaft_glow", "shaft_deep" }) do forge.render.clear_light(id .. i) end
        end
    end
end
