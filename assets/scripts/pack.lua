-- pack.lua - what one finds, carries, makes and loses (ADR-045).
--
-- MATERIALS (scrap, wire, glass) lie about in the world, PLANS are known once found and never lost,
-- a HEART is the one thing of its kind a great part needs: it stays with the mind. GREAT parts are
-- printed anew with every body. GEAR is made of materials alone, worn on this body and lost with it.
-- Dying leaves things behind or destroys them (FATE). The LEDGER keeps the world fair: what every plan
-- still needs must always be there somewhere, within reach; what was destroyed comes back, a few at a
-- time, where one is not looking.
PACK = {}
local P = PACK
P.KINDS = { "scrap", "wire", "glass" }
P.MOST = { scrap = 20, wire = 20, glass = 6 }
P.PLANS = {
    strider = { name = "Strider", place = "legs", great = true, heart = "coil", cost = { scrap = 6, wire = 4, glass = 1 }, maker = "maker: not on file",
        text = "A pair of legs. They carry a short, hard burst of speed, on the ground or once in the air. The drawing is old, the hand that made it was sure of itself." },
    collar = { name = "Cork collar", place = "gear", guards = "water", cost = { scrap = 3, wire = 1, glass = 0 }, maker = "maker: somebody at the dam",
        text = "Floats and a cartridge. It takes one drowning for you and brings you back to where you last stood. Then it is scrap." },
}
P.PLANS.drum = { land = "wood", name = "Drum legs", place = "legs", great = true, heart = "winch", cost = { scrap = 5, wire = 6, glass = 0 }, maker = "maker: Bram, ferryman",
    text = "Short, wide, and a drum of cable in each. They throw a hook at a ring and pull. They were somebody's, and they fit." }
P.PLANS.plate = { name = "Fall plate", place = "gear", guards = "broken", cost = { scrap = 4, wire = 1, glass = 0 }, maker = "maker: Wren",
    text = "A plate that gives way before one's own shell does. It takes one beating, and is scrap." }
P.PLANS.lantern = { land = "wood", name = "Lantern", place = "gear", cost = { scrap = 2, wire = 2, glass = 1 }, maker = "maker: a night shift", text = "It warms the air round it a little. Mist keeps off." }
P.ORDER = { "strider", "drum", "collar", "plate", "lantern" }
P.HEARTS = { coil = { name = "Drive coil", text = "Heavy for its size, and warm. There is only this one." },
             winch = { name = "Winch heart", text = "Two small drums on one axle, worn bright by a great many trips." } }

-- What becomes of what one had on: "left" lies there, "bank" the water carries it ashore, else it is gone.
local FATE = { hit = "gone", void = "gone", lava = "gone", scorch = "gone", short = "left", water = "bank", stuck = "keep", broken = "left" }

local function none() return { scrap = 0, wire = 0, glass = 0 } end
local function fresh()
    return { have = none(), store = none(), plans = {}, hearts = {}, made = {}, legs = nil, gear = {}, stored = {},
             taken = {}, back = {}, left = nil, free = {}, map = false, wait = 25.0 }
end
PACK_MEM = PACK_MEM or fresh()
function P.mem() return PACK_MEM end
local function M() return PACK_MEM end

-- ---- the spots: P.spot{ id, land, kind, n, at, plan } from the locations; at: near the ground, plan: found with it
P.spots, P.byId = {}, {}
function P.spot(s)
    P.spots[#P.spots + 1] = s
    P.byId[s.id] = s
end
for _, s in ipairs(PACK_SPOTS or {}) do P.spot(s) end -- (surface.lua, spillway.lua)
-- what lies there now: its own find until it is taken, later perhaps something that came back
local function lies(s)
    local r = M().back[s.id]
    if r then return r.kind, r.n end
    if not M().taken[s.id] and s.kind then return s.kind, s.n end
end
P.lies = lies
function P.land() -- where the player is: things elsewhere are out of reach
    return LAND.placeOf(forge.player.position())
end

-- ---- the ledger ---------------------------------------------------------------------------------
function P.need() -- all that every plan still open costs
    local n, land = none(), P.land()
    for id, p in pairs(P.PLANS) do -- (a plan of one land counts there only)
        if (not p.land or p.land == land) and not (p.great and M().made[id]) and not (M().gear[id] or M().stored[id]) then
            for k, v in pairs(p.cost) do n[k] = n[k] + v end
        end
    end
    return n
end
-- past = "strider": lies where one only gets with that part (beyond the crest's gap, 8.5 minutes of searching
-- for one piece of scrap in the owner's second play-through): it counts from the day the part is there.
local function reachable(s) return not s.past or M().made[s.past] == true end
P.reachable = reachable
function P.reach() -- all there is within reach
    local n, land = none(), P.land()
    for _, k in ipairs(P.KINDS) do n[k] = M().have[k] + M().store[k] end
    for _, s in ipairs(P.spots) do
        local kind, count = lies(s)
        if kind and s.land == land and reachable(s) then n[kind] = n[kind] + count end
    end
    local l = M().left
    if l and l.land == land then for _, k in ipairs(P.KINDS) do n[k] = n[k] + l.things[k] end end
    return n
end
function P.owed()
    local need, reach, o, any = P.need(), P.reach(), none(), false
    for _, k in ipairs(P.KINDS) do
        o[k] = math.max(need[k] - reach[k], 0)
        any = any or o[k] > 0
    end
    return o, any
end
-- One owed thing comes back: to an empty spot in this land that nobody is near. Which one is chance.
function P.repay()
    if P.land() == "vault" then return false end -- (one way up: nothing to go back for)
    local o, any = P.owed()
    if not any then return false end
    local pp, free = forge.player.position(), {}
    for _, s in ipairs(P.spots) do
        if s.land == P.land() and reachable(s) and not lies(s) and (s.at - pp):length() > 22.0 then free[#free + 1] = s end
    end
    if #free == 0 then return false end
    local kinds = {}
    for _, k in ipairs(P.KINDS) do if o[k] > 0 then kinds[#kinds + 1] = k end end
    local k, s = kinds[math.random(#kinds)], free[math.random(#free)]
    M().back[s.id] = { kind = k, n = math.min(o[k], k == "glass" and 1 or math.random(1, 2)) }
    P.show(s)
    forge.log("pack: " .. M().back[s.id].n .. " " .. k .. " came back at " .. s.id)
    return true
end

-- ---- having and making ---------------------------------------------------------------------------
function P.give(kind, n) -- returns how many fitted
    local m = M()
    local took = math.min(n, P.MOST[kind] - m.have[kind])
    m.have[kind] = m.have[kind] + took
    return took
end
function P.can(id) -- may it be made now? else: why not
    local p, m = P.PLANS[id], M()
    if not m.plans[id] then return false, "no plan" end
    if p.heart and not m.hearts[p.heart] then return false, "the " .. P.HEARTS[p.heart].name:lower() .. " is missing" end
    if p.great and m.made[id] then return false, "made" end
    if m.gear[id] then return false, "you wear one" end
    for _, k in ipairs(P.KINDS) do if m.have[k] + m.store[k] < p.cost[k] then return false, "not enough " .. k end end
    return true
end
function P.make(id)
    local ok, why = P.can(id)
    if not ok then return false, why end
    local p, m = P.PLANS[id], M()
    for _, k in ipairs(P.KINDS) do -- what one carries first, then the store
        local a = math.min(m.have[k], p.cost[k])
        m.have[k], m.store[k] = m.have[k] - a, m.store[k] - (p.cost[k] - a)
    end
    if p.great then m.made[id] = true else m.gear[id] = true end
    forge.log("pack: made " .. id)
    return true
end
function P.wear(id) M()[P.PLANS[id].place] = id end
function P.wears(id) return M().legs == id or M().gear[id] == true end

-- ---- dying ---------------------------------------------------------------------------------------
-- Something worn may take this death: then nothing happened but that it is used up.
function P.guard(how)
    for id in pairs(M().gear) do
        local g = P.PLANS[id].guards
        if g == how or g == "broken" and how == "hit" then -- (the plate is for falls as well)
            M().gear[id] = nil
            forge.log("pack: " .. id .. " took a death by " .. how)
            return P.PLANS[id].name
        end
    end
end
function P.died(how, at)
    local m, fate = M(), FATE[how] or "gone"
    if how == "hit" and at and at.x > 200 then fate = "left" end -- (the vault's shafts swallow it, a fall outdoors does not)
    P.lostSome = false
    if fate == "keep" then return fate end
    local things, any = none(), next(m.gear) ~= nil
    for _, k in ipairs(P.KINDS) do things[k], m.have[k] = m.have[k], 0 any = any or things[k] > 0 end
    local gear = m.gear
    m.gear = {}
    P.lostSome = any
    if fate == "bank" then at = SPILLWAY and SPILLWAY.bank and SPILLWAY.bank(at) end
    if not any then return fate end
    if fate == "gone" or not at then
        forge.log("pack: what was carried is gone")
        return "gone"
    end
    -- Where nobody gets down to alive it is no use: then it lies where one last stood, at the edge.
    local deep = DROPS and DROPS.at and DROPS.at(at)
    if deep and P.safe and (at.y < deep.floor + 7.0 or at.y < P.safe.y - 7.0) and LAND.placeOf(P.safe) == LAND.placeOf(at) then at = P.safe end
    local _, d = forge.physics.raycast(vec3(at.x, at.y + 0.2, at.z), vec3(0, -1, 0), 4.0)
    if d then at = vec3(at.x, at.y + 0.2 - d, at.z) end -- (on the ground, not at the height of one's belt)
    m.left = { at = at, land = P.land(), things = things, gear = gear } -- (one body waits: an older one is lost)
    P.showLeft()
    return fate
end
function P.takeBack()
    local m = M()
    if not m.left then return end
    for k, n in pairs(m.left.things) do P.give(k, n) end
    for id in pairs(m.left.gear) do m.gear[id] = true end
    m.left = nil
    P.showLeft()
    forge.audio.play("assets/sounds/pickup.wav", 0.9)
    forge.log("pack: taken back")
end

-- ---- in the world --------------------------------------------------------------------------------
local AWAY = vec3(0, -70, 0)
local MODEL = { scrap = "itm_scrap", wire = "itm_wire", glass = "itm_glass" }
local WORD = { scrap = "SCRAP", wire = "WIRE", glass = "GLASS" }
P.WORD = WORD
function P.show(s)
    local kind = lies(s)
    for _, k in ipairs(P.KINDS) do
        local n = "Find " .. s.id .. " " .. k
        if k == kind then
            if not forge.scene.exists(n) then
                forge.scene.spawn(n, s.at, vec3(1.45, 1.45, 1.45), vec3(0, 0, 0), "", false, MODEL[k], { yaw = (#s.id * 53 + s.at.x * 17) % 360, draw_distance = 60, shadow = false })
            end
            forge.scene.setPosition(n, s.at)
        elseif forge.scene.exists(n) then forge.scene.setPosition(n, AWAY) end
    end
end
function P.showLeft()
    local l = M().left
    forge.scene.setPosition("Pack Left", l and l.at or AWAY)
    forge.scene.setPosition("Pack Left Lamp", l and l.at or AWAY)
    if not l then forge.render.clear_light("pack_left") end
end
local function refresh()
    for _, s in ipairs(P.spots) do P.show(s) end
    P.showLeft()
end
function P.build()
    if P.built or not forge.scene.has_model("itm_scrap") then return end
    P.built = true
    for _, s in ipairs(P.spots) do -- each onto the ground under it
        local _, d = forge.physics.raycast(vec3(s.at.x, s.at.y + 0.9, s.at.z), vec3(0, -1, 0), 4.0)
        if d then s.at = vec3(s.at.x, s.at.y + 0.9 - d, s.at.z) end
    end
    for n, m in pairs({ ["Pack Left"] = "itm_pack", ["Pack Left Lamp"] = "itm_pack_lamp" }) do
        forge.scene.spawn(n, AWAY, vec3(1, 1, 1), vec3(0, 0, 0), "", false, m, { shadow = false })
    end
    local l = { id = "pack_left", pos = AWAY, radius = 2.4, prompt = "E  Take your things back",
                enabled = function() return M().left ~= nil end, use = P.takeBack }
    P.leftVerb = Interact.add(l)
    refresh()
end

-- Something came into one's hands: what, and what for if a plan waits for it. The first time says more.
function P.found(kind, n, id)
    if n <= 0 then return end
    local m = M()
    forge.audio.play("assets/sounds/pickup.wav", 0.7, 1.25)
    local text, first = "+" .. n .. "  " .. WORD[kind], P.total == 0
    P.total = P.total + n
    for _, pid in ipairs(P.ORDER) do
        local p = P.PLANS[pid]
        if m.plans[pid] and not m.made[pid] and not m.gear[pid] and p.cost[kind] > 0 then
            text = text .. "     " .. math.min(m.have[kind] + m.store[kind], p.cost[kind]) .. " of " .. p.cost[kind] .. " for the " .. p.name
            if P.can(pid) then text = text .. (p.great and "   -   an open capsule can print it" or "   -   enough to make it") end
            break
        end
    end
    if first and next(m.plans) == nil then text = text .. (kind == "scrap" and "     It mends a hull. And somebody who builds things would want it" or "     Somebody who builds things would want it") end
    forge.hud.toast(text, first and 5.0 or 2.6)
    if P.land() == "vault" then VOICE.say("r14.find", { p = 2, once = true, after = 0.8 }) end
    forge.log("pack: +" .. n .. " " .. kind .. " (" .. (id or "?") .. ")")
end
P.total = P.total or 0 -- (this session: the first find is explained)

-- What can be taken has a light of its own: it breathes, throws a spark now and then, and near by it lights the
-- ground. SPARK's blue, so that nobody takes it for one of KEEPER's lamps.
local GLOW = { scrap = vec3(0.55, 1.5, 2.6), wire = vec3(0.5, 1.7, 2.4), glass = vec3(0.8, 2.0, 2.4) }
local glintT = 0.0
function P.glints(dt, pp)
    glintT = glintT + dt
    local lamps = {}
    for i, s in ipairs(P.spots) do
        local dx, dz = s.at.x - pp.x, s.at.z - pp.z
        local d2 = dx * dx + dz * dz
        if d2 < 3600 then
            local kind = lies(s)
            if kind then
                local k = 0.5 + 0.5 * math.sin(glintT * 2.4 + i * 1.7)
                local n = "Find " .. s.id .. " " .. kind
                forge.scene.setEmissive(n, GLOW[kind] * (0.22 + 0.55 * k * k))
                -- it hangs over the ground and turns: nothing else out here does
                forge.scene.setPosition(n, vec3(s.at.x, s.at.y + 0.20 + 0.05 * math.sin(glintT * 1.7 + i), s.at.z))
                forge.scene.setRotation(n, vec3(14, (glintT * 46 + i * 70) % 360, 0))
                if d2 < 900 and math.random() < dt * 2.4 then
                    forge.fx.burst(vec3(s.at.x + (math.random() - 0.5) * 0.5, s.at.y + 0.12 + math.random() * 0.25, s.at.z + (math.random() - 0.5) * 0.5), 2, GLOW[kind] * 2.2)
                end
                if d2 < 625 then lamps[#lamps + 1] = { d2, s, kind, k } end
            end
        end
    end
    table.sort(lamps, function(a, b) return a[1] < b[1] end)
    for i = 1, 3 do -- (three lamps at most)
        local l = lamps[i]
        -- a ring round it once SPARK has noticed it (his blue, as where he would go)
        local ring = "Find Ring " .. i
        local marked = l and SPARK and SPARK_MEM.told[l[2].id]
        if marked and not forge.scene.exists(ring) then forge.scene.spawn(ring, l[2].at, vec3(1, 1, 1), vec3(0, 0, 0), "metal_blue", false, "spark_mark", { shadow = false }) end
        if forge.scene.exists(ring) then
            forge.scene.setPosition(ring, marked and l[2].at + vec3(0, 0.03, 0) or vec3(0, -90, 0))
            if marked then forge.scene.setRotation(ring, vec3(0, glintT * 24, 0)) forge.scene.setEmissive(ring, vec3(0.35, 1.3, 4.2) * (0.5 + 0.5 * l[4])) end
        end
        if l then forge.render.light("find_" .. i, l[2].at + vec3(0, 0.55, 0), GLOW[l[3]] * (0.9 + 0.7 * l[4]), 3.4)
        elseif P.lit and P.lit >= i then forge.render.clear_light("find_" .. i) end
    end
    P.lit = math.min(#lamps, 3)
end

local blink = 0.0
function P.update(dt, pp)
    if not P.built then return end
    local m = M()
    for _, s in ipairs(P.spots) do -- one walks over it
        local dx, dy, dz = s.at.x - pp.x, s.at.y - pp.y + 0.9, s.at.z - pp.z
        if dx * dx + dz * dz < 1.0 and dy * dy < 1.7 then
            local kind, n = lies(s)
            local took = kind and P.give(kind, n) or 0
            if took > 0 then
                if m.back[s.id] then m.back[s.id].n = n - took else m.taken[s.id] = true if took < n then m.back[s.id] = { kind = kind, n = n } m.back[s.id].n = n - took end end
                if m.back[s.id] and m.back[s.id].n <= 0 then m.back[s.id] = nil end
                P.show(s)
                P.found(kind, took, s.id)
                if s.plan and not m.plans[s.plan] then
                    m.plans[s.plan] = true
                    forge.hud.toast("A plan: " .. P.PLANS[s.plan].name:upper(), 4.0)
                end
            elseif kind and not P.full then P.full = kind forge.hud.toast("You cannot carry more " .. WORD[kind], 2.0) end
        end
    end
    if P.full and m.have[P.full] < P.MOST[P.full] then P.full = nil end
    P.glints(dt, pp)
    -- where one last stood for a moment: something worn brings one back there (P.guard)
    local ok = forge.player.grounded() and not CINEMA.active
    P.stood = ok and (P.stood or 0) + dt or 0
    if P.stood > 0.7 then P.safe = pp P.stood = 0 end
    m.wait = m.wait - dt
    if m.wait <= 0 then
        P.repay()
        m.wait = 20.0 + math.random() * 25.0
    end
    blink = blink + dt
    if m.left then
        local k = 0.5 + 0.5 * math.sin(blink * 3.0)
        P.leftVerb.pos = vec3(m.left.at.x, m.left.at.y + 0.5, m.left.at.z)
        forge.scene.setEmissive("Pack Left Lamp", vec3(0.5, 1.6, 5.0) * k)
        forge.render.light("pack_left", vec3(m.left.at.x, m.left.at.y + 0.6, m.left.at.z), vec3(0.5, 1.4, 4.0) * k, 4.5)
    end
end
function P.reset() PACK_MEM = fresh() if P.built then refresh() end end

-- ---- the save file: one line ---------------------------------------------------------------------
local function list(t) local r = {} for k, v in pairs(t) do if v then r[#r + 1] = tostring(k) end end table.sort(r) return table.concat(r, ",") end
local function three(t) return t.scrap .. "," .. t.wire .. "," .. t.glass end
function P.save()
    local m, back = M(), {}
    for id, r in pairs(m.back) do back[#back + 1] = id .. ":" .. r.kind .. ":" .. r.n end
    table.sort(back)
    local l = m.left
    return table.concat({ "h=" .. three(m.have), "s=" .. three(m.store), "p=" .. list(m.plans), "c=" .. list(m.hearts), "m=" .. list(m.made),
        "l=" .. (m.legs or ""), "g=" .. list(m.gear), "q=" .. list(m.stored), "x=" .. list(m.taken), "r=" .. table.concat(back, ","), "f=" .. list(m.free), "a=" .. (m.map and 1 or 0),
        "b=" .. (l and string.format("%.2f,%.2f,%.2f,%s,%s,%s", l.at.x, l.at.y, l.at.z, l.land, three(l.things), list(l.gear)) or "") }, ";")
end
function P.load(text)
    P.reset()
    local m, kv = M(), {}
    for k, v in (text or ""):gmatch("(%a)=([^;]*)") do kv[k] = v end
    local function numbers(s, into) local i = 0 for n in (s or ""):gmatch("%d+") do i = i + 1 if P.KINDS[i] then into[P.KINDS[i]] = tonumber(n) end end end
    local function names(s, into, ok) for n in (s or ""):gmatch("[%w_]+") do if not ok or ok[n] then into[n] = true end end end
    numbers(kv.h, m.have) numbers(kv.s, m.store)
    names(kv.p, m.plans, P.PLANS) names(kv.c, m.hearts, P.HEARTS) names(kv.m, m.made, P.PLANS)
    names(kv.g, m.gear, P.PLANS) names(kv.q, m.stored, P.PLANS) names(kv.x, m.taken) names(kv.f, m.free)
    if P.PLANS[kv.l or ""] then m.legs = kv.l end
    for id, k, n in (kv.r or ""):gmatch("([%w_]+):(%a+):(%d+)") do if P.byId[id] and P.MOST[k] then m.back[id] = { kind = k, n = tonumber(n) } end end
    m.map = kv.a == "1"
    local x, y, z, land, a, b, c, gear = (kv.b or ""):match("^([-%d.]+),([-%d.]+),([-%d.]+),(%a+),(%d+),(%d+),(%d+),?(.*)$")
    if x then
        m.left = { at = vec3(tonumber(x), tonumber(y), tonumber(z)), land = land, things = { scrap = tonumber(a), wire = tonumber(b), glass = tonumber(c) }, gear = {} }
        names(gear, m.left.gear, P.PLANS)
    end
    if P.built then refresh() end
end
