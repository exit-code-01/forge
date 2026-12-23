-- cable.lua - the ride through the data cable: how the mind gets to its next body.
-- The tunnel (tools/blender/build_cable.py) stands far below the world; only the camera goes there.
-- CABLE.frame(k, colour, dt) every frame of the ride, k 0..1, colour "amber" (KEEPER carries us)
-- or "blue" (SPARK); CABLE.stop() after it.
CABLE = {}
local C = CABLE

local ORIGIN = { x = 0.0, y = -2400.0, z = 0.0 }
local PIECES = { "cable_sheath", "cable_fibres", "cable_rings", "cable_inlay", "cable_end" }
local JUNCTIONS = { 34.0, 70.0, 106.0, 147.0, 186.0, 222.0 } -- as in build_cable.py
local FROM, TO = 4.0, 255.0 -- metres along the tunnel at k = 0 and k = 1 (the lens is at 262)
local CYCLE = 4.0           -- seconds in which the fibres' light repeats (their metallic, 0..1)
local COLOURS = {
    amber = { x = 4.6, y = 1.55, z = 0.16 },
    blue = { x = 0.22, y = 1.35, z = 5.2 },
}

local clock, spark, riding = 0.0, 0.0, false

local function path(s) -- the same formula as build_cable.py
    return ORIGIN.x + 9 * math.sin(0.021 * s) + 3 * math.sin(0.067 * s + 1.0) - 3 * math.sin(1.0),
           ORIGIN.y + 6 * math.sin(0.027 * s + 0.6) + 2 * math.cos(0.051 * s) - 6 * math.sin(0.6) - 2,
           ORIGIN.z - s
end

-- A point `right` and `up` of the axis at s (the tunnel's slopes are gentle: across is near enough).
local function off(s, right, up)
    local x, y, z = path(s)
    return vec3(x + right, y + up, z)
end

local function smooth(a, b, x)
    local t = math.max(0, math.min(1, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)
end

local function times(c, f) return vec3(c.x * f, c.y * f, c.z * f) end

-- Speed over the ride, as a share of the top speed: out of the dark, flat out, down into the light.
local RISE, FALL, SLOW, LAND = 0.28, 0.24, 0.12, 0.14
local function speed(k)
    if k < RISE then return SLOW + (1 - SLOW) * k / RISE end
    if k > 1 - FALL then return 1 - (1 - LAND) * (k - (1 - FALL)) / FALL end
    return 1.0
end
local function travelled(k) -- its integral from 0
    if k < RISE then return SLOW * k + (1 - SLOW) * k * k / (2 * RISE) end
    local d = RISE * (SLOW + 1) / 2
    if k <= 1 - FALL then return d + (k - RISE) end
    local t = k - (1 - FALL)
    return d + (1 - FALL - RISE) + t - (1 - LAND) * t * t / (2 * FALL)
end
local WHOLE = travelled(1.0)

function C.build()
    if forge.scene.exists(PIECES[1]) then return true end
    for _, m in ipairs(PIECES) do
        if not forge.scene.has_model(m) then return false end
    end
    local at = vec3(ORIGIN.x, ORIGIN.y, ORIGIN.z)
    for _, m in ipairs(PIECES) do
        -- the sheath alone casts shadows: it is what keeps the sun out
        forge.scene.spawn(m, at, vec3(1, 1, 1), vec3(0, 0, 0), "", false, m, { shadow = m == "cable_sheath" })
    end
    -- none of the location's ambient light or haze in here
    forge.render.shade_box("cable", vec3(ORIGIN.x - 30, ORIGIN.y - 30, ORIGIN.z - 280),
                           vec3(ORIGIN.x + 30, ORIGIN.y + 30, ORIGIN.z + 30), 0.0, 1.0)
    return true
end

-- How far off the axis the eye is at s: it swings, and settles before the lens.
local function sway(s)
    local calm = smooth(0, 40, s) * (1 - smooth(215, 248, s))
    return calm * (0.42 * math.sin(s * 0.061 + 0.4) + 0.16 * math.sin(s * 0.143)),
           calm * (0.34 * math.cos(s * 0.047 + 1.1) + 0.13 * math.sin(s * 0.117 + 2.0))
end

function C.frame(k, colour, dt)
    if not C.build() then return end
    k = math.max(0, math.min(1, k))
    dt = dt or 0
    local c = COLOURS[colour] or COLOURS.amber
    riding = true
    clock = clock + dt

    local s = FROM + (TO - FROM) * travelled(k) / WHOLE
    local pace = math.max(0, (speed(k) - SLOW) / (1 - SLOW)) -- 0 slow .. 1 flat out
    local right, up = sway(s)
    local aheadRight, aheadUp = sway(s + 11)
    forge.camera.shot(off(s, right, up), off(s + 11, aheadRight * 0.6, aheadUp * 0.6), 62 + 38 * pace)

    local wake = 0.05 + 0.95 * smooth(0.0, 0.24, k) -- out of the dark
    forge.scene.setMetallic("cable_fibres", (clock / CYCLE + k * 0.25) % 1.0)
    forge.scene.setEmissive("cable_fibres", times(c, wake))
    forge.scene.setEmissive("cable_inlay", times(c, 0.8 * wake))
    local near = smooth(0.45, 1.0, k)
    local hot = 3.0 + 3.0 * near * near -- white-hot, yet the lens' rings still show
    forge.scene.setEmissive("cable_end", vec3(hot * (0.93 + 0.01 * c.x), hot * 0.95, hot * (0.93 + 0.01 * c.z)))

    -- A light that goes with the eye, one that runs away from it, and one waiting at the next junction.
    local a = s * 0.09
    forge.render.light("cable_1", off(s + 5.0, 1.1 * math.cos(a), 1.1 * math.sin(a)), times(c, 4.0 * wake), 14.0)
    local run = 12.0 + (s * 0.55 + clock * 37.0) % 30.0
    forge.render.light("cable_2", off(s + run, -1.3 * math.sin(a), 1.3 * math.cos(a)),
                       times(c, 5.0 * wake * (1 - smooth(32, 42, run))), 14.0)
    local ring = 262.0
    for _, j in ipairs(JUNCTIONS) do
        if j > s - 1.0 then ring = j break end
    end
    if ring < 262.0 then
        forge.render.light("cable_3", off(ring - 2.6, 0.9, 0.7), times(c, 11.0 * wake), 12.0)
    else -- past the last: the lens lights the way in
        forge.render.light("cable_3", off(256.0, 0.0, 2.5), vec3(10, 11, 13), 16.0)
    end

    spark = spark + dt
    if spark > 0.11 and k < 0.9 then
        spark = 0.0
        local t = clock * 17.0 + s
        forge.fx.burst(off(s + 13.0, 1.5 * math.cos(t), 1.5 * math.sin(t * 1.3)), 8, times(c, 1.5))
    end
end

function C.stop()
    if not riding then return end
    riding = false
    for i = 1, 3 do forge.render.clear_light("cable_" .. i) end
end
