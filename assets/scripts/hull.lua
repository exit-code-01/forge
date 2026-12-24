-- hull.lua - what a body can take, everywhere (ADR-049). Fights had it first (combat.lua); now a fall, a live
-- cable or a machine all take from the same hull, and one sees how much is left.
--
-- HULL.hurt(n, how, { from=, least=, level= })  how: as in REBORN.die, for the day it was too much.
-- HULL.fall(height)                             what a fall of so many metres costs.
-- It mends by itself up to the next third, after a while of peace. Scrap mends more (hold R). A new body is whole.
HULL = {}
local H = HULL
local none = vec3(0, 0, 0)
H.FALL = { free = 3.6, dead = 10.4, strider = 1.25 } -- metres; the drive legs take a quarter more of both
local quiet, mendT, arc, seen, low, jolt = 99.0, nil, 0.0, 0.0, 0.0, 0.0
H.count = {} -- how often it was hurt, by what (lessons and SPARK ask)

local function T() return COMBAT.TUNE end
local function M() return COMBAT_MEM end
function H.share() return M().hull / T().hull end
function H.stir() quiet = 0.0 end           -- a blow given or taken
function H.quiet() return quiet end
function H.mending() return mendT ~= nil end
function H.canMend() return M().hull < T().hull and PACK ~= nil and PACK.mem().have.scrap > 0 end
function H.whole() M().hull, mendT, low, seen = T().hull, nil, 0.0, 0.0 end

-- The blow itself: numbers, light, sound. Returns "miss", "hurt" or "dead".
function H.hurt(n, how, o)
    o = o or {}
    local m = M()
    if n <= 0 or m.hull <= 0 or CINEMA.active or VAULT.isWon() then return "miss" end
    m.hull = math.max(m.hull - n, o.least or 0)
    quiet, mendT, seen = 0.0, nil, 6.0
    H.count[how] = (H.count[how] or 0) + 1
    H.last = how
    if m.hull <= 0 then
        VAULT.respawn(how, o.level)
        return "dead"
    end
    local p = forge.player.position()
    forge.camera.shake(math.min(0.25 + n * 0.014, 0.9))
    jolt = math.min(0.18 + n * 0.007, 0.55)
    if how == "short" then
        forge.audio.play("assets/sounds/zap.wav", 0.9, 0.9)
        forge.fx.burst(p + vec3(0, 0.1, 0), 26, vec3(1.8, 3.4, 9.0))
    else
        forge.audio.play("assets/sounds/impact_hard.wav", 0.85, 0.85)
        forge.fx.burst(p + vec3(0, -0.6, 0), 20, vec3(7, 4, 1.4))
    end
    if o.from then -- away from it
        local d = vec3(p.x - o.from.x, 0, p.z - o.from.z)
        local l = math.max(d:length(), 0.01)
        H.shove = { v = d * (o.push or 7.0) * (1 / l), t = 0.22 }
        if BODY_CLIPS and forge.body.play then forge.body.play({ clip = "HitF", over = true, fade = 0.05 }) end
    end
    if VAULT.sparkMood then VAULT.sparkMood("flinch", 0.8) end
    forge.log(string.format("hull: -%.0f by %s, %.0f left", n, how, m.hull))
    PLAYLOG.note(string.format("hurt: -%.0f by %s", n, how))
    return "hurt"
end

function H.fallCost(h)
    local k = PACK and PACK.wears("strider") and H.FALL.strider or 1.0
    local s = (h / k - H.FALL.free) / (H.FALL.dead - H.FALL.free)
    if s <= 0 then return 0 end
    return s >= 1 and 1000 or 12 + 86 * s ^ 1.25 -- (from 10 m of height on nobody stands up again)
end
function H.fall(h)
    local n = H.fallCost(h)
    if n <= 0 then return "miss" end
    forge.log(string.format("hull: fell %.1f m", h))
    return H.hurt(n, "hit")
end

-- Peace mends it up to the next third; R puts a piece of scrap to it. busy: the hands are not free.
function H.care(dt, busy, down)
    quiet, seen = quiet + dt, math.max(seen - dt, 0.0)
    local m, t = M(), T()
    if quiet > t.calm and m.hull > 0 and m.hull < t.hull then
        local mark = m.hull < 33 and 33 or m.hull < 66 and 66 or 100
        m.hull = math.min(mark, m.hull + t.mend * dt)
    end
    if down and not mendT and not busy and H.canMend() then
        mendT = 0.0
        forge.body.play({ clip = "Repair", over = true, loop = true, fade = 0.15 })
    end
    if mendT then
        mendT = mendT + dt
        if busy or not down then mendT = nil forge.body.stop(0.15)
        elseif mendT >= t.repair.secs then
            mendT = nil
            PACK.mem().have.scrap = PACK.mem().have.scrap - 1
            COMBAT.count.mend = (COMBAT.count.mend or 0) + 1
            COMBAT.heal()
            seen = 4.0
            forge.audio.play("assets/sounds/thunk.wav", 0.8, 1.2)
            forge.fx.burst(forge.player.position() + vec3(0, 0.2, 0), 14, vec3(0.6, 2.4, 5.0))
            forge.body.stop(0.2)
        end
    end
end

-- The arc round the crosshair while it matters, the bar in the corner always.
function H.show(dt, fights)
    local s = H.share()
    local see = (fights or seen > 0 or s < 0.34) and 1.0 or 0.0
    arc = arc + (see - arc) * math.min(1, dt * 4)
    local quietly = CINEMA.active or VAULT.isWon() or TITLE and TITLE.running
    forge.hud.hull(quietly and 0 or s, quietly and 0 or arc)
    if forge.hud.vitals then forge.hud.vitals(s, quietly and 0 or (s < 0.995 and 1.0 or 0.55), s < 0.995 and H.canMend() or false, mendT and mendT / T().repair.secs or 0.0) end
    if jolt > 0 and forge.render.set_glitch and not CINEMA.active then
        jolt = math.max(jolt - dt * 1.3, 0.0)
        forge.render.set_glitch(jolt)
    end
    if s < 0.34 and M().hull > 0 and not quietly then -- nearly through: it crackles, and one hears it
        low = low - dt
        if low <= 0 then
            low = 2.6 + math.random() * 1.6
            local p = forge.player.position()
            forge.audio.play("assets/sounds/zap.wav", 0.22, 1.5 + math.random() * 0.4)
            forge.fx.burst(p + vec3(math.random() - 0.5, 0.1, math.random() - 0.5) * 0.5, 7, vec3(2.0, 3.6, 8.0))
            jolt = math.max(jolt, 0.12)
        end
    end
end

-- Every frame, in every land. Where one fights, combat.lua says what the hands do.
function H.update(dt)
    if H.shove then
        H.shove.t = H.shove.t - dt
        forge.player.push(H.shove.v * math.max(H.shove.t / 0.22, 0.0))
        if H.shove.t <= 0 then H.shove = nil end
    end
    if COMBAT.on then return end
    if CINEMA.active then mendT = nil else H.care(dt, forge.player.holding() ~= nil, forge.input.down("r")) end
    H.show(dt, false)
end
function H.reset() H.whole() quiet, arc, jolt, H.shove = 99.0, 0.0, 0.0, nil H.count, H.last = {}, nil end
