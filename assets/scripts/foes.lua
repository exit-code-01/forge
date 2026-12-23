-- foes.lua - KEEPER's woken foresters (ADR-046): what they see, want and do. How they walk is C++ (Mobs.cpp).
--
-- FOES.spawn(kind, id, at, opts) puts one into the world; it guards the place it was put (opts.home, opts.roam).
-- Never more than TWO of them attack at once: whoever wants to asks for a turn (FOES.ask), the others keep
-- circling. Every attack shows itself first: the body crouches, the edge light turns amber, a sound.
FOES = FOES or {}
local F = FOES
F.list = F.list or {}
F.turns = {}      -- who is attacking now
F.stakes = {}     -- in the air
F.noises = {}
local none = vec3(0, 0, 0)
local up = vec3(0, 1, 0)

F.KIND = {
    lopper = {
        name = "LOPPER", model = "foe_lopper", hull = 40, weight = 0.8,
        mob = { radius = 0.42, height = 0.80, grip = 22, turn = 420, step_time = 0.17, step_lift = 0.13, step_reach = 0.24, body = "body",
                legs = { "FL", "FR", "BL", "BR" }, groups = { 0, 1, 1, 0 } },
        walk = 1.3, run = 5.2, ring = { 3.6, 5.2 }, sight = 17, bite = 15,
        drops = { scrap = 1, wire = 0.35 },
    },
    sower = {
        name = "SOWER", model = "foe_sower", hull = 55, weight = 1.1,
        mob = { radius = 0.50, height = 1.60, grip = 12, turn = 260, step_time = 0.24, step_lift = 0.16, step_reach = 0.34, body = "body",
                legs = { "A", "B", "C" }, groups = { 0, 1, 2 } },
        walk = 1.1, run = 3.6, ring = { 8.0, 13.0 }, sight = 23, stake = 10,
        drops = { scrap = 1, glass = 0.5 },
    },
    feller = {
        name = "FELLER", model = "foe_feller", hull = 180, weight = 4.0, plate = true,
        mob = { radius = 0.80, height = 2.50, grip = 7, turn = 150, step_time = 0.46, step_lift = 0.26, step_reach = 0.52, body = "body", bob = 2.2,
                legs = { "L", "R" }, groups = { 0, 1 } },
        walk = 1.2, run = 2.4, ring = { 2.6, 3.4 }, sight = 19, sweep = 24, slam = 36,
        drops = { scrap = 3, wire = 1, glass = 0.5 },
    },
}

local function flat(v) return vec3(v.x, 0, v.z) end
local function unit(v) local l = v:length() return l > 1e-4 and v * (1 / l) or vec3(0, 0, 1), l end
local function dot(a, b) return a.x * b.x + a.y * b.y + a.z * b.z end
local function yawOf(d) return math.deg(math.atan(d.x, d.z)) end
local function ahead(y) y = math.rad(y) return vec3(math.sin(y), 0, math.cos(y)) end
local function rand(a, b) return a + (b - a) * math.random() end
local function sound(at, f, v, p) -- quieter with distance
    local d = (at - forge.player.position()):length()
    v = (v or 1) * math.max(0, 1 - d / 38) ^ 1.6
    if v > 0.02 then forge.audio.play("assets/sounds/" .. f .. ".wav", v, p or 1) end
end

function F.all() return F.list end
function F.get(id) return F.list[id] end
function F.alive(id) local f = F.list[id] return f ~= nil and f.state ~= "dead" end
function F.count() local n = 0 for id in pairs(F.list) do if F.alive(id) then n = n + 1 end end return n end
function F.fighting() for _, f in pairs(F.list) do if f.awake and f.state ~= "dead" then return true end end return false end
function F.noise(at, reach) F.noises[#F.noises + 1] = { at = at, reach = reach } end

-- ---- turns ---------------------------------------------------------------------------------------
function F.ask(f)
    if F.turns[f.id] then return true end
    local n = 0
    for id in pairs(F.turns) do if F.alive(id) then n = n + 1 else F.turns[id] = nil end end
    if n >= 2 or (F.pause or 0) > 0 then return false end
    F.turns[f.id] = true
    F.pause = 0.45
    return true
end
local function giveBack(f) F.turns[f.id] = nil end

-- ---- into the world and out of it ------------------------------------------------------------------
local function light(f, c) -- the edge light: blue-grey asleep, white awake, amber = a blow is coming
    if f.light ~= c then
        f.light = c
        forge.scene.setEmissive(f.name, c == "amber" and vec3(3.2, 1.2, 0.12) or c == "off" and vec3(-9, -9, -9) or none)
    end
end
local function clipOf(f, name, o)
    if f.clip == name and not (o and o.restart) then return end
    f.clip = name
    o = o or {}
    if o.fade == nil then o.fade = 0.15 end
    o.inertial = true
    forge.anim.play(f.name, name, o)
end
local function state(f, s) f.state, f.t = s, 0.0 end

function F.spawn(kind, id, at, opts)
    local k = F.KIND[kind]
    opts = opts or {}
    local name = "Foe " .. id
    if F.list[id] then F.remove(id) end
    local model = k.model
    if not forge.scene.has_model(model) then forge.log("foes: no model " .. model) return nil end
    forge.scene.spawn(name, at, vec3(1, 1, 1), none, "", false, model, { yaw = 0 })
    local legs = {}
    for i, s in ipairs(k.mob.legs) do legs[i] = { upper = "upper." .. s, lower = "lower." .. s, foot = "foot." .. s, group = k.mob.groups[i] } end
    local d = {}
    for key, v in pairs(k.mob) do d[key] = v end
    d.legs, d.at, d.yaw, d.weight = legs, at, opts.yaw or 0, k.weight
    if not forge.mob.add(name, d) then forge.scene.destroy(name) return nil end
    local f = { id = id, kind = kind, k = k, name = name, at = at, home = opts.home or at, roam = opts.roam or 5, hull = k.hull, radius = k.mob.radius,
                height = k.mob.height, yaw = opts.yaw or 0, state = "idle", t = 0.0, awake = false, side = math.random() < 0.5 and 1 or -1,
                plate = k.plate and 1 or 0, asleep = opts.asleep, on = opts.on, wait = rand(0.3, 1.2), seen = 0.0, land = opts.land }
    F.list[id] = f
    clipOf(f, opts.asleep and "Sleep" or "Idle", { fade = 0 })
    if opts.asleep then f.state = "asleep" light(f, "off") end
    return f
end
function F.remove(id)
    local f = F.list[id]
    if not f then return end
    giveBack(f)
    if f.state ~= "dead" then forge.mob.remove(f.name) forge.scene.destroy(f.name) end
    for _, p in ipairs(f.pieces or {}) do if forge.scene.exists(p) then forge.scene.destroy(p) end end
    F.list[id] = nil
end
function F.clear() local ids = {} for id in pairs(F.list) do ids[#ids + 1] = id end for _, id in ipairs(ids) do F.remove(id) end F.turns, F.noises = {}, {} for _, s in ipairs(F.stakes) do if forge.scene.exists(s.name) then forge.scene.destroy(s.name) end end F.stakes = {} end

-- ---- being hit -------------------------------------------------------------------------------------
local function dies(f, how)
    f.state, f.awake = "dead", false
    giveBack(f)
    local push = (how.dir or none) * ((how.push or 2) * 0.55) + vec3(0, 1.2, 0)
    sound(f.at, "shatter", 0.7, 0.6) sound(f.at, "power_down", 0.8, 1.3)
    forge.fx.burst(f.at + vec3(0, 0.5 * f.height, 0), 70, vec3(8, 4.6, 1.6))
    local parts = FOE_PARTS and FOE_PARTS[f.k.model]
    f.pieces = parts and forge.mob.burst(f.name, parts, push) or {}
    f.gone = 14.0
    forge.mob.remove(f.name)
    forge.scene.destroy(f.name)
    if F.onDeath then F.onDeath(f, how) end
    if f.on then f.on(f, how) end
end
function F.stagger(id, secs, push)
    local f = F.list[id]
    if not f or f.state == "dead" then return end
    if f.kind == "feller" and secs < 0.75 then return end
    giveBack(f)
    f.stag = secs
    state(f, "stagger")
    light(f, "white")
    forge.mob.go(f.name, none)
    forge.mob.crouch(f.name, 0.10 * f.height)
    clipOf(f, "Hurt", { loop = false, restart = true, fade = 0.06 })
    if push then forge.mob.shove(f.name, push) end
end
-- how: { dir=, push=, stagger=, at=, kind= "strike" | "pulse" | "thrown" | "stake" }. Returns "hit", "plate" or "dead".
function F.damage(id, dmg, how)
    local f = F.list[id]
    if not f or f.state == "dead" then return "miss" end
    how = how or {}
    local dir = how.dir or none
    F.wake(f, true)
    if f.plate > 0 and (f.open or 0) <= 0 then
        local front = dot(ahead(f.yaw), dir) < -0.25
        if front and how.kind == "pulse" then
            f.open = 5.0
            sound(f.at, "shatter", 0.8, 0.9)
            forge.scene.setTint(f.name, vec3(1, 1, 1))
        elseif front and how.kind ~= "thrown" then
            f.hull = f.hull - dmg * 0.25
            forge.anim.knock(f.name, "head", vec3(dir.z, 0, -dir.x) * 2.0)
            if f.hull <= 0 then dies(f, how) return "dead" end
            return "plate"
        end
    end
    if f.kind == "feller" and dot(ahead(f.yaw), dir) > 0.4 then dmg = dmg * 2 end -- the cell on its back
    if f.kind == "lopper" and f.state == "stagger" then dmg = dmg * 1.25 end
    f.hull = f.hull - dmg
    -- it gives way where it was struck: an axis level with the ground, across the blow
    local r = -math.rad(f.yaw)
    local lx, lz = dir.x * math.cos(r) + dir.z * math.sin(r), -dir.x * math.sin(r) + dir.z * math.cos(r)
    local s = math.min(1.0 + dmg * 0.05, 3.2)
    forge.anim.knock(f.name, "body", vec3(lz, 0, -lx) * (2.2 * s))
    forge.anim.knock(f.name, "head", vec3(lz, 0, -lx) * (-3.0 * s))
    if f.hull <= 0 then dies(f, how) return "dead" end
    forge.mob.shove(f.name, dir * (how.push or 0))
    if (how.stagger or 0) > 0 then F.stagger(id, how.stagger)
    elseif f.kind == "lopper" and f.state ~= "leap" then F.stagger(id, 0.62) end -- (long enough for the next blow)
    return "hit"
end

-- ---- senses ------------------------------------------------------------------------------------------
local function sees(f, pp)
    local to, l = unit(pp - (f.at + vec3(0, 0.8 * f.height, 0)))
    if l > f.k.sight then return false end
    if not f.awake and l > 2.2 and dot(ahead(f.yaw), (unit(flat(to)))) < 0.55 then return false end
    return not forge.physics.raycast(f.at + vec3(0, 0.8 * f.height, 0), to, l - 0.4, true)
end
function F.wake(f, sure)
    if f.state == "dead" then return end
    f.asleep = false
    f.seen = 6.0
    if f.awake then return end
    f.awake = true
    light(f, "white")
    if f.state == "asleep" or f.state == "idle" or f.state == "back" or f.state == "search" then
        state(f, "notice")
        f.wait = sure and 0.35 or 0.65
        clipOf(f, "Alert", { loop = false })
        sound(f.at, "whine_low", 0.7, f.kind == "feller" and 0.6 or 1.5)
    end
    for _, o in pairs(F.list) do -- and those near it
        if o ~= f and not o.awake and o.state ~= "dead" and (o.at - f.at):length() < 9 then o.hears = 0.5 end
    end
end

-- ---- walking -----------------------------------------------------------------------------------------
local function go(f, to, speed) -- by the grid round corners, else straight
    local d, l = unit(flat(to - f.at))
    local way = d
    if forge.nav and forge.nav.ready then
        if not forge.nav.line(f.at, to, f.radius) then
            f.pathT = (f.pathT or 0) - F.dt
            if not f.path or f.pathT <= 0 or (f.pathTo - to):length() > 2.0 then
                f.path, f.pathT, f.pathTo, f.pathI = forge.nav.path(f.at, to, f.radius), rand(0.5, 0.8), to, 1
            end
            local p = f.path and f.path[f.pathI]
            while p and flat(p - f.at):length() < 0.5 and f.path[f.pathI + 1] do f.pathI = f.pathI + 1 p = f.path[f.pathI] end
            if p then way = unit(flat(p - f.at)) end
        else f.path = nil end
    end
    forge.mob.go(f.name, way * math.min(speed, l * 4))
    return l
end
local function stand(f) forge.mob.go(f.name, none) end
local function faceTo(f, p) if p then forge.mob.face(f.name, yawOf(flat(p - f.at))) else forge.mob.face(f.name, nil) end end

local function circle(f, pp, dt) -- round the player at a distance, now and then the other way
    local d, l = unit(flat(f.at - pp))
    local r = f.k.ring
    f.turnT = (f.turnT or 0) - dt
    if f.turnT <= 0 then f.turnT = rand(1.4, 3.2) if math.random() < 0.45 then f.side = -f.side end f.want = rand(r[1], r[2]) end
    local across = vec3(-d.z, 0, d.x) * f.side
    local out = d * math.max(-1.0, math.min(1.0, (f.want - l) * 0.8))
    local v = unit(across + out * 1.3)
    if forge.nav and forge.nav.ready and not forge.nav.walkable(f.at + v * 0.9, f.radius) then f.side = -f.side v = out end
    forge.mob.go(f.name, v * (f.k.walk + 0.45 * (f.k.run - f.k.walk)))
    faceTo(f, pp)
end

-- ---- what each kind does once it hunts ------------------------------------------------------------------
local HUNT = {}
local function strikes(f, dmg, reach, cone, pp, how) -- does a blow from here arrive?
    local d, l = unit(flat(pp - f.at))
    if l - f.radius > reach or math.abs(pp.y - 0.9 - f.at.y) > 1.6 or dot(d, ahead(f.yaw)) < cone then return nil end
    how = how or {} how.foe = f.id
    local r = COMBAT.take(dmg, f.at, how)
    return r
end

function HUNT.lopper(f, pp, dt)
    local s, t = f.state, f.t
    local d, l = unit(flat(pp - f.at))
    if s == "hunt" then
        if l > f.k.ring[2] + 1.5 then go(f, pp, f.k.run) faceTo(f, nil)
        else
            circle(f, pp, dt)
            f.wait = f.wait - dt
            if f.wait <= 0 and l < 6.2 and not forge.physics.raycast(f.at + vec3(0, 0.5, 0), d, l - 0.5, true) then
                if F.ask(f) then
                    state(f, "wind") light(f, "amber") stand(f)
                    clipOf(f, "Wind", { loop = false, restart = true, fade = 0.10 })
                    forge.mob.crouch(f.name, 0.14)
                    sound(f.at, "snap", 0.8, 1.3)
                else f.wait = 0.3 end
            end
        end
    elseif s == "wind" then
        faceTo(f, pp)
        if t > 0.27 and not f.click then f.click = true sound(f.at, "snap", 0.9, 1.5) end
        if t > 0.55 then
            f.click = nil
            state(f, "leap") f.bit = false
            local far = math.max(1.4, math.min(l - 0.55, 3.6))
            forge.mob.crouch(f.name, 0.0)
            forge.mob.leap(f.name, d * (far / 0.34) + up * 3.2)
            forge.mob.face(f.name, yawOf(d))
            clipOf(f, "Bite", { loop = false, restart = true, fade = 0.05 })
            sound(f.at, "throw", 0.7, 0.8)
        end
    elseif s == "leap" then
        if not f.bit and t > 0.08 and l < f.radius + 0.85 then
            f.bit = true
            strikes(f, f.k.bite, 0.95, 0.2, pp)
        end
        if t > 0.42 then state(f, "off") light(f, "white") f.wait = rand(1.2, 2.6) end
    elseif s == "off" then -- it springs back, and is open for that long
        faceTo(f, pp)
        forge.mob.go(f.name, d * (t < 0.35 and 0 or -3.4))
        if t > 0.85 then giveBack(f) clipOf(f, "Alert", { fade = 0.2 }) state(f, "hunt") end
    end
end

function HUNT.sower(f, pp, dt)
    local s, t = f.state, f.t
    local d, l = unit(flat(pp - f.at))
    if s == "hunt" then
        if l > f.k.ring[2] + 2 then go(f, pp, f.k.run) faceTo(f, nil)
        elseif l < 6.0 then forge.mob.go(f.name, d * -f.k.run) faceTo(f, pp)
        else circle(f, pp, dt) end
        f.wait = f.wait - dt
        if f.wait <= 0 and l > 3 and l < 17 and sees(f, pp) and F.ask(f) then
            state(f, "wind") light(f, "amber") stand(f) f.shots = 0
            clipOf(f, "Wind", { loop = false, restart = true })
            sound(f.at, "whine_mid", 0.8, 1.2)
        end
    elseif s == "wind" then
        faceTo(f, pp)
        if t > 0.8 + 0.6 * f.shots then
            f.shots = f.shots + 1
            local from = forge.anim.bone(f.name, "muzzle") or f.at + vec3(0, 1.2, 0)
            local v = forge.player.velocity()
            local lead = pp + flat(v) * math.min(l / 13.0, 0.9) * 0.6 + vec3(0, 0.1, 0)
            F.shoot(f, from, (unit(lead - from)) * 13.0)
            clipOf(f, "Shoot", { loop = false, restart = true, fade = 0.04 })
            if f.shots >= 3 then state(f, "off") light(f, "white") giveBack(f) f.wait = 2.2 + rand(0, 1.2) end
        end
    elseif s == "off" then
        if t > 0.6 then clipOf(f, "Alert") state(f, "hunt") end
    end
end

function HUNT.feller(f, pp, dt)
    local s, t = f.state, f.t
    local d, l = unit(flat(pp - f.at))
    local gap = l - f.radius
    if s == "hunt" then
        faceTo(f, pp)
        if gap > 1.9 then go(f, pp, gap > 6 and f.k.run or f.k.walk) else stand(f) end
        f.wait = f.wait - dt
        if gap < 2.3 and f.wait <= 0 and dot(d, ahead(f.yaw)) > 0.5 and F.ask(f) then
            f.blow = (f.last == "sweep" and math.random() < 0.6) and "slam" or "sweep"
            f.last = f.blow
            state(f, "wind") light(f, "amber") stand(f)
            clipOf(f, f.blow == "slam" and "SlamWind" or "SweepWind", { loop = false, restart = true, fade = 0.2 })
            sound(f.at, f.blow == "slam" and "lift_groan" or "whine_high", 0.9, f.blow == "slam" and 1.3 or 0.7)
        end
    elseif s == "wind" then
        local need = f.blow == "slam" and 1.4 or 1.0
        if t < need * 0.7 then faceTo(f, pp) else forge.mob.face(f.name, f.yaw) end
        if t > need then
            state(f, "blow") f.bit = false
            clipOf(f, f.blow == "slam" and "Slam" or "Sweep", { loop = false, restart = true, fade = 0.05 })
            if f.blow == "sweep" then forge.mob.shove(f.name, d * 7) end
            sound(f.at, "throw", 1.0, 0.45)
        end
    elseif s == "blow" then
        if f.blow == "sweep" then
            if not f.bit and t > 0.10 and t < 0.38 then f.bit = strikes(f, f.k.sweep, 2.1, 0.1, pp, { heavy = true }) ~= nil end
            if t > 0.5 then state(f, "off") f.rest = 1.3 light(f, "white") end
        else
            if not f.bit and t > 0.18 then
                f.bit = true
                local at = f.at + ahead(f.yaw) * (f.radius + 1.1)
                forge.camera.shake(math.max(0, 1.0 - l / 14)) sound(f.at, "impact_hard", 1.0, 0.5)
                forge.fx.burst(at + vec3(0, 0.1, 0), 50, vec3(1.2, 0.9, 0.6))
                if flat(pp - at):length() < 2.0 and pp.y - 0.9 - f.at.y < 0.5 then COMBAT.take(f.k.slam, at, { unblockable = true, heavy = true, foe = f.id }) end
            end
            if t > 0.5 then state(f, "off") f.rest = 2.0 light(f, "white") end
        end
    elseif s == "off" then
        if t > f.rest then giveBack(f) f.wait = rand(0.4, 1.2) clipOf(f, "Alert", { fade = 0.3 }) state(f, "hunt") end
    end
end

-- ---- stakes ------------------------------------------------------------------------------------------------
local stakeN = 0
function F.shoot(f, from, v)
    stakeN = stakeN % 24 + 1
    local n = "Stake " .. stakeN
    if forge.scene.exists(n) then forge.scene.destroy(n) end
    forge.scene.spawn(n, from, vec3(1, 1, 1), none, "", false, forge.scene.has_model("foe_stake") and "foe_stake" or "", { shadow = false })
    F.stakes[#F.stakes + 1] = { name = n, at = from, v = v, t = 0.0, by = f and f.id }
    if f then sound(f.at, "kick", 0.9, 1.5) end
end
local function stakesFly(dt, pp)
    local keep = {}
    for _, s in ipairs(F.stakes) do
        local gone = false
        s.t = s.t + dt
        if s.stuck then
            gone = s.t > 8.0
            if gone then forge.scene.destroy(s.name) end
        else
            s.v = s.v + vec3(0, -2.2 * dt, 0)
            local d, speed = unit(s.v)
            local step = speed * dt
            local wall = forge.physics.raycast(s.at, d, step + 0.25, true)
            if s.back then -- on its way home
                for id, f in pairs(F.list) do
                    if not gone and F.alive(id) and (f.at + vec3(0, 0.5 * f.height, 0) - s.at):length() < 0.5 * f.height + 0.35 then
                        F.damage(id, s.dmg or 30, { dir = unit(flat(s.v)), push = 3, stagger = 0.8, kind = "stake" })
                        sound(f.at, "impact_hard", 1, 1.3) forge.fx.burst(s.at, 24, vec3(7, 4.4, 1.8))
                        gone = true
                    end
                end
            elseif (pp + vec3(0, -0.1, 0) - s.at):length() < 0.62 then
                local r = COMBAT.take(F.KIND.sower.stake, s.at - s.v, { stake = true })
                if r == "catch" then F.caught(s)
                end
                gone = r ~= "miss"
            end
            if gone then forge.scene.destroy(s.name)
            else
                s.at = s.at + s.v * dt
                forge.scene.setPosition(s.name, s.at)
                forge.scene.setRotation(s.name, vec3(-math.deg(math.asin(d.y)), math.deg(math.atan(d.x, d.z)), 0))
                if wall then s.stuck, s.t = true, 0.0 sound(s.at, "clunk", 0.6, 1.6) forge.fx.burst(s.at, 8, vec3(2, 1.4, 0.8)) end
                if s.t > 4 then s.stuck, s.t = true, 7.9 end
            end
        end
        if not gone then keep[#keep + 1] = s end
    end
    F.stakes = keep
end
-- Caught: it stays in the glove as a loose thing one can throw (or put down).
function F.caught(s)
    local n = "Caught Stake"
    if forge.scene.exists(n) then forge.scene.destroy(n) end
    forge.scene.spawn(n, forge.body.bone("grip.R") or s.at, vec3(1, 1, 1), vec3(0.06, 0.06, 0.30), "", true, forge.scene.has_model("foe_stake") and "foe_stake" or "", { density = 1800 })
    forge.player.grab(n)
end

-- ---- every frame ---------------------------------------------------------------------------------------------
function F.update(dt, pp)
    F.dt = dt
    F.pause = math.max(0, (F.pause or 0) - dt)
    if not next(F.list) then stakesFly(dt, pp) return end
    local away = CINEMA and CINEMA.active
    -- what the walkers report
    for _, e in ipairs(forge.mob.events()) do
        local f
        for _, o in pairs(F.list) do if o.name == e.mob then f = o break end end
        if f and e.kind == "step" then
            if f.kind == "feller" then sound(e.at, "land", 0.9, 0.55) forge.camera.shake(math.max(0, 0.22 - 0.012 * (e.at - pp):length()))
            else sound(e.at, "step", 0.35, f.kind == "lopper" and 1.7 or 1.25) end
        elseif f and e.kind == "struck" then
            local th = forge.player.thrown()
            local mine = th.body == e.body
            local dmg = (e.thing == "Caught Stake" and 30 or math.min(6 + e.force * 0.30, 50)) * (mine and 1 + 0.5 * th.charge or 1)
            local r = F.damage(f.id, dmg, { dir = unit(flat(e.way)), push = 2 + e.force * 0.05, stagger = 0.9, kind = "thrown", at = e.at })
            sound(e.at, "impact_hard", 1, 0.9) forge.fx.burst(e.at, 26, vec3(7, 4.4, 1.8))
            if r == "dead" then forge.game.slow(0.05, 0.09) end
        end
    end
    local noises = F.noises
    F.noises = {}
    -- running is heard
    local speed = forge.player.velocity():length()
    F.runT = (F.runT or 0) - dt
    if speed > 1.0 and F.runT <= 0 then F.runT = 0.4 noises[#noises + 1] = { at = pp, reach = speed > 5.4 and 13 or speed > 3.0 and 6 or 3 } end
    if COMBAT.quiet() < 0.1 then noises[#noises + 1] = { at = pp, reach = 22 } end

    for id, f in pairs(F.list) do
        if f.state == "dead" then
            f.gone = f.gone - dt
            if f.gone <= 0 then F.remove(id) end
        else
            local st = forge.mob.state(f.name)
            f.at, f.yaw, f.flying = st.at, st.yaw, st.flying
            f.t = f.t + dt
            f.open = math.max(0, (f.open or 0) - dt)
            if f.at.y < -60 then F.remove(id) goto next end
            local far = (f.at - pp):length()
            if far > 70 then stand(f) goto next end -- nobody there to see it
            -- noticing
            if not f.awake and not away then
                f.lookT = (f.lookT or rand(0, 0.2)) - dt
                if f.hears then f.hears = f.hears - dt if f.hears <= 0 then f.hears = nil F.wake(f) end end
                for _, n in ipairs(noises) do if (n.at - f.at):length() < n.reach * (f.asleep and 0.5 or 1) then F.wake(f) end end
                if f.lookT <= 0 then
                    f.lookT = 0.2
                    if not f.asleep and sees(f, pp) then
                        f.sure = (f.sure or 0) + (far < 7 and 0.6 or 0.25)
                        if f.sure >= 1 then F.wake(f) end
                    else f.sure = math.max(0, (f.sure or 0) - 0.1) end
                end
            elseif f.awake then
                f.lookT = (f.lookT or 0) - dt
                if f.lookT <= 0 then
                    f.lookT = 0.25
                    if sees(f, pp) then f.seen, f.last_seen = 6.0, pp else f.seen = f.seen - 0.25 end
                end
            end
            local s = f.state
            if s == "idle" then
                f.wait = f.wait - dt
                if f.goal then
                    faceTo(f, nil)
                    if go(f, f.goal, f.k.walk) < 0.5 or f.t > 9 then f.goal = nil stand(f) f.wait = rand(2.5, 7) f.t, f.scan = 0, 0.6 end
                elseif f.wait <= 0 and f.roam > 0 then
                    local a = rand(0, 2 * math.pi)
                    local p = f.home + vec3(math.sin(a), 0, math.cos(a)) * rand(1, f.roam)
                    if forge.nav and forge.nav.ready then p = forge.nav.nearest(p, f.radius, 3) end
                    f.goal, f.t = p, 0
                    if not p then f.wait = 1 end
                else -- it stands and looks about, never long in one direction
                    f.scan = (f.scan or 1) - dt
                    if f.scan <= 0 then f.scan = rand(1.4, 3.0) forge.mob.face(f.name, f.yaw + rand(50, 150) * (math.random() < 0.5 and 1 or -1)) end
                end
            elseif s == "notice" then
                stand(f) faceTo(f, pp)
                if f.t > f.wait then clipOf(f, "Alert") state(f, "hunt") f.wait = rand(0.4, 1.4) end
            elseif s == "stagger" then
                stand(f)
                if f.t > (f.stag or 0.4) then forge.mob.crouch(f.name, 0) clipOf(f, "Alert") state(f, "hunt") f.wait = rand(0.5, 1.3) end
            elseif s == "search" then
                local at = f.last_seen or f.home
                if f.t < 5 then if go(f, at, f.k.walk * 1.6) < 1.0 then stand(f) faceTo(f, f.at + ahead(f.yaw + 60)) end
                else state(f, "back") end
            elseif s == "back" then
                faceTo(f, nil)
                if go(f, f.home, f.k.walk * 1.3) < 1.2 or f.t > 25 then state(f, "idle") clipOf(f, "Idle") f.wait = 1 end
            elseif s ~= "asleep" then
                if away or (s == "hunt" and (f.seen <= 0 or (f.at - f.home):length() > (f.leash or 45))) then
                    giveBack(f) f.awake, f.sure = false, 0 light(f, "white") forge.mob.crouch(f.name, 0) faceTo(f, nil)
                    state(f, away and "back" or "search")
                else HUNT[f.kind](f, pp, dt) end
            end
        end
        ::next::
    end
    stakesFly(dt, pp)
end
