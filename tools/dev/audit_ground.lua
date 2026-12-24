-- tools/dev/audit_ground.lua - where can one get to on foot, and what is there? (run by audit_ground.py)
--
-- Included twice into a game started from a copy of the scripts: first before the scene is built (it then
-- notes every spawn: model, place, collider), later through the dev console with AUDIT.land set. Then it
-- floods a land from its checkpoints on a 0.5 m grid with what the player can do, asking the running
-- physics for every step, and logs entities ("A> E") and reached cells ("A> N"). Python does the rest.
if not AUDIT then
    AUDIT = { list = {}, by = {} }
    local A, S = AUDIT, forge.scene
    local spawn, setPosition, setRotation, setScale, destroy, setTexture = S.spawn, S.setPosition, S.setRotation, S.setScale, S.destroy, S.setTexture
    S.spawn = function(name, at, scale, half, tex, dynamic, mesh, opts)
        local e = { name = name, at = at, s = scale, half = half, tex = tex, dyn = dynamic, mesh = mesh, o = opts or {}, r = vec3(0, (opts or {}).yaw or 0, 0) }
        A.list[#A.list + 1] = e
        A.by[name] = e
        return spawn(name, at, scale, half, tex, dynamic, mesh, opts)
    end
    S.setPosition = function(name, at) if A.by[name] then A.by[name].at = at end return setPosition(name, at) end
    S.setRotation = function(name, r) if A.by[name] then A.by[name].r = r end return setRotation(name, r) end
    S.setScale = function(name, s) if A.by[name] then A.by[name].s = s end return setScale(name, s) end
    S.setTexture = function(name, t) if A.by[name] then A.by[name].tex = t end return setTexture(name, t) end
    S.destroy = function(name) if A.by[name] then A.by[name].gone = true end return destroy(name) end
    return
end

local A = AUDIT
local function out(s) forge.log("A> " .. s) end
local LANDS = {
    dam = { x0 = 735, x1 = 885, z0 = -200, z1 = 62, top = 45,
        prepare = function()
            SPILLWAY.mem().sl.latched, SPILLWAY.mem().sl.hold = true, 1e9
            DBG.resume(SPILLWAY.CP.crest)
        end,
        stages = { function() return { VAULT.checkpoints[SPILLWAY.CP.plaza].pos } end, -- the crown gate shut
            function() return { vec3(762.0, 9.95, -26.0), vec3(762.0, 9.95, -26.0) } end, -- the crest
            function() return { vec3(850.0, 9.9, -31.5) } end }, -- past the gap in the crest
        doors = { "Spl Cage Door", "Spl Crown" }, gate = vec3(762.0, 2.6, -6.75), -- (shut again for the first stage)
        water = function(p) for _, w in ipairs(SPILLWAY.WATERS) do if p.x >= w.x0 and p.x <= w.x1 and p.z >= w.z0 and p.z <= w.z1 and (not w.holds or w.holds(p)) then return w.level(), w.id end end end },
    valley = { x0 = 335, x1 = 465, z0 = -65, z1 = 65, top = 40,
        prepare = function() DBG.resume(VAULT.facilityCps + 1) end,
        stages = { function() return { vec3(400, 1.0, 29), vec3(400, 1.0, 20), vec3(382, 1.0, -22) } end,
            function() return { vec3(360, 1.0, -22) } end }, -- past the ravine (the bridge is out)
        doors = {}, water = function() end },
}
local L = LANDS[A.land or "dam"]
local DOWN, STEP, JUMP, G = vec3(0, -1, 0), 0.36, 1.5, 0.5
local rays = 0
local function ray(o, d, len) rays = rays + 1 return forge.physics.raycast(o, d, len, true) end
local function breathe() if rays > 60000 then rays = 0 coroutine.yield() end end

local cells, nodes, wallsSeen = {}, {}, {}
local function known(ix, iz, y)
    local c = cells[ix * 4096 + iz]
    if c then for _, n in ipairs(c) do if math.abs(n.y - y) < 0.3 then return n end end end
end
local function floorAt(x, z, from) -- first ground below `from`; nil: nothing there, false: `from` is inside something
    local _, d = ray(vec3(x, from, z), DOWN, from + 60.0)
    if not d then return nil end
    if d < 0.012 then return false end
    return from - d
end
-- free along a line at a height over the feet?
local function free(a, b, h, more)
    local o = vec3(a.x, a.y + h, a.z)
    local d = vec3(b.x, b.y + h, b.z) - o
    local len = d:length()
    if len < 0.01 then return true end
    local id, hit = ray(o, d * (1 / len), len + (more or 0))
    if id then
        local n = forge.scene.bodyName(id) or "?"
        if not wallsSeen[n] then wallsSeen[n] = 0 end
        if wallsSeen[n] < 12 and hit > 0.02 then -- (Python looks whether there is anything to see)
            wallsSeen[n] = wallsSeen[n] + 1
            local v = d * (1 / len)
            out(string.format("W %s|%.2f %.2f %.2f|%.3f %.3f %.3f|%.2f", n, o.x, o.y, o.z, v.x, v.y, v.z, hit))
        end
    end
    return not id
end
local function stands(x, y, z) -- room for the capsule, and how steep it is there
    if ray(vec3(x, y + 0.35, z), vec3(0, 1, 0), 1.4) then return nil end
    for _, h in ipairs({ 0.55, 1.35 }) do
        for _, d in ipairs({ vec3(1, 0, 0), vec3(-1, 0, 0), vec3(0, 0, 1), vec3(0, 0, -1) }) do
            if ray(vec3(x, y + h, z), d, 0.24) then return nil end
        end
    end
    local function near(dx, dz)
        local _, d = ray(vec3(x + dx, y + 0.5, z + dz), DOWN, 1.2)
        return d and d > 0.012 and y + 0.5 - d or nil
    end
    local a, b, c, e = near(-0.16, 0), near(0.16, 0), near(0, -0.16), near(0, 0.16)
    local function g(p, q) if p and q then return (q - p) / 0.32 end if p then return (y - p) / 0.16 end if q then return (q - y) / 0.16 end return 0 end
    local gx, gz = g(a, b), g(c, e)
    local flat = 0 -- a ledge as deep as the feet carries even beside a drop
    for _, v in pairs({ a, b, c, e }) do if math.abs(v - y) < 0.12 then flat = flat + 1 end end
    return (gx * gx + gz * gz > 1.42) and flat < 3 and "steep" or "ok"
end

local stage = 1
local walkQ, jumpQ, wi, ji = {}, {}, 1, 1
local function add(ix, iz, y, from, how)
    if known(ix, iz, y) then return end
    local x, z = ix * G, iz * G
    local level, body = L.water(vec3(x, y, z))
    local kind
    if level and y < level - 0.45 then kind = "w" -- into the water: taken
    else
        local s = stands(x, y, z)
        if not s then return end
        kind = s == "steep" and "s" or "o"
    end
    local n = { i = #nodes + 1, ix = ix, iz = iz, x = x, y = y, z = z, k = kind, from = from and from.i or 0, how = how, st = stage, drop = from and from.y - y or 0 }
    nodes[n.i] = n
    local key = ix * 4096 + iz
    cells[key] = cells[key] or {}
    table.insert(cells[key], n)
    if kind ~= "w" then
        if how == "j" then jumpQ[#jumpQ + 1] = n else walkQ[#walkQ + 1] = n end
    end
end
local voids = {}
local function void(n, ix, iz)
    local k = ix * 4096 + iz
    if not voids[k] then voids[k] = true out(string.format("V %.1f %.2f %.1f|%.1f %.1f|%d", n.x, n.y, n.z, ix * G, iz * G, n.i)) end
end
local DIRS = { { 1, 0 }, { -1, 0 }, { 0, 1 }, { 0, -1 }, { 1, 1 }, { -1, 1 }, { 1, -1 }, { -1, -1 } }
local FAR = {}
for a = 0, 15 do for _, d in ipairs({ 1.5, 2.5, 3.5, 4.5, 5.5 }) do FAR[#FAR + 1] = { math.floor(math.cos(a * math.pi / 8) * d / G + 0.5), math.floor(math.sin(a * math.pi / 8) * d / G + 0.5), d } end end
local function rise(d) -- how high over the start one is after d metres of a sprinting jump
    local t = d / 7.0
    if t < 0.455 then return 6.82 * t - 7.5 * t * t end
    return 1.55 - 10.5 * (t - 0.455) ^ 2
end
local function visit(n)
    local edge = false
    for _, d in ipairs(DIRS) do
        local ix, iz = n.ix + d[1], n.iz + d[2]
        local to = vec3(ix * G, n.y, iz * G)
        local y = floorAt(to.x, to.z, n.y + 0.9)
        if y == nil then
            if not L.water(to) and free(n, to, 0.6) and free(to, n, 0.6) and floorAt(to.x + 0.03, to.z + 0.04, n.y + 0.9) == nil then void(n, ix, iz) end
        elseif y and y <= n.y + (n.k == "s" and -0.05 or STEP * 1.35) then -- (a slope of 44 degrees rises 0.48 on 0.5 m)
            if n.y - y > 0.6 then edge = true end
            if not known(ix, iz, y) and free(n, vec3(to.x, math.max(y, n.y), to.z), 0.62) and free(n, vec3(to.x, math.max(y, n.y), to.z), 1.4) then add(ix, iz, y, n, "w") end
        elseif n.k == "o" then
            edge = true
            local high = floorAt(to.x, to.z, n.y + 1.95)
            if high and high <= n.y + JUMP and not known(ix, iz, high) and not ray(vec3(to.x, high + 1.6, to.z), DOWN, 1.4) then
                local up = vec3(n.x, high, n.z)
                if not ray(vec3(n.x, n.y + 0.9, n.z), vec3(0, 1, 0), high - n.y + 0.9) and free(up, vec3(to.x, high, to.z), 0.4) and free(up, vec3(to.x, high, to.z), 1.4) then add(ix, iz, high, n, "j") end
            end
        end
    end
    if edge and n.k == "o" then
        for _, f in ipairs(FAR) do
            local ix, iz, d = n.ix + f[1], n.iz + f[2], f[3]
            local top = n.y + math.max(rise(d), 0.05)
            local x, z = ix * G, iz * G
            local y = floorAt(x, z, top + 0.9)
            if y and y <= top and not known(ix, iz, y) then
                local mid = vec3((n.x + x) * 0.5, n.y + math.min(rise(d * 0.5), 1.5), (n.z + z) * 0.5)
                local over = vec3(x, math.max(y, top - 0.1), z)
                if free(n, mid, 0.5) and free(mid, over, 0.4) and free(n, mid, 1.6) and free(mid, over, 1.6) and free(n, mid, 1.05) and free(mid, over, 1.0) and free(n, mid, 1.3) and free(mid, over, 1.3)
                    and not ray(vec3(mid.x, mid.y + 1.6, mid.z), DOWN, 1.3) and not ray(vec3(over.x, over.y + 1.6, over.z), DOWN, 1.3) then add(ix, iz, y, n, "j") end
            end
        end
    end
    breathe()
end
local function flood()
    while wi <= #walkQ or ji <= #jumpQ do
        if wi <= #walkQ then wi = wi + 1 visit(walkQ[wi - 1]) else ji = ji + 1 visit(jumpQ[ji - 1]) end
    end
end

local function dump()
    local n = 0
    for _, e in ipairs(A.list) do
        local p = e.at
        if not e.gone and e.o.collider == "mesh" or (p.x > L.x0 - 400 and p.x < L.x1 + 400 and p.x > 200) and not e.name:find("^Grass ") then
            if p.x > 200 then
                n = n + 1
                out(string.format("E %s|%s|%s|%.3f %.3f %.3f|%.4f %.4f %.4f|%.3f %.3f %.3f|%.2f %.2f %.2f|%d %d %d", e.name, e.mesh or "", e.tex or "", p.x, p.y, p.z, e.s.x, e.s.y, e.s.z,
                    e.half.x, e.half.y, e.half.z, e.r.x, e.r.y, e.r.z, e.dyn and 1 or 0, e.o.collider == "mesh" and 1 or 0, e.o.kinematic and 1 or 0))
                if n % 400 == 0 then coroutine.yield() end
            end
        end
    end
    out("ENTITIES " .. n)
end
local function audit()
    L.prepare()
    for _ = 1, 40 do coroutine.yield() end
    for _, d in ipairs(L.doors) do forge.scene.setPosition(d, vec3(0, -90, 0)) end
    for _ = 1, 20 do coroutine.yield() end
    dump()
    for s, list in ipairs(L.stages) do
        stage = s
        if L.gate then
            if s == 1 then forge.scene.spawn("Audit Gate", L.gate, vec3(0.001, 0.001, 0.001), vec3(2.0, 1.6, 0.15), "metal", false, nil, { kinematic = true }) end
            if s == 2 then forge.scene.setPosition("Audit Gate", vec3(0, -90, 0)) end
            for _ = 1, 30 do coroutine.yield() end
        end
        for _, p in ipairs(list()) do
            local ix, iz = math.floor(p.x / G + 0.5), math.floor(p.z / G + 0.5)
            local y = floorAt(ix * G, iz * G, p.y + 0.5)
            if y then add(ix, iz, y, nil, "w") end
        end
        flood()
    end
    local row = {}
    for _, n in ipairs(nodes) do
        row[#row + 1] = string.format("%d,%d,%.2f,%s%s%d,%d", n.ix, n.iz, n.y, n.k, n.how, n.st, n.from)
        if #row == 40 then out("N " .. table.concat(row, ";")) row = {} if n.i % 2000 == 0 then coroutine.yield() end end
    end
    if #row > 0 then out("N " .. table.concat(row, ";")) end
    if A.more then A.more() end
    out("DONE " .. #nodes)
end
local co = coroutine.create(audit)
DBG.tick = function()
    if coroutine.status(co) == "dead" then return end
    local ok, err = coroutine.resume(co)
    if not ok then out("ERROR " .. tostring(err)) out("DONE 0") end
end
