-- book.lua - what stands in the book (ADR-045): the map, the body, one's things, the store. The host
-- draws it and asks: BOOK.view(page), BOOK.act(action, id), BOOK.may(). Nothing in here judges: a part
-- has a maker, not a worth.
BOOK = { at = nil } -- at: the capsule it was opened at (key of a tube), else nil
local B = BOOK
local PLACES = { { "legs", "LEGS" }, { "arm", "SECOND ARM" }, { "eyes", "EYES" }, { "heart", "HEART" }, { "skin", "SKIN" }, { "voice", "VOICE" } }

-- ---- the map: SPARK draws what he has flown over ----------------------------------------------------
-- bounds and cell as in assets/maps/*.map (tools/gen_maps.py)
B.SHEETS = {
    { id = "vault", name = "THE VAULT", x0 = -10, z0 = -182, x1 = 10, z1 = 8, cell = 4, sight = 7 },
    { id = "valley", name = "THE VALLEY", x0 = 333, z0 = -67, x1 = 467, z1 = 67, cell = 6, sight = 17 },
    { id = "dam", name = "THE DAM", x0 = 740, z0 = -190, x1 = 872, z1 = 62, cell = 6, sight = 20 },
    { id = "wood", name = "THE HOLLOW WOOD", x0 = 2070, z0 = -250, x1 = 2570, z1 = 262, cell = 14, sight = 36 },
    { id = "lands", name = "THE LANDS", x0 = 0, z0 = 0, x1 = 24, z1 = 10, cell = 1 },
}
for _, s in ipairs(B.SHEETS) do
    s.cols, s.rows = math.ceil((s.x1 - s.x0) / s.cell), math.ceil((s.z1 - s.z0) / s.cell)
end
BOOK_FOG = BOOK_FOG or {} -- sheet -> { [cell index] = true }
BOOK_PINS = BOOK_PINS or {} -- "x,z" of places one has marked, by sheet
local function sheet(id) for _, s in ipairs(B.SHEETS) do if s.id == id then return s end end end
function B.sheetAt(p)
    for _, s in ipairs(B.SHEETS) do
        if s.sight and p.x >= s.x0 and p.x <= s.x1 and p.z >= s.z0 and p.z <= s.z1 then return s end
    end
end
function B.see(s, x, z, r)
    local fog = BOOK_FOG[s.id] or {}
    BOOK_FOG[s.id] = fog
    local n = math.ceil(r / s.cell)
    local cx, cz = math.floor((x - s.x0) / s.cell), math.floor((z - s.z0) / s.cell)
    for j = cz - n, cz + n do
        for i = cx - n, cx + n do
            local dx, dz = s.x0 + (i + 0.5) * s.cell - x, s.z0 + (j + 0.5) * s.cell - z
            if i >= 0 and j >= 0 and i < s.cols and j < s.rows and dx * dx + dz * dz <= r * r then fog[j * s.cols + i + 1] = true end
        end
    end
end
function B.seeAll(id)
    local s, fog = sheet(id), {}
    for i = 1, s.cols * s.rows do fog[i] = true end
    BOOK_FOG[id] = fog
end
local function fogOf(s)
    local r, fog = {}, BOOK_FOG[s.id] or {}
    for i = 1, s.cols * s.rows do r[i] = fog[i] and "1" or "0" end
    return table.concat(r)
end
local last = nil
function B.update(dt, pp) -- he has seen it, whether one has the map yet or not
    local s = B.sheetAt(pp)
    if not s then return end
    if not last or (last - pp):length() > 2.0 then
        last = pp
        B.see(s, pp.x, pp.z, s.sight)
        local dr = forge.scene.getPosition(VAULT.drone.name)
        if B.sheetAt(dr) == s then B.see(s, dr.x, dr.z, s.sight * 0.8) end
        local lands = sheet("lands")
        local x = ({ vault = 2, valley = 5.4, dam = 8.8, wood = 12.0 })[s.id]
        B.see(lands, x, 5, 2.6)
    end
end
local function marks(s)
    local r = {}
    local function add(kind, p, label) if p.x >= s.x0 and p.x <= s.x1 and p.z >= s.z0 and p.z <= s.z1 then r[#r + 1] = { kind = kind, x = p.x, z = p.z, label = label } end end
    for key, t in pairs(REBORN.tubes) do
        local c = math.floor((t.at.z - s.z0) / s.cell) * s.cols + math.floor((t.at.x - s.x0) / s.cell) + 1
        if (BOOK_FOG[s.id] or {})[c] then add(PACK.mem().free[tostring(key)] and "tube_free" or "tube", t.at, "") end
    end
    local l = PACK.mem().left
    if l then add("body", l.at, "your things") end
    if s.id == "valley" and Missions.status("signal") > 0 then add("person", vec3(394.5, 0, 13), "Wren") end
    if s.id == "dam" and ENDING and ENDING.mem().line > 0 then add("person", ENDING.near(0.75, 0, 2.1), "Bram") end
    for _, p in ipairs(BOOK_PINS[s.id] or {}) do add("pin", vec3(p[1], 0, p[2]), "") end
    for _, q in ipairs(QUESTS and QUESTS.places() or {}) do add("goal", vec3(q.x, 0, q.z), q.text) end
    return r
end
function B.marksAt(p) -- for the compass; nil where there is no sheet
    local s = B.sheetAt(p)
    return s and marks(s) or nil
end
local shown = nil
local function mapPage()
    local pp = forge.player.position()
    local here = B.sheetAt(pp)
    shown = shown or here and here.id or "lands"
    local s, sheets = sheet(shown), {}
    for _, q in ipairs(B.SHEETS) do if next(BOOK_FOG[q.id] or {}) then sheets[#sheets + 1] = { id = q.id, name = q.name } end end
    local you = nil
    if here == s then
        local l = forge.player.look()
        you = { x = pp.x, z = pp.z, yaw = l and math.deg(math.atan(l.x, -l.z)) or 0 }
    end
    return { sheets = sheets, sheet = s.id, fog = fogOf(s), you = you, marks = s.id == "lands" and {} or marks(s) }
end

-- ---- body, things, store ------------------------------------------------------------------------------
local function costs(p)
    local r, m = {}, PACK.mem()
    for _, k in ipairs(PACK.KINDS) do if p.cost[k] > 0 then r[#r + 1] = { PACK.WORD[k], m.have[k] + m.store[k], p.cost[k] } end end
    return r
end
local function detailOf(id)
    local p, m = PACK.PLANS[id], PACK.mem()
    local d = { title = p.name:upper(), maker = p.maker, text = p.text, costs = costs(p) }
    if m.made[id] and m.legs == id then d.costs, d.blocked = {}, "worn"
    elseif m.made[id] then d.costs = {} if B.at then d.action = "Put it on" else d.blocked = "at a capsule" end
    elseif not B.at then d.blocked = "at an open capsule"
    elseif p.great and B.at == "bench" then d.blocked = "at a capsule"
    else
        local ok, why = PACK.can(id)
        if ok then d.action = p.great and "Print it, and step in" or "Make it" else d.blocked = why end
    end
    return d
end
local function bodyPage()
    local rows, details, m = {}, {}, PACK.mem()
    for _, pl in ipairs(PLACES) do
        local any = false
        for _, id in ipairs(PACK.ORDER) do
            local p = PACK.PLANS[id]
            if p.place == pl[1] and m.plans[id] then
                any = true
                rows[#rows + 1] = { id = id, label = p.name, group = pl[2], value = m[pl[1]] == id and "WORN" or m.made[id] and "MADE" or "PLAN", mark = m[pl[1]] == id and "blue" or nil }
                details[id] = detailOf(id)
            end
        end
        if pl[1] == "legs" and any then
            rows[#rows + 1] = { id = "plain", label = "Plain legs", group = pl[2], value = m.legs == nil and "WORN" or "", mark = m.legs == nil and "blue" or nil }
            details.plain = { title = "PLAIN LEGS", maker = "maker: the capsule", text = "They came with the body. They walk, they run, they jump.", costs = {},
                              action = m.legs and B.at and "Put them on" or nil, blocked = m.legs == nil and "worn" or not B.at and "at a capsule" or nil }
        elseif not any then rows[#rows + 1] = { id = "none_" .. pl[1], label = "- - -", group = pl[2], value = "", dim = true } end
    end
    return rows, details
end
local function thingsPage()
    local rows, details, m = {}, {}, PACK.mem()
    for _, id in ipairs(PACK.ORDER) do
        local p = PACK.PLANS[id]
        if p.place == "gear" and m.plans[id] then
            rows[#rows + 1] = { id = id, label = p.name, group = "GEAR", value = m.gear[id] and "WORN" or "PLAN", mark = m.gear[id] and "blue" or nil }
            details[id] = detailOf(id)
        end
    end
    for id, h in pairs(PACK.HEARTS) do
        if m.hearts[id] then
            rows[#rows + 1] = { id = id, label = h.name, group = "KEPT", value = "1" }
            details[id] = { title = h.name:upper(), maker = "maker: not on file", text = h.text, costs = {} }
        end
    end
    for _, k in ipairs(PACK.KINDS) do
        if m.have[k] > 0 then
            rows[#rows + 1] = { id = "m_" .. k, label = PACK.WORD[k], group = "CARRIED", value = tostring(m.have[k]) }
            details["m_" .. k] = { title = PACK.WORD[k], costs = {}, text = "It stays with this body. When the body is gone in fire or in the deep, so is this. An open capsule can put it into the store." }
        end
    end
    return rows, details
end
local function storePage()
    local rows, details, m = {}, {}, PACK.mem()
    for _, k in ipairs(PACK.KINDS) do
        rows[#rows + 1] = { id = "in_" .. k, label = PACK.WORD[k], group = "CARRIED", value = tostring(m.have[k]), dim = m.have[k] == 0 }
        rows[#rows + 1] = { id = "out_" .. k, label = PACK.WORD[k], group = "IN THE STORE", value = tostring(m.store[k]), dim = m.store[k] == 0 }
        local t = "What goes in here goes into the line. It comes out of every capsule that is open."
        details["in_" .. k] = { title = PACK.WORD[k], text = t, costs = {}, action = m.have[k] > 0 and "Put it in" or nil }
        details["out_" .. k] = { title = PACK.WORD[k], text = t, costs = {}, action = m.store[k] > 0 and m.have[k] < PACK.MOST[k] and "Take it out" or nil }
    end
    return rows, details
end

-- Wren's bench: what he takes for what. Always the same, so that one can reckon with it.
B.DEALS = { { id = "t_wire", give = { "scrap", 2 }, get = { "wire", 1 } }, { id = "t_scrap", give = { "wire", 1 }, get = { "scrap", 1 } },
            { id = "t_glass", give = { "scrap", 4 }, get = { "glass", 1 } }, { id = "t_melt", give = { "glass", 1 }, get = { "scrap", 3 } } }
local function tradePage()
    local rows, details, m = {}, {}, PACK.mem()
    for _, t in ipairs(B.DEALS) do
        local ok = m.have[t.give[1]] >= t.give[2] and m.have[t.get[1]] + t.get[2] <= PACK.MOST[t.get[1]]
        rows[#rows + 1] = { id = t.id, label = t.get[2] .. " " .. PACK.WORD[t.get[1]], group = "WREN'S BENCH", value = "for " .. t.give[2] .. " " .. PACK.WORD[t.give[1]], dim = not ok }
        details[t.id] = { title = PACK.WORD[t.get[1]], text = "He weighs it in his hand, and nods.", costs = { { PACK.WORD[t.give[1]], m.have[t.give[1]], t.give[2] } }, action = ok and "Trade" or nil, blocked = not ok and "not enough" or nil }
    end
    for _, id in ipairs(PACK.ORDER) do
        local p = PACK.PLANS[id]
        if p.place == "gear" and m.plans[id] then rows[#rows + 1] = { id = id, label = p.name, group = "HE CAN MAKE", value = m.gear[id] and "WORN" or "PLAN" } details[id] = detailOf(id) end
    end
    return rows, details
end
local function trade(id)
    for _, t in ipairs(B.DEALS) do
        if t.id == id then
            local h = PACK.mem().have
            if h[t.give[1]] >= t.give[2] and h[t.get[1]] + t.get[2] <= PACK.MOST[t.get[1]] then
                h[t.give[1]], h[t.get[1]] = h[t.give[1]] - t.give[2], h[t.get[1]] + t.get[2]
                forge.audio.play("assets/sounds/thunk.wav", 0.6, 1.3)
            end
            return true
        end
    end
end

local TITLES = { trade = "THE BENCH", map = "THE MAP", body = "THE BODY", things = "THINGS", journal = "JOURNAL", store = "THE STORE" }
function B.may() return not (CINEMA.active or VAULT.isWon()) and (QUESTS and QUESTS.any() or PACK.mem().map or next(PACK.mem().plans) ~= nil or PACK.mem().have.scrap + PACK.mem().have.wire + PACK.mem().have.glass > 0) end
function B.view(page)
    local m, pages = PACK.mem(), {}
    B.seen = true
    if m.map then pages[1] = "map" end
    pages[#pages + 1] = "body"
    pages[#pages + 1] = "things"
    if QUESTS then pages[#pages + 1] = "journal" end
    if B.at == "bench" then pages[#pages + 1] = "trade" end
    if B.at then pages[#pages + 1] = "store" end
    if page == "trade" and B.at ~= "bench" then page = "things" end
    if page == "map" and not m.map or page == "store" and not B.at then page = "things" end
    local v = { title = TITLES[page], page = page, pages = pages, wallet = {}, rows = {}, details = {}, empty = "Nothing yet." }
    for _, k in ipairs(PACK.KINDS) do v.wallet[#v.wallet + 1] = { PACK.WORD[k], m.have[k], PACK.MOST[k] } end
    if page == "map" then v.map = mapPage()
    elseif page == "body" then v.rows, v.details = bodyPage()
    elseif page == "things" then v.rows, v.details = thingsPage()
    elseif page == "trade" then v.rows, v.details = tradePage()
    elseif page == "journal" then v.rows, v.details = QUESTS.journal()
    else v.rows, v.details = storePage() end
    return v
end
function B.act(action, id)
    local m = PACK.mem()
    if action == "sheet" then shown = id return end
    if action == "pin" then
        local x, z = id:match("^([-%d.]+),([-%d.]+)$")
        local pins = BOOK_PINS[shown] or {}
        BOOK_PINS[shown] = pins
        x, z = tonumber(x), tonumber(z)
        for i, p in ipairs(pins) do if (p[1] - x) ^ 2 + (p[2] - z) ^ 2 < 16 then table.remove(pins, i) return end end
        pins[#pins + 1] = { x, z }
        if #pins > 9 then table.remove(pins, 1) end
        return
    end
    if action ~= "use" and action ~= "use_all" then return end
    if QUESTS and id:match("^[qw]_") then QUESTS.follow(id) return end -- a journal row
    local way, kind = id:match("^(%a+)_(%a+)$")
    if way == "in" or way == "out" then
        local a, b = m.have, m.store
        if way == "out" then a, b = b, a end
        local n = math.min(action == "use_all" and 99 or 1, a[kind], way == "out" and PACK.MOST[kind] - m.have[kind] or 99)
        a[kind], b[kind] = a[kind] - n, b[kind] + n
        return
    end
    if B.at == "bench" and trade(id) then return end
    if not B.at then return end
    if id == "plain" then m.legs = nil CAPSULE.stepIn(B.at) return "close" end
    local p = PACK.PLANS[id]
    if not p or p.great and B.at == "bench" then return end
    if not (p.great and m.made[id]) and not PACK.make(id) then return end
    if p.great then PACK.wear(id) CAPSULE.stepIn(B.at, id) return "close" end
    forge.audio.play("assets/sounds/clunk.wav", 0.8, 1.1)
end
function B.opened(tube) B.at, shown = tube, nil end

-- ---- save, reset --------------------------------------------------------------------------------------
function B.save() -- the fog in fours: one hex digit each
    local r = {}
    for _, s in ipairs(B.SHEETS) do
        local bits, hex = fogOf(s), {}
        for i = 1, #bits, 4 do hex[#hex + 1] = string.format("%x", tonumber((bits:sub(i, i + 3) .. "000"):sub(1, 4), 2)) end
        r[#r + 1] = s.id .. ":" .. table.concat(hex)
    end
    return table.concat(r, ";")
end
function B.load(text)
    BOOK_FOG, last, shown = {}, nil, nil
    for id, hex in (text or ""):gmatch("(%a+):(%x+)") do
        local s, fog, i = sheet(id), {}, 0
        for h in hex:gmatch(".") do
            local v = tonumber(h, 16)
            for b = 3, 0, -1 do i = i + 1 if s and i <= s.cols * s.rows and v >> b & 1 == 1 then fog[i] = true end end
        end
        if s then BOOK_FOG[id] = fog end
    end
end
function B.reset() BOOK_FOG, BOOK_PINS, last, shown, B.at = {}, {}, nil, nil, nil end
