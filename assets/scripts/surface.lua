-- assets/scripts/surface.lua — Location 2: THE SURFACE (ADR-031).
-- Included by scene.lua after missions.lua. Everything here runs on the
-- facility's own systems through the VAULT kit: the plates, bells, sockets,
-- belt and crates appended below are real entries in the shared tables.
--
-- Layout (world x ~ 356..444, z ~ -44..44, ground y = 0; north is -z):
--   head-house + freight lift (S, z 36)  ->  relay yard + tower (centre)
--   W: THE RAVINE   - a 12 m gap; the bridge answers to SPARK's pad on a
--                     rock you can only SEE from the lookout (station SPARK).
--   NE: THE LEDGE   - a locked shed; the bell on the north cliff opens it,
--                     16 m away: only a fully charged throw rings it.
--   E: THE ORE BELT - the belt drops its cell into an arc yard; SPARK
--                     stationed under the drop catches it and sets it in
--                     the cradle (catch + deposit).
-- Three cells in the junction by the gate power the tower; the transmitter
-- inside ends the run (VAULT.win).

local K = VAULT
if not DROPS then forge.include("assets/scripts/drops.lua") end -- DROPS: where it goes down deep, and to what
forge.include("assets/scripts/surface_dress.lua") -- SURFACE_DRESS(K): the manifest dressing
local X = -3.0 -- the facility's R15-R17 axis (the freight shaft)

if not (Missions and Interact) then error("surface.lua needs missions.lua (Missions/Interact)") end
local S = {} -- published as SURFACE at the END of the file (a half-loaded module stays off)

-- Mutable state survives a hot reload (globals); resetGame rebuilds it.
local function freshMem()
    return {
        loc = "facility", blendT = 0, keyFrom = vec3(3.0, 2.9, 2.7),
        ride = { phase = "idle", y = 0.1, v = 0, t = 0, sy = -3.4 },
        pinned = {},            -- cell name -> seat (locked in the junction)
        powered = false, powerT = 0, transmitted = false, winT = nil,
        visited = {}, hint = nil, area = nil,
        talk = nil, tipIdx = 0, wrenYaw = 200, wrenAnim = "Idle", wrenAnimT = 0,
        coil = { 0, 0.8, 1.6, 2.4 }, coilFlash = { 0, 0, 0, 0 }, s2T = 0, zapCool = 0,
        lockBeepT = 0,
        bridge = { t = 0, from = 0, rail = false, dustT = 0 },
    }
end
SURFACE_MEM = SURFACE_MEM or freshMem()
local M = function() return SURFACE_MEM end
S.mem = M

-- ---- Location mood (sky, key light, fog, exposure, audio beds) ----------
local FAC = { -- the renderer's indoor defaults (ADR-030) + scene.lua's fog
    -- the sky is only seen through the skylights (ADR-038), so it is plain daylight
    zenith = vec3(0.55, 0.78, 1.15), horizon = vec3(0.80, 0.92, 1.10),
    ground = vec3(0.030, 0.030, 0.034), sunSize = 1.5, sunInt = 0.12, halo = 0.15,
    fog = vec3(0.020, 0.024, 0.034), fogD = 0.010, exposure = 1.0, bloom = 0.6,
    dir = vec3(0.5, 0.8, 0.35), far = 100, amb = 0.30, music = 0.22,
}
local SUR = { -- afternoon valley: sun in the south-east behind the head-house,
    -- so the way north (tower, terraces) is front-lit; a light haze
    zenith = vec3(0.10, 0.24, 0.72), horizon = vec3(0.46, 0.58, 0.80),
    ground = vec3(0.26, 0.25, 0.22), sunSize = 2.2, sunInt = 3.0, halo = 0.30,
    fog = vec3(0.48, 0.60, 0.80), fogD = 0.0026, exposure = 0.80, bloom = 0.30,
    key = vec3(5.4, 5.0, 4.3), dir = vec3(0.55, 0.68, 0.46), far = 400,
    amb = 0.06, music = 0.14, -- the HVAC bed drops to a far-off wind-like hush
    -- hemisphere ambient (ADR-033): blue sky light from above, a warm bounce
    -- off the sunlit valley floor from below. The facility keeps the
    -- renderer's key-derived default (weight 0 in applyMood).
    ambSky = vec3(0.46, 0.52, 0.62), ambGround = vec3(0.32, 0.29, 0.24),
}
local function lerp(a, b, t) return a + (b - a) * t end
local function lv(a, b, t) return vec3(lerp(a.x, b.x, t), lerp(a.y, b.y, t), lerp(a.z, b.z, t)) end

local function applyMood(t, keyFrom)
    local k = t * t * (3 - 2 * t)
    forge.render.set_sky({
        zenith = lv(FAC.zenith, SUR.zenith, k), horizon = lv(FAC.horizon, SUR.horizon, k),
        ground = lv(FAC.ground, SUR.ground, k), sun_size = k > 0.4 and 0 or FAC.sunSize,
        sun_intensity = lerp(FAC.sunInt, SUR.sunInt, k), sun_halo = lerp(FAC.halo, SUR.halo * 0.15, k),
        -- up on the surface a real sky (ADR-038), turned so its sun stands on the key light's side
        texture = k > 0.4 and "sky_day" or nil, texture_intensity = 1.6 * k, texture_yaw = -96.0,
    })
    forge.render.set_fog(lv(FAC.fog, SUR.fog, k), lerp(FAC.fogD, SUR.fogD, k))
    forge.render.set_exposure(lerp(FAC.exposure, SUR.exposure, k))
    forge.render.set_bloom(lerp(FAC.bloom, SUR.bloom, k))
    forge.render.set_light(lv(keyFrom, SUR.key, k), lv(FAC.dir, SUR.dir, k))
    local fillUp, fillDown = K.fillLight()
    forge.render.set_ambient(lv(fillUp, SUR.ambSky, k), lv(fillDown, SUR.ambGround, k))
    forge.render.set_view_distance(t > 0 and SUR.far or FAC.far)
    if HUM.amb then forge.audio.set_volume(HUM.amb, lerp(FAC.amb, SUR.amb, k)) end
    if HUM.music then forge.audio.set_volume(HUM.music, lerp(FAC.music, SUR.music, k)) end
end

-- Location by position: the Surface is far east of the facility.
local function locAt(p) return p.x > 200 and "surface" or "facility" end

local function setLocation(loc, instant)
    local m = M()
    if loc == m.loc and not instant then return end
    m.loc = loc
    if loc == "surface" then
        m.keyFrom = K.keyLight()
        m.blendT = instant and 1.5 or 0
        applyMood(instant and 1 or 0, m.keyFrom)
        forge.log("location: the Surface" .. (instant and " (instant)" or " (blend)"))
        if not instant and not m.powered then VOICE.say("s.in", { once = true, after = 3.0, ttl = 20.0 }) end
    else
        m.blendT = 0
        applyMood(0, K.keyLight())
        forge.log("location: the facility")
    end
end

function S.ownsMood() return M().loc == "surface" end

-- ---- Data appended to the shared systems (include time, before the build)
local function isCell(name) return name:sub(1, 5) == "Cell " end

local CP = {} -- area -> checkpoint index (past the facility's)
for _, c in ipairs({
    { "arrival", vec3(400, 1.0, 29.0) }, { "relay", vec3(396, 1.0, 17.5) },
    { "ravine", vec3(382, 1.0, -22.0) }, { "ledge", vec3(423, 5.5, -19.0) },
    { "belt", vec3(416, 3.5, 25.5) },
}) do
    K.checkpoints[#K.checkpoints + 1] = { z = -1e9, pos = c[2], area = c[1] }
    CP[c[1]] = #K.checkpoints
end
S.CP = CP

local CELLS = {
    { name = "Cell A", pos = vec3(359.0, 0.36, -38.0), area = "ravine", obj = "ravine" },
    { name = "Cell B", pos = vec3(441.0, 4.86, -23.0), area = "ledge", obj = "shed" },
    { name = "Cell C", pos = vec3(426.0, 8.86, 30.2), area = "belt", obj = "belt" },
}
S.CELLS = CELLS
local CRATE_S2 = { name = "Crate S2", pos = vec3(430.0, 4.75, -24.5) }
for _, c in ipairs(CELLS) do K.crates[#K.crates + 1] = { name = c.name, pos = c.pos } end
K.crates[#K.crates + 1] = CRATE_S2

-- (a) the ravine: SPARK's pad on the mesa top, latched like R12's
K.plates[#K.plates + 1] = { id = "ps_pad", center = vec3(359.8, 4.85, -30.2),
    half = vec3(0.8, 0.3, 0.8), latch = true, offTex = "metal_blue", noPlayer = true,
    visY = 4.55, visScale = vec3(1.6, 0.1, 1.6) } -- thin, set 2.5 m back from every edge
-- F aim assist: the pad is 0.1 m thick and ~26 m away (a 0.3 degree aim
-- otherwise); the drop mark is hidden behind the terrace lip from the run
-- plate, so aiming at the lip / the yard's near half also sends SPARK there.
K.fSnaps[#K.fSnaps + 1] = { at = vec3(359.8, 4.85, -30.2), r = 4.5,
    station = vec3(359.8, 5.6, -30.2) }
K.fSnaps[#K.fSnaps + 1] = { at = vec3(426.0, 0.0, 16.0), r = 7.0, station = vec3(426.0, 3.4, 16.5),
    when = function(p) return p.x > 405 and p.x < 424.5 and p.z > 8 and p.z < 30 and p.y > 2.3 end }
-- (c) the ore belt's run plate on the terrace
K.plates[#K.plates + 1] = { id = "ps_belt", center = vec3(417.0, 2.85, 18.0),
    half = vec3(0.7, 0.3, 0.7), visY = 2.6 }
-- (b) the ledge: a big cliff bell, full-charge only. Its collider is 2 x 2 x
-- 1.4, so a crate stops 0.95 m from its centre: the detection box must
-- reach past that (0.9 + the 0.3 pad) or a hit can bounce off unheard.
-- Playtest: a throw aimed AT the bell sags ~2 m over 16 m and hit the cliff
-- below it. The box therefore reaches down the cliff face (y 3.0 .. 8.8): any
-- fast hit on the bell or its plate rings, so a thrower needs no lob.
K.bells[#K.bells + 1] = { id = "bS", name = "Srf Bell", center = vec3(431.0, 5.9, -43.2),
    half = vec3(1.3, 2.9, 0.9), ringSpeed = 14.0 }
-- the junction (three power seats) + the ore-belt cradle (SPARK's deposit)
local SEATS = {}
for i, x in ipairs({ 404.2, 406.0, 407.8 }) do
    local s = { id = "s_j" .. i, name = "Srf Socket " .. i, seat = vec3(x, 1.15, 11.2),
                accepts = isCell, grabby = true, magnet = 1.2, offTex = "metal_yellow",
                sfxOn = "assets/sounds/power_up.wav", sfxOff = "assets/sounds/power_down.wav" }
    K.sockets[#K.sockets + 1] = s
    SEATS[i] = s
end
K.sockets[#K.sockets + 1] = { id = "s_cr", name = "Srf Cradle", seat = vec3(423.5, 2.85, 16.0),
                              accepts = isCell, grabby = true }
-- SPARK's catcher stance where a catch solution exists (under the belt end)
K.drone.catcherZones[#K.drone.catcherZones + 1] = { zMin = 13.0, zMax = 19.0, xMin = 424.0, xMax = 433.0 }
-- the ore belt: runs north only while ps_belt is weighed
K.belts[#K.belts + 1] = { id = "bs", name = "Srf Belt", x = 426.0, z0 = 31.0, z1 = 19.0,
    hw = 0.55, speed = 2.2, cur = 0, off = 0, pips = "Srf Pip ", npips = 6, zMin = 4.0,
    zMax = 36.0, hearX = 16.0, hum = "belt_s", humVol = 0.3, y = 8.85, pipY = 8.515,
    dirFn = function() return K.plateOn("ps_belt") and -1 or 0 end }
-- three surface data cores (8 -> 11)
S.coreIdx = {}
for _, c in ipairs({ vec3(358.0, 0.9, -42.0), vec3(441.0, 5.4, -17.6), vec3(382.0, 0.9, 42.0) }) do
    CORE_POS[#CORE_POS + 1] = c
    S.coreIdx[#S.coreIdx + 1] = #CORE_POS
end
-- doors (a bridge, a shed door, the relay gate) through the kit's normaliser
K.addDoor("Srf Bridge", { closedPos = vec3(359.9, -0.3, -22.0), openPos = vec3(372.0, -0.15, -22.0),
    speed = 0.0, offTex = "metal_blue", cond = function() return K.plateOn("ps_pad") end }) -- updateBridge drives it
K.addDoor("Srf Shed Door", { closedPos = vec3(438.0, 5.7, -23.0), openPos = vec3(438.0, 5.7, -24.9),
    speed = 2.0, cond = function() return K.bellRung("bS") end })
K.addDoor("Srf Gate", { x = 400.0, z = 9.0, y = 1.25, lift = 2.6,
    cond = function() return M().powered == true end })

-- SPARK follows higher on terraces and up the freight shaft
K.ext.cruiseY = function(p)
    local r = M().ride.phase
    if p.x > 200 then return p.y + 3.0 end
    if r == "rise" or r == "fade" or r == "close" then return math.max(4.2, p.y + 2.4) end
    return 4.2
end

-- ---- Build (once per process; geometry never re-spawns on reload) -------
local count = 0
local STRUCT_FILL = 0.03
-- Terrain slabs (no texture given, or "concrete" with a tint) take the outdoor materials
-- (ADR-038): turf for the green tints, cliff rock for the others. The tint only sets brightness.
local function blk(name, x0, x1, y0, y1, z0, z1, tex, tint, solid, mesh)
    local pos = vec3((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5)
    tex = tex or "concrete"
    local ground = tint and tex == "concrete"
    if ground then tex = tint.y > tint.x and "turf" or "cliff_rock" end
    K.box(name, pos, vec3(x1 - x0, y1 - y0, z1 - z0), tex, solid ~= false, false, mesh)
    if ground then
        local b = (tint.x + tint.y + tint.z) / 1.7
        forge.scene.setTint(name, vec3(b, b, b))
    elseif tint then
        forge.scene.setTint(name, tint)
        -- built shells on dark metal/panel textures keep a little fill:
        -- without it the tower reads black against the sky
        forge.scene.setEmissive(name, tint * STRUCT_FILL)
    end
    count = count + 1
end
local function prop(name, pos, scale, tex, solid, mesh)
    K.box(name, pos, scale, tex, solid, false, mesh)
    count = count + 1
end
-- The valley's rock is one set of meshes, srf_terr_* (tools/gen_terrain.py), placed by surface_dress.lua;
-- their triangles carry the player. Behind them stand unseen boxes, so that nothing fast gets through.
local function back(name, x0, x1, y0, y1, z0, z1)
    forge.scene.spawn(name, vec3((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5), vec3(0.001, 0.001, 0.001),
                      vec3((x1 - x0) * 0.5, (y1 - y0) * 0.5, (z1 - z0) * 0.5), "metal", false)
    count = count + 1
end

local function put(name, pos, model) -- a model to look at, no collider
    forge.scene.spawn(name, pos, vec3(1, 1, 1), vec3(0, 0, 0), "", false, model)
    count = count + 1
end

local function buildGround()
    back("Srf Ground W", 340, 361.5, -2, -0.3, -60, 60)
    -- (east of the ravine, left open over the rail cut and its tunnel: spillway.lua)
    back("Srf Ground E", 386, 460, -2, -0.3, -60, 0.0)
    back("Srf Ground E2", 386, 460, -2, -0.3, 4.0, 31.6)
    back("Srf Ground E3", 386, 414.4, -2, -0.3, 0.0, 4.0)
    back("Srf Ground E4", 456, 460, -2, -0.3, 0.0, 4.0)
    back("Srf Ground S", 386, 460, -2, -0.3, 41.4, 60)
    back("Srf Ground SW", 386, 395.6, -2, -0.3, 31.6, 41.4)
    back("Srf Ground SE", 404.4, 460, -2, -0.3, 31.6, 41.4)
    -- the head-house floor is built, not grown: exactly level round the lift's pit
    back("Srf Ground HW", 395.6, 398.5, -2, 0, 31.6, 41.4)
    back("Srf Ground HE", 401.5, 404.4, -2, 0, 31.6, 41.4)
    back("Srf Ground HN", 398.5, 401.5, -2, 0, 31.6, 34.0)
    back("Srf Ground HS", 398.5, 401.5, -2, 0, 39.0, 41.4)
    back("Srf Cliff N", 340, 460, -2, 14, -56, -50)
    back("Srf Cliff Bell", 427, 435, -1, 10, -50, -44.4)
    back("Srf Cliff S", 340, 460, -2, 14, 50, 56)
    back("Srf Cliff W", 344, 350, -2, 14, -50, 50)
    back("Srf Cliff E", 450, 456, -2, 14, -50, 50)
end

local function buildHeadHouse()
    local T = vec3(0.62, 0.62, 0.66)
    blk("Srf HH W", 395.6, 396.0, 0, 4.6, 31.6, 41.4, "panel", T)
    blk("Srf HH E", 404.0, 404.4, 0, 4.6, 31.6, 41.4, "panel", T)
    blk("Srf HH S", 396.0, 404.0, 0, 4.6, 41.0, 41.4, "panel", T)
    blk("Srf HH N1", 396.0, 398.0, 0, 4.6, 31.6, 32.0, "panel", T)
    blk("Srf HH N2", 402.0, 404.0, 0, 4.6, 31.6, 32.0, "panel", T)
    blk("Srf HH Lintel", 398.0, 402.0, 3.4, 4.6, 31.6, 32.0, "panel", T)
    blk("Srf HH Roof", 395.4, 404.6, 4.6, 5.0, 31.4, 41.6, "metal_dark")
    blk("Srf HH Sign", 398.4, 401.6, 3.92, 4.12, 31.5, 31.56, "metal_yellow", nil, false)
    blk("Srf HH Rail", 395.7, 404.3, 3.50, 3.57, 31.54, 31.60, "metal_dark", nil, false)
    for i, x in ipairs({ 396.96, 403.04 }) do -- the sliding door (yardDoor), open unless the lift is on its way up
        put("Srf Yard Door " .. i, vec3(x, 0.02, 31.50), "srf_yard_door")
        back("Srf Yard Door Box " .. i, x - 1.02, x + 1.02, 0.02, 3.44, 31.46, 31.54)
    end
    forge.scene.setEmissive("Srf HH Sign", vec3(1.4, 1.0, 0.15))
    -- the pit the freight lift rises out of
    blk("Srf Pit W", 398.5, 398.9, -3.8, 0, 34.0, 39.0, "metal_dark")
    blk("Srf Pit E", 401.1, 401.5, -3.8, 0, 34.0, 39.0, "metal_dark")
    blk("Srf Pit N", 398.9, 401.1, -3.8, 0, 34.0, 34.4, "metal_dark")
    blk("Srf Pit S", 398.9, 401.1, -3.8, 0, 38.6, 39.0, "metal_dark")
    blk("Srf Pit Floor", 398.5, 401.5, -4.0, -3.8, 34.0, 39.0, "metal_dark")
    forge.scene.spawn("Srf Lift", vec3(400, M().ride.sy, 36.5), vec3(2.1, 0.2, 4.1),
                      vec3(1.05, 0.1, 2.05), "metal_yellow", false, "kit_platform", { kinematic = true })
    forge.scene.setEmissive("Srf Lift", K.glow.metal_yellow)
    count = count + 1
end

local function buildRelay()
    local F = vec3(0.85, 0.83, 0.78)
    blk("Srf Fence N", 391, 409, 0, 2.6, -9.15, -8.85, "sheet_fence", nil)
    blk("Srf Fence W", 390.85, 391.15, 0, 2.6, -9, 9, "sheet_fence", nil)
    blk("Srf Fence E", 408.85, 409.15, 0, 2.6, -9, 0.1, "sheet_fence", nil) -- (the gap is the rail cart's gate,
    blk("Srf Fence E2", 408.85, 409.15, 0, 2.6, 3.9, 9, "sheet_fence", nil) -- spillway.lua)
    blk("Srf Fence SW", 391, 398.2, 0, 2.6, 8.85, 9.15, "sheet_fence", nil)
    blk("Srf Fence SE", 401.8, 409, 0, 2.6, 8.85, 9.15, "sheet_fence", nil)
    blk("Srf Gate Post W", 398.0, 398.4, 0, 5.4, 8.8, 9.2, "metal_dark")
    blk("Srf Gate Post E", 401.6, 402.0, 0, 5.4, 8.8, 9.2, "metal_dark")
    blk("Srf Gate Lintel", 398.0, 402.0, 5.4, 5.8, 8.8, 9.2, "metal_dark")
    prop("Srf Gate", vec3(400, 1.25, 9.0), vec3(3.2, 2.5, 0.25), "metal_red", true, "door")
    -- the tower: four legs, decks, an antenna and a beacon (seen from anywhere)
    local lattice = forge.scene.has_model("srf_tower")
    if lattice then forge.scene.spawn("Srf Tower", vec3(400, 0, -3), vec3(1, 1, 1), vec3(0, 0, 0), "", false, "srf_tower") end
    for i, c in ipairs({ { 398.2, -4.8 }, { 401.8, -4.8 }, { 398.2, -1.2 }, { 401.8, -1.2 } }) do
        if lattice then -- the legs you see are the model's; the boxes stay as its colliders
            forge.scene.spawn("Srf Tower Leg " .. i, vec3(c[1], 12, c[2]), vec3(0.001, 0.001, 0.001), vec3(0.25, 12, 0.25),
                              "metal", false)
        else
            blk("Srf Tower Leg " .. i, c[1] - 0.25, c[1] + 0.25, 0, 24, c[2] - 0.25, c[2] + 0.25, "metal", vec3(0.75, 0.72, 0.70))
        end
        blk("Srf Tower Strip " .. i, c[1] - 0.06, c[1] + 0.06, 0.5, 23.5, c[2] - 0.29, c[2] - 0.25,
            "metal_white", nil, false)
    end
    for i, y in ipairs({ 8, 16 }) do
        blk("Srf Tower Deck " .. i, 397.9, 402.1, y, y + 0.3, -5.1, -0.9, "grate", vec3(0.7, 0.7, 0.7))
    end
    blk("Srf Tower Top", 397.6, 402.4, 24, 24.5, -5.4, -0.6, "metal_dark")
    if not lattice then
        blk("Srf Tower Mast", 399.85, 400.15, 24.5, 30.5, -3.15, -2.85, "metal")
        blk("Srf Tower Dish", 398.6, 401.4, 20.0, 22.8, -0.95, -0.75, "metal_white", nil, false)
    end
    prop("Srf Beacon", vec3(400, 31.0, -3.0), vec3(0.9, 0.9, 0.9), "metal_red", false, "lamp")
    -- the transmitter (inside the yard) and the junction (outside the gate)
    prop("Srf Transmitter", vec3(400, 0.6, 1.5), vec3(1.4, 1.2, 0.8), "metal_red", true, "console")
    forge.scene.setRotation("Srf Transmitter", vec3(0, 180, 0)) -- its panel faces the gate
    blk("Srf Junction", 403.2, 408.8, 0, 0.8, 10.7, 11.7, "metal_dark", nil, true, "srf_junction")
    for i, s in ipairs(SEATS) do
        prop(s.name, vec3(s.seat.x, s.seat.y + 0.1, s.seat.z), vec3(1.0, 0.9, 1.0), "metal_yellow",
             false, "socket")
        blk("Srf Cable " .. i, s.seat.x - 0.08, s.seat.x + 0.08, 0.0, 0.06, 9.2, 10.7, "metal_dark",
            nil, false)
    end
    blk("Srf Cable In", 405.92, 406.08, 0.0, 0.06, -1.2, 8.8, "metal_dark", nil, false)
    blk("Srf Cable Cross", 401.8, 406.08, 0.0, 0.06, -1.28, -1.12, "metal_dark", nil, false)
    -- Wren's camp, west of the gate
    -- the canvas itself is the collider: the tent is open at the front
    forge.scene.spawn("Srf Tent", vec3(390.2, 0.95, 15.8), vec3(3.2, 1.9, 3.2), vec3(0, 0, 0), "", false, "srf_tent",
                      { collider = "mesh" })
    count = count + 1
    prop("Srf Camp Crate 1", vec3(392.6, 0.35, 15.6), vec3(0.7, 0.7, 0.7), "crate", true, "crate")
    prop("Srf Camp Crate 2", vec3(393.2, 0.25, 16.5), vec3(0.5, 0.5, 0.5), "crate", true, "crate")
    prop("Srf Camp Lamp", vec3(392.6, 0.95, 15.6), vec3(0.3, 0.5, 0.3), "metal_yellow", true, "lamp")
    forge.scene.setEmissive("Srf Camp Lamp", vec3(2.0, 1.4, 0.4))
end

local function buildRavine()
    -- the far rock (mesa) with SPARK's pad on top + a blue beacon you CAN see
    -- (wide top: a ray from the ground that clears the rim passes OVER the pad)
    back("Srf Mesa", 357.3, 362.2, -0.5, 4.2, -32.5, -27.8)
    blk("Srf Mesa Beacon", 362.6, 362.85, 4.5, 6.6, -27.4, -27.15, "metal_blue", nil, false)
    forge.scene.setEmissive("Srf Mesa Beacon", vec3(0.25, 0.8, 2.6))
    -- the bridge's seats in both banks (tools/blender/build_outdoor.py)
    put("Srf Bridge West", vec3(366, 0, -22), "srf_bridge_west")
    put("Srf Bridge East", vec3(378, 0, -22), "srf_bridge_east")
    back("Srf Bridge Seat W", 364.4, 366.0, -1.6, 0, -24.0, -20.0)
    back("Srf Bridge Seat E", 378.0, 379.4, -1.6, 0, -24.0, -20.0)
    for i, z in ipairs({ -23.72, -20.28 }) do
        back("Srf Bridge Runway " .. i, 359.2, 364.4, -0.2, 0.2, z - 0.24, z + 0.24)
        back("Srf Bridge Post " .. i, 378.22, 378.42, 0, 1.2, (z > -22 and -20.5 or -23.5) - 0.1, (z > -22 and -20.5 or -23.5) + 0.1)
    end
    back("Srf Bridge Drive", 362.7, 364.5, 0, 0.9, -19.95, -19.1)
    back("Srf Bridge Mast", 364.95, 365.55, 0, 2.7, -24.6, -24.05)
    -- the bridge itself: "Srf Bridge" is the 12 m box that carries people, unseen; what you see are two
    -- telescoping sections (updateBridge), which lie on the far bank until SPARK's pad calls them
    back("Srf Bridge", 353.9, 365.9, -0.45, -0.15, -23.2, -20.8)
    put("Srf Bridge B", vec3(362.8, -0.03, -22), "srf_bridge_b")
    put("Srf Bridge A", vec3(362.7, 0, -22), "srf_bridge_a")
    put("Srf Bridge Lamp", vec3(365.25, 2.93, -24.3), "srf_lamp_lens")
    -- the lookout: 1 m ledges up to a 6 m top, set back 6 m from the edge (all in the terrain mesh)
    back("Srf Lookout", 384.8, 387.4, -0.5, 5.7, -29.3, -26.7)
end

local function buildLedge()
    -- terrace B (4.5 m) and the earth ramp up to it from the west are terrain
    back("Srf Ledge", 419.2, 444, -0.5, 4.2, -26.8, -17.2)
    -- the shed (door on its west face) and the cell inside
    local W = vec3(0.66, 0.56, 0.48)
    blk("Srf Shed W1", 437.85, 438.15, 4.5, 7.5, -26.0, -23.8, "panel", W)
    blk("Srf Shed W2", 437.85, 438.15, 4.5, 7.5, -22.2, -20.0, "panel", W)
    blk("Srf Shed Lintel", 437.85, 438.15, 6.9, 7.5, -23.8, -22.2, "panel", W)
    blk("Srf Shed E", 442.85, 443.15, 4.5, 7.5, -26.0, -20.0, "panel", W)
    blk("Srf Shed N", 438.15, 442.85, 4.5, 7.5, -26.15, -25.85, "panel", W)
    blk("Srf Shed S", 438.15, 442.85, 4.5, 7.5, -20.15, -19.85, "panel", W)
    blk("Srf Shed Roof", 437.6, 443.4, 7.5, 7.8, -26.4, -19.6, "metal_dark")
    prop("Srf Shed Door", vec3(438.0, 5.7, -23.0), vec3(0.2, 2.4, 1.6), "metal_red", true)
    -- the bell on the north cliff face, on a bracket
    prop("Srf Bell", vec3(431.0, 7.0, -43.2), vec3(2.0, 2.0, 1.4), "metal_orange", true, "bell")
    blk("Srf Bell Bracket", 430.7, 431.3, 8.0, 8.4, -44.0, -42.6, "metal_dark")
    blk("Srf Bell Plate", 429.8, 432.2, 5.6, 8.6, -44.05, -43.95, "metal_dark", nil, false)
end

local function buildBelt()
    -- terrace C (2.5 m), its ramp and the ore shelf (6 m) are terrain
    back("Srf Terrace C", 415.2, 423.2, -0.5, 2.2, 9.2, 26.8)
    back("Srf Ore Shelf", 434.6, 446, -0.5, 5.7, 7.4, 31.6)
    -- the arc yard: electrified floor (red), fenced north and south
    -- loose slabs over a glowing bed (tools/gen_crust.py) to look at, the old flat box to stand on
    back("Srf Arc Floor", 424, 433, -0.1, 0.05, 6, 33)
    put("Srf Arc Crust", vec3(428.5, -0.02, 19.5), "srf_crust_yard")
    for i, f in ipairs({ { "N", 424, 433, 5.85, 6.15 }, { "S", 424, 433, 32.85, 33.15 },
                         { "W1", 423.85, 424.15, 6.15, 8.0 }, { "W2", 423.85, 424.15, 28.0, 32.85 } }) do
        blk("Srf Arc Fence " .. f[1], f[2], f[3], 0, 2.2, f[4], f[5], "sheet_fence")
        blk("Srf Arc Band " .. i, f[2] - 0.02, f[3] + 0.02, 1.72, 2.0, f[4] - 0.02, f[5] + 0.02, "hazard", nil, false)
    end
    -- the belt on its gantry: a hopper tower at the south end, legs east
    blk("Srf Hopper", 424.8, 427.2, 0, 8.44, 29.4, 32.6, "metal_dark")
    prop("Srf Belt", vec3(426.0, 8.47, 25.0), vec3(1.1, 0.06, 12.0), "belt", true)
    for i, z in ipairs({ 25.0, 21.0 }) do
        blk("Srf Gantry Leg " .. i, 426.65, 426.95, 0.05, 8.44, z - 0.15, z + 0.15, "metal_dark")
    end
    blk("Srf Gantry Beam", 425.3, 426.95, 8.2, 8.44, 20.85, 25.15, "metal_dark")
    for i = 1, 6 do
        prop("Srf Pip " .. i, vec3(426.0, 8.515, 30.0), vec3(0.8, 0.02, 0.1), "metal_white", false)
    end
    -- where the cell lands if nothing catches it: SPARK's blue drop mark
    blk("Srf Drop Mark", 425.4, 426.6, 0.05, 0.08, 15.4, 16.6, "metal_blue", nil, false, "kit_pad")
    -- the cradle on the terrace edge (SPARK's deposit point)
    prop("Srf Cradle", vec3(423.5, 2.95, 16.0), vec3(1.0, 0.9, 1.0), "metal_orange", false, "socket")
    for i, c in ipairs({ { 424.8, 7.2 }, { 432.0, 7.2 }, { 432.0, 31.6 }, { 424.8, 27.0 } }) do
        prop("Srf Tesla " .. i, vec3(c[1], 1.15, c[2]), vec3(0.7, 2.4, 0.7), "metal_white", true, "tesla")
    end
end

local function spawnMovables()
    for _, c in ipairs(CELLS) do
        forge.scene.spawn(c.name, c.pos, vec3(0.5, 0.7, 0.5), vec3(0.25, 0.35, 0.25), "metal_yellow",
                          true, "battery", { lockRotation = true })
        forge.scene.setEmissive(c.name, vec3(1.8, 1.4, 0.12))
        count = count + 1
    end
    K.box(CRATE_S2.name, CRATE_S2.pos, vec3(0.5, 0.5, 0.5), "crate", true, true, "crate")
    -- Wren: the quest-giver (a relay-keeper robot), with a box collider of his own
    -- wren_bot: an original robot (tools/gen_wren.py); the knight is the fallback
    local wrenModel = forge.scene.has_model("wren_bot") and "wren_bot" or "knight"
    forge.scene.spawn("Wren", vec3(394.5, 0.0, 13.0), vec3(1, 1, 1), vec3(0, 0, 0), "", false, wrenModel)
    forge.scene.spawn("Wren Body", vec3(394.5, 0.9, 13.0), vec3(0.001, 0.001, 0.001),
                      vec3(0.35, 0.9, 0.35), "metal", false)
    forge.anim.play("Wren", "Idle", { fade = 0 })
    count = count + 3
end

local buildLines -- (with the feeds, below)
local buildShaft -- (with the ride, below)
local function build()
    if SURFACE_BUILT then return end
    SURFACE_BUILT = true
    buildGround()
    buildHeadHouse()
    buildRelay()
    buildRavine()
    buildLedge()
    buildBelt()
    spawnMovables()
    if SURFACE_DRESS then count = count + SURFACE_DRESS(K) end
    buildLines()
    buildShaft()
    SURFACE_ENTITIES = count + 3 -- + the cores spawned by buildRooms
    forge.log("surface built: " .. SURFACE_ENTITIES .. " entities")
end

-- ---- The feeds: what ties the three sites to the junction ------------------
-- tools/gen_srf_lines.py says where the poles, cabinets, cables and lamps stand (SURFACE_LINES). A FEED's lamps
-- run alight from its site to the bench when its cell is seated; a SIGNAL cable's when its switch is on.
forge.include("assets/scripts/surface_lines.lua")
local GOLD, READY, MISSING = vec3(2.6, 1.9, 0.25), vec3(0.6, 4.0, 1.0), vec3(1.5, 0.13, 0.08)
local FEED_NAMES = { "the ravine", "the north shed", "the ore belt" }
local GROUPS = {} -- { id, lamps = {names}, on = fn, col, lit }

local function turned(x, z, yaw) -- a point of a model, turned with it
    local a = math.rad(yaw)
    return x * math.cos(a) + z * math.sin(a), z * math.cos(a) - x * math.sin(a)
end

buildLines = function()
    if not (SURFACE_LINES and forge.scene.has_model("srf_pole")) then return end
    local function model(name, x, y, z, yaw, mesh, s)
        forge.scene.spawn(name, vec3(x, y, z), vec3(s or 1, s or 1, s or 1), vec3(0, 0, 0), "", false, mesh, { yaw = yaw })
        count = count + 1
    end
    local function solid(name, x, y, z, hx, hy, hz, yaw)
        forge.scene.spawn(name, vec3(x, y, z), vec3(0.001, 0.001, 0.001), vec3(hx, hy, hz), "metal", false, nil, { yaw = yaw })
        count = count + 1
    end
    model("Srf Lines", 400, 0, 0, 0, "srf_lines")
    for k, f in ipairs(SURFACE_LINES.feeds) do
        local x, y, z, yaw = f.cabinet[1], f.cabinet[2], f.cabinet[3], f.cabinet[4]
        model("Srf Feeder " .. k, x, y, z, yaw, "srf_feeder")
        solid("Srf Feeder Box " .. k, x, y + 0.82, z, 0.52, 0.82, 0.31, yaw)
        local px, pz = turned(-0.205, 0.246, yaw)
        model("Srf Feeder Plate " .. k, x + px, y + 1.40, z + pz, yaw + 180, "srf_sign_plate_" .. k)
        px, pz = turned(0.30, -0.02, yaw)
        model("Srf Feed " .. k .. " 0", x + px, y + 1.68, z + pz, 0, "srf_lamp_lens")
        for i, q in ipairs(f.poles) do
            local name = k .. " " .. i
            model("Srf Pole " .. name, q[1], q[2], q[3], q[4], "srf_pole")
            solid("Srf Pole Box " .. name, q[1], q[2] + 1.5, q[3], 0.10, 1.5, 0.10, 0)
            px, pz = turned(0, 0.114, q[4])
            model("Srf Pole Plate " .. name, q[1] + px, q[2] + 2.05, q[3] + pz, q[4] + 180, "srf_sign_plate_" .. k)
            px, pz = turned(0, 0.105, q[4])
            model("Srf Feed " .. name, q[1] + px, q[2] + 3.23, q[3] + pz, 0, "srf_lamp_lens")
        end
    end
    -- the panel over the bench: a column per feed, a lamp over each
    model("Srf Bench Frame", 406, 0, 10.27, 0, "srf_bench_frame")
    model("Srf Bench Panel", 406, 2.51, 10.322, 180, "srf_sign_bench")
    for i, x in ipairs({ -2.68, 2.68 }) do solid("Srf Bench Post " .. i, 406 + x, 1.6, 10.27, 0.08, 1.6, 0.08, 0) end
    for k = 1, 3 do model("Srf Feed Lamp " .. k, 406 + (k - 2) * 1.733, 3.11, 10.29, 0, "srf_lamp_lens", 1.25) end
    for name, list in pairs(SURFACE_LINES.signals) do
        for i, q in ipairs(list) do model("Srf Signal " .. name .. " " .. i, q[1], q[2], q[3], 0, "srf_lamp_lens", 0.62) end
    end
    -- the boards: a map at the camp, and at each site what it is
    for _, b in ipairs({ { "map", 396.2, 18.6, 200 }, { "feed_1", 385.2, -15.9, 165 }, { "feed_2", 407.6, -15.4, 140 },
                         { "feed_3", 406.6, 20.6, 40 } }) do
        local y = 0
        local _, d = forge.physics.raycast(vec3(b[2], 3, b[3]), vec3(0, -1, 0), 6, true)
        if d and b[1] ~= "map" then y = 3 - d end
        if b[1] ~= "map" then -- (the camp's post is surface_dress.lua's)
            model("Srf Board " .. b[1], b[2], y, b[3], b[4], "srf_sign")
            solid("Srf Board Box " .. b[1], b[2], y + 0.77, b[3], 0.59, 0.77, 0.05, b[4])
        end
        model("Srf Board Face " .. b[1], b[2], y, b[3], b[4], "srf_sign_" .. b[1])
    end
    -- the same three lamps on every side of the tower, for the whole valley to see which feed is still dark
    for k = 1, 3 do
        local y = 16.1 - k * 1.9
        for i = 0, 3 do
            local px, pz = turned(0.55, 2.05, i * 90)
            model("Srf Mast Lamp " .. k .. " " .. i, 400 + px, y, -3 + pz, 0, "srf_lamp_lens", 6.0)
            px, pz = turned(-0.75, 1.98, i * 90)
            model("Srf Mast Plate " .. k .. " " .. i, 400 + px, y + 0.5, -3 + pz, i * 90 + 180, "srf_sign_plate_" .. k, 5.0)
        end
    end
end

local function lineGroups() -- rebuilt on every load, so a hot reload keeps working
    GROUPS = {}
    if not (SURFACE_LINES and forge.scene.has_model("srf_pole")) then return end
    for k, f in ipairs(SURFACE_LINES.feeds) do
        local g = { feed = k, cell = CELLS[k].name, lamps = {}, col = GOLD, rate = 5.0 }
        for i = 0, #f.poles do g.lamps[#g.lamps + 1] = "Srf Feed " .. k .. " " .. i end
        g.on = function() return M().pinned[g.cell] ~= nil end
        GROUPS[#GROUPS + 1] = g
    end
    for name, list in pairs(SURFACE_LINES.signals) do
        local g = { lamps = {}, rate = 9.0 }
        for i = 1, #list do g.lamps[i] = "Srf Signal " .. name .. " " .. i end
        if name == "pad" then
            g.col, g.on = vec3(0.35, 1.2, 4.2), function() return K.plateOn("ps_pad") end
        elseif name == "bell" then
            g.col, g.on = READY, function() return K.bellRung("bS") end
        else
            g.col, g.on = vec3(4.0, 1.7, 0.25), function() return K.plateOn("ps_belt") end
        end
        GROUPS[#GROUPS + 1] = g
    end
end

local function updateLines(dt)
    local m = M()
    m.lit = m.lit or {}
    m.lineT = (m.lineT or 0) + dt
    for gi, g in ipairs(GROUPS) do
        local n = #g.lamps
        local was = m.lit[gi]
        local now = g.on() and math.min((was or 0) + dt * g.rate, n + 1) or 0
        if was == nil or math.floor(now) ~= math.floor(was) then
            for i, name in ipairs(g.lamps) do
                forge.scene.setEmissive(name, i <= now and g.col or vec3(0.02, 0.02, 0.02))
            end
            if g.feed then
                local at = "Srf Feed Lamp " .. g.feed
                forge.scene.setEmissive(at, now >= n + 1 and READY or MISSING)
                for i = 0, 3 do forge.scene.setEmissive("Srf Mast Lamp " .. g.feed .. " " .. i, now >= n + 1 and READY or MISSING) end
                if was and now >= n + 1 then
                    forge.audio.play_at("assets/sounds/chime.wav", vec3(406 + (g.feed - 2) * 1.733, 3.1, 10.3), 0.8, 1.2)
                elseif was and now > 0 then
                    forge.audio.play_at("assets/sounds/charge_click.wav", forge.scene.getPosition(g.lamps[math.min(math.floor(now) + 1, n)]), 0.7, 0.9)
                end
            end
        end
        m.lit[gi] = now
        -- a site that still has its cell blinks: here is one to fetch
        if g.feed and now == 0 and Missions.status("signal") == 1 then
            local k = (m.lineT + g.feed * 0.4) % 1.6 < 0.2
            if k ~= g.blink then
                g.blink = k
                forge.scene.setEmissive(g.lamps[1], k and vec3(5.0, 3.6, 0.5) or vec3(0.3, 0.2, 0.03))
            end
        end
    end
end

-- ---- Cells, the junction, the tower --------------------------------------
local function cellAtSeat(cellName)
    local at = forge.scene.getPosition(cellName)
    for _, s in ipairs(SEATS) do
        local dx, dy, dz = at.x - s.seat.x, at.y - s.seat.y, at.z - s.seat.z
        if dx * dx + dz * dz < 0.12 and math.abs(dy) < 0.35 and K.state.sockets[s.id] == true then
            return s
        end
    end
    return nil
end
S.cellAtSeat = cellAtSeat

local function seatedCount()
    local n = 0
    for _, c in ipairs(CELLS) do if M().pinned[c.name] then n = n + 1 end end
    return n
end
S.seatedCount = seatedCount
S.viewDistance = SUR.far
function S.leave() setLocation("facility") end -- (back to the title)

local function setPowerLook(on)
    local col = on and vec3(0.3, 2.2, 0.6) or vec3(0, 0, 0)
    for i = 1, 4 do forge.scene.setEmissive("Srf Tower Strip " .. i, on and vec3(1.6, 1.3, 0.2) or col) end
    forge.scene.setTexture("Srf Beacon", on and "metal_green" or "metal_red")
    forge.scene.setEmissive("Srf Beacon", on and vec3(0.6, 4.0, 1.0) or vec3(0.5, 0.05, 0.03))
    forge.scene.setTexture("Srf Transmitter", on and "metal_orange" or "metal_red")
    forge.scene.setEmissive("Srf Cable In", on and vec3(1.4, 1.1, 0.15) or col)
    forge.scene.setEmissive("Srf Cable Cross", on and vec3(1.4, 1.1, 0.15) or col)
    if on then
        forge.render.light("srf_tower1", vec3(400, 9, -3), vec3(3.0, 2.4, 0.5), 9.0)
        forge.render.light("srf_tower2", vec3(400, 25, -3), vec3(3.0, 2.4, 0.5), 9.0)
        forge.render.light("srf_beacon", vec3(400, 31, -3), vec3(0.6, 4.0, 1.0), 12.0)
    else
        forge.render.clear_light("srf_tower1")
        forge.render.clear_light("srf_tower2")
        forge.render.light("srf_beacon", vec3(400, 31, -3), vec3(1.6, 0.15, 0.1), 6.0)
    end
end

local function powerUp(quiet)
    local m = M()
    if m.powered then return end
    m.powered = true
    setPowerLook(true)
    forge.log("relay: POWERED (three cells seated)")
    if not quiet then
        m.powerT = 2.5
        forge.audio.play("assets/sounds/power_up.wav", 1.0, 0.8)
        forge.audio.play("assets/sounds/secret.wav", 0.8)
        forge.audio.play_at("assets/sounds/gong.wav", vec3(400, 10, -3), 1.0, 0.6)
        forge.fx.burst(vec3(400, 24.5, -3), 40, vec3(2.0, 1.6, 0.3))
        forge.fx.burst(vec3(400, 31, -3), 30, vec3(0.4, 2.4, 0.8))
        forge.camera.shake(0.3)
        forge.hud.toast("THE RELAY IS LIVE", 3.5)
        if not m.talk then VOICE.say("w.all", { p = 2, after = 0.2 }) end
        K.drone.celebrateT = 6.0 -- SPARK's reunion orbit
        K.mood("happy", 1.2)
    end
end

local function pinCell(cellName, quiet)
    local s = cellAtSeat(cellName)
    -- Every cell belongs to the seat with its own number: put into another one, it slides over.
    local put = s
    for k, c in ipairs(CELLS) do if c.name == cellName then s = SEATS[k] end end
    if not s then return end
    M().pinned[cellName] = s.id
    M().glide = M().glide or {}
    if put and put ~= s and not quiet then
        M().glide[cellName] = { from = put.seat, t = 0.0 }
        forge.audio.play_at("assets/sounds/whine_mid.wav", s.seat, 0.5, 1.2)
    else
        forge.scene.setPosition(cellName, s.seat)
    end
    local i = tonumber(s.id:sub(-1))
    forge.scene.setEmissive("Srf Cable " .. i, vec3(1.4, 1.1, 0.15))
    if not quiet then
        forge.fx.burst(s.seat, 18, vec3(2.0, 1.6, 0.3))
        forge.audio.play_at("assets/sounds/clunk.wav", s.seat, 1.0, 0.8)
    end
    forge.log("relay: " .. cellName .. " locked into " .. s.id)
    for k, c in ipairs(CELLS) do
        if c.name == cellName and not quiet and seatedCount() < 3 then
            forge.hud.toast("FEED " .. k .. " IS LIVE", 2.5)
            -- Wren sees the lamps come on
            if not M().talk then
                VOICE.say("w.f" .. k, { p = 2, after = 0.2 })
            end
        end
    end
    if not quiet then VOICE.say("s.f" .. seatedCount(), { once = true, after = 0.8, ttl = 20.0 }) end
    if seatedCount() >= 3 then powerUp(quiet) end
end

local function seatOf(id)
    for _, s in ipairs(SEATS) do if s.id == id then return s end end
end

-- A locked cell stays seated: pinned every frame, and the glove lets go.
local function updatePins(dt)
    local m = M()
    m.lockBeepT = math.max(m.lockBeepT - dt, 0)
    for name, sid in pairs(m.pinned) do
        local s = seatOf(sid)
        local gl = m.glide and m.glide[name]
        if gl then
            gl.t = gl.t + dt
            local k = math.min(gl.t / 0.7, 1.0)
            local e = k * k * (3 - 2 * k)
            forge.scene.setPosition(name, vec3(gl.from.x + (s.seat.x - gl.from.x) * e, s.seat.y + 0.32 * math.sin(math.pi * k), gl.from.z + (s.seat.z - gl.from.z) * e))
            if k >= 1.0 then m.glide[name] = nil forge.audio.play_at("assets/sounds/clunk.wav", s.seat, 1.0, 0.9) end
        elseif forge.player.holding() == name then
            forge.player.drop()
            if m.lockBeepT <= 0 then
                m.lockBeepT = 1.0
                forge.audio.play("assets/sounds/beep_no.wav", 0.7)
                forge.hud.toast("The junction has locked that cell in.", 2.0)
            end
        end
        local at = forge.scene.getPosition(name)
        local dx, dy, dz = at.x - s.seat.x, at.y - s.seat.y, at.z - s.seat.z
        if not gl and dx * dx + dy * dy + dz * dz > 0.0004 then
            forge.scene.setPosition(name, s.seat)
            local id = forge.scene.bodyId(name)
            if id ~= 0 then forge.physics.set_velocity(id, vec3(0, 0, 0)) end
        end
    end
end

-- ---- SIGNAL ----------------------------------------------------------------
local function surfaceCores()
    local n = 0
    for _, i in ipairs(S.coreIdx) do if K.cores.got[i] then n = n + 1 end end
    return n
end
local function cellObjective(id, cellName, text)
    return { id = id, text = text, done = function() return cellAtSeat(cellName) ~= nil end }
end
Missions.define({
    id = "signal", title = "SIGNAL", sub = "power the relay", ordered = false,
    objectives = {
        cellObjective("ravine", "Cell A", "Feed 1: the cell across the ravine"),
        cellObjective("shed", "Cell B", "Feed 2: the cell in the north shed"),
        cellObjective("belt", "Cell C", "Feed 3: the cell on the ore belt"),
        { id = "transmit", text = "Send the signal from the tower",
          hidden = function() return not M().powered end },
        { id = "cores", optional = true,
          text = function() return "Optional: surface data cores  " .. surfaceCores() .. "/3" end,
          done = function() return surfaceCores() >= 3 end },
    },
    onObjective = function(oid, quiet)
        for _, c in ipairs(CELLS) do
            if c.obj == oid then pinCell(c.name, quiet) end
        end
    end,
    onComplete = function(quiet)
        local m = M()
        m.transmitted = true
        -- ADR-034: the caravan answers; the run ends on the Spillway now
        if SPILLWAY then SPILLWAY.onSignal(quiet) elseif not quiet then m.winT = 2.2 end
    end,
})

-- ---- Wren: the quest-giver --------------------------------------------------
local WREN = vec3(394.5, 0.0, 13.0)
local OFFER = {}
for i = 1, 6 do OFFER[i] = VOICE.text("w.o" .. i) end
local TIPS = { ravine = VOICE.text("w.t1"), shed = VOICE.text("w.t2"), belt = VOICE.text("w.t3") }

local function wrenPlay(clip, loop)
    local m = M()
    if forge.anim.play("Wren", clip, { loop = loop, fade = 0.25 }) then
        m.wrenAnim = clip
    end
end

local function startTalk(lines, onDone)
    local m = M()
    m.talk = { lines = lines, i = 0, t = 0, onDone = onDone }
    wrenPlay("Interact", false)
    forge.audio.play_at("assets/sounds/chirp_hint.wav", vec3(WREN.x, 1.5, WREN.z), 0.5, 0.8)
end

local function talkNext()
    local m = M()
    local tk = m.talk
    if not tk then return end
    tk.i = tk.i + 1
    local line = tk.lines[tk.i]
    if not line then
        m.talk = nil
        if tk.onDone then tk.onDone() end
        return
    end
    tk.t = math.max(2.0 + #line * 0.045, VOICE.lengthOf("WREN", line) + 0.4)
    forge.hud.say("WREN", line, tk.t)
    forge.log("wren: " .. line)
end

-- What lies about in the valley (pack.lua)
PACK_SPOTS = PACK_SPOTS or {}
for _, q in ipairs({ { "v_tent", "scrap", 1, 392.7, 0.0, 14.6 }, { "v_ledge", "wire", 1, 424.0, 4.5, -20.6 }, { "v_bank", "scrap", 2, 357.4, 0.3, -40.6 },
                     { "v_shed", "wire", 1, 398.0, 0.0, -26.4 }, { "v_terr", "scrap", 1, 416.6, 2.5, 25.8 }, { "v_corner", "wire", 1, 441.6, 0.3, 37.6 },
                     { "v_e1", nil, 0, 401.6, 0.0, 14.2 }, { "v_e2", nil, 0, 383.0, 0.0, -21.0 }, { "v_e3", nil, 0, 412.0, 0.4, -13.0 },
                     -- small places off the path (surface_dress.lua)
                     { "v_cleft", "glass", 1, 397.9, 3.2, -42.6 }, { "v_cart", "scrap", 2, 438.6, 0.8, 35.0 }, { "v_seat", "wire", 1, 364.6, 0.2, 30.2 },
                     { "v_cache", "scrap", 1, 438.6, 1.5, -6.8 }, { "v_cache2", "wire", 1, 439.6, 0.9, -10.4 }, { "v_chest", "scrap", 2, 356.6, 2.5, 14.2 } }) do
    PACK_SPOTS[#PACK_SPOTS + 1] = { id = q[1], land = "valley", kind = q[2], n = q[3], at = vec3(q[4], q[5], q[6]) }
end

-- One E press on Wren: start a conversation (or step to the next line).
function S.talkToWren()
    local m = M()
    if m.talk then talkNext() return end
    local st = Missions.status("signal")
    if st == 0 then
        Missions.start("signal")
        if PACK and PACK.mem and not PACK.mem().map then -- his last line is about it
            PACK.mem().map = true
            for z = VAULT.checkpoints[math.min(VAULT.facilityCps, #VAULT.checkpoints)].z - 14, 6, 6 do BOOK.see(BOOK.SHEETS[1], 0, z, 12) end -- (the Vault, as far as he flew with us)
        end
        startTalk(OFFER, nil)
    elseif st == 1 then
        if m.powered then
            startTalk({ "It's humming. The gate is open. Use the transmitter." })
        else
            local n = seatedCount()
            local first = ({ [0] = "Three feeds. Ravine, north shed, ore belt.",
                             [1] = "One feed is live. Two to go.", [2] = "One more feed." })[n]
            local missing = {}
            for _, c in ipairs(CELLS) do
                if not Missions.isDone("signal", c.obj) then missing[#missing + 1] = c.obj end
            end
            if #missing == 0 then missing = { "belt" } end
            m.tipIdx = m.tipIdx % #missing + 1
            startTalk({ first, TIPS[missing[m.tipIdx]] })
        end
    else
        startTalk({ SPILLWAY and SPILLWAY.wrenLine() or "They heard us. Thank you, UNIT-7." })
    end
    talkNext()
end

local function updateWren(dt, pp)
    local m = M()
    -- face the player when near; otherwise watch the arrival path
    local dx, dz = pp.x - WREN.x, pp.z - WREN.z
    local want = (dx * dx + dz * dz < 64) and math.deg((math.atan2 or math.atan)(dx, dz)) or 200
    local turn = (want - m.wrenYaw + 180) % 360 - 180
    local step = 150 * dt
    if turn > step then turn = step elseif turn < -step then turn = -step end
    m.wrenYaw = m.wrenYaw + turn
    forge.scene.setRotation("Wren", vec3(0, m.wrenYaw, 0))
    -- one-shot clips fade back to the idle
    if m.wrenAnim ~= "Idle" then
        local t, len = forge.anim.time("Wren")
        if t and len and t >= len - 0.3 then wrenPlay("Idle", true) end
    end
    local tk = m.talk
    if tk then
        tk.t = tk.t - dt
        if tk.t <= 0 then talkNext() end
    end
end

-- ---- The freight-lift ride (facility -> Surface) -----------------------------
local FL = { x = X, z = -269.65, y0 = 0.1, y1 = 8.6 } -- facility lift centre / top of the ride
local SL = { x = 400.0, z = 36.5, y0 = -3.4, y1 = -0.1 } -- the Surface lift
local function onFreightLift(p)
    return math.abs(p.x - FL.x) < 1.0 and p.z < -267.9 and p.z > -271.5 and p.y < FL.y0 + 1.6
end

-- The shaft above the landing is the Surface's to dress: its concrete stands back, the old wall boxes stay as
-- unseen colliders. What moves: a counterweight, four sheaves, and the light of the lamps one passes.
local SHAFT = { lamps = {}, sheaves = {} }
for i = 0, 4 do
    local s = i % 2 == 0 and -1 or 1
    SHAFT.lamps[i + 1] = vec3(FL.x + s * 1.55, 4.55 + i * 1.95, FL.z + s * 0.95)
end

buildShaft = function()
    if not forge.scene.has_model("srf_shaft") then return end
    for _, w in ipairs({ { "W", FL.x - 1.5, FL.x - 1.1, -271.8, -267.4 }, { "E", FL.x + 1.1, FL.x + 1.5, -271.8, -267.4 },
                         { "N", FL.x - 1.5, FL.x + 1.5, -272.2, -271.8 }, { "S", FL.x - 1.5, FL.x + 1.5, -267.6, -267.2 } }) do
        forge.scene.destroy("Shaft 17 " .. w[1])
        back("Shaft 17 " .. w[1], w[2], w[3], 3.4, 12.0, w[4], w[5])
    end
    for i = 1, 4 do
        for _, side in ipairs({ "W", "E" }) do
            if forge.scene.exists("Shaft 17 Strip " .. side .. i) then forge.scene.destroy("Shaft 17 Strip " .. side .. i) end
        end
    end
    put("Srf Shaft", vec3(FL.x, 0, FL.z), "srf_shaft")
    put("Srf Counterweight", vec3(FL.x + 1.71, 11.4, FL.z - 1.75), "srf_counterweight")
    for i, q in ipairs({ { -1.17, -1.525 }, { 1.17, -1.525 }, { -1.17, 1.525 }, { 1.17, 1.525 } }) do
        put("Srf Sheave " .. i, vec3(FL.x + q[1], 12.95, FL.z + q[2]), "srf_sheave")
    end
end

local function shaftLights(on)
    for i, p in ipairs(SHAFT.lamps) do
        if on then forge.render.light("srf_shaft" .. i, p, vec3(11, 7.6, 4.2), 5.0) else forge.render.clear_light("srf_shaft" .. i) end
    end
    if not on then forge.render.clear_light("srf_shaft_day") end
end

local function shaftMoves(r, y) -- everything that hangs on the same ropes
    forge.scene.setPosition("Srf Counterweight", vec3(FL.x + 1.71, 11.4 - (y - FL.y0) * 0.75, FL.z - 1.75))
    for i = 1, 4 do forge.scene.setRotation("Srf Sheave " .. i, vec3((i < 3 and 1 or -1) * math.deg((y - FL.y0) / 0.375), 0, 0)) end
    local k = math.max(0, (y - 1.0) / (FL.y1 - 1.0)) -- daylight comes down through the grating
    forge.render.light("srf_shaft_day", vec3(FL.x, 12.4, FL.z), vec3(9, 12, 17) * (0.15 + 1.1 * k * k), 9.0)
end

-- The head-house's sliding door: two leaves on the outside of its north wall. Shut only while the lift comes up.
local function yardDoor(k) -- 0 shut .. 1 open
    M().door = k
    local e = k * k * (3 - 2 * k)
    forge.scene.setPosition("Srf Yard Door 1", vec3(398.98 - 2.02 * e, 0.02, 31.50))
    forge.scene.setPosition("Srf Yard Door 2", vec3(401.02 + 2.02 * e, 0.02, 31.50))
    forge.scene.setPosition("Srf Yard Door Box 1", vec3(398.98 - 2.02 * e, 1.73, 31.50))
    forge.scene.setPosition("Srf Yard Door Box 2", vec3(401.02 + 2.02 * e, 1.73, 31.50))
    if forge.render.shade_box then -- the room is dark until the day comes in
        forge.render.shade_box("srf_hh", vec3(396.0, -4.0, 32.0), vec3(404.0, 4.6, 41.0), 0.18 + 0.62 * e, 1.5)
    end
end

local function updateDoor(dt)
    local m = M()
    local r = m.ride
    if (m.door or 1) >= 1 or (r.phase == "arrive" and r.sy < -1.5) then return end
    if not m.doorCue then
        m.doorCue = true
        forge.audio.play_at("assets/sounds/door_roll.wav", vec3(400, 2, 31.5), 1.0)
        forge.audio.play_at("assets/sounds/birds.wav", vec3(400, 4, 24), 0.9)
        for _, x in ipairs({ 398.2, 399.4, 400.6, 401.8 }) do forge.fx.burst(vec3(x, 3.3, 31.6), 8, vec3(0.5, 0.45, 0.36)) end
    end
    local was = m.door
    yardDoor(math.min(1, was + dt / 1.7))
    if was < 0.45 and m.door >= 0.45 then
        forge.hud.toast("THE SURFACE", 3.2)
        m.titleT = 3.4
    end
end

local function updateRide(dt, pp)
    local m = M()
    local r = m.ride
    if r.phase == "idle" then
        local d17 = K.doors["Door 17"]
        if d17 and d17.want and onFreightLift(pp) and forge.player.grounded() then
            r.phase, r.t = "close", 1.2
            K.state.ascending = true -- Door 17 shuts behind you
            VOICE.say("lift.in", { once = true, after = 2.2 })
            forge.audio.play("assets/sounds/clunk.wav", 0.9)
            forge.audio.play("assets/sounds/door_hiss.wav", 0.7)
            forge.hud.set_hint("")
            shaftLights(true)
            shaftMoves(r, FL.y0)
            forge.log("freight lift: boarding")
        end
    elseif r.phase == "close" then
        r.t = r.t - dt
        if r.t <= 0 then
            r.phase, r.v, r.beam, r.spark = "rise", 0, 3.75, 0
            forge.camera.shake(0.55) -- it takes the load: a jolt, then the steel complains
            forge.audio.play("assets/sounds/lift_groan.wav", 0.9)
            forge.audio.play("assets/sounds/power_up.wav", 0.5, 0.7)
            for _, q in ipairs({ { -0.9, -1.8 }, { 0.9, -1.8 }, { -0.9, 1.8 }, { 0.9, 1.8 } }) do
                forge.fx.burst(vec3(FL.x + q[1], 3.3, FL.z + q[2]), 7, vec3(0.30, 0.27, 0.22))
            end
            forge.log("freight lift: ascending")
        end
    elseif r.phase == "rise" then
        r.v = math.min(r.v + 1.2 * dt, 1.8)
        r.y = math.min(r.y + r.v * dt, FL.y1)
        forge.scene.setPosition("Freight Lift", vec3(FL.x, r.y, FL.z))
        shaftMoves(r, r.y)
        if HUM.freight then forge.audio.set_volume(HUM.freight, 0.45) end
        if r.beam and r.y + 1.6 > r.beam then -- a frame goes by at eye height
            r.beam = r.beam + 1.95
            forge.camera.shake(0.07)
            forge.audio.play("assets/sounds/impact_soft.wav", 0.35, 0.6 + 0.05 * (r.beam % 3))
        end
        if r.spark and r.y > 3.1 + r.spark * 0.16 and r.spark < 4 then -- the east guide rail bites, once
            r.spark = r.spark + 1
            forge.fx.burst(vec3(FL.x + 1.16, r.y + 0.35, FL.z), 16, vec3(6.0, 3.0, 0.7))
            if r.spark == 1 then
                forge.audio.play_at("assets/sounds/snap.wav", vec3(FL.x + 1.2, r.y + 0.3, FL.z), 0.9, 0.7)
                forge.camera.shake(0.18)
            end
        end
        if r.y >= FL.y1 - 1.2 then -- start the fade a beat before the top
            r.phase, r.t = "fade", 0
        end
    elseif r.phase == "fade" then
        r.y = math.min(r.y + r.v * dt, FL.y1)
        forge.scene.setPosition("Freight Lift", vec3(FL.x, r.y, FL.z))
        r.t = r.t + dt
        forge.hud.set_fade(math.min(r.t / 0.6, 1.0))
        if r.t >= 0.7 then
            -- the cut: same spot on the Surface lift, facing the valley
            local top = r.y + 0.1
            local rel = vec3(pp.x - FL.x, pp.y - top, pp.z - FL.z)
            r.sy = SL.y0
            forge.scene.setPosition("Srf Lift", vec3(SL.x, SL.y0, SL.z))
            forge.player.teleport(vec3(SL.x + rel.x, SL.y0 + 0.1 + rel.y + 0.05, SL.z + rel.z))
            forge.player.set_yaw(0)
            local dr = K.drone
            dr.station, dr.parkedAt, dr.carrying, dr.deposit = nil, nil, nil, nil
            forge.scene.setPosition(dr.name, vec3(SL.x + 1.0, SL.y0 + 3.0, SL.z - 1.0))
            r.y = FL.y0
            forge.scene.setPosition("Freight Lift", vec3(FL.x, FL.y0, FL.z)) -- back down (warp)
            shaftMoves(r, FL.y0)
            shaftLights(false)
            m.doorCue = nil
            yardDoor(0)
            r.phase, r.t = "arrive", 0
            forge.log("freight lift: arrived on the Surface")
        end
    elseif r.phase == "arrive" then
        r.t = r.t + dt
        forge.hud.set_fade(math.max(1.0 - r.t / 0.9, 0.0))
        r.sy = math.min(r.sy + 1.8 * dt, SL.y1)
        forge.scene.setPosition("Srf Lift", vec3(SL.x, r.sy, SL.z))
        if HUM.freight then forge.audio.set_volume(HUM.freight, r.sy < SL.y1 and 0.35 or 0.0) end
        if r.sy >= SL.y1 and r.t >= 0.9 then
            r.phase = "done"
            forge.hud.set_fade(0)
            forge.audio.play("assets/sounds/clunk.wav", 0.8)
            forge.audio.play("assets/sounds/chime.wav", 0.8)
            forge.camera.shake(0.2)
            m.visited.arrival = true
            K.setCp(CP.arrival, true)
        end
    end
end

-- ---- The ravine bridge ---------------------------------------------------------
-- The door system moves the box; this sets its speed (a warning first, a soft start, a soft stop) and lays
-- the two sections over the part of the gap the box has covered: A travels half as far as B, which leads.
local BR = { x0 = 359.9, travel = 12.1, z = -22.0, warn = 0.8, mast = vec3(365.25, 2.93, -24.3) }
local AMBER, DUST = vec3(5.0, 2.1, 0.3), vec3(0.42, 0.36, 0.28)

local function bridgeRails(on) -- the trusses as colliders, once the bridge stands still
    local b = M().bridge
    if on == b.rail then return end
    b.rail = on
    for i, z in ipairs({ BR.z - 1.2, BR.z + 1.2 }) do
        if on then
            forge.scene.spawn("Srf Bridge Rail " .. i, vec3(372, 0.5, z), vec3(0.001, 0.001, 0.001), vec3(6.0, 0.55, 0.06),
                              "metal", false)
        else
            forge.scene.destroy("Srf Bridge Rail " .. i)
        end
    end
end

local function bridgeLamp(k) -- k: 0 dark .. 1 bright
    forge.scene.setEmissive("Srf Bridge Lamp", AMBER * k)
    if k > 0 then
        forge.render.light("srf_bridge", vec3(BR.mast.x + 0.3, BR.mast.y + 0.1, BR.mast.z + 0.3), vec3(3.4, 1.5, 0.25) * k, 9.0)
    else
        forge.render.clear_light("srf_bridge")
    end
end

local function updateBridge(dt, pp)
    local b, d = M().bridge, K.doors["Srf Bridge"]
    if not (d and b) then return end
    local s = math.max(0, math.min(forge.scene.getPosition("Srf Bridge").x - BR.x0, BR.travel))
    local goal = d.want and BR.travel or 0
    local left = math.abs(goal - s)
    if left > 0.01 then
        if not b.moving then
            b.moving, b.t, b.from, b.dustT = true, 0, s, 0
            bridgeRails(false)
            forge.audio.play_at("assets/sounds/power_up.wav", BR.mast, 1.0, 0.55)
            forge.audio.play_at("assets/sounds/beep_ok.wav", BR.mast, 1.0, 0.5)
            forge.log("bridge: warning, then " .. (d.want and "out" or "back"))
        end
        b.t = b.t + dt
        if b.t < BR.warn then
            d.speed = 0
            if b.t + dt >= BR.warn then -- it breaks loose
                forge.audio.play_at("assets/sounds/clunk.wav", vec3(365.5, 0.5, BR.z), 1.0, 0.6)
                for _, z in ipairs({ -1.3, 1.3 }) do forge.fx.burst(vec3(365.8, 0.1, BR.z + z), 14, DUST) end
            end
        else
            d.speed = math.max(0.25, math.min(0.4 + math.abs(s - b.from) * 1.7, 4.4, 0.4 + left * 1.9))
            b.dustT = b.dustT - dt
            if b.dustT <= 0 then -- grit falls out of the runway
                b.dustT = 0.35
                forge.fx.burst(vec3(365.9, -0.5, BR.z + (math.floor(b.t * 10) % 2 == 0 and 1.2 or -1.2)), 5, DUST)
            end
        end
        local beat = (b.t % 0.8) / 0.8
        bridgeLamp(beat < 0.5 and 1.0 - beat or 0.08)
        local dx, dz = pp.x - 372, pp.z - BR.z
        if HUM.bridge then
            forge.audio.set_volume(HUM.bridge, 0.55 * math.min(d.speed / 3, 1) * math.max(0, 1 - math.sqrt(dx * dx + dz * dz) / 45))
        end
    elseif b.moving then
        b.moving = false
        d.speed = 0
        bridgeLamp(0)
        if HUM.bridge then forge.audio.set_volume(HUM.bridge, 0) end
        if d.want then -- the nose comes down on its seat
            bridgeRails(true)
            local nose = vec3(378.0, -0.1, BR.z)
            forge.audio.play_at("assets/sounds/impact_hard.wav", nose, 1.0, 0.6)
            forge.audio.play_at("assets/sounds/clunk.wav", nose, 1.0, 0.75)
            for _, z in ipairs({ -1.1, 0, 1.1 }) do forge.fx.burst(vec3(378.05, -0.1, BR.z + z), 16, DUST) end
            local dx, dz = pp.x - 378, pp.z - BR.z
            forge.camera.shake(0.45 * math.max(0, 1 - math.sqrt(dx * dx + dz * dz) / 30))
            forge.log("bridge: landed")
        end
    end
    if s ~= b.shown then
        b.shown = s
        local shiver = (b.moving and b.t > BR.warn) and 0.004 * math.sin(b.t * 71) or 0
        forge.scene.setPosition("Srf Bridge A", vec3(362.7 + 6.0 * s / BR.travel, shiver, BR.z))
        forge.scene.setPosition("Srf Bridge B", vec3(362.8 + 12.0 * s / BR.travel, -0.03 - shiver, BR.z))
    end
end

-- ---- The arc yard (hazard) + the ledge crate's way home --------------------
local YARD = { x0 = 424.0, x1 = 433.0, z0 = 6.0, z1 = 33.0 }
local COILS = { vec3(424.8, 2.0, 7.2), vec3(432.0, 2.0, 7.2), vec3(432.0, 2.0, 31.6), vec3(424.8, 2.0, 27.0) }
local ZAP = vec3(0.7, 1.0, 3.0)
local function inYard(p) return p.x > YARD.x0 and p.x < YARD.x1 and p.z > YARD.z0 and p.z < YARD.z1 end

local function updateHazards(dt, pp)
    local m = M()
    m.zapCool = m.zapCool - dt
    if inYard(pp) and pp.y < 1.7 and m.zapCool <= 0 then
        m.zapCool = 1.0
        forge.audio.play("assets/sounds/zap.wav", 1.0)
        forge.camera.shake(0.7)
        forge.fx.burst(pp, 36, ZAP)
        forge.log("arc yard: ZAP player")
        K.respawn("scorch")
    end
    for _, c in ipairs(K.crates) do
        if c.pos.x > 200 and K.drone.carrying ~= c.name then
            local at = forge.scene.getPosition(c.name)
            if inYard(at) and at.y < 0.75 then
                forge.audio.play_at("assets/sounds/zap.wav", at, 1.0)
                forge.fx.burst(at, 24, ZAP)
                forge.log("arc yard: ZAP " .. c.name)
                K.sendHome(c)
            end
        end
    end
    -- the ravine: whoever or whatever lands on a slumped bank or a ledge too low to climb out of is brought back
    m.stuckT = (pp.x > 361 and pp.x < 385 and pp.y < -1.2 and forge.player.grounded()) and (m.stuckT or 0) + dt or 0
    if m.stuckT > 1.2 then
        m.stuckT = 0
        forge.log("ravine: player brought back")
        K.respawn("stuck")
    end
    for _, c in ipairs(K.crates) do
        if c.pos.x > 200 and c.pos.x < 600 and K.drone.carrying ~= c.name and forge.player.holding() ~= c.name then
            local at = forge.scene.getPosition(c.name)
            local low = at.x > 361 and at.x < 385 and at.y < -1.7
            c.lowT = low and (c.lowT or 0) + dt or 0
            if c.lowT > 1.5 then
                c.lowT = 0
                forge.log("ravine: " .. c.name .. " comes home")
                K.sendHome(c)
            end
        end
    end
    -- coils: charge whine, then an arc + flash (only within earshot)
    local dx, dz = pp.x - 428.5, pp.z - 19.5
    if dx * dx + dz * dz < 45 * 45 then
        for i, cp in ipairs(COILS) do
            local prev = m.coil[i]
            m.coil[i] = (m.coil[i] + dt) % 3.2
            if prev < 1.0 and m.coil[i] >= 1.0 then
                forge.audio.play_at("assets/sounds/zap.wav", cp, 0.6)
                forge.fx.burst(cp, 12, ZAP)
                m.coilFlash[i] = 0.18
            end
            if m.coilFlash[i] > 0 then
                m.coilFlash[i] = m.coilFlash[i] - dt
                forge.render.light("srf_tesla" .. i, cp, vec3(0.8, 1.6, 6.0), 8.0)
                if m.coilFlash[i] <= 0 then forge.render.clear_light("srf_tesla" .. i) end
            end
        end
    end
    -- the ledge crate: a missed throw falls under the bell -> it comes home
    local at = forge.scene.getPosition(CRATE_S2.name)
    if at.z < -28.3 and at.y < 3.5 and forge.player.holding() ~= CRATE_S2.name then
        m.s2T = m.s2T + dt
        if m.s2T > 1.2 then
            m.s2T = 0
            K.sendHome(CRATE_S2)
            forge.audio.play_at("assets/sounds/beep_ok.wav", CRATE_S2.pos, 0.6)
            forge.fx.burst(CRATE_S2.pos, 10)
        end
    else
        m.s2T = 0
    end
end

-- ---- Areas: respawn points + the hint line ------------------------------
local AREAS = {
    { id = "ledge", test = function(p) return p.x > 405 and p.z > -28 and p.z < -16 and p.y > 4.0 end },
    { id = "belt", test = function(p) return p.x > 405 and p.x < 424 and p.z > 8 and p.z < 30 and p.y > 2.3 end },
    { id = "ravine", test = function(p) return p.x < 366 or (p.x < 398 and p.z < -12) end },
    { id = "arrival", test = function(p) return p.x > 395 and p.x < 405 and p.z > 30 end },
    { id = "relay", test = function(p) return p.x > 384 and p.x < 412 and p.z > -12 and p.z < 22 end },
}
local function areaAt(p)
    for _, a in ipairs(AREAS) do if a.test(p) then return a.id end end
    return nil
end

local function hintFor(area)
    local m = M()
    local st = Missions.status("signal")
    if st == 0 then return "Daylight. Someone is camped by the relay tower." end
    if st == 2 then return "Signal sent." end
    if m.powered then return "The relay is live - use the transmitter inside the gate" end
    if area == "ravine" and not Missions.isDone("signal", "ravine") then
        return "FEED 1, THE RAVINE: something on the far rock glows blue"
    elseif area == "ledge" and not Missions.isDone("signal", "shed") then
        return "FEED 2, THE LEDGE: a locked shed, and a bell across the drop"
    elseif area == "belt" and not Missions.isDone("signal", "belt") then
        return "FEED 3, THE ORE BELT: the belt still runs. Mind where it drops things"
    end
    return "Follow the feeds. Their cells belong in the bench by the relay gate  (" .. seatedCount() .. "/3)"
end

-- One soft hint per challenge, after ~40 s in the area without progress (a
-- plate/bell/grab/cell change resets it). It points, it does not solve.
local LINGER = {
    ravine = "THE RAVINE: from up high, the glow looks closer",
    ledge = "THE LEDGE: a tap will not carry that far",
    belt = "THE ORE BELT: nothing survives the yard floor. Be there first",
}
local function lingerHint(area, dt)
    local m = M()
    local key = tostring(area) .. tostring(K.plateOn("ps_pad")) .. tostring(K.bellRung("bS"))
        .. tostring(K.plateOn("ps_belt")) .. tostring(forge.player.holding()) .. seatedCount()
        .. tostring(K.drone.station ~= nil)
    if key ~= m.lingerKey then m.lingerKey, m.lingerT = key, 0 end
    m.lingerT = (m.lingerT or 0) + dt
    return m.lingerT >= 40.0 and LINGER[area] or nil
end

local function updateAreas(pp, arrived, dt)
    local m = M()
    local a = areaAt(pp)
    if arrived and a and a ~= m.area then -- respawn points only once really here
        m.area = a
        K.setCp(CP[a], m.visited[a] == true) -- chime on the first visit only
        m.visited[a] = true
    end
    local h = hintFor(m.area)
    if Missions.status("signal") == 1 and not m.powered and not Missions.isDone("signal", ({
        ravine = "ravine", ledge = "shed", belt = "belt" })[m.area or ""] or "-") then
        h = lingerHint(m.area, dt) or h
    end
    if h ~= m.hint then
        m.hint = h
        forge.hud.set_hint(h)
    end
end

-- ---- Hooks called by scene.lua ---------------------------------------------
function S.update(dt, pp)
    local m = M()
    local want = locAt(pp)
    if want ~= m.loc then setLocation(want, false) end
    if m.loc == "surface" and m.blendT < 1.5 then
        m.blendT = math.min(m.blendT + dt, 1.5)
        applyMood(m.blendT / 1.5, m.keyFrom)
    end
    updateRide(dt, pp)
    if m.loc == "surface" and not m.powered and Missions.status("signal") >= 1 then
        VOICE.nag({ dt = dt, mark = seatedCount(), every = 85.0, list = { "s.n1", "s.n2", "s.n3", "s.n4" } })
    end
    updateDoor(dt)
    if m.titleT then
        m.titleT = m.titleT - dt
        if m.titleT <= 0 then
            m.titleT = nil
            forge.hud.toast("Relay 7. Somebody still keeps it.", 3.0)
        end
    end
    -- wind and a few birds, muffled while the head-house is shut
    local air = (m.loc == "surface" and pp.x < 600) and (pp.z > 31.5 and pp.x > 395 and pp.x < 405 and 0.12 + 0.2 * (m.door or 1) or 0.55) or 0
    m.air = (m.air or 0) + (air - (m.air or 0)) * math.min(dt * 1.5, 1)
    if HUM.valley and math.abs(m.air - (m.airSet or -1)) > 0.01 then
        m.airSet = m.air
        forge.audio.set_volume(HUM.valley, m.air)
    end
    if pp.x > 600 then return end -- the Spillway (spillway.lua) owns its own areas and hints
    if m.loc ~= "surface" then return end
    updatePins(dt)
    updateWren(dt, pp)
    updateHazards(dt, pp)
    updateBridge(dt, pp)
    updateLines(dt)
    updateAreas(pp, m.ride.phase == "done", dt)
    if m.powerT > 0 then -- the tower answers: a flicker into full power
        m.powerT = m.powerT - dt
        local k = 0.6 + 0.4 * math.sin(m.powerT * 30.0)
        if m.transmitted then -- amber: what went out through it left its colour
            if not CINEMA.active then forge.scene.setEmissive("Srf Beacon", vec3(2.6 * k, 1.1 * k, 0.15 * k)) end
        else
            forge.scene.setEmissive("Srf Beacon", vec3(0.6 * k, 4.0 * k, 1.0 * k))
        end
    end
    if m.winT then
        m.winT = m.winT - dt
        if m.winT <= 0 then
            m.winT = nil
            K.win()
        end
    end
end

function S.onStart()
    build()
    lineGroups()
    M().lit = nil
    if not HUM.belt_s then HUM.belt_s = forge.audio.loop("assets/sounds/hum_belt.wav", 0.0) end
    if not HUM.valley then HUM.valley = forge.audio.loop("assets/sounds/valley_loop.wav", 0.0) end
    if not HUM.bridge then HUM.bridge = forge.audio.loop("assets/sounds/hum_platform.wav", 0.0) end
    if not HUM.freight then HUM.freight = forge.audio.loop("assets/sounds/hum_platform.wav", 0.0) end
    local m = M()
    setPowerLook(m.powered)
    -- two ceiling lamps: one at 5.0 left the 8 x 9 m room near-black (playtest)
    forge.render.light("srf_hh", vec3(400, 3.9, 34.0), vec3(26, 22, 16), 11.0)
    forge.render.light("srf_hh2", vec3(400, 3.9, 38.5), vec3(26, 22, 16), 11.0)
    forge.render.light("srf_camp", vec3(392.6, 1.4, 15.6), vec3(2.0, 1.3, 0.4), 4.0)
    forge.render.light("srf_mesa", vec3(362.7, 6.8, -27.3), vec3(0.4, 1.2, 4.0), 5.0)
    if m.loc == "surface" then setLocation("surface", true) end -- onStart reset the mood
    m.hint = nil
    yardDoor(m.door or 1)
    -- the E verb: Wren and the transmitter
    Interact.add({ id = "wren", pos = vec3(WREN.x, 1.2, WREN.z), radius = 2.8, body = "Wren Body",
        prompt = function() return M().talk and "E  Next" or "E  Talk" end,
        enabled = function() return M().loc == "surface" end,
        use = function() S.talkToWren() end })
    Interact.add({ id = "transmitter", pos = vec3(400, 1.0, 2.2), radius = 2.2, body = "Srf Transmitter",
        prompt = "E  Transmit",
        enabled = function() return M().powered and not M().transmitted end,
        use = function()
            forge.audio.play("assets/sounds/prism.wav", 1.0)
            forge.fx.burst(vec3(400, 1.4, 1.5), 30, vec3(0.4, 2.4, 0.8))
            forge.fx.burst(vec3(400, 31, -3), 40, vec3(0.4, 2.4, 0.8))
            forge.scene.setTexture("Srf Transmitter", "metal_green")
            wrenPlay("Cheer", false)
            if not SPILLWAY then forge.hud.say("WREN", "They heard us. Thank you, UNIT-7.", 4.0) end
            Missions.complete("signal", "transmit")
        end })
end

-- Continue onto the Surface (resumeAt, cp past the facility's): restore the
-- mission from the save and re-derive the world from it.
function S.resume(cp)
    local m = M()
    m.ride.phase, m.ride.sy = "done", SL.y1
    forge.scene.setPosition("Srf Lift", vec3(SL.x, SL.y1, SL.z))
    K.state.ascending = true
    setLocation("surface", true)
    Missions.load()
    m.area, m.hint = nil, nil
    for _, a in ipairs(AREAS) do m.visited[a.id] = true end
    for _, c in ipairs(CELLS) do
        if Missions.isDone("signal", c.obj) then pinCell(c.name, true) end
    end
    -- the crossings already earned stay earned
    if Missions.isDone("signal", "ravine") then K.state.plates.ps_pad = true end
    if Missions.isDone("signal", "shed") then
        K.state.bells.bS = true
        forge.scene.setTexture("Srf Bell", "metal_green")
    end
    if Missions.status("signal") == 2 then
        m.transmitted = true
        STORY.towerAmber()
    end
    forge.log("surface: resumed at checkpoint " .. cp .. " (" .. seatedCount() .. " cells seated)")
    if SPILLWAY and SPILLWAY.ownsCp(cp) then SPILLWAY.resume(cp) end
end

-- R on the Surface: this area's loose props go home.
function S.resetArea(cp)
    if SPILLWAY and SPILLWAY.ownsCp(cp) then return SPILLWAY.resetArea(cp) end
    local area = K.checkpoints[cp] and K.checkpoints[cp].area
    local n = 0
    for _, c in ipairs(CELLS) do
        if c.area == area and not M().pinned[c.name] then
            K.sendHome({ name = c.name, pos = c.pos })
            n = n + 1
        end
    end
    if area == "ledge" then
        K.sendHome(CRATE_S2)
        n = n + 1
    end
    forge.log("surface area reset (" .. tostring(area) .. "): " .. n .. " props returned")
    return n
end

-- resetGame: lifts home, cells loose, the relay dark, the facility's mood.
function S.reset()
    local old = M()
    SURFACE_MEM = freshMem()
    local m = M()
    m.loc = old.loc
    K.state.ascending = nil
    forge.scene.setPosition("Freight Lift", vec3(FL.x, FL.y0, FL.z))
    forge.scene.setPosition("Srf Lift", vec3(SL.x, SL.y0, SL.z))
    setPowerLook(false)
    for i = 1, 3 do forge.scene.setEmissive("Srf Cable " .. i, vec3(0, 0, 0)) end
    for i = 1, 4 do forge.render.clear_light("srf_tesla" .. i) end
    forge.scene.setRotation("Srf Bell", vec3(0, 0, 0))
    wrenPlay("Idle", true)
    forge.hud.set_fade(0)
    forge.hud.set_prompt("")
    if HUM.freight then forge.audio.set_volume(HUM.freight, 0.0) end
    if HUM.bridge then forge.audio.set_volume(HUM.bridge, 0.0) end
    if old.bridge and old.bridge.rail then
        m.bridge.rail = true
        bridgeRails(false)
    end
    bridgeLamp(0)
    shaftLights(false)
    shaftMoves(m.ride, FL.y0)
    forge.render.clear_light("srf_shaft_day")
    yardDoor(1)
    forge.scene.setPosition("Srf Bridge", vec3(BR.x0, -0.3, BR.z))
    forge.scene.setPosition("Srf Bridge A", vec3(362.7, 0, BR.z))
    forge.scene.setPosition("Srf Bridge B", vec3(362.8, -0.03, BR.z))
    setLocation("facility", true)
end

SURFACE = S
