-- tools/dev/test_play.lua - a robot that plays the whole Vault the way a player does (ADR-049): it walks, looks,
-- clicks and presses keys, nothing is put anywhere for it. PLAY_VIEW ("first" | "third") says through which eyes.
-- gate.sh runs it four times (suites play1, play3: the Vault; out1, out3 with PLAY_SET = "out": valley and dam). One line "T> PASS" per thing achieved, then "T> DONE".
local VIEW = PLAY_VIEW or "third"
local function log(s) forge.log("T> " .. s) end
local dt = 0.016
local function frame() dt = coroutine.yield() return dt end
local function wait(s) while s > 0 do s = s - frame() end end
local function P() return forge.player.position() end
local function pos(n) return forge.scene.getPosition(n) end
local function flat(a, b) return math.sqrt((a.x - b.x) ^ 2 + (a.z - b.z) ^ 2) end
local yaw, pitch = 0.0, 0.0
local F, E, Q = 70, 69, 81
local function key(c, s) forge.dev.key(c, true) wait(s or 0.08) forge.dev.key(c, false) wait(0.06) end
local function click(b, s) forge.dev.mouse(b, true) wait(s or 0.08) forge.dev.mouse(b, false) wait(0.06) end
local failed = 0
local function chk(name, ok, extra) if not ok then failed = failed + 1 end log((ok and "PASS " or "FAIL ") .. VIEW .. " " .. name .. (extra and "  [" .. tostring(extra) .. "]" or "")) return ok end

local function turn(to, k) -- toward a point, as the crosshair sees it (off: a hand is not exact)
    local eye = forge.player.look()
    local d = vec3(to.x - eye.x, to.y - eye.y, to.z - eye.z)
    local wy, wp = math.deg(math.atan(d.x, -d.z)), math.deg(math.atan(d.y, math.sqrt(d.x * d.x + d.z * d.z)))
    k = k or 0.35
    yaw = yaw + ((wy - yaw + 180) % 360 - 180) * k
    pitch = math.max(-80, math.min(80, pitch + (wp - pitch) * k))
    forge.player.set_yaw(yaw, pitch)
end
local function aim(to, s) local t = 0 while t < (s or 0.5) do turn(type(to) == "function" and to() or to) t = t + frame() end end
local walk
function walk(x, z, o) -- o: { near=, run=, limit=, look= }
    o = o or {}
    if P().z < -57.4 and P().z > -75.4 and z > -75.4 and x < 1.4 and (P().z + 64) * (z + 64) < 0 and not o.round then -- the rail in room 11
        local side = P().z > -64 and -62.6 or -65.4
        walk(2.4, side, { round = true }) walk(2.4, -128 - side, { round = true })
    end
    local t, still, last, dodge, side = 0.0, 0.0, P(), nil, nil
    while flat(P(), vec3(x, 0, z)) > (o.near or 0.3) do
        local p = P()
        local d = vec3(x - p.x, 0, z - p.z)
        turn(o.look or vec3(p.x + d.x * 3, p.y + 0.3, p.z + d.z * 3), 0.2)
        local way = d * (1 / math.max(d:length(), 0.01))
        if still > 0.35 then dodge = 0.45 side = -(side or 1) end -- something lies in the way: round it
        if dodge and dodge > 0 then dodge = dodge - dt way = vec3(-way.z, 0, way.x) * side + way * 0.25 end
        forge.player.drive(way, false, o.run == true)
        t = t + frame()
        still = (P() - last):length() < 0.004 and still + dt or 0.0
        last = P()
        if t > (o.limit or 9) then return false end
        if CINEMA.active then return false end
    end
    return true
end
local function grab(name, from) -- goes near it and takes it; sloppy: aims a hand's breadth beside it
    for try = 1, 3 do
        local c = pos(name)
        local a = from or vec3(P().x - c.x, 0, P().z - c.z)
        a = a * (1 / math.max(a:length(), 0.01))
        walk(c.x + a.x * 1.9, c.z + a.z * 1.9, { near = 0.45, look = c })
        aim(function() local q = pos(name) return vec3(q.x + 0.10, q.y + 0.12, q.z) end, 0.45)
        click(0)
        wait(0.25)
        if forge.player.holding() == name then return true end
    end
    return false
end
local function put(name, at) -- holds it over a place and lets go
    local t, calm, best, since = 0.0, 0.0, 99.0, 0.0
    while t < 9.0 do
        local c = pos(name)
        local dx, dz = at.x - c.x, at.z - c.z
        local l = math.sqrt(dx * dx + dz * dz)
        calm = l < 0.24 and calm + dt or 0.0 -- (it swings a little: only when it hangs still)
        if calm > 0.18 then break end
        best, since = math.min(best, l), l < best - 0.02 and 0.0 or since + dt
        if since > 1.0 and l < 0.45 then break end -- (it does not get nearer: something is in the way, and it is near enough)
        local p = P()
        turn(vec3(at.x + (at.x - p.x) * 0.5, math.max(at.y + 0.35, p.y - 0.1), at.z + (at.z - p.z) * 0.5), 0.15)
        forge.player.drive(vec3(dx / l, 0, dz / l) * math.min(1, l < 0.2 and 0.0 or 0.18 + l * 0.5), false, false)
        t = t + frame()
    end
    click(1)
    wait(0.7)
    return flat(pos(name), at) < 0.95
end
local function sure(name, at, fn) -- puts it there until it stays (a hand sees when something has slipped)
    for _ = 1, 3 do
        put(name, at)
        wait(0.8)
        if fn() then return true end
        if not grab(name) then return false end
    end
    return false
end
local function throw(at, hold, lift) -- hold: seconds the button is down
    aim(vec3(at.x, at.y + (lift or 0), at.z), 0.55)
    forge.dev.mouse(0, true)
    local t = 0.0
    while t < (hold or 0.08) do turn(vec3(at.x, at.y + (lift or 0), at.z), 0.3) t = t + frame() end
    forge.dev.mouse(0, false)
    wait(0.1)
end
local function send(at) aim(at, 0.5) key(F) wait(0.15) return VAULT.drone.station ~= nil or VAULT.drone.parkedAt ~= nil end
local function within(s, fn) while s > 0 do if fn() then return true end s = s - frame() end return fn() and true or false end
local function plate(id) return function() return VAULT.state.plates[id] == true end end
local function open(room) return function() return VAULT.roomSolved(room) end end
local function inRoom(room) return function() return VAULT.roomOf(P().z) == room end end
local function through(room, x, z, next, o) -- out by the door
    walk(x, z + 1.6, { limit = 7, run = o and o.run })
    walk(x, z - 1.4, { limit = 5, run = o and o.run })
    walk(x, z - 3.2, { limit = 5, run = o and o.run })
    return chk("room " .. room .. ": out of it", inRoom(next)(), string.format("%.1f %.1f %.1f", P().x, P().y, P().z))
end
local function start(room, cp) -- each room on its own: a failure in one does not hide the next
    if VAULT.cp() ~= cp then DBG.resume(cp) wait(0.4) end
    if forge.player.holding() then forge.player.drop() end
    forge.view.set(VIEW)
    yaw, pitch = 0, 0
    wait(0.5)
end

local ROOMS = {}
ROOMS[0] = function()
    start(0, 1)
    chk("room 0: a crate is taken", grab("Crate A"))
    chk("room 0: it lies on the plate", sure("Crate A", vec3(-3, 0.1, 2), open(0)))
    grab("Crate B")
    walk(0, -3.0, { limit = 6 })
    throw(vec3(0, 1.1, -7.9), 0.08, 0.35)
    chk("room 0: the glass breaks", within(1.5, function() return not forge.scene.exists("Glass") end))
    through(0, 0, -7.4, 2)
end
ROOMS[2] = function()
    start(2, 2)
    chk("room 2: a crate is taken", grab("Crate R2"))
    walk(0, -11.6, { limit = 5 })
    chk("room 2: it stands in the beam", sure("Crate R2", vec3(0, 1.2, -14), open(2)))
    walk(1.8, -14.0, { limit = 4 })
    through(2, 0, -19.4, 4)
end
ROOMS[4] = function()
    start(4, 3)
    grab("Crate R4a")
    chk("room 4: the crate weighs one plate", sure("Crate R4a", vec3(-3, 0.1, -26), plate("p4a")))
    walk(3.0, -26.0, { near = 0.25 })
    chk("room 4: one's own weight on the other", within(1, open(4)))
    through(4, 0, -31.4, 5, { run = true })
end
ROOMS[5] = function()
    start(5, 4)
    walk(-1.0, -36.5)
    send(vec3(3.5, 0.15, -39.0))
    chk("room 5: SPARK holds the plate", within(4, open(5)))
    through(5, 0, -43.4, 8)
end
ROOMS[8] = function()
    start(8, 5)
    grab("Crate R8a")
    chk("room 8: the first crate lies", sure("Crate R8a", vec3(-3, 0.1, -51), plate("p8a")))
    grab("Crate R8b")
    chk("room 8: the second crate lies", sure("Crate R8b", vec3(3, 0.1, -51), plate("p8b")))
    walk(0.6, -47.6, { limit = 7 })
    send(vec3(0.3, 1.1, -49.0))
    chk("room 8: SPARK stands in the beam", within(4, open(8)))
    through(8, 0, -55.4, 11)
end
ROOMS[11] = function()
    start(11, 6)
    grab("Crate R11a")
    walk(-3.0, -61.6)
    throw(vec3(-3, 1.2, -67), 0.08, 0.30)
    chk("room 11: a tap rings the first bell", within(1.5, function() return VAULT.state.bells.bA == true end))
    grab("Crate R11b")
    walk(3.2, -62.5)
    throw(vec3(3.4, 3.0, -72), 1.7, 0.45)
    chk("room 11: a charged throw rings the high one", within(1.8, function() return VAULT.state.bells.bB == true end))
    for _, c in ipairs({ "Crate R11b", "Crate R11a" }) do
        if VAULT.state.bells.bC ~= true and grab(c) then
            walk(-3.0, -68.6, { limit = 7 })
            throw(vec3(-3, 1.15, -74.3), 1.7, 0.1)
            within(1.8, function() return VAULT.state.bells.bC == true end)
        end
    end
    chk("room 11: one shot through the glass rings the third", VAULT.state.bells.bC == true)
    walk(0.8, -70)
    through(11, 0, -75.4, 12)
end
ROOMS[12] = function()
    start(12, 7)
    walk(0, -81.0)
    send(vec3(0, 0.15, -88.9))
    chk("room 12: SPARK holds the far plate", within(6, open(12)))
    wait(2.2)
    walk(0, -89.0, { limit = 8 })
    through(12, 0, -91.4, 13)
end
ROOMS[13] = function()
    start(13, 8)
    walk(-2.6, -96.4)
    send(vec3(-3, 1.3, -105.3))
    within(3, function() return VAULT.drone.station and (pos("Drone") - VAULT.drone.station):length() < 0.4 end)
    for _ = 1, 3 do
        if VAULT.state.sockets.s13 ~= true and grab("Crate R13") then
            walk(-3.0, -96.6)
            aim(function() return pos("Drone") end, 0.4)
            throw(pos("Drone"), 0.75, 0.55)
            within(4, function() return VAULT.state.sockets.s13 == true end) -- (one that misses comes home by itself)
        end
    end
    chk("room 13: SPARK catches the light one", VAULT.state.sockets.s13 == true)
    for _ = 1, 3 do
        if VAULT.state.plates.p13h ~= true and grab("Heavy R13") then
            walk(2.5, -96.7, { limit = 5 })
            throw(vec3(2.5, 1.6, -105.6), 1.8, 2.3)
            wait(2.6) -- (it may roll on)
        end
    end
    chk("room 13: the heavy one flies alone", within(1, open(13)))
    walk(5.0, -96.8) walk(5.0, -99.0) walk(5.0, -101.5) walk(5.0, -103.4, { limit = 5 }) walk(3.6, -105.0, { limit = 5 }) walk(0.6, -107.4)
    through(13, 0, -109.4, 14)
end
ROOMS[14] = function()
    start(14, 9)
    walk(0, -113.4) walk(1.3, -115.6) walk(1.4, -118.4)
    aim(vec3(1.6, 1.1, -121.0), 0.5)
    key(F)
    chk("room 14: SPARK brings the line to life", within(6, function() return BAY.mem().live end))
    walk(-0.9, -119.7)
    aim(vec3(-1.12, 1.0, -120.95), 0.4)
    key(E)
    chk("room 14: the lever is thrown", within(2, open(14)))
    walk(3.4, -119.6) aim(vec3(3.55, 1.0, -120.7), 0.4) key(E)
    chk("room 14: the locker gives its things", PACK.mem().have.wire >= 2)
    walk(3.7, -116.9)
    chk("room 14: what lay about is in one's hands", within(1, function() return PACK.mem().have.scrap >= 3 end), string.format("%d, at %.1f %.1f, find %s", PACK.mem().have.scrap, P().x, P().z, tostring(PACK.byId.b_frame.at)))
    walk(-2.9, -119.6, { limit = 7 })
    walk(-3, -123.4)
    through(14, -3, -123.4, 15)
end
ROOMS[15] = function()
    start(15, 10)
    grab("Crate R15")
    walk(0.0, -129.0)
    put("Crate R15", vec3(1.0, 0.4, -130.8))
    walk(-6.0, -129.4, { near = 0.25 })
    chk("room 15: the belt carries it through", within(14, function() return VAULT.doors["Gate 15"].want == true end))
    walk(-3, -131.6) walk(-3, -135.0)
    grab("Crate R15")
    chk("room 15: it weighs the last plate", sure("Crate R15", vec3(-6.0, 0.1, -138.5), open(15)))
    through(15, -3, -141.4, 16)
end
ROOMS[16] = function()
    start(16, 11)
    walk(-2.0, -146.4) -- (the tube by the door would be in the way)
    send(vec3(0.5, 0.15, -145.5))
    chk("room 16: SPARK holds the lift's plate", within(4, plate("p16s")))
    walk(-3, -147.2) -- (it goes to and fro while he holds the plate: one steps on when it is there)
    within(14, function() return DBG.lift.z < -155 end)
    within(14, function() return DBG.lift.z > -149.3 and not DBG.lift.moving end)
    walk(-3, -149.2, { near = 0.4 })
    chk("room 16: the lift carries one over", within(14, function() return P().z < -156 end), P().z)
    walk(-3, -159.4, { limit = 6 })
    send(vec3(-6.5, 0.15, -159.9))
    chk("room 16: SPARK holds the door's plate", within(6, open(16)))
    through(16, -3, -161.4, 17)
end
ROOMS[17] = function()
    start(17, 12)
    grab("Prism 17")
    chk("room 17: the prism turns the beam", sure("Prism 17", vec3(-6.0, 0.3, -170.0), function() return within(3, function() return VAULT.state.circuit == true end) end))
    grab("Crate R17")
    walk(-3.6, -166.4)
    throw(vec3(-7.8, 1.0, -165.1), 0.5, 0.1)
    chk("room 17: the glass breaks", within(1.5, function() return not forge.scene.exists("Glass 17") end))
    walk(-5.4, -166.6, { limit = 6 }) -- (round the tube by the door)
    grab("Battery 17", vec3(1, 0, -0.35))
    wait(0.4)
    walk(-5.6, -165.6, { limit = 5, look = vec3(-9.5, 1.5, -165.0) }) -- (backwards, or it catches in the frame)
    walk(-4.6, -167.2, { limit = 5 })
    walk(0.6, -168.0, { limit = 8 })
    send(vec3(1.0, 0.1, -174.5))
    within(4, function() return VAULT.drone.station and (pos("Drone") - VAULT.drone.station):length() < 0.4 end)
    throw(pos("Drone"), 0.5, 0.35)
    chk("room 17: SPARK carries the battery up", within(8, function() return VAULT.state.sockets.s17 == true end))
    chk("room 17: the last door opens", within(2, open(17)))
end

-- ---- out in the open: the same hands at the valley's and the dam's tasks. One is set down before each (the ways
-- between them are long, and test_ground.lua walks them); from there on nothing is put anywhere.
local OUT = {}
local function from(cp, x, y, z, y0)
    if VAULT.cp() ~= cp then DBG.resume(cp) wait(0.6) end
    if forge.player.holding() then forge.player.drop() end
    forge.player.teleport(vec3(x, y, z))
    forge.view.set(VIEW)
    yaw, pitch = y0 or 0, 0
    forge.player.set_yaw(yaw, 0)
    wait(0.8)
end
OUT[1] = function() -- the valley
    local C = SURFACE.CP
    from(C.arrival, 394.5, 1.0, 15.4)
    aim(vec3(394.5, 1.3, 13.0), 0.5) key(E)
    chk("valley: one talks to Wren", within(1, function() return SURFACE.mem().talk ~= nil end))
    from(C.ravine, 386.0, 7.0, -28.0, -90)
    send(vec3(359.8, 4.75, -30.2))
    chk("valley: SPARK lets the bridge out", within(13, function() return pos("Srf Bridge").x > 371.9 end))
    from(C.ravine, 360.6, 1.0, -34.6)
    chk("valley: the first cell is in one's hand", grab("Cell A"))
    from(C.ledge, 431.0, 5.4, -26.0)
    for _ = 1, 3 do
        if VAULT.state.bells.bS ~= true and grab("Crate S2") then
            walk(431.0, -27.4, { limit = 4 })
            throw(vec3(431.0, 5.9, -43.2), 1.8, 1.6)
            within(2, function() return VAULT.state.bells.bS == true end)
            if VAULT.state.bells.bS ~= true then wait(4) end
        end
    end
    chk("valley: the cliff bell rings", VAULT.state.bells.bS == true)
    wait(1.2)
    from(C.ledge, 437.0, 5.4, -23.6, 90)
    chk("valley: the second cell is in one's hand", grab("Cell B", vec3(-1, 0, 0)))
    from(C.belt, 419.6, 3.6, 17.4, 90)
    send(vec3(425.4, 0.2, 16.4))
    within(4, function() return VAULT.drone.station and (pos("Drone") - VAULT.drone.station):length() < 0.5 end)
    walk(417.0, 18.0, { near = 0.25 })
    chk("valley: SPARK catches the third from the belt", within(16, function() return VAULT.state.sockets.s_cr == true end))
    chk("valley: and hands it over", grab("Cell C", vec3(-1, 0, 0)))
    from(C.relay, 404.2, 1.0, 14.6)
    forge.scene.setPosition("Cell C", vec3(403.0, 0.5, 14.0)) -- (carried here)
    wait(0.5)
    grab("Cell C")
    walk(404.2, 13.4, { limit = 4 })
    put("Cell C", vec3(404.2, 1.3, 11.2))
    chk("valley: it sits in the bench", within(2, function() return VAULT.state.sockets.s_j1 or VAULT.state.sockets.s_j2 or VAULT.state.sockets.s_j3 end))
    from(C.relay, 391.3, 1.0, 14.4)
    if TRADE.built then
        walk(TRADE.AT.x + 1.6, TRADE.AT.z + 0.6, { limit = 4 })
        aim(TRADE.AT + vec3(0, 0.9, 0), 0.4)
        chk("valley: Wren's bench can be used", Interact.cur ~= nil and Interact.cur.id == "valley_bench", Interact.cur and Interact.cur.id)
    end
end
OUT[2] = function() -- the dam
    local C = SPILLWAY.CP
    from(C.c, 800.0, 1.9, 0.6)
    for i, x in ipairs({ -1.6, 1.6, -1.6 }) do
        for _ = 1, 2 do if VAULT.state.bells["bD" .. i] ~= true and grab("Spl Crate C" .. i) then
            walk(800.0 + x * 0.4, -3.2, { limit = 4 })
            local b = VAULT.bells
            for _, q in ipairs(b) do
                if q.id == "bD" .. i then throw(q.center, 0.75, 0.55 + 0.25 * i) end
            end
            within(2.5, function() return VAULT.state.bells["bD" .. i] == true end)
        end end
    end
    chk("dam: thrown crates bring all docks down", VAULT.state.bells.bD1 and VAULT.state.bells.bD2 and VAULT.state.bells.bD3, tostring(VAULT.state.bells.bD1) .. " " .. tostring(VAULT.state.bells.bD2) .. " " .. tostring(VAULT.state.bells.bD3))
    from(C.w, 768.0, 1.9, -0.6)
    local on = 0
    for _ = 1, 3 do -- (one may kick another off the plate on the way out: a hand puts it back)
        for i = 1, 3 do
            local c = "Spl Crate W" .. i
            local at = pos(c)
            if SPILLWAY.mem().sl.latched ~= true and (math.abs(at.x - 771.0) > 1.3 or math.abs(at.z + 2.0) > 1.3 or at.y > 2.4) and grab(c) then
                put(c, vec3(771.0 + (i - 2) * 0.62, 1.1, -2.0))
                walk(771.0 + (i - 2) * 0.62, 1.2, { limit = 3 })
            end
        end
        on = SPILLWAY.mem().sl.load
        if within(1.5, function() return SPILLWAY.mem().sl.latched == true end) then break end
    end
    chk("dam: three crates open the sluice", within(3, function() return SPILLWAY.mem().sl.latched == true end), on)
    from(C.crest, 784.6, 9.9, -30.4)
    chk("dam: the cell from the hoist is in one's hand", grab("Spl Hoist Cell"))
    walk(777.0, -30.6, { limit = 6 }) walk(769.0, -30.6, { limit = 9 }) -- (past the broken trolley)
    put("Spl Hoist Cell", CAPSULE.SEAT)
    chk("dam: it holds the lock's line live", within(2, function() return VAULT.state.sockets.s_lock == true end))
    walk(769.6, -30.2, { limit = 4 })
    for _ = 1, 2 do
        aim(vec3(CAPSULE.LOCK.x + 0.1, CAPSULE.LOCK.y + 0.75, CAPSULE.LOCK.z), 0.6)
        key(F)
        within(8, function() return VAULT.drone.station == nil and not CAPSULE_MEM.hurt end)
        wait(0.6)
    end
    chk("dam: SPARK breaks the lock, sent in twice", within(3, function() return CAPSULE.free("dam_crest") end))
    from(C.crest, 816.4, 9.9, -31.0)
    aim(CAPSULE.CASE + vec3(0, 0.5, 0), 0.4) key(E) wait(2.4)
    chk("dam: the case gives plan and coil", PACK.mem().plans.strider == true)
    PACK.mem().have = { scrap = 6, wire = 4, glass = 1 }
    BOOK.opened("dam_crest") BOOK.act("use", "strider")
    wait(1) within(12, function() return not CINEMA.active end)
    from(C.crest, 812.0, 9.9, -31.0, 90)
    local t, burst = 0.0, false
    while t < 4.5 and P().x < 834 and not CINEMA.active do
        turn(vec3(840, 10.2, -31.0), 0.3)
        local jump = P().x > CAPSULE.GAP.a - 1.0
        if P().x > CAPSULE.GAP.a + 2.4 and not burst then burst = true forge.dev.key(67, true) end
        forge.player.drive(vec3(1, 0, 0), jump, true)
        t = t + frame()
    end
    forge.dev.key(67, false)
    chk("dam: jump and burst carry one over the gap", P().x > CAPSULE.GAP.b and P().y > 9.2, string.format("%.1f %.1f", P().x, P().y))
end

local function run()
    wait(1.0)
    VOICE.say = function() return false end -- (nobody waits for words here)
    SPARK_MEM.met = true
    for _, r in ipairs({ 0, 2, 4, 5, 8, 11, 12, 13, 14, 15, 16, 17 }) do
        if not PLAY_ONLY and PLAY_SET ~= "out" or PLAY_ONLY and PLAY_ONLY[r] then
            log("NOTE room " .. r)
            local ok, err = pcall(ROOMS[r])
            if not ok then chk("room " .. r .. " without an error", false, err) end
        end
    end
    for i = 1, 2 do
        if not PLAY_ONLY and PLAY_SET == "out" or PLAY_ONLY and PLAY_ONLY["out" .. i] then
            log("NOTE out " .. i)
            local ok, err = pcall(OUT[i])
            if not ok then chk("out " .. i .. " without an error", false, err) end
        end
    end
    log("DONE")
end
local co = coroutine.create(run)
DBG.tick = function(d)
    if coroutine.status(co) == "dead" then DBG.tick = nil return end
    local ok, err = coroutine.resume(co, d)
    if not ok then log("TEST ERROR " .. tostring(err)) log("DONE") DBG.tick = nil end
end
