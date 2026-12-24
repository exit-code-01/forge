-- assets/scripts/spillway_water.lua - what moves at the dam: the water's clock, its foam, and the
-- turbine hall waking up. Looks only: levels, currents and drowning are spillway.lua's.
-- Included by spillway.lua, which calls WATER.build() with its geometry and WATER.update(dt, m, pp)
-- each frame the player is at the dam (m = SPILLWAY_MEM).
--
-- The mesh shader has no clock. Entities with a running-water material (materials.ini: occlusion
-- 2 or 3) take the time from their metallic, 0..1 in 20 s, and how lively they are from their
-- roughness (engine/shaders/mesh.frag, "Running water").

local W = {}
SPILLWAY_WATER = W

local CYCLE = 20.0
local HUB = vec3(828.0, 0.0, -17.0)
local clock = 0
local flowing = {} -- every entity that wants the time
local pools = {}   -- E's foam rings, raised out of the water while the runner turns

local function tell(name, pace)
    flowing[#flowing + 1] = name
    if pace then forge.scene.setRoughness(name, pace) end
end
local function sheet(name, model, at, pace)
    if not forge.scene.has_model(model) then return false end
    forge.scene.spawn(name, at, vec3(1, 1, 1), vec3(0, 0, 0), "", false, model, { shadow = false })
    tell(name, pace)
    return true
end

-- ---- the hall ------------------------------------------------------------------------------
local PENDANTS = { { 820.5, -21.5 }, { 820.5, -12.5 }, { 833.2, -21.5 }, { 833.2, -12.5 } }
local LENS = 5
local BOARD = vec3(826.0, 1.0, -27.98)
local HALL_LIGHTS = { vec3(816.5, 5.2, -17.0), vec3(826.0, 5.2, -25.0), vec3(832.0, 5.2, -9.0) }

local function buildHall()
    forge.scene.spawn("Spl Gauge Board", BOARD, vec3(1, 1, 1), vec3(0, 0, 0), "", false, "spl_gauge_board")
    forge.scene.spawn("Spl Gauge Board Col", vec3(BOARD.x, 2.1, BOARD.z + 0.15), vec3(0.001, 0.001, 0.001), vec3(2.2, 1.1, 0.16), "metal", false)
    for i = 1, 3 do
        forge.scene.spawn("Spl Needle " .. i, vec3(BOARD.x - 1.35 + 1.35 * (i - 1), BOARD.y + 1.66, BOARD.z + 0.345), vec3(1, 1, 1),
                          vec3(0, 0, 0), "", false, "spl_needle")
    end
    for i = 1, LENS do
        VAULT.box("Spl Board Lamp " .. i, vec3(BOARD.x - 1.0 + 0.5 * (i - 1), BOARD.y + 2.13, BOARD.z + 0.30), vec3(0.09, 0.09, 0.05), "metal_dark", false, false)
    end
    for i, p in ipairs(PENDANTS) do
        forge.scene.spawn("Spl Pendant " .. i, vec3(p[1], 7.0, p[2]), vec3(1, 1, 1), vec3(0, 0, 0), "", false, "spl_pendant")
        forge.scene.spawn("Spl Pendant Bulb " .. i, vec3(p[1], 7.0, p[2]), vec3(1, 1, 1), vec3(0, 0, 0), "", false, "spl_pendant_bulb", { shadow = false })
    end
    if sheet("Spl Foam Wash", "spl_foam_wash", vec3(HUB.x, -0.3, HUB.z), 0.2) then pools[1] = "Spl Foam Wash" end
end

local function smooth(a, b, x)
    local t = math.max(0, math.min(1, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)
end

-- power: 0 stands still .. 1 at full speed. Lamps come on one after the other as it grows.
local shown, wake, flick = nil, 0, 0
local function showHall(power, dt, near)
    wake = wake + dt
    if near and power > 0 then -- the needles never stand quite still
        for i = 1, 3 do
            local want = ({ 0.62, 0.74, 0.52 })[i] * power + 0.015 * math.sin(wake * (5 + i * 2.3)) * power
            forge.scene.setRotation("Spl Needle " .. i, vec3(0, 0, 135 - 270 * want))
        end
    end
    if shown and math.abs(shown - power) < 0.004 then return end
    shown = power
    if power <= 0 then
        for i = 1, 3 do forge.scene.setRotation("Spl Needle " .. i, vec3(0, 0, 135)) end
    end
    for i = 1, LENS do
        local on = smooth(0.12 * i, 0.12 * i + 0.05, power)
        forge.scene.setEmissive("Spl Board Lamp " .. i, i == LENS and vec3(1.9 * on + 0.02, 1.0 * on, 0.1 * on) or vec3(0.15 * on, 1.7 * on + 0.01, 0.35 * on))
    end
    for i = 1, #PENDANTS do
        local on = smooth(0.22 + 0.15 * i, 0.30 + 0.15 * i, power)
        forge.scene.setEmissive("Spl Pendant Bulb " .. i, vec3(9.0, 6.6, 3.6) * on)
    end
    local glow = smooth(0.35, 1.0, power)
    forge.scene.setEmissive("Dress Hall Panes", vec3(1.35, 0.86, 0.38) * glow)
    for i, at in ipairs(HALL_LIGHTS) do
        local on = smooth(0.15 + 0.2 * i, 0.35 + 0.2 * i, power)
        if on > 0 then
            forge.render.light("spl_hall" .. i, at, vec3(27.0, 20.0, 12.0) * on, 17.0)
        else
            forge.render.clear_light("spl_hall" .. i)
        end
    end
    -- the pool: from a mirror to a churn, foam rings rise through the surface
    forge.scene.setRoughness("Spl Water E", 0.03 + 0.44 * smooth(0.1, 1.0, power))
    local up = smooth(0.12, 0.6, power)
    for _, p in ipairs(pools) do forge.scene.setPosition(p, vec3(HUB.x, -0.10 + 0.135 * up, HUB.z)) end
end

local spray = 0
-- omega: degrees a second, top: at full speed
function W.runner(omega, top, dt, pp)
    local power = omega / top
    local dx, dz = pp.x - HUB.x, pp.z - HUB.z
    local near = dx * dx + dz * dz < 45 * 45
    showHall(power, dt, near)
    spray = spray - dt
    if near and power > 0.25 and spray <= 0 then -- the blades throw water off the ring, the way they turn
        spray = 0.10
        local a = math.random() * 6.283
        forge.fx.burst(vec3(HUB.x + math.cos(a) * 2.9, 0.18, HUB.z + math.sin(a) * 2.9), 2, vec3(0.75, 0.95, 1.0))
    end
end
function W.reset() shown = nil end

-- ---- the fall beside the gorge, mist, foam ----------------------------------------------------
-- Mist: soft cards (tools/gen_fog.py) that face the player. at, size, how far they wander, seconds
local MIST = {
    { vec3(789.0, 0.9, -13.4), 3.6, 0.5, 9 }, { vec3(790.2, 0.7, -12.2), 3.0, 0.8, 13 }, { vec3(788.4, 2.1, -14.2), 3.2, 0.4, 11 },
    { vec3(792.4, 0.6, -11.6), 3.4, 1.2, 17 }, { vec3(789.0, 6.0, -27.4), 2.6, 0.3, 8 },
    { vec3(799.0, 1.7, -26.9), 3.4, 0.5, 10 }, { vec3(801.4, 1.5, -26.6), 3.0, 0.7, 14 },
    { vec3(824.0, 5.3, -33.0), 3.8, 0.7, 11 }, { vec3(828.4, 5.1, -32.6), 3.6, 0.8, 9 }, { vec3(826.2, 6.4, -31.6), 3.0, 0.9, 15 }, -- in the shaft
}
local BANKS = { -- far over the reservoir, still
    { vec3(796, 9.6, -124), 58, 5 }, { vec3(816, 10.4, -146), 60, 8 }, { vec3(836, 9.5, -104), 36, 4 },
}
local mist = 0
local function buildFalls()
    sheet("Spl Fall", "spl_fall", vec3(800, 0, 0), 30 / 32)
    sheet("Spl Foam Gorge", "spl_foam_gorge", vec3(800, 0, 0), 9 / 32)
    sheet("Spl Foam Out", "spl_foam_out", vec3(800, 0, 0), 18 / 32)
    sheet("Spl Foam Boil", "spl_foam_boil", vec3(800, 0, 0), 4 / 32)
    sheet("Spl Foam Lake", "spl_foam_lake", vec3(800, 0, 0), 1 / 32)
    if sheet("Spl Breach Slick", "spl_breach_slick", vec3(800, 0, 0), 0.30) then
        forge.scene.setTint("Spl Breach Slick", vec3(0.8, 0.85, 1.0)) -- (as the lake it comes from)
        forge.scene.setEmissive("Spl Breach Slick", vec3(0.002, 0.009, 0.012))
    end
    sheet("Spl Breach Fall", "spl_breach_fall", vec3(800, 0, 0), 29 / 32)
    sheet("Spl Foam Breach", "spl_foam_breach", vec3(800, 0, 0), 12 / 32)
    sheet("Spl Foam Sluice", "spl_foam_sluice", vec3(800, 0, 0), 1 / 32)
    sheet("Spl Foam Hall", "spl_foam_hall", vec3(800, 0, 0), 1 / 32)
    for i = 1, 3 do sheet("Spl Foam Dock " .. i, "spl_foam_dock", vec3(800, -20, 0), 5 / 32) end
    for i, c in ipairs(MIST) do
        forge.scene.spawn("Spl Mist " .. i, c[1], vec3(c[2], c[2] * 0.8, 1), vec3(0, 0, 0), "", false, "fog_puff", { shadow = false, draw_distance = 70 })
    end
    for i, c in ipairs(BANKS) do
        forge.scene.spawn("Spl Bank " .. i, c[1], vec3(c[2], c[3], 1), vec3(0, 0, 0), "", false, "fog_bank", { shadow = false })
    end
end
local function updateMist(dt, pp)
    mist = mist + dt
    if pp.z < -60 or pp.x < 770 or pp.x > 850 then return end
    for i, c in ipairs(MIST) do
        local at, a = c[1], mist * 6.283 / c[4] + i
        local x, z = at.x + c[3] * math.sin(a), at.z + c[3] * 0.6 * math.cos(a * 0.7)
        forge.scene.setPosition("Spl Mist " .. i, vec3(x, at.y + 0.18 * math.sin(a * 1.3), z))
        forge.scene.setRotation("Spl Mist " .. i, vec3(0, math.deg(math.atan(pp.x - x, pp.z - z)), 0))
    end
end
function W.level(y) -- the sluice chamber's water went up or down: its foam goes with it
    if forge.scene.exists("Spl Foam Sluice") then forge.scene.setPosition("Spl Foam Sluice", vec3(800, y, 0)) end
end
function W.dock(i, x, y, z) -- foam round a dock once it floats
    if forge.scene.exists("Spl Foam Dock " .. i) then
        forge.scene.setPosition("Spl Foam Dock " .. i, vec3(x, y < 0.35 and 0.0 or -20.0, z))
    end
end

-- ---- all of it -------------------------------------------------------------------------------
function W.build()
    tell("Spl Water W", 0.10)
    tell("Spl Water C", 0.5 + 16 / 64) -- 16 repeats of 3 m in 20 s: the 2.4 m/s the crates are carried with
    tell("Spl Water E", 0.03)
    for _, n in ipairs({ "Spl Reservoir", "Spl Reservoir W", "Spl Reservoir E" }) do tell(n, 0.24) end
    tell("Spl Breach Water", 0.42)
    buildHall()
    buildFalls()
end

function W.update(dt, pp)
    clock = (clock + dt / CYCLE) % 1.0
    for _, name in ipairs(flowing) do forge.scene.setMetallic(name, clock) end
    updateMist(dt, pp)
end
