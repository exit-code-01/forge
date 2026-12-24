-- wood_life.lua - what one does in the Hollow Wood (ADR-047): the lamps that lead astray, SPARK's thread, machines,
-- people and their troubles, the gate. The land itself: wood.lua. Rules of quests: quests.lua, of fights: combat.lua.
local W = WOOD
local D = WOOD_DATA
local none, ONE = vec3(0, 0, 0), vec3(1, 1, 1)
local AMBER, BLUE = vec3(16, 6.4, 0.9), vec3(0.6, 2.4, 7.0)
local P, LAMP = D.places, D.lamps
local S = P.station

local function fresh()
    return { lamps = {}, felled = {}, parts = {}, talk = {}, got = {}, boot = 0, stones = 0, trunk = false, bag = false, soil = 0, till = 0, gate = false, mast = false, pins = 3, harvester = false, away = false, home = {}, clock = 0.0 }
end
WOOD_MEM = WOOD_MEM and WOOD_MEM.felled and WOOD_MEM or fresh()
local function M() return WOOD_MEM end
W.mem = M
local function y(x, z) return forge.world.height(x, z) or 0 end
local function on(x, z, up) return vec3(x, y(x, z) + (up or 0), z) end
local function off(p, dx, dz, up) return on(p.x + dx, p.z + dz, up) end
local function flat(a, b) local x, z = a.x - b.x, a.z - b.z return math.sqrt(x * x + z * z) end
local function sound(f, v, p) forge.audio.play("assets/sounds/" .. f .. ".wav", v or 1, p or 1) end
local function put(name, model, at, o, fallback)
    if forge.scene.exists(name) then forge.scene.setPosition(name, at) return true end
    if not forge.scene.has_model(model) then
        if not fallback then return false end
        model = fallback
    end
    o = o or {}
    if o.draw_distance == nil then o.draw_distance = 260 end
    forge.scene.spawn(name, at, o.size or ONE, none, "", false, model, o)
    return true
end
local function block(name, at, w, h, d, yaw) -- something solid one does not see
    forge.scene.spawn(name, vec3(at.x, at.y + h / 2, at.z), vec3(0.001, 0.001, 0.001), vec3(w / 2, h / 2, d / 2), "metal", false, nil, { yaw = yaw or 0, shadow = false })
    if forge.nav then forge.nav.block_box(at.x, at.z, w / 2, d / 2, yaw or 0) end
end

-- a thing that never moves: solid as it looks (its own triangles), and walked round if it has a footprint w x d
local function solid(name, model, at, o, fallback, w, d)
    o = o or {}
    o.collider = "mesh"
    if put(name, model, at, o, fallback) and w and forge.nav then forge.nav.block_box(at.x, at.z, w / 2, d / 2, o.yaw or 0) end
end

-- ---- the cable lines ---------------------------------------------------------------------------------------------
-- A stretch of line: `yaw` the way it runs (s grows that way), cabins hang on the strand through (x, z) at s = 0,
-- `side` says which of the two strands that is. `tops`: the cable at each pylon, s and metres over the ground at
-- s = 0; end_pylon's origin is there, its legs reach far down. The station's first point is its wheel.
local RAD, SAG, OVER = 1.45, 0.012, 4.3 -- (as ending.lua: half the strands' gap, the cable over a cabin's floor)
W.LINES = {
    { id = "station", x = S.x + 2.97, z = S.z + 5.5, yaw = 0, side = 1, wheel = true, tops = { { 0, 5.9 }, { 42, 10.0 }, { 92, 11.0 }, { 142, 12.0 } } },
    { id = "lake", x = P.cabin_lake.x, z = P.cabin_lake.z + 1.2, yaw = 90, side = -1, tops = { { -68, 10.5 }, { -20, 8.4 }, { 28, 8.4 }, { 72, 6.5 }, { 120, 4.0 } } },
    { id = "wood", x = P.cabin_wood.x, z = P.cabin_wood.z + 0.5, yaw = 0, side = -1, tops = { { -115, 33.0 }, { -70, 17.0 }, { -24, 7.5 }, { 26, 7.5 }, { 74, 9.0 }, { 120, 9.0 } } },
}
local LINE = {}
for _, l in ipairs(W.LINES) do
    local a = math.rad(l.yaw)
    l.dx, l.dz, l.rx, l.rz = math.sin(a), math.cos(a), math.cos(a), -math.sin(a)
    LINE[l.id] = l
end
local function onLine(l, s, side) -- the ground plan of a point s along the line, `side` metres right of its middle
    local k = side - l.side * RAD
    return l.x + l.dx * s + l.rx * k, l.z + l.dz * s + l.rz * k
end
function W.cableAt(id, s) -- the cable's height there, and the place under it on the cabins' strand
    local l = LINE[id]
    local g = y(l.x, l.z)
    local t = l.tops
    local i = 2
    while i < #t and s > t[i][1] do i = i + 1 end
    local a, b = t[i - 1], t[i]
    local len = b[1] - a[1]
    local k = math.min(1, math.max(0, (s - a[1]) / len))
    local x, z = onLine(l, s, l.side * RAD)
    return g + a[2] + (b[2] - a[2]) * k - 4 * SAG * len * k * (1 - k), x, z
end
local function hung(id, s) -- where a cabin's floor is when it hangs there
    local h, x, z = W.cableAt(id, s)
    return vec3(x, h - OVER, z)
end
function W.clearLines() -- before paths are planned: no trunk in a cabin's way or a cable's
    for _, t in ipairs(forge.world.trunks()) do
        for _, l in ipairs(W.LINES) do
            local ox, oz = t.x - (l.x - l.rx * l.side * RAD), t.y - (l.z - l.rz * l.side * RAD)
            local s, side = ox * l.dx + oz * l.dz, ox * l.rx + oz * l.rz
            if s > l.tops[1][1] - 3 and s < l.tops[#l.tops][1] + 3 and math.abs(side) < RAD + 2.0 + t.z then forge.world.clear(vec3(t.x, 0, t.y), 0.05) break end
        end
    end
end
local function stringLine(l)
    local g = y(l.x, l.z)
    for i, q in ipairs(l.tops) do
        if not (l.wheel and i == 1) then
            local x, z = onLine(l, q[1], 0)
            solid("Wood Pylon " .. l.id .. " " .. i, "end_pylon", vec3(x, g + q[2], z), { yaw = l.yaw, draw_distance = 420 })
            if forge.nav then local nx, nz = onLine(l, q[1], 0.36) forge.nav.block_box(nx, nz, 0.7, 0.7, l.yaw) end
        end
    end
    local n = 0
    for i = 2, #l.tops do
        local s0, s1 = l.tops[i - 1][1], l.tops[i][1]
        for j = 0, 7 do
            local a, b = s0 + (s1 - s0) * j / 8, s0 + (s1 - s0) * (j + 1) / 8
            local ha, hb = W.cableAt(l.id, a), W.cableAt(l.id, b)
            local run, rise = b - a, hb - ha
            for _, side in ipairs({ -RAD, RAD }) do
                n = n + 1
                local x, z = onLine(l, (a + b) / 2, side)
                local name = "Wood Cable " .. l.id .. " " .. n
                if not forge.scene.exists(name) then
                    forge.scene.spawn(name, vec3(x, (ha + hb) / 2, z), vec3(0.055, 0.055, math.sqrt(run * run + rise * rise) + 0.03), none, "metal_dark", false, "", { shadow = false, draw_distance = 420 })
                    forge.scene.setRotation(name, vec3(-math.deg(math.atan(rise, run)), l.yaw, 0))
                end
            end
        end
    end
end

-- ---- people talk: E goes on, a line at a time ------------------------------------------------------------------
local speaking = nil
function W.say(id) VOICE.clear(0.1) VOICE.say(id, { p = 3 }) return VOICE.length(id) + 0.4 end
function W.talk(who, lines, done) speaking = { who = who, lines = lines, i = 0, left = 0, done = done } W.next() end
function W.next()
    local s = speaking
    if not s then return end
    s.i = s.i + 1
    if s.i > #s.lines then speaking = nil if s.done then s.done() end return end
    s.left = W.say(s.lines[s.i])
end

-- ---- the lamps -----------------------------------------------------------------------------------------------------
W.LAMPS = {
    { id = "mill", at = LAMP.mill, fuse = vec3(-2.2, 0, 2.6), name = "The lamp at the mill" },
    { id = "hollow", at = LAMP.hollow, fuse = vec3(1.8, 0, -2.4), name = "The lamp in the hollow" },
    { id = "nursery", at = LAMP.nursery, fuse = vec3(2.4, 0, 2.0), name = "The lamp at the nursery" },
}
local function lampLight(l)
    local top = off(l.at, 0, 0, 7.2)
    if M().lamps[l.id] then
        forge.render.clear_light("wood_lamp_" .. l.id)
        forge.scene.setEmissive("Wood Lamp Eye " .. l.id, vec3(-9, -9, -9))
    else
        forge.scene.setEmissive("Wood Lamp Eye " .. l.id, none)
    end
    l.top = top
end
function W.pull(id) -- the fuse of one
    local m = M()
    if m.lamps[id] then return end
    m.lamps[id] = true
    local n = W.dark()
    sound("clunk", 1, 0.7) sound("power_down", 1, 0.8) sound("door_hiss", 0.6, 0.7)
    forge.body.play({ clip = "Interact", over = true })
    for _, l in ipairs(W.LAMPS) do lampLight(l) end
    forge.hud.toast("An amber lens", 3.0)
    VOICE.clear(0.2)
    VOICE.say("h.out" .. n, { p = 3, after = 1.4 })
    if n == 3 then W.openGate() end
    VAULT.autosave()
end
function W.openGate(quiet)
    M().gate = true
    W.gateWant = 1
    if quiet then W.gateK = 1 else sound("gong", 0.5, 0.6) sound("lift_groan", 0.8, 0.8) end
    if forge.nav and forge.nav.open_box then forge.nav.open_box(P.gate.x, P.gate.z, 5.0, 0.8, 0) forge.nav.finish() end
end

-- The amber light walks ahead of one, round and round: from the station's path into the loop and back to the boot.
local ROUTE, ROUTE_LEN, LOOP_AT = nil, 0, 0
local function route()
    ROUTE = {}
    local function add(p) for i, q in ipairs(p) do if i > 1 or #ROUTE == 0 then ROUTE[#ROUTE + 1] = { x = q[1], z = q[2] } end end end
    add(D.paths.s_fork)
    local fork = #ROUTE
    add(D.paths.loop)
    local s = 0
    for i, q in ipairs(ROUTE) do
        if i > 1 then s = s + math.sqrt((q.x - ROUTE[i - 1].x) ^ 2 + (q.z - ROUTE[i - 1].z) ^ 2) end
        q.s = s
        if i == fork then LOOP_AT = s end
    end
    ROUTE_LEN = s
end
local function alongRoute(s)
    if s > ROUTE_LEN then s = LOOP_AT + (s - LOOP_AT) % (ROUTE_LEN - LOOP_AT) end
    for i = 2, #ROUTE do
        local a, b = ROUTE[i - 1], ROUTE[i]
        if s <= b.s then local k = (s - a.s) / math.max(b.s - a.s, 1e-6) return a.x + (b.x - a.x) * k, a.z + (b.z - a.z) * k end
    end
    return ROUTE[#ROUTE].x, ROUTE[#ROUTE].z
end
local guide = { s = 6, shown = 0, lost = 0 }
local function updateGuide(dt, pp)
    local m = M()
    local want = 0
    if W.dark() < 3 and not m.away and COMBAT.quiet() > 3 then
        local gx, gz = alongRoute(guide.s)
        local d = math.sqrt((gx - pp.x) ^ 2 + (gz - pp.z) ^ 2)
        if d < 26 then
            want = 1
            if d < 10 then guide.s = guide.s + dt * math.max(1.5, 5.2 - d * 0.25) end -- it keeps ahead, and waits
            if guide.s > ROUTE_LEN then guide.s = LOOP_AT + (guide.s - ROUTE_LEN) guide.rounds = (guide.rounds or 0) + 1 end
            guide.lost = 0
        else
            guide.lost = guide.lost + dt
            if guide.lost > 4 and d < 60 then VOICE.say("h.away", { once = true, p = 2 }) end
        end
        W.guideAt = vec3(gx, y(gx, gz) + 1.5, gz)
    end
    guide.shown = guide.shown + (want - guide.shown) * math.min(1, dt * 1.6)
    if guide.shown > 0.02 and W.guideAt then
        local a = W.guideAt
        local bob = 0.18 * math.sin(m.clock * 1.7) + 0.08 * math.sin(m.clock * 4.1)
        local at = vec3(a.x, a.y + bob, a.z)
        forge.scene.setPosition("Wood Guide", at)
        forge.scene.setEmissive("Wood Guide", AMBER * (0.42 * guide.shown))
        forge.render.light("wood_guide", at, AMBER * (0.75 * guide.shown * (0.9 + 0.1 * math.sin(m.clock * 9))), 11)
    elseif guide.on then forge.scene.setPosition("Wood Guide", vec3(0, -80, 0)) forge.render.clear_light("wood_guide") end
    guide.on = guide.shown > 0.02
    -- the boot: the first time a warning, the second time a lie
    if flat(pp, P.boot) < 6 then
        if not W.atBoot then
            W.atBoot = true
            if W.dark() == 0 then
                m.boot = m.boot + 1
                VOICE.say(m.boot == 1 and "h.fork" or m.boot == 2 and "h.boot2" or m.boot == 3 and "h.boot3" or "h.back", { p = 2, once = m.boot > 3 })
                if m.boot == 2 then forge.audio.play("assets/sounds/chirp_sad.wav", 0.8) end
            end
        end
    elseif flat(pp, P.boot) > 14 then W.atBoot = false end
end

-- ---- SPARK's thread: the way as it really is, for a while ----------------------------------------------------------------
local TRAIL = 44
local trail = nil
function W.askWay()
    local g = QUESTS and QUESTS.goal() or nil
    local to = g and on(g.x, g.z) or nil
    if not to then -- the nearest lamp that burns, else the gate
        local pp, best = forge.player.position(), 1e9
        for _, l in ipairs(W.LAMPS) do if not M().lamps[l.id] and flat(pp, l.at) < best then best, to = flat(pp, l.at), l.at end end
        to = to or P.gate
    end
    local from = COMBAT.feet()
    local path = forge.nav and forge.nav.ready and forge.nav.path(from, to, 0.4) or nil
    if not path then path = { from, to } end
    local pts, left = {}, 0.8
    for i = 2, #path do
        local a, b = path[i - 1], path[i]
        local l = flat(a, b)
        while left < l and #pts < TRAIL do
            local k = left / l
            local x, z = a.x + (b.x - a.x) * k, a.z + (b.z - a.z) * k
            pts[#pts + 1] = on(x, z, 0.75)
            left = left + 1.7
        end
        left = left - l
        if #pts >= TRAIL then break end
    end
    trail = { pts = pts, t = 0.0 }
    M().asked = true
    forge.audio.play("assets/sounds/chirp_hint.wav", 0.9)
    return #pts
end
local function updateTrail(dt)
    if not trail then return end
    trail.t = trail.t + dt
    local t = trail.t
    local lit = 0
    for i = 1, TRAIL do
        local p = trail.pts[i]
        local n = "Wood Trail " .. i
        local born = i / 11 -- he flies some 19 m a second
        local k = p and math.min(1, math.max(0, (t - born) * 5)) * math.min(1, math.max(0, 12 - t + i * 0.03)) or 0
        if k > 0 then
            forge.scene.setPosition(n, vec3(p.x, p.y + 0.10 * math.sin(t * 2.1 + i * 0.7), p.z))
            forge.scene.setEmissive(n, BLUE * (k * (0.7 + 0.3 * math.sin(t * 5 - i * 0.8))))
            if i % 9 == 4 then lit = lit + 1 forge.render.light("wood_trail_" .. lit, p, BLUE * (0.5 * k), 5.5) end
        else forge.scene.setPosition(n, vec3(0, -80, 0)) end
    end
    if t > 14 then for i = 1, 5 do forge.render.clear_light("wood_trail_" .. i) end trail = nil end
end

-- ---- machines ----------------------------------------------------------------------------------------------------------------
W.CAMPS = {
    { id = "first", kind = "lopper", at = off(P.mill, 26, 14), roam = 3 }, -- the first one, alone, busy with a chain
    { id = "mill_a", kind = "lopper", at = off(LAMP.mill, 5, 3), asleep = true }, { id = "mill_b", kind = "lopper", at = off(LAMP.mill, -5, -3), asleep = true },
    { id = "hollow_s", kind = "sower", at = off(LAMP.hollow, 4, -9), roam = 6 },
    { id = "nursery_f", kind = "feller", at = off(LAMP.nursery, -10, 12), roam = 9 }, { id = "nursery_l", kind = "lopper", at = off(LAMP.nursery, 9, 6), roam = 6 },
    { id = "road_w1", kind = "lopper", at = on(2202, 92), roam = 9, again = true }, { id = "road_e1", kind = "sower", at = on(2424, 134), roam = 8, again = true },
    { id = "road_n1", kind = "lopper", at = on(2214, -76), roam = 9, again = true }, { id = "road_n2", kind = "lopper", at = on(2219, -71), roam = 9, again = true },
    { id = "road_n3", kind = "sower", at = on(2440, -72), roam = 8, again = true }, { id = "mid_e", kind = "lopper", at = on(2398, -6), roam = 8, again = true },
    -- (these only while the HARVESTER is not built)
    { id = "yard_f", kind = "feller", at = off(P.yard, 0, -8), roam = 6, gate = true }, { id = "yard_a", kind = "lopper", at = off(P.yard, -9, 0), roam = 5, gate = true },
    { id = "yard_b", kind = "lopper", at = off(P.yard, 9, 2), roam = 5, gate = true },
}
local NEED = { lopper = "shear", sower = "spring", feller = "motor" }
local PART = { shear = "A shear, still sharp", spring = "A drum spring", motor = "A grapple motor" }
local drops = {}
function W.drop(kind, n, at)
    local i = #drops + 1
    for k = 1, #drops do if not drops[k].kind then i = k break end end
    drops[i] = drops[i] or {}
    local d = drops[i]
    d.kind, d.n, d.at, d.t = kind, n, on(at.x, at.z, 0.0), 0.0
    local model = ({ scrap = "itm_scrap", wire = "itm_wire", glass = "itm_glass" })[kind]
    local name = "Wood Drop " .. i
    if forge.scene.exists(name) then forge.scene.destroy(name) end
    if model and forge.scene.has_model(model) then forge.scene.spawn(name, d.at, ONE, none, "", false, model, { yaw = i * 67, shadow = false }) end
end
local function updateDrops(dt, pp)
    for i, d in ipairs(drops) do
        if d.kind then
            d.t = d.t + dt
            if d.t > 0.6 and flat(d.at, pp) < 1.1 then
                local took = PACK.give(d.kind, d.n)
                if took > 0 then
                    sound("pickup", 0.7, 1.25)
                    forge.hud.toast("+" .. took .. "  " .. PACK.WORD[d.kind], 1.4)
                    if forge.scene.exists("Wood Drop " .. i) then forge.scene.destroy("Wood Drop " .. i) end
                    d.kind = nil
                end
            end
        end
    end
end
function W.fell(f) -- one is broken: what it leaves
    local m = M()
    local id = f.id:gsub("^w_", "")
    m.felled[id] = m.clock
    local owed = PACK.owed and PACK.owed() or {}
    for kind, chance in pairs(f.k.drops) do
        local n = math.floor(chance) + (math.random() < chance % 1 and 1 or 0)
        if (owed[kind] or 0) > 0 then n = n + 1 end -- first of all what the world still owes one
        if n > 0 then W.drop(kind, n, f.at + vec3(math.random() - 0.5, 0, math.random() - 0.5) * 2.2) end
    end
    local part = NEED[f.kind]
    if part and not m.parts[part] then
        m.parts[part] = "carried"
        forge.hud.toast(PART[part], 3.5)
        sound("pickup", 0.9, 0.8)
    end
    VAULT.autosave()
end
local function updateCamps(dt, pp)
    local m = M()
    W.campT = (W.campT or 0) - dt
    if W.campT > 0 or CINEMA.active then return end
    W.campT = 0.5
    for _, c in ipairs(W.CAMPS) do
        local id = "w_" .. c.id
        local there = FOES.get(id)
        local d = flat(c.at, pp)
        local gone = m.felled[c.id]
        if gone and c.again and d > 95 and m.clock - gone > 240 then -- the roads fill up again, sooner when one has lost much
            local owed = PACK.owed and PACK.owed() or {}
            local much = (owed.scrap or 0) + (owed.wire or 0) + (owed.glass or 0) > 0
            if much or m.clock - gone > 900 then m.felled[c.id] = nil gone = nil end
        end
        if not there and not gone and d < 78 and d > 20 and (not c.gate or m.gate and not BOSS.there()) then
            local f = FOES.spawn(c.kind, id, on(c.at.x, c.at.z), { roam = c.roam or 0, asleep = c.asleep, yaw = (c.at.x * 37) % 360 })
            if f then f.on = W.fell end
        elseif there and there.state ~= "dead" and not there.awake and d > 125 then FOES.remove(id) end
    end
end

-- ---- people: Bram, Wren, TILL ----------------------------------------------------------------------------------------------------
W.BRAM, W.WREN, W.TILL = off(S, -3.4, -4.6), off(S, 5.0, -5.6), off(P.till, 0, 0)
function W.home(who) return M().home[who] == true end
function W.lineWhole() return M().stones >= 3 and M().trunk end
local function gestures() -- who speaks moves
    local b = speaking and speaking.who == "bram" and "Talk" or "Idle"
    if b ~= W.bramClip then W.bramClip = b forge.anim.play("Wood Bram", b, { fade = 0.4 }) end
    local w = speaking and speaking.who == "wren" and "Interact" or "Idle"
    if w ~= W.wrenClip then W.wrenClip = w forge.anim.play("Wood Wren", w, { fade = 0.3 }) end
end
local function onBram()
    local m = M()
    if speaking then return W.next() end
    if not m.talk.bram then W.talk("bram", { "hb.1", "hb.2", "hb.3" }, function() m.talk.bram = 1 QUESTS.begin("wood_line") end)
    elseif W.lineWhole() and not m.talk.line then W.talk("bram", { "hb.done", "hb.legs1", "hb.legs2" }, function() m.talk.line = true m.home.bram = true PACK.mem().plans.drum = true PACK.mem().hearts.winch = true forge.hud.toast("A plan: DRUM LEGS", 4.0) VOICE.say("h.legs", { p = 2, once = true, after = 3 }) VAULT.autosave() end)
    elseif m.talk.line and not m.talk.page then W.talk("bram", { "hb.page" }, function() m.talk.page = true end)
    else W.talk("bram", { "hb.3" }) end
end
local function onWren()
    local m = M()
    if speaking then return W.next() end
    if not m.talk.wren then W.talk("wren", { "hw.1", "hw.2", "hw.3", "hw.4" }, function() m.talk.wren = 1 QUESTS.begin("wood_parts") end) return end
    local lines, all = {}, true
    for _, p in ipairs({ "shear", "spring", "motor" }) do
        if m.parts[p] == "carried" then m.parts[p] = "given" lines[#lines + 1] = "hw." .. p end
        all = all and m.parts[p] == "given"
    end
    if all and not m.talk.bench then
        lines[#lines + 1] = "hw.done"
        m.talk.bench = true
        m.home.wren = true
        PACK.mem().plans.plate = true
        forge.hud.toast("A plan: FALL PLATE", 4.0)
        VAULT.autosave()
    end
    if #lines > 0 then sound("thunk", 0.8, 1.1) W.talk("wren", lines) W.dressHome()
    elseif m.home.wren then BOOK.opened("bench") forge.hud.open_book("trade")
    else W.talk("wren", { "hw.idle" }) end
end
local function onTill()
    local m = M()
    if speaking then return W.next() end
    if m.till == 0 then W.talk("till", { "ht.1", "ht.2" }, function() m.till = 1 QUESTS.begin("wood_seed") end)
    elseif m.till == 1 and m.soil == 1 then
        W.talk("till", { "ht.3", "ht.4" }, function() m.till, W.dig = 2, 0.0
            for i, o in ipairs({ { 15, 9 }, { -14, 12 }, { 6, -17 } }) do
                local f = FOES.spawn("lopper", "seed_" .. i, off(P.till, o[1], o[2]), { roam = 0 })
                if f then f.on = W.fell FOES.wake(f, true) end
            end
        end)
    elseif m.till == 1 then W.talk("till", { "ht.2" })
    elseif m.till == 3 and not m.talk.till then W.talk("till", { "ht.page" }, function() m.talk.till = true end)
    elseif m.till == 3 then W.talk("till", { "ht.5" }) end
end
local function updateTill(dt)
    local m = M()
    local clip = speaking and speaking.who == "till" and "Talk" or m.till == 2 and "Dig" or m.till == 3 and m.clock % 23 < 3 and "Look" or "Idle"
    if clip ~= W.tillClip and forge.scene.has_model("till_bot") then W.tillClip = clip forge.anim.play("Wood Till", clip, { fade = 0.5, inertial = true, loop = clip ~= "Look" }) end
    if m.till ~= 2 then return end
    W.dig = (W.dig or 0) + dt -- twenty seconds, longer while somebody bites
    local near = 0
    for i = 1, 3 do local f = FOES.get("seed_" .. i) if f and FOES.alive("seed_" .. i) and flat(f.at, P.till) < 4 then near = near + 1 end end
    if near > 0 then W.dig = math.max(0, W.dig - dt * (0.6 + near * 0.3)) end
    forge.scene.setPosition("Wood Seedling", off(P.till, 1.4, 1.2, 0.0))
    if W.dig > 20 then
        m.till = 3 m.home.till = true
        W.say("ht.5") sound("chime", 0.6)
        VAULT.autosave()
    end
end

-- ---- quests -----------------------------------------------------------------------------------------------------------------------------
local function quests()
    if not QUESTS then return end
    QUESTS.open_lands.wood = true
    local here0 = QUESTS.here
    QUESTS.here = function() return LAND.id() == "wood" and "wood" or here0() end
    local function lamp(l) return { id = l.id, text = l.name, place = { l.at.x, l.at.z }, known = function() return M().asked or W.dark() > 0 end, done = function() return M().lamps[l.id] == true end } end
    QUESTS.define({ id = "wood_light", land = "wood", title = "The light that leads", start = function() return LAND.id() == "wood" end,
        why = "Amber lamps stand along the paths, and mist lies between them. On the ridge blinks a mast.",
        steps = { lamp(W.LAMPS[1]), lamp(W.LAMPS[2]), lamp(W.LAMPS[3]),
                  { id = "gate", text = "The gate below the ridge", place = { P.gate.x, P.gate.z }, hidden = function() return W.dark() < 3 end, done = function() return M().gate and M().crossed == true end },
                  { id = "yard", text = "What stands in the way", place = { P.yard.x, P.yard.z }, hidden = function() return not M().crossed or not BOSS.there() end, optional = true, done = function() return M().harvester end },
                  { id = "mast", text = "The mast", place = { P.mast.x, P.mast.z }, hidden = function() return not M().crossed end, done = function() return M().mast end } } })
    QUESTS.define({ id = "wood_parts", land = "wood", person = "wren", title = "Parts", why = "Wren wants to stay at the end of the line. His bench needs three things that only the machines carry.",
        steps = { { id = "shear", text = "A shear", done = function() return M().parts.shear == "given" end }, { id = "spring", text = "A drum spring", done = function() return M().parts.spring == "given" end },
                  { id = "motor", text = "A grapple motor", done = function() return M().parts.motor == "given" end },
                  { id = "back", text = "Take them to Wren", optional = true, place = { W.WREN.x, W.WREN.z }, hidden = function() for _, v in pairs(M().parts) do if v == "carried" then return false end end return true end } } })
    QUESTS.define({ id = "wood_line", land = "wood", person = "bram", title = "The line", why = "Two cabins hang stuck: one by the lake, one over the hollow. Bram cannot leave the brake.",
        steps = { { id = "lake", text = "Ballast for the lake cabin", place = { P.cabin_lake.x, P.cabin_lake.z }, count = { have = function() return M().stones end, of = 3 }, done = function() return M().stones >= 3 end },
                  { id = "trunk", text = "The trunk on the hollow's brake", place = { P.cabin_wood.x, P.cabin_wood.z }, done = function() return M().trunk end },
                  { id = "tell", text = "Tell Bram", place = { W.BRAM.x, W.BRAM.z }, hidden = function() return not W.lineWhole() end, done = function() return M().talk.line == true end } } })
    QUESTS.define({ id = "wood_seed", land = "wood", person = "till", title = "How little?", why = "A felling machine holds a seedling, very carefully. It does not know how to put it down.",
        steps = { { id = "soil", text = "Good soil, from where things were grown", place = { P.moth.x, P.moth.z }, done = function() return M().soil == 1 end },
                  { id = "dig", text = "Stay near while it digs", place = { P.till.x, P.till.z }, done = function() return M().till >= 3 end } } })
    QUESTS.define({ id = "wood_tapes", land = "wood", title = "The winter of the lamps", why = "Somebody spoke onto tapes, here, when the lamps came.",
        steps = { { id = "t", text = "Tapes", count = { have = W.tapes, of = 3 }, done = function() return W.tapes() == 3 end },
                  { id = "boat", text = "The boat by the lake", place = { P.cabin_lake.x + 17, P.cabin_lake.z - 2 }, hidden = function() return W.tapes() < 3 end, done = function() return M().got.boat == true end } } })
    QUESTS.PEOPLE.define({ id = "bram", name = "Bram", met = function() return M().talk.bram ~= nil or (ENDING and ENDING.mem().line > 0) end,
        lines = function() return W.lineWhole() and "At the end of the line. The wheel turns." or M().talk.bram and "At the end of the line, with one hand on the brake." or "Runs the cable line at the dam." end, home = function() return W.home("bram") end })
    QUESTS.PEOPLE.define({ id = "wren", name = "Wren", met = function() return M().talk.wren ~= nil or Missions.status("signal") > 0 end,
        lines = function() return W.home("wren") and "Has a bench by the stove, and plays a tape." or M().talk.wren and "Sits at the end of the line and looks at a bench that is none yet." or "Waits by his caravan in the valley." end, home = function() return W.home("wren") end })
    QUESTS.PEOPLE.define({ id = "till", name = "Till", met = function() return M().till > 0 end,
        lines = function() return W.home("till") and "Looks after what grows at the end of the line." or "Stands behind the mill and holds its breath." end, home = function() return W.home("till") end })
end

-- ---- everything into its place, once ------------------------------------------------------------------------------------------------------
function W.dressHome()
    local m = M()
    if m.home.wren then solid("Wood Bench", "wood_bench", off(S, 5.35, -4.2, 0.12), { yaw = 90 }, nil, 1.9, 0.8) put("Wood String", "wood_string", off(S, 0, -5.0), { shadow = false }) end
    W.placeTill()
end
-- TILL stands behind the mill until home; what is solid of him goes where he goes (also after a load or a new run)
local function tillBox(at) return off(at, 0.16, 0.16) end -- his arm makes him deeper in front
function W.placeTill()
    if not forge.scene.exists("Wood Till Col") then return end
    local home = M().home.till == true
    local at = home and off(S, -9.5, 3.5) or W.TILL
    forge.scene.setPosition("Wood Till", at)
    forge.scene.setPosition("Wood Till Col", tillBox(at) + vec3(0, 1.3, 0))
    if home then forge.scene.setPosition("Wood Seedling", off(S, -8.2, 4.6))
    elseif M().till < 2 then forge.scene.setPosition("Wood Seedling", off(P.till, 0.9, 1.1, 1.0)) end
    if forge.nav and W.tillAt and flat(W.tillAt, at) > 1 then
        forge.nav.open_box(tillBox(W.tillAt).x, tillBox(W.tillAt).z, 0.85, 0.65, 40)
        forge.nav.block_box(tillBox(at).x, tillBox(at).z, 0.85, 0.65, 40)
        forge.nav.finish()
    end
    W.tillAt = at
end
function W.dress()
    route()
    for _, k in ipairs({ "BRAM", "WREN", "TILL" }) do W[k] = on(W[k].x, W[k].z) end -- (now there is a ground to stand on)
    -- the lamps
    for _, l in ipairs(W.LAMPS) do
        if not put("Wood Lamp " .. l.id, "wood_lamp", off(l.at, 0, 0)) then forge.scene.spawn("Wood Lamp " .. l.id, off(l.at, 0, 0, 3.6), vec3(0.22, 7.2, 0.22), none, "metal_dark", false) end
        block("Wood Lamp Col " .. l.id, off(l.at, 0, 0), 0.9, 7, 0.9)
        put("Wood Lamp Eye " .. l.id, "wood_lamp_eye", off(l.at, 0, 0, forge.scene.has_model("wood_lamp_eye") and 0 or 7.2), { shadow = false }, "end_spark")
        lampLight(l)
        local f = off(l.at, l.fuse.x, l.fuse.z)
        solid("Wood Fuse " .. l.id, "wood_fuse", f, {}, "srf_junction")
        Interact.add({ id = "fuse_" .. l.id, pos = f + vec3(0, 1.0, 0), radius = 2.4, prompt = "E  Pull the fuse", enabled = function() return LAND.id() == "wood" and not M().lamps[l.id] and not FOES.fighting() end, use = function() W.pull(l.id) end })
    end
    put("Wood Guide", "end_spark", vec3(0, -80, 0), { shadow = false, size = vec3(0.62, 0.62, 0.62) })
    for i = 1, TRAIL do put("Wood Trail " .. i, "end_spark", vec3(0, -80, 0), { shadow = false, size = vec3(0.55, 0.55, 0.55) }) end
    -- the end of the line
    local yaw = 180
    put("Wood Station", "end_station", off(S, 0, 6), { yaw = yaw, collider = "mesh" })
    put("Wood Wheel", "end_wheel", off(S, 1.52, 5.5, 5.9), { yaw = yaw })
    for _, l in ipairs(W.LINES) do stringLine(l) end
    put("Wood Hall", "wood_hall", off(S, 0, -5), { collider = "mesh" })
    solid("Wood Hall Glass", "wood_hall_glass", off(S, 0, -5), { shadow = false })
    if forge.nav and forge.scene.has_model("wood_hall") then
        for _, w in ipairs(W.HALL) do forge.nav.block_box(S.x + w[1], S.z - 5 + w[2], w[3], w[4], 0) end
    end
    for _, q in ipairs({ { "Wood Stove", "wood_stove", -4.9, -7.4, 0.12, -90 }, { "Wood Chair", "wood_chair", -3.2, -6.9, 0.12, 73 }, { "Wood Chest", "wood_chest", 3.0, -8.7, 0.12, 180 },
                         { "Wood Board", "wood_board", -2.7, -9.3, 0.12, 180 }, { "Wood Relief", "wood_relief", -2.0, -1.8, 0.12, 0 }, { "Wood Sign End", "wood_sign", 4.0, -13.0, 0, 0 } }) do
        local f = ({ ["Wood Stove"] = { 1.0, 1.0 }, ["Wood Chest"] = { 1.0, 1.0 }, ["Wood Relief"] = { 1.6, 1.6 } })[q[1]] or {}
        solid(q[1], q[2], off(S, q[3], q[4], q[5]), { yaw = q[6] }, nil, f[1], f[2])
    end
    solid("Wood Cabin", "end_cabin", off(S, 2.97, 9.9, 1.6), { yaw = yaw }) solid("Wood Cabin Glass", "end_cabin_glass", off(S, 2.97, 9.9, 1.6), { yaw = yaw, shadow = false })
    put("Wood Bram", "bram_bot", off(W.BRAM, 0, 0, 0.12), { yaw = 20 }) put("Wood Wren", "wren_bot", off(W.WREN, 0, 0, 0.12), { yaw = -30 }, "knight")
    forge.anim.play("Wood Bram", "Idle", { fade = 0 }) forge.anim.play("Wood Wren", "Idle", { fade = 0 })
    block("Wood Bram Col", W.BRAM, 1.5, 2.7, 1.1, 20) block("Wood Wren Col", W.WREN, 0.7, 1.6, 0.7)
    local function talks(id, pos, use, word) Interact.add({ id = id, pos = pos, radius = 3.2, prompt = function() return speaking and "E  Next" or word and word() or "E  Talk" end, enabled = function() return LAND.id() == "wood" end, use = use }) end
    talks("w_bram", W.BRAM + vec3(0, 1.4, 0), onBram)
    talks("w_wren", W.WREN + vec3(0, 1.2, 0), onWren, function() return W.home("wren") and "E  Bench" or "E  Talk" end)
    -- TILL, and the seedling in its grapple
    if put("Wood Till", "till_bot", W.TILL, { yaw = 40 }, "foe_feller") then
        forge.anim.play("Wood Till", "Idle", { fade = 0 }) -- (Talk, Dig, Look: updateTill)
        put("Wood Seedling", "wood_sapling", off(P.till, 0.9, 1.1, 1.0), {}, "srf_bush_a")
        block("Wood Till Col", tillBox(W.TILL), 1.7, 2.6, 1.3, 40)
        W.tillAt = W.TILL
        Interact.add({ id = "w_till", pos = function() return (M().home.till and off(S, -9.5, 3.5) or W.TILL) + vec3(0, 1.4, 0) end, radius = 3.8, prompt = function() return speaking and "E  Next" or "E  Talk" end,
            enabled = function() return LAND.id() == "wood" and M().till ~= 2 end, use = onTill })
    end
    put("Wood Potting", "wood_potting", off(P.moth, 0, 0), { collider = "mesh" })
    solid("Wood Soil", "wood_soil", off(P.moth, 1.2, 3.8), {}, "srf_stone_small_c")
    Interact.add({ id = "w_soil", pos = off(P.moth, 1.2, 3.8, 0.6), radius = 2.4, prompt = "E  Take a sack of soil", enabled = function() return LAND.id() == "wood" and M().till == 1 and M().soil == 0 end,
        use = function() M().soil = 1 sound("grab") forge.hud.toast("A sack of soil", 2.5) forge.scene.setPosition("Wood Soil", vec3(0, -80, 0)) end })
    -- the two stuck cabins
    local L, H = P.cabin_lake, P.cabin_wood
    -- (cabin L travels when freed: a box that goes with it; H hangs still and is solid as it looks)
    local atL = hung("lake", 0)
    put("Wood Cabin L", "end_cabin", atL, { yaw = 90 })
    forge.scene.spawn("Wood Cabin L Col", atL + vec3(0, 1.2, 0), vec3(0.001, 0.001, 0.001), vec3(1.57, 1.4, 1.12), "metal", false, nil, { kinematic = true, shadow = false })
    put("Wood Basket", "wood_basket", off(L, 3.4, -1.6), { collider = "mesh" }, "srf_crate_large")
    for i, q in ipairs({ { -5.0, -4.5 }, { 7.5, 2.0 }, { -1.5, -8.0 } }) do
        local at = off(L, q[1], q[2], 0.35)
        forge.scene.spawn("Wood Stone " .. i, at, vec3(0.42, 0.42, 0.42), vec3(0.21, 0.20, 0.21), "", true, forge.scene.has_model("wood_ballast") and "wood_ballast" or "crate", { density = 1500 })
        VAULT.crates[#VAULT.crates + 1] = { name = "Wood Stone " .. i, pos = at }
    end
    solid("Wood Cabin H", "end_cabin", hung("wood", 0))
    put("Wood Trunk", "wood_fallen", off(H, 1.2, 3.4, 0.1), { yaw = 70 }, "srf_log_large") block("Wood Trunk Col", off(H, 1.2, 3.4), 5.5, 1.1, 1.2, 70)
    Interact.add({ id = "w_bag", pos = off(H, 0, 2.0, 1.2), radius = 3.0, prompt = "E  The bag on the seat", enabled = function() return LAND.id() == "wood" and M().trunk and not M().bag end, use = function() M().bag = true W.say("hb.bag") sound("grab", 0.8, 0.9) end })
    -- mill, nursery, boot, gate, mast: as far as they are built
    for _, q in ipairs({ { "Wood Mill", "wood_mill", P.mill, 0, 0, 12 }, { "Wood Deck", "wood_deck", P.mill, 14, -10, 12 }, { "Wood Flume", "wood_flume", P.mill, -16, 10, 12 }, { "Wood House 1", "wood_glasshouse", P.moth, -24, -4, 0 },
                         { "Wood House 2", "wood_glasshouse", P.moth, -36, -4, 0 }, { "Wood House 3", "wood_glasshouse", P.moth, -48, -4, 0 }, { "Wood Boot", "wood_boot", P.boot, 0, 0, 0 }, { "Wood Lookout", "wood_lookout", P.lookout, 0, 0, 0 } }) do
        put(q[1], q[2], off(q[3], q[4], q[5]), { yaw = q[6], collider = "mesh" })
    end
    for i = 1, 3 do solid("Wood House Panes " .. i, "wood_glasshouse_panes", off(P.moth, -12 - 12 * i, -4), { shadow = false }) end
    put("Wood Gate", "wood_gate", off(P.gate, 0, 0), { collider = "mesh" })
    for i, s in ipairs({ -1, 1 }) do
        if not put("Wood Gate Leaf " .. i, "wood_gate_leaf", off(P.gate, s * 2.0, 0), { yaw = s > 0 and 180 or 0 }) then forge.scene.spawn("Wood Gate Leaf " .. i, off(P.gate, s * 2.0, 0, 2.2), vec3(4.0, 4.4, 0.3), none, "metal_dark", false) end
        forge.scene.spawn("Wood Gate Col " .. i, off(P.gate, s * 2.0, 0, 2.2), vec3(0.001, 0.001, 0.001), vec3(2.0, 2.2, 0.2), "metal", false, nil, { kinematic = true, shadow = false })
    end
    block("Wood Gate L", off(P.gate, -14, 0), 20, 6, 1.2) block("Wood Gate R", off(P.gate, 14, 0), 20, 6, 1.2)
    if forge.nav then forge.nav.block_box(P.gate.x, P.gate.z, 5.0, 0.8, 0) end
    put("Wood Mast", "wood_mast", off(P.mast, 0, 0), { draw_distance = 700 }, "srf_mast")
    block("Wood Mast Col", off(P.mast, 0, 0), 2.4, 8, 2.4)
    Interact.add({ id = "w_mast", pos = off(P.mast, 0, 2.4, 1.1), radius = 3.0, prompt = "E  Pull the plug", enabled = function() return LAND.id() == "wood" and M().gate and not M().mast and not FOES.fighting() and (not BOSS.there() or BOSS.dead()) end, use = W.unplug })
    BOSS.build(P.yard, function(x, z) return on(x, z) end)
    -- the capsule at the end of the line
    local t = off(S, -7.5, -8.0)
    local g = off(P.gate, 6.5, 9.0) -- another below the gate: what waits behind it, one tries more than once
    REBORN.add("wood_gate", g.x, g.y + 0.03, g.z, 180, vec3(0.10, 0.34, 0.95), vec3(g.x, g.y + 0.95, g.z + 2.4))
    REBORN.add("wood", t.x, t.y + 0.03, t.z, 180, vec3(0.10, 0.34, 0.95), vec3(t.x, t.y + 0.95, t.z + 2.4))
    PACK.mem().free.wood = true -- (SPARK has been here before us)
    Interact.add({ id = "capsule_wood", pos = vec3(t.x, t.y + 1.1, t.z), radius = 3.0, body = "Tube wood Solid", prompt = "E  The capsule", enabled = function() return LAND.id() == "wood" end,
        use = function() BOOK.opened("wood") forge.hud.open_book("body") end })
    Interact.add({ id = "w_chair", pos = off(S, -3.0, -6.9, 0.7), radius = 2.0, prompt = "E  Sit for a while", enabled = function() return LAND.id() == "wood" and forge.scene.exists("Wood Chair") end, use = W.sit })
    -- finds
    for i, q in ipairs(W.SPOTS) do
        local s = { id = "h_" .. i, land = "wood", kind = q[1], n = q[2], at = on(q[3], q[4], 0.02), plan = q[5] }
        if not PACK.byId[s.id] then PACK.spot(s) end
        PACK.show(s)
    end
    forge.nav.finish()
    COMBAT.onPulse = W.pulsed
    -- three tapes somebody spoke in the winter of the lamps; together they name a place
    for i, q in ipairs(W.TAPES) do
        local at = off(q[1], q[2], q[3], q[4])
        put("Wood Tape " .. i, "wood_cassette", M().got["tape" .. i] and vec3(0, -80, 0) or at, { shadow = false, draw_distance = 40 }, "itm_plan")
        q.pos = at
        Interact.add({ id = "tape_" .. i, pos = at + vec3(0, 0.2, 0), radius = 2.2, prompt = "E  A tape", enabled = function() return LAND.id() == "wood" and not M().got["tape" .. i] end, use = function() W.tape(i) end })
    end
    W.boat = off(P.cabin_lake, 17, -2)
    put("Wood Boat", "spl_boat", W.boat, { yaw = 115, collider = "mesh" })
    Interact.add({ id = "w_boat", pos = W.boat + vec3(0, 0.7, 0), radius = 3.0, prompt = "E  Under the bench", enabled = function() return LAND.id() == "wood" and W.tapes() == 3 and not M().got.boat end, use = function()
        M().got.boat = true sound("grab", 0.8, 0.9)
        for _, d in ipairs({ { "glass", 2 }, { "scrap", 4 }, { "wire", 3 } }) do W.drop(d[1], d[2], W.boat + vec3(1.6 * math.random() - 0.8, 0, -1.8)) end
        forge.hud.toast("Somebody meant to come back for this", 4.0) VAULT.autosave() end })
    -- rings for the hook: up to things one sees from elsewhere
    for _, r in ipairs({ { P.lookout, 0, 0, 5.6, 0, 1.0, 5.2 }, { P.mill, 10.2, 0, 5.4, 6, 0, 5.4 }, { P.moth, 4.8, 0, 3.8, 2.2, 0, 3.6 }, { P.station, -6.4, -5, 4.6, -3, -5, 5.0 } }) do
        HOOK.ring({ at = off(r[1], r[2], r[3], r[4]), land = off(r[1], r[5], r[6], r[7] + 0.95) })
    end
end
-- the hall's walls round its two doors: x, z from its middle, half widths
W.HALL = { { -3.8, -4.5, 2.2, 0.3 }, { 3.8, -4.5, 2.2, 0.3 }, { -2.1, 4.5, 3.9, 0.3 }, { 5.1, 4.5, 0.9, 0.3 }, { -6, 0, 0.3, 4.5 }, { 6, 0, 0.3, 4.5 } }
W.TAPES = { { P.mill, -3.5, 2.5, 0.9 }, { P.moth, -2.0, 1.0, 0.95 }, { P.lookout, 0.4, 0.2, 5.25 } }
W.SPOTS = { -- kind, how many, x, z, a plan with it
    { "scrap", 2, P.mill.x + 9, P.mill.z + 6 }, { "wire", 2, P.mill.x - 8, P.mill.z - 7 }, { "scrap", 3, P.mill.x - 14, P.mill.z + 9 }, { "glass", 1, P.nursery.x + 12, P.nursery.z + 14 }, { "glass", 1, P.nursery.x - 14, P.nursery.z + 9 },
    { "wire", 1, P.nursery.x + 20, P.nursery.z - 9 }, { "scrap", 2, P.lookout.x + 2, P.lookout.z - 3, "lantern" }, { "wire", 2, P.hollow.x - 9, P.hollow.z + 6 }, { "scrap", 2, P.hollow.x + 11, P.hollow.z + 5 }, { "scrap", 1, P.boot.x + 7, P.boot.z - 5 },
    { "scrap", 2, P.cabin_lake.x + 9, P.cabin_lake.z - 7 }, { "wire", 1, P.cabin_wood.x - 6, P.cabin_wood.z - 5 }, { "scrap", 2, P.yard.x - 15, P.yard.z + 9 }, { "glass", 1, P.yard.x + 14, P.yard.z - 9 }, { "scrap", 2, 2208, 60 }, { "wire", 1, 2436, 118 },
    { "scrap", 2, 2246, -96 }, { "scrap", 1, 2420, -12 }, { nil, 0, 2180, 60 }, { nil, 0, 2264, 128 }, { nil, 0, 2452, 90 }, { nil, 0, 2390, -100 }, { nil, 0, 2226, 10 }, { nil, 0, 2366, -14 },
}

-- the fallen trunk: k 0 across the way .. 1 rolled aside; solid where it lies, not while it rolls
function W.placeTrunk(k)
    if not forge.scene.exists("Wood Trunk") then return end
    local H = P.cabin_wood
    local from, to = off(H, 1.2, 3.4), off(H, 4.6, 5.6)
    forge.scene.setPosition("Wood Trunk", off(H, 1.2 + 3.4 * k, 3.4 + 2.2 * k, 0.1))
    forge.scene.setRotation("Wood Trunk", vec3(360 * k, 70 + 40 * k, 0)) -- it rolls about its own length
    if forge.scene.exists("Wood Trunk Col") then
        forge.scene.destroy("Wood Trunk Col")
        if forge.nav and forge.nav.open_box then
            forge.nav.open_box(from.x, from.z, 2.75, 0.6, 70) forge.nav.open_box(to.x, to.z, 2.75, 0.6, 110)
        end
    end
    if k == 0 or k >= 1 then
        block("Wood Trunk Col", k == 0 and from or to, 5.5, 1.1, 1.2, 70 + 40 * k)
        if forge.nav then forge.nav.finish() end
    end
end

-- ---- the glove's pulse shifts what nothing else moves ------------------------------------------------------------------------------------------
function W.pulsed(at, way)
    if LAND.id() ~= "wood" or M().trunk or flat(at, P.cabin_wood) > 5.5 then return end
    M().trunk = true
    W.trunkT = 0.0
    sound("impact_hard", 1, 0.5) sound("lift_groan", 0.8, 1.2)
    W.placeTrunk(0.001)
    if M().stones >= 3 then W.say("hb.lake") end
    VAULT.autosave()
end
function W.tapes() local n = 0 for i = 1, 3 do if M().got["tape" .. i] then n = n + 1 end end return n end
function W.tape(i)
    M().got["tape" .. i] = true
    forge.scene.setPosition("Wood Tape " .. i, vec3(0, -80, 0))
    sound("charge_click", 0.8, 0.8)
    W.say("ft." .. i)
    QUESTS.begin("wood_tapes")
    VAULT.autosave()
end
function W.unplug()
    M().mast = true
    sound("clunk", 1, 0.6) sound("power_down", 1, 0.6)
    W.knocks = 0.0
    VAULT.autosave()
end
function W.sit() -- in the chair by the stove: the light goes, or comes back
    W.evening = (W.evening or 0) > 0.5 and 0 or 1
    W.seated = 0.0
    if W.evening == 1 then W.say(M().home.wren and "hw.music" or "hb.2") end
end
local function sitting(dt) -- one looks out of the door for as long as the light takes
    W.seated = W.seated + dt
    local c = off(S, -3.0, -6.9, 1.25)
    local t = W.seated
    local v = forge.player.velocity()
    if t > 13 or t > 1.0 and v:length() > 0.8 then W.seated = nil forge.hud.set_bars(0) return end
    forge.hud.set_bars(math.min(t, 1) * 0.5)
    forge.camera.shot(vec3(c.x, c.y + 0.02 * math.sin(t * 0.8), c.z + 0.6), vec3(c.x + 2.5 + 0.12 * t, c.y + 0.25, c.z - 9), 58)
end

-- ---- pushing through leaves: it rustles, bits fly, and a bush holds one back ----------------------------------------
local brush = { next = 0, rustle = 0, bits = 0 }
local LEAF = { bush = vec3(0.16, 0.26, 0.07), sapling = vec3(0.14, 0.24, 0.09), fern = vec3(0.22, 0.30, 0.08), weed = vec3(0.34, 0.32, 0.10) }
local function updateBrush(dt, pp)
    brush.next, brush.rustle, brush.bits = brush.next - dt, brush.rustle - dt, brush.bits - dt
    if brush.next > 0 then return end
    brush.next = 0.1
    local feet = vec3(pp.x, pp.y - 0.9, pp.z)
    local kind = forge.world.brush(feet, 0.25)
    W.brushing = kind
    if not kind then return end
    local thick = kind == "bush" or kind == "sapling"
    if thick then forge.player.wade(0.75) end
    local v = forge.player.velocity()
    if v.x * v.x + v.z * v.z < 0.6 then return end
    if brush.rustle <= 0 then
        brush.rustle = 0.3 + 0.15 * math.random()
        sound("rustle_" .. math.random(3), thick and 0.7 or 0.4, 0.85 + 0.3 * math.random())
    end
    if brush.bits <= 0 then
        brush.bits = 0.25
        forge.fx.burst(vec3(feet.x, feet.y + (thick and 0.7 or 0.35), feet.z), thick and 5 or 2, LEAF[kind])
    end
end

-- ---- every frame ----------------------------------------------------------------------------------------------------------------------------------
function W.update(dt, pp)
    local m = M()
    m.clock = m.clock + dt
    if speaking then
        speaking.left = speaking.left - dt
        if speaking.left <= 0 then W.next() end
    end
    if not m.greeted and m.clock > 5 then m.greeted = true VOICE.say("h.in", { p = 2, once = true }) end
    updateGuide(dt, pp)
    if forge.input.pressed("g") and not CINEMA.active then W.askWay() end
    updateTrail(dt)
    updateCamps(dt, pp)
    BOSS.update(dt, pp)
    updateDrops(dt, pp)
    updateTill(dt)
    updateBrush(dt, pp)
    gestures()
    if W.seated then sitting(dt) end
    if pp.y - 0.9 < D.water - 1.15 and not CINEMA.active then VAULT.respawn("water", D.water) return end -- the lake is deep
    -- the lamps breathe; the one in the hollow turns
    for _, l in ipairs(W.LAMPS) do
        if not m.lamps[l.id] and flat(pp, l.at) < 120 then
            local k = 0.85 + 0.15 * math.sin(m.clock * 2.2 + l.at.x)
            forge.render.light("wood_lamp_" .. l.id, l.top, AMBER * (3.2 * k), 30)
            if flat(pp, l.at) < 14 then VOICE.say("h.near", { once = true, p = 2 }) end
        end
    end
    forge.render.light("wood_stove", off(S, -4.6, -7.0, 0.8), vec3(7, 3.0, 0.8) * (0.8 + 0.2 * math.sin(m.clock * 7.3)) * (m.talk.bram and 1 or 0.15), 7)
    local late = W.evening == 1 and 1.6 or 1.0
    if m.home.wren then forge.render.light("wood_string", off(S, 1, -5.4, 2.8), vec3(5.0, 3.4, 1.6) * late, 9 * late) end
    -- the lake cabin: stones in the basket
    if m.stones < 3 and flat(pp, P.cabin_lake) < 30 then
        local n, b = 0, off(P.cabin_lake, 3.4, -1.6)
        for i = 1, 3 do
            local s = "Wood Stone " .. i
            if forge.scene.exists(s) and forge.player.holding() ~= s and flat(forge.scene.getPosition(s), b) < 1.15 then n = n + 1 end
        end
        if n > m.stones then
            m.stones = n
            sound("thunk", 1, 0.7)
            if n == 2 then W.say("hb.stone") elseif n == 3 then W.say("hb.lake") sound("lift_groan", 0.8) VAULT.autosave() end
        end
    end
    if m.stones >= 3 then W.lakeK = math.min(1, (W.lakeK or 0) + dt * 0.08) end
    local k = W.lakeK or 0
    k = k * k * (3 - 2 * k)
    local at = hung("lake", 25.5 * k) + vec3(0, 0.03 * math.sin(m.clock * 0.9), 0) -- along its cable, to just short of the pylon
    forge.scene.setPosition("Wood Cabin L", at)
    forge.scene.setPosition("Wood Cabin L Col", at + vec3(0, 1.2, 0))
    if m.trunk and W.trunkT and W.trunkT < 1 then
        W.trunkT = math.min(1, W.trunkT + dt * 1.4)
        W.placeTrunk(W.trunkT < 1 and 1 - (1 - W.trunkT) ^ 2 or 1)
    end
    if W.lineWhole() then W.wheel = ((W.wheel or 0) + dt * 40) % 360 forge.scene.setRotation("Wood Wheel", vec3(0, W.wheel, 0)) end
    -- the gate
    W.gateK = W.gateK or (m.gate and 1 or 0)
    if m.gate and W.gateK < 1 then W.gateK = math.min(1, W.gateK + dt * 0.35) if W.gateK >= 1 then sound("clunk", 1, 0.5) end end
    for i, s in ipairs({ -1, 1 }) do
        local up = forge.scene.has_model("wood_gate_leaf") and 0 or 2.2
        forge.scene.setPosition("Wood Gate Leaf " .. i, off(P.gate, s * (2.0 + 3.6 * W.gateK), 0, up))
        forge.scene.setPosition("Wood Gate Col " .. i, off(P.gate, s * (2.0 + 3.6 * W.gateK), 0, 2.2))
    end
    if flat(pp, P.gate) < 14 then
        if not m.gate then VOICE.say("h.gate", { once = true, p = 2 }) end
        if m.gate and pp.z < P.gate.z - 3 then m.crossed = true end
    end
    -- the mast blinks, until it is unplugged; then somebody knocks
    local red = not m.mast and (m.clock % 2.4) < 0.5
    forge.render.light("wood_mast", off(P.mast, 0, 0, 33), red and vec3(60, 4, 2) or none, 45)
    if W.knocks then
        local before = W.knocks
        W.knocks = W.knocks + dt
        for _, t in ipairs({ 3.0, 3.45, 6.2, 6.65 }) do if before < t and W.knocks >= t then sound("thunk", 0.8, 1.7) end end
        if before < 9 and W.knocks >= 9 then forge.hud.toast("Somebody knocked. From below, and far away.", 6.0) end
        if W.knocks > 16 then W.knocks = nil forge.hud.toast("The wood is yours. The road on is still being built.", 7.0) end
    end
end

-- ---- coming, going, keeping -------------------------------------------------------------------------------------------------------------------------
W.CP = nil
VAULT.checkpoints[#VAULT.checkpoints + 1] = { z = -1e9, pos = vec3(S.x + 1, S.y + 1.0, S.z - 15.5), area = "wood" }
W.CP = #VAULT.checkpoints
function W.enter()
    VAULT.setCp(W.CP, true)
    for _, l in ipairs(W.LAMPS) do lampLight(l) end
    COMBAT.onDeath = function(from) VAULT.respawn("broken") end
    if QUESTS and QUESTS.mem == nil then QUESTS.mem = true end
end
function W.leave() COMBAT.onDeath = nil for _, n in ipairs({ "wood_guide", "wood_stove", "wood_string", "wood_mast", "wood_lamp_mill", "wood_lamp_hollow", "wood_lamp_nursery" }) do forge.render.clear_light(n) end end
function W.resume()
    W.build()
    W.lakeK = M().stones >= 3 and 1 or 0
    W.gateK = nil
    if M().gate then W.openGate(true) end
    W.trunkT = M().trunk and 1 or nil
    W.dressHome()
    W.placeTrunk(M().trunk and 1 or 0)
    BOSS.reset()
    forge.player.teleport(W.stand(VAULT.checkpoints[W.CP].pos))
    forge.player.set_yaw(0, 0)
    forge.view.set("third")
end
function W.arrive() -- out of the cabin: the picture comes back, and one stands on Bram's platform
    W.build()
    forge.player.teleport(off(S, -0.5, -2.6, 1.05)) -- up from the platform, in at the hall's south door
    forge.player.set_yaw(0, -2)
    forge.view.set("third")
    W.fade = 1.0
    PACK.mem().map = true
end
local update = W.update
function W.update(dt, pp)
    if W.fade then
        W.fade = W.fade - dt * 0.45
        forge.hud.set_fade(math.max(W.fade, 0))
        if W.fade <= 0 then W.fade = nil end
    end
    update(dt, pp)
end
-- one line of the save: "key:value;..." ; tables as key.sub
function W.save()
    local out = {}
    for k, v in pairs(M()) do
        if type(v) == "table" then for s, x in pairs(v) do out[#out + 1] = k .. "." .. s .. ":" .. tostring(x) end
        elseif k ~= "clock" or v > 0 then out[#out + 1] = k .. ":" .. (type(v) == "number" and string.format("%.4g", v) or tostring(v)) end
    end
    table.sort(out)
    return table.concat(out, ";")
end
function W.load(text)
    WOOD_MEM = fresh()
    local function value(v) if v == "true" then return true elseif v == "false" then return false end return tonumber(v) or v end
    for k, v in (text or ""):gmatch("([%w_%.]+):([^;]*)") do
        local a, b = k:match("^(%w+)%.([%w_]+)$")
        if a then if type(WOOD_MEM[a]) == "table" then WOOD_MEM[a][b] = value(v) end
        elseif WOOD_MEM[k] ~= nil or k == "asked" or k == "greeted" or k == "crossed" then WOOD_MEM[k] = value(v) end
    end
end
function W.reset() WOOD_MEM = fresh() speaking, trail = nil, nil guide.s, guide.shown = 6, 0 W.placeTill() W.placeTrunk(0) W.gateK, W.lakeK, W.trunkT, W.knocks = nil, nil, nil, nil W.evening, W.seated = 0, nil BOSS.reset() end
W.tube = function(from) return from and flat(from, P.yard) < 40 and REBORN.tubes.wood_gate or REBORN.tubes.wood end
quests()
