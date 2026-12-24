-- assets/scripts/drops.lua - where the two outdoor lands go down deep, and what one lands on there.
-- Included by scene.lua before surface.lua, so that every script can ask instead of guessing by height.
--
-- DROPS: { name, x0, x1, z0, z1, floor = where the bottom (or the water) is, kind }
--   "rock"   solid ground at `floor`: a body falls TO it (its triangles carry; tools/dev/test_ground.lua looks)
--   "water"  a level that takes one
--   "dark"   the bottom is not seen from above
DROPS = {
    -- the valley (srf_terr_ravine, tools/gen_terrain.py bed_floor): boulders and gravel round a shallow stream
    { name = "ravine", land = "valley", x0 = 361.0, x1 = 385.0, z0 = -58.0, z1 = 58.0, floor = -15.0, kind = "rock" },
    { name = "lift shaft", land = "valley", x0 = 398.9, x1 = 401.1, z0 = 34.4, z1 = 38.6, floor = -3.8, kind = "rock" },
    -- the dam (spillway.lua, WATERS)
    { name = "lake", land = "dam", x0 = 754.0, x1 = 868.0, z0 = -180.0, z1 = -37.4, floor = 8.6, kind = "water" },
    { name = "broken crest", land = "dam", x0 = 821.0, x1 = 831.6, z0 = -34.9, z1 = -28.9, floor = 4.3, kind = "water" },
    { name = "sluice chamber", land = "dam", x0 = 766.0, x1 = 782.0, z0 = -23.9, z1 = -9.0, floor = -4.0, kind = "rock" }, -- (under water until it is drained)
    { name = "gorge", land = "dam", x0 = 794.0, x1 = 806.0, z0 = -15.2, z1 = -6.0, floor = 0.0, kind = "water" },
    { name = "race", land = "dam", x0 = 787.0, x1 = 794.0, z0 = -16.6, z1 = -9.0, floor = 0.0, kind = "water" },
    { name = "turbine bay", land = "dam", x0 = 818.0, x1 = 834.0, z0 = -23.0, z1 = -11.0, floor = 0.0, kind = "water" },
}
function DROPS.at(p) -- the drop a place lies over or in, or nil
    for _, d in ipairs(DROPS) do
        if p.x >= d.x0 and p.x <= d.x1 and p.z >= d.z0 and p.z <= d.z1 then return d end
    end
end
