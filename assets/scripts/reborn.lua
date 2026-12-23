-- reborn.lua - dying is not the end of UNIT-7, only of the body it is in (ADR-040).
--
-- In every room of the Vault, by the entry, stands a glass tube with a spare body; one stands
-- in the lift house for the whole valley. When we die the mind leaves as a point of light and
-- flies there: KEEPER carries it, amber, until it has left through the relay; after that SPARK
-- does, blue. The host's checkpoints stay what they are: the player is put on them at once, only
-- the eyes arrive later. REBORN.die(how, to) shows it (about 4 s, SPACE skips).
REBORN = { tubes = {} }
local R = REBORN
local none = vec3(0, 0, 0)
local HALF = 0.62 -- a tube is this much round

local function clear(x, y, z) -- nothing solid where a tube would stand?
    for _, d in ipairs({ vec3(1, 0, 0), vec3(-1, 0, 0), vec3(0, 0, 1), vec3(0, 0, -1) }) do
        local _, far = forge.physics.raycast(vec3(x, y + 1.0, z), d, HALF)
        if far and far < HALF then return false end
        _, far = forge.physics.raycast(vec3(x, y + 0.35, z), d, HALF)
        if far and far < HALF then return false end
    end
    return true
end

local function build(key, x, y, z, yaw)
    local t = { key = key, at = vec3(x, y, z), yaw = yaw, back = 0.0 }
    R.tubes[key] = t
    local n = "Tube " .. key
    local o = { yaw = yaw, draw_distance = 34 }
    forge.scene.spawn(n, t.at, vec3(1, 1, 1), none, "", false, "kit_pod", o)
    forge.scene.spawn(n .. " Ring", t.at, vec3(1, 1, 1), none, "metal_orange", false, "kit_pod_ring", { yaw = yaw, draw_distance = 34, shadow = false })
    forge.scene.spawn(n .. " Glass", t.at, vec3(1, 1, 1), none, "", false, "kit_pod_glass", { yaw = yaw, draw_distance = 34, shadow = false })
    forge.scene.spawn(n .. " Body", vec3(x, y + 0.16, z), vec3(1, 1, 1), none, "", false, "kit_unit", { draw_distance = 26 })
    forge.scene.setRotation(n .. " Body", vec3(0, yaw + 180, 0))
    forge.scene.spawn(n .. " Solid", vec3(x, y + 1.4, z), vec3(0.001, 0.001, 0.001), vec3(0.50, 1.4, 0.50), "metal", false)
    forge.scene.setEmissive(n .. " Ring", vec3(1.1, 0.46, 0.07))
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
    if SURFACE then build("valley", 396.78, 0.0, 33.55, -90) end
    forge.log("reborn: " .. made .. " tubes, none in rooms " .. table.concat(without, " "))
end

-- The tube the mind goes to: the room's own, or the valley's one.
local function tubeFor(cp)
    if R.tubes[cp] then return R.tubes[cp] end
    if cp > VAULT.facilityCps and forge.player.position().x < 560 then return R.tubes.valley end
    return nil
end

local dead = 0
local function mix(a, b, k) return vec3(a.x + (b.x - a.x) * k, a.y + (b.y - a.y) * k, a.z + (b.z - a.z) * k) end
local function ease(k) k = math.max(0, math.min(1, k)) return k * k * (3 - 2 * k) end

-- how: "fall", "zap" or "water". from: where the body was. to: where the player stands again.
function R.die(how, from, to, cp)
    local tube = tubeFor(cp)
    if not tube or CINEMA.active then return false end
    local free = SURFACE and SURFACE.mem and SURFACE.mem().transmitted
    local light = free and vec3(1.6, 5.2, 15.0) or vec3(15.0, 6.4, 1.0)
    local glow = free and vec3(2.0, 5.5, 14.0) or vec3(12.0, 5.2, 0.9)
    if not R.mote then
        R.mote = true
        forge.scene.spawn("Mind", vec3(0, -60, 0), vec3(0.16, 0.16, 0.16), none, "", false, nil, { shadow = false })
        for i = 1, 4 do forge.scene.spawn("Body " .. i, vec3(0, -60, 0), vec3(1, 1, 1), none, "", false, "kit_unit", { draw_distance = 40 }) end
    end
    forge.scene.setEmissive("Mind", light)
    -- the body stays where it fell (the four last ones do)
    dead = dead % 4 + 1
    local eye = vec3(from.x, math.max(from.y + 0.65, -3.4), from.z)
    local lies = how == "zap" or how == "fall" and from.y > -1.5
    if lies then
        forge.scene.setPosition("Body " .. dead, vec3(from.x, from.y > 0.4 and math.max(from.y - 0.78, 0.12) or math.max(from.y - 0.78, -1.42), from.z))
        forge.scene.setRotation("Body " .. dead, vec3(-88, (dead * 97) % 360, 0))
    end
    local n = "Tube " .. tube.key
    local r = math.rad(tube.yaw)
    local fx, fz = -math.sin(r), -math.cos(r) -- which way it faces
    local T = tube.at
    local head = vec3(T.x, T.y + 1.72, T.z)
    local front = vec3(T.x + fx * 2.6, T.y + 1.75, T.z + fz * 2.6)
    local gone, there, wakes = 0.75, 2.35, 2.75 -- out of the old body; in the tube; eyes
    local out = 4.35
    local up = math.min(eye.y + 1.7, T.y + 3.3)
    local function way(k) -- the mind: up, over, and down into the head of the new one
        local a, b = eye, head
        local p = mix(a, b, ease(k))
        p.y = p.y + math.sin(math.pi * math.min(k * 1.02, 1)) * (math.max(up, b.y + 0.7) - math.min(a.y, b.y)) * 0.55
        return p
    end
    local tilt = vec3(eye.x + 0.55, math.max(eye.y - 1.15, eye.y - 1.4), eye.z + 0.2)
    forge.audio.play(how == "zap" and "assets/sounds/zap.wav" or "assets/sounds/power_down.wav", 0.8, how == "zap" and 0.7 or 0.9)
    CINEMA.play({ bars = 0.0,
        shots = { { t = out, from = eye, to = eye, a = T } },
        cues = {
            { at = gone, fn = function(sk) if not sk then forge.audio.play("assets/sounds/whine_mid.wav", 0.5, free and 1.3 or 0.8) VOICE.fall(VOICE.clock or 0.0, true) end end },
            { at = there, fn = function(sk) if not sk then forge.audio.play("assets/sounds/power_up.wav", 0.5, 0.9) end end },
            { at = wakes + 0.05, fn = function(sk) if not sk then forge.audio.play("assets/sounds/door_hiss.wav", 0.6, 1.0) end end },
        },
        frame = function(t)
            local cam, look, lids, fov = eye, T, 1.0, 60
            if t < gone then -- it goes over sideways, and the sight fails
                local k = ease(t / gone)
                cam = mix(eye, tilt, k)
                look = vec3(eye.x + 1.5, eye.y - 2.5 * k, eye.z - 2.5)
                lids = math.max(0.0, 1 - 1.15 * k) * (math.sin(t * 60) > -0.4 and 1 or 0.55)
            elseif t < wakes then -- the mind is on its way, the eye behind it
                local k = (t - gone) / (there - gone)
                local m = way(math.min(k, 1))
                local late = way(math.max(0, k - 0.22))
                forge.scene.setPosition("Mind", k < 1 and m or vec3(0, -60, 0))
                forge.render.light("mind", m, glow, 6.5)
                if k < 1 and math.random() < 0.7 then forge.fx.burst(m, 2, vec3(light.x * 0.3, light.y * 0.3, light.z * 0.3)) end
                cam = mix(vec3(late.x, late.y + 0.35, late.z + 1.4 * (1 - k)), front, ease((k - 0.35) / 0.65))
                look = mix(m, head, ease((k - 0.5) / 0.5))
                lids = ease((t - gone) / 0.18)
                if t > there then lids = 1 - ease((t - there) / (wakes - there)) cam = mix(front, vec3(T.x + fx * 0.9, T.y + 1.7, T.z + fz * 0.9), ease((t - there) / (wakes - there))) look = head end
                local lit = ease((t - there + 0.25) / 0.3)
                forge.scene.setEmissive(n .. " Ring", vec3(1.1 + light.x * 0.5 * lit, 0.46 + light.y * 0.5 * lit, 0.07 + light.z * 0.5 * lit))
            else -- in there, eyes open, the glass goes, two steps
                local k = (t - wakes) / (out - wakes)
                forge.scene.setPosition(n .. " Body", vec3(T.x, -60, T.z))
                forge.scene.setPosition("Mind", vec3(0, -60, 0))
                forge.render.light("mind", vec3(T.x + fx * 0.2, T.y + 2.1, T.z + fz * 0.2), mix(glow, none, ease(k)), 4.0)
                forge.scene.setPosition(n .. " Glass", vec3(T.x, T.y - 2.42 * ease((k - 0.08) / 0.4), T.z))
                local inside, stand = vec3(T.x + fx * 0.05, T.y + 1.6, T.z + fz * 0.05), vec3(to.x, to.y + 0.05, to.z)
                local step = vec3(T.x + fx * 1.0, T.y + 1.55, T.z + fz * 1.0)
                local a = ease((k - 0.30) / 0.45)
                cam = k < 0.72 and mix(inside, step, a) or mix(step, stand, ease((k - 0.62) / 0.38))
                if k >= 0.62 then cam = mix(step, stand, ease((k - 0.62) / 0.38)) end
                look = mix(vec3(cam.x + fx * 6, T.y + 1.45, cam.z + fz * 6), vec3(stand.x, stand.y, stand.z - 6), ease((k - 0.55) / 0.45))
                lids = ease((k - 0.02) / 0.16)
            end
            forge.camera.shot(cam, look, fov)
            forge.hud.set_lids(lids)
        end,
        done = function()
            forge.hud.set_lids(1.0)
            forge.render.clear_light("mind")
            forge.scene.setPosition("Mind", vec3(0, -60, 0))
            forge.scene.setPosition(n .. " Glass", vec3(T.x, T.y - 2.42, T.z))
            forge.scene.setPosition(n .. " Body", vec3(T.x, -60, T.z))
            tube.back = 14.0 -- until the next body stands in it
        end })
    return true
end

function R.update(dt, pp)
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
                forge.scene.setEmissive(n .. " Ring", vec3(1.1, 0.46, 0.07))
            end
        end
    end
end
