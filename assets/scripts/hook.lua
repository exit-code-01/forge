-- hook.lua - what Bram's drum legs do (ADR-047): X throws a hook at a painted ring in sight and pulls one there;
-- at a small machine it pulls the machine over. HOOK.ring{ at = the ring, land = where one comes down }.
HOOK = { rings = {} }
local H = HOOK
local none = vec3(0, 0, 0)
H.FAR, H.SPEED = 15.0, 13.0
local pull, wait = nil, 0.0

function H.ring(r)
    H.rings[#H.rings + 1] = r
    local n = "Hook Ring " .. #H.rings
    r.name = n
    if forge.scene.has_model("wood_ring") then forge.scene.spawn(n, r.at, vec3(1, 1, 1), none, "", false, "wood_ring", { yaw = r.yaw or 0, draw_distance = 160 })
    else forge.scene.spawn(n, r.at, vec3(0.5, 0.5, 0.10), none, "metal_yellow", false, "", { yaw = r.yaw or 0, draw_distance = 160 }) end
end
local function unit(v) local l = v:length() return l > 1e-4 and v * (1 / l) or vec3(0, 0, -1), l end
local function dot(a, b) return a.x * b.x + a.y * b.y + a.z * b.z end
local function free(from, to) -- nothing solid in between
    local d, l = unit(to - from)
    local _, hit = forge.physics.raycast(from, d, l - 0.5, true)
    return not hit
end
function H.target() -- the ring one looks at, else a small machine
    local eye, look = forge.player.look()
    local from = forge.player.position() + vec3(0, 0.3, 0)
    local best, score = nil, 0.93
    for _, r in ipairs(H.rings) do
        local _, l = unit(r.at - from)
        local d = unit(r.at - eye)
        if l < H.FAR and l > 2.5 and dot(d, look) > score and free(from, r.at) then best, score = r, dot(d, look) end
    end
    if best then return best end
    for id, f in pairs(FOES and FOES.all() or {}) do
        if FOES.alive(id) and f.kind == "lopper" then
            local at = f.at + vec3(0, 0.45, 0)
            local d, l = unit(at - eye)
            if (at - from):length() < 9 and dot(d, look) > score then best, score = { foe = id, at = at }, dot(d, look) end
        end
    end
    return best
end
local function line(a, b) -- the cable
    local n = "Hook Line"
    if not a then if forge.scene.exists(n) then forge.scene.setPosition(n, vec3(0, -90, 0)) end return end
    if not forge.scene.exists(n) then forge.scene.spawn(n, a, vec3(0.022, 0.022, 1), none, "metal_dark", false, "", { shadow = false }) end
    local d, l = unit(b - a)
    forge.scene.setPosition(n, (a + b) * 0.5)
    forge.scene.setRotation(n, vec3(-math.deg(math.asin(d.y)), math.deg(math.atan(d.x, d.z)), 0))
    forge.scene.setScale(n, vec3(0.022, 0.022, l))
end
function H.throw(t)
    t = t or H.target()
    if not t or pull or wait > 0 or not PACK.wears("drum") or CINEMA.active then return false end
    pull = { to = t.at, land = t.land, foe = t.foe, t = 0.0, from = forge.player.position() }
    wait = 0.6
    forge.audio.play("assets/sounds/throw.wav", 0.8, 1.4)
    local d = unit(t.at - forge.player.position())
    forge.body.play({ clip = "Hook", fade = 0.06, walk = 0.2, travel = 0, turn = math.deg(math.atan(d.x, -d.z)) })
    H.count = (H.count or 0) + 1
    return true
end
function H.update(dt, pp)
    wait = wait - dt
    if not PACK.wears("drum") then if pull then pull = nil line(nil) end return end
    if not pull then
        local t = not (COMBAT.on and COMBAT.locked) and H.target() or nil
        if t and not t.foe then forge.hud.tag(t.at) H.shown = true elseif H.shown and not COMBAT.locked then H.shown = nil forge.hud.tag(nil) end
        if t and not H.told and not t.foe then H.told = true forge.hud.toast("X  Hook", 4.0) end
        if forge.input.pressed("x") then H.throw(t) end
        return
    end
    local p = pull
    p.t = p.t + dt
    local hand = forge.body.bone("grip.R") or pp
    local out = math.min(p.t / 0.16, 1) -- the hook flies
    line(hand, hand + (p.to - hand) * out)
    if out < 1 then return end
    if not p.hit then
        p.hit = true
        forge.audio.play("assets/sounds/clunk.wav", 0.9, 1.5)
        forge.fx.burst(p.to, 12, vec3(6, 5, 3))
        if p.foe then
            local f = FOES.get(p.foe)
            if f then FOES.stagger(p.foe, 1.4, unit(pp - f.at) * 13.0) forge.mob.shove(f.name, vec3(0, 2.5, 0)) end
            pull = nil line(nil) forge.body.stop(0.2)
            return
        end
        forge.audio.play("assets/sounds/whine_high.wav", 0.5, 1.2)
        forge.body.play({ clip = "Hang", loop = true, fade = 0.12, walk = 0, travel = 0 })
    end
    local goal = p.over and p.land or p.to - vec3(0, 0.5, 0)
    local d, l = unit(goal - pp)
    local v = forge.player.velocity()
    local s = p.over and 7.5 or math.min(H.SPEED, 3 + p.t * 34)
    forge.player.push(d * s + vec3(0, math.max(-v.y, 0) * (p.over and 0.5 or 1.0), 0))
    if not p.over and (l < 1.3 or p.t > 2.2) then
        if p.land and l < 2.0 then p.over = true p.t2 = p.t line(nil) else pull = nil end
    elseif p.over and (l < 0.7 or p.t - p.t2 > 0.7) then pull = nil end
    if not pull then line(nil) forge.body.stop(0.15) end
end
function H.pulling() return pull ~= nil end
function H.reset() if pull then line(nil) end pull, wait = nil, 0.0 end

-- The body one sees wears what one wears.
local LEGS = { strider = "unit_body_strider", drum = "unit_body_drum" }
local worn = false
function H.dress()
    local legs = PACK.mem().legs
    if legs == worn then return end
    worn = legs
    local m = LEGS[legs or ""]
    forge.body.model(m and forge.scene.has_model(m) and m or "unit_body")
end
