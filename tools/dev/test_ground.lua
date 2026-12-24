-- tools/dev/test_ground.lua - the dam and the valley: no hole in reach, an edge all round, something to find.
-- A small copy of tools/dev/audit_ground.lua (which finds more, and draws it): floods both lands on a 1 m grid
-- with what the player can do, asking the running physics. Run: tools/dev/gate.sh ground. Expect 15 PASS.
local function log(s) forge.log("T> " .. s) end
local function chk(label, ok, extra) log((ok and "PASS " or "FAIL ") .. label .. (extra ~= nil and (" [" .. tostring(extra) .. "]") or "")) end
local DOWN, G = vec3(0, -1, 0), 1.0
local rays = 0
local function ray(o, d, len)
    rays = rays + 1
    if rays % 12000 == 0 then coroutine.yield() end
    return forge.physics.raycast(o, d, len, true)
end
local function floorAt(x, z, from)
    local _, d = ray(vec3(x, from, z), DOWN, from + 40.0)
    if not d then return nil end
    return d >= 0.012 and from - d or false
end
local function free(ax, ay, az, bx, by, bz)
    local d = vec3(bx - ax, by - ay, bz - az)
    local len = d:length()
    return ray(vec3(ax, ay, az), d * (1 / len), len) == nil
end
local DIRS = {}
for x = -1, 1 do for z = -1, 1 do if x ~= 0 or z ~= 0 then DIRS[#DIRS + 1] = { x, z } end end end
for a = 0, 7 do for _, d in ipairs({ 3.0, 5.5 }) do DIRS[#DIRS + 1] = { math.floor(math.cos(a * math.pi / 4) * d + 0.5), math.floor(math.sin(a * math.pi / 4) * d + 0.5), d } end end
local function rise(d) local t = d / 7.0 if t < 0.455 then return 6.82 * t - 7.5 * t * t end return 1.55 - 10.5 * (t - 0.455) ^ 2 end

-- from: places to start at; wet(p) -> the water's level there; on: an earlier flood to go on with. Returns the
-- cells, where the ground ended, and what to go on with.
local function flood(from, wet, on)
    local seen, list, ends, i = on or {}, {}, {}, 1
    local function known(ix, iz, y)
        for _, h in ipairs(seen[ix * 4096 + iz] or {}) do if math.abs(h - y) < 0.5 then return true end end
    end
    local function add(ix, iz, y)
        if known(ix, iz, y) then return end
        local k = ix * 4096 + iz
        seen[k] = seen[k] or {}
        if ray(vec3(ix * G, y + 0.4, iz * G), vec3(0, 1, 0), 1.35) then return end
        table.insert(seen[k], y)
        local level = wet(vec3(ix * G, y, iz * G))
        if level and y < level - 0.4 then return end -- the water takes one
        list[#list + 1] = vec3(ix * G, y, iz * G)
    end
    for _, p in ipairs(from) do
        local ix, iz = math.floor(p.x + 0.5), math.floor(p.z + 0.5)
        local y = floorAt(ix, iz, p.y + 0.5)
        if y then add(ix, iz, y) end
    end
    while list[i] do
        local n = list[i]
        i = i + 1
        local edge = false
        for k, d in ipairs(DIRS) do
            if k > 8 and not edge then break end
            local x, z = n.x + d[1] * G, n.z + d[2] * G
            local top = n.y + (d[3] and math.max(rise(d[3]), 0.05) or 1.5)
            local y = floorAt(x, z, top + 0.9)
            if y == nil then
                if k <= 8 and not wet(vec3(x, n.y, z)) and free(n.x, n.y + 0.6, n.z, x, n.y + 0.6, z) and free(n.x, n.y + 1.6, n.z, x, n.y + 1.6, z) then ends[#ends + 1] = n end
            elseif y and y <= top then
                local up = math.max(y, n.y)
                if math.abs(y - n.y) > 0.6 then edge = true end
                if known(d[1] + math.floor(n.x + 0.5), d[2] + math.floor(n.z + 0.5), y) then goto next end
                local mx, my, mz = (n.x + x) * 0.5, d[3] and n.y + math.min(rise(d[3] * 0.5), 1.5) or up, (n.z + z) * 0.5
                if not d[3] then mx, mz = n.x, n.z end
                local ok = true
                for _, h in ipairs({ 0.5, 1.05, 1.6 }) do
                    ok = ok and (up == n.y and not d[3] or free(n.x, n.y + h, n.z, mx, my + h + 0.001, mz)) and free(mx, my + h, mz, x, math.max(y, d[3] and top - 0.1 or up) + h, z)
                end
                if ok and not ray(vec3(x, math.max(y, d[3] and top - 0.1 or up) + 1.6, z), DOWN, 1.3) then add(d[1] + math.floor(n.x + 0.5), d[2] + math.floor(n.z + 0.5), y) end
            elseif y == false or y then edge = true end
            ::next::
        end
    end
    return list, ends, seen
end
local function join(a, b) for _, p in ipairs(b) do a[#a + 1] = p end return a end
local function count(list, inside) -- how many cells fulfil it, and the first
    local n, first = 0, nil
    for _, p in ipairs(list) do if inside(p) then n = n + 1 first = first or p end end
    return n, first and string.format("%d, first %.0f %.1f %.0f", n, first.x, first.y, first.z) or 0
end
local function near(list, at) -- does one get within reach of it?
    for _, p in ipairs(list) do if (p.x - at.x) ^ 2 + (p.z - at.z) ^ 2 < 1.7 and math.abs(p.y - at.y) < 1.4 then return true end end
    return false
end
local function lost(land, list, past) -- finds of a land nobody can get at (or that lie on the wrong side of the gap)
    local out = {}
    for _, s in ipairs(PACK.spots) do if s.land == land and (s.past == "strider") == past and not near(list, s.at) then out[#out + 1] = s.id end end
    return out
end

local function dam()
    local function wet(p) for _, w in ipairs(SPILLWAY.WATERS) do if p.x >= w.x0 and p.x <= w.x1 and p.z >= w.z0 and p.z <= w.z1 and (not w.holds or w.holds(p)) then return w.level() end end end
    forge.scene.spawn("Test Gate", vec3(762.0, 2.6, -6.75), vec3(0.001, 0.001, 0.001), vec3(2.0, 1.6, 0.15), "metal", false, nil, { kinematic = true })
    coroutine.yield()
    local all, e1, on = flood({ VAULT.checkpoints[SPILLWAY.CP.plaza].pos }, wet)
    local n, s = count(all, function(p) return p.y > 8.0 end)
    chk("nobody gets from the yard to the crest while its gate is shut", n == 0 and #all > 1500, s)
    forge.scene.setPosition("Test Gate", vec3(0, -90, 0))
    forge.scene.setPosition("Spl Crown", vec3(762.0, 8.6, -6.75))
    for _ = 1, 5 do coroutine.yield() end
    local crest, e2 = flood({ vec3(762.0, 9.95, -26.0), vec3(774.0, 2.0, -7.5), vec3(800.0, 2.0, -26.0), vec3(825.0, 2.0, -8.5) }, wet, on)
    join(all, crest)
    n, s = count(all, function(p) return p.x > 841 and p.z < -20 and p.y > 8.0 end)
    chk("nor over the gap in the crest without the legs", n == 0, s)
    local beyond, e3 = flood({ vec3(850.0, 9.9, -31.5) }, wet, on)
    local function out(p) return (p.x < 747 or p.x > 868 or p.z > 45 or p.z < -52 or p.y > 16.5) and not (p.x < 760 and p.z > 29 and p.z < 34 and p.y < 2) end
    n, s = count(all, out)
    local m, t = count(beyond, out)
    chk("the canyon has an edge all round", n + m == 0 and #all > 4000, n > 0 and s or t)
    chk("the ground ends nowhere at the dam", #e1 + #e2 + #e3 == 0, #e1 + #e2 + #e3 > 0 and string.format("%.0f %.1f %.0f", (e1[1] or e2[1] or e3[1]).x, (e1[1] or e2[1] or e3[1]).y, (e1[1] or e2[1] or e3[1]).z) or #all)
    local l = lost("dam", all, false)
    chk("every find before the gap can be reached without them", #l == 0, table.concat(l, " "))
    l = lost("dam", beyond, true)
    local early = 0
    for _, q in ipairs(PACK.spots) do if q.past == "strider" and near(all, q.at) then early = early + 1 end end
    chk("and what is past it only past it", #l == 0 and early == 0, table.concat(l, " ") .. " " .. early)
    local have = { scrap = 0, wire = 0, glass = 0 }
    for _, q in ipairs(PACK.spots) do if q.land == "dam" and q.kind and q.at.y > 8.5 and q.at.z < -28.0 and q.at.x > 764 and q.at.x < 821 then have[q.kind] = have[q.kind] + q.n end end
    chk("the legs' parts lie on the crest before the gap", have.scrap >= 6 and have.wire >= 4 and have.glass >= 1, have.scrap .. " " .. have.wire .. " " .. have.glass)
    local y = floorAt(843.0, -12.0, 6.0)
    chk("there is ground beside the hall", y and y > 0.8 and y < 3.5, y)
    local soft, trees = 0, 0
    for _, g in ipairs(SPILLWAY_GREEN) do
        if g[1]:find("tree") and g[4] > -52 and g[2] > 747.7 and g[2] < 866 and near(all, vec3(g[2], g[3], g[4])) then
            trees = trees + 1
            if free(g[2] - 1.2, g[3] + 1.2, g[4], g[2] + 0.1, g[3] + 1.2, g[4]) then soft = soft + 1 end
        end
    end
    chk("the trees one gets to are solid", soft == 0, soft .. " of " .. trees)
end
local function valley()
    local list, ends = flood({ vec3(400, 1.0, 29), vec3(382, 1.0, -22), vec3(360, 1.0, -22) }, function() end)
    chk("the ground ends nowhere in the valley", #ends == 0 and #list > 4000, #ends > 0 and string.format("%.0f %.1f %.0f", ends[1].x, ends[1].y, ends[1].z) or #list)
    local n, s = count(list, function(p) return p.y > 8.5 or p.x < 348 or p.x > 452 or (math.abs(p.z) > 52 and p.y > -2) end)
    chk("the valley has an edge all round", n == 0, s)
    local l = lost("valley", list, false)
    chk("every find in the valley can be reached", #l == 0, table.concat(l, " "))
end
local function drops()
    chk("the drops are listed", DROPS ~= nil and #DROPS >= 6 and DROPS.at(vec3(372, 0, 0)).name == "ravine")
    local bad, n = {}, 0
    for _, d in ipairs(DROPS) do
        for i = 1, 5 do
            for j = 1, 7 do
                local x, z = d.x0 + (d.x1 - d.x0) * i / 6, d.z0 + (d.z1 - d.z0) * j / 8
                local _, h = ray(vec3(x, d.floor + (d.kind == "water" and 0.5 or 7.0), z), DOWN, 40.0)
                if d.kind == "rock" and d.name ~= "ravine" or d.name == "ravine" and math.abs(x - 372) < 3 and math.abs(z) < 40 then
                    n = n + 1
                    if not h or h > 9.0 then bad[#bad + 1] = string.format("%s %.0f %.0f", d.name, x, z) end
                elseif d.kind == "water" then
                    n = n + 1
                    local w
                    for _, b in ipairs(SPILLWAY.WATERS) do if x >= b.x0 and x <= b.x1 and z >= b.z0 and z <= b.z1 and math.abs(b.level() - d.floor) < 0.1 then w = true end end
                    if not w then bad[#bad + 1] = string.format("%s %.0f %.0f", d.name, x, z) end
                end
            end
        end
    end
    chk("and each has its bottom", #bad == 0, #bad .. " of " .. n .. " " .. (bad[1] or ""))
end

local co = coroutine.create(function()
    for _ = 1, 60 do coroutine.yield() end
    DBG.resume(SPILLWAY.CP.crest)
    for _ = 1, 40 do coroutine.yield() end
    dam()
    drops()
    DBG.resume(VAULT.facilityCps + 1)
    for _ = 1, 40 do coroutine.yield() end
    valley()
    chk("the player is alive and well after it", forge.player.position().y > -3.0)
    log("rays " .. rays)
    log("DONE")
end)
DBG.tick = function()
    if coroutine.status(co) == "dead" then return end
    local ok, err = coroutine.resume(co)
    if not ok then log("TEST ERROR " .. tostring(err)) log("DONE") end
end
