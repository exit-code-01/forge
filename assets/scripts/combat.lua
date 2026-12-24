-- combat.lua - UNIT-7 in a fight (ADR-046): strikes, the pulse, guard and catch, stepping aside, being hit.
--
-- Numbers and decisions live here, movement in C++ (sandbox/src/Body.cpp): forge.body.play moves the body,
-- this says which clip, toward whom, and when a blow counts. All times in seconds, lengths in metres.
-- A land asks for it with COMBAT.enter() and gives it back with COMBAT.leave().
COMBAT = { on = false }
local C = COMBAT
local none = vec3(0, 0, 0)

C.TUNE = {
    strike = { { dmg = 14, push = 1.6 }, { dmg = 16, push = 1.8 }, { dmg = 24, push = 6.0, stagger = 0.7, heavy = true } },
    run = { dmg = 20, push = 4.5, stagger = 0.4 },
    pulse = { dmg = 20, reach = 3.0, push = 7.5, stagger = 0.8, full = 0.65 },
    find = 3.4,            -- how far a blow looks for somebody
    slide = 1.3,           -- how far the wind-up carries one to them
    buffer = 0.18,         -- a press this early still counts
    dodge = { safe = 0.28, wait = 0.75, way = 1.0, strider = 1.8 },
    guard = { catch = 0.24, stake = 0.32, rearm = 0.35, share = 0.25, walk = 0.45 },
    hull = 100, mend = 14, calm = 6.0,
    repair = { hull = 35, secs = 0.9 },
    lock = { near = 18.0, far = 24.0 },
}
local T = C.TUNE

COMBAT_MEM = COMBAT_MEM or { hull = 100 }
function C.mem() return COMBAT_MEM end

local act = nil            -- what the body does: { kind=, t=, clip=, info=, hit = {} }
local wants = {}           -- presses waiting: strike, dodge = seconds left
local chain, chainT = 0, 0.0
local guard, guardT, rearm = false, 0.0, 0.0
local safe, dodgeWait = 0.0, 0.0
local quiet = 99.0         -- since the last blow given or taken
local lastHand = nil
local arc = 0.0            -- how visible the hull is
local mendT = nil          -- repairing since
C.locked = nil
C.count = {}               -- what one has done so far (the lessons ask)
local function did(k) C.count[k] = (C.count[k] or 0) + 1 end
C.fake = {}                -- tests press keys here: { lmb = true, ... }

local function flat(v) return vec3(v.x, 0, v.z) end
local function unit(v) local l = v:length() return l > 1e-4 and v * (1 / l) or vec3(0, 0, -1), l end
local function yawOf(d) return math.deg(math.atan(d.x, -d.z)) end
local function dot(a, b) return a.x * b.x + a.y * b.y + a.z * b.z end
local function clip(n) return BODY_CLIPS and BODY_CLIPS[n] or nil end
local function down(k) if C.fake[k] ~= nil then return C.fake[k] end return forge.input.down(k) end
local before = {}
local function pressed(k)
    if C.fake[k] ~= nil then local was = before[k] before[k] = C.fake[k] return C.fake[k] and not was end
    return forge.input.pressed(k)
end
local function sound(f, v, p) forge.audio.play("assets/sounds/" .. f .. ".wav", v or 1.0, p or 1.0) end

function C.feet() local p = forge.player.position() return vec3(p.x, p.y - 0.9, p.z) end
function C.owns() return C.on end
function C.busy() return act ~= nil end
function C.state() return act and act.kind or guard and "guard" or "free" end
function C.enter() C.on = true if BODY_CLIPS then forge.body.clips(BODY_CLIPS) end end
function C.leave()
    C.on, act, guard, C.locked = false, nil, false, nil
    forge.body.stop() forge.view.lock(nil) forge.view.mood({}) forge.hud.hull(0, 0) forge.hud.tag(nil)
end
function C.heal(all) COMBAT_MEM.hull = all and T.hull or math.min(T.hull, COMBAT_MEM.hull + T.repair.hull) end

function C.lookFlat() local _, d = forge.player.look() return (unit(flat(d))) end

-- ---- whom one means ----------------------------------------------------------------------------
-- Where the keys push, seen from the camera; nil = nowhere.
local function wish()
    if C.fake.way then return C.fake.way end
    local look = C.lookFlat()
    local right = vec3(-look.z, 0, look.x)
    local d = none
    if down("w") then d = d + look end
    if down("s") then d = d - look end
    if down("d") then d = d + right end
    if down("a") then d = d - right end
    if d:length() < 0.1 then return nil end
    return (unit(d))
end
local lookFlat = function() return C.lookFlat() end

local function choose(way, far)
    if not FOES then return nil end
    if C.locked and FOES.alive(C.locked) then return C.locked end
    local at, best, score = C.feet(), nil, 1e9
    for id, f in pairs(FOES.all()) do
        if FOES.alive(id) then
            local d, l = unit(flat(f.at - at))
            local gap = l - f.radius
            local c = dot(d, way)
            if gap < far and c > 0.25 then
                local s = gap + 2.2 * (1 - c)
                if s < score then best, score = id, s end
            end
        end
    end
    return best
end

-- ---- strikes -------------------------------------------------------------------------------------
local function start(kind, name, o)
    o = o or {}
    o.clip = name
    if not forge.body.play(o) then return false end
    local c = clip(name) or { len = 0.45, hit = { 0.14, 0.24 }, cut = 0.32, reach = 0.7 }
    act = { kind = kind, clip = name, t = 0.0, len = c.len / (o.speed or 1), hits = {}, c = c }
    lastHand = nil
    return true
end

function C.strike(running)
    chain = chainT > 0 and chain % 3 + 1 or 1
    local name, t = "Strike" .. chain, T.strike[chain]
    if running and chain == 1 then name, t, chain = "StrikeRun", T.run, 0 end
    local c = clip(name) or { hit = { 0.14, 0.24 }, reach = 0.7 }
    local way = wish() or lookFlat()
    local id = choose(way, T.find + (running and 1.0 or 0))
    local o = { fade = 0.09, aim = math.max(c.hit[1], 0.08), turn = yawOf(way) }
    if id then
        local f = FOES.get(id)
        local d, l = unit(flat(f.at - C.feet()))
        local gap = l - f.radius - (c.reach or 0.7) * 0.8
        o.turn = yawOf(d)
        o.travel = 0.0
        o.slide = d * math.max(-0.25, math.min(gap, T.slide + (running and 0.9 or 0)))
    end
    if start("strike", name, o) then
        act.info, act.target = t, id
        did("strike")
        sound("throw", 0.35, 1.25 - 0.12 * chain)
    end
end

local function land(id, t, at, dir) -- a blow arrives
    local heavy = t.heavy
    local r = FOES.damage(id, t.dmg, { dir = dir, push = t.push, stagger = t.stagger, at = at, kind = t.kind or "strike" })
    quiet = 0.0
    if r == "plate" then
        sound("clunk", 0.9, 1.5)
        forge.fx.burst(at, 10, vec3(6, 5, 3))
        forge.game.slow(0.05, 0.06)
        forge.view.kick(dir * -0.9)
        forge.body.hit(dir * -1, 0.6)
        return
    end
    sound("impact_hard", heavy and 1.0 or 0.75, heavy and 0.8 or 1.15)
    forge.fx.burst(at, heavy and 30 or 16, vec3(7, 4.4, 1.8))
    forge.game.slow(0.04, r == "dead" and 0.11 or heavy and 0.085 or 0.05)
    forge.view.kick(dir * (heavy and 1.9 or 1.0))
end

local function strikeFrame()
    local c, t = act.c, act.t
    if t < c.hit[1] - 0.02 or t > c.hit[2] + 0.03 then lastHand = nil return end
    local hand = forge.body.bone(c.hand == "hand.L" and "grip.L" or "grip.R") or forge.player.position()
    local from = lastHand or hand
    local feet, fwd = C.feet(), nil
    local y = math.rad(forge.body.state().yaw)
    fwd = vec3(math.sin(y), 0, -math.cos(y))
    for id, f in pairs(FOES and FOES.all() or {}) do
        if not act.hits[id] and FOES.alive(id) then
            local close = 1e9
            for k = 0, 2 do -- the way the fist went since the last frame
                local p = from + (hand - from) * (k / 2)
                local top = math.max(f.at.y + f.height - f.radius, f.at.y)
                local dy = p.y < f.at.y and f.at.y - p.y or p.y > top and p.y - top or 0
                close = math.min(close, vec3(p.x - f.at.x, dy, p.z - f.at.z):length() - f.radius)
            end
            local d, l = unit(flat(f.at - feet))
            -- the one meant is hit when it is in reach at all: fists must not go through metal
            if close < 0.24 or (id == act.target and l - f.radius < (c.reach or 0.7) + 0.35 and dot(d, fwd) > 0.6) then
                act.hits[id] = true
                land(id, act.info, vec3(f.at.x - d.x * f.radius, math.min(hand.y, f.at.y + f.height), f.at.z - d.z * f.radius), d)
            end
        end
    end
    lastHand = hand
end

-- The glove holds back, then lets go: pushes over, breaks plates.
function C.pulse(k)
    local t = T.pulse
    local way = lookFlat()
    local id = choose(way, t.reach)
    if id then way = unit(flat(FOES.get(id).at - C.feet())) end
    if not start("pulse", "Pulse", { fade = 0.05, aim = 0.06, turn = yawOf(way) }) then return end
    act.power, act.way = k, way
    did("pulse")
end
local function pulseFrame()
    if act.done or act.t < act.c.hit[1] then return end
    act.done = true
    local feet = C.feet()
    local at = feet + vec3(0, 0.9, 0) + act.way * 0.7
    sound("impact_hard", 1.0, 0.55) sound("zap", 0.7, 0.7)
    forge.fx.burst(at, 40, vec3(2.0, 5.0, 11.0))
    forge.render.light("pulse", at, vec3(4, 11, 26), 7.0) C.flash = 0.18
    forge.view.kick(act.way * -1.6)
    forge.camera.shake(0.5)
    if C.onPulse then C.onPulse(at + act.way * 1.2, act.way, act.power) end
    for id, f in pairs(FOES and FOES.all() or {}) do
        local d, l = unit(flat(f.at - feet))
        if FOES.alive(id) and l - f.radius < T.pulse.reach and dot(d, act.way) > 0.45 then
            land(id, { dmg = T.pulse.dmg * act.power, push = T.pulse.push, stagger = T.pulse.stagger, kind = "pulse", heavy = true },
                f.at + vec3(0, 0.5 * f.height, 0), d)
        end
    end
    for _, b in ipairs(forge.physics.overlap and forge.physics.overlap(at + act.way * 1.2, vec3(1.3, 1.0, 1.3)) or {}) do
        forge.physics.kick(b, act.way * 7.0 + vec3(0, 2.0, 0)) -- loose things fly as well
    end
end

-- ---- stepping aside ------------------------------------------------------------------------------
function C.dodge()
    local way = wish()
    local strider = PACK and PACK.wears and PACK.wears("strider")
    local o = { fade = 0.06, travel = strider and T.dodge.strider or T.dodge.way, aim = 0.05 }
    local name = "DodgeB"
    if way and not C.locked and not guard then
        name, o.turn = "DodgeF", yawOf(way)
    elseif way then
        local y = math.rad(forge.body.state().yaw)
        local f = vec3(math.sin(y), 0, -math.cos(y))
        local along, side = dot(way, f), dot(way, vec3(-f.z, 0, f.x))
        name = math.abs(along) > math.abs(side) and (along > 0 and "DodgeF" or "DodgeB") or side > 0 and "DodgeR" or "DodgeL"
    end
    if start("dodge", name, o) then
        did("dodge")
        safe, dodgeWait, chain, chainT = T.dodge.safe, T.dodge.wait, 0, 0
        sound("throw", 0.4, 0.8)
    end
end

-- ---- being hit -----------------------------------------------------------------------------------
-- from: where it comes from. how: { heavy=, unblockable=, stake=, foe= }. Returns "miss", "catch", "guard", "hit", "dead".
function C.take(dmg, from, how)
    how = how or {}
    if not C.on or COMBAT_MEM.hull <= 0 or (CINEMA and CINEMA.active) then return "miss" end
    if safe > 0 then return "miss" end
    local d = unit(flat(from - C.feet()))
    local y = math.rad(forge.body.state().yaw)
    local facing = dot(d, vec3(math.sin(y), 0, -math.cos(y))) > 0.3 or dot(d, lookFlat()) > 0.5
    quiet = 0.0
    if guard and facing and not how.unblockable then
        if guardT < (how.stake and T.guard.stake or T.guard.catch) then -- (one sees a stake later than a machine)
            sound("snap", 0.9, 1.3) sound("clunk", 0.8, 1.4)
            forge.body.play({ clip = "Catch", over = true, fade = 0.04 })
            forge.fx.burst(forge.body.bone("grip.R") or from, 24, vec3(2.5, 6, 12))
            forge.game.slow(0.05, 0.10)
            guardT = 0.0 -- another one right after counts as well
            if how.foe and FOES then FOES.stagger(how.foe, 1.1) end
            return "catch"
        end
        dmg = dmg * T.guard.share
        forge.body.play({ clip = "GuardHit", over = true, fade = 0.04 })
        forge.view.kick(d * -1.2) sound("impact_soft", 0.9, 0.9)
        COMBAT_MEM.hull = COMBAT_MEM.hull - dmg
        if COMBAT_MEM.hull > 0 then return "guard" end
    else
        COMBAT_MEM.hull = COMBAT_MEM.hull - dmg
        mendT = nil
        forge.view.kick(d * -(1.2 + dmg * 0.05)) forge.camera.shake(math.min(0.25 + dmg * 0.02, 0.9))
        sound("impact_hard", 0.9, 1.0) sound("zap", 0.35, 1.3)
        forge.fx.burst(forge.player.position() + vec3(0, 0.1, 0), 22, vec3(7, 4, 1.4))
        forge.game.slow(0.05, 0.06)
    end
    if COMBAT_MEM.hull <= 0 then
        COMBAT_MEM.hull = 0
        if C.onDeath then C.onDeath(from) else VAULT.respawn("hit") end
        C.heal(true)
        act, guard, C.locked = nil, false, nil
        return "dead"
    end
    if act and act.kind == "strike" and act.info.heavy and dmg < 20 then return "hit" end -- the third blow goes through
    if dmg >= 30 then
        start("hurt", "Knock", { fade = 0.05, turn = yawOf(d), aim = 0.08 })
        act.up = true
    elseif dmg >= 18 then
        start("hurt", "Stagger", { fade = 0.05, turn = yawOf(d), aim = 0.10 })
    else
        forge.body.hit(d * -1, 1.0 + dmg * 0.04)
        if not act then forge.body.play({ clip = facing and "HitF" or "HitB", over = true, fade = 0.05 }) end
    end
    return "hit"
end

-- ---- every frame ---------------------------------------------------------------------------------
local function target() -- lock on, and change whom
    if pressed("mmb") or pressed("t") then
        if C.locked then C.locked = nil else C.locked = choose(lookFlat(), T.lock.near) end
    end
    if C.locked then
        local f = FOES and FOES.get(C.locked)
        if not f or not FOES.alive(C.locked) then
            C.locked = FOES and choose(lookFlat(), 8.0) or nil
        elseif (f.at - C.feet()):length() > T.lock.far then
            C.locked = nil
        end
    end
    local f = C.locked and FOES.get(C.locked)
    if f then
        local p = f.at + vec3(0, 0.62 * f.height, 0)
        forge.view.lock(p) forge.hud.tag(p)
    else
        forge.view.lock(nil) forge.hud.tag(nil)
    end
end

local hold = nil -- the strike button is down since; charging = the glove draws back
function C.update(dt, pp)
    if C.flash then
        C.flash = C.flash - dt
        if C.flash <= 0 then C.flash = nil forge.render.clear_light("pulse") end
    end
    if not C.on then return end
    if CINEMA and CINEMA.active then
        if act or guard or C.locked then act, guard, C.locked, hold = nil, false, nil, nil forge.body.stop() forge.view.lock(nil) forge.hud.tag(nil) end
        forge.hud.hull(0, 0)
        return
    end
    quiet = quiet + dt
    safe, dodgeWait, rearm = safe - dt, dodgeWait - dt, rearm - dt
    chainT = chainT - dt
    for k, v in pairs(wants) do wants[k] = v > dt and v - dt or nil end
    local holding = forge.player.holding() ~= nil
    target()

    -- What the fingers want
    local free = not holding and (C.fake.lmb ~= nil or forge.player.aims_at() == "")
    if pressed("lmb") and free then wants.strike = T.buffer hold = 0.0 end
    if hold then
        if down("lmb") and not holding then hold = hold + dt else hold = down("lmb") and hold or nil end
    end
    if pressed("c") and not (CAPSULE and CAPSULE.takes()) then wants.dodge = T.buffer end

    -- Guard: the glove open before the face
    local g = down("rmb") and not holding and (not act or act.kind == "charge") and rearm <= 0
    if g and not guard then
        guard, guardT = true, 0.0
        did("guard")
        if act then act = nil forge.body.stop(0.1) end
        forge.body.play({ clip = "Guard", over = true, loop = true, fade = 0.08 })
        sound("grab", 0.4, 1.3)
    elseif not g and guard then
        guard, rearm = false, T.guard.rearm
        forge.body.stop(0.15)
    end
    if guard then guardT = guardT + dt end

    -- What the body is doing
    if act then
        act.t = act.t + dt
        local k, c, t = act.kind, act.c, act.t
        if k == "strike" then
            local ready = not act.past and t > c.hit[1] - 0.05 -- (once, at the first look after it: frames may be long)
            act.past = act.past or ready
            if ready and hold and hold > 0.10 then -- held back: it becomes a charge
                act = { kind = "charge", t = 0.0, len = 99, c = c, hits = {} }
                forge.body.stop(0.10)
                forge.body.play({ clip = "PulseCharge", over = true, loop = true, fade = 0.10 })
                sound("tesla_charge", 0.25, 1.6)
            else
                strikeFrame()
                local cut = c.cut or 0.75 * act.len
                if t > cut then
                    chainT = 0.45
                    if wants.dodge or wants.strike then act = nil
                    elseif wish() and t > cut + 0.08 then act = nil forge.body.stop(0.2) end -- (walking on cuts the rest short)
                end
            end
        elseif k == "charge" then
            local p = math.min(t / T.pulse.full, 1.0)
            local h = forge.body.bone("grip.R")
            if h then forge.render.light("pulse", h, vec3(2, 6, 15) * p, 3.0) C.flash = 0.1 end
            if p >= 1.0 and not act.full then act.full = true sound("charge_click", 0.8) end
            if not down("lmb") then
                act = nil
                forge.body.stop(0.06)
                if p > 0.45 then C.pulse(math.max(p, 0.5)) else C.strike(false) end
            end
        elseif k == "pulse" then
            pulseFrame()
        elseif k == "hurt" and act.up and t >= act.len - 0.03 then
            safe = 0.9
            start("hurt", "GetUp", { fade = 0.10 })
        end
        if act and act.t >= act.len then act = nil end
    end
    if act and act.kind == "charge" and wants.dodge then act = nil hold = nil forge.body.stop(0.06) end

    -- Something new
    if not act and forge.player.grounded() then
        if wants.dodge and dodgeWait <= 0 then
            wants.dodge = nil
            if guard then guard = false end
            C.dodge()
        elseif wants.strike and not guard then
            wants.strike = nil
            C.strike(forge.player.velocity():length() > 5.6)
        end
    end

    -- Mending: slowly up to the next third; R puts a piece of scrap to it
    local m = COMBAT_MEM
    if quiet > T.calm and m.hull < T.hull then
        local mark = m.hull < 33 and 33 or m.hull < 66 and 66 or 100
        m.hull = math.min(mark, m.hull + T.mend * dt)
    end
    if pressed("r") and m.hull < T.hull and not act and PACK and PACK.mem().have.scrap > 0 and not mendT then
        mendT = 0.0
        forge.body.play({ clip = "Repair", over = true, loop = true, fade = 0.15 })
    end
    if mendT then
        mendT = mendT + dt
        if act or not down("r") then mendT = nil forge.body.stop(0.15)
        elseif mendT >= T.repair.secs then
            mendT = nil
            PACK.mem().have.scrap = PACK.mem().have.scrap - 1
            did("mend")
            C.heal() sound("thunk", 0.8, 1.2) forge.body.stop(0.2)
        end
    end

    -- The picture
    local fights = FOES and FOES.fighting() or BOSS and BOSS.fighting or false
    forge.view.mood({ aims = act ~= nil and act.kind == "charge", faces = guard or (act and act.kind == "charge") or false,
                      fights = fights, walk = guard and T.guard.walk or act and act.kind == "charge" and 0.5 or mendT and 0.35 or 1.0 })
    local see = (fights or m.hull < T.hull - 0.5) and 1.0 or 0.0
    arc = arc + (see - arc) * math.min(1, dt * 4)
    forge.hud.hull(m.hull / T.hull, arc)
end

function C.quiet() return quiet end
function C.isSafe() return safe > 0 end
function C.reset() COMBAT_MEM = { hull = T.hull } act, guard, C.locked, hold = nil, false, nil, nil wants = {} end
