-- tools/dev/test_drone.lua - F sends SPARK to what one looks at, from wherever he floats; Q brings
-- him back; he says why not. Uses dronePlan / droneGo as the F key does. About 40 s.
local function log(s) forge.log("T> " .. s) end
local pass, fail = 0, 0
local function chk(l, ok, x) if ok then pass = pass + 1 else fail = fail + 1 end log((ok and "PASS " or "FAIL ") .. l .. " [" .. tostring(x) .. "]") end
local function wait(t) while t > 0 do t = t - coroutine.yield() end end
local function P() return forge.player.position() end
local function look(at) -- turn the eyes to a point
    local p = P()
    local dx, dy, dz = at.x - p.x, at.y - (p.y + 0.65), at.z - p.z
    forge.player.set_yaw(math.deg(math.atan(dx, -dz)), math.deg(math.atan(dy, math.sqrt(dx * dx + dz * dz))))
    wait(0.1)
end
local function send(at)
    look(at)
    local plan = dronePlan(P())
    droneGo(plan, P(), forge.scene.getPosition("Drone"))
    return plan
end
local function run()
    -- { name, where the player stands, what he looks at, what SPARK should do, plate it presses }
    local CASES = {
        { "R5 plate", vec3(-2.0, 1.0, -59.5), vec3(3.5, 0.1, -63.0), "hold the plate", "p5" },
        { "R5 plate, from the doorway", vec3(0.0, 1.0, -57.6), vec3(3.5, 0.1, -63.0), "hold the plate", "p5" },
        { "R6 plate", vec3(1.0, 1.0, -70.8), vec3(-3.5, 0.1, -75.0), "hold the plate", "p6" },
        { "R6 beam", vec3(2.0, 1.0, -70.8), vec3(0.6, 1.1, -74.0), "block the beam", nil },
        { "R8 beam", vec3(-2.5, 1.0, -94.8), vec3(0.4, 1.1, -97.0), "block the beam", nil },
        { "R10 wing plate", vec3(-4.0, 1.0, -122.6), vec3(-5.5, 0.1, -123.5), nil, "p10w" },
        { "R12 far pad", vec3(0.0, 1.0, -163.0), vec3(0.0, 0.1, -170.9), nil, "p12" },
        { "R16 lift plate", vec3(-3.0, 1.0, -232.6), vec3(0.5, 0.1, -233.5), nil, "p16s" },
    }
    for _, c in ipairs(CASES) do
        droneBack()
        forge.player.teleport(c[2])
        wait(1.6)
        local plan = send(c[3])
        chk(c[1] .. ": he goes", plan.ok and (not c[4] or plan.word == c[4]), plan.word)
        wait(2.4)
        if c[5] then chk(c[1] .. ": and it is held", DBG.state.plates[c[5]] == true, tostring(DBG.state.plates[c[5]]))
        elseif c[4] == "block the beam" then chk(c[1] .. ": and it is cut", DBG.state.lasers[c[1]:sub(1, 2) == "R6" and "l6" or "l8"] == true, "beam") end
    end
    -- back
    droneBack()
    wait(2.2)
    local d, p = forge.scene.getPosition("Drone"), P()
    chk("Q brings him back", math.abs(d.x - p.x) + math.abs(d.z - p.z) < 4.5, string.format("%.1f away", math.sqrt((d.x - p.x) ^ 2 + (d.z - p.z) ^ 2)))
    -- into the chasm: no, and why
    forge.player.teleport(vec3(-3.0, 1.0, -164.0)) wait(1.4)
    look(vec3(-3.0, -9.0, -168.0))
    local plan = dronePlan(P())
    chk("the chasm is refused, with a word", plan.ok == false and #plan.word > 3, plan.word)
    -- forgotten in Room 5: he follows once we are far on
    forge.player.teleport(vec3(-2.0, 1.0, -59.5)) wait(1.4)
    send(vec3(3.5, 0.1, -63.0)) wait(1.5)
    forge.player.teleport(vec3(0.0, 1.0, -83.0)) wait(4.5)
    d, p = forge.scene.getPosition("Drone"), P()
    chk("left behind, he follows by himself", math.abs(d.z - p.z) < 5.0, string.format("%.1f m behind", math.abs(d.z - p.z)))
    log(pass .. " passed, " .. fail .. " failed")
end
local co, w = coroutine.create(run), 1.0
DBG.tick = function(dt)
    if w > 0 then w = w - dt return end
    local ok, err = coroutine.resume(co, dt)
    if not ok then log("TEST ERROR " .. tostring(err)) end
    if not ok or coroutine.status(co) == "dead" then DBG.tick = nil log("DONE") end
end
