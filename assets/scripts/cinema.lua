-- cinema.lua - scenes that take the camera for a few seconds (ADR-039).
--
-- CINEMA.play{ shots, cues, done, bars }  a written scene:
--   shots: { { t = seconds, from = vec3, to = vec3, a = look at first, b = then, fov = 50, fov2 = 40, ease = true } }
--   cues:  { { at = seconds, fn = function() end, always = true } }  always: also when skipped
-- CINEMA.live{ show = function() return vec3 end, secs = 4, dist = 2.2 }
--   the same from wherever the player stands: the camera leaves their eyes, finds a free
--   side of the thing, goes half round it and comes back into their eyes.
-- SPACE skips. The player stands still meanwhile and keeps whatever they hold.
CINEMA = { active = false }
local C = CINEMA
local s = nil

local function mix(a, b, k) return vec3(a.x + (b.x - a.x) * k, a.y + (b.y - a.y) * k, a.z + (b.z - a.z) * k) end
local function smooth(k) k = math.max(0, math.min(1, k)) return k * k * (3 - 2 * k) end
local function eyes()
    local p, l = forge.player.position(), forge.player.look()
    return vec3(p.x, p.y + 0.65, p.z), l
end

local function finish(skipped)
    local was = s
    s, C.active = nil, false
    forge.hud.set_bars(0.0)
    forge.hud.set_lids(1.0)
    for _, c in ipairs(was.cues or {}) do
        if not c.ran and (c.always or not skipped) then c.ran = true c.fn(skipped) end
    end
    if was.done then was.done(skipped) end
end

function C.play(def)
    if s then finish(true) end
    s, C.active = def, true
    s.t, s.total = 0.0, 0.0
    for _, shot in ipairs(s.shots) do shot.begins = s.total s.total = s.total + shot.t end
    for _, c in ipairs(s.cues or {}) do c.ran = false end
end

-- The run is left in the middle of a scene: it ends here, and what should follow does not.
function C.stop()
    if not s then return end
    s, C.active = nil, false
    forge.hud.set_bars(0.0)
    forge.hud.set_lids(1.0)
end

-- Is the way from a to b free of solid things?
local function free(a, b)
    local d = vec3(b.x - a.x, b.y - a.y, b.z - a.z)
    local len = math.sqrt(d.x * d.x + d.y * d.y + d.z * d.z)
    if len < 0.05 then return true end
    local _, hit = forge.physics.raycast(a, vec3(d.x / len, d.y / len, d.z / len), len + 0.25)
    return hit == nil or hit > len + 0.2
end

function C.live(def)
    local e, l = eyes()
    local at = def.show()
    local dist = def.dist or 2.2
    local facing = math.atan(l.x, -l.z)
    local side, best = nil, -1
    for _, turn in ipairs({ 140, -140, 100, -100, 180, 60, -60 }) do -- seen from the front, better a little from the side
        local function spot(deg)
            local r = facing + math.rad(deg)
            return vec3(at.x + dist * math.sin(r) * -1, at.y + 0.35 * dist, at.z + dist * math.cos(r))
        end
        local half = turn > 0 and -35 or 35
        local score = (free(at, spot(turn)) and 2 or 0) + (free(at, spot(turn + half)) and 1 or 0)
        if score > best then best, side = score, { spot(turn), spot(turn + half) } end
        if best == 3 then break end
    end
    if best < 2 then dist = 0.8 side = { vec3(at.x, at.y + 1.2, at.z), vec3(at.x + 0.2, at.y + 1.2, at.z + 0.2) } end -- boxed in: from above
    local secs = def.secs or 4.0
    C.play({ bars = 0.7, cues = def.cues, done = def.done, shots = {
        { t = 0.9, from = e, to = side[1], a = vec3(e.x + l.x * 3, e.y + l.y * 3, e.z + l.z * 3), b = at, fov = 60, fov2 = 48, ease = true },
        { t = secs, from = side[1], to = side[2], a = at, b = at, fov = 48, fov2 = 42 },
        { t = 0.8, from = side[2], to = e, a = at, b = vec3(e.x + l.x * 3, e.y + l.y * 3, e.z + l.z * 3), fov = 42, fov2 = 60, ease = true } } })
end

function C.update(dt)
    if not s then return end
    s.t = s.t + dt
    if s.t > 0.4 and forge.input.pressed("space") then finish(true) return end
    for _, c in ipairs(s.cues or {}) do
        if s and not c.ran and s.t >= c.at then c.ran = true c.fn(false) end
    end
    if not s then return end
    if s.t >= s.total then finish(false) return end
    local shot = s.shots[1]
    for _, c in ipairs(s.shots) do if s.t >= c.begins then shot = c end end
    local k = (s.t - shot.begins) / shot.t
    if shot.ease then k = smooth(k) end
    local at, look = mix(shot.from, shot.to, k), mix(shot.a, shot.b or shot.a, k)
    local w = shot.sway or 0.02 -- held by a hand, not by a rail
    at = vec3(at.x + w * math.sin(s.t * 1.1), at.y + w * math.sin(s.t * 1.7 + 1), at.z + w * math.cos(s.t * 0.9))
    C.eyeZ = at.z -- (what turns toward the camera needs to know)
    forge.camera.shot(at, look, shot.fov and (shot.fov + ((shot.fov2 or shot.fov) - shot.fov) * k) or 50)
    forge.player.drive(vec3(0, 0, 0), false, false)
    local bars = s.bars or 1.0
    if bars > 0 then forge.hud.set_bars(bars * smooth(math.min(s.t / 0.5, (s.total - s.t) / 0.4))) end
    if s.frame then s.frame(s.t, dt) end
end
