-- capsule.lua - KEEPER's lock on the glass tubes, how it is broken, and what an open one does (ADR-045).
--
-- On the dam's crest: a case with the plan for the Strider and its drive coil, just before the place where
-- the crest has given way; the legs are needed there. In between, the tube by the stairs: KEEPER's lock
-- sits on its line. The line is cut beside it: a cell from the hoist holds the ends live, and SPARK can
-- get in. KEEPER throws him out once. An open capsule prints parts and keeps things in the line.
-- KEEPER asks one not to. Every time. (design: it counts on not being listened to; nothing here says so.)
CAPSULE = {}
local C = CAPSULE
local none, ONE = vec3(0, 0, 0), vec3(1, 1, 1)
local TUBE = "dam_crest"
C.LOCK = vec3(768.15, 9.0, -32.75)
C.SEAT = C.LOCK + vec3(0.32, 0.42, 0.0) -- the cradle beside it
C.CELL = vec3(786.4, 9.40, -32.55)
C.CASE = vec3(817.2, 9.0, -32.75)
C.GAP = { a = 822.0, b = 830.5 }
local CELL = "Spl Hoist Cell"

local function fresh() return { k = 0.0, thrown = false, lid = 0.0, said = {}, calm = 0.0 } end
CAPSULE_MEM = CAPSULE_MEM or fresh()
local function M() return CAPSULE_MEM end
local function say(id, p) if not M().said[id] then M().said[id] = true VOICE.say(id, { p = p or 3 }) end end
function C.free(key) return PACK.mem().free[key] == true end

VAULT.sockets[#VAULT.sockets + 1] = { id = "s_lock", name = "Tube Lock Seat", seat = C.SEAT, accepts = function(n) return n == CELL end, grabby = true, magnet = 0.9 }
VAULT.crates[#VAULT.crates + 1] = { name = CELL, pos = C.CELL }

function C.build()
    if C.built or not forge.scene.has_model("tube_lock") then return end
    C.built = true
    local function put(name, model, at, opts) forge.scene.spawn(name, at, ONE, none, "", false, model, opts or {}) end
    put("Tube Lock", "tube_lock", C.LOCK)
    put("Tube Lock Eye", "tube_lock_eye", C.LOCK, { shadow = false })
    forge.scene.spawn("Tube Lock Col", vec3(C.LOCK.x - 0.30, C.LOCK.y + 0.45, C.LOCK.z), vec3(0.001, 0.001, 0.001), vec3(0.24, 0.45, 0.24), "metal", false)
    forge.scene.spawn("Tube Lock Seat", vec3(C.SEAT.x, C.LOCK.y + 0.070, C.SEAT.z), vec3(0.44, 0.012, 0.44), none, "metal_orange", false)
    forge.scene.spawn(CELL, C.CELL, vec3(0.5, 0.7, 0.5), vec3(0.25, 0.35, 0.25), "metal_yellow", true, "battery", { lockRotation = true })
    forge.scene.setEmissive(CELL, vec3(0.3, 0.9, 1.6))
    put("Plan Case", "itm_case", C.CASE)
    put("Plan Case Lid", "itm_case_lid", C.CASE + vec3(0, 0.38, -0.30)) -- (its hinge)
    put("Plan Tube", "itm_plan", C.CASE, { shadow = false })
    put("Plan Coil", "itm_heart_legs", C.CASE, { shadow = false })
    put("Plan Coil Glow", "itm_heart_legs_glow", C.CASE, { shadow = false })
    forge.scene.spawn("Plan Case Col", vec3(C.CASE.x, C.CASE.y + 0.28, C.CASE.z), vec3(0.001, 0.001, 0.001), vec3(0.56, 0.28, 0.31), "metal", false)
    if forge.scene.has_model("unit_strider") then put("New Body", "unit_strider", vec3(0, -80, 0)) end
    if forge.scene.has_model("unit_drum") then put("New Body Drum", "unit_drum", vec3(0, -80, 0)) end
    put("Old Body", "kit_unit", vec3(0, -80, 0))
    Interact.add({ id = "plan_case", pos = vec3(C.CASE.x, C.CASE.y + 0.6, C.CASE.z), radius = 2.6, body = "Plan Case Col", prompt = "E  Open the case",
        enabled = function() return not PACK.mem().plans.strider end, use = C.openCase })
    for _, key in ipairs({ "dam_crest", "dam_w", "dam_e", "valley" }) do
        local t = REBORN.tubes[key]
        if t then
            Interact.add({ id = "capsule_" .. key, pos = vec3(t.at.x, t.at.y + 1.1, t.at.z), radius = 3.0, body = "Tube " .. key .. " Solid", prompt = "E  The capsule",
                enabled = function() return C.free(key) end, use = function() BOOK.opened(key) forge.hud.open_book("body") end })
        end
    end
    C.show()
end

local function dress() -- what is in the case, and the lid
    local open = PACK.mem().plans.strider
    M().lid = open and 1.0 or 0.0
    forge.scene.setRotation("Plan Case Lid", vec3(open and -105 or 0, 0, 0))
    for n, off in pairs({ ["Plan Tube"] = vec3(-0.155, 0.20, -0.02), ["Plan Coil"] = vec3(0.33, 0.19, 0.0), ["Plan Coil Glow"] = vec3(0.33, 0.19, 0.0) }) do
        forge.scene.setPosition(n, open and vec3(0, -80, 0) or C.CASE + off) -- in their places in the foam
    end
end
function C.show()
    if not C.built then return end
    dress()
    forge.scene.setEmissive("Tube Lock Eye", C.free(TUBE) and vec3(0.12, 0.4, 1.1) or vec3(5.0, 2.1, 0.3))
    for key in pairs(PACK.mem().free) do if REBORN.tubes[key] then REBORN.setRing(key, vec3(0.10, 0.34, 0.95)) end end
end
function C.openCase()
    local m = PACK.mem()
    m.plans.strider, m.hearts.coil = true, true
    M().opening = 0.0
    forge.audio.play_at("assets/sounds/door_hiss.wav", C.CASE, 0.8, 1.3)
    forge.log("capsule: plan and coil taken")
end

-- ---- the lock ------------------------------------------------------------------------------------
local function sparkIn() -- SPARK sits at the cut
    local d = VAULT.drone
    if not d.station then return false end
    local s = d.station
    if (forge.scene.getPosition(d.name) - s):length() > 0.6 then return false end -- (still on his way)
    return (s.x - C.LOCK.x) ^ 2 + (s.z - C.LOCK.z) ^ 2 < 3.2 and math.abs(s.y - C.LOCK.y - 0.8) < 1.9
end
function C.setFree() -- the lock on one line of the dam: its three tubes hang on it
    for _, key in ipairs({ "dam_crest", "dam_w", "dam_e" }) do PACK.mem().free[key] = true end
    C.show()
    forge.log("capsule: the lock is broken")
end
local function updateLock(dt, pp)
    local m = M()
    if C.free(TUBE) then return end
    local near = (pp - C.LOCK):length() < 9.0
    if near and PACK.mem().plans.strider then say("k.lock1", 2) end
    local live = VAULT.socketFilled("s_lock")
    local inside = live and sparkIn()
    m.k = inside and m.k + dt / 6.0 or math.max(m.k - dt / 4.0, 0.0)
    if live ~= m.live then
        m.live = live
        if live and near then forge.audio.play_at("assets/sounds/power_up.wav", C.LOCK, 0.7, 1.2) end
    end
    if inside then
        if math.random() < dt * 9 then forge.fx.burst(vec3(C.LOCK.x + 0.25, C.LOCK.y + 0.6, C.LOCK.z + 0.2), 4, math.random() < m.k and vec3(0.6, 1.8, 6.0) or vec3(6.0, 2.6, 0.4)) end
        if m.k > 0.55 and not m.thrown then -- it throws him out, once
            m.thrown, m.k = true, 0.25
            VAULT.drone.station = nil
            forge.camera.shake(0.4)
            forge.audio.play("assets/sounds/zap.wav", 0.9, 0.7)
            forge.audio.play("assets/sounds/chirp_sad.wav", 0.9)
            forge.fx.burst(vec3(C.LOCK.x, C.LOCK.y + 0.8, C.LOCK.z + 0.3), 50, vec3(9.0, 3.8, 0.5))
            forge.hud.toast("He was thrown out. Send him in again.", 4.0)
            say("k.lock2")
            forge.log("capsule: SPARK thrown out")
        elseif m.k >= 1.0 then
            C.setFree()
            VAULT.drone.station = nil
            forge.audio.play("assets/sounds/secret.wav", 0.9)
            forge.audio.play_at("assets/sounds/clunk.wav", C.LOCK, 1.0, 0.7)
            forge.hud.toast("The capsule is open", 4.0)
            M().after = 1.6
            VAULT.autosave()
        end
    end
    local wave = 0.75 + 0.25 * math.sin((m.calm + 0.0) * (3 + 14 * m.k))
    forge.scene.setEmissive("Tube Lock Eye", vec3(5.0 * (1 - m.k) + 0.4 * m.k, 2.1 * (1 - m.k) + 1.4 * m.k, 0.3 * (1 - m.k) + 5.0 * m.k) * wave)
    if live or m.k > 0 then REBORN.setRing(TUBE, vec3(0.9 * (live and 1 - m.k or 0), 0.38 * (live and 1 - m.k or 0), 0.95 * m.k) * wave) end
end

-- ---- stepping in: this body is set aside, another one is made ---------------------------------------
function C.stepIn(key, part)
    local t = REBORN.tubes[key]
    local T, r = t.at, math.rad(t.yaw)
    local fx, fz = -math.sin(r), -math.cos(r)
    local new = part == "drum" and "New Body Drum" or part and "New Body" or "Old Body"
    if not forge.scene.exists(new) then new = "Old Body" end
    local n, to = "Tube " .. key, t.stand
    local pp = forge.player.position()
    local e, look = vec3(pp.x, pp.y + 0.65, pp.z), forge.player.look()
    if forge.player.holding() then forge.player.drop() end
    forge.player.teleport(to)
    local ahead = key == "dam_crest" and vec3(1, 0, 0) or vec3(fx, 0, fz) -- (along the crest: that is where they are needed)
    forge.player.set_yaw(math.deg(math.atan(ahead.x, -ahead.z)), 0)
    local shut, made, out = 1.3, 5.2, 7.0
    local side = vec3(T.x + fx * 3.0 - fz * 1.0, T.y + 1.15, T.z + fz * 3.0 + fx * 1.0)
    local wake = REBORN.waking(t, to, ahead, vec3(2.0, 5.5, 14.0))
    forge.scene.setRotation(new, vec3(0, t.yaw + 180, 0))
    local scene = { bars = 0.55, shots = { { t = out, from = e, to = e, a = T } },
        cues = {
            { at = 0.1, fn = function(sk) if not sk then forge.audio.play("assets/sounds/door_hiss.wav", 0.8, 0.9) end end },
            { at = shut - 0.2, fn = function(sk) if not sk then forge.audio.play("assets/sounds/whine_low.wav", 0.6, 0.8) end end },
            { at = 2.0, fn = function(sk) if not sk then forge.audio.play("assets/sounds/lift_groan.wav", 0.35, 1.5) end end },
            { at = made - 0.7, fn = function(sk) if not sk then forge.audio.play("assets/sounds/power_up.wav", 0.7, 0.8) end end },
            { at = made + 0.1, fn = function(sk) if not sk then forge.audio.play("assets/sounds/door_hiss.wav", 0.7, 1.0) end end },
        },
        frame = function(s)
            if s < shut then -- one goes in; the eyes close
                local k = math.min(s / shut, 1)
                k = k * k * (3 - 2 * k)
                local inside = vec3(T.x + fx * 0.15, T.y + 1.6, T.z + fz * 0.15)
                forge.camera.shot(e + (inside - e) * k, (e + (look or vec3(0, 0, -1)) * 3) * (1 - k) + vec3(T.x - fx * 2, T.y + 1.5, T.z - fz * 2) * k, 60)
                forge.hud.set_lids(1 - math.max(0, (k - 0.6) / 0.4))
            elseif s < made then -- seen from outside: it is made from the feet up
                local k = (s - shut) / (made - shut)
                local up = math.min(k / 0.75, 1)
                up = up * up * (3 - 2 * up)
                forge.hud.set_lids(math.min((s - shut) / 0.35, (made - s) / 0.25, 1))
                forge.scene.setPosition(n .. " Body", vec3(T.x, -60, T.z))
                forge.scene.setPosition(n .. " Glass", T)
                forge.scene.setPosition(new, vec3(T.x, T.y + 0.16 - 2.2 * (1 - up), T.z))
                forge.render.light("capsule", vec3(T.x + fx * 0.75, T.y + 0.3 + 1.9 * up, T.z + fz * 0.75), vec3(5, 11, 24) * (0.5 + 0.5 * math.sin(s * 31) ^ 2) * (1 - 0.6 * k), 5.5)
                if math.random() < 0.6 and up < 1 then forge.fx.burst(vec3(T.x + (math.random() - 0.5) * 0.7, T.y + 0.25, T.z + (math.random() - 0.5) * 0.7), 2, vec3(1.0, 2.6, 6.5)) end
                local a = 0.5 * k
                forge.camera.shot(vec3(side.x + a * fz, side.y - 0.55 + 0.35 * up, side.z - a * fx), vec3(T.x, T.y + 0.45 + 0.42 * up, T.z), 48)
            else
                forge.scene.setPosition(new, vec3(0, -80, 0))
                forge.render.clear_light("capsule")
                wake((s - made) / (out - made))
            end
        end,
        done = function()
            forge.scene.setPosition(new, vec3(0, -80, 0))
            forge.render.clear_light("capsule")
            REBORN.woken(t)
            if part == "strider" then say("k.legs") end
            VAULT.autosave()
        end }
    CINEMA.play(scene)
    scene.frame(0.0)
    forge.log("capsule: stepped in (" .. (part or "plain") .. ")")
end

-- ---- the Strider: one short burst, on the ground or once in the air ----------------------------------
local burst = { t = 1.0, cool = 0.0, air = false, dir = vec3(0, 0, -1) }
C.burst = burst
function C.dash(dir) -- also for tests
    if not PACK.wears("strider") or burst.cool > 0 or burst.air or CINEMA.active then return false end
    local l = forge.player.look()
    local v = forge.player.velocity()
    local h = math.sqrt(v.x * v.x + v.z * v.z)
    dir = dir or (h > 1.0 and vec3(v.x / h, 0, v.z / h)) or vec3(l.x, 0, l.z)
    local d = math.max(dir:length(), 0.01)
    burst.dir, burst.t, burst.cool = dir * (1 / d), 0.0, 0.9
    burst.air = not forge.player.grounded()
    burst.count = (burst.count or 0) + 1
    forge.audio.play("assets/sounds/throw.wav", 0.8, 0.6)
    forge.audio.play("assets/sounds/whine_high.wav", 0.25, 1.4)
    forge.camera.shake(0.10)
    return true
end
local LASTS = 0.30
local function updateBurst(dt, pp)
    burst.cool = burst.cool - dt
    if forge.player.grounded() and burst.t > LASTS then burst.air = false end
    if forge.input.pressed("c") and not (COMBAT and COMBAT.owns()) then C.dash() end
    if burst.t <= LASTS then
        burst.t = burst.t + dt
        local k = 1 - 0.35 * burst.t / LASTS
        local v = forge.player.velocity()
        -- (a push lasts one frame; upward it holds one against the fall)
        forge.player.push(burst.dir * (13.0 * k) + vec3(0, math.max(-v.y, 0.0) * 0.92, 0))
        if math.random() < 0.8 then forge.fx.burst(vec3(pp.x - burst.dir.x * 0.4, pp.y - 0.7, pp.z - burst.dir.z * 0.4), 3, vec3(5.0, 2.2, 0.35)) end
    end
end

function C.hint() -- on the crest, in place of the dam's own line
    local m = PACK.mem()
    if not C.built or m.legs == "strider" and forge.player.position().x > C.GAP.b then return nil end
    if not m.plans.strider then return "The crest has given way. Too far to jump" end
    if m.legs == "strider" then return "Across: jump, then the burst" end
    if m.made.strider or C.free(TUBE) then return "The capsule by the stairs is open" end
    return "A plan for legs. The capsule by the stairs could print them, but it is locked"
end

function C.update(dt, pp)
    if not C.built then return end
    local m = M()
    m.calm = m.calm + dt
    updateBurst(dt, pp)
    if pp.x < 700 then return end
    if m.opening then -- the lid, then one takes what is in it
        m.opening = m.opening + dt
        local k = math.min(m.opening / 0.9, 1)
        forge.scene.setRotation("Plan Case Lid", vec3(-105 * k * k * (3 - 2 * k), 0, 0))
        if m.opening > 1.7 then
            m.opening = nil
            dress()
            forge.audio.play("assets/sounds/pickup.wav", 1.0, 0.8)
            forge.hud.toast("A plan: STRIDER.   A drive coil.", 4.5)
            say("k.plan")
            VAULT.autosave()
        end
    end
    if not PACK.mem().plans.strider then
        forge.scene.setEmissive("Plan Coil Glow", vec3(4.0, 1.7, 0.25) * (0.7 + 0.3 * math.sin(m.calm * 2.1)))
    end
    updateLock(dt, pp)
    if m.after then m.after = m.after - dt if m.after <= 0 then m.after = nil say("k.lock3") end end
    if pp.y > 8.0 and pp.z < -28 then
        if pp.x > 812 and pp.x < C.GAP.a and not PACK.mem().plans.strider then say("k.gap", 2) end
        if pp.x > C.GAP.b + 1.5 and PACK.wears("strider") and forge.player.grounded() then say("k.cross") end
    end
end
function C.reset()
    CAPSULE_MEM = fresh()
    burst.t, burst.cool, burst.air = 1.0, 0.0, false
    if C.built then
        VAULT.sendHome({ name = CELL, pos = C.CELL })
        for _, key in ipairs({ "dam_crest", "dam_w", "dam_e" }) do REBORN.setRing(key, none) end
        C.show()
    end
end
-- An old save that is past the crest already: whoever has met Bram has crossed somehow.
function C.resume()
    local m = PACK.mem()
    if Missions.status("signal") > 0 then m.map = true end
    if Missions.status("crossing") == 2 and not m.made.strider then
        m.plans.strider, m.hearts.coil, m.made.strider, m.legs = true, true, true, "strider"
        C.setFree()
    end
    C.show()
end
