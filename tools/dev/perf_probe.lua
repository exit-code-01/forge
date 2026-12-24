-- tools/dev/perf_probe.lua - frame time at four fixed views (facility R1, R17,
-- Surface arrival, Spillway plaza). Teleports only; no puzzle logic.
-- cp tools/dev/perf_probe.lua build/_start.lua && FORGE_VSYNC=0 FORGE_PERFLOG=1 bash tools/dev/rundev.sh 55
-- (FORGE_VSYNC=0 requests MAILBOX so frame times are not capped to the display)
-- (FORGE_EXE=build/release/bin/forge_sandbox.exe for the release build)
-- Prints "T> PERF <spot> frame avg X ms, max Y ms over N frames" per spot.
local Q = {}
local function log(s) forge.log("T> " .. s) end
local function act(fn) Q[#Q + 1] = { k = "a", fn = fn } end
local function wait(sec) Q[#Q + 1] = { k = "w", t = sec } end
local perf = { n = 0, sum = 0, max = 0 }
local function spot(label, x, y, z, yaw, pitch)
    act(function()
        forge.player.teleport(vec3(x, y, z))
        forge.player.set_yaw(yaw, pitch or 0)
    end)
    wait(2.0) -- settle: location mood blend, streaming, first-frame hitches
    act(function() perf.on, perf.n, perf.sum, perf.max = true, 0, 0, 0 end)
    wait(4.0)
    act(function()
        perf.on = false
        local p = forge.player.position()
        log(string.format("PERF %s frame avg %.2f ms, max %.2f ms over %d frames (at %.1f %.1f %.1f)",
            label, perf.sum / math.max(perf.n, 1) * 1000, perf.max * 1000, perf.n, p.x, p.y, p.z))
    end)
end
wait(1.0)
spot("R1", 0, 1.5, 4.0, 0)
spot("R17", -3, 1.5, -165.0, 0)
act(function() forge.scene.setPosition("Srf Lift", vec3(400, -0.1, 36.5)) end)
spot("surface", 400.0, 1.3, 36.5, 0)
spot("spillway", 800.0, 1.95, 14.0, 0)
act(function() log("DONE") end)

local qi = 1
DBG.tick = function(dt)
    if perf.on then
        perf.n, perf.sum = perf.n + 1, perf.sum + dt
        if dt > perf.max then perf.max = dt end
    end
    local guard = 0
    while qi <= #Q and guard < 50 do
        guard = guard + 1
        local st = Q[qi]
        if st.k == "a" then
            local ok, err = pcall(st.fn)
            if not ok then log("PROBE ERROR " .. tostring(err)) end
            qi = qi + 1
        else
            st.left = (st.left or st.t) - dt
            if st.left > 0 then return end
            st.left = nil
            qi = qi + 1
            return
        end
    end
end
log("perf probe queued: " .. #Q .. " steps")
