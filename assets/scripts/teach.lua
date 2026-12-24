-- teach.lua - each control is shown once, when it is first needed (ADR-039).
-- The host draws the key or button (forge.hud.teach takes actions, not keys).
TEACH = {}
local T = TEACH
local known, shown, shownT, moved, lastP, calm = {}, nil, 0.0, 0.0, nil, 0.0

-- In order of need; the first that applies is shown. room: from there on; a player who
-- starts further on (a saved game) knows it. least: seconds it stays at least.
local LESSONS = {
    { id = "drop",  show = { "throw", "drop" }, room = 0, when = function(c) return c.holding end, done = function(c) return not c.holding end },
    { id = "move",  show = { "look", "move" }, room = 0, done = function() return moved > 2.5 end },
    { id = "grab",  show = { "grab" }, room = 0, when = function(c) return c.crateNear end, done = function(c) return c.holding end },
    { id = "jump",  show = { "jump" }, room = 1, done = function(c) return c.vy > 2.5 end, most = 14 },
    { id = "eyes", show = { "view" }, room = 2, when = function() return known.jump end, done = function() return false end, least = 2, most = 8 },
    { id = "sprint", show = { "sprint" }, room = 4, done = function(c) return c.speed > 5.6 end, most = 14 },
    { id = "send",  show = { "send" }, room = 5, done = function(c) return c.parked or c.stationed end },
    { id = "finds", show = { "book" }, room = 14, when = function() return PACK and PACK.total > 0 end, done = function() return BOOK.seen end, least = 2, most = 12 },
    { id = "hurt", show = { "mend" }, room = 8, when = function() return HULL and HULL.share() < 0.75 and HULL.canMend() and not (FOES and FOES.fighting()) end, done = function() return (COMBAT.count.mend or 0) >= 1 end, least = 2, most = 14 },
    { id = "map", show = { "map" }, room = 30, when = function() return PACK and PACK.mem().map end, done = function() return BOOK.seen end, most = 14 },
    { id = "book", show = { "book" }, room = 30, when = function() return PACK and PACK.mem().plans.strider end, done = function() return BOOK.seen end, most = 12 },
    { id = "ask", show = { "way" }, room = 30, when = function() return PACK and PACK.mem().plans.strider and not PACK.mem().made.strider and not PACK.can("strider") and not (LAND and LAND.now) end, done = function() return forge.input.pressed("g") end, least = 2, most = 16 },
    { id = "dash", show = { "jump", "dash" }, room = 30, when = function() return PACK and PACK.wears("strider") end, done = function() return (CAPSULE.burst.count or 0) > 1 end, least = 2 },
    -- fights (combat.lua) and open country: only where they are needed
    { id = "fight", show = { "strike", "dodge" }, room = 30, when = function() return FOES and FOES.fighting() end, done = function() return (COMBAT.count.strike or 0) >= 2 and (COMBAT.count.dodge or 0) >= 1 end, least = 3, most = 16 },
    { id = "guard", show = { "guard", "pulse" }, room = 30, when = function() return known.fight and FOES and FOES.fighting() end, done = function() return (COMBAT.count.guard or 0) >= 1 and (COMBAT.count.pulse or 0) >= 1 end, least = 3, most = 16 },
    { id = "mend", show = { "mend" }, room = 30, when = function() return COMBAT and COMBAT.on and COMBAT.mem().hull < 60 and PACK.mem().have.scrap > 0 and not FOES.fighting() end, done = function() return (COMBAT.count.mend or 0) >= 1 end, least = 2, most = 10 },
    { id = "view", show = { "view", "journal" }, room = 30, when = function() return LAND and LAND.id() == "wood" end, done = function() return false end, least = 2, most = 9 },
    { id = "way", show = { "way" }, room = 30, when = function() return LAND and LAND.id() == "wood" and WOOD.mem().boot >= 2 end, done = function() return WOOD.mem().asked == true end, least = 2, most = 20 },
    { id = "hook", show = { "hook" }, room = 30, when = function() return PACK and PACK.wears("drum") end, done = function() return (HOOK.count or 0) >= 1 end, least = 2, most = 16 },
    { id = "park",  show = { "park" }, room = 5, when = function(c) return c.parked or c.stationed end, done = function(c) return not c.parked and not c.stationed end, most = 9 },
}
function T.reset() known, shown, shownT, moved, lastP, calm = {}, nil, 0.0, 0.0, nil, 0.0 forge.hud.teach({}) end

function T.update(dt, c)
    local p = c.place
    if lastP then
        local d = math.sqrt((p.x - lastP.x) ^ 2 + (p.z - lastP.z) ^ 2)
        if d < 1.0 then moved = moved + d end
    end
    lastP = p
    calm = calm + dt
    local want = nil
    if not c.busy then
        for _, l in ipairs(LESSONS) do
            if c.room > l.room + 1 and l.id ~= "hurt" and l.id ~= "finds" then known[l.id] = true end
            if not known[l.id] and c.room >= l.room and (not l.when or l.when(c) or (shown == l and l.id ~= "grab")) then want = l break end
        end
    end
    -- stuck: the way to start over
    if not want and not c.busy and c.stuck >= 2 and calm > 60.0 then want = { id = "respawn", show = { "respawn" }, most = 8 } end
    if shown and shown.id == "respawn" and (shownT < 8.0) then want = shown end
    if (want and want.id) ~= (shown and shown.id) then
        shown, shownT = want, 0.0
        forge.hud.teach(want and want.show or {})
        if want and want.id == "respawn" then calm = 0.0 end
    end
    if shown then
        shownT = shownT + dt
        local least = shown.least or 1.2
        if shownT > least and ((shown.done and shown.done(c)) or (shown.most and shownT > shown.most)) then
            known[shown.id] = true
            if shown.id ~= "respawn" then calm = 0.0 end
            shown = nil
            forge.hud.teach({})
        end
    end
end

-- What the Settings page may name (actions). The rest shows as sealed rows.
function T.knownList()
    local r = VAULT.cp and VAULT.cp() or 1
    local list = { "look", "move", "sprint", "jump", "grab", "throw", "drop", "respawn", "pause" }
    if r >= 4 then list[#list + 1] = "send" list[#list + 1] = "park" end -- Room 5
    if r >= 9 then list[#list + 1] = "use" list[#list + 1] = "mend" end -- the bay
    list[#list + 1] = "view"
    if BOOK and BOOK.may() then list[#list + 1] = "book" if PACK.mem().map then list[#list + 1] = "map" end end
    if PACK and PACK.mem().made.strider then list[#list + 1] = "dash" end
    if r > (VAULT.facilityCps or 12) and not (COMBAT and COMBAT.on) then list[#list + 1] = "way" end
    if COMBAT and COMBAT.on then for _, a in ipairs({ "strike", "pulse", "guard", "dodge", "lock", "way", "journal" }) do list[#list + 1] = a end end
    if PACK and PACK.mem().made.drum then list[#list + 1] = "hook" end
    return table.concat(list, " ")
end
