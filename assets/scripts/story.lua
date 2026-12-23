-- story.lua - the scenes the plot hangs on (ADR-039).
STORY = {}
local S = STORY
local AMBER = vec3(6.0, 2.7, 0.45)

-- ---- Behind the title: the first room, seen by someone who is not there. The world stands
-- still in the menus; only the camera moves, and SPARK's lamp breathes. ----
local titleT = 0.0
function S.title(dt)
    titleT = titleT + dt
    local a = 0.16 * math.sin(titleT * 0.11)
    local eye = vec3(3.1 + 0.5 * math.sin(titleT * 0.07), 0.62 + 0.10 * math.sin(titleT * 0.09), 5.6)
    forge.camera.shot(eye, vec3(-2.2 + 6 * a, 1.55, -6.0), 46)
end
function S.toTitle() -- from wherever the run stood: the first room, in its own light
    VOICE.clear(0.1)
    forge.player.teleport(vec3(0, 1, 5))
    if SURFACE and SURFACE.ownsMood() then SURFACE.leave() end
end
function S.sample() VOICE.clear(0.05) VOICE.say("r0.in", { p = 3 }) end -- first settings: how loud is she?

-- ---- Waking up: a voice in the dark, then eyes that open in three tries. ----
function S.wake()
    VOICE.reset()
    local p = forge.player.position()
    forge.player.set_yaw(0, 0)
    local stand = vec3(p.x, 1.55, p.z) -- where the eyes end up: the player's own
    local lie = vec3(p.x + 0.25, 0.42, p.z + 0.35)
    local up, ahead = vec3(p.x + 0.5, 4.2, p.z - 1.9), vec3(p.x, 1.55, p.z - 6.0)
    local talk = VOICE.length("r0.in")
    local open = { { 0, 0 }, { talk - 0.6, 0 }, { talk + 0.1, 0.16 }, { talk + 0.5, 0.0 }, { talk + 1.2, 0.0 },
                   { talk + 2.0, 0.42 }, { talk + 2.35, 0.08 }, { talk + 2.6, 0.10 }, { talk + 3.7, 1.0 } }
    forge.hud.set_lids(0.0)
    CINEMA.play({ bars = 0.0,
        shots = {
            { t = talk + 2.6, from = lie, to = vec3(lie.x, lie.y + 0.05, lie.z), a = up, b = up, fov = 66, fov2 = 62, sway = 0.006 },
            { t = 1.5, from = vec3(lie.x, lie.y + 0.05, lie.z), to = vec3(p.x + 0.1, 0.75, p.z + 0.2), a = up, b = vec3(p.x + 0.9, 0.9, p.z - 4), fov = 62, fov2 = 60, ease = true, sway = 0.006 },
            { t = 1.9, from = vec3(p.x + 0.1, 0.75, p.z + 0.2), to = stand, a = vec3(p.x + 0.9, 0.9, p.z - 4), b = ahead, fov = 60, fov2 = 60, ease = true, sway = 0.0 },
        },
        cues = {
            { at = 0.9, fn = function(skipped) if not skipped then VOICE.say("r0.in", { p = 3, once = true }) end end },
            { at = talk + 2.7, fn = function() forge.audio.play("assets/sounds/power_up.wav", 0.35, 0.7) end },
            { at = talk + 4.3, fn = function() forge.audio.play("assets/sounds/step.wav", 0.7, 0.8) end },
        },
        frame = function(t)
            local k = 1.0
            for i = 1, #open - 1 do
                local a, b = open[i], open[i + 1]
                if t >= a[1] and t < b[1] then
                    local u = (t - a[1]) / (b[1] - a[1])
                    k = a[2] + (b[2] - a[2]) * u * u * (3 - 2 * u)
                end
            end
            forge.hud.set_lids(k)
        end,
        done = function() VOICE.markSaid("r0.in") end })
end

-- ---- KEEPER leaves through the relay. Amber runs from the lift shaft to the tower, climbs
-- it, and goes east; the voice drops from sentence to sentence. ----
local ORBS = 14
local function orbs()
    if S.built then return end
    S.built = true
    for i = 1, ORBS do
        forge.scene.spawn("St Orb " .. i, vec3(400, -30, 0), vec3(0.34, 0.34, 0.34), vec3(0, 0, 0), "", false, "lamp")
        forge.scene.setEmissive("St Orb " .. i, AMBER)
    end
    forge.scene.spawn("St Beam", vec3(400, -30, 0), vec3(0.2, 0.2, 0.2), vec3(0, 0, 0), "", false)
    forge.scene.setEmissive("St Beam", vec3(9.0, 4.2, 0.7))
end
local PATH = { vec3(400, 0.35, 34), vec3(400.4, 0.35, 20), vec3(399.7, 0.35, 8), vec3(400, 0.5, -0.8), vec3(400, 12, -0.9),
               vec3(400, 24.8, -1.2), vec3(400, 31, -3) }
local function along(u) -- 0..1 over the whole path
    local lens, total = {}, 0.0
    for i = 1, #PATH - 1 do
        local a, b = PATH[i], PATH[i + 1]
        lens[i] = math.sqrt((b.x - a.x) ^ 2 + (b.y - a.y) ^ 2 + (b.z - a.z) ^ 2)
        total = total + lens[i]
    end
    local d = math.max(0, math.min(1, u)) * total
    for i = 1, #lens do
        if d <= lens[i] or i == #lens then
            local a, b, k = PATH[i], PATH[i + 1], math.min(d / lens[i], 1)
            return vec3(a.x + (b.x - a.x) * k, a.y + (b.y - a.y) * k, a.z + (b.z - a.z) * k)
        end
        d = d - lens[i]
    end
end

function S.towerAmber() -- what stays behind (also after loading)
    for i = 1, 4 do forge.scene.setEmissive("Srf Tower Strip " .. i, vec3(1.3, 0.55, 0.08)) end
    forge.scene.setEmissive("Srf Beacon", vec3(2.6, 1.1, 0.15))
    forge.render.light("srf_beacon", vec3(400, 31, -3), vec3(2.4, 1.1, 0.2), 10.0)
end

function S.escape()
    orbs()
    VOICE.clear(0.2)
    forge.render.set_view_distance(185.0) -- the dam's backs would show over the cliffs
    local L = VOICE.length
    local t1 = 0.7
    local t2 = t1 + L("k.1") + 0.25
    local t3 = t2 + L("k.2") + 0.25
    local t4 = t3 + L("k.3") + 0.35
    local stop = t4 + L("k.4") + 1.0
    local gone = t4 + 1.1 -- it leaves inside the last sentence
    forge.audio.play("assets/sounds/power_up.wav", 0.8, 0.55)
    CINEMA.play({ bars = 1.0,
        shots = {
            { t = t2, from = vec3(405.6, 1.7, 17.5), to = vec3(404.6, 1.1, 15.0), a = vec3(400, 0.9, 32), b = vec3(400, 0.9, 9.5), fov = 55, fov2 = 50, ease = true },
            { t = t3 - t2, from = vec3(405.5, 1.3, 6.5), to = vec3(406.5, 3.2, 7.5), a = vec3(400, 4, -3), b = vec3(400, 28, -3), fov = 58, fov2 = 46, ease = true },
            { t = t4 - t3, from = vec3(391, 31, 7), to = vec3(389, 34.5, 3), a = vec3(400, 29.5, -3), b = vec3(400, 31, -3), fov = 46, fov2 = 38 },
            { t = stop - t4, from = vec3(376, 27, 14), to = vec3(370, 31, 17), a = vec3(402, 31, -3), b = vec3(436, 36, -6), fov = 56, fov2 = 62, ease = true },
        },
        cues = {
            { at = t1, fn = function(sk) if not sk then VOICE.say("k.1", { p = 3 }) end end },
            { at = t2, fn = function(sk) if not sk then VOICE.say("k.2", { p = 3 }) forge.audio.play("assets/sounds/whine_low.wav", 0.5, 0.7) end end },
            { at = t3, fn = function(sk) if not sk then VOICE.say("k.3", { p = 3 }) forge.audio.play("assets/sounds/power_down.wav", 0.7, 0.6) end end },
            { at = t4, fn = function(sk) if not sk then VOICE.say("k.4", { p = 3 }) end end },
            { at = t3 - 0.2, always = true, fn = function(sk)
                S.towerAmber()
                if not sk then forge.fx.burst(vec3(400, 31, -3), 50, vec3(3.0, 1.4, 0.2)) end
            end },
            { at = gone, fn = function(sk)
                if sk then return end
                forge.audio.play("assets/sounds/gong.wav", 1.0, 0.45)
                forge.audio.play("assets/sounds/tesla_charge.wav", 0.8, 0.5)
                forge.fx.burst(vec3(400, 31, -3), 90, vec3(4.0, 1.8, 0.3))
            end },
        },
        frame = function(t)
            local head = t / (t3 - 0.3)
            for i = 1, ORBS do -- a string of lights, each a little behind the one before
                local u = head - (i - 1) * 0.022
                local at = (u > 0 and u < 1) and along(u) or vec3(400, -30, 0)
                local w = 0.22 * math.sin(t * 9 + i * 2.1)
                forge.scene.setPosition("St Orb " .. i, vec3(at.x + w, at.y + 0.12 * math.sin(t * 13 + i), at.z + 0.22 * math.cos(t * 8 + i)))
            end
            local at = along(math.min(head, 1))
            if head < 1 then forge.render.light("st_orb", at, vec3(7.0, 3.2, 0.6), 11.0) end
            if t > t3 - 0.2 then -- it gathers in the beacon, brighter with every breath
                local k = math.min((t - t3) / math.max(gone - t3, 0.1), 1.0)
                local b = (2.6 + 9.0 * math.max(k, 0)) * (0.8 + 0.2 * math.sin(t * 17))
                if t > gone + 0.5 then b = 1.6 end
                forge.scene.setEmissive("Srf Beacon", vec3(b, 0.45 * b, 0.07 * b))
                forge.render.light("st_orb", vec3(400, 31, -3), vec3(0.9 * b, 0.4 * b, 0.07 * b), 26.0)
            end
            if t > gone then -- a line of light over the mountains, to the dam
                local k = math.max(0, math.min((t - gone) / 0.12, 1.0, (gone + 1.7 - t) / 1.1))
                local w = 0.05 + 0.85 * k
                if k > 0 then
                    forge.scene.setPosition("St Beam", vec3(550, 38.0, -9.4))
                    forge.scene.setRotation("St Beam", vec3(0, 2.4, 2.7))
                    forge.scene.setScale("St Beam", vec3(300, w, w))
                else
                    forge.scene.setPosition("St Beam", vec3(400, -30, 0))
                end
            end
        end,
        done = function(skipped)
            for i = 1, ORBS do forge.scene.setPosition("St Orb " .. i, vec3(400, -30, 0)) end
            forge.scene.setPosition("St Beam", vec3(400, -30, 0))
            forge.render.clear_light("st_orb")
            forge.render.set_view_distance(SURFACE.viewDistance)
            S.towerAmber()
            if skipped then VOICE.clear(0.2) end
            forge.audio.play("assets/sounds/chirp_sad.wav", 0.6)
            VOICE.say("w.k1", { p = 3, after = 0.9 })
            VOICE.say("w.k2", { p = 3, after = 1.0 + L("w.k1") + 0.5 })
        end })
end
