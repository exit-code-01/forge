-- bay.lua - the room where bodies are mended (Vault, room 14; ADR-049). Nothing to solve for long. What the
-- way up needs is met here for the first time:
--   * things that lie about can be picked up (pack.lua), and a locker opens with E
--   * a cable hangs from the ceiling and bites: that costs hull, and scrap mends it (hull.lua)
--   * the lever's line is cut. SPARK can go INTO a line and hold it: the dam's lock is asked the same way
-- SPARK shows what he wants by himself (VAULT.drone.lure); KEEPER would rather not have seen it.
BAY = {}
local B = BAY
local none, ONE = vec3(0, 0, 0), vec3(1, 1, 1)
B.Z0, B.Z1 = -111.4, -121.4                          -- the room, south to north
B.LINE = vec3(1.6, 0.0, -121.02)                    -- the box with the two ends; the way in is 1.1 m up
B.LEVER = vec3(-1.12, 0.0, -120.95)
B.CABLE = vec3(-1.2, 0.0, -116.9)                   -- its end; it reaches so far:
B.REACH = 1.55
B.LOCKER = vec3(3.55, 0.0, -120.93)
local IN = vec3(B.LINE.x, 1.35, B.LINE.z + 0.55)    -- where SPARK hangs while he holds it
local CYCLE, WARN, ARC = 3.4, 0.75, 0.55            -- the cable: quiet, a crackle, the blow

local function fresh() return { live = false, pulled = false, k = 0.0, arm = 0.0, door = 0.0, t = 0.0, chirp = 2.0, said = {} } end
BAY_MEM = BAY_MEM or fresh()
local function M() return BAY_MEM end
function B.mem() return BAY_MEM end
function B.open() return M().pulled and M().arm > 0.9 end
local function say(id, p) if not M().said[id] then M().said[id] = true VOICE.say(id, { p = p or 2 }) end end

-- (pack.lua is there already: straight to it)
for _, q in ipairs({ { "b_rack", "scrap", 1, -4.5, 0.0, -113.4 }, { "b_frame", "scrap", 2, 3.7, 0.0, -116.9 } }) do
    if PACK then PACK.spot({ id = q[1], land = "vault", kind = q[2], n = q[3], at = vec3(q[4], q[5], q[6]) }) end
end

function B.build() -- (scene.lua, with the room's shell)
    if B.built or not forge.scene.has_model("bay_lever") then return end
    B.built = true
    local function put(name, model, at, o) forge.scene.spawn(name, at, ONE, none, "", false, model, o or {}) end
    local function solid(name, at, half) forge.scene.spawn(name, at, vec3(0.001, 0.001, 0.001), half, "metal", false) end
    put("Bay Line", "bay_line", B.LINE)
    put("Bay Line Core", "bay_line_core", vec3(0, -60, 0), { shadow = false })
    put("Bay Lever", "bay_lever", B.LEVER)
    put("Bay Lever Lamp", "bay_lever_lamp", B.LEVER, { shadow = false })
    put("Bay Lever Arm", "bay_lever_arm", B.LEVER + vec3(0, 1.02, 0.115))
    solid("Bay Lever Col", B.LEVER + vec3(0, 0.62, 0), vec3(0.21, 0.62, 0.14))
    put("Bay Locker", "bay_locker", B.LOCKER)
    put("Bay Locker Door", "bay_locker_door", B.LOCKER + vec3(-0.42, 0, 0.23))
    solid("Bay Locker Col", B.LOCKER + vec3(0, 0.93, 0), vec3(0.45, 0.93, 0.23))
    put("Bay Rack", "bay_rack", vec3(-5.58, 0, -114.4), { yaw = 90 })
    solid("Bay Rack Col", vec3(-5.6, 0.95, -114.4), vec3(0.17, 0.95, 0.95))
    put("Bay Cable", "bay_cable", B.CABLE)
    for i, z in ipairs({ -114.1, -117.0 }) do -- two frames; in the first hangs somebody nobody finished
        put("Bay Frame " .. i, "bay_cradle", vec3(5.1, 0, z), { yaw = -90 })
        solid("Bay Frame Col " .. i, vec3(5.42, 1.1, z), vec3(0.18, 1.1, 0.66))
        solid("Bay Frame Foot " .. i, vec3(5.1, 0.05, z), vec3(0.52, 0.05, 0.65))
    end
    if forge.scene.has_model("kit_unit") then
        put("Bay Old One", "kit_unit", vec3(5.02, 0.30, -114.1), { yaw = 90 })
        solid("Bay Old One Col", vec3(5.0, 1.0, -114.1), vec3(0.2, 0.8, 0.26))
    end
    if UNIT_PARTS and forge.scene.has_model("unit_p_chest") then -- and what is left of another, on the second one's foot
        put("Bay Part 1", "unit_p_chest", vec3(4.95, 0.31, -117.1), { yaw = 60, pitch = -84 })
        put("Bay Part 2", "unit_p_head", vec3(4.42, 0.11, -116.5), { yaw = 140, pitch = 74 })
    end
    Interact.add({ id = "bay_lever", pos = B.LEVER + vec3(0, 1.0, 0), radius = 2.0, body = "Bay Lever Col",
        prompt = function() return M().live and "E  Throw the lever" or "The lever is dead" end,
        enabled = function() return not M().pulled end, use = B.throw })
    Interact.add({ id = "bay_locker", pos = B.LOCKER + vec3(0, 1.0, 0.2), radius = 1.9, body = "Bay Locker Col", prompt = "E  Open the locker",
        enabled = function() return PACK ~= nil and not PACK.mem().taken.b_locker end, use = B.openLocker })
    B.show()
end
function B.show()
    if not B.built then return end
    local m = M()
    forge.scene.setRotation("Bay Lever Arm", vec3(38 + 104 * m.arm, 0, 0))
    forge.scene.setRotation("Bay Locker Door", vec3(0, 112 * m.door, 0))
    forge.scene.setEmissive("Bay Lever Lamp", m.pulled and vec3(0.3, 3.0, 0.7) or m.live and vec3(5.0, 2.1, 0.3) or vec3(-9, -9, -9))
end
function B.throw()
    local m = M()
    if not m.live then
        forge.audio.play_at("assets/sounds/clunk.wav", B.LEVER, 0.6, 1.4)
        VAULT.sparkMood("no", 0.8)
        m.look = 3.0 -- and he looks at the box beside it
        return
    end
    m.pulled = true
    forge.audio.play_at("assets/sounds/clunk.wav", B.LEVER, 1.0, 0.75)
    forge.fx.burst(B.LEVER + vec3(0, 1.2, 0.2), 24, vec3(1.6, 3.2, 9.0))
    forge.camera.shake(0.2)
    forge.log("bay: the lever is thrown")
end
function B.openLocker()
    PACK.mem().taken.b_locker = true
    M().opening = true
    forge.audio.play_at("assets/sounds/lift_groan.wav", B.LOCKER, 0.35, 1.9)
    local w, s = PACK.give("wire", 2), PACK.give("scrap", 1)
    PACK.found("wire", w, "b_locker") PACK.found("scrap", s, "b_locker")
end

-- What SPARK does here while nobody has sent him anywhere: he darts at the open line, and back to one's face.
local function lure(want)
    local d = VAULT.drone
    if want or d.lure and d.lure.bay then d.lure = want end
end
local function spark(dt, pp)
    local m, d = M(), VAULT.drone
    m.t = m.t + dt
    if m.live or CINEMA.active or pp.z > B.Z0 - 1.2 or pp.z < B.Z1 then return lure(nil) end
    if d.station then return end
    local eye = B.LINE + vec3(0, 1.1, 0.1)
    if (pp - B.LINE):length() < 7.0 then
        m.chirp = m.chirp - dt
        if m.chirp <= 0 then
            m.chirp = 3.6
            forge.audio.play_at("assets/sounds/chirp_hint.wav", forge.scene.getPosition(d.name), 0.7, 1.0)
            VAULT.sparkMood("happy", 0.5)
        end
        local e, dir = forge.player.look()
        local v = eye - e
        local l = v:length()
        if l < 6.5 and (v.x * dir.x + v.y * dir.y + v.z * dir.z) / math.max(l, 0.1) > 0.90 then PROMPT = { text = "F  Send SPARK in", left = 0.12 } end
        local k = math.sin(m.t * 2.6)
        lure({ bay = true, at = vec3(IN.x + 0.2 * math.sin(m.t * 1.7), IN.y + 0.12 * math.sin(m.t * 3.1), IN.z + 0.75 - 0.5 * k),
               look = eye, back = k < -0.4, station = IN, word = "into the line" })
        if k > 0.9 and math.random() < dt * 14 then forge.fx.burst(eye, 3, vec3(0.6, 1.8, 6.0)) end
    else lure(nil) end
end
B.spark = spark -- (tests)

function B.update(dt, pp)
    if not B.built or pp.x > 200 or pp.z > B.Z0 + 14 or pp.z < B.Z1 - 14 then
        if B.lit then B.lit = false forge.render.clear_light("bay_cable") forge.render.clear_light("bay_line") lure(nil) end
        return
    end
    B.lit = true
    local m = M()
    spark(dt, pp)
    -- SPARK in the line: the ends meet through him, and stay met
    local d = VAULT.drone
    local at = forge.scene.getPosition(d.name)
    local inside = not m.live and d.station and (d.station - IN):length() < 0.5 and (at - IN):length() < 0.45
    if inside then
        m.k = m.k + dt / 1.6
        if math.random() < dt * 24 then forge.fx.burst(B.LINE + vec3(0, 1.1, 0.12), 5, math.random() < m.k and vec3(0.6, 1.8, 6.0) or vec3(6.0, 2.6, 0.4)) end
        if not m.hum then m.hum = true forge.audio.play_at("assets/sounds/tesla_charge.wav", B.LINE, 0.6, 1.2) end
        if m.k >= 1.0 then
            m.live = true
            forge.audio.play_at("assets/sounds/power_up.wav", B.LINE, 0.9, 1.1)
            VAULT.sparkMood("happy", 1.0)
            droneBack()
            say("r14.spark")
            forge.log("bay: the line is live, through SPARK")
            B.show()
        end
    elseif not m.live then m.k, m.hum = math.max(m.k - dt, 0.0), false end
    local glow = m.live and 0.8 + 0.2 * math.sin(m.t * 9) or m.k * (0.5 + 0.5 * math.random())
    forge.scene.setPosition("Bay Line Core", glow > 0.02 and B.LINE or vec3(0, -60, 0))
    forge.scene.setEmissive("Bay Line Core", vec3(0.8, 2.6, 8.0) * glow)
    if glow > 0.02 then forge.render.light("bay_line", B.LINE + vec3(0, 1.1, 0.5), vec3(0.8, 2.2, 6.5) * glow, 4.5) end
    if m.pulled and m.arm < 1.0 then m.arm = math.min(m.arm + dt * 3.2, 1.0) B.show() end
    if m.opening and m.door < 1.0 then m.door = math.min(m.door + dt * 1.8, 1.0) B.show() end

    -- The cable: a crackle first, then it bites whoever stands at it.
    m.c = ((m.c or 0.0) + dt) % CYCLE
    local tip = B.CABLE + vec3(0, 0.74, 0)
    local warn, bite = m.c > CYCLE - WARN - ARC and m.c < CYCLE - ARC, m.c >= CYCLE - ARC
    if warn and math.random() < dt * 22 then forge.fx.burst(tip, 3, vec3(1.8, 3.4, 9.0)) end
    if bite ~= m.bites then
        m.bites = bite
        if bite and (pp - B.CABLE):length() < 16 then forge.audio.play_at("assets/sounds/zap.wav", tip, 0.8, 0.85) end
    end
    local g = bite and 0.6 + 0.4 * math.random() or warn and 0.25 * math.random() or 0.0
    if g > 0.01 then forge.render.light("bay_cable", tip, vec3(3.0, 5.0, 11.0) * g, 6.5) else forge.render.clear_light("bay_cable") end
    if bite and math.random() < dt * 60 then
        local a, r = math.random() * 6.283, math.random() * B.REACH
        forge.fx.burst(vec3(tip.x + math.cos(a) * r, 0.05 + math.random() * 0.5, tip.z + math.sin(a) * r), 6, vec3(2.4, 4.4, 11.0))
    end
    local dx, dz = pp.x - B.CABLE.x, pp.z - B.CABLE.z
    if bite and not m.bitten and pp.y < 2.2 and dx * dx + dz * dz < B.REACH * B.REACH then
        m.bitten = true
        HULL.hurt(30, "short", { from = B.CABLE, least = 12 }) -- (it teaches; it does not kill)
        say("r14.hurt")
    elseif not bite then m.bitten = false end
end
function B.reset() BAY_MEM = fresh() lure(nil) B.show() end
