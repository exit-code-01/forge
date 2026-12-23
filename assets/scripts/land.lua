-- land.lua - places beyond the three old ones (ADR-046): who owns the light, the rules and the update there.
--
-- LAND.define{ id=, inside = function(pp) end, enter=, leave=, update = function(dt, pp) end, death = function(how, from) end }
-- Exactly one is current (or none: vault, valley, dam look after themselves). Entering is noticed by itself.
LAND = LAND or { list = {} }
local L = LAND
L.list, L.now = {}, nil

function L.define(d) L.list[#L.list + 1] = d end
function L.id() return L.now and L.now.id or nil end
function L.owns() return L.now ~= nil end -- its own light, sky and hints
function L.at(pp) for _, d in ipairs(L.list) do if d.inside(pp) then return d end end return nil end
function L.update(dt, pp)
    local d = L.at(pp)
    if d ~= L.now then
        if L.now and L.now.leave then L.now.leave(d) end
        L.now = d
        forge.log("land: " .. (d and d.id or "none"))
        if d and d.enter then d.enter() end
    end
    if d and d.update then d.update(dt, pp) end
end
function L.reset() for _, d in ipairs(L.list) do if d.reset then d.reset() end end end
