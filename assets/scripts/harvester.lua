-- harvester.lua - the machine in the yard below the mast (ADR-047). It stands, turns, tears trees out and throws them.
--
-- Nothing one has can hurt it, except what it throws: a trunk that flies into one of the three cradles stays there,
-- and for some seconds, while its winch runs down, one can let it fly back into the hub. Three pins hold the hub.
-- It is honest: a whistle, then the lane is fixed for 0.8 s. After the first pin a chain sweeps the ground (jump at
-- the second clank), after the second it feigns once. It can be left: it does not follow, and keeps its wounds.
BOSS = {}
local B = BOSS
local none = vec3(0, 0, 0)
B.TUNE = { speed = 14.0, lane = 0.95, hurt = 35, whistle = 0.8, open = 6.5, chain = 20, reach = 21.5 }
local T = B.TUNE
local NAME = "Harvester"
local s = nil -- { state=, t=, yaw=, trunk= {...}, seated = nil or index }

local function pins() return WOOD.mem().pins or 3 end
local function flat(a, b) local x, z = a.x - b.x, a.z - b.z return math.sqrt(x * x + z * z) end
local function sound(f, v, p) forge.audio.play("assets/sounds/" .. f .. ".wav", v or 1, p or 1) end
local function clip(n, o) o = o or {} o.inertial = true if o.fade == nil then o.fade = 0.2 end if o.loop == nil then o.loop = false end o.restart = true forge.anim.play(NAME, n, o) end
local function go(state) s.state, s.t = state, 0.0 end
local function ahead(yaw) local r = math.rad(yaw) return vec3(math.sin(r), 0, math.cos(r)) end
local function eye(c) forge.scene.setEmissive(NAME, c == "amber" and vec3(3.4, 1.3, 0.12) or c == "off" and vec3(-9, -9, -9) or none) end

function B.there() return s ~= nil end
function B.dead() return WOOD.mem().harvester == true end
function B.state() return s and s.state or "none" end

function B.build(center, y)
    if s or not forge.scene.has_model("boss_harvester") then return false end
    B.at = y(center.x, center.z - 9.0)
    forge.scene.spawn(NAME, B.at, vec3(1, 1, 1), none, "", false, "boss_harvester", { draw_distance = 300 })
    forge.scene.spawn(NAME .. " Col", B.at + vec3(0, 2.5, 0), vec3(0.001, 0.001, 0.001), vec3(3.2, 2.5, 3.2), "metal", false, nil, { shadow = false })
    B.cradles = {}
    for i, q in ipairs({ { -11.5, 4.0 }, { 0.5, 10.5 }, { 12.0, 3.0 } }) do
        local at = y(center.x + q[1], center.z + q[2])
        local yaw = math.deg(math.atan(B.at.x - at.x, B.at.z - at.z)) -- it opens toward the machine
        B.cradles[i] = { at = at, yaw = yaw }
        forge.scene.spawn("Cradle " .. i, at, vec3(1, 1, 1), none, "", false, forge.scene.has_model("wood_cradle") and "wood_cradle" or "srf_crate_large", { yaw = yaw + 180, collider = "mesh", draw_distance = 220 })
        Interact.add({ id = "cradle_" .. i, pos = at + vec3(0, 1.1, 0), radius = 4.0, prompt = "E  Let it fly", enabled = function() return s ~= nil and s.seated == i end, use = function() B.fly(i) end })
    end
    if forge.scene.has_model("wood_yard_ring") then forge.scene.spawn("Yard Ring", y(center.x, center.z), vec3(1, 1, 1), none, "", false, "wood_yard_ring", { collider = "mesh", draw_distance = 260 }) end
    forge.scene.spawn("Boss Trunk", vec3(0, -90, 0), vec3(1.45, 1.45, 1.5), none, "", false, forge.scene.has_model("wood_trunk_thrown") and "wood_trunk_thrown" or "srf_log_large", {})
    forge.scene.spawn("Boss Chain", vec3(0, -90, 0), vec3(0.16, 0.16, 1), none, "metal_dark", false, "", {})
    s = { state = "asleep", t = 0.0, yaw = 0.0, trunk = nil, clanks = 0 }
    B.restore()
    return true
end
function B.restore() -- as the save has it
    if not s then return end
    s.trunk, s.seated = nil, nil
    forge.scene.setPosition("Boss Trunk", vec3(0, -90, 0)) forge.scene.setPosition("Boss Chain", vec3(0, -90, 0))
    for i = 1, 3 do forge.anim.shift(NAME, "pin." .. i, i > pins() and vec3(0, -60, 0) or none) end
    if B.dead() then go("dead") clip("Die", { fade = 0, speed = 60 }) eye("off") else go("asleep") clip("Sleep", { loop = true, fade = 0 }) eye("off") end
end

local function trunkAt(at, yaw, pitch)
    forge.scene.setPosition("Boss Trunk", at)
    forge.scene.setRotation("Boss Trunk", vec3(pitch or 0, yaw or 0, 0))
end
function B.fly(i) -- out of the cradle, into the hub
    local c = B.cradles[i]
    s.seated = nil
    s.back = { t = 0.0, from = c.at + vec3(0, 1.5, 0), yaw = c.yaw }
    sound("throw", 1.0, 0.5) sound("lift_groan", 0.8, 1.5) sound("clunk", 1.0, 0.8)
    forge.body.play({ clip = "ThrowHard", fade = 0.08, travel = 0.4 })
    forge.camera.shake(0.4)
end
local function struck() -- a pin breaks
    local n = pins()
    WOOD.mem().pins = n - 1
    forge.anim.shift(NAME, "pin." .. n, vec3(0, -60, 0))
    local hub = forge.anim.bone(NAME, "hub") or B.at + vec3(0, 2.5, 2)
    forge.fx.burst(hub, 120, vec3(9, 5, 1.6)) sound("impact_hard", 1, 0.45) sound("shatter", 0.9, 0.6) sound("gong", 0.7, 0.7)
    forge.game.slow(0.05, 0.16) forge.camera.shake(1.0)
    if n - 1 <= 0 then
        go("die") clip("Die") eye("off")
        VOICE.say("h.harvend", { p = 3, after = 3.0 })
    else
        go("hurt") clip("Hurt")
        if n == 3 then VOICE.say("h.harv", { p = 2, once = true, after = 1.2 }) end
    end
end
local function turnTo(pp, dt, speed)
    local want = math.deg(math.atan(pp.x - B.at.x, pp.z - B.at.z))
    local off = (want - s.yaw + 180) % 360 - 180
    s.yaw = s.yaw + math.max(-speed * dt, math.min(speed * dt, off))
    return math.abs(off)
end

local function updateTrunk(dt, pp)
    if s.back then
        local b = s.back
        b.t = b.t + dt / 0.55
        local hub = forge.anim.bone(NAME, "hub") or B.at + vec3(0, 2.5, 2)
        local k = math.min(b.t, 1)
        trunkAt(b.from + (hub - b.from) * k + vec3(0, 1.6 * math.sin(math.pi * k), 0), b.yaw, -20 + 30 * k)
        if k >= 1 then s.back = nil s.trunk = { state = "fallen", at = hub, t = 0.0, yaw = b.yaw } struck() end
        return
    end
    local t = s.trunk
    if not t then return end
    if t.state == "held" then
        trunkAt(forge.anim.bone(NAME, "muzzle") or B.at + vec3(0, 6, 0), s.yaw + 90, 0)
    elseif t.state == "flies" then
        local step = T.speed * dt
        t.gone = t.gone + step
        local k = math.min(t.gone / 6.5, 1) -- down to the height of a chest, then straight on
        local h = t.from.y + (t.floor + 1.05 - t.from.y) * (k * k * (3 - 2 * k))
        t.at = vec3(t.from.x + t.way.x * t.gone, h, t.from.z + t.way.z * t.gone)
        trunkAt(t.at, t.yaw, 12 * (1 - k))
        -- the player: anywhere along its length
        local rx, rz = pp.x - t.at.x, pp.z - t.at.z
        local along, side = rx * t.way.x + rz * t.way.z, math.abs(rx * t.way.z - rz * t.way.x)
        if not t.hit and k > 0.55 and side < T.lane and along > -3.2 and along < 3.4 then
            t.hit = true
            COMBAT.take(T.hurt, t.at - t.way * 3, { unblockable = true, heavy = true })
        end
        for i, c in ipairs(B.cradles) do
            local cx, cz = c.at.x - t.at.x, c.at.z - t.at.z
            local a, w = cx * t.way.x + cz * t.way.z, math.abs(cx * t.way.z - cz * t.way.x)
            if a < 0.6 and a > -1.0 and w < 1.35 then
                s.trunk = nil
                s.seated, s.window = i, T.open
                trunkAt(c.at + vec3(0, 1.5, 0), t.yaw, 0)
                sound("impact_hard", 1, 0.55) sound("thunk", 1, 0.5)
                forge.fx.burst(c.at + vec3(0, 1.5, 0), 40, vec3(2.4, 1.7, 0.8))
                forge.camera.shake(0.6)
                return
            end
        end
        if t.gone > 27 then t.state, t.t = "fallen", 0.0 sound("impact_hard", 0.8, 0.5) forge.camera.shake(0.25) end
    elseif t.state == "fallen" then
        t.t = t.t + dt
        local down = math.min(t.t * t.t * 6, 1.2)
        trunkAt(vec3(t.at.x, t.at.y - down - math.max(0, t.t - 2.5) * 0.8, t.at.z), t.yaw, 0)
        if t.t > 4 then s.trunk = nil forge.scene.setPosition("Boss Trunk", vec3(0, -90, 0)) end
    end
end

local function rest(secs) go("rest") s.rest = secs clip("Rest", { loop = true, fade = 0.4 }) eye("white") end

function B.update(dt, pp)
    if not s then return end
    s.t = s.t + dt
    local d = flat(pp, B.at)
    local st, t = s.state, s.t
    local near = d < 31
    B.fighting = st ~= "asleep" and st ~= "dead"
    if st == "asleep" then
        if d < 27 and not CINEMA.active and math.abs(pp.y - 0.9 - B.at.y) < 5 then
            go("wake") clip("Wake") eye("white")
            sound("lift_groan", 1, 0.5) sound("turbine_start", 0.7, 0.6)
            VOICE.say("h.yard", { p = 3, once = true, after = 1.2 })
            VAULT.autosave()
        end
    elseif st == "wake" then
        if t > 3.2 then clip("Idle", { loop = true }) go("idle") s.wait = 0.8 end
    elseif st == "idle" then
        turnTo(pp, dt, 45)
        if not near then go("asleep") clip("Sleep", { loop = true, fade = 1.0 }) eye("off") return end
        s.wait = s.wait - dt
        if s.wait <= 0 and not s.trunk and not s.back then
            if pins() <= 2 and not s.swept then
                s.swept = true
                go("sweep") clip("Sweep") s.bitten = nil sound("clunk", 1, 0.8)
            else
                s.swept = nil
                go("pull") clip("Pull") sound("whine_low", 0.9, 0.6)
            end
        end
    elseif st == "pull" then
        turnTo(pp, dt, 25)
        if t > 1.1 and not s.trunk then
            s.trunk = { state = "held" }
            sound("kick", 1, 0.4) sound("impact_soft", 1, 0.5) forge.camera.shake(0.5)
            forge.fx.burst(forge.anim.bone(NAME, "muzzle") or B.at, 50, vec3(0.8, 0.6, 0.35))
        end
        if t > 2.0 then go("aim") clip("Hold", { loop = true }) s.feint = pins() == 1 end
    elseif st == "aim" then
        local off = turnTo(pp, dt, 80)
        if t > 1.2 and off < 4 then
            if s.feint then s.feint = nil go("feint") clip("Feint") sound("throw", 0.8, 0.5)
            else
                go("locked") eye("amber") sound("whine_high", 1, 1.6)
                -- exactly at whoever stands there; and if a cradle is right behind them, into its middle
                local want = pp
                for _, c in ipairs(B.cradles) do
                    local l = flat(c.at, B.at)
                    local wx, wz = (c.at.x - B.at.x) / l, (c.at.z - B.at.z) / l
                    local rx, rz = pp.x - B.at.x, pp.z - B.at.z
                    if rx * wx + rz * wz < l + 2.5 and math.abs(rx * wz - rz * wx) < 1.7 then want = c.at end
                end
                s.aim = want
                local l = math.max(flat(want, B.at), 0.1)
                s.lane = vec3((want.x - B.at.x) / l, 0, (want.z - B.at.z) / l)
            end
        end
    elseif st == "feint" then
        turnTo(pp, dt, 60)
        if t > 0.9 then go("aim") clip("Hold", { loop = true }) end
    elseif st == "locked" then -- the whistle: the lane is fixed, only the last degree is still turned
        turnTo(s.aim, dt, 30)
        if t > T.whistle then go("throw") clip("Throw", { fade = 0.06 }) sound("throw", 1, 0.35) end
    elseif st == "throw" then
        if t > 0.22 and s.trunk and s.trunk.state == "held" then
            local from = forge.anim.bone(NAME, "muzzle") or B.at + vec3(0, 5, 0)
            local w = s.lane
            -- the lane runs through the machine's middle, wherever the claw is
            local out = math.max((from.x - B.at.x) * w.x + (from.z - B.at.z) * w.z, 3.0)
            s.trunk = { state = "flies", from = vec3(B.at.x + w.x * out, from.y, B.at.z + w.z * out), way = w, yaw = math.deg(math.atan(w.x, w.z)), gone = 0.0, floor = B.at.y }
            eye("white")
        end
        if t > 0.7 then rest(2.2) end
    elseif st == "rest" then
        if s.seated then s.rest = math.max(s.rest, s.window + 0.2) end
        if t > s.rest and not s.seated and not s.back then clip("Idle", { loop = true, fade = 0.4 }) go("idle") s.wait = 0.5 end
    elseif st == "hurt" then
        if t > 1.4 then clip("Idle", { loop = true }) go("idle") s.wait = 0.9 end
    elseif st == "sweep" then -- a chain, once round; two clanks, and it comes at the second
        if t > 0.5 and s.clanks == 0 then s.clanks = 1 sound("clunk", 1, 1.0) end
        if t > 1.0 and s.clanks == 1 then s.clanks = 2 sound("clunk", 1, 1.3) sound("whine_mid", 0.8, 0.7) end
        local k = (t - 1.0) / 0.95
        if k > 0 and k < 1 then
            -- it starts behind and reaches whoever stands in front half a second after the clank
            local a = s.yaw + 180 + 360 * k
            local w = ahead(a)
            forge.scene.setPosition("Boss Chain", B.at + w * (T.reach * 0.5 + 1) + vec3(0, 0.30, 0))
            forge.scene.setRotation("Boss Chain", vec3(0, a, 0))
            forge.scene.setScale("Boss Chain", vec3(0.16, 0.16, T.reach - 2))
            local at = math.deg(math.atan(pp.x - B.at.x, pp.z - B.at.z))
            local off = math.abs((at - a + 180) % 360 - 180)
            if not s.bitten and off < 360 * dt / 0.95 * 0.8 + 3 and d < T.reach and d > 2 then
                s.bitten = true
                if pp.y - 0.9 - B.at.y < 0.45 then COMBAT.take(T.chain, B.at, { unblockable = true, heavy = true }) else B.jumped = (B.jumped or 0) + 1 end
            end
        elseif k >= 1 then forge.scene.setPosition("Boss Chain", vec3(0, -90, 0)) end
        if t > 2.3 then s.clanks = 0 go("idle") clip("Idle", { loop = true }) s.wait = 0.2 end
    elseif st == "die" then
        if t > 1.0 and t < 4.0 and math.random() < 0.3 then forge.fx.burst(B.at + vec3(math.random() * 4 - 2, 1 + math.random() * 3, math.random() * 3), 10, vec3(8, 4.5, 1.5)) sound("zap", 0.4, 0.8) end
        if t > 4.6 then
            go("dead")
            WOOD.mem().harvester = true
            sound("power_down", 1, 0.45) sound("impact_hard", 1, 0.35) forge.camera.shake(1.0)
            for _, q in ipairs({ { "scrap", 4, 3 }, { "scrap", 3, -4 }, { "wire", 3, 1 }, { "glass", 2, -1 } }) do WOOD.drop(q[1], q[2], vec3(B.at.x + q[3], 0, B.at.z + 6)) end
            VAULT.autosave()
        end
    end
    if s.seated then
        s.window = s.window - dt
        if not s.told then s.told = true forge.hud.toast("The cradle holds it", 3.0) end
        if s.window <= 0 then -- too late: it rolls out
            local c = B.cradles[s.seated]
            s.seated = nil
            s.trunk = { state = "fallen", at = c.at + vec3(0, 1.5, 0), yaw = c.yaw, t = 0.0 }
        end
    end
    updateTrunk(dt, pp)
    forge.anim.bend(NAME, "turret", vec3(0, 1, 0), s.yaw)
end
function B.reset() if s then B.restore() end end
