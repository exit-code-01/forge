-- spark.lua - who SPARK is while nobody has sent him anywhere (ADR-049).
--
-- scene.lua flies him (stations, beams, catching). In between he is free, and this decides what he does: one ACT at
-- a time, picked from what has just happened round him. Every act answers three things each frame: where he wants
-- to be, what he looks at, and what face he makes. He is shy at first, hides when KEEPER speaks, copies one, cheers,
-- shows what he could do, points at what lies about, and falls asleep if one stands still too long.
--   SPARK.want(dt, p, at)  -> { at, look, keen, roll, spin }   (updateDrone, while he is free)
--   SPARK.face(dt, name, mood)                                   lids, fins, eye: always
SPARK = {}
local S = SPARK
local rnd, sin, cos, max, min = math.random, math.sin, math.cos, math.max, math.min
local function fresh() return { met = false, told = {}, shown = {}, copied = 0, keeper = 0, gazes = 0 } end
SPARK_MEM = SPARK_MEM or fresh()
local function M() return SPARK_MEM end
local act = nil          -- { id, t, secs, fn, rank }
local idle, still, gaze, coolGaze, nextWhim = 0.0, 0.0, 0.0, 0.0, 6.0
local seen = { held = nil, glass = 0, bells = 0, solved = nil, room = nil, hull = 1.0, taken = nil, speaking = nil }
local ctx = {}
local lastCall = -10.0

local function mix(a, b, k) return a + (b - a) * k end
local function ease(k) k = max(0, min(1, k)) return k * k * (3 - 2 * k) end
local function clock() return VOICE.clock or 0.0 end
function S.sound(n, vol, pitch)
    forge.audio.play_at("assets/sounds/spark_" .. n .. ".wav", forge.scene.getPosition(VAULT.drone.name), vol or 0.7, (pitch or 1.0) * (0.96 + 0.08 * rnd()))
    lastCall = clock()
end
local function call(n, every, vol) if clock() - lastCall > (every or 1.5) then S.sound(n, vol) end end

-- ---- where he may be: never in a wall. From one's head toward the wish, as far as it is free.
local function free(to)
    local h = vec3(ctx.p.x, ctx.p.y + 0.55, ctx.p.z)
    local d = to - h
    local l = d:length()
    if l < 0.05 then return to end
    local id, hit = forge.physics.raycast(h, d * (1 / l), l + 0.3)
    if hit and hit < l + 0.3 and id and id ~= 0 then
        local n = forge.scene.bodyName(id) or ""
        if not n:find("^Crate") and not n:find("^Heavy") and not n:find("^Rest ") then return h + d * (max(hit - 0.32, 0.25) / l) end
    end
    return to
end
local function home() -- beside one: at the edge of the view, or by the shoulder one does not look over
    local c = ctx
    local bob = 0.07 * sin(c.t * 1.9) + 0.04 * sin(c.t * 3.7)
    if c.third then return c.p - c.r * (0.86 + 0.08 * sin(c.t * 0.7)) + c.f * 0.50 + vec3(0, 0.78 + bob, 0) end
    return c.p + c.f * (1.75 - 0.05 * c.fast) - c.r * 1.22 + vec3(0, 0.52 + bob, 0)
end
local function face() return vec3(ctx.p.x, ctx.p.y + 0.60, ctx.p.z) end -- one's own
local function ahead(d) return ctx.p + ctx.f * d + vec3(0, 0.6, 0) end

-- ---- the acts. fn(t) -> at, look, mood, { roll =, keen =, spin = }; nil ends it. rank: what may interrupt what.
local function play(id, rank, secs, fn)
    if act and act.rank > rank and act.t < act.secs then return false end
    if act and act.over then act.over() end
    act = { id = id, rank = rank, secs = secs, t = 0.0, fn = fn }
    if id ~= "home" then forge.log("spark: " .. id) end
    return true
end
function S.now() return act and act.id or "home" end

-- He has found somebody awake. First from behind a crate.
local function meet()
    M().met = true
    local A, B = vec3(1.3, 0.0, 0.35), vec3(0.55, 0.0, 1.95)
    play("meets us", 9, 10.6, function(t)
        if t < 1.5 then return A + vec3(0, 0.28 + 0.62 * ease((t - 0.5) / 0.7), 0), face(), "shy", { keen = 40 } end
        if t < 2.3 then if t < 1.56 then call("scared", 0.2, 0.5) end return A + vec3(0, 0.25, -0.1), face(), "scared", { keen = 70 } end
        if t < 3.9 then return mix(A, vec3(1.95, 0, 0.75), ease((t - 2.3) / 0.8)) + vec3(0, 0.25 + 0.75 * ease((t - 2.7) / 0.8), 0), face(), "shy", { keen = 36, roll = 12 } end
        if t < 6.2 then
            if t > 5.0 and t < 5.06 then call("curious", 0.2) end
            return mix(vec3(1.95, 1.0, 0.75), free(ahead(1.35)), ease((t - 3.9) / 1.6)) + vec3(0, 0.05 * sin(t * 5), 0), face(), "curious", { roll = -16 * sin((t - 3.9) * 1.7) }
        end
        if t < 8.4 then -- looks one over, top to toe
            local k = (t - 6.2) / 2.2
            return free(ahead(1.15)) + ctx.r * (0.45 * sin(k * 6.28)) + vec3(0, 0.15 - 0.75 * sin(k * 3.14), 0), face() - vec3(0, 0.8 * sin(k * 3.14), 0), "curious"
        end
        if t < 8.46 then call("hello", 0.2, 0.9) end
        return free(ahead(1.4)) + vec3(0, 0.18 * sin((t - 8.4) * 5), 0), face(), "happy", { spin = t > 9.0 and ease((t - 9.0) / 0.8) * 360 or 0 }
    end)
end

-- KEEPER speaks. He knows that voice.
local function hides(id)
    local m = M()
    m.keeper = m.keeper + 1
    local brave = m.brave == true
    if brave then -- (later on he only narrows his eye at the ceiling)
        return play("listens to KEEPER", 3, min(VOICE.length(id), 3.5), function(t) return home(), face() + vec3(0, 6, -2), "angry" end)
    end
    if m.keeper <= 2 then S.sound("scared", 0.45) end
    local left = m.keeper % 2 == 0 and 1 or -1
    play("hides from KEEPER", 4, max(2.0, min(VOICE.length(id) + 0.3, 5.0)), function(t)
        local out = 0.30 * ease(sin(t * 1.4)) -- a look past one's shoulder now and then
        local c = ctx
        return free(c.p - c.f * (0.50 - out) + c.r * (left * (0.42 + out)) + vec3(0, 0.62, 0)), face() + c.f * 5 + vec3(0, 2.0, 0), "shy", { keen = 34 }
    end)
end

local function cheer(where) -- something is open
    local to = where
    S.sound("happy", 0.8)
    play("cheers", 5, 7.0, function(t)
        if t < 0.9 then return home() + vec3(0, 0.45 * sin(t / 0.9 * 3.14), 0), face(), "happy", { spin = 360 * ease(t / 0.8) } end
        if not to then return nil end
        local d = (ctx.p - to):length()
        if d < 2.8 then return nil end
        if t > 2.4 and t < 2.46 then call("look", 0.5) end
        return to + vec3(0, 0.12 * sin(t * 3), 0), (t % 2.2) < 1.3 and face() or to + vec3(0, 0, -4), "happy", { keen = 16 }
    end)
end
local function startled(n) -- a bang
    S.sound(n or "scared", 0.7)
    play("jumps", 7, 2.4, function(t)
        if t < 0.9 then return home() + vec3(0, 0.25 * math.exp(-t * 4), 0) - ctx.f * 0.4, seen.bang or ahead(4), "scared", { keen = 60 } end
        if t < 0.96 then call("laugh", 0.3, 0.6) end
        return home() + vec3(0, 0.10 * math.abs(sin(t * 9)), 0), face(), "happy"
    end)
end
local function copies(held) -- one lifts a crate: he wants to, too
    local m = M()
    local best, bd = nil, 4.6
    for _, c in ipairs(VAULT.crates) do
        if c.name ~= held then
            local at = forge.scene.getPosition(c.name)
            local d = (at - ctx.p):length()
            if d < bd and at.y > ctx.p.y - 1.2 and at.y < ctx.p.y + 0.3 then best, bd = c, d end
        end
    end
    if not best then return end
    m.copied = m.copied + 1
    local lifted = 0
    play("copies us", 4, 5.4, function(t)
        local at = forge.scene.getPosition(best.name)
        if t < 1.2 then return at + vec3(0, 0.62, 0), at, "curious", { keen = 18 } end
        if t < 3.6 then
            if t < 1.26 then call("effort", 0.1, 0.8) end
            if lifted == 0 and t > 2.5 then
                lifted = 1
                local id = forge.scene.bodyId(best.name)
                if id ~= 0 then forge.physics.kick(id, vec3(0, 1.5, 0)) end
            end
            return at + vec3(0.03 * sin(t * 47), 0.44 + 0.02 * sin(t * 31), 0), at, "effort", { roll = 5 * sin(t * 38), keen = 60 }
        end
        if t < 3.66 then call("sad", 0.1, 0.6) end
        return at + vec3(0, 0.75, 0), t < 4.4 and at or face(), "sad"
    end)
end
local function points(s) -- something lies there
    for _, q in ipairs(PACK.spots) do if (q.at - s.at):length() < 3.0 then M().told[q.id] = true end end -- (a heap is one find)
    S.sound("look", 0.8)
    local n = 0
    play("has found something", 6, 11.0, function(t)
        if not PACK.lies(s) then
            S.sound("happy", 0.7)
            return nil
        end
        if t > 2.6 * (n + 1) then n = n + 1 call("look", 0.6, 0.6) end
        local dip = max(0, sin(t * 3.2)) * 0.22
        return s.at + vec3(0.12 * sin(t * 1.3), 0.78 - dip, 0.12 * cos(t * 1.3)), (t % 2.6) < 1.5 and s.at or face(), "curious", { keen = 20 }
    end)
end
-- G: is there anything here one could use? He knows what a plan still lacks, and goes ahead toward the nearest.
function S.ask()
    if CINEMA.active or VAULT.drone.station or VAULT.drone.carrying then return end
    local m, land, want = PACK.mem(), PACK.land(), nil
    for _, id in ipairs(PACK.ORDER) do
        local p = PACK.PLANS[id]
        if not want and m.plans[id] and not m.made[id] and not m.gear[id] then
            for _, k in ipairs(PACK.KINDS) do if m.have[k] + m.store[k] < p.cost[k] then want = want or {} want[k] = true end end
        end
    end
    local best, bd = nil, 1e9
    for _, s in ipairs(PACK.spots) do
        local kind = PACK.lies(s)
        if kind and s.land == land and PACK.reachable(s) then
            local d = (s.at - ctx.p):length() + ((want and not want[kind]) and 60 or 0)
            if d < bd then best, bd = s, d end
        end
    end
    if not best then
        S.sound("sad", 0.6)
        VAULT.sparkMood("no", 1.0)
        PROMPT = { text = "SPARK knows of nothing more here", left = 2.4 }
        return
    end
    S.sound("happy", 0.8)
    local calls = 0
    play("leads to something", 7, 16.0, function(t)
        local v = best.at - ctx.p
        local l = v:length()
        if not PACK.lies(best) then return nil end
        if l < 7.0 then points(best) return best.at + vec3(0, 0.8, 0), best.at, "curious" end
        if t > 3.0 * (calls + 1) then calls = calls + 1 call("look", 0.8, 0.6) end
        local dir = v * (1 / l)
        return free(ctx.p + vec3(dir.x, 0, dir.z) * (4.6 + 0.5 * sin(t * 2)) + vec3(0, 0.9 + max(-0.6, min(1.6, v.y * 0.25)), 0)), (t % 2.4) < 1.4 and best.at or face(), "eager", { keen = 26 }
    end)
end
local function worries()
    S.sound("sad", 0.7)
    play("is worried", 6, 3.6, function(t)
        return free(ahead(1.0)) + ctx.r * (0.55 * sin(t * 2.6)) + vec3(0, -0.25 - 0.2 * sin(t * 1.7), 0), ctx.p, "sad", { keen = 26 }
    end)
end
local function noticed() -- one looks him in the eye
    local m = M()
    m.gazes = m.gazes + 1
    local kind = m.gazes % 4
    S.sound(kind == 3 and "laugh" or kind == 1 and "curious" or "hello", 0.6)
    local from = forge.scene.getPosition(VAULT.drone.name)
    play("looks back", 2, kind == 3 and 2.4 or 1.8, function(t)
        if kind == 3 then return from + vec3(0.35 * sin(t * 5.2), 0.3 * sin(t * 2.6), 0), face(), "happy", { spin = 360 * ease(t / 1.4) } end
        return from + vec3(0, 0.05 * sin(t * 4), 0), face(), kind == 1 and "curious" or "happy", { roll = (kind == 1 and 20 or -20) * ease(t / 0.4) }
    end)
end
local function naps()
    local c = ctx
    local spot = nil
    if not c.third then
        for _, q in ipairs(VAULT.crates) do -- on a crate one can see, else on the floor before one
            local at = forge.scene.getPosition(q.name)
            local v = at - c.p
            local l = v:length()
            if l < 4.5 and l > 1.0 and (v.x * c.f.x + v.z * c.f.z) / l > 0.75 and math.abs(at.y - c.p.y + 0.6) < 0.7 then spot = at + vec3(0, 0.52, 0) break end
        end
        if not spot then
            local a = c.p + c.f * 1.8 - c.r * 0.8
            local _, d = forge.physics.raycast(a, vec3(0, -1, 0), 2.5)
            if d then spot = a + vec3(0, 0.26 - d, 0) end
        end
        if not spot then return end
    end
    play("falls asleep", 1, 600, function(t)
        local at = spot or c.third and ctx.p + vec3(0, 1.02, 0) or home() -- (from behind one sees him sit down on one's head)
        if t > 1.6 and t < 1.66 then call("sleepy", 0.2, 0.6) end
        if t > 9 and t % 9 < 0.05 then call("sleepy", 5, 0.35) end
        if t < 1.4 then return at + vec3(0, 0.3 * (1 - t / 1.4), 0), ahead(6), "sleepy" end
        return at + vec3(0, 0.012 * sin(t * 1.5), 0), ahead(6) - vec3(0, 1, 0), t < 3 and "sleepy" or "asleep", { keen = 60, roll = 7 * ease((t - 2) / 2) }
    end)
end
local function whim() -- nothing goes on: he looks at things
    local k = rnd()
    if k < 0.30 then
        local a = rnd() * 6.283
        local to = home() + vec3(cos(a) * 0.9, 0.25 * rnd(), sin(a) * 0.9)
        play("looks round", 1, 2.6, function(t) return free(to), to + vec3(cos(a + sin(t * 2)) * 3, -0.4, sin(a + sin(t * 2)) * 3), "calm" end)
    elseif k < 0.62 then
        local best, bd = nil, 5.0
        for _, c in ipairs(VAULT.crates) do
            local at = forge.scene.getPosition(c.name)
            local d = (at - ctx.p):length() * (0.6 + 0.8 * rnd())
            if d < bd and math.abs(at.y - ctx.p.y) < 1.6 then best, bd = at, d end
        end
        if best then
            local a = rnd() * 6.283
            play("inspects", 1, 3.4, function(t) return best + vec3(cos(a + t * 0.8) * 0.75, 0.62 + 0.08 * sin(t * 4), sin(a + t * 0.8) * 0.75), best, "curious", { roll = 10 * sin(t * 1.6) } end)
        end
    elseif k < 0.82 then
        play("looks at us", 1, 1.8, function(t) return home() + ctx.f * 0.25 + ctx.r * 0.2, face(), "calm", { roll = 12 * sin(t * 1.7) } end)
    else
        play("turns over", 1, 1.0, function(t) return home(), ahead(4), "happy", { spin = 360 * ease(t / 0.9) } end)
        if rnd() < 0.5 then S.sound("laugh", 0.35) end
    end
end

-- ---- he shows what he could do: the first time each of his skills is needed (Vault). He goes there and looks back.
S.SHOW = {
    [5] = { look = vec3(3.5, 0.2, -39.0), at = vec3(3.5, 1.15, -38.7), station = vec3(3.5, 0.77, -39.0), word = "hold the plate", text = "F  Send SPARK onto the plate", after = 3.5, plate = "p5" },
    [8] = { look = vec3(0.0, 1.1, -49.0), at = vec3(0.0, 1.45, -48.1), station = vec3(0.0, 1.1, -49.0), park = "b8", word = "block the beam", text = "F  Let SPARK stand in the beam", after = 10.0 },
    [12] = { look = vec3(0.0, 0.2, -88.9), at = vec3(0.0, 1.5, -86.6), station = vec3(0.0, 0.77, -88.9), word = "hold the plate", text = "F  Send SPARK across", after = 5.0, plate = "p12" },
    [13] = { look = vec3(-3.0, 1.3, -105.3), at = vec3(-3.0, 2.2, -104.9), station = vec3(-3.0, 2.2, -105.3), word = "wait up there", text = "F  Send SPARK up.  He can catch", after = 7.0 },
    [16] = { look = vec3(0.5, 0.2, -145.5), at = vec3(0.5, 1.2, -145.2), station = vec3(0.5, 0.77, -145.5), word = "hold the plate", text = "F  Let SPARK hold the lift's plate", after = 7.0, plate = "p16s" },
}
local showT, showing = 0.0, nil
local function shows(dt, room, solved)
    local d, s = VAULT.drone, S.SHOW[room]
    local off = not s or solved or d.station or d.parkedAt or d.carrying or CINEMA.active or M().shown[room] or (d.lure and not d.lure.spark)
    if s and (d.station or d.parkedAt) and (d.station and (d.station - s.station):length() < 1.3 or d.parkedAt == s.park and s.park) then M().shown[room] = true end
    if off then
        if d.lure and d.lure.spark then d.lure = nil end
        if not s or solved then showT = 0.0 end
        showing = nil
        return
    end
    showT = showT + dt
    if showT < s.after or (act and act.rank >= 6 and act.t < act.secs) then if d.lure and d.lure.spark then d.lure = nil end return end
    if not showing then showing = 0.0 S.sound("curious", 0.8) forge.log("spark: shows what he can do (" .. s.word .. ")") end
    local was = showing
    showing = showing + dt
    local k = showing % 5.4
    if was % 5.4 < 1.1 and k >= 1.1 then call("look", 0.5) end
    local there = k < 3.0
    local eye, dir = forge.player.look()
    local v = s.look - eye
    local l = max(v:length(), 0.1)
    if l < 13 and (v.x * dir.x + v.y * dir.y + v.z * dir.z) / l > (l < 4 and 0.80 or 0.93) then PROMPT = { text = s.text, left = 0.12 } end
    local back = mix(s.at, ahead(1.6), 0.55)
    d.lure = { spark = true, at = there and s.at + vec3(0, 0.16 * math.abs(sin(k * 5)), 0) or back + vec3(0, 0.15 * sin(k * 6), 0), look = s.look, back = not there, station = s.station, park = s.park, word = s.word }
end
function S.showing() return showing ~= nil end

-- ---- what has happened since the last frame ---------------------------------------------------------
local function glassCount() local n = 0 for _, g in ipairs(VAULT.glasses) do if g.broken then n = n + 1 end end return n end
local function bellCount() local n = 0 for _, b in ipairs(VAULT.bells) do if VAULT.state.bells[b.id] == true then n = n + 1 end end return n end
local function notice(dt, p)
    local c = ctx
    local room = p.x < 200 and VAULT.roomOf(p.z) or nil
    local solved = room and VAULT.roomSolved(room) or false
    if room ~= seen.room then seen.room, seen.solved = room, solved end
    if not M().met then
        if room == 0 and p.z > 3.0 and not CINEMA.active and VAULT.cp() == 1 then meet() elseif room ~= 0 then M().met = true end
        if not M().met then return end
    end
    if VAULT.state.sockets.s17 or p.x > 200 or BAY and BAY.mem().live then M().brave = true end
    -- KEEPER
    local id = VOICE.speaking()
    if id and id ~= seen.speaking and id ~= "text" and VOICE_LINES[id] and VOICE_LINES[id].s:find("KEEPER") then hides(id) end
    seen.speaking = id
    -- the door
    if room and solved and not seen.solved then
        local d = room == 0 and vec3(0, 1.55, -6.4) or VAULT.doors["Door " .. room]
        local at = d and (d.closed and vec3(d.closed.x, d.closed.y + 0.3, d.closed.z + 0.9) or d)
        if not drone_busy() then cheer(at) end
    end
    seen.solved = solved
    -- glass, bells
    local g, b = glassCount(), bellCount()
    if g > seen.glass then seen.bang = ahead(4) startled("wow") end
    if b > seen.bells then seen.bang = ahead(6) startled("scared") end
    seen.glass, seen.bells = g, b
    -- what one holds
    local held = forge.player.holding()
    if held and not seen.held and (room == 0 or room == 2) and M().copied < 2 and M().met and S.now() ~= "meets us" then copies(held) end
    seen.held = held
    -- hurt
    local h = HULL and HULL.share() or 1.0
    if h < seen.hull - 0.05 and h > 0 then worries() end
    seen.hull = h
    -- things about
    if PACK and PACK.built and not CINEMA.active and S.now() ~= "has found something" then -- (one thing at a time)
        for _, s in ipairs(PACK.spots) do
            if not M().told[s.id] and PACK.lies(s) then
                local d = s.at - p
                if math.abs(d.y) < 4 and d:length() < 9.5 then
                    local e = vec3(p.x, p.y + 0.6, p.z)
                    local v = s.at + vec3(0, 0.35, 0) - e
                    local l = v:length()
                    local _, hit = forge.physics.raycast(e, v * (1 / l), l)
                    if not hit or hit > l - 0.4 then points(s) break end
                end
            end
        end
    end
    shows(dt, room, solved)
    if forge.input.pressed("g") and not LAND.now and p.x > 200 then S.ask() end
    -- one looks at him; one stands still
    local at = forge.scene.getPosition(VAULT.drone.name)
    local eye, dir = forge.player.look()
    local v = at - eye
    local l = max(v:length(), 0.01)
    coolGaze = coolGaze - dt
    if l < 5 and (v.x * dir.x + v.y * dir.y + v.z * dir.z) / l > 0.975 and not held then gaze = gaze + dt else gaze = 0.0 end
    if gaze > 0.7 and coolGaze <= 0 and (not act or act.rank <= 1) then coolGaze = 9.0 noticed() end
    still = c.fast < 0.3 and still + dt or 0.0
    if still < 0.1 and act and act.id == "falls asleep" then
        act = nil
        S.sound("wow", 0.5)
        play("wakes up", 3, 0.9, function(t) return home() + vec3(0, 0.3 * math.exp(-t * 5), 0), face(), "scared", { keen = 60 } end)
    end
    if still > 22.0 and (not act or act.rank <= 1) and S.now() ~= "falls asleep" and not showing then naps() end
    nextWhim = nextWhim - dt
    if nextWhim <= 0 and not act then nextWhim = 6.0 + 7.0 * rnd() if c.fast < 5.0 then whim() end end
end
function drone_busy() local d = VAULT.drone return d.station ~= nil or d.parkedAt ~= nil or d.carrying ~= nil end

-- From behind one looks past the body's shoulder: he keeps out of that way, and does not hang before the lens.
local function aside(to)
    if not ctx.third then return to end
    local _, l = forge.player.look()
    local cam = ctx.p + ctx.r * 0.45 + vec3(0, 0.74, 0) - l * 3.1
    local v = to - cam
    local along = v.x * l.x + v.y * l.y + v.z * l.z
    if along < -0.3 or along > 4.2 then return to end
    local off = v - l * along
    local far, least = off:length(), along < 1.6 and 1.15 or 0.62
    if far >= least then return to end
    local out = far > 0.05 and off * (1 / far) or ctx.r * -1
    if out.x * ctx.r.x + out.z * ctx.r.z > 0 and along < 3.0 then out = ctx.r * -1 end -- (to the side one does not aim over)
    return cam + l * along + out * least
end
local mood = "calm"
function S.want(dt, p, at) -- (called while he is free)
    local l = forge.player.look() and select(2, forge.player.look()) or vec3(0, 0, -1)
    local f = vec3(l.x, 0, l.z)
    f = f * (1 / max(f:length(), 0.01))
    local v = forge.player.velocity()
    ctx = { p = p, f = f, r = vec3(-f.z, 0, f.x), third = forge.view.get() == "third", t = clock(), fast = math.sqrt(v.x * v.x + v.z * v.z), at = at }
    notice(dt, p)
    if not M().met then return { at = vec3(1.3, 0.26, 0.30), look = face(), keen = 60, roll = 0, spin = 0, act = "home" } end -- (behind his crate until one is awake)
    if act then
        act.t = act.t + dt
        if act.t < act.secs then
            local where, look, m, o = act.fn(act.t)
            if where then
                mood = m or "calm"
                o = o or {}
                return { at = act.rank < 6 and aside(where) or where, look = look, keen = o.keen or 22, roll = o.roll or 0, spin = o.spin or 0, act = act.id }
            end
        end
        act = nil
    end
    mood = "calm"
    local to = home()
    return { at = aside(free(to)), look = ctx.fast > 1.5 and ahead(6) or ahead(3) + ctx.r * 0.5, keen = 24, roll = 0, spin = 0, act = "home" }
end

-- ---- his face: degrees of lids and fins, eased; he blinks ------------------------------------------------
-- up, low: how far the lids are open (1 = away). fin: up (+) or flat (-). hook: open. glow: colour of the light.
local FACE = {
    calm = { 0.80, 0.86, 4, 0, vec3(0.30, 0.95, 2.4) }, happy = { 1.0, 0.42, 26, 0.5, vec3(0.45, 1.5, 3.4) }, curious = { 1.0, 1.0, 20, 0.2, vec3(0.40, 1.3, 3.0) },
    shy = { 0.62, 0.90, -28, 0, vec3(0.22, 0.7, 1.7) }, scared = { 1.0, 1.0, -58, 0, vec3(0.8, 1.2, 1.9) }, sad = { 0.42, 0.95, -40, 0, vec3(0.16, 0.5, 1.4) },
    sleepy = { 0.30, 0.70, -22, 0, vec3(0.14, 0.42, 1.1) }, asleep = { 0.0, 0.06, -34, 0, vec3(0.05, 0.14, 0.4) }, effort = { 0.52, 0.46, 12, 1.0, vec3(0.55, 1.5, 3.2) },
    angry = { 0.40, 0.72, -12, 0.3, vec3(0.6, 0.9, 1.9) }, no = { 0.34, 0.40, -20, 0, vec3(0.35, 0.8, 1.7) }, eager = { 1.0, 0.8, 30, 1.0, vec3(0.5, 1.6, 3.6) },
}
local cur = { up = 0.8, low = 0.8, finL = 0, finR = 0, hook = 0, gx = 0, gy = 0, glow = vec3(0.3, 0.95, 2.4) }
local blink, blinkT = 3.0, 1.0
function S.face(dt, name, forced, gx, gy) -- forced: a mood of scene.lua's; gx, gy: where the eye wanders to
    local f = FACE[forced or mood] or FACE.calm
    local k = 1 - math.exp(-dt * 13)
    blink = blink - dt
    if blink <= 0 then blink = (forced or mood) == "scared" and 0.7 or 1.8 + 4.2 * rnd() blinkT = 0.0 if rnd() < 0.2 then blink = 0.22 end end
    blinkT = blinkT + dt
    local shut = blinkT < 0.16 and sin(blinkT / 0.16 * 3.14) or 0.0
    cur.up, cur.low, cur.hook = mix(cur.up, f[1], k), mix(cur.low, f[2], k), mix(cur.hook, f[4], k)
    local t = clock()
    local wag = (forced or mood) == "happy" and 9 * sin(t * 17) or (forced or mood) == "scared" and 4 * sin(t * 46) or 2.0 * sin(t * 1.3)
    local one = (forced or mood) == "curious" and 26 or 0 -- one up, one down
    cur.finL, cur.finR = mix(cur.finL, f[3] + wag, k), mix(cur.finR, f[3] - wag - one, k)
    cur.gx, cur.gy = mix(cur.gx, max(-26, min(26, gx or 0)), k), mix(cur.gy, max(-20, min(20, gy or 0)), k)
    cur.glow = mix(cur.glow, f[5], k)
    local X, Y = vec3(1, 0, 0), vec3(0, 1, 0)
    forge.anim.bend(name, "lid_up", X, 82 * cur.up * (1 - shut))
    forge.anim.bend(name, "lid_low", X, -76 * cur.low * (1 - 0.6 * shut))
    forge.anim.bend(name, "fin.L", X, -cur.finL) forge.anim.bend(name, "fin.R", X, -cur.finR)
    forge.anim.bend(name, "hook.L", vec3(0, 0, 1), -34 * cur.hook) forge.anim.bend(name, "hook.R", vec3(0, 0, 1), 34 * cur.hook)
    forge.anim.bend(name, "eye", Y, cur.gx) -- (one axis at a time is enough for him)
    forge.scene.setEmissive(name, cur.glow * (0.42 * (1 - 0.35 * shut)))
    S.light = cur.glow
end
function S.mood() return mood end
function S.reset()
    SPARK_MEM = fresh()
    act, still, gaze, coolGaze, nextWhim, showT, showing = nil, 0.0, 0.0, 0.0, 6.0, 0.0, nil
    seen = { held = nil, glass = 0, bells = 0, solved = nil, room = nil, hull = 1.0, speaking = nil }
end
