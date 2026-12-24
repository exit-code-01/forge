-- wood_home.lua - the end of the cable line (ADR-048): the cabin's last metres in the night, the hall's doors, and
-- the chair by the stove where an hour goes by and the game is kept. After wood_life.lua, whose hooks it wraps.
local W = WOOD
local D = WOOD_DATA
local S = D.places.station
local none, ONE, AWAY = vec3(0, 0, 0), vec3(1, 1, 1), vec3(0, -80, 0)
local function M() return W.mem() end
local function ground(dx, dz, up) local x, z = S.x + dx, S.z + dz return vec3(x, (forge.world.height(x, z) or S.y) + (up or 0), z) end
local function sound(f, v, p) forge.audio.play("assets/sounds/" .. f .. ".wav", v or 1, p or 1) end
local function smooth(a, b, x) local k = math.max(0, math.min(1, (x - a) / (b - a))) return k * k * (3 - 2 * k) end
local function mix(a, b, k) return a + (b - a) * k end

-- ---- which hour it is ------------------------------------------------------------------------------------
local NEXT = { night = "morning", morning = "evening", evening = "night" }
function W.hour() return M().hour or "morning" end
function W.dim() return W.hour() ~= "morning" end -- lamps are lit

-- ---- the hall's doors: north two leaves on a rail, south two wings on hinges. E opens them; they fall shut again
-- when nobody is about. -----------------------------------------------------------------------------------------
local H = nil -- the hall's middle on its ground
local doors = { north = { k = 0.0, want = 0.0, at = vec3(0, 0, -4.5) }, south = { k = 0.0, want = 0.0, at = vec3(3.0, 0, 4.5) } }
W.DOORS = doors
local function solid(name, at, half, yaw)
    if not forge.scene.exists(name) then forge.scene.spawn(name, at, vec3(0.001, 0.001, 0.001), half, "metal", false, nil, { kinematic = true, shadow = false }) end
    forge.scene.setPosition(name, at)
    forge.scene.setRotation(name, vec3(0, yaw or 0, 0))
end
local function setDoors()
    if not H then return end
    local k = doors.north.k
    for i, s in ipairs({ -1, 1 }) do
        local x = s * mix(0.835, 2.34, k)
        forge.scene.setPosition("Wood Hall Leaf " .. i, H + vec3(x, 0, -4.64))
        solid("Wood Hall Leaf Col " .. i, H + vec3(x, 1.45, -4.64), vec3(0.83, 1.35, 0.06))
    end
    k = doors.south.k
    for i, s in ipairs({ 1, -1 }) do -- the west wing, the east one; both swing in
        local hinge, yaw = H + vec3(3.0 - s * 1.18, 0, 4.48), s > 0 and 100 * k or 180 - 100 * k
        forge.scene.setPosition("Wood Hall Wing " .. i, hinge)
        forge.scene.setRotation("Wood Hall Wing " .. i, vec3(0, yaw, 0))
        local r = math.rad(yaw)
        local mid = hinge + vec3(0.59 * math.cos(r), 1.3, -0.59 * math.sin(r))
        solid("Wood Hall Wing Col " .. i, (k == 0 or k == 1) and mid or AWAY, vec3(0.59, 1.2, 0.05), yaw) -- (it pushes nobody while it swings)
    end
end
function W.openDoor(id)
    local d = doors[id]
    if d.want == 1 then return end
    d.want, d.alone = 1.0, 0.0
    sound(id == "north" and "door_roll" or "door_hiss", id == "north" and 0.8 or 0.35, id == "north" and 1.0 or 0.6)
    sound("clunk", 0.45, 1.3)
    forge.body.play({ clip = "Interact", over = true })
end
local function updateDoors(dt, pp)
    local moved = false
    local far = (pp - H):length() > 13.0
    for id, d in pairs(doors) do
        d.alone = far and (d.alone or 0) + dt or 0.0
        if d.want == 1 and d.alone > 3.0 and not W.coming then d.want = 0.0 end
        if d.k ~= d.want then
            local step = dt / (id == "north" and 1.5 or 0.9)
            d.k = d.want > d.k and math.min(d.want, d.k + step) or math.max(d.want, d.k - step)
            moved = true
            if d.k == d.want and d.want == 0 then forge.audio.play_at("assets/sounds/clunk.wav", H + d.at, 0.5, 0.9) end
        end
    end
    if moved then setDoors() end
end
local dress = W.dress
function W.dress()
    dress()
    H = ground(0, -5)
    if not forge.scene.has_model("wood_hall_leaf") then return end
    for i = 1, 2 do
        forge.scene.spawn("Wood Hall Leaf " .. i, H, ONE, none, "", false, "wood_hall_leaf", { draw_distance = 260 })
        forge.scene.spawn("Wood Hall Wing " .. i, H, ONE, none, "", false, "wood_hall_door", { draw_distance = 260 })
    end
    for id, d in pairs(doors) do
        Interact.add({ id = "w_door_" .. id, pos = H + d.at + vec3(0, 1.3, 0), radius = 2.7, prompt = "E  Open", enabled = function() return LAND.id() == "wood" and d.want == 0 and not W.coming end,
            use = function() W.openDoor(id) end })
    end
    forge.scene.spawn("Wood Station Lamp", vec3(S.x + 0.55, S.y + 6.37, S.z + 8.7), ONE, none, "", false, "end_lamp", { yaw = 180, shadow = false })
    setDoors()
end

-- ---- light where people are ---------------------------------------------------------------------------------------
local lit = nil
local function lights(pp)
    local dim = W.dim()
    local within = math.abs(pp.x - H.x) < 6.2 and math.abs(pp.z - H.z) < 4.6 -- (from inside one looks out into the dark)
    local state = dim and (within and "in" or "out") or "day"
    if state ~= lit then
        lit = state
        forge.scene.setEmissive("Wood Hall Glass", state == "out" and vec3(0.40, 0.21, 0.07) or none)
        if not dim then for _, n in ipairs({ "wood_hall", "wood_platform", "wood_unit" }) do forge.render.clear_light(n) end end
    end
    if not dim then return end
    forge.render.light("wood_hall", H + vec3(0, 3.0, 0), vec3(9.0, 5.8, 2.7), 9.5)
    forge.render.light("wood_platform", vec3(S.x + 0.55, S.y + 5.3, S.z + 8.7), vec3(13.0, 8.4, 4.0), 10.5)
    if W.hour() == "night" then -- what one's own eyes give
        local _, d = forge.player.look()
        forge.render.light("wood_unit", pp + vec3(d.x * 1.4, 0.75, d.z * 1.4), vec3(1.5, 1.65, 1.9), 8.5)
    else forge.render.clear_light("wood_unit") end
end

-- ---- coming in: the same cabin, the last stretch, the door ------------------------------------------------------------
-- o as ENDING.hang wants it: the pier stands six metres south of the hall's place, turned round.
local LONG = 52.0
local function pier() return vec3(S.x, S.y, S.z + 6.0) end
function W.lineTop(f) return W.cableAt("station", f + 0.5) - S.y end -- the cable over the pier at f (its wheel is at -0.5)
local function hang(c, dt)
    local f = ENDING.CAB.f + c.s
    c.at = ENDING.hang(pier(), 180.0, f, W.lineTop(f), c.ptch, c.roll, c.door, 0.8)
end
function W.comeIn(offset) -- offset: where in the cabin one stands (x, height, along)
    W.build()
    if not (ENDING and ENDING.hang) then return W.arrive() end
    local look = select(2, forge.player.look())
    forge.scene.setPosition("Wood Cabin", AWAY) forge.scene.setPosition("Wood Cabin Glass", AWAY)
    doors.south.k, doors.south.want, doors.north.k, doors.north.want = 0.0, 0.0, 0.0, 0.0
    setDoors()
    offset = offset or vec3(0, 0.95, 0)
    local c = { s = LONG, v = 6.2, t = 0.0, door = 0.0, ptch = 1.0, ptchV = 0.0, roll = 0.6, rollV = 0.0 }
    W.coming = c
    hang(c, 0)
    -- (turned about with the cabin: what was in front of one still is)
    forge.player.teleport(c.at(math.max(-0.6, math.min(0.6, -offset.x)), math.max(0.95, math.min(1.3, offset.y)), math.max(-0.7, math.min(0.9, -offset.z))))
    forge.player.set_yaw(look and math.deg(math.atan(look.x, -look.z)) + 24.0 or 0, 0)
    forge.hud.set_fade(1.0)
    W.fade = nil
    PACK.mem().map = true
end
local function updateComing(dt, pp)
    local c = W.coming
    c.t = c.t + dt
    if not c.stopped then
        local want = math.min(6.2, math.sqrt(2 * 0.52 * math.max(c.s, 0)) + 0.10)
        local a = math.max(-1.1, math.min(0.6, (want - c.v) / math.max(dt, 0.001)))
        c.v = c.v + a * dt
        c.s = c.s - c.v * dt
        c.ptchV = c.ptchV + (-2.9 * c.ptch - 0.42 * c.ptchV - a * 3.0 + 0.10 * math.sin(c.t * 0.9)) * dt
        c.rollV = c.rollV + (-2.9 * c.roll - 0.42 * c.rollV + 0.35 * math.sin(c.t * 0.8)) * dt
        c.ptch, c.roll = c.ptch + c.ptchV * dt, c.roll + c.rollV * dt
        if not c.pylon and c.s + 4.4 < 42.0 then -- over the first pylon's wheels
            c.pylon = true
            c.ptchV, c.rollV = c.ptchV + 2.4, c.rollV + 2.0
            sound("clunk", 0.8, 0.6)
            forge.camera.shake(0.10)
        end
        if c.s <= 0.02 then
            c.s, c.stopped = 0.0, 0.0
            sound("clunk", 1.0, 0.55) sound("lift_groan", 0.4, 1.1)
            forge.camera.shake(0.10)
        end
        forge.hud.offer_skip(false)
        forge.hud.set_bars(0.42)
        forge.hud.set_fade(1 - smooth(0.2, 3.2, c.t))
        if HUM.end_line then forge.audio.set_volume(HUM.end_line, 0.42 * math.min(1, c.v / 6.0) * math.min(1, c.t / 1.5)) end
    else
        c.stopped = c.stopped + dt
        c.ptch, c.roll = c.ptch * (1 - math.min(1, dt * 2)), c.roll * (1 - math.min(1, dt * 2))
        if HUM.end_line then forge.audio.set_volume(HUM.end_line, 0) end
        forge.hud.set_bars(0.42 * (1 - smooth(0.4, 1.4, c.stopped)))
        if c.stopped > 0.9 and c.door == 0 then sound("door_roll", 0.8, 0.9) end
        if c.stopped > 0.9 then c.door = math.min(1, c.door + dt / 1.5) end
    end
    hang(c, dt)
    local d = pp - c.at(0, 0.95, 0)
    if c.door < 0.95 then -- whoever rides stays in, whatever the physics thinks
        if math.abs(d.x) > 0.85 or math.abs(d.z) > 1.30 or math.abs(d.y) > 0.75 then
            forge.player.teleport(c.at(0, 0.98, 0.1) + vec3(0, 0, -c.v * dt * (c.stopped and 0 or 1)))
        end
        local dr = VAULT.drone
        dr.station, dr.parkedAt = nil, nil
        dr.lure = { wood = true, at = c.at(2.2, 1.7 + 0.12 * math.sin(c.t * 1.9), 0.6), look = pp }
        forge.scene.setPosition(dr.name, dr.lure.at)
    elseif d:length() > 15 then -- out of sight: the wood's own cabin takes its place
        W.coming = nil
        ENDING.unhang()
        W.cabinHome()
    elseif VAULT.drone.lure and VAULT.drone.lure.wood then VAULT.drone.lure = nil end
end
function W.cabinHome()
    local at = vec3(S.x + 2.97, W.cableAt("station", 4.4) - ENDING.OVER, S.z + 9.9)
    forge.scene.setPosition("Wood Cabin", at) forge.scene.setPosition("Wood Cabin Glass", at)
end
function W.arrive() -- at once: on the platform, beside the cabin
    W.build()
    W.coming = nil
    if ENDING and ENDING.unhang then ENDING.unhang() end
    W.cabinHome()
    forge.player.teleport(vec3(S.x + 0.7, S.y + ENDING.DECK + 0.98, S.z + 9.6))
    forge.player.set_yaw(8, -2)
    forge.view.set("third")
    W.fade = 1.0
    PACK.mem().map = true
end

-- ---- the chair by the stove ---------------------------------------------------------------------------------------------------
local rest = nil
local WORD = { night = "E  Rest until morning", morning = "E  Sit until evening", evening = "E  Sit until night" }
function W.restWord() return WORD[W.hour()] end
function W.sit()
    if rest or W.coming then return end
    local eye = forge.player.position() + vec3(0, 0.65, 0)
    rest = { t = 0.0, from = eye, look = select(2, forge.player.look()) }
    if forge.player.holding() then forge.player.drop() end
    forge.body.hide(true)
    sound("thunk", 0.5, 0.7)
end
function W.resting() return rest ~= nil end
local function resting(dt)
    local r = rest
    r.t = r.t + dt
    if forge.input.pressed("space") and r.t > 1.0 and r.t < 6.6 then r.t = 6.6 end
    local t = r.t
    if t > 5.4 and not r.turned then
        r.turned = true
        M().hour = NEXT[W.hour()]
        M().rests = (M().rests or 0) + 1
        W.setHour(W.hour(), true)
        COMBAT.heal(true)
        if W.hour() == "morning" then sound("chime", 0.35, 0.8) end
        VOICE.clear(0.4)
        if M().home.wren and not M().music then M().music = true W.say("hw.music") end
    end
    local seat = ground(-3.15, -6.9, 1.22) + vec3(0, 0.015 * math.sin(t * 1.3), 0)
    local fire, out = ground(-4.9, -7.4, 0.85), ground(-6.0, -5.8, 1.85)
    local k = smooth(0.0, 1.5, t)
    local first = r.from + (r.look or vec3(0, 0, -1)) * 2.0
    local gaze = fire + (out - fire) * smooth(7.0, 9.4, t)
    forge.camera.shot(r.from + (seat - r.from) * k, first + (gaze - first) * k, 60 - 4 * smooth(1.5, 5.0, t))
    forge.hud.set_bars(0.45 * math.min(k, 1 - smooth(9.4, 10.2, t)))
    forge.hud.set_lids(t < 6.6 and 1 - smooth(2.9, 5.1, t) or smooth(6.6, 8.2, t))
    if t > 10.2 then
        rest = nil
        forge.hud.set_bars(0.0) forge.hud.set_lids(1.0)
        forge.body.hide(false)
        VAULT.autosave()
        QUESTS.settle = false
    end
end

-- ---- round the wood's own hooks ----------------------------------------------------------------------------------------------------
local update, reset, resume, leave, load = W.update, W.reset, W.resume, W.leave, W.load
function W.update(dt, pp)
    if W.coming then updateComing(dt, pp) end
    update(dt, pp)
    updateDoors(dt, pp)
    lights(pp)
    if rest then resting(dt) end
end
local function clear()
    if rest then forge.hud.set_bars(0.0) forge.hud.set_lids(1.0) forge.body.hide(false) end
    if W.coming and ENDING and ENDING.unhang then ENDING.unhang() end
    rest, W.coming, lit = nil, nil, nil
    if VAULT.drone.lure and VAULT.drone.lure.wood then VAULT.drone.lure = nil end
    for _, d in pairs(doors) do d.k, d.want = 0.0, 0.0 end
    if W.built then setDoors() W.cabinHome() end
end
function W.reset() reset() clear() end
function W.leave()
    clear()
    leave()
    for _, n in ipairs({ "wood_hall", "wood_platform", "wood_unit" }) do forge.render.clear_light(n) end
end
function W.resume()
    clear()
    resume()
    W.setHour(W.hour(), true)
    if not M().talk.bram then W.arrive() end -- (one had not been in the hall yet)
end
function W.load(text)
    load(text)
    if not (text or ""):find("hour:", 1, true) and M().talk.bram then M().hour = "morning" end -- a save from before there was a night
end
