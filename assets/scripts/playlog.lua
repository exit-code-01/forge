-- playlog.lua - what the scripts tell the play log (sandbox/src/PlayLog.hpp, ADR-049): twice a second a line about
-- how things stand, and at once whatever is worth finding again. tools/dev/playlog.py reads it.
PLAYLOG = {}
local P = PLAYLOG
local due, was = 0.0, {}
function P.note(text) if forge.play and forge.play.note then forge.play.note(text) end end
function P.update(dt, pp)
    if not (forge.play and forge.play.state) then return end
    due = due - dt
    if due > 0 then return end
    due = 0.5
    local place = LAND.placeOf(pp)
    local cp = VAULT.cp()
    local c = VAULT.checkpoints[cp]
    local room = place == "vault" and VAULT.roomOf(pp.z) or nil
    local have = PACK.mem().have
    local track = {}
    for _, d in ipairs(Missions.list) do if Missions.status(d.id) == 1 then track[#track + 1] = d.id .. ":" .. Missions.bits(d.id) end end
    forge.play.state(table.concat({ place, room and "room " .. room .. (VAULT.roomSolved(room) and " open" or "") or c and c.area or "", "cp " .. cp, "hull " .. math.floor(COMBAT_MEM.hull),
        "things " .. have.scrap .. "/" .. have.wire .. "/" .. have.glass, "spark " .. (VAULT.drone.station and "sent" or VAULT.drone.carrying and "carries" or SPARK and SPARK.now() or "?"),
        table.concat(track, " "), CINEMA.active and "scene" or "" }, "; "))
    local view = forge.view.get()
    if was.view and view ~= was.view then P.note("view: " .. view) end
    if was.cp and cp ~= was.cp then P.note("checkpoint " .. cp) end
    was.view, was.cp = view, cp
end
