local Q = {}
local function log(s) forge.log("T> " .. s) end
local function act(fn) Q[#Q + 1] = { k = "a", fn = fn } end
local function wait(sec) Q[#Q + 1] = { k = "w", t = sec } end
local function untilC(label, fn, timeout)
    Q[#Q + 1] = { k = "u", fn = fn, timeout = timeout, label = label }
end
local function chk(label, fn)
    act(function()
        local ok, extra = fn()
        log((ok and "PASS " or "FAIL ") .. label .. (extra ~= nil and (" [" .. tostring(extra) .. "]") or ""))
    end)
end
local function tp(x, y, z) act(function() forge.player.teleport(vec3(x, y, z)) end) end
local function put(name, x, y, z) act(function() forge.scene.setPosition(name, vec3(x, y, z)) end) end
local function pos(name) return forge.scene.getPosition(name) end
local function P() return forge.player.position() end
local S = DBG.state
local function near(a, b) return (a - b):length() end

-- ---- cores
act(function() forge.game.delete_save("auto") end) -- ADR-035: this run writes a fresh one
wait(1.0)
for i, c in ipairs(CORE_POS) do tp(c.x, c.y, c.z); wait(0.25) end
chk("cores all " .. #CORE_POS .. " collected (8 facility + 3 Surface)", function() return DBG.cores.n == #CORE_POS, DBG.cores.n end)
chk("cores_best saved", function() return forge.game.load("cores_best") >= 8 end)

-- ---- R12 fix
tp(0, 1.5, -170.9); wait(1.2)
chk("p12 ignores player body", function() return S.plates.p12 ~= true, P().y end)

-- ---- R15
tp(-3, 1.5, -215); wait(0.4)
put("Crate R15", -6.0, 4.5, -214.5); wait(1.5)
chk("impact counted", function() return (DBG.crateTrack["Crate R15"].impacts or 0) >= 1, DBG.crateTrack["Crate R15"].impacts end)
put("Crate R15", 1.0, 0.4, -219.0); wait(3.0)
chk("belt default south: crate rests at backstop", function() return math.abs(pos("Crate R15").z + 216.1) < 0.4, pos("Crate R15").z end)
tp(1.0, 1.3, -219.5); wait(0.3)
local z0
act(function() z0 = P().z end); wait(1.2)
chk("player carried south by belt", function() return P().z - z0 > 1.5, P().z - z0 end)
tp(-6, 1.5, -217.4)
untilC("p15r pressed by player", function() return S.plates.p15r == true end, 3)
untilC("crate rides north through slot onto p15a", function() return S.plates.p15a == true end, 16)
chk("   crate z at p15a", function() return true, pos("Crate R15").z end)
untilC("Gate 15 opens", function() return DBG.doors["Gate 15"].want == true end, 2)
tp(-3, 1.5, -219.0); wait(3.0)
chk("p15a holds after belt reverses", function() return S.plates.p15a == true, pos("Crate R15").z end)
chk("Gate 15 stays open", function() return DBG.doors["Gate 15"].want == true end)
put("Crate R15", -6.0, 0.4, -226.5)
untilC("p15b opens Door 15", function() return DBG.doors["Door 15"].want == true end, 3)
tp(-3, 1.5, -228.5); wait(0.3)

-- ---- R16
tp(-3, 1.5, -233.0); wait(0.8)
chk("lift idle at south dock", function() return math.abs(DBG.lift.z + 237.25) < 0.01 and not DBG.lift.moving end)
put("Crate R16", 0.5, 0.4, -233.5)
untilC("p16s weighed by crate", function() return S.plates.p16s == true end, 3)
tp(-3, 1.2, -237.25)
untilC("lift reaches north dock", function() return DBG.lift.z <= -244.7 end, 9)
chk("player rode with lift", function() return P().z < -243, P().z end)
chk("player on lift (y)", function() return P().y > 0.3, P().y end)
wait(2.2)
untilC("lift heading south again", function() return DBG.lift.z > -242 and DBG.lift.moving end, 6)
local zb
act(function() zb = DBG.lift.z; forge.scene.setPosition("Crate R16", vec3(-6.0, 0.4, -233.0)) end)
wait(0.5)
chk("unpowered lift keeps heading south", function() return DBG.lift.z >= zb, DBG.lift.z end)
untilC("unpowered lift parks at south dock", function() return math.abs(DBG.lift.z + 237.25) < 0.01 end, 9)
wait(1.0)
chk("lift stays parked", function() return not DBG.lift.moving and math.abs(DBG.lift.z + 237.25) < 0.01 end)
tp(-6, -1.0, -240.0)
wait(0.6)
chk("player zapped + respawned", function() return P().y > 0.3 and math.abs(P().x + 3) < 0.1, string.format("%.1f %.1f %.1f", P().x, P().y, P().z) end)
put("Crate R16", -3.0, -1.5, -240.0); wait(0.5)
chk("crate in pit returns home", function() return pos("Crate R16").z > -234, pos("Crate R16").z end)
tp(-6.5, 1.5, -247.9); wait(1.5)
chk("p16n ignores player", function() return S.plates.p16n ~= true end)
put("Crate R16", -6.5, 0.4, -247.9)
untilC("crate on p16n opens Door 16", function() return DBG.doors["Door 16"].want == true end, 3)

-- ---- R17
tp(-3, 1.5, -253.0); wait(0.5)
put("Prism 17", -6.0, 0.36, -258.0); wait(1.2)
chk("prism on marker connects", function() return S.circuit == true end)
chk("Door 17 shut without battery", function() return DBG.doors["Door 17"].want ~= true end)
put("Prism 17", -3.0, 0.36, -258.0); wait(0.8)
chk("prism off marker disconnects", function() return S.circuit == false end)
put("Prism 17", -6.4, 0.36, -258.1)
untilC("forgiveness eases prism onto marker", function() return S.circuit == true end, 4)
chk("   prism x", function() return true, pos("Prism 17").x end)
put("Battery 17", 3.5, 1.05, -207.4); wait(1.2)
chk("socket 14 rejects battery", function() return S.sockets.s14 ~= true end)
put("Battery 17", -8.9, 0.36, -252.6)
put("Prism 17", 3.5, 1.05, -207.4); wait(1.2)
chk("socket 14 rejects prism", function() return S.sockets.s14 ~= true end)
put("Prism 17", -6.0, 0.36, -258.0)
put("Crate R15", 1.0, 0.36, -264.0); wait(1.5)
chk("socket 17 rejects crate", function() return S.sockets.s17 ~= true end)
put("Crate R15", -6.0, 0.4, -216.0)
put("Battery 17", 1.0, 2.56, -264.0)
untilC("battery seats in socket 17", function() return S.sockets.s17 == true end, 3)
untilC("Door 17 opens with circuit + socket", function() return DBG.doors["Door 17"].want == true end, 3)
put("Prism 17", -3.0, 0.36, -256.0); wait(0.8)
chk("Door 17 closes when circuit breaks", function() return DBG.doors["Door 17"].want == false end)
put("Prism 17", -5.0, 0.5, -253.1); wait(0.3)
act(function() forge.physics.set_velocity(forge.scene.bodyId("Prism 17"), vec3(-11, 0, 0)) end)
untilC("Glass 17 shatters", function() return DBG.glasses[#DBG.glasses].broken == true end, 2)
tp(-3, 1.5, -253.0); wait(0.3)
put("Prism 17", -2.0, 0.36, -260.0); put("Battery 17", 2.0, 0.36, -255.0)
act(function() DBG.resetRoom() end); wait(0.3)
chk("room reset returns prism", function() return near(pos("Prism 17"), vec3(0, 0.36, -254)) < 0.2 end)
chk("room reset returns battery", function() return near(pos("Battery 17"), vec3(-8.9, 0.36, -252.6)) < 0.2 end)
put("Battery 17", 1.0, 2.56, -264.0); put("Prism 17", -6.0, 0.36, -258.0); wait(1.5)
chk("Door 17 open again", function() return DBG.doors["Door 17"].want == true end)
-- ---- reset + second pass
act(function() DBG.reset() end); wait(0.6)
chk("reset clears state", function() return S.circuit == false and not S.plates.p15a and DBG.cores.n == 0 and not DBG.isWon() end)
tp(-3, 1.5, -253); wait(0.5)
put("Prism 17", -6.0, 0.36, -258.0); wait(1.0)
chk("pass2 circuit connects", function() return S.circuit == true end)
put("Prism 17", -6.0, 0.36, -255.0); wait(0.6)
chk("pass2 circuit drops", function() return S.circuit == false end)
chk("pass2 Glass 17 exists", function() return forge.scene.exists("Glass 17") end)
tp(-3, 1.5, -215); wait(0.3)
put("Crate R15", 1.0, 0.4, -218.0); wait(2.5)
chk("pass2 belt carries crate south", function() return pos("Crate R15").z > -216.8, pos("Crate R15").z end)
tp(-6, 1.5, -217.4)
untilC("pass2 crate rides north onto p15a", function() return S.plates.p15a == true end, 16)
-- pass 2 finished: re-solve R17 fully, then win (the win screen halts scripts)
put("Battery 17", 1.0, 2.56, -264.0); put("Prism 17", -6.0, 0.36, -258.0); wait(1.5)
chk("pass2 Door 17 opens", function() return DBG.doors["Door 17"].want == true end)
-- ADR-031: the end pad is the freight lift now; the win moved to the Surface
-- (tools/dev/test_surface.lua plays it). Board, ride, arrive, not yet won.
tp(-3, 1.5, -270.5)
untilC("end pad boards the freight lift", function() return SURFACE.mem().ride.phase ~= "idle" end, 3)
untilC("freight lift reaches the Surface", function() return SURFACE.mem().ride.phase == "done" and P().x > 390 end, 16)
chk("arrival is not the win (the run ends on the Surface)", function() return DBG.isWon() == false end)
act(function() log("run time " .. string.format("%.1f", DBG.run.t) .. " best=" .. forge.game.load("best_time")) end)

-- ---- save slots (ADR-035): autosave on checkpoints; a slot round-trips
-- checkpoint, data cores, the run clock and mission progress
chk("autosave holds the latest checkpoint", function()
    local t = forge.game.read_save("auto")
    return t ~= nil and tonumber(t:match("checkpoint=(%d+)")) == DBG.cp(), t and t:match("checkpoint=(%d+)") end)
local SV = {}
tp(CORE_POS[9].x, CORE_POS[9].y, CORE_POS[9].z); wait(0.25)
tp(CORE_POS[10].x, CORE_POS[10].y, CORE_POS[10].z); wait(0.25)
act(function()
    forge.game.delete_save("test")
    SV.cp, SV.n, SV.t = DBG.cp(), DBG.cores.n, DBG.run.t
    SV.ascend, SV.signal = Missions.status("ascend"), Missions.status("signal")
    SV.ok = saveGame("test")
end)
chk("save: slot file written", function() return SV.ok == true and forge.game.read_save("test") ~= nil end)
chk("save: 2 cores, past the start", function() return SV.n == 2 and SV.cp > 1, SV.cp end)
act(function() resetGame() end); wait(0.5)
chk("save: run changed before the load", function() return DBG.cp() == 1 and DBG.cores.n == 0 and DBG.run.t < 1 end)
act(function() SV.loaded = loadGame("test") end); wait(0.5)
chk("load: checkpoint restored", function() return SV.loaded == true and DBG.cp() == SV.cp, DBG.cp() end)
chk("load: player at that checkpoint", function()
    return near(P(), DBG.checkpoints[SV.cp].pos) < 1.5, string.format("%.1f %.1f %.1f", P().x, P().y, P().z) end)
chk("load: same data cores", function()
    return DBG.cores.n == SV.n and DBG.cores.got[9] == true and DBG.cores.got[10] == true, DBG.cores.n end)
chk("load: run clock restored", function()
    return SV.t > 5 and math.abs(DBG.run.t - SV.t) < 1.5, string.format("%.1f vs %.1f", DBG.run.t, SV.t) end)
chk("load: mission progress restored", function()
    return Missions.status("ascend") == SV.ascend and Missions.status("signal") == SV.signal, Missions.status("ascend") end)
act(function() SV.del = forge.game.delete_save("test") end)
chk("save: test slot deleted", function() return SV.del == true and forge.game.read_save("test") == nil end)

-- ---- ADR-037: no hit through the level. The old sweep extrapolated a crate's
-- approach velocity straight through the CLOSED tutorial door into the pane's
-- box behind it. DBG.swept is the real sweep on a hand-made track (25 m/s,
-- 30 fps); the throws are real bodies.
act(function() resetGame() end); wait(0.5)
tp(0, 1.0, 3.0); wait(0.5)
local GLC, GLH = vec3(0.0, 1.05, -7.9), vec3(1.6, 1.5, 0.7) -- the pane's sweep box (half + 0.3)
local function track()
    return { qx = 0, qy = 1.0, qz = -6.6, px = 0, py = 1.0, pz = -6.75, ox = 0, oy = 0, oz = -25,
             dt = 1 / 30, speed = 25 }
end
local function throwA()
    act(function()
        forge.scene.setPosition("Crate A", vec3(0.0, 1.2, -4.5))
        forge.physics.set_velocity(forge.scene.bodyId("Crate A"), vec3(0, 0, -24))
    end)
end
chk("sweep: tutorial door closed, pane up", function()
    return forge.scene.exists("Glass") and pos("Exit Door").y < 1.5, pos("Exit Door").y end)
chk("sweep: a 25 m/s approach is no hit through the closed door", function()
    return DBG.swept(track(), GLC, GLH.x, GLH.y, GLH.z) == false end)
throwA(); wait(1.0)
chk("sweep: a crate thrown at the closed door leaves the pane behind it whole", function()
    return forge.scene.exists("Glass") and pos("Crate A").z > -7.0, pos("Crate A").z end)
put("Crate B", -3.0, 0.6, 2.0); wait(1.6) -- onto plate T: the door opens
chk("sweep: the same approach through the open doorway is a hit", function()
    return pos("Exit Door").y > 3.0 and DBG.swept(track(), GLC, GLH.x, GLH.y, GLH.z) == true end)
throwA()
untilC("sweep: a real throw through the open door shatters the pane", function()
    return not forge.scene.exists("Glass") end, 2)

-- ---- ADR-037: Room 11, a charged crate through Glass 11 rings Bell C (the pane
-- it breaks this update must not block its own bell sweep). Real bodies at the
-- normal frame rate; the same-update ordering is by construction (tracking,
-- glass, then bells in update).
act(function() resetGame() end); wait(0.5)
tp(-3.0, 1.5, -146.5); wait(0.6)
act(function()
    forge.scene.setPosition("Crate R11a", vec3(-3.0, 1.2, -152.0))
    forge.physics.set_velocity(forge.scene.bodyId("Crate R11a"), vec3(0, 0, -25))
end)
untilC("r11: a charged crate shatters Glass 11 AND rings Bell C", function()
    return not forge.scene.exists("Glass 11") and S.bells.bC == true end, 3)

-- ---- ADR-037: damaged saves. A cut-short newest autosave is skipped by
-- Continue and shows as Damaged; a corrupt slot fails to load and leaves the
-- run as it was; with no valid save at all, Continue is the legacy settings
-- checkpoint. Dev saves (build/_saves); every file made here is removed.
local DM = { pre = {} }
act(function()
    -- isolate: back up and clear EVERY dev slot (Continue reads them all)
    for _, s in ipairs({ "slot1", "slot2", "slot3", "auto" }) do
        DM.pre[s] = forge.game.read_save(s)
        forge.game.delete_save(s)
    end
    DM.ok1 = saveGame("slot1") -- an older, whole save
end)
wait(1.1) -- the cut autosave below is the NEWEST file (saved_unix is in seconds)
act(function()
    local full = saveState()
    local _, e = full:find("checkpoint=", 1, true)
    DM.cutOk = forge.game.write_save("auto", full:sub(1, e)) -- cut right after "checkpoint="
    DM.bad = forge.game.write_save("slot2", (saveState():gsub("time=[^\n]*", "time=abc")))
end)
chk("damaged: a whole save checks out", function() return DM.ok1 == true and saveValid("slot1") end)
chk("damaged: the cut-short autosave exists but is not valid (Damaged)", function()
    return DM.cutOk == true and forge.game.read_save("auto") ~= nil and saveValid("auto") == false end)
chk("damaged: Continue skips it for the older whole slot", function() return continueSlot() == "slot1", continueSlot() end)
chk("damaged: an out-of-range checkpoint is rejected", function()
    return parseSave((saveState():gsub("checkpoint=%d+", "checkpoint=999"))) == nil end)
chk("damaged: a complete mission with no objective bits is rejected", function()
    local t = saveState():gsub("mis_ascend_st=[^\n]*", "mis_ascend_st=2"):gsub("mis_ascend_obj=[^\n]*", "mis_ascend_obj=0")
    return parseSave(t) == nil end)
chk("damaged: mission status 3 is rejected", function()
    return parseSave((saveState():gsub("mis_ascend_st=[^\n]*", "mis_ascend_st=3"))) == nil end)
chk("damaged: seq=2147483648 is rejected", function()
    return parseSave((saveState():gsub("seq=%d+", "seq=2147483648"))) == nil
        and parseSave((saveState():gsub("seq=%d+", "seq=2147483647"))) ~= nil end)
act(function()
    DM.cp, DM.n, DM.t, DM.at = DBG.cp(), DBG.cores.n, DBG.run.t, P()
    DM.loaded = loadGame("slot2")
end)
chk("damaged: a corrupt slot fails to load", function() return DM.bad == true and DM.loaded == false end)
chk("damaged: ...and the run is unchanged", function()
    return DBG.cp() == DM.cp and DBG.cores.n == DM.n and DBG.run.t == DM.t and near(P(), DM.at) < 0.01 end)
act(function()
    forge.game.delete_save("slot1") -- now only damaged saves are left
    DM.cont = continueSlot()
end)
chk("legacy: no valid save -> Continue falls back to the settings checkpoint", function() return DM.cont == nil end)
act(function() resetGame(); resumeAt(4) end); wait(0.5) -- what the host's legacy Continue runs
chk("legacy: that Continue lands on the checkpoint", function()
    return DBG.cp() == 4 and near(P(), DBG.checkpoints[4].pos) < 1.5, DBG.cp() end)
-- implausible snapshot (time=1e30): Damaged, fails to load, run untouched,
-- and the next checkpoint still autosaves (saveBusy never stuck)
act(function()
    forge.game.delete_save("auto")
    DM.huge = forge.game.write_save("slot3", (saveState():gsub("time=[^\n]*", "time=1e30")))
    DM.cp, DM.n, DM.t, DM.at = DBG.cp(), DBG.cores.n, DBG.run.t, P()
    DM.hugeLoad = loadGame("slot3")
end)
chk("damaged: time=1e30 is reported Damaged", function() return DM.huge == true and saveValid("slot3") == false end)
chk("damaged: time=1e30 fails to load and the run is unchanged", function()
    return DM.hugeLoad == false and DBG.cp() == DM.cp and DBG.cores.n == DM.n and DBG.run.t >= DM.t
        and near(P(), DM.at) < 0.5 end)
act(function() VAULT.setCp(DBG.cp() + 1, true) end)
chk("damaged: the next checkpoint still autosaves", function() return saveValid("auto") end)
-- same-second saves: Continue picks the later one (seq tie-break)
act(function()
    forge.game.delete_save("auto"); forge.game.delete_save("slot3")
    forge.game.write_save("slot2", saveState())
    forge.game.write_save("slot1", saveState())
    DM.c1 = continueSlot()
    forge.game.write_save("slot2", saveState())
    DM.c2 = continueSlot()
end)
chk("continue: two saves in one second -> the later one (slot1, then slot2)", function()
    return DM.c1 == "slot1" and DM.c2 == "slot2", tostring(DM.c1) .. "," .. tostring(DM.c2) end)
act(function()
    for _, s in ipairs({ "slot1", "slot2", "slot3", "auto" }) do
        forge.game.delete_save(s)
        if DM.pre[s] then forge.game.write_save(s, DM.pre[s]) end -- (dev dir) put back what was there
    end
end)

act(function() log("DONE") end)

-- ---- scheduler
local qi, waitLeft, ucur = 1, 0, nil
DBG.tick = function(dt)
    local guard = 0
    while qi <= #Q and guard < 200 do
        guard = guard + 1
        local st = Q[qi]
        if st.k == "a" then
            local ok, err = pcall(st.fn)
            if not ok then log("TEST ERROR " .. tostring(err)) end
            qi = qi + 1
        elseif st.k == "w" then
            if not st.left then st.left = st.t end
            st.left = st.left - dt
            if st.left > 0 then return end
            qi = qi + 1
            return
        else -- until
            st.e = (st.e or 0) + dt
            if st.fn() then
                log("PASS " .. st.label .. string.format(" [%.1fs]", st.e))
                qi = qi + 1
            elseif st.e >= st.timeout then
                log("FAIL " .. st.label .. " (timeout)")
                qi = qi + 1
            else
                return
            end
        end
    end
end
