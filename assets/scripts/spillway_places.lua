-- assets/scripts/spillway_places.lua - small places off the path at the dam, each with a reason to go there
-- (models: tools/blender/build_dam_places.py; the ground under them: tools/gen_dam_rock.py; what lies there: the
-- finds d_* in spillway.lua), and what was left in plain sight on the crest. Looks only, no text.
-- Included by spillway_dress.lua, which calls SPILLWAY_PLACES.build(put).

local P = {}
SPILLWAY_PLACES = P

-- model, x, z, about how high, yaw, solid?
P.LIST = {
    { "spl_lookout", 757.2, -18.6, 12.4, 90, true },   -- the shelf over the crown stairs: a seat with a view of the whole yard
    { "spl_skiff", 755.6, -43.4, 9.0, 196, true },     -- the cove behind the crest's west end
    { "spl_lineman", 754.6, 6.6, 6.4, 62, true },      -- the ledge over the yard
    { "spl_handcart", 842.3, -11.4, 1.3, 20, true },   -- between the hall and the rock
    { "spl_shelter", 812.8, 39.7, 1.9, 178, true },    -- the cleft in the south wall
    { "spl_cache", 839.6, 30.9, 1.4, -118, true },     -- behind the container
    { "spl_rod", 786.7, -13.2, 5.7, 84, true },        -- on the rock beside the gorge, over the race
    { "spl_lineman", 861.6, -24.4, 9.2, 200, true },   -- the next pole of the line, past the broken crest
    { "spl_trolley", 781.6, -32.8, 9.0, 14, true },    -- on the crest, in the way
    { "spl_chest", 815.2, -32.9, 9.0, 6, true },       -- beside the case
}

function P.build(put)
    local function ground(x, z, about) -- (from just over it: higher up the rim's colliders and roofs are in the way)
        local _, d = forge.physics.raycast(vec3(x, about + 1.4, z), vec3(0, -1, 0), 4.0, true)
        return d and about + 1.4 - d or about
    end
    for _, q in ipairs(P.LIST) do
        put(q[1], q[2], ground(q[2], q[3], q[4]) - (q[4] == 9.0 and 0.0 or 0.03), q[3], q[5], 1.0, q[6] and "mesh" or nil)
    end
    -- the old fence along the wood west of the shelf (the rim's colliders stand in it, spillway_rim.lua)
    for i = 0, 6 do
        local z = -30.2 + i * 2.98
        put(i % 3 == 1 and "spl_fence_b" or "spl_fence_a", 747.62 + 0.07 * (i % 2), ground(747.6, z, 12.9) - 0.05, z, -90 + (i % 2) * 1.5, 1.0)
    end
end
