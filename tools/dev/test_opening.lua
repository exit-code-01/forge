-- tools/dev/test_opening.lua - New Game until the player holds the controls (title.lua, boot.lua, story.lua).
-- cp tools/dev/test_opening.lua build/_run/<dir>/build/_cmd.lua ; about 2 minutes; 26 lines "T> PASS", then "T> DONE".
-- Played once to its end, then skipped at every stage: what is left behind must be the same each time.
local Q = {}
local function log(s) forge.log("T> " .. s) end
local function act(fn) Q[#Q + 1] = { k = "a", fn = fn } end
local function wait(t) Q[#Q + 1] = { k = "w", t = t } end
local function chk(name, fn) act(function() local ok, r, more = pcall(fn) log((ok and r) and ("PASS " .. name) or ("FAIL " .. name .. "  " .. tostring(r) .. " " .. tostring(more))) end) end
local function untilC(name, fn, limit) Q[#Q + 1] = { k = "u", name = name, fn = fn, t = limit } end

-- What the script has told the host last.
local W = { lids = 1, glitch = 0, fade = 0, bars = 0, eye = { 0, 0, 0, 0 }, console = {}, boot = nil, lights = {}, most = 0, calls = 0, dark = {} }
local function spy(t, name, fn) local real = t[name] t[name] = function(...) fn(...) return real(...) end end
spy(forge.hud, "set_lids", function(k) W.lids = k end)
spy(forge.hud, "set_fade", function(k) W.fade = k end)
spy(forge.hud, "set_console", function(r) W.console = r end)
spy(forge.hud, "set_boot", function(v) W.boot = v if v and v.power then W.calls = W.calls + 1 end end)
spy(forge.render, "set_glitch", function(k) W.glitch = k W.most = math.max(W.most, k) end)
spy(forge.render, "set_eye", function(a, b, c, d) W.eye = { a or 0, b or 0, c or 0, d or 0 } W.raw = math.max(W.raw or 0, a or 0) end)
spy(forge.render, "light", function(id, p, c) W.lights[id] = c end)
spy(forge.render, "clear_light", function(id) W.lights[id] = nil end)
local press = false
local function P() return forge.player.position() end
local function near(a, b, d) return (vec3(a.x, 0, a.z) - vec3(b.x, 0, b.z)):length() < d end
local real = forge.input.pressed
forge.input.pressed = function(k) if k == "space" and press then press = false return true end return real(k) end

local function left()
    local wrong = {}
    local function must(name, ok) if not ok then wrong[#wrong + 1] = name end end
    local function gone(n) return not forge.scene.exists(n) or forge.scene.getPosition(n).y < -50 end
    must("scene", not CINEMA.active and not TITLE.running)
    must("lids", W.lids == 1)
    must("fade", W.fade == 0)
    must("glitch", W.glitch == 0)
    must("eye", W.eye[1] == 0 and W.eye[2] == 0 and W.eye[4] == 0)
    must("boot screen", W.boot == nil)
    must("console", #W.console == 0)
    must("glass", math.abs(forge.scene.getPosition("Pod Glass 7").y + 2.42) < 0.001)
    must("hand", gone("Boot Hand"))
    for i = 1, 6 do must("mist", gone("Boot Mist " .. i)) end
    for id in pairs(W.lights) do must(id, id:sub(1, 3) ~= "ti_") end
    for i, l in ipairs(FACILITY_LAMPS) do
        local _, c = VAULT.lampLight(i)
        if l.p.z > -9.4 then must("lamp " .. i, W.lights["lamp_" .. i] and (W.lights["lamp_" .. i] - c):length() < 0.001) end
    end
    must("voice mark", VOICE.said("r0.in"))
    local p = forge.player.position()
    must("place", (vec3(p.x, 0, p.z) - vec3(0, 0, 5)):length() < 0.05)
    return #wrong == 0, table.concat(wrong, ", ")
end
local function begin() resetGame() W.most, W.raw, W.calls = 0, 0, 0 STORY.begin() end

wait(1.0)
act(begin)
wait(0.6)
chk("the lamps go out one after the other", function()
    local on, all = 0, 0
    for i, l in ipairs(FACILITY_LAMPS) do if l.p.z > -9.4 then all = all + 1 if W.lights["lamp_" .. i]:length() > 1 then on = on + 1 end end end
    return on > 0 and on < all, on .. "/" .. all
end)
wait(2.4)
chk("the hall below, and its water", function() return TITLE.running and forge.scene.exists("Ti Water") and W.lights["ti_l"] ~= nil end)
untilC("the machine starts", function() return W.boot ~= nil and (W.boot.power or -1) > 3 end, 14)
untilC("KEEPER speaks in it", function() return VOICE.speaking() == "r0.in" and W.boot and W.boot.voice > 0.3 end, 5)
untilC("the memory is searched", function() return W.boot and W.boot.cells and #W.boot.cells == 14 and W.boot.cells[14] == 2 end, 6)
chk("nothing in it", function() local r = W.boot.rows[5] return r.name == "MEMORY" and r.value:find("^0 OF 14") ~= nil, r.value end)
untilC("full power", function() return W.boot and W.boot.power > 99.9 end, 3)
untilC("the hand comes up", function() return forge.scene.exists("Boot Hand") and forge.scene.getPosition("Boot Hand").y > 1.2 end, 8)
untilC("the controls are the player's", function() return not CINEMA.active end, 5)
wait(0.3)
chk("nothing of it is left", left)
act(function() W.most = 0 end)
wait(3.4)
chk("the eye slips once more", function() return W.most > 0.2 and W.most < 0.4 and W.glitch == 0, W.most end)
act(function() W.most = 0 end)
wait(3.6)
chk("...and again, less", function() return W.most > 0.05 and W.most < 0.25 and W.glitch == 0, W.most end)

for _, s in ipairs({ { 0.7, "in the first room" }, { 4.6, "in the hall" }, { 8.0, "on the way" } }) do
    act(begin) wait(s[1])
    act(function() press = true end) wait(0.25)
    chk("SPACE " .. s[2] .. ": the machine wakes", function() return CINEMA.active and not TITLE.running and W.boot ~= nil and W.lights["ti_l"] == nil end)
    wait(0.4)
    act(function() press = true end) wait(0.25)
    chk("SPACE again: as if it had been seen", left)
end
for _, t in ipairs({ 2.3, 8.9, 10.8, 13.6 }) do
    act(function() resetGame() STORY.wake() end) wait(t)
    act(function() press = true end) wait(0.25)
    chk("SPACE " .. t .. " s after the start: the same", left)
end
act(begin) wait(3.0)
act(function() STORY.toTitle() end) wait(0.3)
chk("left for the title in the middle: nothing goes on", function() return not CINEMA.active and W.boot == nil and W.glitch == 0 and W.lights["ti_l"] == nil and W.lids == 1 end)
act(begin) wait(3.0)
act(function() resetGame() resumeAt(3) end) -- (what loading a saved game from the pause menu does)
wait(0.3)
chk("a game loaded in the middle: the scene is over", function() return not CINEMA.active and not TITLE.running and W.boot == nil and W.lids == 1 end)
wait(12.0)
chk("...and one stays there", function() return near(P(), VAULT.checkpoints[3].pos, 1.0) and not CINEMA.active, tostring(P()) end)
act(function()
    BOOT.calm = true
    resetGame() W.most, W.raw = 0, 0
    for i = 0, 240 do TITLE.film(TITLE.seconds * i / 240) end
    TITLE.over()
    BOOT.begin()
    for i = 1, 300 do BOOT.film(BOOT.seconds * i / 300, BOOT.seconds / 300) if W.boot and W.boot.torn then W.most = math.max(W.most, W.boot.torn) end end
    BOOT.over()
    forge.scene.setPosition("Pod Glass 7", vec3(0, -2.42, 6.28))
end)
chk("calm: no tearing at all", function() return W.most == 0 and W.raw == 0, W.most .. " " .. W.raw end)
act(function() BOOT.calm = false log("DONE") end)

local qi = 1
DBG.tick = function(dt)
    while qi <= #Q do
        local s = Q[qi]
        if s.k == "a" then
            qi = qi + 1
            local ok, err = pcall(s.fn)
            if not ok then log("TEST ERROR " .. tostring(err)) end
        else
            s.left = (s.left or s.t) - dt
            if s.k == "u" and s.fn() then log("PASS " .. s.name) qi = qi + 1
            elseif s.left <= 0 then
                if s.k == "u" then log("FAIL " .. s.name .. " (timeout)") end
                qi = qi + 1
            else return end
        end
    end
end
