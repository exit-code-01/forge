-- tools/dev/shot_gfx.lua - ten fixed views for before/after renderer pictures.
-- Teleports only (the Spillway resumes its checkpoint for the right mood); no
-- puzzle logic. Run through tools/dev/shot_gfx.sh, which screenshots each view
-- when its "T> SHOT <n>_<name>" line appears (3 s after the teleport).
local Q = {}
local function log(s) forge.log("T> " .. s) end
local function act(fn) Q[#Q + 1] = { k = "a", fn = fn } end
local function wait(sec) Q[#Q + 1] = { k = "w", t = sec } end
local n = 0
local function view(name, x, y, z, yaw, pitch)
    n = n + 1
    local label = string.format("%02d_%s", n, name)
    act(function()
        forge.player.teleport(vec3(x, y, z))
        forge.player.set_yaw(yaw, pitch)
    end)
    wait(3.0)
    act(function() log("SHOT " .. label) end)
    wait(1.5) -- the capture happens here, with the view unchanged
end
wait(1.0)
view("r1", 0, 1.5, 4.0, 0, -12)
view("r5", 0, 1.5, -47.0, 0, -12)
view("r9", 0, 1.5, -95.0, 0, -12)
view("r13", 0, 1.5, -177.0, 0, -12)
view("r17", -3, 1.5, -253.0, 0, -12)
act(function() forge.scene.setPosition("Srf Lift", vec3(400, -0.1, 36.5)) end)
view("surface", 400.0, 1.3, 36.5, 0, -6)
view("ledge", 423.0, 5.5, -19.0, 0, -12)
view("valley", 382.0, 1.0, -22.0, 0, -6)
act(function() DBG.resume(SPILLWAY.CP.plaza) end)
wait(1.5)
view("plaza", 800.0, 1.95, 12.0, 0, -6)
view("turbine", 825.0, 1.95, -8.5, 0, -6)
act(function() log("DONE") end)

local qi = 1
DBG.tick = function(dt)
    local guard = 0
    while qi <= #Q and guard < 50 do
        guard = guard + 1
        local st = Q[qi]
        if st.k == "a" then
            local ok, err = pcall(st.fn)
            if not ok then log("SHOT ERROR " .. tostring(err)) end
            qi = qi + 1
        else
            st.left = (st.left or st.t) - dt
            if st.left > 0 then return end
            qi = qi + 1
            return
        end
    end
end
log("shot sequencer queued: " .. n .. " views")
