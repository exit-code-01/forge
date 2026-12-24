-- assets/scripts/scene.lua — VAULT: tutorial + seventeen rooms, all Lua data.
-- Hot-reloadable logic; GEOMETRY spawns once per run (restart to reshape).
-- Layout runs NORTH (-z): tutorial | R1 carry | R2 laser-park | R3 throw |
-- R4 timed plate sprint | R5 drone intro | R6 plate+drone-beam | R7 glass wall |
-- R8 (2 plates + beam) | R9 relay ring (week 8: gate closes behind you) |
-- R10 atrium (week 8: three wings feed three plates) |
-- R11 range (week 12: charged launch + resonance bells) |
-- R12 errand (week 12: F sends SPARK where you aim) |
-- R13 alley-oop (week 12: SPARK catches your launches; heavy flies alone) |
-- R14 duet (week 12: parallel lanes, every verb) |
-- R15 belt (a conveyor that reverses under weight) | R16 carousel (an
-- electrified pit and a lift that only runs while weighed) | R17 reactor
-- (route a beam with a prism, power the socket) | freight lift UP to the Surface
-- (ADR-031: surface.lua + missions.lua, included below the room systems).
-- Drone: Q parks/recalls at fixed spots (unchanged); F is the week-12 verb —
-- point anywhere, SPARK stations there, presses plates, CATCHES light crates.

-- ---- Glow by colour language -------------------------------------------
-- Setting a texture also sets the matching emissive (linear HDR; >1 blooms).
-- The wrapper is installed once per process (globals survive hot reload).
GLOW_TABLE = {
    metal_green  = vec3(0.10, 0.85, 0.22),
    metal_red    = vec3(0.24, 0.022, 0.014),
    metal_orange = vec3(0.30, 0.13, 0.02),
    metal_blue   = vec3(0.06, 0.22, 0.70),
    metal_yellow = vec3(0.45, 0.36, 0.04),
    metal_violet = vec3(0.28, 0.08, 0.55),
    laser        = vec3(6.0, 0.5, 0.35),
}
local ZERO_GLOW = vec3(0, 0, 0)
if not RAW_SET_TEXTURE then
    RAW_SET_TEXTURE = forge.scene.setTexture
    forge.scene.setTexture = function(name, tex)
        RAW_SET_TEXTURE(name, tex)
        forge.scene.setEmissive(name, GLOW_TABLE[tex] or ZERO_GLOW)
    end
end

-- ---- Tutorial wiring (bespoke; the rooms use the generic systems below) --
local plate = {
    center = vec3(-3.0, 0.35, 2.0),
    half   = vec3(0.7, 0.35, 0.7),
    pressed = false,
}
local door = {
    name   = "Exit Door",
    closed = vec3(0.0, 1.25, -7.2),
    open   = vec3(0.0, 3.55, -7.2),
    speed  = 2.2,
}
local glass = {
    name   = "Glass",
    center = vec3(0.0, 1.05, -7.9),
    half   = vec3(1.3, 1.2, 0.4),
    breakSpeed = 4.5,
    broken = false,
}
local winZ = -268.2 -- the freight-lift landing behind Door 17 (the run now ends on the Surface)
local X = -3.0      -- rooms 15-17 (and the end pad) are centred on world x = -3

-- ---- Generic puzzle data: rooms 1-8 -------------------------------------
local plates2 = { -- parkId: a parked drone counts as weight
    { id = "p1",  center = vec3(3.5, 0.35, -13.0),  half = vec3(0.7, 0.3, 0.7) },
    { id = "p3",  center = vec3(-3.5, 0.35, -38.0), half = vec3(0.7, 0.3, 0.7) },
    { id = "p4a", center = vec3(-3.0, 0.35, -50.0), half = vec3(0.7, 0.3, 0.7) },
    -- R4 redesign (week 7): ONE crate, TWO plates. p4b HOLDS its signal for a
    -- few seconds after release — weigh p4a with the crate, press p4b with
    -- your own body, then sprint the door before the hold runs out.
    { id = "p4b", center = vec3(3.0, 0.35, -50.0),  half = vec3(0.7, 0.3, 0.7), holdTime = 3.5 },
    { id = "p5",  center = vec3(3.5, 0.35, -63.0),  half = vec3(0.7, 0.3, 0.7), parkId = "p5" },
    { id = "p6",  center = vec3(-3.5, 0.35, -75.0), half = vec3(0.7, 0.3, 0.7) },
    { id = "p7",  center = vec3(-3.5, 0.35, -88.0), half = vec3(0.7, 0.3, 0.7) },
    { id = "p8a", center = vec3(-3.0, 0.35, -99.0), half = vec3(0.7, 0.3, 0.7) },
    { id = "p8b", center = vec3(3.0, 0.35, -99.0),  half = vec3(0.7, 0.3, 0.7) },
    -- R10 atrium (week 8): wing plates open the cages, the hub row opens the
    -- exit. p10w wants sustained weight (drone or crate); p10e is a body-press
    -- sprint; p10a/b/c want the three wing crates.
    { id = "p10w", center = vec3(-5.5, 0.35, -123.5), half = vec3(0.7, 0.3, 0.7), parkId = "aw" },
    { id = "p10e", center = vec3(6.0, 0.35, -124.0),  half = vec3(0.7, 0.3, 0.7), holdTime = 3.0 },
    { id = "p10a", center = vec3(-2.0, 0.35, -132.0), half = vec3(0.7, 0.3, 0.7) },
    { id = "p10b", center = vec3(0.0, 0.35, -132.0),  half = vec3(0.7, 0.3, 0.7) },
    { id = "p10c", center = vec3(2.0, 0.35, -132.0),  half = vec3(0.7, 0.3, 0.7) },
    -- Week 12 plates. p12: SPARK's drone pad across the chasm — a stationed
    -- drone (F) is weight now; latch = the bridge stays out once earned.
    -- p13h: the heavy-cube plate on R13's ledge — only a full-charge launch
    -- delivers the heavy cube there. p14: R14's stage-2 plate, visible only
    -- through the divider glass — SPARK's errand, or a very good throw.
    { id = "p12",  center = vec3(0.0, 0.35, -170.9),  half = vec3(0.8, 0.3, 0.8),
      latch = true, offTex = "metal_blue", visScale = vec3(1.6, 0.2, 1.6),
      noPlayer = true }, -- a sprint-jump clears the chasm: only SPARK may press it
    { id = "p13h", center = vec3(2.5, 1.55, -187.6),  half = vec3(0.9, 0.35, 0.9),
      visY = 1.3, visScale = vec3(1.8, 0.2, 1.8) },
    { id = "p14",  center = vec3(3.5, 0.55, -203.4),  half = vec3(0.75, 0.5, 0.75),
      visScale = vec3(1.5, 0.2, 1.5) },
    -- R15 The Belt: p15r (south half) reverses the belt, p15a (past the belt's
    -- north end, a thin slab flush under the belt top) opens Gate 15, p15b
    -- (north half) opens Door 15.
    { id = "p15r", center = vec3(-6.0, 0.35, -217.4), half = vec3(0.7, 0.3, 0.7) },
    -- (half z 0.35: it only reads once the crate is fully OFF the belt volume)
    { id = "p15a", center = vec3(1.0, 0.35, -227.8),  half = vec3(0.7, 0.3, 0.35),
      visY = 0.05, visScale = vec3(1.6, 0.1, 1.6) },
    { id = "p15b", center = vec3(-6.0, 0.35, -226.5), half = vec3(0.7, 0.3, 0.7) },
    -- R16 The Carousel: p16s powers the lift; p16n (SPARK only) opens Door 16.
    { id = "p16s", center = vec3(0.5, 0.35, -233.5),  half = vec3(0.7, 0.3, 0.7) },
    { id = "p16n", center = vec3(-6.5, 0.35, -247.9), half = vec3(0.7, 0.3, 0.7),
      noPlayer = true },
}
-- Resonance bells (week 12): impact targets. A crate crossing the bell's
-- AABB above ringSpeed RINGS it (latched signal, green); slower hits thunk
-- ("harder"). relatch: the ring decays after N seconds (R14's timed gate).
-- Detection is a swept SEGMENT per tracked crate — a 25 m/s crate moves
-- ~0.4 m/frame and must never tunnel a thin dish.
local bells2 = {
    { id = "bA",  name = "Bell A",  center = vec3(-3.0, 1.2, -149.0),
      half = vec3(0.55, 0.55, 0.4), ringSpeed = 7.5 },
    { id = "bB",  name = "Bell B",  center = vec3(3.4, 3.0, -154.0),
      half = vec3(0.55, 0.55, 0.4), ringSpeed = 14.0 },
    { id = "bC",  name = "Bell C",  center = vec3(-3.0, 1.2, -156.3),
      half = vec3(0.55, 0.55, 0.4), ringSpeed = 14.0 },
    { id = "b14", name = "Bell 14", center = vec3(2.0, 3.05, -198.4),
      half = vec3(0.6, 0.6, 0.45), ringSpeed = 14.0, relatch = 6.0,
      baseRot = vec3(0, -90, 0) }, -- dish faces the west-lane aperture
}
-- Snap-sockets (week 12): forgiveness basins. A light crate that lands close
-- and slow eases into the seat — long-range placement stays realization, not
-- aim. Heavy crates never socket (mass rule).
local sockets2 = {
    { id = "s13", name = "Socket 13", seat = vec3(-3.0, 1.45, -188.5) },
    { id = "s14", name = "Socket 14", seat = vec3(3.5, 1.05, -207.4) },
    -- R17: a POWER socket. Only the battery seats here (`only`); every other
    -- socket rejects the battery and the prism (see socketAccepts).
    { id = "s17", name = "Socket 17", seat = vec3(1.0, 2.56, -264.0), only = "Battery 17",
      offTex = "metal_yellow", sfxOn = "assets/sounds/power_up.wav",
      sfxOff = "assets/sounds/power_down.wav" },
}
-- F-command no-fly volumes (refusal grammar: SPARK head-shakes at these).
local noFly = {
    { center = vec3(0.0, 1.0, -166.9), half = vec3(5.0, 2.8, 2.6) }, -- R12 chasm
    { center = vec3(-3.0, -0.8, -241.0), half = vec3(5.9, 0.9, 5.0) }, -- R16 pit (below floor)
}
-- See-through-but-solid panes the AIM ray passes through (R14's divider
-- glass): you can SEE the target, you can't BE there — but SPARK can.
local transparents = {
    { center = vec3(0.0, 1.85, -205.4), half = vec3(0.3, 1.5, 4.0) },
}
local lasers2 = { -- parkId: a parked drone blocks the beam; maxDist defaults 9.2
    { id = "l2", origin = vec3(-4.4, 1.1, -26.0), receiverX = 4.45, beam = "Beam 2" },
    { id = "l6", origin = vec3(-4.4, 1.1, -74.0), receiverX = 4.45, beam = "Beam 6", parkId = "b6" },
    { id = "l8", origin = vec3(-4.4, 1.1, -97.0), receiverX = 4.45, beam = "Beam 8", parkId = "b8" },
    -- R9 relay ring (week 8): KNEE-HIGH beams — a grounded crate cuts them.
    -- Cutting r1/r2 opens the ring gates; r3 opens the exit door.
    { id = "r1", origin = vec3(-6.4, 0.35, -108.0), receiverX = 6.6,
      beam = "Beam r1", maxDist = 13.5 },
    { id = "r2", origin = vec3(-6.4, 0.35, -112.4), receiverX = -2.2,
      beam = "Beam r2", maxDist = 4.6 },
    { id = "r3", origin = vec3(-6.4, 0.35, -117.0), receiverX = 6.6,
      beam = "Beam r3", maxDist = 13.5 },
}
local glasses2 = { -- scale/halfE: what resetGame re-spawns (Glass 10 is x-thin)
    { name = "Glass 3", center = vec3(0, 1.05, -44.1), half = vec3(1.3, 1.2, 0.4),
      scale = vec3(2.2, 2.1, 0.12), halfE = vec3(1.1, 1.05, 0.06) },
    { name = "Glass 7", center = vec3(0, 1.05, -85.0), half = vec3(1.3, 1.2, 0.4),
      scale = vec3(2.2, 2.1, 0.12), halfE = vec3(1.1, 1.05, 0.06) },
    { name = "Glass 10", center = vec3(-4.0, 1.05, -135.4), half = vec3(0.4, 1.2, 1.3),
      scale = vec3(0.12, 2.1, 2.2), halfE = vec3(0.06, 1.05, 1.1) },
    -- R11: Bell C's pane — one charged shot both shatters it AND rings the
    -- bell behind (the shot carries through).
    { name = "Glass 11", center = vec3(-3.0, 1.05, -154.8), half = vec3(1.3, 1.2, 0.4),
      scale = vec3(2.2, 2.1, 0.12), halfE = vec3(1.1, 1.05, 0.06) },
    -- R17: the battery alcove's east-facing pane (x-thin, like Glass 10).
    { name = "Glass 17", center = vec3(-7.8, 1.05, -253.1), half = vec3(0.4, 1.2, 1.3),
      scale = vec3(0.12, 2.1, 2.2), halfE = vec3(0.06, 1.05, 1.1) },
}
-- Every throwable crate as DATA (name + spawn), so buildRooms spawns them and
-- week-6 respawn/reset can return them home. Tutorial crates (A/B/C) are
-- spawned by the host but are name-addressable, so they respawn too.
local roomCrates = {
    { name = "Crate A",   pos = vec3(0.0, 0.4, 2.5) },
    { name = "Crate B",   pos = vec3(-1.2, 0.4, 1.2) },
    { name = "Crate C",   pos = vec3(1.3, 0.4, 0.8) },
    { name = "Crate R1",  pos = vec3(-3.5, 0.4, -17.0) },
    { name = "Crate R2",  pos = vec3(-3.5, 0.4, -23.5) },
    { name = "Crate R3",  pos = vec3(3.5, 0.4, -35.0) },
    { name = "Crate R4a", pos = vec3(-3.0, 0.4, -46.5) }, -- R4's ONLY crate (timed plate)
    { name = "Crate R6",  pos = vec3(3.5, 0.4, -71.0) },
    { name = "Crate R7",  pos = vec3(-3.5, 0.4, -82.5) },
    { name = "Crate R8a", pos = vec3(-3.0, 0.4, -94.5) },
    { name = "Crate R8b", pos = vec3(3.0, 0.4, -94.5) },
    { name = "Crate R9",   pos = vec3(4.0, 0.4, -107.0) },  -- ferried around the ring
    { name = "Crate R10a", pos = vec3(-6.0, 0.4, -128.5) }, -- Wing W (drone cage)
    { name = "Crate R10b", pos = vec3(6.0, 0.4, -130.5) },  -- Wing E (timed cage)
    { name = "Crate R10c", pos = vec3(-6.0, 0.4, -135.4) }, -- Wing N (behind glass)
    { name = "Crate R11a", pos = vec3(0.0, 0.4, -141.5) },  -- range ammunition
    { name = "Crate R11b", pos = vec3(-1.5, 0.4, -142.5) },
    { name = "Crate R13",  pos = vec3(-4.0, 0.4, -177.5) }, -- the alley-oop light cube
    { name = "Heavy R13",  pos = vec3(3.5, 0.6, -176.8) },  -- spawned bespoke (2.4x mass read)
    { name = "Crate R14a", pos = vec3(-3.5, 0.4, -195.8) }, -- duet lane ammunition
    { name = "Crate R14b", pos = vec3(-4.5, 0.4, -196.6) },
    { name = "Crate R15",  pos = vec3(-4.0, 0.4, -216.0) }, -- rides the belt
    { name = "Crate R16",  pos = vec3(-6.0, 0.4, -233.0) }, -- rides the lift (or sits on p16s)
    { name = "Crate R17",  pos = vec3(-1.0, 0.4, -253.5) }, -- R17's light cube: throw it through the glass
    { name = "Prism 17",   pos = vec3(0.0, 0.36, -254.0) }, -- spawned bespoke (R17)
    { name = "Battery 17", pos = vec3(-8.9, 0.36, -252.6) }, -- spawned bespoke (alcove)
}
-- Checkpoints (week 6): the deepest reached room entrance. Player falls into a
-- void (or presses R) -> respawn here. z is the near-wall the player crosses;
-- pos is a safe drop just inside on solid floor. Start is always index 1.
local startPos = vec3(0, 1.5, 5.0)
local voidY = -8.0
local checkpoints = { { z = 100.0, pos = startPos } }
for _, nz in ipairs({ -9.4, -21.4, -33.4, -45.4, -57.4, -69.4, -81.4, -93.4,
                      -105.4, -121.4, -139.4, -159.4, -175.4 }) do
    checkpoints[#checkpoints + 1] = { z = nz, pos = vec3(0, 1.5, nz - 1.6) }
end
-- R14's entry is at ledge height (the Cor13 step-down): spawn a touch high
-- and let the drop land on the vestibule steps.
checkpoints[#checkpoints + 1] = { z = -193.4, pos = vec3(0, 2.6, -194.4) }
for _, nz in ipairs({ -213.4, -231.4, -251.4 }) do -- R15, R16, R17 (centred on X)
    checkpoints[#checkpoints + 1] = { z = nz, pos = vec3(X, 1.5, nz - 1.6) }
end
local curCp = 1
-- Run progress (week 10): 'furthest' is what the host persists. curCp rewinds
-- on restart/respawn; furthest never does — Continue means "my best run".
local furthest = 1
local state = { plates = {}, lasers = {}, bells = {}, sockets = {}, circuit = false } -- id -> signal
local function plateOn(id) return state.plates[id] == true end
local function beamCut(id) return state.lasers[id] == true end
local function bellRung(id) return state.bells[id] == true end
local function socketFilled(id) return state.sockets[id] == true end
local doors2 = {
    ["Door 1"] = { z = -19.4, cond = function() return plateOn("p1") end },
    ["Door 2"] = { z = -31.4, cond = function() return beamCut("l2") end },
    ["Door 3"] = { z = -43.4, cond = function() return plateOn("p3") end },
    ["Door 4"] = { z = -55.4, cond = function() return plateOn("p4a") and plateOn("p4b") end },
    ["Door 5"] = { z = -67.4, cond = function() return plateOn("p5") end },
    ["Door 6"] = { z = -79.4, cond = function() return plateOn("p6") and beamCut("l6") end },
    ["Door 7"] = { z = -91.4, cond = function() return plateOn("p7") end },
    ["Door 8"] = { z = -103.4,
                   cond = function() return plateOn("p8a") and plateOn("p8b") and beamCut("l8") end },
    -- R9 relay ring (week 8): each gate is held open by the beam BEHIND it —
    -- walk through, then glove-pull the crate through the open doorway.
    ["Gate 9a"] = { x = -4.4, z = -110.4, cond = function() return beamCut("r1") end },
    ["Gate 9b"] = { x = -4.4, z = -114.4, cond = function() return beamCut("r2") end },
    ["Door 9"] = { z = -119.4, cond = function() return beamCut("r3") end },
    -- R10 atrium (week 8): wing cages + the three-crate exit.
    ["Cage W"] = { x = -4.0, z = -128.5, cond = function() return plateOn("p10w") end },
    ["Cage E"] = { x = 4.0, z = -130.5, cond = function() return plateOn("p10e") end },
    ["Door 10"] = { z = -137.4, cond = function()
        return plateOn("p10a") and plateOn("p10b") and plateOn("p10c")
    end },
    -- Week 12 doors. Door 11: all three bells. Bridge 12 + Door 12: the
    -- drone pad (latched, so recalling SPARK doesn't strand you mid-bridge).
    -- Door 13: the alley-oop socket AND the heavy plate. R14: bell gate
    -- (relatch: closes 6 s after the ring — a stroll, never a reset), the
    -- glass-plate gate, and the socket exit.
    ["Door 11"] = { z = -157.4, cond = function()
        return bellRung("bA") and bellRung("bB") and bellRung("bC")
    end },
    ["Bridge 12"] = { closedPos = vec3(0, -0.65, -171.7), openPos = vec3(0, -0.2, -166.9),
                      speed = 3.0, offTex = "metal_blue",
                      cond = function() return plateOn("p12") end },
    ["Door 12"] = { z = -173.4, cond = function() return plateOn("p12") end },
    ["Door 13"] = { z = -191.4, y = 2.45,
                    cond = function() return socketFilled("s13") and plateOn("p13h") end },
    ["Gate 14a"] = { x = -3.15, z = -201.4, cond = function() return bellRung("b14") end },
    ["Gate 14b"] = { x = -3.15, z = -204.9, cond = function() return plateOn("p14") end },
    ["Door 14"] = { x = -3.0, z = -209.4, cond = function() return socketFilled("s14") end },
    -- R15-R17 (centred on X). Gate 15 is the player gate in the divider.
    ["Gate 15"] = { x = X, z = -221.4, cond = function() return plateOn("p15a") end },
    ["Door 15"] = { x = X, z = -229.4, cond = function() return plateOn("p15b") end },
    ["Door 16"] = { x = X, z = -249.4, cond = function() return plateOn("p16n") end },
    ["Door 17"] = { x = X, z = -267.4, cond = function()
        return state.circuit == true and socketFilled("s17") and not state.ascending -- shuts behind the lift ride
    end },
}
for _, d in pairs(doors2) do -- x: sideways-facing gates sit off the room axis
    if d.closedPos then     -- explicit path (the bridge slides, not lifts)
        d.closed, d.open = d.closedPos, d.openPos
    else                    -- y: doors on raised floors (R13's ledge)
        local dx, dy = d.x or 0, d.y or 1.25
        d.closed, d.open = vec3(dx, dy, d.z), vec3(dx, dy + 2.3, d.z)
    end
    d.speed = d.speed or 2.2
    d.want = false
end

-- Drone: follows the player from above; Q parks it at the current room's
-- spot (plate weight or beam blocker), Q again recalls it. Week 12 adds the
-- F verb: station SPARK at any aimed point (go-there), where it presses
-- plates and CATCHES light crates out of the air.
local drone = {
    name = "Drone", speed = 6.0, parkedAt = nil, -- parkId or nil
    parks = { -- id -> {pos, zMin, zMax (room extent)}
        p5 = { pos = vec3(3.5, 0.5, -63.0),  zMin = -67.4, zMax = -57.4 },
        b6 = { pos = vec3(0.0, 1.1, -74.0),  zMin = -79.4, zMax = -69.4 },
        b8 = { pos = vec3(0.0, 1.1, -97.0),  zMin = -103.4, zMax = -93.4 },
        aw = { pos = vec3(-5.5, 1.0, -123.5), zMin = -137.4, zMax = -121.4 }, -- R10 Wing W
    },
    station = nil,    -- vec3: the F-command hover point
    carrying = nil,   -- crate name while caught
    sagT = 0,         -- catch reaction: sag + recovery bobs
    failT = 0,        -- heavy-catch fail beat: sink, drop, head-shake
    celebrateT = 0,   -- R14 reunion orbit
    trust = false,    -- flips on the first successful catch (the arc)
    -- Room-flagged behaviors (the game's most trusted signals must never
    -- fire where they would mislead): catcher stance + bell curiosity.
    catcherZones = { { zMin = -191.4, zMax = -175.4 }, { zMin = -209.4, zMax = -193.4 },
                     { zMin = -267.4, zMax = -251.4 } }, -- R13, R14, R17
    bellZone = { zMin = -157.4, zMax = -139.4 },
}

-- Extension hooks for script modules (ADR-031): a location file fills these
-- in; nil means "facility behaviour, unchanged".
--   ext.cruiseY(p) -> SPARK's follow height over the player
local ext = {}

-- ---- Room construction ----------------------------------------------------
-- mesh (optional, week 11): a model-registry name; nil means the unit cube.
-- Models are authored in unit bounds, so scale keeps meaning what it meant.
-- Every slab is also noted in DRESS_REC: facility_dress.lua reads it to place the
-- realistic wall panels, frames and floors (ADR-038).
local DRESS_REC = {}
local function box(name, pos, scale, tex, solid, dynamic, mesh, opts)
    DRESS_REC[#DRESS_REC + 1] = { name = name, p = pos, s = scale, tex = tex, mesh = mesh }
    if mesh == "door" and scale.z > scale.x then -- a door across x: turn it, or its panels squash
        scale = vec3(scale.z, scale.y, scale.x)
        opts = { yaw = 90 }
    end
    local half = solid and vec3(scale.x * 0.5, scale.y * 0.5, scale.z * 0.5) or vec3(0, 0, 0)
    forge.scene.spawn(name, pos, scale, half, tex, dynamic or false, mesh, opts)
    forge.scene.setEmissive(name, GLOW_TABLE[tex] or ZERO_GLOW)
end

local function shell(id, z0, z1, w) -- floor + side walls (z0 > z1)
    local cz, L = (z0 + z1) * 0.5, z0 - z1
    box(id .. " Floor", vec3(0, -0.2, cz), vec3(w, 0.4, L), "floor", true)
    box(id .. " Wall W", vec3(-w * 0.5, 1.6, cz), vec3(0.4, 3.6, L), "concrete", true)
    box(id .. " Wall E", vec3(w * 0.5, 1.6, cz), vec3(0.4, 3.6, L), "concrete", true)
end

local function framedWall(id, z, w) -- full wall with a 2.2m doorway gap
    local seg = ((w or 10) - 2.2) * 0.5 -- w=10 -> the original 3.9m segments
    local cx = 1.1 + seg * 0.5
    box(id .. " W", vec3(-cx, 1.6, z), vec3(seg, 3.6, 0.4), "concrete", true)
    box(id .. " E", vec3(cx, 1.6, z), vec3(seg, 3.6, 0.4), "concrete", true)
    box(id .. " Top", vec3(0, 3.0, z), vec3(2.2, 0.8, 0.4), "concrete", true)
end

local function corridor(id, z0) -- 2m long, walls FLUSH with the 2.2m frames
    box(id .. " Floor", vec3(0, -0.2, z0 - 1.0), vec3(3.0, 0.4, 2.0), "floor", true)
    box(id .. " Wall W", vec3(-1.3, 1.6, z0 - 1.0), vec3(0.4, 3.6, 2.0), "concrete", true)
    box(id .. " Wall E", vec3(1.3, 1.6, z0 - 1.0), vec3(0.4, 3.6, 2.0), "concrete", true)
end

local function laserRig(n, z)
    box("Emitter " .. n, vec3(-4.6, 1.1, z), vec3(0.3, 0.3, 0.3), "laser", true, false, "emitter")
    box("Receiver " .. n, vec3(4.6, 1.1, z), vec3(0.3, 0.3, 0.3), "laser", true, false, "receiver")
    box("Beam " .. n, vec3(0, 1.1, z), vec3(8.8, 0.05, 0.05), "laser", false)
end

-- R9 Relay Ring (week 8, from docs/PUZZLE_IDEAS.md): a C-shaped circuit
-- around a solid centre block. Knee-high beams; a grounded crate cuts one.
-- Each gate is held open by the beam BEHIND it — place the crate, walk
-- through, glove-pull the crate through the open doorway, repeat. The gate
-- closing at your heels IS the loop.
local function buildRelayRing()
    shell("R9", -105.4, -119.4, 14)
    framedWall("R9 NearWall", -105.4, 14)
    framedWall("R9 FarWall", -119.4, 14)
    box("Door 9", vec3(0, 1.25, -119.4), vec3(2.2, 2.5, 0.32), "metal_red", true, false, "door")
    -- centre block seals the east side: the path is S lane -> W lane -> N lane
    box("R9 Block", vec3(2.4, 1.6, -112.4), vec3(8.8, 3.6, 4.0), "concrete", true)
    -- up to the ceiling: a crate thrown over the block onto r3 opened the exit without the ring
    box("R9 Block Up", vec3(2.4, 4.0, -112.4), vec3(8.8, 1.2, 4.0), "concrete", true)
    for gi, gz in ipairs({ -110.4, -114.4 }) do -- gated dividers across the W lane
        local id = "R9 Div" .. gi
        box(id .. " W", vec3(-6.0, 1.6, gz), vec3(1.6, 3.6, 0.4), "concrete", true)
        box(id .. " E", vec3(-2.8, 1.6, gz), vec3(1.6, 3.6, 0.4), "concrete", true)
        box(id .. " Top", vec3(-4.4, 3.0, gz), vec3(1.6, 0.8, 0.4), "concrete", true)
        box(id .. " Up", vec3(-4.4, 4.0, gz), vec3(4.8, 1.2, 0.4), "concrete", true)
        box("Gate 9" .. (gi == 1 and "a" or "b"), vec3(-4.4, 1.25, gz), vec3(1.6, 2.5, 0.32),
            "metal_red", true, false, "door")
    end
    for _, r in ipairs({ { "r1", -108.0, 6.6 }, { "r2", -112.4, -2.2 }, { "r3", -117.0, 6.6 } }) do
        box("Emitter " .. r[1], vec3(-6.6, 0.35, r[2]), vec3(0.3, 0.3, 0.3), "laser", true,
            false, "emitter")
        box("Receiver " .. r[1], vec3(r[3], 0.35, r[2]), vec3(0.3, 0.3, 0.3), "laser", true,
            false, "receiver")
        box("Beam " .. r[1], vec3(0, 0.35, r[2]), vec3(1.0, 0.05, 0.05), "laser", false)
    end
    corridor("Cor9", -119.4)
end

-- R10 Atrium (week 8): a 16m hub with three wings, each holding one crate
-- behind a different lock (drone-park plate / timed body-press / glass you
-- spend a retrieved crate on). Three hub plates + three crates = exit. The
-- player keeps RETURNING to a hub that has visibly changed.
local function buildAtrium()
    shell("R10", -121.4, -137.4, 16)
    framedWall("R10 NearWall", -121.4, 16)
    framedWall("R10 FarWall", -137.4, 16)
    box("Door 10", vec3(0, 1.25, -137.4), vec3(2.2, 2.5, 0.32), "metal_red", true, false, "door")
    -- Wing W (x -8..-4): cage opened by sustained weight on p10w (drone/crate)
    box("Wing W N", vec3(-6, 1.6, -131.0), vec3(4, 3.6, 0.4), "concrete", true)
    box("Wing W S", vec3(-6, 1.6, -126.0), vec3(4, 3.6, 0.4), "concrete", true)
    box("Wing W E1", vec3(-4, 1.6, -130.15), vec3(0.4, 3.6, 1.7), "concrete", true)
    box("Wing W E2", vec3(-4, 1.6, -126.85), vec3(0.4, 3.6, 1.7), "concrete", true)
    box("Wing W Top", vec3(-4, 3.0, -128.5), vec3(0.4, 0.8, 1.6), "concrete", true)
    box("Cage W", vec3(-4, 1.25, -128.5), vec3(0.32, 2.5, 1.6), "metal_red", true, false, "door")
    -- Wing E (x 4..8): timed cage — body-press p10e and sprint
    box("Wing E N", vec3(6, 1.6, -133.0), vec3(4, 3.6, 0.4), "concrete", true)
    box("Wing E S", vec3(6, 1.6, -128.0), vec3(4, 3.6, 0.4), "concrete", true)
    box("Wing E W1", vec3(4, 1.6, -132.15), vec3(0.4, 3.6, 1.7), "concrete", true)
    box("Wing E W2", vec3(4, 1.6, -128.85), vec3(0.4, 3.6, 1.7), "concrete", true)
    box("Wing E Top", vec3(4, 3.0, -130.5), vec3(0.4, 0.8, 1.6), "concrete", true)
    box("Cage E", vec3(4, 1.25, -130.5), vec3(0.32, 2.5, 1.6), "metal_red", true, false, "door")
    -- Wing N (NW corner): crate behind an x-thin glass window
    box("Wing N S", vec3(-6, 1.6, -133.4), vec3(4, 3.6, 0.4), "concrete", true)
    box("Wing N E1", vec3(-4, 1.6, -136.95), vec3(0.4, 3.6, 0.9), "concrete", true)
    box("Wing N E2", vec3(-4, 1.6, -133.85), vec3(0.4, 3.6, 0.9), "concrete", true)
    box("Wing N Top", vec3(-4, 2.75, -135.4), vec3(0.4, 1.3, 2.2), "concrete", true)
    box("Glass 10", vec3(-4, 1.05, -135.4), vec3(0.12, 2.1, 2.2), "glass", true)
end

-- R11 The Range (week 12): charged launch + resonance bells, each taught in
-- isolation then composed once. Bell A rings off the tap-throw the player
-- already owns; Bell B is mounted high and only a charged shot arrives fast
-- enough; Bell C sits behind glass — one charged crate shatters the pane AND
-- rings the bell behind it (the shot carries through).
local function buildRange()
    shell("R11", -139.4, -157.4, 12)
    framedWall("R11 NearWall", -139.4, 12)
    framedWall("R11 FarWall", -157.4, 12)
    box("Door 11", vec3(0, 1.25, -157.4), vec3(2.2, 2.5, 0.32), "metal_red", true, false, "door")
    -- waist-high firing rail (walk around it on the east side)
    box("R11 Rail", vec3(-2.5, 0.55, -146.0), vec3(7.0, 1.1, 0.3), "", true, false, "kit_rail")
    box("Bell A Stand", vec3(-3, 0.5, -149.35), vec3(0.18, 1.0, 0.18), "metal", true)
    box("Bell A", vec3(-3, 1.2, -149.0), vec3(1.0, 1.0, 0.7), "metal_orange", true, false,
        "bell")
    box("Bell B Arm", vec3(4.6, 3.0, -154.0), vec3(2.4, 0.14, 0.14), "metal", true)
    box("Bell B", vec3(3.4, 3.0, -154.0), vec3(1.0, 1.0, 0.7), "metal_orange", true, false,
        "bell")
    box("Bell C Stand", vec3(-3, 0.5, -156.65), vec3(0.18, 1.0, 0.18), "metal", true)
    box("Bell C", vec3(-3, 1.2, -156.3), vec3(1.0, 1.0, 0.7), "metal_orange", true, false,
        "bell")
    -- Bell C's pane, with a wing wall so the shot goes THROUGH, not around
    box("R11 Wing", vec3(-5.05, 1.6, -154.8), vec3(1.9, 3.6, 0.4), "concrete", true)
    box("Glass 11", vec3(-3, 1.05, -154.8), vec3(2.2, 2.1, 0.12), "glass", true)
    corridor("Cor11", -157.4)
end

-- R12 Errand (week 12): F taught in total isolation — a chasm no crate or
-- jump can solve. The drone pad across it is a plate only a stationed SPARK
-- can press; the bridge and door latch open so recalling SPARK never
-- strands anyone. Aiming INTO the chasm gets the head-shake: refusal
-- grammar, taught before it matters.
local function buildErrand()
    framedWall("R12 NearWall", -159.4, 10)
    box("R12 Floor S", vec3(0, -0.2, -161.9), vec3(10, 0.4, 5.0), "floor", true)
    box("R12 Floor N", vec3(0, -0.2, -171.4), vec3(10, 0.4, 4.0), "floor", true)
    box("R12 Wall W", vec3(-5, 1.6, -166.4), vec3(0.4, 3.6, 14), "concrete", true)
    box("R12 Wall E", vec3(5, 1.6, -166.4), vec3(0.4, 3.6, 14), "concrete", true)
    -- red rims: hazard language on both chasm lips
    box("R12 Rim S", vec3(0, 0.03, -164.55), vec3(9.2, 0.06, 0.3), "hazard", true)
    box("R12 Rim N", vec3(0, 0.03, -169.25), vec3(9.2, 0.06, 0.3), "hazard", true)
    -- the bridge starts stowed under the north deck and slides out
    box("Bridge 12", vec3(0, -0.65, -171.7), vec3(3.0, 0.4, 5.4), "metal_blue", true, false, "kit_platform")
    framedWall("R12 FarWall", -173.4, 10)
    box("Door 12", vec3(0, 1.25, -173.4), vec3(2.2, 2.5, 0.32), "metal_red", true, false,
        "door")
    corridor("Cor12", -173.4)
end

-- R13 Alley-Oop (week 12): the combination room. A crate-eating pit, a
-- ledge with the exit — light crates fly to SPARK's catch (F the marker,
-- launch, watch the sag-and-socket), the heavy cube is too much for SPARK
-- and must be charge-launched onto its plate directly. The catwalk on the
-- east side is the player's own route up.
local function buildAlleyOop()
    framedWall("R13 NearWall", -175.4, 12)
    box("R13 Floor S", vec3(0, -0.2, -177.4), vec3(12, 0.4, 4.0), "floor", true)
    box("R13 Ledge", vec3(0, 0.5, -188.9), vec3(12, 1.4, 5.0), "concrete", true)
    box("R13 Wall W", vec3(-6, 1.6, -183.4), vec3(0.4, 3.6, 16), "concrete", true)
    box("R13 Wall E", vec3(6, 1.6, -183.4), vec3(0.4, 3.6, 16), "concrete", true)
    box("R13 Rim", vec3(0, 0.03, -179.55), vec3(11.2, 0.06, 0.3), "hazard", true)
    -- catwalk steps over the pit's east edge (proven step-offset heights)
    box("R13 Step 1", vec3(5.0, 0.15, -180.4), vec3(1.6, 0.3, 2.0), "concrete", true)
    box("R13 Step 2", vec3(5.0, 0.3, -182.4), vec3(1.6, 0.6, 2.0), "concrete", true)
    box("R13 Step 3", vec3(5.0, 0.45, -184.9), vec3(1.6, 0.9, 3.0), "concrete", true)
    -- the ledge kit: SPARK's station marker (blue), the snap-socket, and the
    -- heavy plate (its slab spawns from plates2 with visY on the ledge)
    box("Marker 13", vec3(-3, 1.26, -187.3), vec3(1.2, 0.08, 1.2), "metal_blue", true, false, "kit_pad")
    box("Socket 13", vec3(-3, 1.65, -188.5), vec3(1.0, 0.9, 1.0), "metal_orange", false,
        false, "socket")
    -- raised doorway: taller far-wall pieces, Door 13 sits on the ledge
    box("R13 FarWall W", vec3(-3.55, 2.1, -191.4), vec3(4.9, 4.6, 0.4), "concrete", true)
    box("R13 FarWall E", vec3(3.55, 2.1, -191.4), vec3(4.9, 4.6, 0.4), "concrete", true)
    box("R13 FarWall Top", vec3(0, 4.0, -191.4), vec3(2.2, 0.8, 0.4), "concrete", true)
    box("Door 13", vec3(0, 2.45, -191.4), vec3(2.2, 2.5, 0.32), "metal_red", true, false,
        "door")
    -- the heavy cube: 2.4x the light crate's edge, dark metal, launched only
    box("Heavy R13", vec3(3.5, 0.6, -176.8), vec3(1.2, 1.2, 1.2), "metal_dark", true, true,
        "crate")
    -- ledge-height corridor; R14's vestibule steps back down
    box("Cor13 Floor", vec3(0, 1.0, -192.4), vec3(3.0, 0.4, 2.0), "floor", true)
    box("Cor13 Wall W", vec3(-1.3, 2.8, -192.4), vec3(0.4, 3.6, 2.0), "concrete", true)
    box("Cor13 Wall E", vec3(1.3, 2.8, -192.4), vec3(0.4, 3.6, 2.0), "concrete", true)
end

-- R14 Duet (week 12): two lanes split by a divider — solid with a firing
-- aperture for stage 1, see-through glass for stages 2-3. The player's lane
-- is west; everything that matters is east, where only SPARK (and a good
-- throw) can go. Ends at the reunion orbit.
local function buildDuet()
    box("R14 NearWall W", vec3(-3.55, 1.6, -193.4), vec3(4.9, 3.6, 0.4), "concrete", true)
    box("R14 NearWall E", vec3(3.55, 1.6, -193.4), vec3(4.9, 3.6, 0.4), "concrete", true)
    box("R14 Floor", vec3(0, -0.2, -201.4), vec3(12, 0.4, 16), "floor", true)
    box("R14 Wall W", vec3(-6, 1.6, -201.4), vec3(0.4, 3.6, 16), "concrete", true)
    box("R14 Wall E", vec3(6, 1.6, -201.4), vec3(0.4, 3.6, 16), "concrete", true)
    -- vestibule steps down from the ledge-height Cor13 doorway
    box("R14 Step A", vec3(0, 0.4, -193.9), vec3(3.0, 0.8, 1.0), "concrete", true)
    box("R14 Step B", vec3(0, 0.2, -194.7), vec3(3.0, 0.4, 0.6), "concrete", true)
    -- divider, stage-1 section: full height with a generous firing aperture
    -- (x 0, y 2.2..3.4, z -197.7..-199.1) — the shot goes THROUGH
    box("R14 Div A1", vec3(0, 1.7, -196.55), vec3(0.3, 3.4, 2.3), "concrete", true)
    box("R14 Div A2", vec3(0, 1.7, -200.25), vec3(0.3, 3.4, 2.3), "concrete", true)
    box("R14 Div A3", vec3(0, 1.1, -198.4), vec3(0.3, 2.2, 1.4), "concrete", true)
    -- divider, stage-2/3 section: sill + unbreakable window band, open top
    box("R14 Div B Low", vec3(0, 0.55, -205.4), vec3(0.3, 1.1, 8.0), "concrete", true)
    box("R14 Div B Glass", vec3(0, 1.85, -205.4), vec3(0.12, 1.5, 8.0), "glass", true)
    -- stage 1: the bell on its pillar, dish turned toward the aperture
    box("Bell 14 Pillar", vec3(2.0, 1.5, -198.4), vec3(0.16, 3.0, 0.16), "metal", true)
    box("Bell 14", vec3(2.0, 3.05, -198.4), vec3(1.1, 1.1, 0.7), "metal_orange", true, false,
        "bell")
    forge.scene.setRotation("Bell 14", vec3(0, -90, 0))
    -- gates across the west lane (opening x -3.95..-2.35)
    for gi, gz in ipairs({ -201.4, -204.9 }) do
        local id = "R14 G" .. gi
        box(id .. " W", vec3(-4.975, 1.6, gz), vec3(2.05, 3.6, 0.4), "concrete", true)
        box(id .. " E", vec3(-1.25, 1.6, gz), vec3(2.2, 3.6, 0.4), "concrete", true)
        box(id .. " Top", vec3(-3.15, 3.0, gz), vec3(1.6, 0.8, 0.4), "concrete", true)
        box("Gate 14" .. (gi == 1 and "a" or "b"), vec3(-3.15, 1.25, gz),
            vec3(1.6, 2.5, 0.32), "metal_red", true, false, "door")
    end
    -- stage 3: pedestal + socket in the east lane, visible through the glass
    box("R14 Pedestal", vec3(3.5, 0.4, -207.4), vec3(1.2, 0.8, 1.2), "", true, false, "kit_pedestal")
    box("Socket 14", vec3(3.5, 1.25, -207.4), vec3(1.0, 0.9, 1.0), "metal_orange", false,
        false, "socket")
    -- far wall: the exit door sits in the WEST lane
    box("R14 FarWall W", vec3(-5.05, 1.6, -209.4), vec3(1.9, 3.6, 0.4), "concrete", true)
    box("R14 FarWall E", vec3(2.05, 1.6, -209.4), vec3(7.9, 3.6, 0.4), "concrete", true)
    box("R14 FarWall Top", vec3(-3, 3.0, -209.4), vec3(2.2, 0.8, 0.4), "concrete", true)
    box("Door 14", vec3(-3, 1.25, -209.4), vec3(2.2, 2.5, 0.32), "metal_red", true, false,
        "door")
    -- the end: a short landing and the light above (the week-12 finish line)
    box("End Pad", vec3(-3, -0.2, -211.4), vec3(3.0, 0.4, 4.0), "floor", true)
    box("End Wall W", vec3(-4.3, 1.6, -211.4), vec3(0.4, 3.6, 4.0), "concrete", true)
    box("End Wall E", vec3(-1.7, 1.6, -211.4), vec3(0.4, 3.6, 4.0), "concrete", true)
    -- (the old "End Cap" is gone: the pad is a passage into R15 now)
end

-- ---- X-offset builder variants (rooms 15-17 are centred on world x = X) ----
-- opts.depth: side walls extend down to -depth (R16's pit); opts.noFloor.
local function xShell(id, z0, z1, w, opts)
    opts = opts or {}
    local cz, L = (z0 + z1) * 0.5, z0 - z1
    local depth = opts.depth or 0.2
    local wallH = 3.4 + depth
    local wallY = (3.4 - depth) * 0.5
    if not opts.noFloor then
        box(id .. " Floor", vec3(X, -0.2, cz), vec3(w, 0.4, L), "floor", true)
    end
    box(id .. " Wall W", vec3(X - w * 0.5, wallY, cz), vec3(0.4, wallH, L), "concrete", true)
    box(id .. " Wall E", vec3(X + w * 0.5, wallY, cz), vec3(0.4, wallH, L), "concrete", true)
end

local function xFramedWall(id, z, w) -- full wall with a 2.2m doorway gap at X
    local seg = (w - 2.2) * 0.5
    local cx = 1.1 + seg * 0.5
    box(id .. " W", vec3(X - cx, 1.6, z), vec3(seg, 3.6, 0.4), "concrete", true)
    box(id .. " E", vec3(X + cx, 1.6, z), vec3(seg, 3.6, 0.4), "concrete", true)
    box(id .. " Top", vec3(X, 3.0, z), vec3(2.2, 0.8, 0.4), "concrete", true)
end

local function xCorridor(id, z0) -- 2m long, walls FLUSH with the 2.2m frames
    box(id .. " Floor", vec3(X, -0.2, z0 - 1.0), vec3(3.0, 0.4, 2.0), "floor", true)
    box(id .. " Wall W", vec3(X - 1.3, 1.6, z0 - 1.0), vec3(0.4, 3.6, 2.0), "concrete", true)
    box(id .. " Wall E", vec3(X + 1.3, 1.6, z0 - 1.0), vec3(0.4, 3.6, 2.0), "concrete", true)
end

local function xDoor(name, z)
    box(name, vec3(X, 1.25, z), vec3(2.2, 2.5, 0.32), "metal_red", true, false, "door")
end

-- R15 The Belt: a divider with the player gate and a belt-high slot. Crates
-- ride the belt through the slot; the player cannot fit through it.
local belts -- forward (defined with the conveyor system below)
local function buildBelt()
    xShell("R15", -213.4, -229.4, 12)
    xFramedWall("R15 NearWall", -213.4, 12)
    xFramedWall("R15 FarWall", -229.4, 12)
    xDoor("Door 15", -229.4)
    -- divider z -221.4: west | gate (x -4.1..-1.9) | mid | slot (x 0.4..1.6) | east
    box("R15 Div W", vec3(-6.55, 1.6, -221.4), vec3(4.9, 3.6, 0.4), "concrete", true)
    box("R15 Div M", vec3(-0.75, 1.6, -221.4), vec3(2.3, 3.6, 0.4), "concrete", true)
    box("R15 Div E", vec3(2.3, 1.6, -221.4), vec3(1.4, 3.6, 0.4), "concrete", true)
    box("R15 Gate Top", vec3(X, 3.0, -221.4), vec3(2.2, 0.8, 0.4), "concrete", true)
    box("R15 Slot Top", vec3(1.0, 2.225, -221.4), vec3(1.2, 2.35, 0.4), "concrete", true)
    xDoor("Gate 15", -221.4)
    -- the belt slab (top y 0.12) and the low backstops beyond both ends
    box("Belt 15", vec3(1.0, 0.06, -221.4), vec3(1.1, 0.12, 11.0), "belt", true)
    box("R15 Stop S", vec3(1.0, 0.25, -215.7), vec3(2.0, 0.5, 0.3), "metal_orange", true)
    box("R15 Stop N", vec3(1.0, 0.25, -228.95), vec3(2.0, 0.5, 0.3), "metal_orange", true)
    -- travelling pips: tiny emissive bars that sell the direction
    for i = 1, 7 do
        box("Pip 15 " .. i, vec3(1.0, 0.135, -216.0), vec3(0.8, 0.02, 0.1), "metal_white", false)
        forge.scene.setEmissive("Pip 15 " .. i, vec3(0.5, 1.3, 1.9))
    end
    xCorridor("Cor15", -229.4)
end

-- R16 The Carousel: solid floor only at the two ends (2 m thick so the pit
-- has faces), an electrified pit between, a kinematic lift across it.
local function buildCarousel()
    xShell("R16", -231.4, -249.4, 12, { noFloor = true, depth = 2.0 })
    xFramedWall("R16 NearWall", -231.4, 12)
    xFramedWall("R16 FarWall", -249.4, 12)
    xDoor("Door 16", -249.4)
    box("R16 Floor S", vec3(X, -1.0, -233.7), vec3(12, 2.0, 4.6), "floor", true)
    box("R16 Floor N", vec3(X, -1.0, -247.7), vec3(12, 2.0, 3.4), "floor", true)
    -- (the floor itself is only a collider; loose slabs over a molten bed lie on it)
    forge.scene.spawn("R16 Pit Floor", vec3(X, -1.8, -241.0), vec3(0.001, 0.001, 0.001), vec3(6, 0.2, 5.0), "metal", false)
    forge.scene.spawn("R16 Crust", vec3(X, -1.52, -241.0), vec3(1, 1, 1), vec3(0, 0, 0), "", false, "kit_crust_pit")
    box("R16 Rim S", vec3(X, 0.03, -235.85), vec3(11.2, 0.06, 0.3), "hazard", true)
    box("R16 Rim N", vec3(X, 0.03, -246.15), vec3(11.2, 0.06, 0.3), "hazard", true)
    -- four decorative tesla coils on the pit floor (tops above floor level)
    for i, c in ipairs({ { -8.0, -237.0 }, { 2.0, -237.0 }, { -8.0, -245.0 }, { 2.0, -245.0 } }) do
        box("Tesla 16 " .. i, vec3(c[1], -0.4, c[2]), vec3(0.7, 2.4, 0.7), "metal_white", false,
            false, "tesla")
    end
    -- Lift 16: KINEMATIC, top flush with the floor; setPosition sweeps it
    forge.scene.spawn("Lift 16", vec3(X, -0.15, -237.25), vec3(2.6, 0.3, 2.4),
                      vec3(1.3, 0.15, 1.2), "metal_yellow", false, "kit_platform", { kinematic = true })
    forge.scene.setEmissive("Lift 16", GLOW_TABLE.metal_yellow)
    xCorridor("Cor16", -249.4)
end

-- R17 The Reactor: emitter -> prism -> receiver; a battery behind glass; a
-- power socket; Door 17 wants both.
local function buildReactor()
    xShell("R17", -251.4, -267.4, 14)
    xFramedWall("R17 NearWall", -251.4, 14)
    xFramedWall("R17 FarWall", -267.4, 14)
    xDoor("Door 17", -267.4)
    -- emitter on the east wall (fires -x), receiver on the north wall (faces +z)
    box("Emitter 17", vec3(3.6, 0.35, -258.0), vec3(0.3, 0.3, 0.3), "laser", true, false,
        "emitter")
    forge.scene.setRotation("Emitter 17", vec3(0, 180, 0))
    box("Receiver 17", vec3(-6.0, 0.35, -267.05), vec3(0.3, 0.3, 0.3), "laser", true, false,
        "receiver")
    forge.scene.setRotation("Receiver 17", vec3(0, 90, 0))
    box("Beam 17a", vec3(-1.0, 0.35, -258.0), vec3(8.0, 0.05, 0.05), "laser", false)
    box("Beam 17b", vec3(-6.0, 0.35, -262.0), vec3(0.001, 0.001, 0.001), "laser", false)
    box("Marker 17", vec3(-6.0, 0.03, -258.0), vec3(1.0, 0.06, 1.0), "metal_violet", false, false, "kit_pad")
    -- the power socket (a cradle; the battery seats inside it)
    -- raised on a pillar the player cannot reach: SPARK carries the battery up
    -- (blue marker on the floor = SPARK's station, like R13's alley-oop)
    box("Pillar 17", vec3(1.0, 1.1, -264.0), vec3(1.0, 2.2, 1.0), "", true, false, "kit_pedestal")
    box("Socket 17", vec3(1.0, 2.65, -264.0), vec3(1.0, 0.9, 1.0), "metal_yellow", false,
        false, "socket")
    box("Marker 17s", vec3(1.0, 0.03, -262.5), vec3(1.2, 0.06, 1.2), "metal_blue", false, false, "kit_pad")
    -- battery alcove, SW corner: x -9.8..-7.8, z -251.6..-254.6. North wall
    -- closes it; the east face is a framed, breakable pane.
    box("Alcove 17 N", vec3(-8.8, 1.6, -254.8), vec3(2.4, 3.6, 0.4), "concrete", true)
    box("Alcove 17 E1", vec3(-7.8, 1.6, -251.8), vec3(0.4, 3.6, 0.4), "concrete", true)
    box("Alcove 17 E2", vec3(-7.8, 1.6, -254.4), vec3(0.4, 3.6, 0.4), "concrete", true)
    box("Alcove 17 Top", vec3(-7.8, 2.75, -253.1), vec3(0.4, 1.3, 2.2), "concrete", true)
    box("Glass 17", vec3(-7.8, 1.05, -253.1), vec3(0.12, 2.1, 2.2), "glass", true)
    -- prism + battery: bespoke bodies (axis-locked)
    forge.scene.spawn("Prism 17", vec3(0.0, 0.36, -254.0), vec3(0.7, 0.7, 0.7),
                      vec3(0.35, 0.35, 0.35), "metal_violet", true, "prism",
                      { lockRotation = true })
    forge.scene.setEmissive("Prism 17", GLOW_TABLE.metal_violet)
    forge.scene.spawn("Battery 17", vec3(-8.9, 0.36, -252.6), vec3(0.5, 0.7, 0.5),
                      vec3(0.25, 0.35, 0.25), "metal_yellow", true, "battery",
                      { lockRotation = true })
    forge.scene.setEmissive("Battery 17", vec3(1.8, 1.4, 0.12)) -- a clear yellow beacon
    -- end pad behind Door 17: the FREIGHT LIFT landing (ADR-031). The pad is
    -- the shaft floor; the lift is a kinematic slab on it that rides up the
    -- shaft to the Surface (surface.lua owns the ride).
    box("End Pad 17", vec3(X, -0.2, -269.6), vec3(3.0, 0.4, 4.4), "floor", true)
    box("End 17 Wall W", vec3(X - 1.3, 1.6, -269.6), vec3(0.4, 3.6, 4.4), "concrete", true)
    box("End 17 Wall E", vec3(X + 1.3, 1.6, -269.6), vec3(0.4, 3.6, 4.4), "concrete", true)
    box("End 17 Cap", vec3(X, 1.6, -272.0), vec3(3.0, 3.6, 0.4), "concrete", true)
    forge.scene.spawn("Freight Lift", vec3(X, 0.1, -269.65), vec3(2.1, 0.2, 4.1),
                      vec3(1.05, 0.1, 2.05), "metal_yellow", false, "kit_platform", { kinematic = true })
    forge.scene.setEmissive("Freight Lift", GLOW_TABLE.metal_yellow)
    -- the shaft above the landing (rooms have open tops; this one does not)
    box("Shaft 17 W", vec3(X - 1.3, 7.7, -269.6), vec3(0.4, 8.6, 4.4), "concrete", true)
    box("Shaft 17 E", vec3(X + 1.3, 7.7, -269.6), vec3(0.4, 8.6, 4.4), "concrete", true)
    box("Shaft 17 N", vec3(X, 7.7, -272.0), vec3(3.0, 8.6, 0.4), "concrete", true)
    box("Shaft 17 S", vec3(X, 7.7, -267.4), vec3(3.0, 8.6, 0.4), "concrete", true)
    for i = 1, 4 do -- light strips: they slide DOWN past you, so the ride reads
        local y = 1.6 + i * 2.4
        box("Shaft 17 Strip W" .. i, vec3(X - 1.08, y, -269.6), vec3(0.04, 0.08, 3.4),
            "metal_yellow", false)
        box("Shaft 17 Strip E" .. i, vec3(X + 1.08, y, -269.6), vec3(0.04, 0.08, 3.4),
            "metal_yellow", false)
        forge.scene.setEmissive("Shaft 17 Strip W" .. i, vec3(1.6, 1.2, 0.2))
        forge.scene.setEmissive("Shaft 17 Strip E" .. i, vec3(1.6, 1.2, 0.2))
    end
end

-- Data cores (8 hidden collectibles). #8 sits in R17's battery alcove. #1
-- floats on the tutorial's path to the door: the first pickup teaches the
-- CORES counter (it sat on the old elevator ledge, removed in ADR-036).
CORE_POS = {
    vec3(0.9, 0.9, -4.6), vec3(-4.2, 0.9, -42.6), vec3(4.2, 0.9, -78.6),
    vec3(6.0, 0.9, -118.0), vec3(-6.8, 0.9, -136.6), vec3(-5.2, 0.9, -156.6),
    vec3(5.2, 2.1, -190.6), vec3(-9.0, 0.9, -253.9),
}

-- The realistic dressing (facility_dress.lua). The tutorial room is built by the host,
-- so its slabs are listed here.
local function dressFacility()
    if not FACILITY_DRESS then return end
    local function host(name, p, s, tex, mesh)
        DRESS_REC[#DRESS_REC + 1] = { name = name, p = p, s = s, tex = tex, mesh = mesh }
    end
    host("Floor", vec3(0, -0.2, 0), vec3(14, 0.4, 14), "floor")
    host("Wall NW", vec3(-4.25, 1.6, -7.2), vec3(6.3, 3.6, 0.4), "concrete")
    host("Wall NE", vec3(4.25, 1.6, -7.2), vec3(6.3, 3.6, 0.4), "concrete")
    host("Wall N Top", vec3(0, 3.0, -7.2), vec3(2.2, 0.8, 0.4), "concrete")
    host("Exit Door", vec3(0, 1.25, -7.2), vec3(2.2, 2.5, 0.32), "metal_red", "door")
    host("Wall S", vec3(0, 1.6, 7.2), vec3(14.8, 3.6, 0.4), "concrete")
    host("Wall E", vec3(7.2, 1.6, 0), vec3(0.4, 3.6, 14.8), "concrete")
    host("Wall W", vec3(-7.2, 1.6, 0), vec3(0.4, 3.6, 14.8), "concrete")
    FACILITY_DRESS(DRESS_REC)
end

local function buildRooms()
    if roomsBuilt then return end
    roomsBuilt = true
    corridor("CorA", -7.4) -- gap fix: was 3.2m wide, now flush at 2.2m frames
    local roomZ = { -9.4, -21.4, -33.4, -45.4, -57.4, -69.4, -81.4, -93.4 }
    for i = 1, 8 do
        local z0 = roomZ[i]
        local id = "R" .. i
        shell(id, z0, z0 - 10, 10)
        framedWall(id .. " NearWall", z0)      -- gap fix: rooms had open entries
        framedWall(id .. " FarWall", z0 - 10)
        -- 0.32 thick vs the 0.4 frame: recessed 4 cm so an OPEN door's faces
        -- never sit coplanar with the frame's top piece (z-fighting fix).
        box("Door " .. i, vec3(0, 1.25, z0 - 10), vec3(2.2, 2.5, 0.32), "metal_red", true,
            false, "door")
        corridor("Cor" .. i, z0 - 10) -- Cor8 now leads on to R9 (week 8)
    end
    -- plates (visual slabs; logic reads the plates2 regions). visY/visScale:
    -- week-12 plates live on ledges and pedestals; offTex: the drone pad is
    -- blue by the colour law (blue = SPARK).
    for _, pl in ipairs(plates2) do
        box("Plate " .. pl.id, vec3(pl.center.x, pl.visY or 0.1, pl.center.z),
            pl.visScale or vec3(1.4, 0.2, 1.4), pl.offTex or "metal_orange", true, false,
            "plate")
    end
    -- room contents (fixtures here; crates spawn from roomCrates below)
    laserRig(2, -26.0)
    box("Pedestal 2", vec3(0, 0.5, -26.0), vec3(1.0, 1.0, 1.0), "", true, false, "kit_pedestal")
    box("Glass 3", vec3(0, 1.05, -44.1), vec3(2.2, 2.1, 0.12), "glass", true)
    laserRig(6, -74.0)
    -- R7: glass wall mid-room (framed, pane fills the gap)
    framedWall("R7 MidWall", -85.0)
    box("Glass 7", vec3(0, 1.05, -85.0), vec3(2.2, 2.1, 0.12), "glass", true)
    laserRig(8, -97.0)
    -- throwable crates from the shared data table (skip the host-spawned
    -- tutorial crates A/B/C — the room ids start at R).
    for _, c in ipairs(roomCrates) do
        if c.name:sub(1, 7) == "Crate R" then
            box(c.name, c.pos, vec3(0.5, 0.5, 0.5), "crate", true, true, "crate")
        end
    end
    -- week 8 looping rooms
    buildRelayRing()
    buildAtrium()
    corridor("Cor10", -137.4)
    -- week 12 (PITCH & CATCH): the old end cap became R11's doorway — the
    -- facility continues north through the launch pass.
    buildRange()
    buildErrand()
    buildAlleyOop()
    buildDuet()
    -- seventeen-room extension: belt, carousel, reactor (all centred on X)
    buildBelt()
    buildCarousel()
    buildReactor()
    -- data cores: colliderless, spinning, emissive cyan (logic in updateCores)
    for i, c in ipairs(CORE_POS) do
        box("Core " .. i, c, vec3(0.35, 0.35, 0.35), "metal_white", false, false, "core")
        forge.scene.setEmissive("Core " .. i, vec3(0.4, 1.6, 2.2))
    end
    -- SPARK (week 11): a real body + eye rig instead of the glass box. Both
    -- colliderless — pure Lua steering, and setRotation only moves visuals.
    -- Blue eye by the colour law: blue = SPARK/drone.
    box("Drone", vec3(1.0, 2.4, 3.0), vec3(1, 1, 1), "metal", false, false, "drone_body")
    box("Drone Eye", vec3(1.0, 2.4, 2.78), vec3(1, 1, 1), "metal_blue", false, false, "drone_eye")
    forge.log("rooms 1-17 built (belt, carousel, reactor on top of the week-12 launch pass)")
end

-- ---------------------------------------------------------------------------
local spawnCount = 0
local won = false

-- (onStart lives below roomLight/roomHint, which it reads)

-- Per-room lighting pass (week 5): key-light colour by player z (rgb * HDR
-- intensity; default warm facility key is (3.0, 2.9, 2.7)). Read most-negative
-- first since the layout runs north (-z).
local function roomLight(z)
    if z <= winZ then return vec3(2.6, 3.4, 2.6)        -- end pad: success glow
    elseif z <= -251.4 then return vec3(2.2, 3.0, 3.4)  -- R17 reactor: cold cyan
    elseif z <= -231.4 then return vec3(3.4, 2.5, 2.2)  -- R16 carousel: hot electric amber
    elseif z <= -213.4 then return vec3(3.3, 3.0, 2.2)  -- R15 belt: industrial yellow
    elseif z <= -193.4 then return vec3(2.8, 2.6, 3.4)  -- R14 duet: violet finale
    elseif z <= -175.4 then return vec3(2.4, 2.9, 3.3)  -- R13 alley-oop: trust teal
    elseif z <= -159.4 then return vec3(3.3, 2.4, 2.5)  -- R12 errand: hazard red
    elseif z <= -139.4 then return vec3(3.4, 3.1, 2.3)  -- R11 range: hot amber
    elseif z <= -121.4 then return vec3(2.9, 2.6, 3.3)  -- R10 atrium: violet calm
    elseif z <= -105.4 then return vec3(3.4, 2.5, 2.1)  -- R9 relay: alarm amber-red
    elseif z <= -93.4 then return vec3(3.7, 3.0, 2.1)   -- R8 finale: hot amber
    elseif z <= -81.4 then return vec3(2.0, 2.3, 2.9)   -- R7 glass: tense dim blue
    elseif z <= -69.4 then return vec3(2.4, 3.0, 3.0)   -- R6 plate+beam: teal
    elseif z <= -57.4 then return vec3(2.5, 3.05, 3.05) -- R5 drone intro: cool teal-white
    elseif z <= -45.4 then return vec3(2.6, 2.7, 2.9)   -- R4 double plate: cool dim
    elseif z <= -33.4 then return vec3(2.7, 2.75, 2.85) -- R3 throw: neutral-cool
    elseif z <= -21.4 then return vec3(3.1, 3.0, 2.8)   -- R2 laser: clean warm-white
    elseif z <= -9.4 then return vec3(3.0, 3.05, 3.2)   -- R1 carry: clean cool
    else return vec3(3.0, 2.9, 2.7)                     -- tutorial: warm facility
    end
end
local curLight = vec3(3.0, 2.9, 2.7)
-- The rooms have ceilings now (ADR-038): the sun only enters through the skylights, so it is
-- stronger; the lamps do most of the work and a flat fill stands in for bounced light.
local SUN_POWER, LAMP_POWER, FILL_UP, FILL_DOWN = 2.6, 5.4, 0.085, 0.060

-- Objective hints (week 7 QoL): one line per room, host draws it top-centre.
-- Same most-negative-first z ladder as roomLight.
local function roomHint(z)
    if z <= winZ then return "The freight lift. Step on - it goes up."
    elseif z <= -251.4 then return "R17: the door wants the beam on the receiver AND a battery in the high socket - the battery is behind glass; SPARK can carry it up"
    elseif z <= -231.4 then return "R16: the lift runs only while the south plate is weighed - SPARK can hold it"
    elseif z <= -213.4 then return "R15: the belt reverses while you stand on the plate - send the crate through the slot"
    elseif z <= -193.4 then return "R14: two lanes, one team - what you see through the glass, SPARK can reach"
    elseif z <= -175.4 then return "R13: SPARK catches light crates (F a spot, then launch) - the heavy one flies alone"
    elseif z <= -159.4 then return "R12: aim at the far pad and press F - SPARK flies where you point"
    elseif z <= -139.4 then return "R11: three bells - HOLD the throw to charge it"
    elseif z <= -121.4 then return "R10: three wings, three crates, three plates"
    elseif z <= -105.4 then return "R9: the beam holds the gate - pull the crate through behind you"
    elseif z <= -93.4 then return "R8: two plates AND the beam - everything you know"
    elseif z <= -81.4 then return "R7: the plate is behind glass; crates break glass"
    elseif z <= -69.4 then return "R6: plate + beam - SPARK (F) can take one of them"
    elseif z <= -57.4 then return "R5: no crates here - look at the plate and press F, SPARK holds it"
    elseif z <= -45.4 then return "R4: one crate, two plates - hold one yourself and RUN"
    elseif z <= -33.4 then return "R3: the plate is across the room; throw the crate"
    elseif z <= -21.4 then return "R2: something must sit in the beam"
    elseif z <= -9.4 then return "R1: carry a crate onto the plate"
    else return "weigh the plate to open the door - LMB grab / LMB throw"
    end
end
local curHint = nil

-- For the hint director: the room the player is in (0 = the first, 18 = the lift), whether its
-- way on is open, and how much is held, rung, filled or broken in the whole facility.
local function roomOf(z)
    if z <= winZ then return 18 end
    local r = 0
    for n = 2, VAULT.facilityCps do if z <= checkpoints[n].z then r = n - 1 end end
    return r
end
local function roomSolved(r)
    if r == 0 then return forge.scene.getPosition("Exit Door").y > 1.9 end
    local d = doors2["Door " .. r]
    return d == nil or d.want == true
end
local function progressMark()
    local n = 0
    for _, t in ipairs({ state.plates, state.bells, state.sockets, state.lasers }) do
        for _, v in pairs(t) do if v == true then n = n + 1 end end
    end
    for _, gl in pairs(glasses2) do if gl.broken then n = n + 1 end end
    return n
end


local function moveTowards(from, to, maxStep)
    local d = vec3(to.x - from.x, to.y - from.y, to.z - from.z)
    local len = math.sqrt(d.x * d.x + d.y * d.y + d.z * d.z)
    if len <= maxStep or len < 1e-6 then
        return to
    end
    local k = maxStep / len
    return vec3(from.x + d.x * k, from.y + d.y * k, from.z + d.z * k)
end

-- Player-as-weight (week 8 bugfix): the CHARACTER is not a broadphase body,
-- so physics.overlap never saw it — "stand on the plate" (R4, R10) silently
-- never worked. Plates now also test the player's position against the
-- region directly. Tight margin (0.15) so the hub's plate ROW can't be
-- double-pressed by standing between two plates.
local function playerNear(center, half, p)
    return math.abs(p.x - center.x) <= half.x + 0.15
       and math.abs(p.z - center.z) <= half.z + 0.15
       and p.y > center.y - 0.5 and p.y < center.y + 1.7
end

-- Pressure-plate sink (week 7): the DETECTION region is fixed in space, so
-- the visual slab is free to ease down ~8 cm when its plate reads pressed.
-- Generic plates rest at y 0.1; the tutorial slab ("Plate T") rests at 0.05.
local function updatePlateVisuals(dt)
    local step = 0.25 * dt
    -- (ADR-036: a settled slab is not re-written every frame)
    for _, pl in ipairs(plates2) do
        local name = pl.visName or ("Plate " .. pl.id)
        pl.visName = name
        local at = forge.scene.getPosition(name)
        local base = pl.visY or 0.1
        local ty = plateOn(pl.id) and (base - 0.08) or base
        if math.abs(at.y - ty) > 1e-4 then
            forge.scene.setPosition(name, moveTowards(at, vec3(at.x, ty, at.z), step))
        end
    end
    local tAt = forge.scene.getPosition("Plate T")
    local tTy = plate.pressed and 0.01 or 0.05
    if math.abs(tAt.y - tTy) > 1e-4 then
        forge.scene.setPosition("Plate T", moveTowards(tAt, vec3(tAt.x, tTy, tAt.z), step))
    end
end

-- =========================================================================
-- Week 12 systems: PITCH & CATCH. Charged launch (the curve lives here, the
-- press-edges live in the host), crate impact tracking, resonance bells,
-- snap-sockets, and the aim helpers SPARK's F command reads.
-- =========================================================================

-- Crate motion tracking: position deltas give every tracked crate a velocity
-- WITHOUT body ids — the same samples feed bells (swept segment), sockets
-- (rest detection) and SPARK's catch. Teleports (respawn/reset warps) read
-- as impossible speeds and are discarded.
local crateTrack = {} -- name -> {id, px..pz cur, qx..qz prev, vx..vz, ox..oz prev v, speed}
-- ADR-036: the locations sit 400 m apart in x; past this, a thing is in
-- another location and its per-frame systems idle (state kept as it was).
local ELSEWHERE_X = 150
local TICK = 1.0 / 60.0 -- one physics step
-- Outside every room and corridor? (A pit is inside: only the sides and the roof count.)
local function outOfBounds(p)
    if p.x > 200 or not FACILITY_ROOMS then return false end
    for i, b in ipairs(FACILITY_ROOMS) do
        if p.x > b[1] - 0.45 and p.x < b[2] + 0.45 and p.z > b[3] - 0.45 and p.z < b[4] + 0.45 and p.y < b[5] + 0.5 then return false end
        local mid = i >= 16 and X or 0 -- the corridor to the next room
        if math.abs(p.x - mid) < 1.9 and p.z <= b[3] + 0.5 and p.z > b[3] - 3.2 and p.y < 4.2 then return false end
        if i == 15 and p.x > -9 and p.x < 6 and p.z <= b[3] + 0.5 and p.z > b[3] - 5.0 and p.y < 5.0 then return false end -- (the passage to R15 is offset)
    end
    return p.z > -272 -- (the lift and its shaft)
end
local outFor = {} -- crate -> seconds outside

local function updateCrateTracking(dt)
    local ppx = forge.player.position().x
    local heldName = forge.player.holding()
    for _, c in ipairs(roomCrates) do
        local at = forge.scene.getPosition(c.name)
        local tr = crateTrack[c.name]
        local fresh = false -- no history to sweep or extrapolate this frame
        if not tr then
            tr = { px = at.x, py = at.y, pz = at.z, vx = 0, vy = 0, vz = 0, speed = 0 }
            crateTrack[c.name] = tr
            fresh = true
        end
        -- Resolve the crate's BODY id once (unambiguous overlap only), then
        -- read velocity from physics — the honest speed. Wall-clock deltas
        -- under-read whenever a slow frame simulates less time than it took
        -- (the anti-spiral clamp), which gutted every impact threshold.
        if not tr.id then
            local bid = forge.scene.bodyId(c.name)
            if bid ~= 0 then tr.id = bid end -- 0 = unknown (not spawned yet)
        end
        tr.sfxT = math.max((tr.sfxT or 0) - dt, 0)
        if heldName ~= c.name and drone.carrying ~= c.name and outOfBounds(at) then
            outFor[c.name] = (outFor[c.name] or 0) + dt
            if outFor[c.name] > 0.4 then
                outFor[c.name] = nil
                forge.log(string.format("crate %s left the building at (%.1f %.1f %.1f): sent home", c.name, at.x, at.y, at.z))
                VAULT.sendHome(c)
            end
        else
            outFor[c.name] = nil
        end
        local elsewhere = math.abs(at.x - ppx) > ELSEWHERE_X
        local live = tr.id and drone.carrying ~= c.name and not elsewhere
        local v = live and forge.physics.velocity(tr.id) or nil
        -- ADR-037: a warp (respawn, reset, sendHome, a test's teleport) or a
        -- pickup ends the crate's history: no segment and no approach to
        -- extrapolate across it. A warp is a jump longer than any speed seen
        -- (before or after it) could cover in this frame's simulated time.
        local held = heldName == c.name
        if not fresh then
            local dx, dy, dz = at.x - tr.px, at.y - tr.py, at.z - tr.pz
            local sp = math.max(tr.speed or 0, v and math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z) or 0)
            local reach = (sp + 2.0) * (dt + TICK)
            fresh = tr.warp or (held and not tr.held) or dx * dx + dy * dy + dz * dz > reach * reach
        end
        tr.warp, tr.held = nil, held
        if fresh then
            tr.qx, tr.qy, tr.qz = nil, nil, nil
            tr.vx, tr.vy, tr.vz, tr.speed = 0, 0, 0, 0
        else
            tr.qx, tr.qy, tr.qz = tr.px, tr.py, tr.pz -- segment start (prev frame)
        end
        tr.px, tr.py, tr.pz = at.x, at.y, at.z
        tr.ox, tr.oy, tr.oz, tr.dt = tr.vx, tr.vy, tr.vz, dt -- the approach (sweptHitsBox)
        if live then
            local prev = tr.speed or 0
            tr.vx, tr.vy, tr.vz = v.x, v.y, v.z
            tr.speed = math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z)
            -- Impact sounds: a big one-frame speed drop is a landing/collision
            -- (not for glove-held or drone-carried crates), 0.15 s per crate.
            local drop = prev - tr.speed
            if drop > 3.0 and tr.sfxT <= 0 and forge.player.holding() ~= c.name then
                tr.sfxT = 0.15
                tr.impacts = (tr.impacts or 0) + 1
                local hard = drop > 8.0
                forge.audio.play_at(hard and "assets/sounds/impact_hard.wav"
                                          or "assets/sounds/impact_soft.wav",
                                    at, hard and 1.0 or 0.8, 0.9 + math.random() * 0.2)
                if hard then
                    local pl = forge.player.position()
                    if (pl - at):length() < 6.0 then forge.camera.shake(0.15) end
                end
            end
            -- Impact speed: by the frame the segment test sees the crate
            -- inside a target's AABB, Jolt may have already resolved the
            -- contact and REFLECTED the velocity — the approach speed one
            -- frame earlier is the honest hit strength.
            tr.impact = math.max(tr.speed, prev)
        else
            tr.vx, tr.vy, tr.vz, tr.speed, tr.impact = 0, 0, 0, 0, 0
        end
    end
end

-- Charged launch: forge.player.charge() reports how long the charge-press
-- has been held; this maps it to a speed. The 0.15 s dead zone keeps every
-- tap at the legacy 11 m/s — all ten shipped rooms stand untouched. The
-- whine is three crossfaded loops, so the pitch RISES then audibly PLATEAUS;
-- the click at full power is the taught ceiling tell (sound first, no text).
local reticleCmdT = 0 -- blue command-flash countdown (F answers on the reticle)
local chargeState = { whines = nil, clicked = false, charge01 = 0, was = false }
local function updateCharge(dt)
    if reticleCmdT > 0 then
        reticleCmdT = reticleCmdT - dt
        forge.hud.set_reticle("command", math.min(reticleCmdT / 0.35, 1.0))
        if reticleCmdT <= 0 then
            forge.hud.set_reticle("default", chargeState.charge01)
        end
    end
    local c = forge.player.charge()
    if c > 0 then
        local k = math.min(math.max((c - 0.15) / 0.9, 0.0), 1.0)
        chargeState.charge01 = k
        chargeState.was = true
        forge.player.set_throw_speed(11.0 + 14.0 * k)
        if not chargeState.whines then
            chargeState.whines = {
                forge.audio.loop("assets/sounds/whine_low.wav", 0.05),
                forge.audio.loop("assets/sounds/whine_mid.wav", 0.0),
                forge.audio.loop("assets/sounds/whine_high.wav", 0.0),
            }
        end
        local w = chargeState.whines
        forge.audio.set_volume(w[1], 0.06 + 0.26 * math.max(0.0, 1.0 - k * 1.8))
        forge.audio.set_volume(w[2], 0.30 * math.max(0.0, 1.0 - math.abs(k - 0.55) * 2.4))
        forge.audio.set_volume(w[3], 0.34 * math.max(0.0, (k - 0.5) * 2.0))
        if k >= 1.0 and not chargeState.clicked then
            chargeState.clicked = true
            forge.audio.play("assets/sounds/charge_click.wav", 0.9)
        end
        if reticleCmdT <= 0 then
            forge.hud.set_reticle("default", k)
        end
    elseif chargeState.was then
        chargeState.was = false
        chargeState.clicked = false
        chargeState.charge01 = 0
        if chargeState.whines then
            for _, h in ipairs(chargeState.whines) do forge.audio.stop(h) end
            chargeState.whines = nil
        end
        if reticleCmdT <= 0 then
            forge.hud.set_reticle("default", 0)
        end
    end
end
-- The host disarms a charge on pause / focus loss (ADR-037). Scripts are
-- frozen behind a menu, so the whine is stopped here, not next update.
function cancelCharge()
    chargeState.was, chargeState.clicked, chargeState.charge01 = false, false, 0
    if chargeState.whines then
        for _, h in ipairs(chargeState.whines) do forge.audio.stop(h) end
        chargeState.whines = nil
    end
    forge.hud.set_reticle("default", 0)
end

-- Segment vs AABB (slab method): the anti-tunnel test. A full-charge crate
-- moves ~0.4 m per frame; sampling positions alone could skip a thin dish.
local function segmentHitsBox(x0, y0, z0, x1, y1, z1, c, hx, hy, hz)
    local tmin, tmax = 0.0, 1.0
    local p0 = { x0, y0, z0 }
    local d = { x1 - x0, y1 - y0, z1 - z0 }
    local lo = { c.x - hx, c.y - hy, c.z - hz }
    local hi = { c.x + hx, c.y + hy, c.z + hz }
    for i = 1, 3 do
        if math.abs(d[i]) < 1e-9 then
            if p0[i] < lo[i] or p0[i] > hi[i] then return false end
        else
            local t1, t2 = (lo[i] - p0[i]) / d[i], (hi[i] - p0[i]) / d[i]
            if t1 > t2 then t1, t2 = t2, t1 end
            if t1 > tmin then tmin = t1 end
            if t2 < tmax then tmax = t2 end
            if tmin > tmax then return false end
        end
    end
    return tmin -- where along the segment it enters the box (0..1); truthy
end

-- ADR-037: is the straight path from (x0,y0,z0) towards (x1,y1,z1) blocked
-- by the LEVEL (static/kinematic bodies: walls, closed doors) before fraction
-- tEntry, where it enters a target's detection box? Loose props (the crate
-- itself included) are ignored. A thrown crate that hit a closed door never
-- reached the pane behind it, whatever its velocity said.
local CRATE_RAY_OFF = 0.25 - 0.02 -- crate half-extent less a skin
local function pathBlocked(x0, y0, z0, x1, y1, z1, tEntry)
    local dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
    local len = math.sqrt(dx * dx + dy * dy + dz * dz)
    local reach = len * tEntry
    if reach < 0.02 then return false end
    local nx, ny, nz = dx / len, dy / len, dz / len
    -- two axes perpendicular to the segment (u x v = n)
    local ux, uy, uz
    if math.abs(ny) < 0.9 then ux, uy, uz = -nz, 0, nx else ux, uy, uz = 1, 0, 0 end
    local ul = math.sqrt(ux * ux + uy * uy + uz * uz)
    ux, uy, uz = ux / ul, uy / ul, uz / ul
    local vx, vy, vz = ny * uz - nz * uy, nz * ux - nx * uz, nx * uy - ny * ux
    local dir = vec3(nx, ny, nz)
    -- centre + 4 offset rays: the crate has width, so a door open just enough
    -- for the centre line can still catch its edge. ANY blocked ray blocks.
    local o, offs = CRATE_RAY_OFF, { { 0, 0 }, { 1, 0 }, { -1, 0 }, { 0, 1 }, { 0, -1 } }
    for _, f in ipairs(offs) do
        local a, b = f[1] * o, f[2] * o
        local id, d = forge.physics.raycast(
            vec3(x0 + ux * a + vx * b, y0 + uy * a + vy * b, z0 + uz * a + vz * b), dir, reach, true)
        if id ~= nil and d < reach - 0.01 then return true end
    end
    return false
end

-- Did a tracked crate's motion since the last frame cross a box? Two
-- segments: the real one (last position -> this one) and the one its
-- APPROACH velocity predicts (last position + last velocity * (dt + one
-- physics tick)). The second catches a hit that bounced back inside one
-- frame: at a low frame rate the physics runs several 60 Hz ticks per script
-- update, so a crate can reach a target and leave it again between two
-- samples, and neither sample (nor the segment joining them) touches it.
-- A warp or a pickup is not a sweep: tracking drops the history then (no
-- qx), see updateCrateTracking. Neither segment counts where the level stands
-- between the crate and the box (pathBlocked, ADR-037).
local function sweptHitsBox(tr, c, hx, hy, hz)
    if not tr.qx then return false end
    local te = segmentHitsBox(tr.qx, tr.qy, tr.qz, tr.px, tr.py, tr.pz, c, hx, hy, hz)
    if te and not pathBlocked(tr.qx, tr.qy, tr.qz, tr.px, tr.py, tr.pz, te) then
        return true
    end
    local t = (tr.dt or 0) + TICK
    local ex, ey, ez = tr.qx + (tr.ox or 0) * t, tr.qy + (tr.oy or 0) * t, tr.qz + (tr.oz or 0) * t
    te = segmentHitsBox(tr.qx, tr.qy, tr.qz, ex, ey, ez, c, hx, hy, hz)
    return te and not pathBlocked(tr.qx, tr.qy, tr.qz, ex, ey, ez, te) or false
end

-- A fast tracked crate that struck a pane's detection box this frame (glass
-- breaking, ADR-036): its impact speed when the sweep hits, else nil.
local function crateStrike(center, half, minSpeed)
    for _, c in ipairs(roomCrates) do
        local tr = crateTrack[c.name]
        if tr and (tr.impact or 0) > minSpeed
           and sweptHitsBox(tr, center, half.x + 0.3, half.y + 0.3, half.z + 0.3) then
            return tr.impact, c.name
        end
    end
    return nil
end

-- The crate that broke a pane flies on. At 60 fps the pane is gone before the crate
-- touches it; below about 30 fps the physics can bounce the crate off it first, within
-- one update, and then the pane broke but the shot came back (ADR-038). So a crate
-- that lost its approach speed on the pane gets it back.
local function carryThrough(name)
    local tr = name and crateTrack[name]
    if not (tr and tr.id and tr.ox) then return end
    local o2 = tr.ox * tr.ox + tr.oy * tr.oy + tr.oz * tr.oz
    if o2 < 4.5 * 4.5 or tr.vx * tr.ox + tr.vy * tr.oy + tr.vz * tr.oz > 0.5 * o2 then return end
    forge.physics.set_velocity(tr.id, vec3(tr.ox, tr.oy, tr.oz))
    tr.vx, tr.vy, tr.vz, tr.speed = tr.ox, tr.oy, tr.oz, math.sqrt(o2)
end

-- Resonance bells: hit hard enough and they RING (latched green signal any
-- door can read); too soft answers a dull thunk — "harder". relatch bells
-- re-arm after N seconds (R14's timed gate). Instruments, not enemies.
local bellFx = {}     -- name -> wobble seconds remaining
local bellCool = {}   -- id -> thunk cooldown
local bellThunks = 0  -- R11 soft-hint counter (3 thunks -> one text nudge)
local function updateBells(dt)
    for _, b in ipairs(bells2) do
        if b.relatch and state.bells[b.id] == true then
            b.relatchT = (b.relatchT or b.relatch) - dt
            if b.relatchT <= 0 then
                state.bells[b.id] = false
                b.relatchT = nil
                forge.scene.setTexture(b.name, "metal_orange")
                forge.audio.play("assets/sounds/grab.wav", 0.5)
                forge.log("bell " .. b.id .. ": re-armed")
            end
        end
        bellCool[b.id] = math.max((bellCool[b.id] or 0) - dt, 0)
        if state.bells[b.id] ~= true then
            for _, c in ipairs(roomCrates) do
                local tr = crateTrack[c.name]
                if tr and tr.qx and (tr.impact or 0) > 6.0 then
                    if sweptHitsBox(tr, b.center, b.half.x + 0.3, b.half.y + 0.3, b.half.z + 0.3) then
                        if tr.impact >= b.ringSpeed then
                            state.bells[b.id] = true
                            b.relatchT = b.relatch
                            bellFx[b.name] = 0.9
                            forge.scene.setTexture(b.name, "metal_green")
                            forge.audio.play("assets/sounds/gong.wav", 0.9)
                            forge.fx.burst(b.center, 26)
                            forge.log("bell " .. b.id .. ": RUNG ("
                                      .. string.format("%.1f", tr.impact) .. " m/s)")
                        elseif bellCool[b.id] <= 0 then
                            bellCool[b.id] = 0.5
                            bellFx[b.name] = 0.25
                            bellThunks = bellThunks + 1
                            forge.audio.play("assets/sounds/thunk.wav", 0.8)
                            forge.fx.burst(b.center, 4)
                            forge.log("bell " .. b.id .. ": too soft ("
                                      .. string.format("%.1f", tr.impact) .. " m/s)")
                        end
                        break
                    end
                end
            end
        end
        -- Wobble answer-back: a decaying euler shake on the dish (visual
        -- only), composed over the bell's base orientation.
        local k = bellFx[b.name]
        if k then
            k = k - dt
            local br = b.baseRot or vec3(0, 0, 0)
            if k <= 0 then
                bellFx[b.name] = nil
                forge.scene.setRotation(b.name, br)
            else
                bellFx[b.name] = k
                local a = math.sin(k * 22.0) * 7.0 * k
                forge.scene.setRotation(b.name, vec3(br.x + a, br.y, br.z + a * 0.5))
            end
        end
    end
end

-- Snap-sockets: the forgiveness basin. Lands close and slow -> eased into
-- the seat; resting in the seat is the (continuous) signal. Heavy crates
-- and glove-held crates are never eased.
-- Who may seat where: a socket with `only` takes that entity alone; the
-- others take light crates only (never heavy cubes, the battery or the prism).
local function socketAccepts(s, name)
    if s.only then return name == s.only end
    if s.accepts then return s.accepts(name) end -- module sockets (the relay's cells)
    return name:sub(1, 5) ~= "Heavy" and name ~= "Battery 17" and name ~= "Prism 17"
       and name:sub(1, 5) ~= "Cell "
end

local function updateSockets(dt, pp)
    for _, s in ipairs(sockets2) do
        local occupied = false
        -- hysteresis: a seated crate stays "filled" through a small bounce
        local keepD2, keepDy = 0.12, 0.35
        if state.sockets[s.id] == true then
            keepD2, keepDy = 0.30, 0.55
        end
        -- ADR-036: crate positions come from this frame's tracking (read once
        -- per crate, not once per crate per socket); only crates within the
        -- seat's largest reach (keep or magnet) are looked at at all.
        local reachMax = math.max(keepD2, 0.64)
        if s.magnet and state.sockets[s.id] ~= true then
            reachMax = math.max(reachMax, s.magnet * s.magnet)
        end
        local sx, sz = s.seat.x, s.seat.z
        for _, c in ipairs(roomCrates) do
            local tr = crateTrack[c.name]
            local qx, qz = sx, sz
            if tr then qx, qz = tr.px, tr.pz end
            local fx, fz = qx - sx, qz - sz
            if fx * fx + fz * fz < reachMax and socketAccepts(s, c.name)
               and drone.carrying ~= c.name then
                local at = tr and vec3(tr.px, tr.py, tr.pz) or forge.scene.getPosition(c.name)
                local dx, dy, dz = at.x - s.seat.x, at.y - s.seat.y, at.z - s.seat.z
                local d2 = dx * dx + dz * dz
                if d2 < keepD2 and math.abs(dy) < keepDy then
                    occupied = true
                else
                    local pd = vec3(at.x - pp.x, at.y - pp.y, at.z - pp.z)
                    local nearPlayer = pd.x * pd.x + pd.y * pd.y + pd.z * pd.z < 5.8
                    if s.grabby then -- hand-placed seats: ease anything NOT in the glove
                        nearPlayer = forge.player.holding() == c.name
                    end
                    local tr = crateTrack[c.name]
                    -- socket magnet: a module seat may set `magnet` (m): a released or
                    -- resting prop within that reach of a FREE seat is drawn in
                    local reach, reachY = 0.64, 0.9
                    if s.magnet and state.sockets[s.id] ~= true then
                        reach, reachY = s.magnet * s.magnet, s.magnet + 0.3
                    end
                    if d2 < reach and math.abs(dy) < reachY and (tr and tr.speed or 0) < 3.5
                       and not nearPlayer then
                        local eased = moveTowards(at, s.seat, 3.0 * dt)
                        forge.scene.setPosition(c.name, eased)
                        if tr then tr.px, tr.py, tr.pz = eased.x, eased.y, eased.z end
                        for _, body in ipairs(forge.physics.overlap(at, vec3(0.3, 0.3, 0.3))) do
                            forge.physics.set_velocity(body, vec3(0, 0, 0))
                        end
                    end
                end
            end
        end
        if occupied ~= (state.sockets[s.id] == true) then
            state.sockets[s.id] = occupied
            forge.audio.play(occupied and "assets/sounds/clunk.wav" or "assets/sounds/grab.wav")
            if s.sfxOn then
                forge.audio.play(occupied and s.sfxOn or s.sfxOff)
            end
            forge.scene.setTexture(s.name, occupied and "metal_green" or (s.offTex or "metal_orange"))
            forge.fx.burst(s.seat, 10)
            forge.log("socket " .. s.id .. (occupied and ": filled" or ": empty"))
        end
    end
end

-- Aim helpers. aimRay passes through listed see-through panes (R14's
-- divider glass: you can SEE it, SPARK can BE there); flightClear is the
-- straight-line validity rule — a blocked path is a characterful refusal,
-- a stuck drone would be a bug.
local function inBox(p, c, h, pad)
    return math.abs(p.x - c.x) <= h.x + pad and math.abs(p.y - c.y) <= h.y + pad
       and math.abs(p.z - c.z) <= h.z + pad
end

local function aimRay(origin, dir, maxDist)
    local dist, traveled = maxDist, 0.0
    for _ = 1, 3 do
        local _, d = forge.physics.raycast(origin, dir, dist)
        if not d then return nil end
        local hit = vec3(origin.x + dir.x * d, origin.y + dir.y * d, origin.z + dir.z * d)
        local through = false
        for _, tp in ipairs(transparents) do
            if inBox(hit, tp.center, tp.half, 0.08) then
                through = true
                break
            end
        end
        if not through then return hit, traveled + d end
        origin = vec3(hit.x + dir.x * 0.25, hit.y + dir.y * 0.25, hit.z + dir.z * 0.25)
        traveled = traveled + d + 0.25
        dist = dist - d - 0.25
        if dist <= 0.1 then return nil end
    end
    return nil
end

local function flightClear(from, to)
    local dx, dy, dz = to.x - from.x, to.y - from.y, to.z - from.z
    local len = math.sqrt(dx * dx + dy * dy + dz * dz)
    if len < 0.5 then return true end
    local hit = aimRay(from, vec3(dx / len, dy / len, dz / len), len - 0.45)
    return hit == nil
end

-- A settled, F-stationed SPARK is weight: plates read its 2D footprint the
-- way they read a parked drone (parkId path untouched).
local function droneStationedOn(pl)
    if not drone.station then return false end
    local at = forge.scene.getPosition(drone.name)
    local sx = at.x - drone.station.x
    local sy = at.y - drone.station.y
    local sz = at.z - drone.station.z
    if sx * sx + sy * sy + sz * sz > 0.16 then return false end
    return math.abs(drone.station.x - pl.center.x) <= pl.half.x + 0.35
       and math.abs(drone.station.z - pl.center.z) <= pl.half.z + 0.35
end

-- Nearest deposit point (socket seat or plate top) within reach of the
-- station: where a caught crate gets placed.
local function findDeposit()
    local from = drone.station or forge.scene.getPosition(drone.name)
    local best, bestD2 = nil, 2.8 * 2.8
    for _, s in ipairs(sockets2) do
        local dx, dz = s.seat.x - from.x, s.seat.z - from.z
        local d2 = dx * dx + dz * dz
        if d2 < bestD2 then
            best, bestD2 = vec3(s.seat.x, s.seat.y, s.seat.z), d2
        end
    end
    for _, pl in ipairs(plates2) do
        local dx, dz = pl.center.x - from.x, pl.center.z - from.z
        local d2 = dx * dx + dz * dz
        if d2 < bestD2 then
            best, bestD2 = vec3(pl.center.x, pl.center.y, pl.center.z), d2
        end
    end
    return best
end

-- SPARK personality pass (week 11): the drone is a body + eye rig now. It
-- flies nose-first, banks into turns, watches the player when settled, and
-- ANSWERS commands with motion on top of the week-9 beeps — a decaying
-- barrel-roll waggle for "yes", a firm head-shake with a pinched aperture
-- for "no". All procedural Lua; setRotation (ADR-027) is the engine seam.
local droneTime = 0
local droneYaw = 0
local droneMood, droneMoodT = nil, 0 -- "happy" | "no", seconds remaining
-- R17 soft hint: time in the room with the battery still behind glass, and
-- the countdown to the next chirp (SPARK hovers at the pane, lowest priority).
local fSnaps = {} -- F aim-assist targets, filled by the locations (surface.lua)
local hint17 = { t = 0, chirp = 0, active = false, chirps = 0 }
local HINT17_POS = vec3(-6.4, 1.3, -253.1)
local function battery17Caged()
    local gl
    for _, g in ipairs(glasses2) do if g.name == "Glass 17" then gl = g end end
    if not gl or gl.broken then return false end
    local b = forge.scene.getPosition("Battery 17")
    return b.x < -7.8 and b.z < -251.6 and b.z > -254.6
end
local atan2 = math.atan2 or math.atan -- two-arg atan across Lua versions
-- Yaw (deg) that points the model's -Z forward along (dx, dz).
local function yawToward(dx, dz) return math.deg(atan2(-dx, -dz)) end
local function shortArc(a) return (a + 180) % 360 - 180 end

-- What F would do now: { ok, station, park (a parks id: he blocks that beam), back, word }.
local droneF = nil -- seconds F has been down
function droneBack()
    drone.station, drone.parkedAt, drone.via = nil, nil, nil
    if not drone.carrying then drone.deposit = nil end
end
function dronePlan(p)
    local eye, dir = forge.player.look()
    local hit = aimRay(eye, dir, 34.0)
    local reach = hit and math.sqrt((hit.x - eye.x) ^ 2 + (hit.y - eye.y) ^ 2 + (hit.z - eye.z) ^ 2) or 34.0
    -- a beam he can stand in: looking at the beam near its spot is enough
    for id, park in pairs(drone.parks) do
        if id:sub(1, 1) == "b" and p.z > park.zMin and p.z < park.zMax then
            local bx, by, bz = park.pos.x - eye.x, park.pos.y - eye.y, park.pos.z - eye.z
            local along = bx * dir.x + by * dir.y + bz * dir.z
            local off = math.sqrt(math.max(bx * bx + by * by + bz * bz - along * along, 0))
            if along > 0 and along < reach + 2.0 and off < 0.45 + 0.09 * along then
                return { ok = true, station = park.pos, park = id, word = "block the beam" }
            end
        end
    end
    local lure = drone.lure -- something he wants to do himself: looking roughly there is enough
    if lure and lure.station and not drone.station then
        local lx, ly, lz = lure.look.x - eye.x, lure.look.y - eye.y, lure.look.z - eye.z
        local l = math.sqrt(lx * lx + ly * ly + lz * lz)
        if l < 13.0 and (lx * dir.x + ly * dir.y + lz * dir.z) / math.max(l, 0.01) > (l < 4 and 0.80 or 0.93) then
            return { ok = true, station = lure.station, word = lure.word }
        end
    end
    if not hit then return { ok = false, word = "too far away" } end
    if hit.y < p.y - 2.2 and p.x < 200 then return { ok = false, word = "nothing to stand on down there" } end
    if (hit.x - p.x) ^ 2 + (hit.z - p.z) ^ 2 < 2.6 then return { ok = true, back = true, station = hit, word = "come back" } end
    -- aim assist (fSnaps: { at, r, station, when }): a far or hidden spot takes the command
    -- from anywhere near it
    local station, word = nil, "wait here"
    for _, sn in ipairs(fSnaps) do
        local sx, sz = hit.x - sn.at.x, hit.z - sn.at.z
        if sx * sx + sz * sz < sn.r * sn.r and (not sn.when or sn.when(p)) then station = sn.station break end
    end
    for _, pl in ipairs(plates2) do -- a plate: right on it
        local dx, dz = math.abs(hit.x - pl.center.x), math.abs(hit.z - pl.center.z)
        if dx < pl.half.x + 0.55 and dz < pl.half.z + 0.55 and math.abs(hit.y - pl.center.y) < 1.1 then
            station, word = station or vec3(pl.center.x, pl.center.y + 0.42, pl.center.z), "hold the plate"
            break
        end
    end
    station = station or vec3(math.floor(hit.x * 2 + 0.5) / 2, hit.y + 0.9, math.floor(hit.z * 2 + 0.5) / 2)
    for _, z in ipairs(noFly) do
        if inBox(station, z.center, z.half, 0) then return { ok = false, station = station, word = "not safe there" } end
    end
    local at = forge.scene.getPosition(drone.name)
    if not flightClear(eye, station) and not flightClear(at, station) then return { ok = false, station = station, word = "no way through" } end
    return { ok = true, station = station, word = word }
end
-- Carries a plan of dronePlan out.
function droneGo(plan, p, at)
    if plan.ok then
        if plan.back then
            droneBack()
            droneMood, droneMoodT = "happy", 0.6
            forge.log("drone: returning")
        else
            drone.deposit = nil
            drone.parkedAt = plan.park
            drone.station = not plan.park and plan.station or nil
            -- not in a straight line from where he floats: over the player's head first
            drone.via = not flightClear(at, plan.station) and vec3(p.x, p.y + 1.5, p.z) or nil
            droneMood, droneMoodT = "ack", 0.45 -- eye snaps wide, nose dips
            reticleCmdT = 0.35                  -- the reticle answers in blue
            forge.fx.burst(plan.station, 6)
            forge.log(string.format("drone: go there (%.1f, %.1f, %.1f) - %s", plan.station.x, plan.station.y, plan.station.z, plan.word))
        end
        forge.audio.play("assets/sounds/beep_ok.wav")
    else
        forge.audio.play("assets/sounds/beep_no.wav", 0.7)
        droneMood, droneMoodT = "no", 0.8
        PROMPT = { text = "F  SPARK: " .. plan.word, left = 1.8 }
        forge.log("drone: can't go there - " .. plan.word)
    end
end
-- The mark: a ring where he would go, blue or red, and the word under the crosshair.
function droneMark(plan)
    if not drone.markBuilt and plan then
        drone.markBuilt = true
        forge.scene.spawn("Spark Mark", vec3(0, -50, 0), vec3(1, 1, 1), vec3(0, 0, 0), "metal_blue", false, "spark_mark", { shadow = false })
    end
    if not drone.markBuilt then return end
    if plan and plan.station then
        local low = plan.park and 0.0 or -0.80
        if plan.word == "hold the plate" then low = -0.30 end
        forge.scene.setPosition("Spark Mark", vec3(plan.station.x, plan.station.y + low, plan.station.z))
        forge.scene.setRotation("Spark Mark", vec3(0, droneTime * 60, 0))
        forge.scene.setEmissive("Spark Mark", plan.ok and vec3(0.5, 1.9, 6.0) or vec3(5.0, 0.4, 0.2))
    else
        forge.scene.setPosition("Spark Mark", vec3(0, -50, 0))
    end
    PROMPT = plan and { text = "F  " .. (plan.ok and "SPARK: " or "SPARK cannot: ") .. plan.word, left = 0.1 } or nil
end

local function updateDrone(dt)
    droneTime = droneTime + dt
    local p = forge.player.position()
    local at = forge.scene.getPosition(drone.name)
    -- The glove wins: grabbing what SPARK carries makes SPARK let go.
    if drone.carrying and forge.player.holding() == drone.carrying then
        drone.carrying = nil
        drone.deposit = nil
    end
    -- Q: come back. Always, from anywhere; he answers with a turn in the air.
    if forge.input.pressed("q") then
        local away = drone.station ~= nil or drone.parkedAt ~= nil
        droneBack()
        forge.audio.play("assets/sounds/beep_ok.wav", away and 1.0 or 0.5)
        droneMood, droneMoodT = "happy", away and 0.8 or 0.5
        forge.log(away and "drone: recalled" or "drone: here already")
    end
    -- F: go where I look. Held for a moment it shows a mark and what he would do there; he
    -- flies when the key comes up. What can be seen can be reached (ADR-040).
    if forge.input.pressed("f") then droneF = 0.0 end
    if droneF then
        droneF = droneF + dt
        local plan = dronePlan(p)
        if forge.input.down("f") then
            if droneF > 0.16 then droneMark(plan) end
        else
            droneF = nil
            droneMark(nil)
            droneGo(plan, p, at)
        end
    end
    -- Left behind: once the player is well past the room he was put in, he comes by himself.
    if drone.station or drone.parkedAt then
        local spot = drone.station or drone.parks[drone.parkedAt].pos
        local gone
        if spot.x < 200 and p.x < 200 then gone = roomOf(p.z) > roomOf(spot.z) and p.z < spot.z - 13.0 and not drone.carrying
        else gone = (p.x - spot.x) ^ 2 + (p.z - spot.z) ^ 2 > 70 * 70 end
        if gone then
            droneBack()
            forge.audio.play("assets/sounds/beep_ok.wav", 0.5)
            forge.log("drone: follows by itself")
        end
    end

    -- Catch: a stationed SPARK snatches fast LIGHT crates that reach it.
    -- Heavy crates trigger the sink-drop-headshake — the mass rule taught
    -- as comedy, enforced as constraint.
    if drone.station and not drone.carrying and drone.failT <= 0 then
        for _, c in ipairs(roomCrates) do
            local tr = crateTrack[c.name]
            if tr and tr.speed > 6.0 then
                local cx, cy, cz = at.x - tr.px, at.y - tr.py, at.z - tr.pz
                local d2 = cx * cx + cy * cy + cz * cz
                local pdx, pdy, pdz = tr.px - p.x, tr.py - p.y, tr.pz - p.z
                local farFromPlayer = pdx * pdx + pdy * pdy + pdz * pdz > 6.8
                local approaching = tr.vx * cx + tr.vy * cy + tr.vz * cz > 0
                if d2 < 1.7 and farFromPlayer and approaching then
                    if c.name:sub(1, 5) == "Heavy" then
                        drone.failT = 1.3 -- sink under it, drop it, shake it off
                        forge.audio.play("assets/sounds/beep_no.wav")
                        droneMood, droneMoodT = "no", 1.0
                        forge.log("drone: TOO HEAVY")
                    else
                        drone.carrying = c.name
                        drone.sagT = 0.8
                        drone.deposit = findDeposit()
                        if not drone.trust then
                            drone.trust = true -- the arc: flinches become braces
                            forge.log("drone: first catch - trust unlocked")
                        end
                        forge.audio.play("assets/sounds/snap.wav", 0.9)
                        forge.fx.burst(vec3(tr.px, tr.py, tr.pz), 14)
                        forge.log("drone: CAUGHT " .. c.name)
                    end
                    break
                end
            end
        end
    end
    drone.failT = math.max(drone.failT - dt, 0)
    drone.celebrateT = math.max(drone.celebrateT - dt, 0)

    -- R17 soft hint timer: counts only while the player is in the reactor
    -- with the battery still caged; any other state resets it.
    if p.z <= -251.4 and p.z > -267.4 and battery17Caged() then
        hint17.t = hint17.t + dt
    else
        hint17.t, hint17.active = 0, false
    end
    hint17.chirp = math.max(hint17.chirp - dt, 0)
    hint17.active = hint17.t >= 45.0 and not drone.carrying

    -- Movement target, by priority: fail-sink > deposit run > station >
    -- park > reunion orbit > shoulder cruise.
    local target
    if drone.failT > 0 and drone.station then
        target = vec3(drone.station.x, drone.station.y - 0.75, drone.station.z)
    elseif drone.carrying and drone.deposit then
        target = vec3(drone.deposit.x, drone.deposit.y + 1.15, drone.deposit.z)
        -- a RAISED seat (R17's pillar): climb straight up first so the
        -- hanging crate clears the pillar's edge, then slide across
        if drone.deposit.y > 2.0 and at.y < drone.deposit.y + 0.55 then
            target = vec3(at.x, drone.deposit.y + 1.15, at.z)
        end
    elseif drone.via then
        target = drone.via
        if (at.x - target.x) ^ 2 + (at.y - target.y) ^ 2 + (at.z - target.z) ^ 2 < 0.25 then drone.via = nil end
    elseif drone.station then
        target = drone.station
    elseif drone.parkedAt then
        target = drone.parks[drone.parkedAt].pos
    elseif drone.celebrateT > 0 then
        local a = drone.celebrateT * 2.6
        target = vec3(p.x + math.cos(a) * 1.6,
                      p.y + 0.6 + (6.0 - drone.celebrateT) * 0.35,
                      p.z + math.sin(a) * 1.6)
    elseif hint17.active then
        target = HINT17_POS -- lowest priority: hover in front of the caged battery
    elseif drone.lure then
        target = drone.lure.at -- (a location has something for him: capsule.lua, wood_life.lua)
    else
        -- cruise ABOVE the walls toward a spot beside/ahead of the player
        -- (a location module may lift the cruise height: terraces, shafts)
        target = vec3(p.x + 1.0, ext.cruiseY and ext.cruiseY(p) or 4.2, p.z - 1.3)
    end
    local hintMode = hint17.active and not drone.station and not drone.parkedAt
                     and not (drone.failT > 0) and not drone.carrying
                     and drone.celebrateT <= 0
    if hintMode then
        local hx, hy, hz = at.x - HINT17_POS.x, at.y - HINT17_POS.y, at.z - HINT17_POS.z
        if hx * hx + hy * hy + hz * hz < 0.25 and hint17.chirp <= 0 then
            hint17.chirp = 20.0
            hint17.chirps = hint17.chirps + 1
            forge.audio.play("assets/sounds/chirp_hint.wav")
            droneMood, droneMoodT = "happy", 0.6
            forge.log("drone: hint chirp (battery behind glass)")
        end
    end
    local speed = (drone.station or drone.parkedAt or drone.celebrateT > 0) and 9.0 or drone.speed
    -- the further behind, the faster: he keeps up with a sprint and is never missing for long
    local behind = math.sqrt((target.x - at.x) ^ 2 + (target.z - at.z) ^ 2)
    if behind > 120.0 and not drone.carrying then at = target end -- (somebody was put somewhere else altogether)
    if behind > 5.0 and not drone.carrying then speed = math.min(speed + (behind - 5.0) * 1.6, 40.0) end
    local goal = moveTowards(at, target, speed * dt)
    -- (a copy: once there, what comes back IS the target, and it must not wander with him)
    local nextPos = vec3(goal.x, goal.y + math.sin(droneTime * 3.0) * (goal == target and 0.06 or 0.02), goal.z) -- idle bob
    if drone.sagT > 0 then
        -- catch reaction: sag under the momentum, two recovery bobs
        drone.sagT = drone.sagT - dt
        local k = math.max(drone.sagT, 0) / 0.8
        nextPos.y = nextPos.y - (0.45 * k - math.sin((1.0 - k) * 12.6) * 0.1 * k)
    end
    if droneMood == "flinch" and droneMoodT > 0 then
        nextPos.y = nextPos.y - 0.4 * droneMoodT -- duck!
    end
    if REBORN and REBORN.sparkAt then nextPos = REBORN.sparkAt end -- (by the tube he has brought us to)
    forge.scene.setPosition(drone.name, nextPos)

    -- Carried crate rides the underside, velocity pinned; released over the
    -- deposit point (the socket's forgiveness basin does the final seating).
    if drone.carrying then
        local hold = vec3(nextPos.x, nextPos.y - 0.38, nextPos.z)
        forge.scene.setPosition(drone.carrying, hold)
        for _, body in ipairs(forge.physics.overlap(hold, vec3(0.3, 0.3, 0.3))) do
            forge.physics.set_velocity(body, vec3(0, 0, 0))
        end
        if drone.deposit then
            local ddx, ddz = nextPos.x - drone.deposit.x, nextPos.z - drone.deposit.z
            if ddx * ddx + ddz * ddz < 0.09 then
                drone.carrying = nil
                drone.deposit = nil
                forge.audio.play("assets/sounds/beep_ok.wav", 0.8)
                droneMood, droneMoodT = "happy", 0.9 -- the proud barrel-roll
                forge.log("drone: delivered")
            end
        end
    end

    -- Facing: nose-first when going somewhere, watch the player when not.
    local mx, mz = target.x - at.x, target.z - at.z
    local moveDist = math.sqrt(mx * mx + mz * mz)
    local wantYaw
    local eyeScale = 1.0
    if moveDist > 0.35 then
        wantYaw = yawToward(mx, mz)
    else
        wantYaw = yawToward(p.x - at.x, p.z - at.z)
        if drone.lure and not drone.station and not drone.parkedAt and not drone.lure.back then
            wantYaw = yawToward(drone.lure.look.x - at.x, drone.lure.look.z - at.z)
            eyeScale = 1.15
        end
        if hintMode then -- look at the pane
            wantYaw = yawToward(-7.8 - at.x, -253.1 - at.z)
        end
        -- Bell curiosity (R11 only, room-flagged): when idle, glance at the
        -- nearest unrung bell — a zero-cost hint in the learned grammar.
        if not drone.station and not drone.parkedAt and p.z <= drone.bellZone.zMax
           and p.z >= drone.bellZone.zMin then
            local best, bestD2 = nil, 1e9
            for _, b in ipairs(bells2) do
                if state.bells[b.id] ~= true and b.center.z >= drone.bellZone.zMin then
                    local bx, bz = b.center.x - at.x, b.center.z - at.z
                    local d2 = bx * bx + bz * bz
                    if d2 < bestD2 then best, bestD2 = b, d2 end
                end
            end
            if best then
                wantYaw = yawToward(best.center.x - at.x, best.center.z - at.z)
                eyeScale = 1.12
            end
        end
    end
    local turn = shortArc(wantYaw - droneYaw)
    local maxTurn = 240 * dt
    if turn > maxTurn then turn = maxTurn elseif turn < -maxTurn then turn = -maxTurn end
    droneYaw = droneYaw + turn
    -- Bank into the turn, tip into motion; a live mood says it louder.
    local roll = -turn * 2.2
    local pitch = -math.min(moveDist * 6.0, 14.0)
    -- Catcher stance (room-flagged: only where a catch solution exists):
    -- lean back, aperture wide, slow ready sway. The stance IS the hint.
    if drone.station and not drone.carrying and moveDist <= 0.35 and drone.failT <= 0 then
        for _, zn in ipairs(drone.catcherZones) do
            if drone.station.z >= zn.zMin and drone.station.z <= zn.zMax
               and (not zn.xMin or (drone.station.x >= zn.xMin and drone.station.x <= zn.xMax)) then
                pitch = 15.0
                eyeScale = math.max(eyeScale, 1.3)
                roll = roll + math.sin(droneTime * 2.2) * 6.0
                break
            end
        end
    end
    if drone.trust and chargeState.charge01 > 0.2 then
        -- Trust arc: a charging glove aimed AT SPARK reads as eager, not
        -- threatening — brace and lean in.
        local eye, dir = forge.player.look()
        local vx, vy, vz = at.x - eye.x, at.y - eye.y, at.z - eye.z
        local vl = math.sqrt(vx * vx + vy * vy + vz * vz)
        if vl > 0.5 and (vx * dir.x + vy * dir.y + vz * dir.z) / vl > 0.98 then
            pitch = 10.0
            eyeScale = math.max(eyeScale, 1.35)
        end
    elseif not drone.trust and not drone.station and droneMoodT <= 0 then
        -- Before trust: an un-commanded fast crate whizzing past = flinch.
        for _, c in ipairs(roomCrates) do
            local tr = crateTrack[c.name]
            if tr and tr.speed > 7.0 then
                local fx, fy, fz = tr.px - at.x, tr.py - at.y, tr.pz - at.z
                if fx * fx + fy * fy + fz * fz < 2.0 then
                    droneMood, droneMoodT = "flinch", 0.6
                    break
                end
            end
        end
    end
    if droneMoodT > 0 then
        droneMoodT = droneMoodT - dt
        local k = math.max(droneMoodT, 0)
        if droneMood == "happy" then
            roll = roll + math.sin(k * 18.0) * 22.0 * k -- decaying waggle
            eyeScale = 1.0 + 0.4 * k                    -- aperture pops wide
        elseif droneMood == "ack" then
            pitch = pitch - 33.0 * k                    -- nose-dip toward the point
            eyeScale = 1.0 + 0.5 * k                    -- aperture snaps wide
        elseif droneMood == "flinch" then
            droneYaw = droneYaw + math.sin(k * 26.0) * 5.0 * k -- rattled
            eyeScale = 0.7                                     -- squint
        else -- "no"
            droneYaw = droneYaw + math.sin(k * 20.0) * 9.0 * k -- head-shake
            eyeScale = 1.0 - 0.45 * k                          -- pinched
        end
    end
    if roll > 25 then roll = 25 elseif roll < -25 then roll = -25 end
    forge.scene.setRotation(drone.name, vec3(pitch, droneYaw, roll))
    -- The eye rides the body's front, mirrors its pose, pulses with mood.
    local yr = math.rad(droneYaw)
    forge.scene.setPosition("Drone Eye",
                            vec3(nextPos.x - math.sin(yr) * 0.22, nextPos.y + 0.01,
                                 nextPos.z - math.cos(yr) * 0.22))
    forge.scene.setRotation("Drone Eye", vec3(pitch, droneYaw, roll))
    forge.scene.setScale("Drone Eye", vec3(eyeScale, eyeScale, eyeScale))
end

local function droneAt(parkId)
    if drone.parkedAt ~= parkId then return false end
    local at = forge.scene.getPosition(drone.name)
    local goal = drone.parks[parkId].pos
    local dx, dy, dz = at.x - goal.x, at.y - goal.y, at.z - goal.z
    return dx * dx + dy * dy + dz * dz < 0.09 -- actually arrived
end

-- ---- Checkpoints + void recovery (week 6) --------------------------------
-- how: what it was, see REBORN.die; "reset" (R) shows nothing. level: of the water, if it was water
function respawnPlayer(how, level)
    local from = forge.player.position()
    local took = how ~= "reset" and PACK and PACK.guard(how)
    if took then -- something one wore has taken this death
        forge.player.teleport(PACK.safe or checkpoints[curCp].pos)
        forge.audio.play("assets/sounds/snap.wav", 1.0, 0.7)
        forge.camera.shake(0.5)
        forge.hud.toast(took .. ": used up", 3.0)
        return
    end
    -- outdoors one stands before the tube again (R only takes one back to the area's start)
    local tube = how ~= "reset" and REBORN and REBORN.tubeFor(curCp, from) or nil
    local to = tube and tube.stand or checkpoints[curCp].pos
    if tube and PACK then PACK.died(how, from) end
    forge.player.teleport(to)
    forge.log("respawn at checkpoint " .. curCp)
    if not tube or not REBORN.die(how, from, to, tube, level) then
        forge.audio.play("assets/sounds/land.wav")
    end
end

-- Send a throwable home: release it from the glove and from SPARK first.
local function sendHome(c)
    if forge.player.holding() == c.name then forge.player.drop() end
    if drone.carrying == c.name then
        drone.carrying = nil
        drone.deposit = nil
    end
    forge.scene.setPosition(c.name, c.pos)
    local id = forge.scene.bodyId(c.name)
    if id ~= 0 then forge.physics.set_velocity(id, vec3(0, 0, 0)) end
    if crateTrack[c.name] then crateTrack[c.name].warp = true end -- no sweep across it
end

-- =========================================================================
-- Rooms 15-17 + run systems: conveyor, lift, pit, tesla coils, reactor,
-- data cores, run timer. Order of update calls lives in onUpdate.
-- =========================================================================
HUM = HUM or {} -- loop handles survive hot reload (never stack a second copy)

local function approach(v, target, step)
    if math.abs(target - v) <= step then return target end
    return v + (target > v and step or -step)
end

local function inZ(p, a, b) return p.z <= a and p.z >= b end

-- ---- Run stats ----------------------------------------------------------
local run = { t = 0, shown = -1, eligible = true }
local function fmtTime(s)
    s = math.floor(s)
    return string.format("%d:%02d", s // 60, s % 60)
end
local function refreshBest()
    local b = forge.game.load("best_time")
    forge.hud.set_stat("BEST", (b and b > 0) and fmtTime(b) or "")
end
local function updateRunTimer(dt)
    if won then return end
    run.t = run.t + dt
    local whole = math.floor(run.t)
    if whole ~= run.shown then
        run.shown = whole
        forge.hud.set_stat("TIME", fmtTime(run.t))
    end
end

-- ---- Data cores ---------------------------------------------------------
local cores = { got = {}, n = 0, t = 0 }
local function updateCores(dt, pp)
    cores.t = cores.t + dt
    for i, base in ipairs(CORE_POS) do
        -- ADR-036: a core more than 60 m off is out of sight (facility far
        -- plane 100 m, rooms walled): it keeps its last bob until you return.
        local fx, fz = base.x - pp.x, base.z - pp.z
        if not cores.got[i] and fx * fx + fz * fz < 3600 then
            local name = "Core " .. i
            local pos = vec3(base.x, base.y + math.sin(cores.t * 1.7 + i) * 0.1, base.z)
            forge.scene.setPosition(name, pos)
            forge.scene.setRotation(name, vec3(0, cores.t * 70 + i * 45, 0))
            forge.render.light("core" .. i, pos, vec3(0.08, 0.32, 0.45), 3.0)
            if (pp - pos):length() < 1.2 then
                cores.got[i] = true
                cores.n = cores.n + 1
                forge.scene.setPosition(name, vec3(0, -100, 0))
                forge.render.clear_light("core" .. i)
                forge.audio.play("assets/sounds/pickup.wav", 0.9)
                forge.fx.burst(pos, 22, vec3(0.3, 1.4, 2.0))
                forge.hud.toast("DATA CORE " .. cores.n .. "/" .. #CORE_POS, 2.5)
                forge.hud.set_stat("CORES", cores.n .. "/" .. #CORE_POS)
                forge.log("core " .. i .. " collected (" .. cores.n .. "/" .. #CORE_POS .. ")")
                if cores.n == #CORE_POS then
                    forge.audio.play("assets/sounds/secret.wav", 1.0)
                    forge.hud.toast("ALL DATA CORES RECOVERED", 4.0)
                    forge.log("all data cores recovered")
                end
                if cores.n > forge.game.load("cores_best") then
                    forge.game.save("cores_best", cores.n)
                end
            end
        end
    end
end

-- ---- R15: conveyors -------------------------------------------------------
-- Dynamic bodies in the belt's volume get the belt's horizontal velocity
-- (vertical kept); a grounded player on it is carried with player.push.
belts = {
    { id = "b15", name = "Belt 15", x = 1.0, z0 = -215.9, z1 = -226.9, hw = 0.55, speed = 2.2,
      cur = 2.2, off = 0, pips = "Pip 15 ", npips = 7, zMin = -229.4, zMax = -213.4,
      hum = "belt",
      dirFn = function() return plateOn("p15r") and -1 or 1 end }, -- -1 = north
}
local function updateBelts(dt, pp)
    local held = forge.player.holding()
    for _, b in ipairs(belts) do
        local sgn = b.dirFn()
        if sgn ~= b.sgn then
            b.sgn = sgn -- chevrons point north unrotated; flip them for south
            forge.scene.setRotation(b.name, vec3(0, sgn > 0 and 180 or 0, 0))
        end
        b.cur = approach(b.cur, sgn * b.speed, 12.0 * dt)
        local zc, hl = (b.z0 + b.z1) * 0.5, math.abs(b.z0 - b.z1) * 0.5
        local by = b.y or 0.5 -- volume centre height (module belts run on gantries)
        for _, id in ipairs(forge.physics.overlap(vec3(b.x, by, zc), vec3(b.hw, 0.45, hl))) do
            local nm = forge.scene.bodyName(id)
            if nm ~= held and nm ~= drone.carrying then
                local v = forge.physics.velocity(id)
                if math.abs(v.x) > 0.01 or math.abs(v.z - b.cur) > 0.01 then
                    forge.physics.kick(id, vec3(-v.x, 0, b.cur - v.z)) -- kick wakes sleepers
                end
            end
        end
        if forge.player.grounded() and math.abs(pp.x - b.x) <= b.hw
           and pp.z <= b.z0 and pp.z >= b.z1 and pp.y > by - 0.2 and pp.y < by + 1.1 then
            forge.player.push(vec3(0, 0, b.cur))
        end
        local L = math.abs(b.z1 - b.z0)
        b.off = (b.off - b.cur * dt) % L
        for i = 1, b.npips do
            local s = ((i - 1) * L / b.npips + b.off) % L
            forge.scene.setPosition(b.pips .. i, vec3(b.x, b.pipY or 0.135, b.z0 - s))
        end
        if HUM[b.hum] then
            local near = inZ(pp, b.zMax, b.zMin) and math.abs(pp.x - b.x) < (b.hearX or 1e9)
            local loud = math.abs(b.cur) > 0.05 and near
            forge.audio.set_volume(HUM[b.hum], loud and (b.humVol or 0.35) or 0.0)
        end
    end
end

-- ---- R16: lift, pit, tesla coils ------------------------------------------
local lift = { zS = -237.25, zN = -244.75, speed = 1.6, z = -237.25, dwell = 0, north = true,
               moving = false }
local function updateLift(dt, pp)
    local powered = plateOn("p16s")
    local prev = lift.z
    if not powered then
        lift.north, lift.dwell = true, 0 -- return to the south dock and wait
        lift.z = approach(lift.z, lift.zS, lift.speed * dt)
    elseif lift.dwell > 0 then
        lift.dwell = lift.dwell - dt
    else
        local tz = lift.north and lift.zN or lift.zS
        lift.z = approach(lift.z, tz, lift.speed * dt)
        if lift.z == tz then
            lift.dwell = 2.0
            lift.north = not lift.north
        end
    end
    forge.scene.setPosition("Lift 16", vec3(X, -0.15, lift.z))
    lift.moving = math.abs(lift.z - prev) > 1e-6
    if HUM.lift then
        forge.audio.set_volume(HUM.lift,
            (lift.moving and inZ(pp, -231.4, -249.4)) and 0.35 or 0.0)
    end
end

local pit = { zMin = -246.0, zMax = -236.0, xMin = -8.8, xMax = 2.8, cool = 0 }
local tesla = {}
for i, c in ipairs({ { -8.0, -237.0 }, { 2.0, -237.0 }, { -8.0, -245.0 }, { 2.0, -245.0 } }) do
    tesla[i] = { pos = vec3(c[1], 0.6, c[2]), t = (i - 1) * 0.8, flash = 0 }
end
local ZAP_COL = vec3(0.7, 1.0, 3.0)
local function inPit(p)
    return p.x >= pit.xMin and p.x <= pit.xMax and p.z <= pit.zMax and p.z >= pit.zMin
end
local function updatePit(dt, pp)
    pit.cool = pit.cool - dt
    if pp.y < -0.3 and inPit(pp) and pit.cool <= 0 then
        pit.cool = 1.0
        forge.audio.play("assets/sounds/impact_soft.wav", 1.0, 0.7)
        forge.camera.shake(0.5)
        forge.fx.burst(pp, 36, vec3(9.0, 3.0, 0.3))
        forge.log("pit: the melt takes the player")
        respawnPlayer("lava")
    end
    for _, c in ipairs(roomCrates) do
        local tr = crateTrack[c.name] -- this frame's position (ADR-036)
        local at = tr and vec3(tr.px, tr.py, tr.pz) or forge.scene.getPosition(c.name)
        if at.y < -0.9 and at.y > -4.0 and inPit(at) then
            forge.audio.play_at("assets/sounds/zap.wav", at, 1.0)
            forge.fx.burst(at, 24, ZAP_COL)
            forge.log("pit: ZAP " .. c.name)
            sendHome(c)
        end
    end
    -- decorative coils (ambient only): charge whine, then an arc + flash
    if pp.z < -214.0 and pp.z > -262.0 and math.abs(pp.x) < ELSEWHERE_X then
        -- the heat in the floor's cracks, breathing on the walls and under the lift
        pit.glow = (pit.glow or 0) + dt
        for i, z in ipairs({ -238.4, -243.6 }) do
            local g = 1.0 + 0.16 * math.sin(pit.glow * 2.3 + i * 2.1) + 0.10 * math.sin(pit.glow * 7.1 + i)
            forge.render.light("pit16_" .. i, vec3(-3.0, -1.0, z), vec3(13.0 * g, 4.2 * g, 0.8 * g), 9.5)
        end
        pit.lit = true
        pit.ember = (pit.ember or 0) - dt
        if pit.ember <= 0 then -- embers rise from the cracks
            pit.ember = 0.09 + math.random() * 0.12
            forge.fx.burst(vec3(-8.6 + math.random() * 11.2, -1.35, -245.6 + math.random() * 9.2), 2, vec3(7.0, 2.6, 0.5))
        end
    elseif pit.lit then
        pit.lit = false
        for i = 1, 2 do forge.render.clear_light("pit16_" .. i) end
    end
    if pp.z < -214.0 and pp.z > -262.0 then
        for i, ts in ipairs(tesla) do
            local prev = ts.t
            ts.t = ts.t + dt
            if ts.t >= 3.2 then
                ts.t = ts.t - 3.2
                forge.audio.play_at("assets/sounds/tesla_charge.wav", ts.pos, 0.8)
            end
            if prev < 1.0 and ts.t >= 1.0 then
                forge.audio.play_at("assets/sounds/zap.wav", ts.pos, 0.7)
                forge.fx.burst(ts.pos, 12, ZAP_COL)
                ts.flash = 0.18
            end
            if ts.flash > 0 then
                ts.flash = ts.flash - dt
                forge.render.light("tesla" .. i, ts.pos, vec3(0.8, 1.6, 6.0), 8.0)
                if ts.flash <= 0 then forge.render.clear_light("tesla" .. i) end
            end
        end
    end
end

-- ---- R17: the reactor circuit ---------------------------------------------
local RX = { o = vec3(3.3, 0.35, -258.0), marker = vec3(-6.0, 0.36, -258.0), recvFace = -266.9 }
local function updateReactor(dt)
    -- forgiveness: a loose, slow prism near the marker eases onto it
    local pat = forge.scene.getPosition("Prism 17")
    local tr = crateTrack["Prism 17"]
    local held = forge.player.holding() == "Prism 17"
    local dx, dz = pat.x - RX.marker.x, pat.z - RX.marker.z
    local dh = math.sqrt(dx * dx + dz * dz)
    if not held and drone.carrying ~= "Prism 17" and tr and tr.speed < 1.5
       and dh < 0.7 and dh > 0.005 then
        pat = moveTowards(pat, vec3(RX.marker.x, pat.y, RX.marker.z), 1.5 * dt)
        forge.scene.setPosition("Prism 17", pat)
        local id = forge.scene.bodyId("Prism 17")
        if id ~= 0 then forge.physics.set_velocity(id, vec3(0, 0, 0)) end
    end
    local o = RX.o
    local hid, hd = forge.physics.raycast(o, vec3(-1, 0, 0), 16.0)
    hd = hd or 16.0
    local onPrism = hid ~= nil and forge.scene.bodyName(hid) == "Prism 17"
    forge.scene.setPosition("Beam 17a", vec3(o.x - hd * 0.5, o.y, o.z))
    forge.scene.setScale("Beam 17a", vec3(hd, 0.05, 0.05))
    local connected = false
    if onPrism then
        local o2 = vec3(pat.x, 0.35, pat.z - 0.45)
        local _, d2 = forge.physics.raycast(o2, vec3(0, 0, -1), 14.0)
        d2 = d2 or 14.0
        forge.scene.setPosition("Beam 17b", vec3(o2.x, o2.y, o2.z - d2 * 0.5))
        forge.scene.setScale("Beam 17b", vec3(0.05, 0.05, d2))
        local reach = o2.z - RX.recvFace
        connected = math.abs(pat.x - RX.marker.x) <= 0.2 and d2 >= reach - 0.12
    else
        forge.scene.setScale("Beam 17b", vec3(0.001, 0.001, 0.001))
    end
    -- The empty socket ASKS for power: slow yellow pulse + dim yellow light;
    -- once powered, the socket's own steady green (set on fill) takes over.
    if state.sockets.s17 ~= true then
        local k = 0.5 + 0.5 * math.sin(droneTime * 2.0)
        forge.scene.setEmissive("Socket 17", vec3(0.25 + 1.5 * k, 0.2 + 1.2 * k, 0.02 + 0.12 * k))
        forge.render.light("sock17", vec3(1.0, 3.3, -263.6), vec3(1.0 + 0.8 * k, 0.8 + 0.6 * k, 0.1), 3.5)
    else
        forge.render.light("sock17", vec3(1.0, 3.3, -263.6), vec3(0.1, 0.8, 0.2), 3.0)
    end
    if connected ~= state.circuit then
        state.circuit = connected
        local rpos = forge.scene.getPosition("Receiver 17")
        forge.audio.play(connected and "assets/sounds/prism.wav" or "assets/sounds/chirp_sad.wav")
        forge.scene.setTexture("Receiver 17", connected and "metal_green" or "laser")
        forge.fx.burst(rpos, 14, connected and vec3(0.3, 2.0, 0.6) or vec3(2.0, 0.4, 0.3))
        forge.log("reactor: circuit " .. (connected and "CONNECTED" or "DISCONNECTED"))
    end
end

-- Mood kit: one point light per room, red lights at emitters, SPARK's eye.
local lightRooms = {}
for i, z0 in ipairs({ -9.4, -21.4, -33.4, -45.4, -57.4, -69.4, -81.4, -93.4 }) do
    lightRooms[i] = { x = 0, z0 = z0, len = 10 }
end
for _, r in ipairs({ { 0, -105.4, 14 }, { 0, -121.4, 16 }, { 0, -139.4, 18 }, { 0, -159.4, 14 },
                     { 0, -175.4, 16 }, { 0, -193.4, 16 }, { X, -213.4, 16 }, { X, -231.4, 18 },
                     { X, -251.4, 16 } }) do
    lightRooms[#lightRooms + 1] = { x = r[1], z0 = r[2], len = r[3] }
end

-- ==== Script modules (ADR-031) ============================================
-- The run ends on the Surface now: winRun() is the one finish line (best
-- time, fanfare, win screen), called by the mission that ends the game.
local function winRun()
    if won then return end
    won = true
    local p = forge.player.position()
    forge.audio.play("assets/sounds/kick.wav")
    forge.audio.play("assets/sounds/chime.wav")
    forge.audio.play("assets/sounds/fanfare.wav")
    forge.fx.burst(vec3(p.x, p.y + 0.5, p.z), 30)
    if run.eligible then
        local best = forge.game.load("best_time")
        if not best or best <= 0 or run.t < best then
            forge.game.save("best_time", run.t)
            forge.log("new best time " .. fmtTime(run.t))
        end
    end
    refreshBest()
    forge.log("*** VAULT RUN COMPLETE: seventeen rooms and the Surface (" .. fmtTime(run.t) .. ") ***")
    forge.game.win() -- raise the win screen (host owns the menu)
end

-- The location/mission layer lives in its own files. They extend the
-- generic systems above through this kit — shared tables, not copies — so a
-- plate, bell, socket, belt or crate a module appends is a real one, run by
-- the same code as R1-R17. Checkpoints past the facility's are a module's:
-- the z ladder never auto-advances into them (their z is -1e9).
local FACILITY_CPS = #checkpoints

-- ==== Save slots (ADR-035) ==================================================
-- A save is the run at its current checkpoint plus what the checkpoint
-- ladder cannot re-derive: which data cores are in, the run clock, and the
-- mission progress. Plain key=value lines; the host stamps the date and owns
-- the files (forge.game.write_save / read_save). Loading is a soft restart
-- into that state - resetGame(), then the Continue path (resumeAt) - so the
-- room you were in starts fresh: a load resumes at the last checkpoint.
local SAVE_VERSION = 1
local saveBusy = false -- no autosave while a load rebuilds the run
local PLACE_NAMES = { -- module checkpoint areas, as the slot list shows them
    arrival = "The Surface - head-house", relay = "The Surface - relay yard",
    ravine = "The Surface - ravine", ledge = "The Surface - ledge", belt = "The Surface - ore belt",
    land = "The Spillway - landing", plaza = "The Spillway - plaza", w = "The Spillway - sluice",
    c = "The Spillway - current", e = "The Spillway - turbine hall", crest = "The Spillway - dam crest", wood = "The Hollow Wood",
}
local function placeName(cp)
    if cp <= 1 then return "Facility - entrance" end
    if cp <= FACILITY_CPS then return "Facility - room " .. (cp - 1) end
    local area = checkpoints[cp] and checkpoints[cp].area
    return PLACE_NAMES[area] or ("Checkpoint " .. cp)
end

-- Monotonic save order: the next seq is one past the highest seen in memory or
-- in any slot, so two saves in the same second still sort (Continue tie-break).
local SAVE_SLOTS = { "auto", "slot1", "slot2", "slot3" }
local lastSeq = 0
local function nextSeq()
    local m = lastSeq
    for _, slot in ipairs(SAVE_SLOTS) do
        local kv = parseSave(forge.game.read_save(slot))
        local q = kv and math.tointeger(tonumber(kv.seq or "")) or 0
        if q > m then m = q end
    end
    lastSeq = m + 1
    return lastSeq
end

function saveState()
    local got = {}
    for i = 1, #CORE_POS do
        if cores.got[i] then got[#got + 1] = i end
    end
    local out = {
        "version=" .. SAVE_VERSION,
        "checkpoint=" .. curCp,
        "furthest=" .. furthest,
        "where=" .. placeName(curCp),
        "time=" .. string.format("%.1f", run.t),
        "eligible=" .. (run.eligible and 1 or 0),
        "cores=" .. table.concat(got, ","),
        "cores_n=" .. cores.n,
        "cores_total=" .. #CORE_POS,
        "seq=" .. nextSeq(),
    }
    if Missions then
        for _, def in ipairs(Missions.list) do
            out[#out + 1] = "mis_" .. def.id .. "_st=" .. Missions.status(def.id)
            out[#out + 1] = "mis_" .. def.id .. "_obj=" .. Missions.bits(def.id)
        end
    end
    if PACK then
        out[#out + 1] = "pack=" .. PACK.save()
        out[#out + 1] = "fog=" .. BOOK.save()
    end
    if QUESTS then out[#out + 1] = "quests=" .. QUESTS.save() end
    if WOOD then out[#out + 1] = "wood=" .. WOOD.save() end
    out[#out + 1] = "end=1" -- the sentinel: a file cut short has no end line
    return table.concat(out, "\n") .. "\n"
end

-- ADR-037: a save is checked WHOLE before anything is touched. The payload
-- (after the host's saved=/saved_unix= stamp) starts with version=1 and ends
-- with end=1; every line is key=value; the required keys are there and parse;
-- the checkpoint is one this build has. Returns the key table, or nil + why.
local SAVE_REQUIRED = { "version", "checkpoint", "furthest", "where", "time", "eligible",
                        "cores", "cores_n", "cores_total", "end" }
local function asInt(s) return math.tointeger(tonumber(s or "")) end
function parseSave(text)
    if type(text) ~= "string" then return nil, "no text" end
    local lines = {}
    for line in (text .. "\n"):gmatch("([^\n]*)\n") do
        line = line:gsub("\r$", "")
        if line ~= "" then lines[#lines + 1] = line end
    end
    local kv, first = {}, nil
    for _, line in ipairs(lines) do
        local k, v = line:match("^([%w_]+)=(.*)$")
        if not k then return nil, "not key=value: " .. line:sub(1, 24) end
        if not first and k ~= "saved" and k ~= "saved_unix" then first = line end
        kv[k] = v
    end
    if first ~= "version=" .. SAVE_VERSION then return nil, "no version=" .. SAVE_VERSION .. " first" end
    if lines[#lines] ~= "end=1" then return nil, "no end=1 last (cut short)" end
    for _, k in ipairs(SAVE_REQUIRED) do
        if kv[k] == nil then return nil, "missing " .. k end
    end
    local cp, far = asInt(kv.checkpoint), asInt(kv.furthest)
    if not cp or cp < 1 or cp > #checkpoints then return nil, "checkpoint out of range" end
    if not far or far < 1 or far > #checkpoints then return nil, "furthest out of range" end
    local t = tonumber(kv.time)
    if not t or t ~= t or t < 0 or t >= 360000 then return nil, "bad time" end
    if kv.eligible ~= "0" and kv.eligible ~= "1" then return nil, "bad eligible" end
    local n = asInt(kv.cores_n)
    if not n or n < 0 or n > #CORE_POS or not asInt(kv.cores_total) then return nil, "bad core count" end
    if kv.cores ~= "" then
        for id in (kv.cores .. ","):gmatch("([^,]*),") do
            local i = asInt(id)
            if not i or not CORE_POS[i] then return nil, "bad core id" end
        end
    end
    for k, v in pairs(kv) do
        if k:sub(1, 4) == "mis_" and (not asInt(v) or asInt(v) < 0) then return nil, "bad " .. k end
    end
    -- a mission's status is 0..2 and its bits fit its objectives; "complete" (2)
    -- needs every required (non-optional) objective bit set
    if Missions then
        for _, def in ipairs(Missions.list) do
            local st, ob = kv["mis_" .. def.id .. "_st"], kv["mis_" .. def.id .. "_obj"]
            st, ob = st and asInt(st), ob and asInt(ob)
            if st and (st < 0 or st > 2) then return nil, "bad mission status " .. def.id end
            if ob and ob >= (1 << #def.objectives) then return nil, "bad mission bits " .. def.id end
            if st == 2 then
                for _, o in ipairs(def.objectives) do
                    if not o.optional and ((ob or 0) >> (o.bit - 1)) & 1 == 0 then
                        return nil, "complete mission missing objective " .. def.id
                    end
                end
            end
        end
    end
    if kv.saved_unix and not asInt(kv.saved_unix) then return nil, "bad saved_unix" end
    if kv.seq and (not asInt(kv.seq) or asInt(kv.seq) < 0 or asInt(kv.seq) >= 2147483648) then
        return nil, "bad seq"
    end
    return kv
end

local function applySave(kv)
    local cp = asInt(kv.checkpoint)
    resetGame() -- a clean run: props home, latches clear, the locations reset
    if Missions then
        -- mission progress goes through the store, where the Continue path
        -- (Missions.load, called by a location's resume) reads it
        for _, def in ipairs(Missions.list) do
            for _, f in ipairs({ "_st", "_obj" }) do
                local key = "mis_" .. def.id .. f
                forge.game.save(key, asInt(kv[key]) or 0)
            end
        end
        Missions.tracked = nil
        Missions.load()
    end
    furthest = asInt(kv.furthest)
    if PACK then PACK.load(kv.pack) BOOK.load(kv.fog) end -- (an older save has neither: nothing found yet)
    if QUESTS then QUESTS.load(kv.quests) end
    if WOOD then WOOD.load(kv.wood) end
    resumeAt(cp)
    if PACK then CAPSULE.resume() end
    for id in kv.cores:gmatch("%d+") do -- cores already in stay in
        local i = tonumber(id)
        if CORE_POS[i] and not cores.got[i] then
            cores.got[i] = true
            cores.n = cores.n + 1
            forge.scene.setPosition("Core " .. i, vec3(0, -100, 0))
            forge.render.clear_light("core" .. i)
        end
    end
    forge.hud.set_stat("CORES", cores.n .. "/" .. #CORE_POS)
    run.t, run.shown = tonumber(kv.time), -1
    run.eligible = kv.eligible == "1"
    forge.hud.set_stat("TIME", fmtTime(run.t))
end

-- The whole snapshot is decoded and range-checked (parseSave) before the run
-- is touched; the apply step is pcall'd so saveBusy is cleared on every exit.
function loadState(text)
    local kv, why = parseSave(text)
    if not kv then
        forge.log("load: damaged save (" .. tostring(why) .. "): the run is unchanged")
        return false
    end
    saveBusy = true
    local ok, err = pcall(applySave, kv)
    saveBusy = false
    if not ok then
        forge.log("load: error while applying (" .. tostring(err) .. ")")
        return false
    end
    forge.log("load: checkpoint " .. curCp .. " (" .. placeName(curCp) .. "), " .. cores.n
              .. " cores, " .. fmtTime(run.t))
    return true
end

-- The host's menu calls these; tests too (slot "test").
function saveGame(slot)
    return forge.game.write_save(slot, saveState())
end
function loadGame(slot)
    local text = forge.game.read_save(slot)
    if not text then
        forge.log("load: no save in slot " .. tostring(slot))
        return false
    end
    return loadState(text)
end
-- The host asks these to label the slots ("Damaged") and pick Continue: the
-- newest save that checks out whole (none: the host's legacy checkpoint).
function saveValid(slot)
    return parseSave(forge.game.read_save(slot)) ~= nil
end
function continueSlot()
    local best, bestT, bestQ = nil, nil, nil
    for _, slot in ipairs(SAVE_SLOTS) do
        local kv = parseSave(forge.game.read_save(slot))
        local t = kv and (asInt(kv.saved_unix) or 0)
        local q = kv and (asInt(kv.seq) or 0)
        if t and (not best or t > bestT or (t == bestT and q > bestQ)) then best, bestT, bestQ = slot, t, q end
    end
    return best
end
-- Autosave on every checkpoint reached (the slot Continue prefers when newest).
local function autosave()
    if saveBusy or won or (VAULT and VAULT.testing) then return end -- (a test place never touches a real run)
    forge.game.write_save("auto", saveState())
end

VAULT = {
    state = state, plates = plates2, bells = bells2, sockets = sockets2, crates = roomCrates,
    glasses = glasses2, doors = doors2, noFly = noFly, transparents = transparents, fSnaps = fSnaps,
    checkpoints = checkpoints, drone = drone, crateTrack = crateTrack, belts = belts,
    run = run, cores = cores, ext = ext, glow = GLOW_TABLE, facilityCps = FACILITY_CPS,
    box = box, moveTowards = moveTowards, approach = approach, sendHome = sendHome,
    respawn = function(how, level) respawnPlayer(how or "short", level) end, playerNear = playerNear, inBox = inBox,
    plateOn = plateOn, bellRung = bellRung, socketFilled = socketFilled, win = winRun,
    keyLight = function() return curLight * SUN_POWER end,
    fillLight = function() return curLight * FILL_UP, curLight * FILL_DOWN end,
    lampLight = function(i) local l = FACILITY_LAMPS[i] return l.p, roomLight(l.p.z) * (LAMP_POWER * l.k) end,
    isWon = function() return won end,
    cp = function() return curCp end,
    autosave = function() autosave() end,
    sparkMood = function(mood, secs) droneMood, droneMoodT = mood, secs end, -- "happy", "ack", "no", "flinch"
    -- A module checkpoint (respawn point). Past the facility, the LATEST one
    -- reached is what Continue resumes (sub-areas are not a line).
    setCp = function(n, quiet)
        if n == curCp then return end
        curCp = n
        if not quiet then forge.audio.play("assets/sounds/chime.wav", 0.5) end
        forge.log("checkpoint reached (" .. curCp .. ")")
        if curCp > FACILITY_CPS or curCp > furthest then
            furthest = curCp
            if not VAULT.testing then forge.game.save_checkpoint(furthest) end
        end
        autosave()
    end,
    mood = function(m, t) droneMood, droneMoodT = m, t end,
    -- doors2 entries are normalised at load; a module's door goes through here
    addDoor = function(name, d)
        if d.closedPos then
            d.closed, d.open = d.closedPos, d.openPos
        else
            local dx, dy = d.x or 0, d.y or 1.25
            d.closed, d.open = vec3(dx, dy, d.z), vec3(dx, dy + (d.lift or 2.3), d.z)
        end
        d.speed, d.want = d.speed or 2.2, false
        doors2[name] = d
    end,
}
Missions, Interact, SURFACE, SPILLWAY = nil, nil, nil, nil -- a failed module stays OFF (no stale mix)
forge.include("assets/scripts/voice.lua")  -- VOICE: spoken lines and the hint director (ADR-039)
forge.include("assets/scripts/cinema.lua") -- CINEMA: scenes that take the camera
forge.include("assets/scripts/teach.lua")  -- TEACH: each control shown once, when it is needed
forge.include("assets/scripts/story.lua")  -- STORY: waking up, KEEPER's escape
forge.include("assets/scripts/title.lua")  -- TITLE: the name, in light
forge.include("assets/scripts/boot.lua")   -- BOOT: a machine wakes, seen from inside
forge.include("assets/scripts/reborn.lua") -- REBORN: dying, and the spare bodies
forge.include("assets/scripts/cable.lua")  -- CABLE: the ride through the data cable
forge.include("assets/scripts/missions.lua")
forge.include("assets/scripts/quests.lua")  -- QUESTS: people, the journal, the tracker
forge.include("assets/scripts/surface.lua")
forge.include("assets/scripts/spillway.lua")
forge.include("assets/scripts/ending.lua")    -- the cable station, Bram, the ride out
forge.include("assets/scripts/pack.lua")      -- PACK: what one finds, carries, makes and loses
forge.include("assets/scripts/book.lua")      -- BOOK: what the map and the other pages say
forge.include("assets/scripts/capsule.lua")   -- CAPSULE: the lock, stepping into a new body, the legs
BODY_CLIPS, FOE_PARTS = nil, nil
forge.include("assets/scripts/body_clips.lua") -- BODY_CLIPS: UNIT-7's clips, their speeds and moments
forge.include("assets/scripts/land.lua")      -- LAND: places beyond the first three
forge.include("assets/scripts/combat.lua")    -- COMBAT: strikes, guard, stepping aside, being hit
forge.include("assets/scripts/foe_parts.lua")  -- FOE_PARTS: what each forester breaks into (generated)
forge.include("assets/scripts/foes.lua")      -- FOES: KEEPER's foresters
forge.include("assets/scripts/hook.lua")      -- HOOK: the drum legs; the body wears what one wears
forge.include("assets/scripts/harvester.lua") -- BOSS: the machine below the mast
forge.include("assets/scripts/yard.lua")      -- YARD: a plain place to try fighting
WOOD = nil
forge.include("assets/scripts/wood.lua")      -- WOOD: the Hollow Wood
FACILITY_DRESS = nil
forge.include("assets/scripts/facility_dress.lua")

function onStart()
    forge.log("scene.lua loaded (" .. _VERSION .. ") - seventeen rooms")
    if not roomsBuilt then
        buildRooms()
        dressFacility()
        STORY.build()
    end
    -- Colour language (week 9): the host spawned the tutorial props before
    -- the law existed — retint them. red = locked, orange = interactable.
    forge.scene.setTexture("Exit Door", "metal_red")
    forge.scene.setTexture("Plate T", "metal_orange")
    -- Week 5 audio beds: persistent looping voices (own volume). Guarded so a
    -- hot-reload of this script doesn't stack a second copy on top.
    if not audioStarted then
        audioStarted = true
        -- handles kept (ADR-031): the location layer ducks these outdoors
        HUM.amb = forge.audio.loop("assets/sounds/ambient.wav", 0.30) -- HVAC room tone
        HUM.music = forge.audio.loop("assets/sounds/music.wav", 0.22) -- minor pad underscore
    end
    if not HUM.belt then HUM.belt = forge.audio.loop("assets/sounds/hum_belt.wav", 0.0) end
    if not HUM.lift then HUM.lift = forge.audio.loop("assets/sounds/hum_platform.wav", 0.0) end
    -- Mood kit (idempotent: same ids overwrite): fog, one light per room,
    -- a small red light at every laser emitter.
    forge.render.set_fog(vec3(0.020, 0.024, 0.034), 0.010)
    forge.render.set_sky({ zenith = vec3(0.55, 0.78, 1.15), horizon = vec3(0.80, 0.92, 1.10),
                           ground = vec3(0.030, 0.030, 0.034), sun_size = 1.5, sun_intensity = 0.12,
                           sun_halo = 0.15 }) -- same as surface.lua's FAC: daylight in the skylights
    if FACILITY_LAMPS and #FACILITY_LAMPS > 0 then -- the ceiling lamps light the rooms (ADR-038)
        for i, l in ipairs(FACILITY_LAMPS) do
            forge.render.light("lamp_" .. i, l.p, roomLight(l.p.z) * (LAMP_POWER * l.k), 12.0)
        end
    else
        forge.render.light("room_tut", vec3(0, 3.0, 0), roomLight(0) * 0.55, 9.0)
        for i, r in ipairs(lightRooms) do
            forge.render.light("room_" .. i, vec3(r.x, 3.0, r.z0 - r.len * 0.5),
                               roomLight(r.z0 - 1.0) * 0.55, 9.0)
        end
    end
    local red = vec3(2.5, 0.25, 0.15)
    for _, lz in ipairs(lasers2) do
        forge.render.light("emit_" .. lz.id, lz.origin, red, 3.5)
    end
    forge.render.light("emit_17", vec3(3.3, 0.35, -258.0), red, 3.5)
    -- R17: a warm glow inside the battery alcove so the pane draws the eye
    forge.render.light("alcove_17", vec3(-8.8, 1.6, -253.1), vec3(2.6, 1.8, 0.3), 4.0)
    forge.hud.set_stat("CORES", cores.n .. "/" .. #CORE_POS)
    forge.hud.set_stat("TIME", fmtTime(run.t))
    refreshBest()
    if Missions then Missions.onStart() end -- ADR-031: mission layer
    if SURFACE then SURFACE.onStart() end   -- builds once; re-applies the location mood
    if SPILLWAY then SPILLWAY.onStart() end -- ADR-034: the third location
    forge.log("F: send the drone where you look  Q: call it back")
    if PACK then PACK.build() CAPSULE.build() end -- (when all ground is there)
end

-- Continue (week 10): the host calls this with the persisted checkpoint when
-- the player picks Continue on the title. A fresh-state run that starts deep:
-- every room is self-contained (its crates spawn in-room), so no latch replay
-- is needed — warp, sync the ladders, done. Checkpoints past the facility's
-- belong to the Surface (ADR-031): it restores its own mission state.
function resumeAt(cp)
    curCp = math.max(1, math.min(cp, #checkpoints))
    if curCp > furthest then
        furthest = curCp
    end
    forge.player.teleport(checkpoints[curCp].pos)
    forge.audio.play("assets/sounds/chime.wav", 0.6)
    run.eligible = false -- a warped run never sets a best time
    if WOOD and curCp == WOOD.CP then
        WOOD.resume()
    elseif curCp > FACILITY_CPS and SURFACE then
        SURFACE.resume(curCp)
    end
    if Missions then Missions.refresh() end
    if STORY then STORY.resumed(checkpoints[curCp].pos) end
    forge.log("continue: resumed at checkpoint " .. curCp)
end

-- Return the CURRENT room's props (spawn z between this checkpoint and the
-- next) to their spawn points, released from the glove and from SPARK.
local function resetRoomProps()
    if curCp > FACILITY_CPS and SURFACE then return SURFACE.resetArea(curCp) end
    local zTop = checkpoints[curCp].z
    local zBot = checkpoints[curCp + 1] and checkpoints[curCp + 1].z or -1e9
    local n = 0
    for _, c in ipairs(roomCrates) do
        if c.pos.z <= zTop and c.pos.z > zBot then
            sendHome(c)
            n = n + 1
        end
    end
    hint17.t, hint17.chirp, hint17.active = 0, 0, false
    forge.log("room reset: " .. n .. " props returned")
    return n
end

local function updateRespawn(dt, p)
    -- Advance the checkpoint as the player crosses each room's near wall.
    -- (facility only: the Surface, far east at x ~ 400, sets its own)
    local cpBefore = curCp
    while curCp < #checkpoints and not LAND.at(p) and p.x < 200 and p.z <= checkpoints[curCp + 1].z do
        curCp = curCp + 1
        forge.audio.play("assets/sounds/chime.wav", 0.6) -- week 9: reward tone
        forge.log("checkpoint reached (" .. curCp .. ")")
        if curCp > furthest then -- week 10: report new bests; host persists
            furthest = curCp
            forge.game.save_checkpoint(furthest)
        end
    end
    if curCp ~= cpBefore then autosave() end -- ADR-035: once per crossing
    -- Down in the shafts: whoever strikes a catwalk is broken, whoever misses them all comes apart in the dark.
    if p.x < 200 and p.y < -4.0 and forge.player.grounded() then
        respawnPlayer("hit")
    elseif p.y < voidY and not LAND.now then
        respawnPlayer("void")
    end
    -- R: respawn AND reset the current room's props.
    if forge.input.pressed("r") and not LAND.now then
        respawnPlayer("reset")
        resetRoomProps()
    end
    -- Crates that fell out come home (closes the corridor-void loss bug).
    for _, c in ipairs(roomCrates) do
        local tr = crateTrack[c.name] -- last frame's tracked height (ADR-036)
        local y = tr and tr.py or forge.scene.getPosition(c.name).y
        c.lost = y < -4.0 and c.pos.x < 200 and (c.lost or 0.0) + dt or 0.0 -- (it may lie on a catwalk)
        if y < voidY or c.lost > 1.0 then
            c.lost = 0.0
            forge.scene.setPosition(c.name, c.pos)
            if tr then tr.warp = true end
        end
    end
end

-- Full restart (week 6): the host calls this from the menu's Restart. A soft
-- reset — no scene rebuild — that returns every mutable thing to its start:
-- player, crates, puzzle latches, drone, and re-spawns any shattered glass.
function resetGame()
    VAULT.testing = false
    if STORY then STORY.cut() end
    if VOICE then VOICE.reset() TEACH.reset() end
    if PACK then PACK.reset() BOOK.reset() CAPSULE.reset() end
    if QUESTS then QUESTS.reset() end
    droneBack()
    droneMark(nil)
    forge.player.teleport(startPos)
    curCp = 1
    won = false
    for _, c in ipairs(roomCrates) do
        sendHome(c)
    end
    state.plates = {}
    state.lasers = {}
    state.bells = {}
    state.sockets = {}
    state.circuit = false
    hint17.t, hint17.chirp, hint17.active, hint17.chirps = 0, 0, false, 0
    -- rooms 15-17: lift home, belt south, coils re-phased, reactor dark
    lift.z, lift.dwell, lift.north, lift.moving = lift.zS, 0, true, false
    forge.scene.setPosition("Lift 16", vec3(X, -0.15, lift.zS))
    for _, b in ipairs(belts) do b.cur, b.off, b.sgn = b.speed, 0, nil end
    for i, ts in ipairs(tesla) do
        ts.t, ts.flash = (i - 1) * 0.8, 0
        forge.render.clear_light("tesla" .. i)
    end
    pit.cool = 0
    forge.scene.setTexture("Receiver 17", "laser")
    forge.scene.setScale("Beam 17b", vec3(0.001, 0.001, 0.001))
    -- data cores come back; the run clock restarts and is best-time eligible
    cores.got, cores.n = {}, 0
    forge.hud.set_stat("CORES", "0/" .. #CORE_POS)
    run.t, run.shown, run.eligible = 0, -1, true
    forge.hud.set_stat("TIME", "0:00")
    for _, d in pairs(doors2) do d.want = false end
    for _, pl in ipairs(plates2) do pl.timer = nil end -- timed plates disarm
    drone.parkedAt = nil
    drone.station = nil
    drone.carrying = nil
    drone.deposit = nil
    drone.sagT = 0
    drone.failT = 0
    drone.celebrateT = 0
    drone.trust = false -- the arc restarts with the run
    plate.pressed = false
    curHint = nil -- re-push the hint on the first frame back
    -- Colour language resets EXPLICITLY: clearing the latches above skips the
    -- state-change handlers, so green things would stay green without this.
    for name in pairs(doors2) do
        forge.scene.setTexture(name, doors2[name].offTex or "metal_red")
    end
    for _, pl in ipairs(plates2) do
        forge.scene.setTexture("Plate " .. pl.id, pl.offTex or "metal_orange")
    end
    for _, b in ipairs(bells2) do
        b.relatchT = nil
        forge.scene.setTexture(b.name, "metal_orange")
        forge.scene.setRotation(b.name, b.baseRot or vec3(0, 0, 0))
    end
    for _, s in ipairs(sockets2) do forge.scene.setTexture(s.name, s.offTex or "metal_orange") end
    forge.hud.set_reticle("default", 0)
    for _, lz in ipairs(lasers2) do
        forge.scene.setTexture("Receiver " .. lz.id:gsub("^l", ""), "laser")
    end
    forge.scene.setTexture("Exit Door", "metal_red")
    forge.scene.setTexture("Plate T", "metal_orange")
    -- Re-spawn shattered panes (each pane knows its own scale — Glass 10
    -- faces sideways, so the old shared z-thin scale no longer fits all).
    for _, gl in ipairs(glasses2) do
        if gl.broken then
            forge.scene.spawn(gl.name, gl.center, gl.scale, gl.halfE, "glass", false)
            gl.broken = false
        end
    end
    if glass.broken then
        forge.scene.spawn(glass.name, glass.center, vec3(2.2, 2.1, 0.12),
                          vec3(1.1, 1.05, 0.06), "glass", false)
        glass.broken = false
    end
    -- ADR-031: the location layer (lifts, Surface props, mood) and the
    -- mission layer reset with the run.
    if SURFACE then SURFACE.reset() end
    if SPILLWAY then SPILLWAY.reset() end
    LAND.reset()
    if Missions then Missions.reset() end
    forge.log("*** game reset ***")
end

PROMPT = nil -- { text, left }: a word under the crosshair, over whatever E would do
local promptShown = nil
local function updatePrompt(dt)
    if PROMPT then
        if PROMPT.text ~= promptShown then promptShown = PROMPT.text forge.hud.set_prompt(PROMPT.text) end
        PROMPT.left = PROMPT.left - dt
        if PROMPT.left <= 0 then PROMPT = nil end
    elseif promptShown then
        promptShown = nil
        forge.hud.set_prompt(Interact and Interact.shown or "")
    end
end

function onUpdate(dt)
    local pp = forge.player.position()
    VOICE.clock = (VOICE.clock or 0.0) + dt
    VOICE.update(dt)
    CINEMA.update(dt)
    STORY.update(dt, pp)

    -- ---- Checkpoints + void recovery (respawn player and lost crates) ----
    updateRespawn(dt, pp)
    if PACK then
        pp = forge.player.position()
        PACK.update(dt, pp)
        if BOOK then BOOK.update(dt, pp) end
        CAPSULE.update(dt, pp)
    end
    LAND.update(dt, pp)
    if PACK then HOOK.dress() HOOK.update(dt, forge.player.position()) end
    if LAND.now then
        COMBAT.update(dt, forge.player.position())
        FOES.update(dt, forge.player.position())
    end

    -- ---- Per-room lighting: ease the key light toward this room's mood so
    -- crossing a doorway fades colour over ~0.4 s instead of snapping. A
    -- location module that owns the mood (the Surface) takes over instead.
    local outdoors = LAND.owns() or SURFACE ~= nil and SURFACE.ownsMood()
    if not outdoors and not (TITLE and TITLE.running) then
        local tgt = roomLight(pp.z)
        local k = math.min(dt * 2.5, 1.0)
        curLight = vec3(curLight.x + (tgt.x - curLight.x) * k,
                        curLight.y + (tgt.y - curLight.y) * k,
                        curLight.z + (tgt.z - curLight.z) * k)
        forge.render.set_light(curLight * SUN_POWER)
        forge.render.set_ambient(curLight * FILL_UP, curLight * FILL_DOWN)
    end

    -- ---- Objective hint: push only on change (crossing a room boundary).
    -- R11's one text nudge fires only after three too-soft hits (the sound
    -- teaches first; text is the fallback, per the soft-hints law). ----
    if outdoors then
        curHint = nil -- the location sets its own; re-push on the way back
    else
        -- KEEPER speaks the hints; the written one appears with the last, plain one.
        local room = roomOf(pp.z)
        if not CINEMA.active then VOICE.guide({ dt = dt, at = "r" .. room, solved = roomSolved(room), mark = progressMark(), place = pp }) end
        local h = ""
        if room == 18 or VOICE.hintShown == "r" .. room then h = roomHint(pp.z):gsub("^R%d+: ", "") end
        if bellThunks >= 3 and pp.z <= -139.4 and pp.z > -157.4 then
            VOICE.say("r11.h2", { once = true })
            h = "the glove can push HARDER - HOLD the throw, listen for the click"
        end
        if h ~= curHint then
            curHint = h
            forge.hud.set_hint(h)
        end
    end

    updatePrompt(dt)
    -- ---- Controls, each shown when it is first needed ----
    do
        local near = false
        for _, c in ipairs(roomCrates) do
            local at = forge.scene.getPosition(c.name)
            local dx, dy, dz = at.x - pp.x, at.y - pp.y, at.z - pp.z
            if dx * dx + dy * dy + dz * dz < 10.0 then near = true break end
        end
        local v = forge.player.velocity()
        TEACH.update(dt, { place = pp, room = outdoors and 30 or roomOf(pp.z), busy = CINEMA.active or won,
                           holding = forge.player.holding() ~= nil, crateNear = near, vy = v.y,
                           speed = math.sqrt(v.x * v.x + v.z * v.z), parked = drone.parkedAt ~= nil,
                           stationed = drone.station ~= nil, stuck = outdoors and 0 or VOICE.guideState().step })
    end

    -- ---- Tutorial (bespoke) ----
    local pressedNow = #forge.physics.overlap(plate.center, plate.half) > 0
                       or playerNear(plate.center, plate.half, pp)
    if pressedNow ~= plate.pressed then
        plate.pressed = pressedNow
        forge.audio.play(pressedNow and "assets/sounds/land.wav" or "assets/sounds/grab.wav")
        -- Answer back (week 9): light + sound + particles, synced.
        forge.scene.setTexture("Plate T", pressedNow and "metal_green" or "metal_orange")
        forge.scene.setTexture("Exit Door", pressedNow and "metal_green" or "metal_red")
        forge.fx.burst(vec3(plate.center.x, 0.5, plate.center.z), 8)
        forge.fx.burst(vec3(door.closed.x, 0.4, door.closed.z + 0.4), 10) -- door steam
        forge.log(pressedNow and "plate: PRESSED - door opening"
                              or "plate: released - door closing")
    end
    local target = plate.pressed and door.open or door.closed
    forge.scene.setPosition(door.name,
                            moveTowards(forge.scene.getPosition(door.name), target,
                                        door.speed * dt))

    -- ADR-037: track FIRST, then resolve glass, then bells: a crate that breaks
    -- a pane this update must not be blocked by that pane in its own bell sweep.
    updateCrateTracking(dt)
    if not glass.broken then
        -- ADR-036: a tracked crate whose sweep struck the pane counts even
        -- when the physics already stopped it (a slow frame runs several ticks)
        local speed, struck = crateStrike(glass.center, glass.half, glass.breakSpeed)
        if not speed then
            for _, body in ipairs(forge.physics.overlap(glass.center, glass.half)) do
                local v = forge.physics.velocity(body)
                local sp = math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z)
                if sp > glass.breakSpeed then
                    speed = sp
                    break
                end
            end
        end
        if speed then
            glass.broken = true
            forge.scene.destroy(glass.name)
            carryThrough(struck)
            forge.fx.burst(glass.center, 40)
            forge.audio.play("assets/sounds/shatter.wav")
            forge.log("glass: SHATTERED (impact " .. string.format("%.1f", speed) .. " m/s)")
        end
    end

    -- ---- Week 12 systems: tracking feeds bells + the catch; the charge
    -- curve feeds the host's release-edge throw. Order matters: track first.
    updateCharge(dt)
    updateBells(dt)
    updateSockets(dt, pp)

    -- ---- Drone + plate visuals ----
    updateDrone(dt)
    updatePlateVisuals(dt)
    -- SPARK's eye is a small cool light that travels with it
    forge.render.light("spark", forge.scene.getPosition("Drone Eye"), vec3(0.3, 0.8, 2.2), 4.0)

    -- ---- Rooms 1-8 generic systems ----
    -- ADR-036: plates, beams, doors and panes in another location (> 150 m
    -- off in x) idle: their state holds until the player is back.
    for _, pl in ipairs(plates2) do
        if math.abs(pl.center.x - pp.x) > ELSEWHERE_X then goto nextPlate end
        local raw = #forge.physics.overlap(pl.center, pl.half) > 0
                    or (pl.parkId ~= nil and droneAt(pl.parkId))
                    or (not pl.noPlayer and playerNear(pl.center, pl.half, pp))
                    or droneStationedOn(pl) -- week 12: F-stationed SPARK is weight
        if pl.latch and state.plates[pl.id] == true then
            raw = true -- latched plates hold their signal (R12's bridge)
        end
        local now = raw
        -- Timed plates (week 7): the signal HOLDS for holdTime seconds after
        -- the weight leaves — press with your body, then sprint the door.
        if pl.holdTime then
            if raw then
                pl.timer = pl.holdTime
            elseif pl.timer and pl.timer > 0 then
                pl.timer = pl.timer - dt
                now = pl.timer > 0
            else
                now = false
            end
        end
        if now ~= (state.plates[pl.id] == true) then
            state.plates[pl.id] = now
            forge.audio.play(now and "assets/sounds/land.wav" or "assets/sounds/grab.wav")
            forge.scene.setTexture("Plate " .. pl.id,
                                   now and "metal_green" or (pl.offTex or "metal_orange"))
            forge.fx.burst(vec3(pl.center.x, pl.center.y + 0.15, pl.center.z), 8)
            forge.log("plate " .. pl.id .. (now and ": on" or ": off"))
        end
        ::nextPlate::
    end
    for _, lz in ipairs(lasers2) do
        if math.abs(lz.origin.x - pp.x) > ELSEWHERE_X then goto nextLaser end
        local range = lz.maxDist or 9.2
        local _, hd = forge.physics.raycast(lz.origin, vec3(1, 0, 0), range)
        local d2 = hd or range
        local cut = d2 < (lz.receiverX - lz.origin.x) - 0.3
                    or (lz.parkId ~= nil and droneAt(lz.parkId))
        forge.scene.setPosition(lz.beam, vec3(lz.origin.x + d2 * 0.5, lz.origin.y, lz.origin.z))
        forge.scene.setScale(lz.beam, vec3(d2, 0.05, 0.05))
        if cut ~= (state.lasers[lz.id] == true) then
            state.lasers[lz.id] = cut
            forge.audio.play(cut and "assets/sounds/grab.wav" or "assets/sounds/jump.wav")
            -- receiver names: l2 -> "Receiver 2", r1 -> "Receiver r1"
            local rname = "Receiver " .. lz.id:gsub("^l", "")
            forge.scene.setTexture(rname, cut and "metal_green" or "laser")
            forge.fx.burst(forge.scene.getPosition(rname), 8)
            forge.log("laser " .. lz.id .. (cut and ": blocked" or ": restored"))
        end
        ::nextLaser::
    end
    for name, d in pairs(doors2) do
        local wantNow = d.cond()
        if wantNow ~= d.want then
            d.want = wantNow
            forge.audio.play("assets/sounds/land.wav", 0.5) -- door motor thunk
            forge.scene.setTexture(name, wantNow and "metal_green" or (d.offTex or "metal_red"))
            forge.fx.burst(vec3(d.closed.x, d.closed.y - 0.85, d.closed.z + 0.4), 10)
            forge.log(name .. (wantNow and ": opening" or ": closing"))
            -- The reunion (week 12): the final door opening means the duet is
            -- solved — SPARK flies its ascending orbit while you walk out.
            if name == "Door 14" and wantNow then
                drone.celebrateT = 6.0
            end
        end
        local dTo = d.want and d.open or d.closed
        local dAt = math.abs(dTo.x - pp.x) <= ELSEWHERE_X and forge.scene.getPosition(name) or dTo
        if math.abs(dAt.x - dTo.x) + math.abs(dAt.y - dTo.y) + math.abs(dAt.z - dTo.z) > 1e-4 then
            -- (ADR-036: a door at rest is not re-written every frame)
            forge.scene.setPosition(name, moveTowards(dAt, dTo, d.speed * dt))
        end
    end
    for _, gl in ipairs(glasses2) do
        if not gl.broken and math.abs(gl.center.x - pp.x) <= ELSEWHERE_X then
            local hit, struck = crateStrike(gl.center, gl.half, 4.5) -- swept first (ADR-036)
            if not hit then
                for _, body in ipairs(forge.physics.overlap(gl.center, gl.half)) do
                    local v2 = forge.physics.velocity(body)
                    if math.sqrt(v2.x * v2.x + v2.y * v2.y + v2.z * v2.z) > 4.5 then
                        hit = true
                        break
                    end
                end
            end
            if hit then
                gl.broken = true
                forge.scene.destroy(gl.name)
                carryThrough(struck)
                forge.fx.burst(gl.center, 40)
                forge.audio.play("assets/sounds/shatter.wav")
                forge.log(gl.name .. " SHATTERED")
            end
        end
    end

    -- ---- Rooms 15-17 + run systems (after the plates: they read plate state;
    -- the circuit they set reaches Door 17 on the next frame) ----
    updateBelts(dt, pp)
    updateLift(dt, pp)
    updatePit(dt, pp)
    updateReactor(dt)
    updateCores(dt, pp)
    updateRunTimer(dt)

    -- ---- ADR-031: location layer (the lift ride, the Surface), missions,
    -- and the interact verb. The run's finish line (winRun) now lives on the
    -- Surface: the mission that ends the game calls it.
    if not LAND.now then -- (a land beyond them has its own rules)
        if SURFACE then SURFACE.update(dt, pp) end
        if SPILLWAY then SPILLWAY.update(dt, pp) end
    end
    if QUESTS then QUESTS.update(dt, pp) end
    if Missions then Missions.update(dt) end
    local usedE = false
    if Interact then
        Interact.update(dt, pp)
        if forge.input.pressed("e") then usedE = Interact.press() end
    end

    if DBG and DBG.tick then -- dev scripting hook: a failing tick never kills onUpdate
        local ok, err = pcall(DBG.tick, dt)
        if not ok then
            forge.log("DBG.tick error: " .. tostring(err))
            DBG.tick = nil
        end
    end

    -- E with nothing to use, dev builds only: rain extra throwable crates.
    if not usedE and forge.input.pressed("e") and forge.game.dev() then
        local p = forge.player.position()
        for i = 1, 3 do
            local at2 = vec3(p.x + (i - 2) * 0.9, p.y + 2.5, p.z - 2.0)
            forge.physics.spawnBox(vec3(0.25, 0.25, 0.25), at2, true, 0.4)
            forge.fx.burst(at2, 8)
        end
        forge.audio.play("assets/sounds/kick.wav")
        spawnCount = spawnCount + 3
        forge.log("crate drop! total spawned: " .. spawnCount)
    end
end

-- Dev scripting surface (FORGE_DEV console): one global, inert in play. Set
-- DBG.tick = function(dt) ... end from build/_cmd.lua to drive timed checks.
local prevTick = DBG and DBG.tick
DBG = {
    state = state, plates = plates2, doors = doors2, crates = roomCrates, sockets = sockets2,
    glasses = glasses2, checkpoints = checkpoints, drone = drone, lift = lift, belts = belts,
    hint17 = hint17, cores = cores, run = run, pit = pit, tesla = tesla, crateTrack = crateTrack,
    sendHome = sendHome, resetRoom = resetRoomProps, respawn = respawnPlayer, reset = resetGame,
    cp = function() return curCp end, isWon = function() return won end,
    resume = function(cp) resumeAt(cp) end,
    swept = sweptHitsBox, -- ADR-037 tests: the hit sweep on a hand-made track
    tick = prevTick,
}
