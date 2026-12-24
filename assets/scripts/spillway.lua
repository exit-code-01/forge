-- assets/scripts/spillway.lua - Location 3: THE SPILLWAY (ADR-034).
-- Included by scene.lua after surface.lua. Runs on the VAULT kit like the
-- Surface: sockets, doors, crates and checkpoints appended below are real
-- entries in the shared tables.
--
-- After the Surface transmitter, Wren's caravan answers: it is stranded on the
-- far side of an old hydro dam whose gates jammed. The SIGNAL mission now ends
-- by starting CROSSING and opening the rail cart in the relay yard (fade +
-- teleport, like the freight lift). Winning the Spillway ends the run.
--
-- Layout (world x 760..840, z -28..36, plaza top y = 1.0, WATER rest y = 0;
-- north is -z, the dam is the north wall, its crest at y = 9):
--   S: the landing (rail cart) and the plaza
--   NW  THE SLUICE   - a flooded chamber. A counterweight plate by its mouth
--                      opens the sluice in proportion to load (player = 1,
--                      crate = 1; 3 opens it and latches it for 35 s). The
--                      water drops in steps and stepping stones surface; the
--                      key stands at the far end.
--   N   THE CURRENT  - a gorge whose water runs for a drop. Crates thrown in
--                      knock three hanging docks off their hooks: stepping stones
--                      leading UPSTREAM to the key. Crates that slip past the
--                      grate go over the drop and come home.
--   NE  THE TURBINE HALL - dark. SPARK carries the light (send it ahead, F).
--                      A beam, a prism and a receiver restart the runner;
--                      that opens the key's cage.
--   W   the crown winch (three key sockets) and the crown gate: the stairs up
--                      to the dam crest, and 80 m of crest to the caravan.
-- Water is a flat slab and a Lua rule (feet below the surface = the water
-- takes you back to the last checkpoint); currents are forge.player.push and
-- per-frame velocities on props.

local K = VAULT
forge.include("assets/scripts/spillway_dress.lua") -- SPILLWAY_DRESS(K)
forge.include("assets/scripts/spillway_water.lua") -- SPILLWAY_WATER: moving water, the hall waking up

if not (Missions and Interact) then error("spillway.lua needs missions.lua (Missions/Interact)") end
local Z = {} -- published as SPILLWAY at the END of the file (a half-loaded module stays off)

-- ---- Constants ----------------------------------------------------------------
local GY = 1.0   -- dry ground top
local WY = 0.0   -- water at rest
Z.POOL = 4.3     -- and in the shaft behind the broken crest (build_dam.py, gen_dam_water.py)
local FLOW = 2.4 -- the gorge current, m/s toward +z
local HOLD = 35.0 -- seconds the sluice stays open after the plate is left
local LV = { 0.0, -0.7, -1.4, -2.8 } -- water level for load 0, 1, 2, 3
local SLOT_X = 800.0
local SLOT_Z = { -7.75, -10.6, -13.45 } -- the three docks, nearest the lip first: 2.2 m each, gaps of 0.65 m
local DOCK_UP = 2.55                    -- how high they hang before their hook is knocked open
local STRIKER_X = { 2.6, -2.6, 2.6 }    -- the orange plates beside the hooks, in turn right and left of the middle
local MOODY_FAR = 300

local PLATE = vec3(771.0, GY, -2.0)  -- the counterweight (half 1.5)
local PED_W = vec3(774.0, 2.06, -26.0)
local PED_C = vec3(800.0, 2.06, -21.0)
local PED_E = vec3(837.0, 2.06, -17.0)
local MARK = vec3(822.0, 1.03, -25.5) -- where the prism turns the beam south
local EMIT = vec3(814.2, 1.35, -25.5)
local RECV = vec3(822.0, 1.35, -10.4) -- receiver centre; its north face is z = -10.55
local RECV_FACE = -10.55
local CART = vec3(406.2, 0.50, 2.0)   -- the cart in the Surface relay yard (0.46 over the rail, as at the dam)
local STATION = vec3(800.0, 1.50, 31.5) -- the rail cart on the Spillway plaza

-- Mutable state survives a hot reload (globals); resetGame rebuilds it.
local function freshMem()
    return {
        here = false, cartLit = nil, arrived = false,
        ride = { phase = "idle", t = 0, x = STATION.x - 12 },
        sl = { level = 0.0, load = 0, latched = false, hold = 0, beepT = 0, opened = 0, plateY = nil },
        lane = { foamT = 0 }, dock = { {}, {}, {} }, -- dock[i]: nil phase = hanging, "fall", "afloat"
        tb = { on = false, conn = 0, omega = 0, spin = 0, connected = false },
        pinned = {}, crownOpen = false, crownT = 0, crank = 0,
        area = nil, visited = {}, hint = nil,
        noProg = {}, hintLv = {}, progSig = {},
        drownCool = 0, sink = {}, hallK = 0, moodT = 0,
        lampT = 0, splashT = 0,
    }
end
SPILLWAY_MEM = SPILLWAY_MEM or freshMem()
local function M() return SPILLWAY_MEM end
Z.mem = M

-- ---- Mood: dusk. The turbine hall is dark by itself (a shade box, ADR-038): the light
-- of the whole location no longer goes out when the player steps in. -----------------
local DUSK = {
    zenith = vec3(0.14, 0.13, 0.36), horizon = vec3(0.95, 0.50, 0.30), ground = vec3(0.22, 0.15, 0.14),
    sunSize = 3.2, sunInt = 3.6, halo = 0.55,
    fog = vec3(0.56, 0.38, 0.38), fogD = 0.0034, exposure = 1.0, bloom = 0.36,
    key = vec3(6.0, 3.5, 2.0), dir = vec3(-0.78, 0.40, 0.48),
    ambSky = vec3(0.34, 0.35, 0.56), ambGround = vec3(0.34, 0.25, 0.20),
    amb = 0.04, music = 0.14,
}
-- inside: a trace of the dusk, a few emergency lamps, and SPARK's light
local HALL = { min = vec3(814.0, -4.0, -28.0), max = vec3(838.0, 7.0, -7.0), ambient = 0.46, fade = 1.6 }
local HALL_LAMPS = { { 820.0, -27.75, 0 }, { 832.0, -27.75, 0 }, { 818.0, -7.25, 180 }, { 834.0, -7.25, 180 } }

local function applySky()
    forge.render.set_sky({
        zenith = DUSK.zenith, horizon = DUSK.horizon, ground = DUSK.ground,
        sun_size = 0, sun_intensity = DUSK.sunInt, sun_halo = DUSK.halo * 0.15, -- the panorama has the sun
        texture = "sky_dusk", texture_intensity = 1.35, texture_yaw = 157.8, -- its glow on the key light's side
    })
    forge.render.set_exposure(DUSK.exposure)
    forge.render.set_bloom(DUSK.bloom)
    forge.render.set_view_distance(MOODY_FAR)
    if HUM.amb then forge.audio.set_volume(HUM.amb, DUSK.amb) end
    if HUM.music then forge.audio.set_volume(HUM.music, DUSK.music) end
end

local function applyLight()
    forge.render.set_fog(DUSK.fog, DUSK.fogD)
    forge.render.set_light(DUSK.key, DUSK.dir)
    forge.render.set_ambient(DUSK.ambSky, DUSK.ambGround, 1.0)
end

local function applyMoodNow()
    applySky()
    applyLight()
end

-- ---- The line out of the valley ------------------------------------------------------------
-- The rail's height along x at z = CART.z (the same line as in tools/gen_terrain.py and
-- tools/blender/build_outdoor.py): flat over the yard, down the ramp, through the portal, level
-- again in the dark. The stretch LOCK.a .. LOCK.b of that level tunnel is, metre for metre, the
-- dam's tunnel SHIFT metres further on: between two shutters the ride goes from one to the other.
local RAIL = { { 413.5, 0.04 }, { 415.5, -0.21 }, { 430.0, -3.835 }, { 436.0, -4.585 } }
local function railY(x)
    local a = RAIL[1]
    if x <= a[1] then return a[2] end
    for i = 2, #RAIL do
        local b = RAIL[i]
        if x <= b[1] then return a[2] + (b[2] - a[2]) * (x - a[1]) / (b[1] - a[1]) end
        a = b
    end
    return a[2]
end
local SHIFT = 210.0 -- dam x = valley x + SHIFT (a whole number of 6 m segments, so the lamps agree)
local LOCK = { a = 436.0, b = 454.0, close = 438.2, jump = 444.5 }
local GATE_X = 423.6 -- the portal's gate
local function setYardGate(k) -- the gate in the yard's east fence: 0 shut .. 1 slid aside, behind the fence
    local e = k * k * (3 - 2 * k)
    forge.scene.setPosition("Spl Yard Gate", vec3(409.27, 1.36, CART.z + 3.75 * e))
end
local function shadeValley() -- (the engine has four shade boxes: the dam tunnel's one serves both)
    forge.render.shade_box("spl_tunnel", vec3(425.2, -7.0, 0.3), vec3(456.0, -1.0, 3.7), 0.05, 1.2)
end
local function shadeDam() -- (short of the rock round its mouth)
    forge.render.shade_box("spl_tunnel", vec3(630.0, 0.0, 29.9), vec3(756.0, 4.6, 33.1), 0.05, 1.2)
end

-- the shutters: A and B in the valley, C and D at the same places in the dam's tunnel. k = 1 shut.
local SHUTTERS = { A = { LOCK.a, false }, B = { LOCK.b, false }, C = { LOCK.a + SHIFT, true }, D = { LOCK.b + SHIFT, true } }
local function setShutter(id, k)
    forge.scene.setScale("Spl Shutter " .. id, vec3(1, math.max(k, 0.02), 1))
end
local function setGate(k) -- 0 shut .. 1 open: two leaves swing into the tunnel
    local e = k * k * (3 - 2 * k)
    forge.scene.setRotation("Spl Tgate S", vec3(0, -90 * e, 0))
    forge.scene.setRotation("Spl Tgate N", vec3(0, 180 + 90 * e, 0))
    forge.scene.setPosition("Spl Tgate Stop", vec3(GATE_X, k > 0 and -40.0 or railY(GATE_X) + 1.7, CART.z))
end

local function inHall(p) return p.x > 813.0 and p.x < 839.0 and p.z < -6.5 and p.z > -28.0 and p.y < 8.0 end

-- ---- Data appended to the shared systems (include time, before the build) ----------
local CP = {} -- area -> checkpoint index (past the Surface's)
for _, c in ipairs({
    { "land", vec3(792.0, 1.95, 29.5) }, { "plaza", vec3(800.0, 1.95, 12.0) },
    { "w", vec3(776.0, 1.95, -4.4) }, { "c", vec3(800.0, 1.95, -3.2) },
    { "e", vec3(825.0, 1.95, -8.5) }, { "crest", vec3(762.0, 9.95, -26.0) },
}) do
    K.checkpoints[#K.checkpoints + 1] = { z = -1e9, pos = c[2], area = c[1] }
    CP[c[1]] = #K.checkpoints
end
Z.CP = CP
function Z.ownsCp(cp) return cp >= CP.land and cp <= CP.crest end

-- Movable props. Names start with "Spl " so nothing else claims them.
local CRATES = {
    { name = "Spl Crate W1", pos = vec3(766.8, 1.36, -4.8), area = "w" },
    { name = "Spl Crate W2", pos = vec3(766.8, 1.36, -3.2), area = "w" },
    { name = "Spl Crate W3", pos = vec3(766.8, 1.36, -1.6), area = "w" },
    { name = "Spl Crate C1", pos = vec3(796.5, 1.36, -4.4), area = "c" },
    { name = "Spl Crate C2", pos = vec3(800.0, 1.36, -4.4), area = "c" },
    { name = "Spl Crate C3", pos = vec3(803.5, 1.36, -4.4), area = "c" },
}
local KEYS = {
    { name = "Spl Key W", pos = PED_W, area = "w", glow = vec3(0.2, 1.5, 1.7), obj = "sluice" },
    { name = "Spl Key C", pos = PED_C, area = "c", glow = vec3(1.9, 1.2, 0.2), obj = "current" },
    { name = "Spl Key E", pos = PED_E, area = "e", glow = vec3(1.1, 0.3, 1.9), obj = "turbine" },
}
local PRISM = { name = "Spl Prism", pos = vec3(836.4, 1.36, -26.4), area = "e" }
Z.CRATES, Z.KEYS, Z.PRISM = CRATES, KEYS, PRISM
local PROPS = {} -- everything that can fall in the water, in one list
for _, c in ipairs(CRATES) do PROPS[#PROPS + 1] = c end
for _, c in ipairs(KEYS) do PROPS[#PROPS + 1] = c end
PROPS[#PROPS + 1] = PRISM
for _, c in ipairs(PROPS) do K.crates[#K.crates + 1] = { name = c.name, pos = c.pos } end
local function propRec(name)
    for _, c in ipairs(PROPS) do if c.name == name then return c end end
end
local function isCrate(name) return name:sub(1, 10) == "Spl Crate " end
local function isKey(name) return name:sub(1, 8) == "Spl Key " end

-- the crown winch: three seats, any key in any seat (the Surface's junction pattern)
local SEATS = {}
for i, z in ipairs({ -3.6, -2.4, -1.2 }) do
    local s = { id = "s_wk" .. i, name = "Spl Winch " .. i, seat = vec3(761.6, 2.15, z), accepts = isKey,
                grabby = true, magnet = 1.2, offTex = "metal_yellow",
                sfxOn = "assets/sounds/power_up.wav", sfxOff = "assets/sounds/power_down.wav" }
    K.sockets[#K.sockets + 1] = s
    SEATS[i] = s
end

-- three data cores (11 -> 14)
Z.coreIdx = {}
for _, c in ipairs({ vec3(778.4, -0.4, -16.0), vec3(761.3, 3.7, 34.5), vec3(815.6, 1.9, -27.2) }) do
    CORE_POS[#CORE_POS + 1] = c
    Z.coreIdx[#Z.coreIdx + 1] = #CORE_POS
end

-- the crown gate (kinematic: it carries nothing, but a lifted gate must never shove the player)
K.addDoor("Spl Crown", { closedPos = vec3(762.0, 2.6, -6.75), openPos = vec3(762.0, 8.6, -6.75),
    speed = 1.6, cond = function() return M().crownOpen == true end })
-- the cage in the turbine hall: lifts when the runner turns
K.addDoor("Spl Cage Door", { closedPos = vec3(835.0, 2.3, -17.0), openPos = vec3(835.0, 5.6, -17.0),
    speed = 2.0, offTex = "metal_red", cond = function() return M().tb.on == true end })

-- SPARK follows higher on the plaza and flies the hall
local prevCruise = K.ext.cruiseY
K.ext.cruiseY = function(p)
    if p.x > 600 then return inHall(p) and p.y + 2.2 or p.y + 3.0 end
    if prevCruise then return prevCruise(p) end
    return 4.2
end

-- ---- Build (once per process; geometry never re-spawns on reload) ---------------------
local count = 0
local STRUCT_FILL = 0.03
-- Terrain and masonry (no texture, or "concrete") take the outdoor materials (ADR-038): dam
-- concrete for the grey tints, cliff rock for the brown ones. The tint only sets brightness.
local function blk(name, x0, x1, y0, y1, z0, z1, tex, tint, solid, mesh)
    local pos = vec3((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5)
    tex = tex or "concrete"
    local ground = tint and tex == "concrete"
    if ground then tex = (tint.x - tint.z) / tint.x > 0.2 and "cliff_rock" or "dam_concrete" end
    K.box(name, pos, vec3(x1 - x0, y1 - y0, z1 - z0), tex, solid ~= false, false, mesh)
    if ground then
        local b = (tint.x + tint.y + tint.z) / (tex == "cliff_rock" and 1.7 or 2.0)
        forge.scene.setTint(name, vec3(b, b, b))
    elseif tint then
        forge.scene.setTint(name, tint)
        forge.scene.setEmissive(name, tint * STRUCT_FILL)
    end
    count = count + 1
end
local function prop(name, pos, scale, tex, solid, mesh, opts)
    K.box(name, pos, scale, tex, solid, false, mesh, opts)
    count = count + 1
end
-- an unseen collider: behind the rock, or inside a model
local function back(name, x0, x1, y0, y1, z0, z1)
    forge.scene.spawn(name, vec3((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5), vec3(0.001, 0.001, 0.001),
                      vec3((x1 - x0) * 0.5, (y1 - y0) * 0.5, (z1 - z0) * 0.5), "metal", false)
    count = count + 1
end
local ROCK = vec3(0.70, 0.58, 0.50)
local ROCK2 = vec3(0.58, 0.48, 0.44)
local ROCK3 = vec3(0.48, 0.40, 0.38)
local CONC = vec3(0.74, 0.68, 0.64)
local CONC2 = vec3(0.60, 0.55, 0.54)
local WATER_GLOW = vec3(0.003, 0.014, 0.016)

local function waterSlab(name, x0, x1, z0, z1, y)
    local c = vec3((x0 + x1) * 0.5, y - 0.05, (z0 + z1) * 0.5)
    forge.scene.spawn(name, c, vec3(x1 - x0, 0.1, z1 - z0), vec3(0, 0, 0), "water", false)
    forge.scene.setEmissive(name, WATER_GLOW)
    count = count + 1
end

local function buildGround()
    -- plaza, canyon walls, the dam and its crest, the far terrace and the reservoir
    forge.scene.spawn("Spl Plaza Floor", vec3(800, (GY - 1.5) / 2, 27), vec3(0.001, 0.001, 0.001), vec3(60, (GY + 1.5) / 2, 33), "metal", false)
    blk("Spl Plaza", 740, 860, 0.5, GY - 0.05, -6, 60, "metal_dark", nil, false) -- only seen in the paving joints
    -- dry paving: warm light stone with its own fill, so it never reads as the (teal) water
    forge.scene.setTint("Spl Plaza", vec3(0.86, 0.80, 0.68))
    -- The canyon is one set of meshes, spl_terr_* (tools/gen_dam_rock.py), placed by spillway_dress.lua: its
    -- triangles are the walls. These boxes stand unseen inside the rock, in case something gets through.
    -- (a gap for the rail tunnel, z 29.6 .. 33.4)
    back("Spl Cliff S", 730, 880, -4, 10, 50, 62)
    back("Spl Cliff W", 730, 746, -4, 8, -200, 29.6)
    back("Spl Cliff W2", 730, 750, -4, 10, 33.4, 62)
    blk("Spl Tunnel N", 640, 759.4, -1, 5, 29.2, 29.6, "metal_dark")
    blk("Spl Tunnel S", 640, 759.4, -1, 5, 33.4, 33.8, "metal_dark")
    blk("Spl Tunnel Bed", 636, 760, -1.0, 0.78, 29.6, 33.4, "concrete", CONC2)
    for i = 0, 19 do
        forge.scene.spawn("Spl Tunnel " .. i, vec3(643 + i * 6, 1.04, 31.5), vec3(1, 1, 1), vec3(0, 0, 0), "", false, "spl_tunnel")
    end
    forge.scene.spawn("Dress Col Spl Portal", vec3(760, 1.04, 31.5), vec3(1, 1, 1), vec3(0, 0, 0), "", false, "spl_portal", { collider = "mesh" })
    blk("Spl Tunnel End", 634, 640, -1.0, 6.0, 29.0, 34.0, "metal_dark")
    back("Spl Cliff E", 872, 890, -4, 14, -200, 62)
    back("Spl Cliff E2", 853, 872, -4, 10, -19, 50)
    -- the dam is spl_dam (tools/blender/build_dam.py), an arch in front of and over this core
    -- (between x 822 and 830.5 the crest has given way: the lake falls into the shaft behind it, build_dam.py)
    blk("Spl Dam", 760, 820.2, -4, 8.9, -34.3, -31.2, "concrete", CONC2)
    blk("Spl Dam E", 832.4, 840, -4, 8.9, -34.3, -31.2, "concrete", CONC2)
    blk("Spl Dam Low", 820.2, 832.4, -4, 2.4, -34.3, -31.2, "concrete", CONC2)
    waterSlab("Spl Breach Water", 820.6, 832.0, -35.2, -28.9, Z.POOL)
    blk("Spl Terrace", 840.5, 864, -4, 8.6, -36, -26, "concrete", ROCK) -- under the rock
    waterSlab("Spl Reservoir", 754, 868, -180, -37.4, 8.6)
    waterSlab("Spl Reservoir W", 754, 821.3, -37.4, -33.6, 8.6) -- (open where the crest is broken: it runs over there)
    waterSlab("Spl Reservoir E", 831.3, 868, -37.4, -33.6, 8.6)
    for _, n in ipairs({ "Spl Reservoir", "Spl Reservoir W", "Spl Reservoir E" }) do
        forge.scene.setTint(n, vec3(0.8, 0.85, 1.0)) -- the water material, a shade deeper
        forge.scene.setEmissive(n, vec3(0.002, 0.009, 0.012))
    end
    -- the crown stairs (x 760..764, rising north behind the crown gate) and their landing
    local rise = 8.0 / 27.0
    for i = 1, 27 do
        local z0 = -6.9 - (i - 1) * 0.6
        blk("Spl Stair " .. i, 760, 764, -4, GY + rise * i, z0 - 0.6, z0, "concrete", CONC)
    end
    blk("Spl Stair Landing", 760, 764, -4, 9, -28, -23.1, "concrete", CONC)
    blk("Spl Stair Foot", 760, 764, -4, GY, -6.9, -6.0, "concrete", CONC) -- under the crown gate
end

local function buildWest()
    local H = 5.6
    blk("Spl Chamber W", 764, 766, -4, 9.6, -28, -6, "concrete", CONC2)
    blk("Spl Chamber E", 782, 784, -4, H, -28, -6, "concrete", CONC2)
    blk("Spl Chamber Floor", 766, 782, -5, -4, -28, -6, "concrete", ROCK3)
    blk("Spl Chamber Shore S", 766, 782, -4, GY, -9, -6, "concrete", CONC)
    blk("Spl Chamber Shore N", 766, 782, -4, GY, -28, -23.9, "concrete", CONC)
    -- the stairs up out of the chamber: 11 steps from the last stone to the shore
    local r = (GY - (-2.2)) / 11
    for i = 1, 11 do
        local z0 = -20.6 - (i - 1) * 0.3
        blk("Spl Chamber Step " .. i, 772, 776, -4, -2.2 + r * i, z0 - 0.3, z0, "concrete", i % 2 == 0 and CONC or CONC2)
    end
    -- the stones: tops 0.3 / -0.5 / -1.3 / -2.2 (each needs one more notch of drain)
    for _, s in ipairs({ { "S0", 774.2, -10.8, 0.3 }, { "S1", 774.6, -13.4, -0.5 }, { "S2", 773.8, -16.0, -1.3 },
                         { "S3", 774.2, -18.6, -2.2 }, { "S2b", 778.4, -16.0, -1.3 } }) do
        blk("Spl Stone " .. s[1], s[2] - 0.9, s[2] + 0.9, -4, s[4], s[3] - 0.9, s[3] + 0.9, "concrete", ROCK)
    end
    waterSlab("Spl Water W", 766, 782, -23.9, -9, WY)
    -- the sluice gate at the dam end (a dark frame in the face: where the water goes)
    blk("Spl Sluice Frame", 770, 778, -3.5, 4.5, -27.9, -27.7, "metal_dark")
    blk("Spl Sluice Slab", 771, 777, -3.5, 3.8, -27.7, -27.6, "metal", vec3(0.5, 0.45, 0.4))
    -- the counterweight: a frame, the plate, a gauge post with three lamps
    blk("Spl Plate Frame", PLATE.x - 1.7, PLATE.x + 1.7, 0.9, 1.04, PLATE.z - 1.7, PLATE.z + 1.7, "metal_dark")
    prop("Spl Plate W", vec3(PLATE.x, 1.07, PLATE.z), vec3(3.0, 0.06, 3.0), "metal_orange", true, "plate")
    blk("Spl Gauge Post", 774.8, 775.2, 1.0, 2.6, -4.0, -3.6, "metal_dark")
    for i = 1, 3 do
        prop("Spl Gauge " .. i, vec3(775.0, 1.7 + i * 0.4, -3.4), vec3(0.3, 0.3, 0.3), "metal_orange", false)
    end
    blk("Spl Key Ped W", PED_W.x - 0.8, PED_W.x + 0.8, 1.0, 1.7, PED_W.z - 0.8, PED_W.z + 0.8, "", nil, true, "kit_pedestal")
end

local function buildCentre()
    -- (the rock on both sides is spl_terr_gorge; the hall's west wall stands against it)
    blk("Spl Hall Wall W", 812.8, 814, -4, 7.5, -28, -6, "concrete", CONC2)
    blk("Spl Gorge Floor", 794, 806, -5, -4, -28, -6, "concrete", ROCK3)
    blk("Spl Gorge Platform", 794, 806, -4, GY, -28, -15.2, "concrete", CONC)
    waterSlab("Spl Water C", 786, 807, -16.8, -6.0, WY) -- (it runs on into the notch the fall comes down in)
    -- the grate (visual: the lodging is script) and the culvert the water comes out of
    prop("Spl Rack", vec3(800, 0.28, -6.65), vec3(12, 1.4, 0.2), "grate", false)
    for i = 1, 3 do -- three docks hang from beams across the gorge, between guide poles; each hook has a plate to hit
        local z = SLOT_Z[i]
        forge.scene.spawn("Spl Gantry " .. i, vec3(SLOT_X, 0, z), vec3(1, 1, 1), vec3(0, 0, 0), "", false, "spl_gantry")
        back("Spl Gantry Beam " .. i, SLOT_X - 6.4, SLOT_X + 6.4, 5.05, 5.47, z - 0.28, z + 0.28) -- it carries whoever walks out on it
        forge.scene.spawn("Spl Jam " .. i, vec3(SLOT_X, DOCK_UP, z), vec3(0.001, 0.001, 0.001), vec3(1.3, 0.15, 1.1), "metal", false,
                          nil, { kinematic = true })
        forge.scene.spawn("Spl Dock " .. i, vec3(SLOT_X, DOCK_UP, z), vec3(1, 1, 1), vec3(0, 0, 0), "", false, "spl_dock")
        prop("Spl Striker " .. i, vec3(SLOT_X + STRIKER_X[i], 3.95, z + 0.5), vec3(1.0, 1.0, 0.24), "metal_orange", true, "spl_striker")
    end
    prop("Spl Culvert", vec3(800, 0.5, -15.14), vec3(5.0, 1.0, 0.12), "metal_dark", false)
    -- (the current shows in the water itself: froth, wakes and the fall are spillway_water.lua's)
    blk("Spl Lip Mark", 794, 806, GY - 0.01, GY + 0.01, -6.4, -6.0, "hazard", nil, false)
    blk("Spl Key Ped C", PED_C.x - 0.8, PED_C.x + 0.8, 1.0, 1.7, PED_C.z - 0.8, PED_C.z + 0.8, "", nil, true, "kit_pedestal")
end

local function buildEast()
    local H = 7.0
    -- floor ring around the bay (bay x 818..834, z -23..-11), the bay floor, walls, roof
    blk("Spl Hall Ring N", 814, 838, -4, GY, -28, -23, "concrete", CONC2)
    blk("Spl Hall Ring S", 814, 838, -4, GY, -11, -6, "concrete", CONC2)
    blk("Spl Hall Ring W", 814, 818, -4, GY, -23, -11, "concrete", CONC2)
    blk("Spl Hall Ring E", 834, 838, -4, GY, -23, -11, "concrete", CONC2)
    blk("Spl Bay Floor", 818, 834, -5, -4, -23, -11, "concrete", ROCK3)
    blk("Spl Hall Wall E", 838, 840, -4, H, -28, -6, "concrete", CONC2)
    blk("Spl Hall Front 1", 814, 823, GY, H, -7, -6, "concrete", CONC2)
    blk("Spl Hall Front 2", 827, 838, GY, H, -7, -6, "concrete", CONC2)
    blk("Spl Hall Lintel", 823, 827, 4.2, H, -7, -6, "concrete", CONC2)
    blk("Spl Hall Roof", 814, 840, H, H + 0.5, -28, -6, "concrete", vec3(0.29, 0.31, 0.34)) -- tar and grit
    waterSlab("Spl Water E", 818, 834, -23, -11, WY)
    -- the cage (E ring): grate walls, a roof, the lifting door (kit door "Spl Cage Door")
    blk("Spl Cage N", 835.15, 838, GY, 3.4, -19, -18.85, "grate")
    blk("Spl Cage S", 835.15, 838, GY, 3.4, -15.15, -15, "grate")
    blk("Spl Cage Roof", 835.15, 838, 3.4, 3.55, -19, -15, "metal_dark")
    prop("Spl Cage Door", vec3(835.0, 2.3, -17.0), vec3(0.15, 2.6, 3.7), "metal_red", true, "door", { kinematic = true })
    blk("Spl Key Ped E", PED_E.x - 0.5, PED_E.x + 0.5, 1.0, 1.7, PED_E.z - 0.5, PED_E.z + 0.5, "", nil, true, "kit_pedestal")
    -- the beam: emitter on the west wall, a marker for the prism, the receiver on a post
    prop("Spl Emitter", EMIT, vec3(0.3, 0.3, 0.3), "laser", true, "emitter")
    prop("Spl Beam A", vec3(826.0, EMIT.y, EMIT.z), vec3(0.001, 0.001, 0.001), "laser", false)
    prop("Spl Beam B", vec3(MARK.x, EMIT.y, -18.0), vec3(0.001, 0.001, 0.001), "laser", false)
    prop("Spl Marker", MARK, vec3(1.0, 0.06, 1.0), "metal_violet", false)
    forge.scene.setEmissive("Spl Marker", vec3(0.10, 0.03, 0.20)) -- only just there in the dark
    blk("Spl Recv Post", RECV.x - 0.2, RECV.x + 0.2, 1.0, 1.2, RECV.z - 0.2, RECV.z + 0.2, "metal_dark")
    prop("Spl Receiver", RECV, vec3(0.3, 0.3, 0.3), "laser", true, "receiver")
    forge.scene.setRotation("Spl Receiver", vec3(0, -90, 0))
    -- the prism waits in the north-east corner, dark until SPARK's light finds it
    forge.scene.spawn(PRISM.name, PRISM.pos, vec3(0.7, 0.7, 0.7), vec3(0.35, 0.35, 0.35), "metal_violet", true,
                      "prism", { lockRotation = true })
    forge.scene.setEmissive(PRISM.name, vec3(0.05, 0.015, 0.10))
    count = count + 1
    -- the doorway's amber lamp (a fixture the player can read the hall by from the plaza)
    prop("Spl Hall Lamp", vec3(825.0, 3.9, -5.7), vec3(0.4, 0.4, 0.2), "metal_yellow", false, "lamp")
    forge.scene.setEmissive("Spl Hall Lamp", vec3(2.0, 1.4, 0.4))
    for i, l in ipairs(HALL_LAMPS) do -- the emergency lamps on the long walls
        prop("Spl Em Lamp " .. i, vec3(l[1], 3.35, l[2] + (l[3] == 0 and 0.12 or -0.12)), vec3(0.34, 0.42, 0.34), "metal_orange", false, "lamp")
        forge.scene.setEmissive("Spl Em Lamp " .. i, vec3(2.6, 1.0, 0.25))
    end
end

local function buildCrown()
    -- the gate at the stairs' foot, its posts, and the winch beside it
    prop("Spl Crown", vec3(762.0, 2.6, -6.75), vec3(4.0, 3.2, 0.3), "metal_red", true, "door", { kinematic = true })
    blk("Spl Crown Post W", 759.7, 760.3, GY, 5.2, -7.0, -6.5, "metal_dark")
    blk("Spl Crown Post E", 763.7, 764.3, GY, 5.2, -7.0, -6.5, "metal_dark")
    blk("Spl Crown Lintel", 759.7, 764.3, 5.2, 5.6, -7.0, -6.5, "metal_dark")
    prop("Spl Crown Lamp", vec3(762.0, 5.0, -6.4), vec3(0.4, 0.3, 0.2), "metal_red", false, "lamp")
    forge.scene.setEmissive("Spl Crown Lamp", vec3(1.8, 0.1, 0.05))
    blk("Spl Winch Base", 760.2, 763.0, GY, 1.8, -4.4, -0.4, "metal_dark", nil, true, "spl_winch_base")
    prop("Spl Winch Drum", vec3(760.7, 2.5, -2.4), vec3(0.5, 0.5, 3.4), "metal_orange", true, "spl_winch_drum")
    for _, s in ipairs(SEATS) do
        prop(s.name, vec3(s.seat.x, s.seat.y + 0.1, s.seat.z), vec3(1.0, 0.9, 1.0), "metal_yellow", false, "socket")
    end
end

local function buildLanding()
    -- the rail cart and its rails (the Surface-side cart is built in buildYard)
    blk("Spl Rail A", 758, 806, GY - 0.02, GY + 0.04, 30.4, 30.6, "metal_dark", nil, false)
    blk("Spl Rail B", 758, 806, GY - 0.02, GY + 0.04, 32.4, 32.6, "metal_dark", nil, false)
    blk("Spl Buffer", 806.6, 807.4, GY, 2.0, 30.0, 33.0, "metal_dark")
    forge.scene.spawn("Spl Car", vec3(STATION.x, STATION.y, STATION.z), vec3(0.001, 0.001, 0.001), vec3(1.7, 0.15, 1.3),
                      "metal", false, nil, { kinematic = true })
    forge.scene.spawn("Spl Car Body", vec3(STATION.x, STATION.y, STATION.z), vec3(1, 1, 1), vec3(0, 0, 0), "", false, "spl_railcar")
    blk("Spl Station Post", 806.6, 807.0, GY, 4.2, 29.6, 30.0, "metal_dark")
    prop("Spl Station Sign", vec3(806.8, 4.0, 30.3), vec3(0.2, 0.6, 1.6), "metal_yellow", false)
    forge.scene.setEmissive("Spl Station Sign", vec3(1.4, 1.0, 0.15))
    -- (the stepped hide for the first data core is part of the rock: HIDE in tools/gen_dam_rock.py)
end

-- the Surface end of the ride: a dead rail cart in the relay yard, lit once the signal is sent, its
-- rails going east down a cut into the ground, through a portal with a gate, into the tunnel
local function buildYard()
    local function model(name, id, pos, scale, opts)
        forge.scene.spawn(name, pos, scale or vec3(1, 1, 1), vec3(0, 0, 0), "", false, id, opts)
        count = count + 1
    end
    local function stop(name, pos, half) -- an unseen collider
        forge.scene.spawn(name, pos, vec3(0.001, 0.001, 0.001), half, "metal", false, nil, { kinematic = true })
    end
    model("Dress Col Spl Cut", "spl_valley_cut", vec3(413.0, 0, CART.z), nil, { collider = "mesh" })
    model("Dress Col Spl Portal V", "spl_portal", vec3(424.0, railY(424.0), CART.z), nil, { collider = "mesh", yaw = 180 })
    -- the tunnel: the dam's own segments, pitched where the line still falls
    for i, e in ipairs({ { 423.4, 430 }, { 430, 436 }, { 436, 442 }, { 442, 448 }, { 448, 454 } }) do
        local y0, y1 = railY(e[1]), railY(e[2])
        local run, rise = e[2] - e[1], y1 - y0
        local name = "Spl Valley Tunnel " .. i
        model(name, "spl_tunnel", vec3((e[1] + e[2]) * 0.5, (y0 + y1) * 0.5, CART.z),
              vec3(math.sqrt(run * run + rise * rise) / 6.0, 1, 1))
        forge.scene.setRotation(name, vec3(0, 0, math.deg(math.atan(rise / run))))
    end
    for id, sh in pairs(SHUTTERS) do
        local x, dam = sh[1], sh[2]
        local y, z = dam and 1.04 or railY(x), dam and STATION.z or CART.z
        model("Spl Shutter Frame " .. id, "spl_shutter_frame", vec3(x, y, z), nil, dam and { collider = "mesh" } or nil)
        model("Spl Shutter " .. id, "spl_shutter", vec3(x, y + 3.75, z))
        setShutter(id, (id == "A") and 0 or 1)
    end
    stop("Spl Shutter Stop", vec3(LOCK.a + SHIFT, 2.9, STATION.z), vec3(0.08, 1.9, 1.7)) -- nobody walks back through C
    local gy = railY(GATE_X)
    for _, g in ipairs({ { "S", 1.64 }, { "N", -1.64 } }) do
        model("Spl Tgate " .. g[1], "spl_tgate", vec3(GATE_X, gy - 0.05, CART.z + g[2]))
    end
    stop("Spl Tgate Stop", vec3(GATE_X, gy + 1.7, CART.z), vec3(0.07, 1.9, 1.75))
    prop("Spl Tgate Lamp", vec3(423.0, gy + 3.5, CART.z - 2.02), vec3(0.22, 0.22, 0.22), "metal_red", false, "lamp")
    setGate(0)

    forge.scene.spawn("Spl Cart", CART, vec3(0.001, 0.001, 0.001), vec3(1.7, 0.15, 1.3), "metal", false,
                      nil, { kinematic = true })
    forge.scene.spawn("Spl Cart Body", CART, vec3(1, 1, 1), vec3(0, 0, 0), "", false, "spl_railcar")
    blk("Spl Yard Gate", 409.19, 409.35, 0.12, 2.6, CART.z - 1.95, CART.z + 1.95, "sheet_fence")
    for i, z in ipairs({ CART.z - 2.0, CART.z + 2.0 }) do
        blk("Spl Yard Post " .. i, 408.8, 409.2, 0, 2.8, z - 0.1, z + 0.1, "metal_dark")
    end
    blk("Spl Cart Post", 408.2, 408.6, 0, 2.6, 3.7, 4.1, "metal_dark")
    prop("Spl Cart Lamp", vec3(408.4, 2.7, 3.9), vec3(0.4, 0.4, 0.4), "metal_red", false, "lamp")
    forge.scene.setEmissive("Spl Cart Lamp", vec3(1.8, 0.1, 0.05))
end

local function spawnMovables()
    for _, c in ipairs(CRATES) do
        K.box(c.name, c.pos, vec3(0.7, 0.7, 0.7), "crate", true, true, "crate")
        count = count + 1
    end
    for _, k in ipairs(KEYS) do
        forge.scene.spawn(k.name, k.pos, vec3(0.5, 0.7, 0.5), vec3(0.25, 0.35, 0.25), "metal_yellow", true,
                          "battery", { lockRotation = true })
        forge.scene.setEmissive(k.name, k.glow)
        count = count + 1
    end
end

local function build()
    if SPILLWAY_BUILT then return end
    SPILLWAY_BUILT = true
    buildGround()
    buildWest()
    buildCentre()
    buildEast()
    buildCrown()
    buildLanding()
    buildYard()
    spawnMovables()
    if SPILLWAY_DRESS then count = count + SPILLWAY_DRESS(K) end
    SPILLWAY_WATER.build()
    SPILLWAY_ENTITIES = count + 3 -- + the cores spawned by buildRooms
    forge.log("spillway built: " .. SPILLWAY_ENTITIES .. " entities")
end

-- ---- Small helpers -------------------------------------------------------------------
local function held(name)
    return forge.player.holding() == name or K.drone.carrying == name
end
local function inRect(p, x0, x1, z0, z1) return p.x >= x0 and p.x <= x1 and p.z >= z0 and p.z <= z1 end
local function feetY(pp) return pp.y - 0.9 end
local function dist2(a, b) local dx, dy, dz = a.x - b.x, a.y - b.y, a.z - b.z return dx * dx + dy * dy + dz * dz end
local function say(line, secs) forge.hud.say("WREN", line, secs or 5.0) end
local function progress(area) -- anything the player did in `area`: the hint clock restarts
    local m = M()
    m.noProg[area] = 0
end

-- ---- Water -----------------------------------------------------------------------------
-- A body: x/z rectangle, a level function, `lane` = the current runs through it.
local WATERS = {
    { id = "w", x0 = 766, x1 = 782, z0 = -23.9, z1 = -9.0, level = function() return M().sl.level end },
    { id = "c", x0 = 794, x1 = 806, z0 = -15.2, z1 = -6.0, level = function() return WY end, lane = true },
    { id = "e", x0 = 818, x1 = 834, z0 = -23.0, z1 = -11.0, level = function() return WY end },
    { id = "fall", x0 = 787, x1 = 794, z0 = -16.6, z1 = -9.0, level = function() return WY end },
    -- the sill the lake runs over at the broken crest: nobody stands in that, or hops across on it
    { id = "sill", x0 = 821.3, x1 = 831.4, z0 = -37.6, z1 = -34.5, level = function() return 8.6 end },
    -- the shaft behind the broken crest (whoever stands on something down there does not get out either), then the
    -- lake, right up to the dam's back
    { id = "breach", x0 = 821.0, x1 = 831.6, z0 = -34.9, z1 = -28.9, level = function() return Z.POOL end, deep = 1.6 },
    { id = "lake", x0 = 754, x1 = 868, z0 = -180.0, z1 = -33.0, level = function() return 8.6 end,
      holds = function(p) return p.z < -34.6 - 2.4 * math.max(0, 1 - ((p.x - 800) / 37) ^ 2) + 0.15 or p.x > 840 and p.z < -36.6 end },
}
local function waterAt(p) -- the body whose rectangle holds p, or nil
    for _, w in ipairs(WATERS) do
        if inRect(p, w.x0, w.x1, w.z0, w.z1) and (not w.holds or w.holds(p)) then return w end
    end
    return nil
end
Z.WATERS = WATERS

local function splash(at, big)
    forge.audio.play_at("assets/sounds/splash.wav", at, big and 1.0 or 0.7, big and 0.9 or 1.15)
    forge.fx.burst(at, big and 36 or 16, vec3(1.4, 2.0, 2.6))
end

local function setLevel(name, y) -- the slab's top surface at y
    local at = forge.scene.getPosition(name)
    forge.scene.setPosition(name, vec3(at.x, y - 0.05, at.z))
    if name == "Spl Water W" then SPILLWAY_WATER.level(y) end
end

-- Where the water brings ashore what a drowned body had on (pack.lua).
function Z.bank(p)
    if p.y > 6.0 or p.z < -30.0 then return vec3(766.6, 9.0, -30.4) end
    if p.x < 784.0 then return vec3(777.6, 1.0, -5.0) end
    return p.x < 812.0 and vec3(803.4, 1.0, -4.2) or vec3(823.2, 1.0, -8.2)
end

local function drown(pp, w)
    local m = M()
    if m.drownCool > 0 then return end
    m.drownCool = 1.2
    splash(vec3(pp.x, w.level(), pp.z), true)
    forge.camera.shake(0.5)
    forge.hud.toast("The water takes you.", 2.0)
    forge.log("spillway: DROWN in " .. w.id .. " at " .. string.format("%.1f %.1f %.1f", pp.x, pp.y, pp.z))
    K.respawn("water", w.level())
end

-- props in a pool (not the gorge's crates, which float): under the surface for 0.6 s = home
local function updateProps(dt)
    local m = M()
    for _, c in ipairs(PROPS) do
        local at = forge.scene.getPosition(c.name)
        local w = waterAt(at)
        local sunk = false
        if w and not held(c.name) and not (w.lane and isCrate(c.name)) then
            sunk = at.y < w.level() - 0.2 and at.y > -4.6
        end
        if sunk then
            m.sink[c.name] = (m.sink[c.name] or 0) + dt
            if m.sink[c.name] > 0.6 then
                m.sink[c.name] = nil
                splash(vec3(at.x, w.level(), at.z), false)
                forge.log("spillway: " .. c.name .. " sank - sent home")
                K.sendHome(c)
            end
        else
            m.sink[c.name] = nil
        end
    end
end

-- ---- THE CURRENT: the gorge's lane, crates that float, docks that drop ------------------------
local LANE = WATERS[2]
local function laneHolds(p) return inRect(p, LANE.x0, LANE.x1, LANE.z0, LANE.z1) end

-- The docks: a hard throw at a plate opens its hook; the dock drops along its guide poles,
-- splashes down and floats. The body and the model move together, so what you see is what
-- you stand on (but for a slow bob).
for i = 1, 3 do
    K.bells[#K.bells + 1] = { id = "bD" .. i, name = "Spl Striker " .. i, ringSpeed = 6.5,
        center = vec3(SLOT_X + STRIKER_X[i], 3.95, SLOT_Z[i] + 0.5), half = vec3(0.55, 0.55, 0.30) }
end
local function placeDock(i, y, tilt)
    forge.scene.setPosition("Spl Jam " .. i, vec3(SLOT_X, y, SLOT_Z[i]))
    forge.scene.setPosition("Spl Dock " .. i, vec3(SLOT_X, y, SLOT_Z[i]))
    forge.scene.setRotation("Spl Dock " .. i, tilt or vec3(0, 0, 0))
    SPILLWAY_WATER.dock(i, SLOT_X, y, SLOT_Z[i])
end
local function docksDown(quiet) -- all afloat at once (a save with the channel solved)
    for i = 1, 3 do
        M().dock[i] = { phase = "afloat", t = 9 }
        K.state.bells["bD" .. i] = true
        forge.scene.setTexture("Spl Striker " .. i, "metal_green")
        placeDock(i, 0.0)
    end
    if not quiet then forge.log("dock: all afloat") end
end
local function docksUp()
    for i = 1, 3 do
        M().dock[i] = {}
        placeDock(i, DOCK_UP)
    end
end
local function lodgedCount() -- docks afloat
    local n = 0
    for i = 1, 3 do if M().dock[i].phase == "afloat" then n = n + 1 end end
    return n
end
Z.lodgedCount = lodgedCount

local function updateDocks(dt)
    local m = M()
    for i = 1, 3 do
        local d = m.dock[i]
        local at = vec3(SLOT_X, 0.0, SLOT_Z[i])
        if not d.phase then
            if K.bellRung("bD" .. i) then
                d.phase, d.y, d.v = "fall", DOCK_UP, 0.0
                forge.audio.play_at("assets/sounds/clunk.wav", at, 1.0, 0.7)
                forge.log("dock: " .. i .. " falls")
            end
        elseif d.phase == "fall" then
            d.v = d.v - 9.8 * dt
            d.y = d.y + d.v * dt
            if d.y <= 0.0 then
                d.phase, d.t, d.y = "afloat", 0.0, 0.0
                forge.audio.play_at("assets/sounds/splash.wav", at, 1.0, 0.75)
                forge.audio.play_at("assets/sounds/thunk.wav", at, 0.8, 0.6)
                for k = 0, 7 do -- a ring of spray around it
                    local a = k * math.pi / 4
                    forge.fx.burst(vec3(SLOT_X + 1.5 * math.cos(a), 0.1, SLOT_Z[i] + 1.3 * math.sin(a)), 9, vec3(1.4, 2.0, 2.6))
                end
                forge.camera.shake(0.18)
                progress("c")
                forge.log("dock: " .. i .. " afloat")
            end
            placeDock(i, d.y)
        else
            d.t = d.t + dt
            local sway = math.exp(-d.t * 1.3) -- it plunges and rocks, then rides the current
            local y = -0.34 * sway * math.sin(d.t * 6.0) + 0.016 * math.sin(m.moodT * 1.6 + i * 2)
            forge.scene.setPosition("Spl Jam " .. i, vec3(SLOT_X, -0.34 * sway * math.sin(d.t * 6.0), SLOT_Z[i]))
            forge.scene.setPosition("Spl Dock " .. i, vec3(SLOT_X, y, SLOT_Z[i]))
            forge.scene.setRotation("Spl Dock " .. i, vec3(5.0 * sway * math.sin(d.t * 5.0) + 0.7 * math.sin(m.moodT * 1.1 + i), 0,
                                                           3.0 * sway * math.cos(d.t * 4.0) + 0.6 * math.sin(m.moodT * 0.8 + i * 2)))
        end
    end
end

local function updateLane(dt, pp)
    local m = M()
    local lane = m.lane
    -- the player is pushed in the lane: hard in the air, a nudge while standing on a dock
    if laneHolds(pp) and pp.y < 3.2 then
        local standing = forge.player.grounded()
        forge.player.push(vec3(0, 0, standing and 0.7 or 1.4)) -- gentler than the crates' flow: a jump must beat it
    end
    for _, c in ipairs(CRATES) do
        local name = c.name
        local at = forge.scene.getPosition(name)
        local id = forge.scene.bodyId(name)
        if laneHolds(at) and at.y < 0.9 and at.y > -3.0 and not held(name) and id ~= 0 then
            -- a crate that missed: half under, down the current beside the docks, over the drop and home again
            local v = forge.physics.velocity(id)
            local vy = math.max(-2.0, math.min(2.0, (0.0 - at.y) * 6.0))
            local vz = v.z + (FLOW - v.z) * math.min(1.0, 3.0 * dt)
            local tx = at.x < SLOT_X and 796.6 or 803.4
            forge.physics.set_velocity(id, vec3((tx - at.x) * 0.9, vy, vz))
            if at.z > -6.9 then
                forge.audio.play_at("assets/sounds/splash.wav", at, 0.9, 0.7)
                forge.fx.burst(at, 24, vec3(1.4, 2.0, 2.6))
                forge.log("lane: " .. name .. " went over the drop - sent home")
                K.sendHome(c)
            end
        end
    end
    -- drops thrown up at the foot of the fall and by the outflow, only within earshot
    lane.foamT = lane.foamT - dt
    if lane.foamT <= 0 and dist2(pp, vec3(800, 0, -10)) < 55 * 55 then
        lane.foamT = 0.16
        forge.fx.burst(vec3(788.0 + math.random() * 2.2, 0.15, -14.1 + math.random() * 0.6), 3, vec3(0.75, 0.9, 0.95))
        forge.fx.burst(vec3(800 + (math.random() - 0.5) * 4.0, 0.2, -14.8), 2, vec3(0.75, 0.9, 0.95))
    end
end

-- ---- THE SLUICE: a counterweight in proportion to load ------------------------------
local function plateLoad(pp)
    local n = 0
    for _, c in ipairs(CRATES) do
        if not held(c.name) then -- any crate counts: they all look alike, wherever they came from
            local at = forge.scene.getPosition(c.name)
            if math.abs(at.x - PLATE.x) < 1.6 and math.abs(at.z - PLATE.z) < 1.6 and at.y > 1.0 and at.y < 2.6 then
                n = n + 1
            end
        end
    end
    if math.abs(pp.x - PLATE.x) < 1.6 and math.abs(pp.z - PLATE.z) < 1.6 and feetY(pp) > 0.8 and feetY(pp) < 1.8 then
        n = n + 1 -- the player is one weight
    end
    return math.min(n, 3)
end
Z.plateLoad = plateLoad

local function updateSluice(dt, pp)
    local m = M()
    local sl = m.sl
    local load = plateLoad(pp)
    if load ~= sl.load then
        sl.load = load
        forge.audio.play_at("assets/sounds/clunk.wav", PLATE, 0.8, 0.8 + 0.15 * load)
        forge.log("sluice: load " .. load)
        progress("w")
    end
    if load >= 3 then
        if not sl.latched then
            forge.hud.toast("THE SLUICE IS OPEN", 3.0)
            forge.audio.play("assets/sounds/power_up.wav", 0.6, 0.7)
            forge.log("sluice: latched open")
        end
        sl.latched, sl.hold = true, HOLD
    elseif sl.latched then
        sl.hold = sl.hold - dt
        if sl.hold <= 10.0 and sl.hold > 0 then -- the chain is running out: a beep a second, then the water comes back
            sl.beepT = sl.beepT - dt
            if sl.beepT <= 0 then
                sl.beepT = 1.0
                forge.audio.play_at("assets/sounds/chirp_sad.wav", PLATE, 0.8, 1.0)
                if sl.hold <= 10.0 and sl.hold + 1.0 > 10.0 then forge.hud.toast("THE SLUICE IS CLOSING", 2.5) end
            end
        end
        if sl.hold <= 0 then
            sl.latched = false
            forge.log("sluice: closing")
        end
    end
    local L = sl.latched and 3 or load
    local target = LV[L + 1]
    if sl.level > target then
        sl.level = math.max(sl.level - 0.5 * dt, target)
    elseif sl.level < target then
        sl.level = math.min(sl.level + 0.35 * dt, target)
    end
    if math.abs(sl.level - (sl.shown or 99)) > 0.002 then
        sl.shown = sl.level
        setLevel("Spl Water W", sl.level)
        if forge.audio.set_volume and HUM.spl_sluice then forge.audio.set_volume(HUM.spl_sluice, 0.28) end
    elseif HUM.spl_sluice then
        forge.audio.set_volume(HUM.spl_sluice, 0.0)
    end
    -- the plate dips a hair per weight; the gauge lamps show the load (flashing when the chain runs out)
    local py = 1.07 - 0.02 * load
    if py ~= sl.plateY then
        sl.plateY = py
        forge.scene.setPosition("Spl Plate W", vec3(PLATE.x, py, PLATE.z))
        forge.scene.setTexture("Spl Plate W", load >= 3 and "metal_green" or "metal_orange")
    end
    m.lampT = m.lampT + dt
    local flash = sl.latched and load < 3 and sl.hold < 10.0 and (math.floor(m.lampT * 4) % 2 == 0)
    sl.lamps = sl.lamps or {}
    for i = 1, 3 do
        local on = i <= (sl.latched and 3 or load) and not flash
        if sl.lamps[i] ~= on then
            sl.lamps[i] = on
            forge.scene.setTexture("Spl Gauge " .. i, on and "metal_green" or "metal_orange")
            forge.scene.setEmissive("Spl Gauge " .. i, on and vec3(0.15, 1.4, 0.3) or vec3(0.25, 0.10, 0.02))
        end
    end
end

-- ---- THE TURBINE HALL: SPARK's light, the beam, the runner, the cage ---------------------
local TOP_SPEED = 130.0 -- degrees a second
local function turbineOn(quiet)
    local tb = M().tb
    if tb.on then return end
    tb.on = true
    forge.scene.setTexture("Spl Receiver", "metal_green")
    forge.scene.setTexture("Spl Marker", "metal_green")
    forge.scene.setEmissive("Spl Marker", vec3(0.10, 0.9, 0.25))
    if quiet then tb.omega = TOP_SPEED end -- a save: it has been running all along
    forge.log("turbine: RUNNING (the beam reaches the receiver)")
    if not quiet then
        forge.audio.play("assets/sounds/turbine_start.wav", 1.0)
        forge.audio.play("assets/sounds/secret.wav", 0.7)
        forge.fx.burst(vec3(828, 1.5, -17), 40, vec3(0.4, 2.4, 0.8))
        forge.camera.shake(0.35)
        forge.hud.toast("THE TURBINE TURNS", 3.0)
        progress("e")
    end
end

local function updateTurbine(dt, pp)
    local m = M()
    local tb = m.tb
    -- SPARK's lamp: only inside the hall, wherever SPARK is
    local dp = forge.scene.getPosition(K.drone.name)
    m.sparkLit = inHall(dp)
    if m.sparkLit then
        forge.render.light("spl_spark", dp, vec3(11.0, 9.8, 7.0), 13.0)
    else
        forge.render.clear_light("spl_spark")
    end
    -- the beam: emitter -> (prism) -> receiver. The same raycast scheme as R17's reactor.
    local pat = forge.scene.getPosition(PRISM.name)
    local tr = K.crateTrack[PRISM.name]
    local dx, dz = pat.x - MARK.x, pat.z - MARK.z
    local dh = math.sqrt(dx * dx + dz * dz)
    if not held(PRISM.name) and tr and tr.speed < 1.5 and dh < 1.3 and dh > 0.005 then
        pat = K.moveTowards(pat, vec3(MARK.x, pat.y, MARK.z), 2.5 * dt) -- forgiveness: ease onto the marker
        forge.scene.setPosition(PRISM.name, pat)
        local pid = forge.scene.bodyId(PRISM.name)
        if pid ~= 0 then forge.physics.set_velocity(pid, vec3(0, 0, 0)) end
    end
    local o = vec3(EMIT.x + 0.3, EMIT.y, EMIT.z)
    local hid, hd = forge.physics.raycast(o, vec3(1, 0, 0), 30.0)
    hd = hd or 30.0
    local onPrism = hid ~= nil and forge.scene.bodyName(hid) == PRISM.name
    forge.scene.setPosition("Spl Beam A", vec3(o.x + hd * 0.5, o.y, o.z))
    forge.scene.setScale("Spl Beam A", vec3(hd, 0.05, 0.05))
    local connected = false
    if onPrism then
        local o2 = vec3(pat.x, EMIT.y, pat.z + 0.45)
        local _, d2 = forge.physics.raycast(o2, vec3(0, 0, 1), 20.0)
        d2 = d2 or 20.0
        forge.scene.setPosition("Spl Beam B", vec3(o2.x, o2.y, o2.z + d2 * 0.5))
        forge.scene.setScale("Spl Beam B", vec3(0.05, 0.05, d2))
        local reach = RECV_FACE - o2.z
        connected = math.abs(pat.x - MARK.x) <= 0.2 and d2 >= reach - 0.12
        if onPrism ~= tb.prismHit then progress("e") end
    else
        forge.scene.setScale("Spl Beam B", vec3(0.001, 0.001, 0.001))
    end
    tb.prismHit = onPrism
    if connected ~= tb.connected then
        tb.connected = connected
        forge.audio.play_at(connected and "assets/sounds/prism.wav" or "assets/sounds/chirp_sad.wav", RECV, 1.0, 1.0)
        forge.fx.burst(RECV, 14, connected and vec3(0.3, 2.0, 0.6) or vec3(2.0, 0.4, 0.3))
        forge.log("turbine: beam " .. (connected and "CONNECTED" or "DISCONNECTED"))
        progress("e")
    end
    -- the runner restarts after the beam has held for 0.8 s (and stays running)
    if not tb.on then
        tb.conn = connected and (tb.conn + dt) or 0
        if tb.conn >= 0.8 then turbineOn(false) end
    end
    -- the runner takes some five seconds to its speed; lamps, gauges and the pool wake with it
    tb.omega = tb.on and math.min(tb.omega + 28.0 * dt, TOP_SPEED) or 0
    if tb.omega > 0 then
        tb.spin = (tb.spin + tb.omega * dt) % 360
        forge.scene.setRotation("Spl Turbine", vec3(0, tb.spin, 0))
    end
    SPILLWAY_WATER.runner(tb.omega, TOP_SPEED, dt, pp)
end

-- ---- Keys, the winch, the crown gate ---------------------------------------------------
local function keyAtSeat(name)
    local at = forge.scene.getPosition(name)
    for _, s in ipairs(SEATS) do
        local dx, dy, dz = at.x - s.seat.x, at.y - s.seat.y, at.z - s.seat.z
        if dx * dx + dz * dz < 0.12 and math.abs(dy) < 0.35 and K.state.sockets[s.id] == true then return s end
    end
    return nil
end
local function seatedCount()
    local n = 0
    for _ in pairs(M().pinned) do n = n + 1 end
    return n
end
Z.seatedCount = seatedCount

local function crownUp(quiet)
    local m = M()
    if m.crownOpen then return end
    m.crownOpen = true
    forge.scene.setTexture("Spl Crown", "metal_green")
    forge.scene.setEmissive("Spl Crown Lamp", vec3(0.2, 1.6, 0.3))
    forge.log("crown: the gate lifts")
    if not quiet then
        m.crownT = 4.0
        forge.audio.play("assets/sounds/power_up.wav", 1.0, 0.8)
        forge.audio.play("assets/sounds/gong.wav", 0.8, 0.7)
        forge.audio.play("assets/sounds/secret.wav", 0.8)
        forge.camera.shake(0.3)
        forge.hud.toast("THE CROWN GATE LIFTS", 4.0)
        say("The winch is turning! Go on - across the crest, to the caravan.", 6.0)
    end
end

local function pinKey(name, quiet)
    local m = M()
    if m.pinned[name] then return end
    local s = keyAtSeat(name)
    if not s then -- restored from a save: first free seat
        for _, cand in ipairs(SEATS) do
            local taken = false
            for _, sid in pairs(m.pinned) do if sid == cand.id then taken = true end end
            if not taken then s = cand break end
        end
    end
    if not s then return end
    m.pinned[name] = s.id
    forge.scene.setPosition(name, s.seat)
    if not quiet then
        forge.fx.burst(s.seat, 18, vec3(2.0, 1.6, 0.3))
        forge.audio.play_at("assets/sounds/clunk.wav", s.seat, 1.0, 0.8)
    end
    forge.log("winch: " .. name .. " locked into " .. s.id)
    if seatedCount() >= 3 then crownUp(quiet) end
end

local function seatOf(id)
    for _, s in ipairs(SEATS) do if s.id == id then return s end end
end

local function updatePins(dt)
    local m = M()
    for name, sid in pairs(m.pinned) do
        local s = seatOf(sid)
        if forge.player.holding() == name then
            forge.player.drop()
            forge.audio.play("assets/sounds/beep_no.wav", 0.7)
            forge.hud.toast("The winch has locked that key in.", 2.0)
        end
        local at = forge.scene.getPosition(name)
        if dist2(at, s.seat) > 0.0004 then
            forge.scene.setPosition(name, s.seat)
            local id = forge.scene.bodyId(name)
            if id ~= 0 then forge.physics.set_velocity(id, vec3(0, 0, 0)) end
        end
    end
    -- the drum turns while the gate rises
    if m.crownT > 0 then
        m.crownT = m.crownT - dt
        m.crank = (m.crank + 140.0 * dt) % 360
        forge.scene.setRotation("Spl Winch Drum", vec3(0, 0, m.crank))
    end
end

-- ---- The ride (Surface relay yard -> the Spillway landing) -------------------------------
local function setCartLamp(on) -- the cart's lamp and the gate's: power from the relay
    for _, name in ipairs({ "Spl Cart Lamp", "Spl Tgate Lamp" }) do
        forge.scene.setTexture(name, on and "metal_green" or "metal_red")
        forge.scene.setEmissive(name, on and vec3(0.2, 1.8, 0.3) or vec3(1.8, 0.1, 0.05))
    end
end

local TUNNEL = { mouth = 761.0, top = 15.0, brake = 4.2 } -- where the dam's tunnel comes out, m/s, m/s^2
local DOWN = { wait = 0.9, flat = 1.6, ramp = 3.0, top = 8.5 } -- the valley's leg: the pause, m/s^2, m/s^2, m/s
local function setCar(x, riding) -- (riding: its collider is put away, see rideAlong)
    forge.scene.setPosition("Spl Car", vec3(x, riding and -40.0 or STATION.y, STATION.z))
    forge.scene.setPosition("Spl Car Body", vec3(x, STATION.y, STATION.z))
end
-- the yard's cart at x, tipped to the slope. Its flat collider cannot tip, so while it rides it is put
-- away and the rider is carried by hand (rideAlong); parked, it is back under the deck.
local function setYardCart(x, riding)
    local h0, h1 = railY(x - 1.05), railY(x + 1.05)
    local y = (h0 + h1) * 0.5 + 0.46
    forge.scene.setPosition("Spl Cart", vec3(x, riding and -40.0 or y, CART.z))
    forge.scene.setPosition("Spl Cart Body", vec3(x, y, CART.z))
    forge.scene.setRotation("Spl Cart Body", vec3(0, 0, math.deg(math.atan((h1 - h0) / 2.1))))
end
local function parkYard() -- the yard's side as before any ride: cart home, gate shut, lock open
    setYardCart(CART.x)
    setYardGate(0)
    setGate(0)
    setShutter("A", 0)
    setShutter("B", 1)
end
local function droneAt(x, y, z, t) return vec3(x - 1.2, y + 1.95 + 0.06 * math.sin(t * 3), z - 0.85) end
local function rumble(r, dt) -- rail joints: quicker the faster it goes
    r.rumble = r.rumble - dt
    if r.rumble <= 0 and r.v > 0.3 then
        r.rumble = 6.0 / math.max(r.v, 2.0)
        forge.camera.shake(0.018 * r.v / TUNNEL.top + 0.006)
        forge.audio.play("assets/sounds/clunk.wav", 0.10 + 0.10 * r.v / TUNNEL.top, 0.55)
    end
    if HUM.car then forge.audio.set_volume(HUM.car, 0.5 * r.v / TUNNEL.top) end
end
-- The rails hold the rider in: the player stays at r.off from the cart's middle. What they walked since
-- the last frame moves that offset (within the deck); looking about is theirs. The engine draws the
-- camera before this runs and the cart after it, so the player is set one frame's travel ahead.
local function rideAlong(r, pp, dt, x, deck, z)
    local o = r.off
    local dx, dz = pp.x - r.last.x, pp.z - r.last.z
    if dx * dx + dz * dz < 0.04 then
        o.x = math.max(-1.3, math.min(o.x + dx, 0.6))
        o.z = math.max(-0.8, math.min(o.z + dz, 0.8))
    end
    local at = vec3(x + o.x + r.v * dt, deck + 0.9, z + o.z)
    forge.player.teleport(at)
    r.last = at
end
-- the deck's height under the rider, on the slope too
local function yardDeck(x, off)
    local h0, h1 = railY(x - 1.05), railY(x + 1.05)
    return (h0 + h1) * 0.5 + 0.61 + (h1 - h0) / 2.1 * off
end
-- Between the shutters, in the dark: everything goes SHIFT metres on, into the dam's tunnel, as it stands.
local function jump(r, pp)
    local m = M()
    local by = vec3(SHIFT, 1.04 - railY(r.x), STATION.z - CART.z)
    r.x = r.x + SHIFT
    setCar(r.x, true)
    r.last = r.last + by
    forge.player.teleport(pp + by)
    forge.scene.setPosition(K.drone.name, droneAt(r.x, STATION.y, STATION.z, r.bob))
    parkYard()
    shadeDam()
    m.here = true
    m.hallK = 0
    applyMoodNow()
    r.phase, r.t, r.lockD = "arrive", 0, 1.0
    forge.log("rail cart: into the tunnel")
    return pp + by
end
local function updateRide(dt, pp)
    local m = M()
    local r = m.ride
    if r.phase == "idle" or r.phase == "done" then return end
    r.bob = (r.bob or 0) + dt
    if r.phase == "go" and r.lockA >= 1 and r.x >= LOCK.jump then pp = jump(r, pp) end
    if r.phase == "go" then
        r.t = r.t + dt
        local home = vec3(CART.x, CART.y, CART.z)
        if r.t < DOWN.wait then -- step aboard: from wherever E was pressed, onto the deck
            local k = math.min(r.t / (DOWN.wait - 0.15), 1.0)
            local e = k * k * (3 - 2 * k)
            local seat = vec3(home.x + math.max(-1.2, math.min(r.from.x - home.x, 0.2)), home.y + 1.06,
                              home.z + math.max(-0.7, math.min(r.from.z - home.z, 0.7)))
            forge.player.teleport(vec3(r.from.x + (seat.x - r.from.x) * e,
                                       r.from.y + (seat.y - r.from.y) * e + 0.35 * math.sin(math.pi * k),
                                       r.from.z + (seat.z - r.from.z) * e))
            r.off = { x = seat.x - home.x, z = seat.z - home.z }
            r.last = forge.player.position()
            local d, to = r.drone, droneAt(home.x, home.y, home.z, r.bob)
            forge.scene.setPosition(K.drone.name, vec3(d.x + (to.x - d.x) * e, d.y + (to.y - d.y) * e, d.z + (to.z - d.z) * e))
        else
            r.v = math.min(r.v + (r.x < 413.0 and DOWN.flat or DOWN.ramp) * dt, DOWN.top)
            local x = r.x + r.v * dt
            setYardCart(x, true)
            rideAlong(r, pp, dt, x, yardDeck(x, r.off.x), CART.z)
            r.x = x
            forge.scene.setPosition(K.drone.name, droneAt(x, railY(x) + 0.46, CART.z, r.bob))
            rumble(r, dt)
            if x < 436.0 and math.random() < dt * 1.6 then
                forge.fx.burst(vec3(x + 1.2, railY(x + 1.2) + 0.08, CART.z + (math.random() < 0.5 and -1.0 or 1.0)), 8, vec3(5.0, 2.4, 0.6))
            end
        end
        if r.gate < 1 then
            r.gate = math.min(r.gate + dt / 1.3, 1.0)
            setGate(r.gate)
            setYardGate(r.gate)
        end
        if r.x >= LOCK.close and r.lockA < 1 then -- the lock shuts behind the cart
            if r.lockA == 0 then forge.audio.play("assets/sounds/clunk.wav", 0.8, 0.45) end
            r.lockA = math.min(r.lockA + dt / 0.6, 1.0)
            setShutter("A", r.lockA)
        end
    elseif r.phase == "arrive" then
        r.t = r.t + dt
        if r.lockD > 0 then -- and the one ahead winds up
            if r.lockD >= 1 then forge.audio.play("assets/sounds/clunk.wav", 0.8, 0.6) end
            r.lockD = math.max(r.lockD - dt / 0.7, 0.0)
            setShutter("D", r.lockD)
        end
        -- pick up speed in the dark, burst out at full tilt, brake for the station
        local left = STATION.x - r.x
        r.v = math.min(r.v + 5.0 * dt, TUNNEL.top, math.sqrt(2 * TUNNEL.brake * math.max(left, 0)) + 0.35)
        local x = math.min(r.x + r.v * dt, STATION.x)
        rideAlong(r, pp, dt, x, STATION.y + 0.15, STATION.z)
        if r.x < TUNNEL.mouth and x >= TUNNEL.mouth then -- daylight
            forge.audio.play("assets/sounds/secret.wav", 0.7, 0.8)
            forge.hud.toast("THE SPILLWAY", 4.0)
            forge.camera.shake(0.12)
        end
        r.x = x
        setCar(x, true)
        forge.scene.setPosition(K.drone.name, droneAt(x, STATION.y, STATION.z, r.bob))
        rumble(r, dt)
        if x < TUNNEL.mouth and math.random() < dt * 1.6 then -- a spark off the rail now and then
            forge.fx.burst(vec3(x + 1.2, 1.1, STATION.z + (math.random() < 0.5 and -1.0 or 1.0)), 8, vec3(5.0, 2.4, 0.6))
        end
        if r.x >= STATION.x and r.t >= 0.9 then
            setCar(STATION.x) -- its collider is back under the deck
            forge.player.teleport(vec3(STATION.x + r.off.x, STATION.y + 1.07, STATION.z + r.off.z))
            if HUM.car then forge.audio.set_volume(HUM.car, 0.0) end
            forge.log("rail cart: arrived at the Spillway")
            r.phase = "done"
            m.arrived = true
            forge.hud.set_fade(0)
            forge.audio.play("assets/sounds/clunk.wav", 0.8)
            forge.audio.play("assets/sounds/chime.wav", 0.8)
            m.visited.land = true
            K.setCp(CP.land, true)
        end
    end
end

-- ---- The mission ------------------------------------------------------------------------------
local function spillwayCores()
    local n = 0
    for _, i in ipairs(Z.coreIdx) do if K.cores.got[i] then n = n + 1 end end
    return n
end
local function keyObjective(id, name, text)
    return { id = id, text = text, done = function() return keyAtSeat(name) ~= nil end }
end
Missions.define({
    id = "crossing", title = "CROSSING", sub = "reach the caravan", ordered = false,
    objectives = {
        keyObjective("sluice", "Spl Key W", "Key: the sluice  (west)"),
        keyObjective("current", "Spl Key C", "Key: the current  (centre)"),
        keyObjective("turbine", "Spl Key E", "Key: the turbine hall  (east)"),
        { id = "crown", text = "Seat the keys: the crown winch", done = function() return M().crownOpen == true end },
        { id = "caravan", text = "Cross the dam to the caravan",
          hidden = function() return not M().crownOpen end },
        { id = "cores", optional = true,
          text = function() return "Optional: Spillway data cores  " .. spillwayCores() .. "/3" end,
          done = function() return spillwayCores() >= 3 end },
    },
    onObjective = function(oid, quiet)
        for _, k in ipairs(KEYS) do
            if k.obj == oid then pinKey(k.name, quiet) end
        end
    end,
})

-- Called by surface.lua when SIGNAL completes: the caravan answers.
function Z.onSignal(quiet)
    if Missions.status("crossing") == 0 then Missions.start("crossing", quiet) end
    setCartLamp(true)
    M().cartLit = true
    if not quiet then
        STORY.escape()
    end
end
-- What lies about (pack.lua): what the crew left. kind nil: empty at first, something lost may turn up there.
if PACK_SPOTS == nil then PACK_SPOTS = {} end
for _, q in ipairs({
    { "d_camp", "scrap", 2, 816.6, 1.0, 14.6 }, { "d_boat", "scrap", 2, 789.6, 1.0, 17.2, "collar" }, { "d_case", "wire", 1, 832.6, 1.0, 23.6 },
    { "d_gen", "wire", 2, 812.8, 1.0, 29.6 }, { "d_sign", "scrap", 1, 803.4, 1.0, 27.2 }, { "d_step", "scrap", 1, 765.7, 1.0, 1.8 },
    { "d_trunk", "wire", 2, 786.8, 1.0, 25.6 }, { "d_lip", "scrap", 1, 807.4, 1.0, -2.6 }, { "d_hall", "wire", 1, 816.0, 1.0, -25.4 },
    { "d_hall2", "scrap", 2, 836.6, 1.0, -9.4 }, { "d_hoist", "scrap", 2, 779.6, 9.0, -32.7 }, { "d_hoist2", "glass", 1, 792.4, 9.0, -32.7 },
    { "d_hut", "wire", 1, 805.5, 9.06, -35.9 }, { "d_deck", "scrap", 1, 812.6, 9.0, -30.0 }, { "d_terr", "scrap", 2, 846.0, 9.0, -32.4, nil, "strider" }, { "d_terr2", "glass", 1, 857.6, 9.0, -31.4, nil, "strider" },
    { "d_e1", nil, 0, 797.0, 1.0, 20.0 }, { "d_e2", nil, 0, 828.0, 1.0, 5.0 }, { "d_e3", nil, 0, 771.0, 1.0, 22.0 }, { "d_e4", nil, 0, 785.0, 9.0, -29.8 },
    { "d_e5", nil, 0, 800.0, 9.0, -32.5 }, { "d_e6", nil, 0, 778.0, 1.0, 9.0 },
    -- in plain sight on the way to the gap: all the Strider costs, and it is the way across
    { "d_trolley", "scrap", 3, 782.5, 9.0, -29.6 }, { "d_chain", "wire", 2, 780.0, 9.0, -29.4 }, { "d_chest", "scrap", 2, 815.0, 9.0, -31.5 }, { "d_chest2", "wire", 2, 816.0, 9.0, -31.3 },
    -- off the path (spillway_places.lua)
    { "d_shelf", "glass", 1, 756.3, 12.3, -20.6 }, { "d_wood", "scrap", 1, 750.2, 12.6, -13.0 }, { "d_cove", "scrap", 2, 757.3, 8.9, -41.6 }, { "d_ledge", "wire", 2, 756.3, 6.4, 5.4 },
    { "d_alley", "scrap", 2, 842.6, 1.2, -9.4 }, { "d_alley2", "wire", 1, 843.4, 1.6, -16.6 }, { "d_cleft", "glass", 1, 813.6, 1.7, 38.2 }, { "d_cache", "scrap", 2, 838.2, 1.2, 31.8 },
    { "d_race", "scrap", 1, 786.0, 5.8, -11.2 }, { "d_pole", "wire", 2, 860.2, 9.2, -25.0, nil, "strider" }, { "d_e7", nil, 0, 753.8, 12.4, -24.6 }, { "d_e8", nil, 0, 843.0, 2.4, 24.6 },
}) do PACK_SPOTS[#PACK_SPOTS + 1] = { id = q[1], land = "dam", kind = q[2], n = q[3], at = vec3(q[4], q[5], q[6]), plan = q[7], past = q[8] } end -- (past: only after the gap was crossed)

function Z.wrenLine() -- what Wren says on the Surface once the signal is sent
    if Missions.status("crossing") == 2 then return "You did it. The valley is open again." end
    return "The caravan is past the old dam. The rail cart by the tower runs on the relay's power. Go on."
end

-- ---- Areas, respawn points, hints ----------------------------------------------------------
local function areaAt(p) -- nil: nobody's; one still counts as where one was
    -- (before the two tubes, reborn.lua: who wakes there goes on with what they died of)
    if p.z < 1.0 and p.y < 8.0 and (p.x >= 786.0 and p.x < 791.4 or p.x >= 809.4 and p.x < 814.0) then return nil end
    if p.y > 8.0 and p.z < -22.0 then return "crest" end
    if p.x >= 764.5 and p.x < 786.0 and p.z < 6.0 then return "w" end   -- the chamber and the plate
    if p.x >= 786.0 and p.x < 814.0 and p.z < 4.0 then return "c" end   -- the gorge and the lip
    if p.x >= 814.0 and p.z < -6.2 then return "e" end                  -- the hall
    if p.z > 22.0 then return "land" end
    return "plaza"
end

local function solved(area) -- the key is seated, or already in someone's hands
    for _, k in ipairs(KEYS) do
        if k.area == area then
            return Missions.isDone("crossing", k.obj) or dist2(forge.scene.getPosition(k.name), k.pos) > 2.5
        end
    end
    return true
end

local LABEL = {
    w = "THE SLUICE: the chamber is flooded", c = "THE CURRENT: three docks still hang from their hooks",
    e = "THE TURBINE HALL: it is dark in there", crest = "The dam crest: the caravan is at the far end",
}
local HINTS = { -- [area] = { first (vague), second (plain) }
    w = { "That plate by the chamber is a scale. Listen to the chains.",
          "The sluice wants three weights: your crates, or you and two of them. It holds a while after you step off." },
    c = { "Three docks hang over the channel. Nobody has let them down in years.",
          "Hit the orange plate beside a hook with a crate: the dock drops. Then jump along them, against the current." },
    e = { "The hall is dark. Your drone could carry a light for you.",
          "Send SPARK ahead with F. Find the prism and bring it to the violet mark." },
}

local function hintFor(area)
    local m = M()
    if Missions.status("crossing") == 2 then return "The caravan is free." end
    if area == "crest" and CAPSULE and CAPSULE.hint() then return CAPSULE.hint() end
    if m.crownOpen and CAPSULE and CAPSULE.free("dam_crest") and CAPSULE.lacks() then return (CAPSULE.lacks():gsub(" up here", " on the crest")) end
    if m.crownOpen then return "The crown gate is open - cross the dam" end
    if area and LABEL[area] and not solved(area) then return LABEL[area] end
    if area == "crest" then return LABEL.crest end
    return "Three keys to the crown winch  (" .. seatedCount() .. "/3)"
end

local function updateAreas(dt, pp)
    local m = M()
    local a = areaAt(pp)
    if m.arrived and a and a ~= m.area then
        m.area = a
        K.setCp(CP[a], m.visited[a] == true)
        m.visited[a] = true
    end
    -- (nothing about the dam before one has seen it: the ride is still in the dark)
    local h = m.ride.phase == "arrive" and m.ride.x < TUNNEL.mouth and "" or hintFor(m.area)
    if h ~= m.hint then
        m.hint = h
        forge.hud.set_hint(h)
    end
    -- one short contextual hint per sub-area after ~40 s without progress; a plainer one 60 s after that
    local ar = m.area
    if ar and HINTS[ar] and not solved(ar) and m.arrived then
        m.noProg[ar] = (m.noProg[ar] or 0) + dt
        local lv = m.hintLv[ar] or 0
        if lv == 0 and m.noProg[ar] >= 40.0 then
            m.hintLv[ar] = 1
            say(HINTS[ar][1], 6.0)
            forge.audio.play("assets/sounds/chirp_hint.wav", 0.5)
        elseif lv == 1 and m.noProg[ar] >= 100.0 then
            m.hintLv[ar] = 2
            say(HINTS[ar][2], 7.0)
            forge.audio.play("assets/sounds/chirp_hint.wav", 0.5)
        end
    end
end

-- ---- Audio beds -------------------------------------------------------------------------------
local function updateAudio(dt, pp)
    if HUM.spl_water then
        local d = math.min(math.sqrt(dist2(pp, vec3(790, 0, -12))), math.sqrt(dist2(pp, vec3(826, 0, -17))), math.sqrt(dist2(pp, vec3(826, 0, -33))))
        local vol = math.max(0.0, math.min(0.6, 0.7 - d / 70.0))
        if inHall(pp) then vol = vol * 0.6 end
        forge.audio.set_volume(HUM.spl_water, vol)
    end
    if HUM.spl_turbine then
        local on = M().tb.on
        local d = math.sqrt(dist2(pp, vec3(828, 1, -17)))
        forge.audio.set_volume(HUM.spl_turbine, on and math.max(0.0, math.min(0.35, 0.45 - d / 90.0)) * math.min(1.0, M().tb.omega / 90.0) or 0.0)
    end
end

-- ---- Hooks called by scene.lua / surface.lua ---------------------------------------------------
function Z.update(dt, pp)
    local m = M()
    -- an old save (or the hook-less state): SIGNAL done means CROSSING is open
    if Missions.status("signal") == 2 and Missions.status("crossing") == 0 then
        Z.onSignal(true)
    end
    if m.cartLit == nil or m.cartLit ~= (Missions.status("crossing") ~= 0) then
        m.cartLit = Missions.status("crossing") ~= 0
        setCartLamp(m.cartLit)
    end
    updateRide(dt, pp)
    local here = pp.x > 600
    if here ~= m.here then m.here = here end
    if not here then return end
    m.drownCool = math.max(m.drownCool - dt, 0)
    -- how far the player is inside the hall (eased): the light no longer hangs on it
    local target = inHall(pp) and 1.0 or 0.0
    m.hallK = m.hallK + (target - m.hallK) * math.min(dt * 3.0, 1.0)
    if math.abs(m.hallK - 1.0) < 0.005 then m.hallK = 1.0 elseif math.abs(m.hallK) < 0.005 then m.hallK = 0.0 end
    m.moodT = m.moodT + dt
    local sm = SURFACE and SURFACE.mem and SURFACE.mem()
    if sm and sm.blendT and sm.blendT < 1.5 then -- the Surface is still blending its mood: win it back each frame
        applyMoodNow()
    elseif m.moodT > 2.0 then -- belt and braces: the Surface's blend must never leak in
        m.moodT = 0
        applyMoodNow()
    end
    SPILLWAY_WATER.update(dt, pp)
    updatePins(dt)
    updateLane(dt, pp)
    updateDocks(dt)
    updateSluice(dt, pp)
    updateTurbine(dt, pp)
    updateProps(dt)
    -- the water takes whoever is under its surface
    local w = waterAt(pp)
    if w and pp.y > -6.0 and (feetY(pp) < w.level() - 0.35 or w.deep and feetY(pp) < w.level() + w.deep and forge.player.grounded()) then drown(pp, w) end
    updateAreas(dt, pp)
    updateAudio(dt, pp)
    if m.crownOpen == false and seatedCount() >= 3 then crownUp(false) end
end

function Z.onStart()
    build()
    if not HUM.spl_water then HUM.spl_water = forge.audio.loop("assets/sounds/water_loop.wav", 0.0) end
    if not HUM.spl_sluice then HUM.spl_sluice = forge.audio.loop("assets/sounds/hum_platform.wav", 0.0) end
    if not HUM.spl_turbine then HUM.spl_turbine = forge.audio.loop("assets/sounds/hum_belt.wav", 0.0) end
    local m = M()
    setCartLamp(Missions.status("crossing") ~= 0)
    -- plaza lamps and the doorway/caravan glow (the hall's own lights come on with the turbine)
    for i, l in ipairs({ { 786.0, 27.0 }, { 814.0, 27.0 }, { 773.4, -4.6 }, { 808.0, -4.4 }, { 832.0, 14.0 }, { 768.0, 15.0 } }) do
        forge.render.light("spl_lamp" .. i, vec3(l[1], 4.6, l[2]), vec3(46.0, 26.0, 10.5), 14.0) -- under the lamp heads
    end
    forge.render.shade_box("spl_hall", HALL.min, HALL.max, HALL.ambient, HALL.fade)
    for i, l in ipairs(HALL_LAMPS) do -- low emergency light: the room's shape, not its details
        forge.render.light("spl_em" .. i, vec3(l[1], 3.2, l[2] + (l[3] == 0 and 0.45 or -0.45)), vec3(15.0, 7.4, 2.6), 12.0)
    end
    if m.here then shadeDam() else shadeValley() end
    for i = 1, 6 do -- the valley tunnel's lamps (the last one behind shutter B, as the dam has one there)
        local x = 421.0 + i * 6.0
        forge.render.light("spl_vt" .. i, vec3(x, railY(x) + 2.11, CART.z + 1.05), vec3(8.5, 5.0, 2.1), 7.5)
    end
    for i = 0, 19 do -- each segment's lamp; they pass one by one
        forge.render.light("spl_tn" .. i, vec3(643.0 + i * 6.0, 3.15, 32.55), vec3(8.5, 5.0, 2.1), 7.5)
    end
    forge.render.light("spl_halldoor", vec3(825.0, 3.6, -4.5), vec3(2.6, 1.7, 0.5), 8.0)
    SPILLWAY_CAMP.lights()
    SPILLWAY_WATER.reset() -- the lights follow the runner again from the next frame
    if m.here then applyMoodNow() end
    m.hint = nil
    -- the E verb of the cart (the one at the cable station is ending.lua's)
    Interact.add({ id = "spl_cart", pos = vec3(CART.x, 1.0, CART.z), radius = 3.2, body = "Spl Cart",
        prompt = "E  Ride the rail cart to the Spillway",
        enabled = function() return M().ride.phase == "idle" and not M().here and Missions.status("crossing") == 1 end,
        use = function()
            local r = M().ride
            r.phase, r.t, r.x, r.v, r.rumble = "go", 0, CART.x, 0, 0
            r.gate, r.lockA, r.bob = 0, 0, 0
            r.from = forge.player.position()
            local dr = K.drone
            dr.station, dr.parkedAt, dr.carrying, dr.deposit = nil, nil, nil, nil
            r.drone = forge.scene.getPosition(dr.name)
            forge.player.set_yaw(90, -4) -- facing the way the car goes
            HUM.car = HUM.car or forge.audio.loop("assets/sounds/hum_belt.wav", 0.0)
            forge.audio.play("assets/sounds/clunk.wav", 0.9, 0.8)
            forge.camera.shake(0.25)
            forge.audio.play("assets/sounds/power_up.wav", 0.8, 0.7)
            forge.audio.play("assets/sounds/hum_platform.wav", 0.5)
            forge.hud.set_hint("")
            forge.log("rail cart: boarding")
        end })
end

-- Continue onto a Spillway checkpoint: re-derive the world from the saved mission.
function Z.resume(cp)
    local m = M()
    m.ride.phase, m.arrived, m.here = "done", true, true
    setCar(STATION.x)
    parkYard()
    setShutter("D", 0)
    shadeDam()
    Missions.load()
    m.area, m.hint = nil, nil
    for a in pairs(CP) do m.visited[a] = true end
    for _, k in ipairs(KEYS) do
        if Missions.isDone("crossing", k.obj) then pinKey(k.name, true) end
    end
    if Missions.isDone("crossing", "turbine") then turbineOn(true) end
    if Missions.isDone("crossing", "current") then docksDown(true) end
    if Missions.isDone("crossing", "crown") or seatedCount() >= 3 then
        crownUp(true)
        forge.scene.setPosition("Spl Crown", vec3(762.0, 8.6, -6.75))
    end
    setCartLamp(Missions.status("crossing") ~= 0)
    m.hallK = 0
    applyMoodNow()
    forge.log("spillway: resumed at checkpoint " .. cp .. " (" .. seatedCount() .. " keys seated)")
end

-- R in the Spillway: this area's loose props go home.
function Z.resetArea(cp)
    local area = K.checkpoints[cp] and K.checkpoints[cp].area
    local n = 0
    local m = M()
    for _, c in ipairs(PROPS) do
        if c.area == area and not m.pinned[c.name] then
            K.sendHome(c)
            n = n + 1
        end
    end
    forge.log("spillway area reset (" .. tostring(area) .. "): " .. n .. " props returned")
    return n
end

-- resetGame: water up, keys loose, the hall dark, the gate down, the cart dead.
function Z.reset()
    SPILLWAY_MEM = freshMem()
    if not SPILLWAY_BUILT then return end
    docksUp()
    local m = M()
    setLevel("Spl Water W", WY)
    forge.scene.setPosition("Spl Crown", vec3(762.0, 2.6, -6.75))
    forge.scene.setTexture("Spl Crown", "metal_red")
    forge.scene.setEmissive("Spl Crown Lamp", vec3(1.8, 0.1, 0.05))
    forge.scene.setPosition("Spl Cage Door", vec3(835.0, 2.3, -17.0))
    setCar(STATION.x)
    parkYard()
    setShutter("D", 1)
    shadeValley()
    forge.scene.setTexture("Spl Receiver", "laser")
    forge.scene.setTexture("Spl Marker", "metal_violet")
    forge.scene.setEmissive("Spl Marker", vec3(0.10, 0.03, 0.20))
    forge.scene.setScale("Spl Beam B", vec3(0.001, 0.001, 0.001))
    forge.scene.setRotation("Spl Turbine", vec3(0, 0, 0))
    forge.scene.setRotation("Spl Winch Drum", vec3(0, 0, 0))
    for i = 1, 3 do forge.render.clear_light("spl_hall" .. i) end
    forge.render.clear_light("spl_spark")
    setCartLamp(false)
    m.cartLit = false
    forge.hud.set_fade(0)
    for _, v in ipairs({ "spl_water", "spl_sluice", "spl_turbine" }) do
        if HUM[v] then forge.audio.set_volume(HUM[v], 0.0) end
    end
end

SPILLWAY = Z
