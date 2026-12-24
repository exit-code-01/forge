-- reborn.lua - dying is not the end of UNIT-7, only of the body it is in (ADR-042).
--
-- REBORN.die(how, from, to, tube, level) shows it, always in the same four steps:
--   1. the death, seen from outside; it fits the cause (CAUSES, clips of the model unit_dies):
--      "hit" strikes something, "void" comes apart in the dark, "lava" melts, "short" by arcs,
--      "water" (a short circuit at the surface `level`), "scorch" (struck by arcs over molten ground,
--      which then takes the body), "stuck" (nothing broken: straight to 2)
--   2. the light in the body goes out, the picture glitches and is gone
--   3. the mind races through a cable (cable.lua): amber while KEEPER carries us, blue once SPARK does
--   4. a glass tube with a spare body opens: one in every room of the Vault, one in the lift house for
--      the valley, three at the dam. A new level needs a tube, a row in tubeFor and two spoken lines.
-- The host's checkpoints stay what they are: the player stands on them (or before the tube, where it
-- has a `stand`) at once, only the eyes arrive later. SPACE skips.
REBORN = { tubes = {} }
local R = REBORN
local none = vec3(0, 0, 0)
local HALF = 0.62 -- a tube is this much round
local AWAY = vec3(0, -60, 0)
local AMBER, DEAD, BLUE = vec3(1.1, 0.46, 0.07), vec3(0, 0, 0), vec3(0.10, 0.34, 0.95) -- a ring while nobody needs it

local function clear(x, y, z) -- nothing solid where a tube would stand?
    for _, d in ipairs({ vec3(1, 0, 0), vec3(-1, 0, 0), vec3(0, 0, 1), vec3(0, 0, -1) }) do
        local _, far = forge.physics.raycast(vec3(x, y + 1.0, z), d, HALF)
        if far and far < HALF then return false end
        _, far = forge.physics.raycast(vec3(x, y + 0.35, z), d, HALF)
        if far and far < HALF then return false end
    end
    return true
end

-- stand: where the player stands again, if not on the checkpoint
local function build(key, x, y, z, yaw, ring, stand)
    local t = { key = key, at = vec3(x, y, z), yaw = yaw, back = 0.0, ring = ring or AMBER, stand = stand }
    R.tubes[key] = t
    local n = "Tube " .. key
    local o = { yaw = yaw, draw_distance = 34 }
    forge.scene.spawn(n, t.at, vec3(1, 1, 1), none, "", false, "kit_pod", o)
    forge.scene.spawn(n .. " Ring", t.at, vec3(1, 1, 1), none, "metal_orange", false, "kit_pod_ring", { yaw = yaw, draw_distance = 34, shadow = false })
    forge.scene.spawn(n .. " Glass", t.at, vec3(1, 1, 1), none, "", false, "kit_pod_glass", { yaw = yaw, draw_distance = 34, shadow = false })
    forge.scene.spawn(n .. " Body", vec3(x, y + 0.16, z), vec3(1, 1, 1), none, "", false, "kit_unit", { draw_distance = 26 })
    forge.scene.setRotation(n .. " Body", vec3(0, yaw + 180, 0))
    forge.scene.spawn(n .. " Solid", vec3(x, y + 1.4, z), vec3(0.001, 0.001, 0.001), vec3(0.50, 1.4, 0.50), "metal", false)
    forge.scene.setEmissive(n .. " Ring", t.ring)
end

-- At the dam the crew had found KEEPER's tubes and boarded them up (spl_tube_shed): dark, until SPARK
-- needs one. Two on the plaza, left and right of the gorge, one where the crown stairs end. y: the ground.
local DAM = { { "dam_w", vec3(788.6, 1.0, -4.95) }, { "dam_e", vec3(811.6, 1.0, -4.95) }, { "dam_crest", vec3(770.4, 9.0, -32.0) } }
local function buildDam()
    for _, d in ipairs(DAM) do -- they all open to the south
        local at = d[2]
        build(d[1], at.x, at.y + 0.03, at.z, 180, DEAD, vec3(at.x, at.y + 0.95, at.z + (d[1] == "dam_crest" and 2.3 or 3.4)))
        if forge.scene.has_model("spl_tube_shed") then
            forge.scene.spawn("Tube Shed " .. d[1], at, vec3(1, 1, 1), none, "", false, "spl_tube_shed", { collider = "mesh", draw_distance = 110 })
        end
    end
end

-- By the entry of each room, left or right of the door, where there is room for it.
function R.build()
    if R.built or not forge.scene.has_model("kit_pod") then return end
    R.built = true
    local made, without = 0, {}
    for n = 2, VAULT.facilityCps do
        local cp = VAULT.checkpoints[n]
        local ok = false
        for _, dx in ipairs({ 2.35, -2.35, 3.2, -3.2 }) do
            local x, z = cp.pos.x + dx, cp.z - 0.98
            local id, far = forge.physics.raycast(vec3(x, cp.pos.y + 0.6, z), vec3(0, -1, 0), 4.0)
            if far then
                local y = cp.pos.y + 0.6 - far
                if clear(x, y, z) then build(n, x, y, z, 0) made = made + 1 ok = true break end
            end
        end
        if not ok then without[#without + 1] = n - 1 end
    end
    -- one for the whole valley: in the lift house, against the west wall
    if SURFACE then build("valley", 396.78, 0.0, 33.55, -90, AMBER, VAULT.checkpoints[VAULT.facilityCps + 1].pos) end
    if SPILLWAY then buildDam() end
    forge.log("reborn: " .. made .. " tubes, none in rooms " .. table.concat(without, " "))
    if CABLE then CABLE.build() end
    if forge.scene.has_model("unit_dies") then
        forge.scene.spawn("Dying", AWAY, vec3(1, 1, 1), none, "", false, "unit_dies", {})
    end
end

-- The tube the mind goes to: the room's own, the valley's one, the nearest on the dam's plaza.
R.add = build -- a land beyond the dam builds its own: key, x, y, z, yaw, ring, stand
function R.tubeFor(cp, from)
    local land = LAND and LAND.at(from)
    if land then return land.tube and land.tube(from) or nil end
    if R.tubes[cp] then return R.tubes[cp] end
    if cp <= VAULT.facilityCps then return nil end
    if from.x < 560 then return R.tubes.valley end
    if not SPILLWAY or cp == SPILLWAY.CP.crest then return R.tubes.dam_crest end
    return from.x < 800 and R.tubes.dam_w or R.tubes.dam_e
end

-- ---- what it looks like -------------------------------------------------------------------------
-- secs: how long it is watched. far, high: the camera. key: when it happens (sound, shake). stays: a body
-- is left lying there. dim: from when on the light in it goes. off: until when the current jerks it.
local CAUSES = {
    hit = { clip = "Hit", secs = 2.0, far = 2.5, high = 1.2, key = 0.10, stays = true, dim = 1.1 },
    void = { clip = "Shatter", secs = 1.8, far = 2.7, high = 0.6, key = 0.80, dim = 1.3 },
    lava = { clip = "Melt", secs = 2.4, far = 2.7, high = 1.4, key = 0.0, dim = 1.9 },
    short = { clip = "Short", secs = 2.35, far = 2.7, high = 0.8, key = 0.0, stays = true, dim = 1.3, off = 1.35 },
    water = { clip = "Short", secs = 2.3, far = 2.8, high = 1.0, key = 0.0, dim = 1.3, off = 1.35 },
    scorch = { clip = "Scorch", secs = 3.0, far = 2.7, high = 1.1, key = 0.0, dim = 0.75, off = 0.80 },
    stuck = { secs = 0.5 },
    broken = { clip = "HitFlat", secs = 2.0, far = 3.0, high = 1.4, key = 0.10, stays = true, dim = 1.1 }, -- by machines
}
local HOT, ARC = vec3(9.0, 3.0, 0.3), vec3(1.6, 3.2, 9.0)
local bodies, lastDeath, lastWord = 30, -1000.0, -1000.0

local function mix(a, b, k) return a + (b - a) * k end
local function ease(k) k = math.max(0, math.min(1, k)) return k * k * (3 - 2 * k) end
local function now() return VOICE.clock or 0.0 end

-- What was lost, and how often: it goes with the save (R.save), so a loaded game goes on counting.
REBORN_MEM = REBORN_MEM or { all = 0, here = {} }
function R.facts(o) -- everything that can be said about this death (words.lua chooses by it)
    local M = REBORN_MEM
    local cp = VAULT.checkpoints[o.cp or VAULT.cp()]
    local area = o.place == "vault" and "r" .. VAULT.roomOf(o.from.z) or cp and cp.area or nil
    if area == "crest" and o.how == "water" and o.place == "dam" and o.from.y < 6.0 then area = "e" end -- (off it, down into the hall)
    local key = o.place .. "." .. (area or "") .. "." .. o.how
    M.all, M.here[key] = M.all + 1, (M.here[key] or 0) + 1
    return { place = o.place, area = area, how = o.how, again = M.here[key], all = M.all, free = o.free, fate = o.fate, lost = o.lost == true, cp = o.cp }
end
function R.save()
    local r = { "n" .. REBORN_MEM.all }
    for k, n in pairs(REBORN_MEM.here) do r[#r + 1] = k .. ":" .. n end
    table.sort(r)
    return table.concat(r, ",")
end
function R.load(text)
    REBORN_MEM = { all = tonumber((text or ""):match("n(%d+)")) or 0, here = {} }
    for k, n in (text or ""):gmatch("([%w_.]+):(%d+)") do REBORN_MEM.here[k] = tonumber(n) end
end
local function speak(facts)
    if now() - lastWord < 7.0 then return end -- (someone who falls over and over is left in peace)
    lastWord = now()
    local id = WORDS.pick(WORDS.DEATH, facts)
    R.said = id
    if id then VOICE.say(id, { p = 3 }) end
end

-- ---- what is left of a body -----------------------------------------------------------------------
-- Real loose parts (unit_parts.lua), lying as the body lay. Whoever walks into them sends them rolling.
local rests, KEEP = {}, 3 -- three bodies at most
local laying = nil
local function clearRest(r) for _, n in ipairs(r.parts) do if forge.scene.exists(n) then forge.scene.destroy(n) end end end
function R.leave(at, yaw, clip) -- (a moment later: the clip has to stand at its last picture first)
    laying = { at = at, yaw = yaw, clip = clip, t = 0.0 }
    forge.scene.setPosition("Dying", at)
    forge.scene.setRotation("Dying", vec3(0, yaw, 0))
    forge.anim.play("Dying", clip, { loop = false, fade = 0, restart = true, speed = 60 })
end
function R.rests() return rests end
local function updateRests(dt, pp)
    if laying then
        laying.t = laying.t + dt
        if laying.t > 0.2 then
            local parts = {}
            for i, p in ipairs(UNIT_PARTS or {}) do
                local q = { name = "Rest " .. bodies .. "." .. i }
                for k, v in pairs(p) do q[k] = v end
                parts[i] = q
            end
            local names = forge.mob.burst("Dying", parts, none, true)
            forge.scene.setPosition("Dying", AWAY)
            for _, n in ipairs(names) do forge.scene.setEmissive(n, vec3(-9, -9, -9)) end -- (no light in it any more)
            rests[#rests + 1] = { at = laying.at, parts = names, kicked = {} }
            if #rests > KEEP then clearRest(table.remove(rests, 1)) end
            laying = nil
        end
    end
    local v = forge.player.velocity()
    local fast = math.sqrt(v.x * v.x + v.z * v.z)
    for _, r in ipairs(rests) do
        if (r.at - pp):length() < 14.0 then
            for i, n in ipairs(r.parts) do
                r.kicked[i] = (r.kicked[i] or 0) - dt
                if r.kicked[i] <= 0 and forge.scene.exists(n) then
                    local p = forge.scene.getPosition(n)
                    local dx, dy, dz = p.x - pp.x, p.y - (pp.y - 0.9), p.z - pp.z
                    local l = math.sqrt(dx * dx + dz * dz)
                    if l < 0.62 and dy > -0.4 and dy < 1.2 and fast > 0.6 then
                        r.kicked[i] = 0.35
                        l = math.max(l, 0.05)
                        local id = forge.scene.bodyId(n)
                        if id ~= 0 then
                            local k = 0.6 + 0.35 * fast
                            forge.physics.kick(id, vec3(v.x * 0.75 + dx / l * k, 1.0 + 0.25 * fast, v.z * 0.75 + dz / l * k))
                            if (R.clunk or 0) < now() then
                                R.clunk = now() + 0.16
                                forge.audio.play_at("assets/sounds/clunk.wav", p, 0.35, 1.3 + 0.5 * math.random())
                            end
                        end
                    end
                end
            end
        end
    end
end
function R.reset() -- a new run
    for _, r in ipairs(rests) do clearRest(r) end
    rests, laying = {}, nil
    REBORN_MEM = { all = 0, here = {} }
    WORDS.reset()
end

-- Where the body is, which clip, which way: a, clip, yaw.
local function lay(how, c, from, level)
    local feet = vec3(from.x, from.y - 0.95, from.z)
    if how == "water" then return vec3(from.x, (level or from.y) - 0.95, from.z), c.clip, 0 end
    if how == "lava" then return vec3(from.x, -1.45, from.z), c.clip, 0 end
    if how == "void" then return feet, c.clip, 0 end
    local id, far = forge.physics.raycast(vec3(from.x, from.y - 0.2, from.z), vec3(0, -1, 0), 4.0)
    if far then feet.y = from.y - 0.2 - far end
    if how == "hit" then
        local name = id and forge.scene.bodyName(id) or ""
        if name:find("^Shaft Walk") then -- the clip is made for that strip, along x
            feet.z = forge.scene.getPosition(name).z
            return feet, "Hit", bodies % 2 * 180
        end
        return feet, "HitFlat", bodies * 97 % 360
    end
    return feet, c.clip, bodies * 97 % 360 -- (broken by a machine: where it stood)
end

local function viewFrom(at, c, from) -- a side with nothing in the way; best the one we were looking from
    local look = forge.player.look()
    local start = math.atan(look and look.x or 0, look and look.z or 1) + math.pi
    local heart = vec3(at.x, at.y + 0.9, at.z)
    local best, room = nil, -1
    local pit = nil -- the shafts' walls are pictures only: stay inside by the numbers
    for _, r in ipairs(FACILITY_PITS or {}) do
        if at.x > r[1] and at.x < r[2] and at.z > r[3] and at.z < r[4] then pit = r end
    end
    local function upTo(p, d, lo, hi) -- how far one can go from p before leaving lo..hi
        return math.abs(d) < 0.01 and 99.0 or math.max(((d > 0 and hi or lo) - p) / d, 0.0)
    end
    for i = 0, 7 do
        local a = start + 0.6 + (i % 2 == 0 and 1 or -1) * math.ceil(i / 2) * math.pi / 4
        local d = vec3(math.sin(a), 0.32, math.cos(a))
        local l = d:length()
        local _, hit = forge.physics.raycast(heart, d * (1 / l), c.far + 0.5)
        local free = math.min(hit and hit - 0.45 or c.far, c.far)
        if pit then free = math.min(free, upTo(at.x, d.x, pit[1] + 1.0, pit[2] - 1.0), upTo(at.z, d.z, pit[3] + 1.0, pit[4] - 1.0)) end
        if free > room + 0.2 then best, room = vec3(d.x, 0, d.z), free end
    end
    room = math.max(room, 1.0)
    return vec3(at.x + best.x * room, at.y + 0.6 + c.high * room / c.far, at.z + best.z * room)
end

local function sparks(at, n, colour, spread)
    local s = spread or 0.4
    forge.fx.burst(vec3(at.x + (math.random() - 0.5) * s, at.y + math.random() * s, at.z + (math.random() - 0.5) * s), n, colour)
end

-- Waking in a tube: a function of 0..1. Eyes open, the glass goes, two steps to where one stands.
function R.waking(tube, to, ahead, light)
    local n, T, r = "Tube " .. tube.key, tube.at, math.rad(tube.yaw)
    local fx, fz = -math.sin(r), -math.cos(r)
    return function(k)
        forge.scene.setPosition(n .. " Body", vec3(T.x, -60, T.z))
        forge.scene.setEmissive(n .. " Ring", tube.ring + light * (0.55 * (1 - 0.6 * k)))
        forge.render.light("mind", vec3(T.x + fx * 0.2, T.y + 2.1, T.z + fz * 0.2), light * (1 - ease(k)), 4.0)
        forge.scene.setPosition(n .. " Glass", vec3(T.x, T.y - 2.42 * ease((k - 0.08) / 0.4), T.z))
        local inside, step = vec3(T.x + fx * 0.05, T.y + 1.6, T.z + fz * 0.05), vec3(T.x + fx, T.y + 1.55, T.z + fz)
        local stand = vec3(to.x, to.y + 0.65, to.z)
        local cam = k < 0.62 and mix(inside, step, ease((k - 0.30) / 0.45)) or mix(step, stand, ease((k - 0.62) / 0.38))
        local out1 = vec3(cam.x + fx * 6, T.y + 1.45, cam.z + fz * 6)
        forge.camera.shot(cam, mix(out1, stand + ahead * 6, ease((k - 0.55) / 0.45)), 60)
        forge.hud.set_lids(ease((k - 0.02) / 0.16))
    end
end
function R.woken(tube) -- the tube afterwards, until the next body stands in it
    local n, T = "Tube " .. tube.key, tube.at
    forge.hud.set_lids(1.0)
    forge.render.clear_light("mind")
    forge.scene.setPosition(n .. " Glass", vec3(T.x, T.y - 2.42, T.z))
    forge.scene.setPosition(n .. " Body", vec3(T.x, -60, T.z))
    tube.back = 14.0
end
function R.setRing(key, colour)
    local t = R.tubes[key]
    t.ring = colour
    if t.back <= 0 then forge.scene.setEmissive("Tube " .. key .. " Ring", colour) end
end

-- ---- dying --------------------------------------------------------------------------------------
-- from: where the body was. to: where the player stands again. o: { cp = the last checkpoint, fate =, lost = } (PACK.died)
function R.die(how, from, to, tube, level, o)
    local c = CAUSES[how]
    if not c or not tube or CINEMA.active then return false end
    local land = LAND and LAND.at(from)
    local place = LAND.placeOf(from)
    local free = SURFACE and SURFACE.mem and SURFACE.mem().transmitted
    local light = free and vec3(2.0, 5.5, 14.0) or vec3(12.0, 5.2, 0.9)
    local soon = now() - lastDeath < 75.0 -- a moment ago already: shorter
    lastDeath = now()
    o = o or {}
    local facts = R.facts({ how = how, from = from, place = place, cp = o.cp, fate = o.fate, lost = o.lost, free = free == true })
    bodies = 30 + facts.all
    R.lastFacts = facts
    local shown = c.clip and forge.scene.exists("Dying")
    local dies = shown and c.secs or 0.5            -- until the picture is gone
    local rides = CABLE and (soon and 1.35 or 2.7) or 0.4
    local wakes, out = dies + rides, dies + rides + 1.6

    local at, clip, yaw, eye
    if shown then
        at, clip, yaw = lay(how, c, from, level)
        eye = viewFrom(at, c, from)
        forge.scene.setPosition("Dying", at)
        forge.scene.setRotation("Dying", vec3(0, yaw, 0))
        forge.scene.setEmissive("Dying", none)
        forge.anim.play("Dying", clip, { loop = false, fade = 0, restart = true })
    end
    local r = math.rad(tube.yaw)
    local fx, fz = -math.sin(r), -math.cos(r) -- which way it faces
    local T = tube.at
    -- where one looks in the end, and the player with it: ahead, at the dam back to where it happened
    local ahead = vec3(0, 0, -1)
    if place == "dam" or land then
        local d = vec3(from.x - to.x, 0, from.z - to.z)
        if d:length() > 1.0 then ahead = d * (1 / d:length()) end
    end
    forge.player.set_yaw(math.deg(math.atan(ahead.x, -ahead.z)), 0)

    R.last = { how = how, clip = clip, tube = tube.key, at = at, secs = out }
    forge.log("reborn: " .. how .. " (" .. (clip or "no picture") .. ") -> tube " .. tube.key)
    local struck, hissed, arcs, riding = false, false, 0.0, false
    local function heart(t) -- the middle of what is left; in the void it goes on falling, slower and slower
        local sink = 0.0
        if how == "void" then sink = (place == "vault" and 1.2 or 3.0) * (1 - math.exp(-1.6 * t)) end -- (the shafts' first mist lies at -10.8)
        if how == "water" and t > c.off then sink = 1.5 * ease((t - c.off) / 0.9) end
        return vec3(at.x, at.y - sink, at.z)
    end
    local function death(t, dt)
        local p = heart(t)
        forge.scene.setPosition("Dying", p)
        local on = 1 - ease((t - c.dim) / 0.35) -- its own light
        if not struck and t >= c.key then
            struck = true
            if how == "hit" then
                forge.camera.shake(0.8)
                forge.audio.play("assets/sounds/impact_hard.wav", 1.0, 0.6)
                forge.audio.play("assets/sounds/clunk.wav", 0.9, 0.5)
                sparks(vec3(p.x, p.y + 0.3, p.z), 46, vec3(7, 4.2, 1.6))
            elseif how == "void" then
                forge.camera.shake(0.35)
                forge.audio.play("assets/sounds/shatter.wav", 1.0, 0.75)
                sparks(vec3(p.x, p.y + 0.9, p.z), 60, free and ARC or vec3(9, 5, 1.2))
            elseif how == "lava" then
                forge.audio.play("assets/sounds/door_hiss.wav", 1.0, 0.5)
            else
                forge.camera.shake(0.4)
                forge.audio.play("assets/sounds/zap.wav", 1.0, 0.8)
            end
        end
        if how == "lava" then
            local heat = ease(t / 1.6)
            forge.scene.setEmissive("Dying", vec3(0.42, 0.10, 0.008) * heat)
            forge.render.light("dying", vec3(p.x, p.y + 0.5, p.z), vec3(16, 5.5, 0.9) * (0.7 + 0.3 * math.sin(t * 23)), 6.5)
            if math.random() < 0.8 then sparks(vec3(p.x, p.y + 0.2 + 0.7 * t, p.z), 2, HOT, 0.8) end
        elseif c.off then
            arcs = arcs - dt
            if t < c.off and arcs <= 0 then
                arcs = 0.03 + math.random() * 0.13
                sparks(vec3(p.x, p.y + 0.5, p.z), 9, ARC, 1.0)
                if math.random() < 0.35 then forge.audio.play("assets/sounds/zap.wav", 0.5, 1.0 + math.random() * 0.6) end
            end
            local k = t < c.off and (math.random() < 0.6 and 1.0 or 0.15) or 0.0
            forge.scene.setEmissive("Dying", vec3(0.010, 0.026, 0.085) * k + vec3(-9, -9, -9) * (1 - on))
            forge.render.light("dying", vec3(p.x + 0.3, p.y + 1.2, p.z), ARC * (1.6 * k), 7.5)
            if how == "scorch" and t > 1.35 then -- it lies on its face by now: the ground heats it through
                local heat = ease((t - 1.35) / 1.5)
                if t > 1.6 then forge.scene.setEmissive("Dying", vec3(0.42, 0.10, 0.008) * ease((t - 1.6) / 1.2)) end
                forge.render.light("dying", vec3(p.x, p.y + 0.35, p.z), vec3(17, 5.6, 0.9) * heat * (0.75 + 0.25 * math.sin(t * 21)), 5.0)
                if math.random() < 0.5 * heat then sparks(vec3(p.x, p.y + 0.1, p.z), 2, HOT, 1.3) end
                if not hissed then hissed = true forge.audio.play("assets/sounds/door_hiss.wav", 1.0, 0.5) end
            end
        else
            local k = how == "void" and math.exp(-6 * math.abs(t - 0.8)) or 0.0
            forge.scene.setEmissive("Dying", vec3(-9, -9, -9) * (1 - on))
            -- (from the eye's side: down there nothing else shows what happens)
            local by = mix(vec3(p.x, p.y + 1.0, p.z), eye, 0.55)
            forge.render.light("dying", vec3(by.x, by.y + 0.7, by.z), (free and vec3(5, 8, 15) or vec3(15, 11, 6.5)) * ((how == "void" and 0.45 or 1.0) * (0.25 + 0.75 * on + 1.5 * k)), how == "void" and 5.0 or 9.0)
        end
        -- somebody holds this camera, and is startled
        local drift = eye + vec3(0, how == "void" and (p.y - at.y) * 0.92 or 0.10 * t, 0)
        forge.camera.shot(drift, vec3(p.x, p.y + (how == "void" and 0.95 or 0.65), p.z), 56 - 4 * t)
    end
    local wake = R.waking(tube, to, ahead, light)

    local scene = { bars = 0.0,
        shots = { { t = out, from = from, to = from, a = T } },
        cues = {
            { at = math.max(dies - 0.45, 0.02), fn = function(sk) if not sk then forge.audio.play("assets/sounds/power_down.wav", 0.8, 0.8) end end },
            { at = dies + 0.05, fn = function(sk)
                if sk then return end
                forge.audio.play("assets/sounds/whine_mid.wav", 0.5, free and 1.3 or 0.8)
                if free then forge.audio.play("assets/sounds/chirp_hint.wav", 0.7) end
                speak(facts)
            end },
            { at = wakes - 0.25, fn = function(sk) if not sk then forge.audio.play("assets/sounds/power_up.wav", 0.5, 0.9) end end },
            { at = wakes + 0.05, fn = function(sk) if not sk then forge.audio.play("assets/sounds/door_hiss.wav", 0.6, 1.0) end end },
        },
        frame = function(t, dt)
            local glitch = 0.0
            if t < dies then
                if shown then death(t, dt) else forge.camera.shot(vec3(from.x, from.y + 0.65, from.z), from + ahead * 4, 60) end
                glitch = ease((t - dies + 0.42) / 0.42)
            elseif t < wakes then
                riding = true
                local k = (t - dies) / rides
                glitch = 0.55 * (1 - ease(k / 0.10)) + 0.35 * ease((k - 0.95) / 0.05)
                if CABLE then CABLE.frame(k, free and "blue" or "amber", dt) else forge.hud.set_lids(0) end
                local things = facts.lost and (facts.fate == "gone" and "WHAT IT CARRIED   LOST" or "WHAT IT CARRIED   LEFT WHERE IT FELL") or ""
                forge.hud.set_console(k < 0.85 and { "BODY " .. bodies .. "   LOST", k > 0.22 and "MIND   IN THE LINE" or "", k > 0.40 and things or "" } or {})
            else
                if riding then
                    riding = false
                    if CABLE then CABLE.stop() end
                    forge.hud.set_console({})
                    forge.render.clear_light("dying")
                end
                R.sparkAt = free and vec3(T.x + fx * 2.4 - fz * 1.3, T.y + 2.2, T.z + fz * 2.4 + fx * 1.3) or nil
                wake((t - wakes) / (out - wakes))
                glitch = 0.25 * (1 - ease((t - wakes) / 0.3))
            end
            if forge.render.set_glitch then forge.render.set_glitch(glitch) end
        end,
        done = function()
            if CABLE then CABLE.stop() end
            if forge.render.set_glitch then forge.render.set_glitch(0.0) end
            forge.hud.set_console({})
            forge.render.clear_light("dying")
            R.sparkAt = nil
            if shown then
                forge.scene.setPosition("Dying", AWAY)
                if c.stays then R.leave(at, yaw, clip) end -- (what is left of it stays lying where it fell)
            end
            if free then tube.ring = BLUE end -- it is ours now
            if forge.body then forge.body.hide(false) end
            R.woken(tube)
            VAULT.autosave() -- (a new body: from here it goes on)
        end }
    if forge.body then forge.body.hide(true) forge.view.mood({}) end
    CINEMA.play(scene)
    scene.frame(0.0, 0.0) -- at once: the player stands elsewhere already, and one would see it for a frame
    return true
end

-- How far one fell, wherever it was: hull.lua says what it costs. (The vault's shafts kill by themselves.)
local top, last = nil, nil
local function falls(dt, pp)
    local jumped = last and (pp - last):length() > 3.0 + 40.0 * dt -- (somebody was put somewhere)
    last = pp
    if CINEMA.active or jumped or HOOK and HOOK.pulling() then top = nil return end
    if CAPSULE and CAPSULE.burst.t < 0.05 then top = pp.y end -- (the burst holds one against the fall)
    if not forge.player.grounded() then top = math.max(top or pp.y, pp.y) return end
    local fell = top and top - pp.y or 0.0
    top = nil
    if fell > 2.0 and HULL then HULL.fall(fell) end
end

function R.update(dt, pp)
    falls(dt, pp)
    updateRests(dt, pp)
    for key, t in pairs(R.tubes) do
        if t.back > 0 and not CINEMA.active then
            t.back = t.back - dt
            local n = "Tube " .. key
            local k = ease((3.0 - t.back) / 3.0) -- it comes up from below, then the glass
            if t.back < 3.0 then
                forge.scene.setPosition(n .. " Body", vec3(t.at.x, t.at.y + 0.16 - 2.3 * (1 - math.min(1, k * 1.8)), t.at.z))
                forge.scene.setPosition(n .. " Glass", vec3(t.at.x, t.at.y - 2.42 * (1 - math.max(0, k * 2.2 - 1.2)), t.at.z))
            end
            if t.back <= 0 then
                forge.scene.setPosition(n .. " Body", vec3(t.at.x, t.at.y + 0.16, t.at.z))
                forge.scene.setPosition(n .. " Glass", t.at)
                forge.scene.setEmissive(n .. " Ring", t.ring)
            end
        end
    end
end
