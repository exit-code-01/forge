-- title.lua - the name of the game, in light (ADR-040). The lamps of the first room go out one
-- after the other, the last picture tears, and we are in a flooded hall far below it: glowing
-- tubes in metal channels stand over black water. They come on one by one, too much current goes
-- through them, and only KEEP stays. Then its light drains into a cable, runs over the water and
-- up into the back of a glass tube: ours. STORY.begin plays it after New Game; boot.lua goes on
-- from the flash in the tube.
-- Models: tools/blender/build_title.py, tools/gen_far.py (title_cable). The water is
-- mesh.frag's stillWater: it mirrors the word itself, everything else stands below it once more.
local LEAVE = 1.75 -- seconds in the first room before we are down here
TITLE = { seconds = LEAVE + 10.30, running = false }
local T = TITLE
local AT = vec3(0, -300, 0)
local NAME = { "S", "A", "F", "E", "K", "E", "E", "P", "I", "N", "G" }
local WIDE = { S = 0.56, A = 0.60, F = 0.52, E = 0.52, K = 0.54, P = 0.56, I = 0.0, N = 0.58, G = 0.58 }
local GAP = 0.40
local ON = { 1.00, 0.52, 1.36, 0.72, 1.62, 0.05, 1.18, 0.86, 1.76, 0.30, 1.48 } -- when each one lights
local BUILD, SURGE, KEEP = 2.10, 2.75, 3.75 -- too much current comes, breaks through; only the word stays
local DRAIN = { [5] = 5.05, [6] = 5.25, [7] = 5.45, [8] = 5.65 } -- when each letter of KEEP empties
local RUN, IN = 5.25, 9.40 -- the first packet leaves the word; it is in the tube
local LEVEL = -0.42 -- of the water
local WAY = {}
for i, p in ipairs({ { 0.20, 0.10, -0.16 }, { 0.20, -0.30, -0.18 }, { -0.30, -0.37, 0.20 }, { -1.80, -0.37, 1.30 }, { -5.00, -0.37, 2.20 },
                     { -8.80, -0.37, 0.90 }, { -12.20, -0.37, 1.40 }, { -13.30, -0.36, 1.40 }, { -13.38, 0.60, 1.40 }, { -13.38, 2.30, 1.40 },
                     { -13.62, 2.52, 1.40 } }) do WAY[i] = vec3(p[1], p[2], p[3]) end
local PACKETS = 26
local BITS = { 1, 1, 0, 1, 1, 0, 1, 0, 1, 1, 1, 0, 0, 1, 1, 0, 1, 1, 0, 1, 0, 1, 1, 1, 0, 1 }
local POD = vec3(-14.22, -0.42, 1.40)
-- the camera: { time, eye, what it looks at }
local EYE = { { 0.0, vec3(-1.25, 0.10, 9.3), vec3(0, 0.36, 0) }, { 2.75, vec3(-0.35, 0.20, 8.5), vec3(0, 0.38, 0) },
              { 5.0, vec3(0.45, 0.30, 7.2), vec3(0, 0.42, 0) },
              { 6.0, vec3(0.75, 0.10, 3.3), vec3(0.0, -0.12, 0.2) }, { 6.95, vec3(-2.3, 0.14, 3.9), vec3(-3.2, -0.34, 1.7) },
              { 8.15, vec3(-7.6, 0.14, 3.1), vec3(-9.4, -0.33, 0.9) }, { 9.15, vec3(-10.9, 0.50, 3.0), vec3(-13.3, 0.45, 1.4) },
              { 9.75, vec3(-11.9, 1.30, 1.95), vec3(-13.6, 1.72, 1.4) }, { 10.30, vec3(-13.55, 1.50, 1.42), vec3(-14.6, 1.52, 1.4) } }
local MIST, SPARKS = 16, 56
local cold, warm = vec3(2.5, 3.1, 4.0), vec3(11.0, 4.7, 0.7)
local xs, built, seed, clicked, was = {}, false, 11, {}, -1.0
local function dice() seed = (seed * 16807) % 2147483647 return seed / 2147483647 end
local function clamp(x) return math.max(0, math.min(x, 1)) end
local function hum(k) -- the room's air and its music, 1 = as in play: a machine that is not awake hears neither
    if HUM and HUM.amb then forge.audio.set_volume(HUM.amb, 0.30 * k) end
    if HUM and HUM.music then forge.audio.set_volume(HUM.music, 0.22 * k) end
end
T.hum = hum
local function calm() return BOOT ~= nil and BOOT.calm end
local function torn(k) return calm() and 0.0 or k end

-- ---- The water's own clock starts one second before the film, so that nothing happens at 0.
-- What falls into it is rounded to what fits into 8 bits (mesh.frag): the drop falls just there.
local SPAN, REACH_X, REACH_Z = 32.0, 20.0, 12.0
local function bits(k) return math.floor(clamp(k) * 255 + 0.5) end
local function packed(a, b, c) return bits(a) + 256 * bits(b) + 65536 * bits(c) end
local function fallen(x, z, t)
    local a, b, c = x / REACH_X + 0.5, z / REACH_Z + 0.5, (t + 1.0) / SPAN
    return { x = (bits(a) / 255 - 0.5) * REACH_X, z = (bits(b) / 255 - 0.5) * REACH_Z, t = bits(c) / 255 * SPAN - 1.0, code = packed(a, b, c) }
end
-- Drops from the ceiling: the first is heard before there is any light to speak of.
local DROPS = { fallen(-0.95, 5.6, 0.40), fallen(1.15, 3.6, 1.62), fallen(0.10, 5.0, 3.20), fallen(-1.60, 3.3, 4.40),
                fallen(0.40, 1.9, 5.85), fallen(-4.30, 3.1, 7.10), fallen(-9.60, 2.2, 8.60) }
local SPRAY = fallen(0.0, 0.9, SURGE + 0.25)

local function below(y) return 2 * LEVEL - y end
local function there(x, y, z) return vec3(AT.x + x, AT.y + y, AT.z + z) end

local pillars, imaged = {}, true
local function showPillars(on) -- in the water; their edges would crawl through the word's reflection
    if on == imaged then return end
    imaged = on
    for n, p in ipairs(pillars) do
        forge.scene.setPosition("Ti Pillar B" .. n, on and there(p[1], LEVEL - 3.5, p[2]) or vec3(0, -400, 0))
        forge.scene.setPosition("Ti Beam B" .. n, on and there(p[1], below(6.05), p[2]) or vec3(0, -400, 0))
    end
end

local function build()
    built = true
    local none, flat = vec3(0, 0, 0), { shadow = false }
    local spawn = forge.scene.spawn
    local x = 0.0
    for i, l in ipairs(NAME) do xs[i] = x x = x + WIDE[l] + GAP end
    local whole = x - GAP
    for i, l in ipairs(NAME) do
        xs[i] = xs[i] - whole / 2
        spawn("Ti " .. i, there(xs[i], 0, 0), vec3(1, 1, 1), none, "", false, "title_" .. l, flat)
    end
    -- the hall: walls that go on below the water, a roof and its image, pillars into the dark
    spawn("Ti Wall", there(0, 6, -17), vec3(90, 40, 0.4), none, "concrete", false, nil, flat)
    spawn("Ti Side", there(-19, 6, 6), vec3(0.4, 40, 60), none, "concrete", false, nil, flat)
    for i, y in ipairs({ 6.6, below(6.6) }) do
        spawn("Ti Roof " .. i, there(-4, y, 2), vec3(80, 0.4, 60), none, "concrete", false, nil, flat)
    end
    local n = 0
    for _, z in ipairs({ -4.2, -8.8, -13.4 }) do
        for k = -3, 3 do
            n = n + 1
            pillars[n] = { k * 4.4, z }
            for _, b in ipairs({ "", "B" }) do -- (their images only while they are to be seen: showPillars)
                spawn("Ti Pillar " .. b .. n, there(k * 4.4, LEVEL + 3.5 * (b == "" and 1 or -1), z), vec3(0.85, 7.0, 0.85), none, "concrete", false, nil, flat)
                spawn("Ti Beam " .. b .. n, there(k * 4.4, b == "" and 6.05 or below(6.05), z), vec3(1.9, 0.7, 1.9), none, "concrete", false, nil, flat)
            end
        end
    end
    spawn("Ti Water", there(0, LEVEL - 0.2, 0), vec3(70, 0.4, 50), none, "still_water", false, nil, flat)
    spawn("Ti Cable", AT, vec3(1, 1, 1), none, "", false, "title_cable", flat)
    spawn("Ti Cable B", AT, vec3(1, 1, 1), none, "", false, "title_cable_below", flat)
    for _, m in ipairs({ "kit_pod", "kit_pod_glass", "kit_pod_ring" }) do
        local skin = m == "kit_pod_ring" and "metal_orange" or ""
        spawn("Ti " .. m, there(POD.x, POD.y, POD.z), vec3(1, 1, 1), none, skin, false, m, { shadow = false, yaw = 90 })
        spawn("Ti B " .. m, there(POD.x, below(POD.y), POD.z), vec3(1, 1, 1), none, skin, false, m, flat)
        forge.scene.setRotation("Ti B " .. m, vec3(0, 90, 180))
    end
    for i = 1, PACKETS do
        for _, b in ipairs({ "", "B" }) do
            spawn("Ti Packet " .. b .. i, vec3(0, -400, 0), vec3(0.15, 0.15, 0.40), none, "", false, nil, flat)
            forge.scene.setEmissive("Ti Packet " .. b .. i, vec3(15, 6.6, 1.1))
        end
    end
    for i = 1, SPARKS do
        spawn("Ti Spark " .. i, vec3(0, -400, 0), vec3(0.01, 0.01, 0.06), none, "", false, nil, flat)
        spawn("Ti Spark B" .. i, vec3(0, -400, 0), vec3(0.01, 0.01, 0.06), none, "", false, nil, flat)
    end
    spawn("Ti Drop", vec3(0, -400, 0), vec3(0.005, 0.26, 0.005), none, "", false, nil, flat)
    forge.scene.setEmissive("Ti Drop", vec3(0.55, 0.70, 0.95))
    for i = 1, MIST do spawn("Ti Mist " .. i, vec3(0, -400, 0), vec3(1, 1, 1), none, "", false, "fog_puff", flat) end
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
            local a, b, k = WAY[i], WAY[i + 1], clamp(d / LENS[i])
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
    local u = clamp((t - k0[1]) / span)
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
    return there(out.x, out.y, out.z)
end

local heard = {}
local function once(id, t, when, fn) if t >= when and not heard[id] then heard[id] = true fn() end end
local function sound(name, volume, pitch) forge.audio.play("assets/sounds/" .. name .. ".wav", volume, pitch or 1.0) end
local LIGHTS = {}
local function put(id, x, y, z, c, r) LIGHTS[id] = true forge.render.light(id, there(x, y, z), c, r) end
local function out(id) if LIGHTS[id] then LIGHTS[id] = nil forge.render.clear_light(id) end end

-- ---- The first room goes dark: its lamps, and with each whatever glows near it. ----
local room = nil
local OFF = vec3(-90, -90, -90) -- (below 0 a thing's own light is out, mesh.frag)
local function findLamps(eye)
    room = {}
    for i, l in ipairs(FACILITY_LAMPS or {}) do
        if l.p.z > -9.4 then room[#room + 1] = { id = i, p = l.p, things = {}, far = (l.p.x - eye.x) ^ 2 + (l.p.z - eye.z) ^ 2 } end
    end
    table.sort(room, function(a, b) return a.far > b.far end)
    local n = 1
    while #room > 0 and forge.scene.exists("Kit " .. n) do
        local p = forge.scene.getPosition("Kit " .. n)
        if p.z > -9.6 then
            local best, near = nil, 1e9
            for _, l in ipairs(room) do
                local d = (l.p.x - p.x) ^ 2 + (l.p.z - p.z) ^ 2
                if d < near then best, near = l, d end
            end
            best.things[#best.things + 1] = "Kit " .. n
        end
        n = n + 1
    end
end
local function lampAt(l, k) -- k: 1 as it always is, 0 out
    if l.k == k then return end
    l.k = k
    local p, c = VAULT.lampLight(l.id)
    forge.render.light("lamp_" .. l.id, p, c * k, 12.0)
    for _, name in ipairs(l.things) do forge.scene.setEmissive(name, k > 0.5 and vec3(0, 0, 0) or OFF) end
    if l == room[#room] then forge.scene.setEmissive("Plate T", VAULT.glow.metal_orange * k) end -- (it shines by itself)
end
-- Returns how brightly our own tube glows: the last thing to be seen.
local function leave(t, dt)
    local eye, look, fov = STORY.menuEye(dt)
    if not room then findLamps(eye) end
    local alive = 0.0
    for i, l in ipairs(room) do
        local at = 0.12 + 0.86 * ((i - 1) / math.max(#room - 1, 1)) ^ 0.80
        local since = t - at
        local k = since < 0 and 1.0 or since > 0.13 and 0.0 or (since < 0.04 and 0.25 or since < 0.08 and 0.7 or 0.12)
        lampAt(l, k)
        alive = alive + k / #room
        once("lamp" .. i, t, at, function() sound("lamp_out", 0.62, 1.12 - 0.07 * i) end)
    end
    hum(math.min(alive, 1 - clamp(t / 1.4)))
    forge.render.set_light(VAULT.keyLight() * alive)
    local up, down = VAULT.fillLight()
    local rest = 0.05 + 0.95 * alive
    forge.render.set_ambient(up * rest, down * rest)
    -- the last picture holds on, and goes
    local k = clamp((t - 1.18) / (LEAVE - 1.18))
    once("fall", t, 0.95, function() sound("power_down", 0.45, 0.55) end)
    once("tear", t, 1.30, function() if not calm() then sound("tear", 0.5, 0.8) end end)
    forge.render.set_glitch(torn(k <= 0 and 0 or 0.16 + 0.62 * k * k))
    forge.render.set_eye(0, 0, 0, calm() and math.max(1 - k, 0.02) or 1)
    local drop = 0.9 * k * k * k -- and falls
    forge.camera.shot(vec3(eye.x, eye.y - 0.5 * drop, eye.z), vec3(look.x, look.y - drop, look.z), fov)
    local tube = t > 1.0 and (0.75 + 0.25 * math.sin(t * 47)) * (dice() < 0.2 and 0.5 or 1.0) or 1.0
    return tube
end

-- ---- Sparks: short bright strokes that fly, fall, and go out in the water. ----
local sparks, nextSpark = {}, 1
local function spark(t, x, y, z, vx, vy, vz, heat)
    sparks[nextSpark] = { t = t, x = x, y = y, z = z, vx = vx, vy = vy, vz = vz, heat = heat or 1.0, life = 0.7 + 0.8 * dice() }
    nextSpark = nextSpark % SPARKS + 1
end
local function flySparks(t)
    for i = 1, SPARKS do
        local s, a, b = sparks[i], "Ti Spark " .. i, "Ti Spark B" .. i
        if s then
            local k = t - s.t
            local y, vy = s.y + s.vy * k - 4.4 * k * k, s.vy - 8.8 * k
            if y < LEVEL or k > s.life then
                sparks[i] = nil
                forge.scene.setPosition(a, vec3(0, -400, 0))
                forge.scene.setPosition(b, vec3(0, -400, 0))
            else
                local slow = math.exp(-0.5 * k)
                local x, z = s.x + s.vx * k * slow, s.z + s.vz * k * slow
                local flat = math.sqrt(s.vx * s.vx + s.vz * s.vz)
                local pace = math.sqrt(flat * flat + vy * vy)
                local size = vec3(0.0075, 0.0075, 0.015 + 0.020 * pace)
                local yaw, pitch = math.deg(math.atan(s.vx, s.vz)), math.deg(math.atan(vy, flat))
                local e = s.heat * (1 - k / s.life)
                forge.scene.setPosition(a, there(x, y, z))
                forge.scene.setPosition(b, there(x, below(y), z))
                forge.scene.setRotation(a, vec3(-pitch, yaw, 0))
                forge.scene.setRotation(b, vec3(pitch, yaw, 0))
                forge.scene.setScale(a, size)
                forge.scene.setScale(b, size)
                forge.scene.setEmissive(a, vec3(16 * e, 7.5 * e * e, 1.9 * e * e * e))
                forge.scene.setEmissive(b, vec3(16 * e, 7.5 * e * e, 1.9 * e * e * e))
            end
        end
    end
end

local function hall(t)
    forge.render.set_light(vec3(0, 0, 0))
    forge.render.set_ambient(vec3(0.010, 0.012, 0.017), vec3(0.004, 0.004, 0.006))
    local glow = {}
    local bright = { 0.0, 0.0, 0.0 } -- left, middle (KEEP), right: what the lamps in front give
    local rush = clamp((t - BUILD) / (SURGE - BUILD)) -- too much current on its way
    local since = t - SURGE
    for i = 1, #NAME do
        local inner = i >= 5 and i <= 8
        local k, c = 0.0, cold
        local lit = t - ON[i]
        if t < SURGE and lit > 0 then
            k = lit < 0.30 and (dice() < 0.25 + lit * 2.3 and 0.55 + 0.45 * dice() or 0.03) or 0.93 + 0.07 * math.sin(t * 40 + i)
            k = k * (1 + 1.5 * rush * rush) * (1 - 0.28 * rush * dice())
            if not clicked[i] then clicked[i] = true sound("zap", 0.16, 0.7 + 0.6 * dice()) end
        elseif since >= 0 and t < KEEP then
            -- it breaks through, and what is left of it cools in the glass
            local peak = calm() and 1.4 or 3.6
            k = since < 0.09 and peak or 0.0
            if k == 0 then
                k = 0.34 * math.exp(-(since - 0.09) * (2.6 + 0.5 * (i % 3))) * (0.9 + 0.1 * dice())
                c = vec3(4.2, 0.9 + 1.2 * k, 0.25 * k)
            end
        elseif t >= KEEP and inner then
            c = warm
            local own = t - KEEP - 0.05 * (i - 5)
            k = own < 0 and 0 or math.min(own / 0.10, 1.0) * (1 + 0.55 * math.exp(-own * 5)) * (0.94 + 0.06 * math.sin(t * 3.1))
            if t > DRAIN[i] then k = k * math.max(0, 1 - (t - DRAIN[i]) / 0.55) end -- it runs out below
        end
        forge.scene.setEmissive("Ti " .. i, vec3(c.x * k, c.y * k, c.z * k))
        glow[i] = k * (c ~= cold and c ~= warm and 0.6 or 1)
        local g = i <= 4 and 1 or inner and 2 or 3
        bright[g] = bright[g] + k / (g == 1 and 4 or g == 2 and 4 or 3)
    end
    local amber = t >= SURGE + 0.09 and 1 or 0
    -- the water: how bright each letter is, what fell into it, its clock
    local d1, d2
    for i, d in ipairs(DROPS) do
        if t >= d.t then if i % 2 == 1 then d1 = d else d2 = d end end
        once("drop" .. i, t, d.t, function() sound("drop", 0.55 - 0.04 * i, 0.9 + 0.08 * ((i * 3) % 4)) end)
    end
    local function b(i) return (glow[i] or 0) / 4 end
    forge.scene.setEmissive("Ti Water", vec3(packed(b(1), b(2), b(3)), packed(b(4), b(5), b(6)), packed(b(7), b(8), b(9))))
    forge.scene.setTint("Ti Water", vec3(packed(b(10), b(11), amber), d1 and d1.code or 0, d2 and d2.code or 0))
    forge.scene.setRoughness("Ti Water", t >= SURGE and SPRAY.code / 16777216 or 0.0)
    forge.scene.setMetallic("Ti Water", (t + 1.0) / SPAN)
    -- the drop itself, in the last moments of its fall
    local falls = false
    for _, d in ipairs(DROPS) do
        local k = d.t - t
        if k > 0 and k < 0.42 then
            falls = true
            forge.scene.setPosition("Ti Drop", there(d.x, LEVEL + 9.0 * k + 0.14, d.z))
        end
    end
    if not falls then forge.scene.setPosition("Ti Drop", vec3(0, -400, 0)) end

    local front, tall = 0.9, 0.5
    local function white(id, x, k, r)
        if k > 0.004 then put(id, x, tall, front, vec3(1.5 * k, 1.9 * k, 2.5 * k), r) else out(id) end
    end
    if t < SURGE + 0.09 then
        white("ti_l", -3.3, bright[1], 7.5)
        white("ti_r", 3.6, bright[3], 7.5)
        white("ti_k1", 0.2, bright[2], 7.5)
    else
        out("ti_l")
        out("ti_r")
        local k = bright[2] * (t < KEEP and 0.10 or 1)
        put("ti_k1", -0.9, tall, front, vec3(9.0 * k, 3.9 * k, 0.6 * k), 8.5)
        put("ti_k2", 1.3, tall, front, vec3(9.0 * k, 3.9 * k, 0.6 * k), 8.5)
        put("ti_k3", 0.2, 1.3, -2.2, vec3(9.0 * k, 3.9 * k, 0.6 * k), 13.0)
    end
    -- behind the word, so that the pillars stand out against it; the breakthrough shows the whole hall
    local whole = (bright[1] + bright[2] + bright[3]) / 3
    if t < SURGE + 0.09 and whole > 0.01 then put("ti_back", 0.2, 1.6, -2.4, vec3(1.7 * whole, 2.2 * whole, 3.0 * whole), 13.0) else out("ti_back") end
    local blow = since >= 0 and math.min(1, 1.35 * math.exp(-since * 3.6)) * (calm() and 0.25 or 1) or 0.0
    if blow > 0.01 then
        put("ti_blow1", -5.0, 3.6, -5.0, vec3(95 * blow, 112 * blow, 150 * blow), 34.0)
        put("ti_blow2", 6.0, 3.6, -7.5, vec3(80 * blow, 95 * blow, 130 * blow), 34.0)
    else
        out("ti_blow1")
        out("ti_blow2")
    end
    showPillars(blow > 0.03)
    once("sparks", t, SURGE, function()
        for i = 1, 44 do
            local a = (i % #NAME) + 1
            spark(t, xs[a] + 0.5 * dice(), 0.15 + 0.85 * dice(), 0.05, 3.2 * (dice() - 0.5), 0.6 + 2.6 * dice(), 0.4 + 2.6 * dice(), 0.7 + 0.5 * dice())
        end
    end)
    if since > 0.12 and t < KEEP and dice() < 0.20 then -- a late one drops from a broken tube
        local a = 1 + math.floor(dice() * #NAME)
        spark(t, xs[a] + 0.4 * dice(), 0.1 + 0.8 * dice(), 0.05, 0.8 * (dice() - 0.5), 0.4 * dice(), 0.6 * dice(), 0.8)
    end

    -- mist: flat, close above the water, drifting
    for i = 1, MIST do
        local a = i * 2.399
        local lane = i % 4
        local x = ((i * 0.83 + t * (0.10 + 0.05 * (i % 3))) % 14.0) - 7.0
        local w = 4.2 + 1.5 * ((i * 5) % 4)
        local h = 0.13 * w
        forge.scene.setPosition("Ti Mist " .. i, there(x, LEVEL + 0.40 * h + 0.03 * math.sin(a + t * 0.4), -3.0 + 1.45 * lane))
        forge.scene.setScale("Ti Mist " .. i, vec3(w, h, 1))
    end

    -- what was in the word is in the cable now
    local head = LONG * math.max(0, (t - RUN) / (IN - RUN)) ^ 1.12
    for i = 1, PACKETS do
        local d = head - 0.60 * (i - 1)
        if t > RUN and d > 0 and d < LONG and BITS[i] == 1 then
            local at, dir = along(d)
            local pitch, yaw = math.deg(math.asin(math.max(-1, math.min(1, dir.y)))), math.deg(math.atan(dir.x, dir.z))
            forge.scene.setPosition("Ti Packet " .. i, there(at.x, at.y, at.z))
            forge.scene.setRotation("Ti Packet " .. i, vec3(-pitch, yaw, 0))
            forge.scene.setPosition("Ti Packet B" .. i, there(at.x, below(at.y), at.z))
            forge.scene.setRotation("Ti Packet B" .. i, vec3(pitch, yaw, 0))
        else
            forge.scene.setPosition("Ti Packet " .. i, vec3(0, -400, 0))
            forge.scene.setPosition("Ti Packet B" .. i, vec3(0, -400, 0))
        end
    end
    for k = 1, 3 do -- light goes with them, over the water
        local id, d = "ti_run" .. k, math.min(head, LONG) - 0.4 - 2.6 * (k - 1)
        if t > RUN and t < IN + 1.2 and d > 0 then
            local at = along(d)
            local f = (k == 1 and 7.0 or 4.5) + 2.4 * dice()
            put(id, at.x, at.y + 0.30, at.z + 0.1, vec3(f, 0.43 * f, 0.07 * f), 5.5)
        else
            out(id)
        end
    end
    if t > RUN and t < IN and dice() < 0.24 then
        local at = along(math.min(head, LONG) - 0.3)
        for _ = 1, 3 do spark(t, at.x, at.y + 0.08, at.z, 1.8 * (dice() - 0.5), 1.2 + 1.6 * dice(), 1.8 * (dice() - 0.5), 0.8) end
    end
    flySparks(t)

    -- and then in the tube
    local full = clamp((t - IN + 0.35) / 0.6)
    for _, m in ipairs({ "Ti kit_pod_ring", "Ti B kit_pod_ring" }) do forge.scene.setEmissive(m, vec3(9 * full, 3.9 * full, 0.55 * full)) end
    if full > 0 then put("ti_pod", POD.x + 0.1, 1.75, POD.z, vec3(13 * full, 5.6 * full, 0.9 * full), 5.0) else out("ti_pod") end

    once("hum", t, 0.05, function() sound("whine_low", 0.34, 0.45) end)
    once("build", t, SURGE - 0.62, function() sound("surge", 1.0) end)
    once("sizzle", t, SURGE + 0.30, function() sound("sizzle", 0.8) end)
    once("keep", t, KEEP, function() sound("gong", 0.85, 0.42) sound("feed", 0.5, 0.7) end)
    once("drain", t, DRAIN[5], function() sound("power_down", 0.55, 0.7) end)
    once("run", t, RUN, function() sound("whine_mid", 0.35, 0.6) end)
    once("in", t, IN, function() sound("clunk", 0.9, 0.55) sound("power_up", 0.6, 0.5) end)

    -- the eye: it trembles with the current, is hit by the light, and needs a while to see again
    local eye, look = fly(t, 2), fly(t, 3)
    local shake = 0.012 * rush * rush + (since >= 0 and 0.085 * math.exp(-since * 5.5) or 0) + (t >= KEEP and 0.018 * math.exp(-(t - KEEP) * 7) or 0)
    if calm() then shake = shake * 0.25 end
    local sx, sy = shake * math.sin(t * 91), shake * math.sin(t * 117 + 1)
    eye = vec3(eye.x + sx, eye.y + sy, eye.z)
    look = vec3(look.x + 2.2 * sx, look.y - 1.8 * sy, look.z)
    local gain = 1.0
    if since >= 0 and not calm() then gain = since < 0.11 and 1.5 or 1 - 0.52 * math.exp(-(since - 0.11) * 1.5) end
    local dive = clamp((t - 9.86) / 0.44) -- into the light
    gain = gain * (1 + (calm() and 0 or 3) * dive ^ 2)
    if dive > 0 then forge.hud.set_boot({ dark = 0, alpha = 0, clock = t, flash = calm() and 0.35 * dive or dive ^ 2.6 }) end -- (boot.lua takes it over)
    local tear = 0.0
    if t < 0.32 then tear = 0.42 * (1 - t / 0.32) end
    if rush > 0 and since < 0 then tear = 0.10 * rush * rush end
    if since >= 0 and since < 0.38 then tear = 0.52 * (1 - since / 0.38) end
    if t >= KEEP and t < KEEP + 0.12 then tear = 0.12 end
    forge.render.set_glitch(torn(tear))
    forge.render.set_eye(0, 0, 0, gain)
    forge.camera.shot(eye, look, 41 + 9 * clamp((t - 5.1) / 2.0) + 16 * dive * dive)
end

-- One frame. Returns how brightly the tube in the first room glows meanwhile.
function T.film(t)
    if not built then build() end
    if t < was then clicked, heard, sparks, room = {}, {}, {}, room end
    local dt = was >= 0 and t >= was and t - was or 0.0
    was = t
    if t < LEAVE then return leave(t, dt) end
    if room then -- (nobody sees the room now: it may have its light back)
        for _, l in ipairs(room) do lampAt(l, 1.0) end
        room = nil
    end
    hall(t - LEAVE)
    return 0.0
end

-- The hall goes dark for good; the first room gets its own light back.
function T.over()
    T.running = false
    was = -1.0
    hum(1.0)
    forge.hud.set_fade(0.0)
    forge.render.set_glitch(0.0)
    forge.render.set_eye()
    if room then
        for _, l in ipairs(room) do lampAt(l, 1.0) end
        room = nil
    end
    if not built then return end
    for id in pairs(LIGHTS) do forge.render.clear_light(id) end
    LIGHTS = {}
    forge.render.set_light(VAULT.keyLight())
    forge.render.set_ambient(VAULT.fillLight())
end
T.stop = T.over
