-- boot.lua - a machine wakes, seen from inside (ADR-040). The current that ran out of the title
-- enters UNIT-7: its power, its self-test, its empty memory, KEEPER's voice as a line; between
-- them the eye tries to start and shows the real room, broken, a little better each time. Then
-- the glass, two steps, the hand. STORY.wake plays it; the pictures of the screen are drawn by
-- sandbox/src/BootScreen.cpp, the broken eye by composite.frag (forge.render.set_eye).
forge.include("assets/voice/levels.lua") -- how loud a line is, 30 values a second (tools/voice/levels.py)

-- calm: for eyes that must not be flashed at: no flashes, no tearing, no shaking.
BOOT = { calm = BOOT ~= nil and BOOT.calm or false }
local B = BOOT
local SPEAKS, SHOWS = 2.90, 8.62 -- KEEPER's first line; the optics hold and the screen folds away
B.speaks = SPEAKS
B.sticks, B.slides = 9.98, 10.62 -- the glass moves, holds on, and goes
B.walks = 11.72                  -- the first of two steps
B.hand = 12.72                   -- the hand comes up
B.seconds = 15.30
local NOTHING = vec3(0, -400, 0)

local seed = 77
local function dice() seed = (seed * 16807) % 2147483647 return seed / 2147483647 end
local function clamp(x) return math.max(0, math.min(x, 1)) end
local function smooth(a, b, x) local u = clamp((x - a) / (b - a)) return u * u * (3 - 2 * u) end
local function between(keys, t) -- { { time, value }, ... }, eased
    if t <= keys[1][1] then return keys[1][2] end
    for i = 1, #keys - 1 do
        local a, b = keys[i], keys[i + 1]
        if t < b[1] then return a[2] + (b[2] - a[2]) * smooth(a[1], b[1], t) end
    end
    return keys[#keys][2]
end
local function sound(name, volume, pitch) forge.audio.play("assets/sounds/" .. name .. ".wav", volume, pitch or 1.0) end

-- ---- What the self-test says and when: { from, name, { time, value, state }... }; state 1: working
-- on it (the value is a jumble that settles from the left), 2: failed, 0: settled. ----
local TEST = {
    { 0.70, "MOTOR CONTROL", { 0.95, "", 1 }, { 1.85, "NO ANSWER", 2 }, { 3.55, "", 1 }, { 4.40, "OK", 0 } },
    { 1.25, "BALANCE", { 1.45, "", 1 }, { 2.55, "OK", 0 } },
    { 2.70, "GRAVITY GLOVE", { 2.98, "", 1 }, { 3.90, "OK", 0 } },
    { 3.30, "LINK", { 3.42, "", 1 }, { 4.08, "KEEPER", 0 } },
    { 4.70, "MEMORY", { 4.90, "", 1 }, { 5.10, "scan", 3 }, { 6.85, "0 OF 14", 0 } },
    { 6.60, "OPTICS", { 6.78, "", 1 }, { 7.30, "FOCUS", 1 }, { 8.45, "OK", 0 } },
}
local CELLS, SCAN, PER = 14, 5.15, 0.115 -- the memory: how many places, when the head starts, seconds for each
-- Power: starving, then fed. Between two steps it creeps.
local STEPS = { { 0.62, 0 }, { 0.98, 4 }, { 1.62, 3 }, { 2.05, 4 }, { 2.48, 3 }, { 3.22, 11 }, { 3.70, 12 }, { 4.52, 38 },
                { 5.30, 42 }, { 6.02, 71 }, { 6.60, 76 }, { 7.36, 100 } }
-- The eye tries: { when, how long, rawness, blur, tone, exposure }
local TRIES = { { 2.22, 0.09, 1.00, 0.0, 2, 3.5 }, { 4.18, 0.12, 0.82, 0.0, 3, 0.8 }, { 5.72, 0.17, 0.62, 0.0, 1, 3.2 },
                { 7.72, 0.25, 0.34, 0.012, 0, 2.6 } }

local JUMBLE = "0123456789ACEFHKLNPRTX#/:-"
local function jumble(n, row, tick)
    local s = ""
    for i = 1, n do
        local k = math.floor((math.sin(row * 12.9 + i * 78.2 + tick * 37.7) * 43758.5) % #JUMBLE) + 1
        s = s .. JUMBLE:sub(k, k)
    end
    return s
end

local st = nil -- of the film that runs
local function start()
    st = { heard = {}, sent = 0.0, step = 0, letters = 0 }
end
local function once(id, t, when, fn) if t >= when and t < when + 0.4 and not st.heard[id] then st.heard[id] = true fn() end end

local function rows(t)
    local out, letters = {}, 0
    for n, r in ipairs(TEST) do
        if t >= r[1] then
            local shown = math.floor((t - r[1]) * 46) + 1
            letters = letters + math.min(shown, #r[2])
            local row = { name = r[2]:sub(1, shown), typing = shown < #r[2], value = "", state = 0, fresh = 0 }
            local e, nxt = nil, nil
            for i = 3, #r do if t >= r[i][1] then e, nxt = r[i], r[i + 1] end end
            if e then
                row.state = e[3]
                row.value = e[2]
                if e[3] == 1 and e[2] == "" and nxt then
                    local goal = nxt[3] == 3 and "0 OF 14" or nxt[2]
                    local sure = math.floor(#goal * clamp((t - nxt[1] + 0.32) / 0.32))
                    row.value = goal:sub(1, sure) .. jumble(#goal - sure, n, math.floor(t * 21))
                elseif e[3] == 3 then -- the head goes over the memory
                    row.state = 1
                    row.value = "0 OF " .. math.max(1, math.min(CELLS, math.floor((t - SCAN) / PER) + 1))
                elseif e[3] ~= 1 then
                    row.fresh = math.max(0, 1 - (t - e[1]) / 0.5)
                    once(r[2] .. e[1], t, e[1], function() sound(e[3] == 2 and "beep_no" or "beep_ok", e[3] == 2 and 0.34 or 0.22, e[3] == 2 and 0.62 or 0.8) end)
                end
            end
            out[#out + 1] = row
        end
    end
    if letters > st.letters then
        if letters % 2 == 0 then sound("tick", 0.30, 0.85 + 0.3 * dice()) end
        st.letters = letters
    end
    return out
end

local function power(t)
    local at, now, hit = nil, -1.0, 0.0
    for i, s in ipairs(STEPS) do
        if t >= s[1] then
            local from = i > 1 and (STEPS[i - 1][2] + (STEPS[i - 1][1] > 3 and 2.6 * (s[1] - STEPS[i - 1][1]) or 0)) or 0
            local since = t - s[1]
            now = s[2] + (from - s[2]) * math.exp(-since * 15)
            if s[1] > 3 and s[2] < 100 then now = now + 2.6 * since end
            hit = (s[2] - from > 3 or i == 2) and math.exp(-since * 5.5) or 0.0
            at = i
        end
    end
    if at and st.step ~= at then
        st.step = at
        local s = STEPS[at][2]
        if s >= 11 then
            sound("feed", (s == 12 or s == 42 or s == 76) and 0.30 or 0.85, 0.72 + 0.0085 * s)
        elseif s > 0 then
            sound("charge_click", 0.30, s == 4 and 0.7 or 0.55)
        end
    end
    -- a hungry figure cannot make up its mind
    if at and at >= 3 and t < 3.2 and dice() < 0.10 then now = now + (dice() < 0.5 and 1 or -1) end
    return math.min(now, 100.0), hit
end

local function loud(id, since)
    local l = VOICE_LEVELS and VOICE_LEVELS[id]
    if not l or since < 0 then return 0.0 end
    local x = since * 30
    local i = math.floor(x) + 1
    if i >= #l then return 0.0 end
    local a, b = l:byte(i) - 97, l:byte(i + 1) - 97
    return (a + (b - a) * (x % 1)) / 25
end

-- One frame of the screen and of the eye behind it.
local function screen(t, dt)
    local dark, alpha, torn, leaves = 1.0, smooth(0.10, 0.30, t), 0.0, 0.0
    local raw, blur, tone, gain = 0.0, 0.0, 0.0, 1.0
    for i, g in ipairs(TRIES) do
        local since = t - g[1]
        if since >= -0.10 and since < g[2] + 0.16 then
            if B.calm then -- the same, as a slow soft look
                local k = math.sin(math.pi * clamp((since + 0.10) / (g[2] + 0.26)))
                dark, blur = 1 - 0.45 * k, 0.03
            elseif since < 0 then
                torn = 0.35
            elseif since < g[2] then
                raw, blur, tone, gain = g[3], g[4], g[5], g[6]
                dark, alpha, torn = 0.0, 0.42, 0.95
            else
                torn = 0.6 * (1 - (since - g[2]) / 0.16)
            end
        end
        once("try" .. i, t, g[1] - 0.05, function() if not B.calm then sound("tear", 0.40, 0.75 + 0.16 * i) end end)
    end
    local now, hit = power(t)
    if hit > 0.72 and not B.calm then torn = math.max(torn, 0.22) end
    if t >= SHOWS then
        leaves = smooth(SHOWS, SHOWS + 0.42, t)
        dark = 1 - smooth(SHOWS + 0.02, SHOWS + 0.34, t)
        alpha = 1 - smooth(SHOWS + 0.12, SHOWS + 0.46, t)
        raw = B.calm and 0 or 0.26 * (1 - clamp((t - SHOWS) / 0.50))
        blur = between({ { SHOWS, 0.080 }, { SHOWS + 0.55, 0.026 }, { SHOWS + 0.80, 0.003 }, { SHOWS + 1.02, 0.020 }, { SHOWS + 1.32, 0.0 } }, t)
        gain = B.calm and 1.0 or 1 + 1.9 * (1 - clamp((t - SHOWS) / 1.25)) ^ 2
    end
    -- (the screen is drawn a frame later than the world: the eye stays as bad for that long)
    local bad = st.bad
    st.bad = dark < 0.5 and t < SHOWS and { raw, blur, tone, gain } or nil
    if bad and raw == 0 and not B.calm then raw, blur, tone, gain = bad[1], bad[2], bad[3], bad[4] end
    forge.render.set_eye(raw, blur, tone, gain)
    if t > SHOWS + 0.48 then forge.hud.set_boot() return end
    local fed = smooth(SPEAKS + 0.10, SPEAKS + 0.55, t)
    local voice = loud("r0.in", t - SPEAKS - 0.05)
    st.sent = st.sent + dt * fed * (3.2 + 4.0 * voice)
    local cells = nil
    if t > 4.75 then
        cells = {}
        for i = 1, CELLS do
            if t < 4.75 + 0.022 * i then break end
            local k = (t - SCAN) / PER - (i - 1)
            cells[i] = k < 0 and -1 or k < 1 and k or 2
        end
        once("search", t, SCAN, function() sound("search", 0.75) end)
    end
    forge.hud.set_boot({ name = ("UNIT 7"):sub(1, math.max(1, math.floor((t - 0.35) * 24))), rows = rows(t), cells = cells, clock = t, dark = dark,
                         alpha = alpha, open = clamp((t - 0.06) / 0.50), leave = leaves, torn = torn, power = now, hit = hit, fed = fed,
                         sent = st.sent, voice = voice, flash = (B.calm and 0.35 or 1.0) * math.exp(-t * 11) })
end

-- ---- The body: where the eye is, and the hand it finds. ----
local function eyeAt(t)
    local x, y, z = 0.0, 1.60, 6.34
    local w1, w2 = smooth(B.walks, B.walks + 1.05, t), smooth(B.walks + 1.15, B.walks + 2.15, t)
    x = 0.05 * w1 - 0.05 * w2
    y = 1.60 - 0.10 * w1 + 0.05 * w2
    z = 6.34 - 0.72 * w1 - 0.62 * w2
    -- a heavy thing walks: it sinks into each step and tilts over the foot that carries
    for i, foot in ipairs({ B.walks + 0.80, B.walks + 1.92 }) do
        local since = t - foot
        if since > 0 then y = y - 0.045 * math.exp(-since * 5) * math.sin(math.min(since * 11, math.pi)) end
        x = x + (i == 1 and 0.028 or -0.028) * smooth(foot - 0.7, foot, t) * (1 - smooth(foot, foot + 0.5, t))
    end
    -- the glass holds on: the whole tube jerks
    local jerk = t - B.sticks
    local shake = jerk > 0 and 0.020 * math.exp(-jerk * 7) or 0
    if t > B.slides then shake = shake + 0.010 * math.exp(-(t - B.slides) * 4) end
    if B.calm then shake = 0 end
    x, y = x + shake * math.sin(t * 83), y + shake * math.sin(t * 101 + 1)
    -- looking about, slowly; then down at the hand, and up
    local lx = 0.022 * math.sin(t * 0.9) * (1 - w2) + 0.075 * w1 * (1 - w2)
    local ly = -0.012 + 0.012 * math.sin(t * 1.3) * (1 - w2) - 0.03 * w1 * (1 - w2)
    local down = smooth(B.hand, B.hand + 0.65, t) * (1 - smooth(B.seconds - 0.95, B.seconds - 0.08, t))
    lx, ly = lx + 0.055 * down, ly * (1 - down) - 0.11 * down
    ly = ly * (1 - smooth(B.seconds - 0.5, B.seconds, t))
    local fov = 64 - 2 * w1 - 2 * w2
    return vec3(x, y, z), lx, ly, fov
end
local HAND = "Boot Hand"
local function hand(t, eye, yaw, pitch)
    if not forge.scene.has_model("glove_wakes") then return end
    if not forge.scene.exists(HAND) then
        forge.scene.spawn(HAND, NOTHING, vec3(0.8, 0.8, 0.8), vec3(0, 0, 0), "metal_orange", false, "glove_wakes", { shadow = false })
    end
    if t < B.hand or t >= B.seconds then forge.scene.setPosition(HAND, NOTHING) return end
    -- Where it is before the eye: right, up, along the look (metres), and how it is turned: up, in,
    -- rolled (degrees). It ends exactly where the glove rests in play (main.cpp).
    local up = smooth(B.hand, B.hand + 0.62, t)
    local rest = smooth(B.seconds - 0.80, B.seconds - 0.05, t)
    local function way(a, b, c) local k = a + (b - a) * up return k + (c - k) * rest end
    local breath = 0.004 * math.sin(t * 2.6) * (1 - rest)
    local r, u, l = way(0.34, 0.105, 0.28), way(-0.72, -0.200, -0.26) + breath, way(0.42, 0.56, 0.62)
    local tilt, turn, roll = way(-20, 56, -4), way(-30, 6, -10), way(-60, 16, 0)
    local cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    local look, right = vec3(sy * cp, sp, -cy * cp), vec3(cy, 0, sy)
    local above = vec3(-sy * sp, cp, cy * sp)
    forge.scene.setPosition(HAND, vec3(eye.x + right.x * r + above.x * u + look.x * l, eye.y + right.y * r + above.y * u + look.y * l,
                                       eye.z + right.z * r + above.z * u + look.z * l))
    forge.scene.setRotation(HAND, vec3(math.deg(pitch) + tilt, -math.deg(yaw) + turn, roll))
    once("hand", t, B.hand + 0.05, function() sound("servo", 0.55, 0.62) end)
    once("try", t, B.hand + 0.50, function() forge.anim.play(HAND, "try", { loop = false, fade = 0, restart = true }) end)
    for i = 1, 3 do once("finger" .. i, t, B.hand + 0.62 + 0.24 * (i - 1), function() sound("servo", 0.75, 0.95 + 0.12 * i) end) end
    once("open", t, B.hand + 1.56, function() sound("servo", 0.8, 0.85) end)
    once("close", t, B.hand + 1.86, function() sound("servo", 0.9, 0.7) sound("clunk", 0.30, 1.5) end)
end

-- How far our glass has gone down, 0..1.
function B.glass(t)
    if t < B.sticks then return 0.0 end
    if t < B.slides then return 0.030 * smooth(B.sticks, B.sticks + 0.07, t) - 0.006 * smooth(B.sticks + 0.07, B.sticks + 0.2, t) end
    return 0.024 + 0.976 * smooth(B.slides, B.slides + 1.25, t)
end
-- The glass is misted from inside; the mist goes down with it.
local MIST = { { -0.42, 1.30, 0.95 }, { 0.40, 1.22, 1.05 }, { -0.36, 1.98, 0.85 }, { 0.44, 1.92, 0.90 }, { 0.02, 0.98, 1.10 }, { 0.06, 2.18, 0.80 } }
local function mist(t)
    for i, m in ipairs(MIST) do
        local name = "Boot Mist " .. i
        if not forge.scene.exists(name) then
            forge.scene.spawn(name, NOTHING, vec3(1, 1, 1), vec3(0, 0, 0), "", false, "fog_puff", { shadow = false })
        end
        local down = 2.42 * B.glass(t)
        if t < 0 or down > 1.9 then
            forge.scene.setPosition(name, NOTHING)
        else
            local a = i * 2.4
            forge.scene.setPosition(name, vec3(m[1] + 0.05 * math.sin(t * 0.7 + a), m[2] + 0.05 * math.sin(t * 0.9 + 2 * a) - down, 5.80 + 0.01 * i))
            local w = m[3] * (1.06 + 0.10 * math.sin(t * 1.9 + a)) -- (it breathes)
            forge.scene.setScale(name, vec3(w, 0.9 * w, 1))
        end
    end
end

-- Before the first frame: nothing of the room may show.
function B.begin()
    start()
    B.shock = nil
    forge.hud.set_lids(1.0)
    B.film(0.0, 0.0)
end

function B.film(t, dt)
    if not st then start() end
    once("on", t, 0.0, function() sound("boot_in", 0.9) end)
    once("low", t, 0.45, function() sound("whine_low", 0.45, 0.5) end) -- (hungry)
    once("focus", t, SHOWS + 0.10, function() sound("focus", 0.8) end)
    screen(t, dt)
    forge.hud.set_lids(t < SHOWS and 1.0 or between({ { SHOWS, 0.24 }, { SHOWS + 0.42, 0.46 }, { SHOWS + 0.60, 0.46 },
        { SHOWS + 0.72, 0.07 }, { SHOWS + 0.80, 0.07 }, { SHOWS + 1.15, 1.0 } }, t))
    local eye, yaw, pitch, fov = eyeAt(t)
    CINEMA.eyeZ = eye.z
    forge.camera.shot(eye, vec3(eye.x + 6 * math.sin(yaw) * math.cos(pitch), eye.y + 6 * math.sin(pitch), eye.z - 6 * math.cos(yaw) * math.cos(pitch)), fov)
    hand(t, eye, yaw, pitch)
    mist(t)
    if TITLE then TITLE.hum(smooth(SHOWS, SHOWS + 1.6, t)) end -- (it hears the room once it sees it)
end
-- The film is over, seen or skipped: nothing of it stays.
function B.stop()
    st = nil
    B.shock, B.linger = nil, nil
    forge.hud.set_boot()
    forge.render.set_eye()
    forge.render.set_glitch(0.0)
    if forge.scene.exists(HAND) then forge.scene.setPosition(HAND, NOTHING) end
    mist(-1)
    if TITLE then TITLE.hum(1.0) end
end
function B.over(skipped)
    local at = not skipped and forge.scene.exists(HAND) and forge.scene.getPosition(HAND)
    B.stop()
    B.shock = 0.0
    if at then -- the glove of play stands in the same place now; it needs a few frames to be drawn whole
        forge.scene.setPosition(HAND, at)
        B.linger = 4
    end
end

-- ---- The first seconds on its own feet: the eye slips again, twice or three times, less each time.
local SHOCKS = { { 2.6, 0.30, 0.30 }, { 6.3, 0.22, 0.19 }, { 11.2, 0.16, 0.11 } } -- { when, how long, how much }
function B.after(dt)
    if B.linger then
        B.linger = B.linger - 1
        if B.linger <= 0 then B.linger = nil forge.scene.setPosition(HAND, NOTHING) end
    end
    if not B.shock then return end
    if CINEMA.active then B.shock = nil forge.render.set_glitch(0.0) return end -- (whatever plays now has its own)
    B.shock = B.shock + dt
    local k = 0.0
    for i, s in ipairs(SHOCKS) do
        local u = (B.shock - s[1]) / s[2]
        if u >= 0 and u < 1 and not B.calm then
            k = s[3] * (1 - u * u)
            if B.shocked ~= i then B.shocked = i sound("tear", 0.05 + 0.6 * s[3], 1.25) end
        end
    end
    forge.render.set_glitch(k)
    if B.shock > 12.0 then B.shock, B.shocked = nil, nil end
end
