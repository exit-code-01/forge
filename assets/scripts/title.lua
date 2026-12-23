-- title.lua - the name of the game, in light (ADR-040). Glowing tubes in metal channels stand
-- over wet ground in a dark hall far below the first room. They come on one by one, too much
-- current goes through them, and only KEEP stays. Then its light drains into a cable, runs over
-- the ground and up into the back of a glass tube: ours. STORY.begin plays it after New Game.
-- Models: tools/blender/build_title.py, tools/gen_far.py (title_cable).
TITLE = { seconds = 10.9, running = false }
local T = TITLE
local AT = vec3(0, -300, 0)
local NAME = { "S", "A", "F", "E", "K", "E", "E", "P", "I", "N", "G" }
local WIDE = { S = 0.56, A = 0.60, F = 0.52, E = 0.52, K = 0.54, P = 0.56, I = 0.0, N = 0.58, G = 0.58 }
local GAP = 0.40
local ON = { 1.25, 0.75, 1.55, 0.95, 1.80, 0.55, 1.42, 1.08, 1.92, 0.86, 1.66 } -- when each one lights
local SURGE, KEEP = 2.95, 3.12
local DRAIN = { [5] = 4.55, [6] = 4.75, [7] = 4.95, [8] = 5.15 } -- when each letter of KEEP empties
local RUN, IN = 4.75, 9.35 -- the first packet leaves the word; it is in the tube
local WAY = {}
for i, p in ipairs({ { 0.20, 0.10, -0.16 }, { 0.20, -0.30, -0.18 }, { -0.30, -0.37, 0.20 }, { -1.80, -0.37, 1.30 }, { -5.00, -0.37, 2.20 },
                     { -8.80, -0.37, 0.90 }, { -12.20, -0.37, 1.40 }, { -13.30, -0.36, 1.40 }, { -13.38, 0.60, 1.40 }, { -13.38, 2.30, 1.40 },
                     { -13.62, 2.52, 1.40 } }) do WAY[i] = vec3(p[1], p[2], p[3]) end
local PACKETS = 26
local BITS = { 1, 1, 0, 1, 1, 0, 1, 0, 1, 1, 1, 0, 0, 1, 1, 0, 1, 1, 0, 1, 0, 1, 1, 1, 0, 1 }
local POD = vec3(-14.22, -0.42, 1.40)
-- the camera: { time, eye, what it looks at }
local EYE = { { 0.0, vec3(-1.10, 0.18, 9.4), vec3(0, 0.44, 0) }, { 4.6, vec3(0.35, 0.36, 7.9), vec3(0, 0.44, 0) },
              { 5.7, vec3(0.75, 0.16, 3.3), vec3(0.0, -0.10, 0.2) }, { 6.7, vec3(-2.3, 0.22, 3.9), vec3(-3.2, -0.34, 1.7) },
              { 8.0, vec3(-7.6, 0.20, 3.1), vec3(-9.4, -0.33, 0.9) }, { 9.1, vec3(-10.9, 0.55, 3.0), vec3(-13.3, 0.45, 1.4) },
              { 9.9, vec3(-11.7, 1.35, 1.95), vec3(-13.6, 1.75, 1.4) }, { 10.8, vec3(-13.28, 1.42, 1.40), vec3(-14.6, 1.40, 1.4) } }
local MIST = 16
local cold, warm = vec3(2.5, 3.1, 4.0), vec3(11.0, 4.7, 0.7)
local xs, built, seed, clicked, was = {}, false, 11, {}, 0.0
local function dice() seed = (seed * 16807) % 2147483647 return seed / 2147483647 end

local function build()
    built = true
    local none, flat = vec3(0, 0, 0), { shadow = false }
    local x = 0.0
    for i, l in ipairs(NAME) do xs[i] = x x = x + WIDE[l] + GAP end
    local whole = x - GAP
    for i, l in ipairs(NAME) do
        xs[i] = xs[i] - whole / 2
        forge.scene.spawn("Ti " .. i, vec3(AT.x + xs[i], AT.y, AT.z), vec3(1, 1, 1), none, "", false, "title_" .. l, flat)
    end
    forge.scene.spawn("Ti Wall", vec3(AT.x, AT.y + 6, AT.z - 5.5), vec3(60, 40, 0.4), none, "concrete", false, nil, flat)
    forge.scene.spawn("Ti Side", vec3(AT.x - 19, AT.y + 6, AT.z + 6), vec3(0.4, 40, 60), none, "concrete", false, nil, flat)
    forge.scene.spawn("Ti Roof", vec3(AT.x - 4, AT.y + 9, AT.z + 6), vec3(60, 0.4, 60), none, "concrete", false, nil, flat)
    forge.scene.spawn("Ti Ground", vec3(AT.x, AT.y - 0.62, AT.z), vec3(60, 0.4, 40), none, "water", false, nil, flat)
    forge.scene.spawn("Ti Cable", AT, vec3(1, 1, 1), none, "", false, "title_cable", flat)
    local pod = vec3(AT.x + POD.x, AT.y + POD.y, AT.z + POD.z)
    for _, m in ipairs({ "kit_pod", "kit_pod_glass", "kit_pod_ring" }) do
        forge.scene.spawn("Ti " .. m, pod, vec3(1, 1, 1), none, m == "kit_pod_ring" and "metal_orange" or "", false, m, { shadow = false, yaw = 90 })
    end
    for i = 1, PACKETS do
        forge.scene.spawn("Ti Packet " .. i, vec3(0, -400, 0), vec3(0.15, 0.15, 0.40), none, "", false, nil, flat)
        forge.scene.setEmissive("Ti Packet " .. i, vec3(15, 6.6, 1.1))
    end
    for i = 1, MIST do forge.scene.spawn("Ti Mist " .. i, vec3(0, -400, 0), vec3(1, 1, 1), none, "", false, "fog_puff", flat) end
end

local LONG, LENS = 0.0, {}
for i = 1, #WAY - 1 do
    local a, b = WAY[i], WAY[i + 1]
    LENS[i] = math.sqrt((b.x - a.x) ^ 2 + (b.y - a.y) ^ 2 + (b.z - a.z) ^ 2)
    LONG = LONG + LENS[i]
end
local function along(d)
    for i = 1, #LENS do
        if d <= LENS[i] or i == #LENS then
            local a, b, k = WAY[i], WAY[i + 1], math.max(0, math.min(d / LENS[i], 1))
            return vec3(a.x + (b.x - a.x) * k, a.y + (b.y - a.y) * k, a.z + (b.z - a.z) * k), vec3((b.x - a.x) / LENS[i], (b.y - a.y) / LENS[i], (b.z - a.z) / LENS[i])
        end
        d = d - LENS[i]
    end
end
-- A smooth way through the keys of EYE (cubic, with the speed of the neighbours at each).
local function fly(t, what)
    local n = #EYE
    local i = 1
    while i < n - 1 and t >= EYE[i + 1][1] do i = i + 1 end
    local k0, k1 = EYE[i], EYE[i + 1]
    local span = k1[1] - k0[1]
    local u = math.max(0, math.min((t - k0[1]) / span, 1))
    local function slope(j, axis)
        if j == 1 or j == n then return 0.0 end
        return (EYE[j + 1][what][axis] - EYE[j - 1][what][axis]) / (EYE[j + 1][1] - EYE[j - 1][1])
    end
    local out = {}
    for _, axis in ipairs({ "x", "y", "z" }) do
        local p0, p1, m0, m1 = k0[what][axis], k1[what][axis], slope(i, axis) * span, slope(i + 1, axis) * span
        local u2, u3 = u * u, u * u * u
        out[axis] = (2 * u3 - 3 * u2 + 1) * p0 + (u3 - 2 * u2 + u) * m0 + (-2 * u3 + 3 * u2) * p1 + (u3 - u2) * m1
    end
    return vec3(AT.x + out.x, AT.y + out.y, AT.z + out.z)
end

local heard = {}
local function once(id, t, when, fn) if t >= when and not heard[id] then heard[id] = true fn() end end

local function put(id, x, y, z, c, r) forge.render.light(id, vec3(AT.x + x, AT.y + y, AT.z + z), c, r) end

function T.film(t)
    if not built then build() end
    if t < was then clicked, heard = {}, {} end
    was = t
    forge.render.set_light(vec3(0, 0, 0))
    forge.render.set_ambient(vec3(0.010, 0.012, 0.017), vec3(0.004, 0.004, 0.006))
    local bright = { 0.0, 0.0, 0.0 } -- left, middle (KEEP), right: what the lamps in front give
    for i = 1, #NAME do
        local inner = i >= 5 and i <= 8
        local k, c = 0.0, cold
        local since = t - ON[i]
        if t < SURGE and since > 0 then
            k = since < 0.35 and (dice() < 0.25 + since * 2 and 0.55 + 0.45 * dice() or 0.03) or 0.93 + 0.07 * math.sin(t * 40 + i)
            if not clicked[i] then clicked[i] = true forge.audio.play("assets/sounds/zap.wav", 0.16, 0.7 + 0.6 * dice()) end
        elseif t >= SURGE and t < KEEP then
            k = 3.2 * dice() -- too much
        elseif t >= KEEP and inner then
            c = warm
            k = math.min((t - KEEP) / 0.12, 1.0) * (0.92 + 0.08 * math.sin(t * 3.1))
            if t > DRAIN[i] then k = k * math.max(0, 1 - (t - DRAIN[i]) / 0.55) end -- it runs out below
        end
        forge.scene.setEmissive("Ti " .. i, vec3(c.x * k, c.y * k, c.z * k))
        local g = i <= 4 and 1 or inner and 2 or 3
        bright[g] = bright[g] + k / (g == 1 and 4 or g == 2 and 4 or 3)
    end
    local hot = t >= KEEP
    put("ti_l", -3.3, 0.5, 0.9, vec3(1.5 * bright[1], 1.9 * bright[1], 2.5 * bright[1]), 7.0)
    put("ti_r", 3.6, 0.5, 0.9, vec3(1.5 * bright[3], 1.9 * bright[3], 2.5 * bright[3]), 7.0)
    local b = bright[2]
    if hot then
        put("ti_k1", -0.9, 0.5, 0.9, vec3(9.0 * b, 3.9 * b, 0.6 * b), 8.5)
        put("ti_k2", 1.3, 0.5, 0.9, vec3(9.0 * b, 3.9 * b, 0.6 * b), 8.5)
        put("ti_k3", 0.2, 0.9, -2.2, vec3(7.0 * b, 3.0 * b, 0.5 * b), 9.0)
    else
        put("ti_k1", 0.2, 0.5, 0.9, vec3(1.5 * b, 1.9 * b, 2.5 * b), 7.0)
        forge.render.clear_light("ti_k2")
        forge.render.clear_light("ti_k3")
    end
    -- mist behind, between and in front, drifting
    for i = 1, MIST do
        local a = i * 2.399
        local lane = i % 4
        local x = ((i * 0.77 + t * (0.10 + 0.05 * (i % 3))) % 13.0) - 6.5
        local w = 3.4 + 1.3 * ((i * 5) % 4)
        forge.scene.setPosition("Ti Mist " .. i, vec3(AT.x + x, AT.y - 0.15 + 0.35 * math.sin(a), AT.z - 2.8 + 1.35 * lane))
        forge.scene.setScale("Ti Mist " .. i, vec3(w, 0.42 * w, 1))
    end
    -- what was in the word is in the cable now
    local head = LONG * math.max(0, (t - RUN) / (IN - RUN)) ^ 1.12
    for i = 1, PACKETS do
        local d = head - 0.60 * (i - 1)
        if t > RUN and d > 0 and d < LONG and BITS[i] == 1 then
            local at, dir = along(d)
            forge.scene.setPosition("Ti Packet " .. i, vec3(AT.x + at.x, AT.y + at.y, AT.z + at.z))
            forge.scene.setRotation("Ti Packet " .. i, vec3(-math.deg(math.asin(math.max(-1, math.min(1, dir.y)))), math.deg(math.atan(dir.x, dir.z)), 0))
        else
            forge.scene.setPosition("Ti Packet " .. i, vec3(0, -400, 0))
        end
    end
    if t > RUN and t < IN + 1.2 then
        local at = along(math.min(head, LONG) - 0.4)
        local f = 7.0 + 3.0 * dice()
        put("ti_run", at.x, at.y + 0.45, at.z + 0.1, vec3(f, 0.43 * f, 0.07 * f), 5.5)
        if dice() < 0.16 then forge.fx.burst(vec3(AT.x + at.x, AT.y + at.y + 0.05, AT.z + at.z), 3, vec3(4.0, 1.9, 0.4)) end
    else
        forge.render.clear_light("ti_run")
    end
    -- and then in the tube
    local full = math.max(0, math.min((t - IN + 0.35) / 0.7, 1))
    forge.scene.setEmissive("Ti kit_pod_ring", vec3(9 * full, 3.9 * full, 0.55 * full))
    if full > 0 then put("ti_pod", POD.x + 0.1, 1.75, POD.z, vec3(13 * full, 5.6 * full, 0.9 * full), 5.0) else forge.render.clear_light("ti_pod") end
    once("hum", t, 0.05, function() forge.audio.play("assets/sounds/whine_low.wav", 0.40, 0.45) end)
    once("surge", t, SURGE, function() forge.audio.play("assets/sounds/tesla_charge.wav", 0.5, 0.6) forge.audio.play("assets/sounds/gong.wav", 0.85, 0.42) end)
    once("drain", t, DRAIN[5], function() forge.audio.play("assets/sounds/power_down.wav", 0.55, 0.7) end)
    once("run", t, RUN, function() forge.audio.play("assets/sounds/whine_mid.wav", 0.35, 0.6) end)
    once("in", t, IN, function() forge.audio.play("assets/sounds/clunk.wav", 0.9, 0.55) forge.audio.play("assets/sounds/power_up.wav", 0.6, 0.5) end)
    forge.camera.shot(fly(t, 2), fly(t, 3), 41 + 9 * math.max(0, math.min((t - 4.6) / 2.0, 1)))
    forge.hud.set_fade(math.max(math.max(0, 1 - t / 0.45), math.max(0, math.min((t - 10.35) / 0.45, 1))))
end

-- The hall goes dark for good; the first room gets its own light back.
function T.over()
    T.running = false
    forge.hud.set_fade(0.0)
    if not built then return end
    for _, id in ipairs({ "ti_l", "ti_r", "ti_k1", "ti_k2", "ti_k3", "ti_run", "ti_pod" }) do forge.render.clear_light(id) end
    forge.render.set_light(VAULT.keyLight())
    forge.render.set_ambient(VAULT.fillLight())
end
