-- assets/scripts/spillway_camp.lua - who worked at the dam, and how they left (tools/blender/build_dam_story.py).
-- They cut the relay's trunk cable to lock KEEPER in, painted over every amber lamp, wedged the gates
-- open, watched for 47 days, and left with the stove still full of ash. Looks only, no text; everything
-- knee-high stops the player. Included by spillway_dress.lua, which calls SPILLWAY_CAMP.build(put).

local C = {}
SPILLWAY_CAMP = C

local function solid(name, x, y, z, hx, hy, hz, yaw)
    forge.scene.spawn("Dress Col spl " .. name, vec3(x, y, z), vec3(0.001, 0.001, 0.001), vec3(hx, hy, hz), "metal", false, nil, { yaw = yaw or 0 })
end
-- a card that lies on something: at, facing yaw, size
local function card(name, model, x, y, z, yaw, w, h)
    forge.scene.spawn(name, vec3(x, y, z), vec3(w, h, 1), vec3(0, 0, 0), "", false, model, { yaw = yaw, shadow = false, draw_distance = 45 })
end

local SIGNALS = { { 792.6, 6.4, 12 }, { 809.6, 24.4, -24 }, { 830.4, 3.6, -14 } }

function C.build(put)
    -- the watch post, off the way from the rails to the hall, open toward whoever arrives
    put("spl_camp", 818.2, 1.0, 17.2, -37, 1, "mesh")
    put("spl_camp_small", 818.2, 1.0, 17.2, -37, 1)
    put("srf_barrel", 821.9, 1.0, 19.4, 40, 1.0, { 0.32, 0.47, 0.32, 0.47 })
    -- the boat they meant to leave in
    put("spl_boat", 787.4, 1.0, 14.4, 24, 1, "mesh")
    -- the cable that led KEEPER here, cut on a block; its box stands open
    put("spl_trunk", 800, 0, 0, 0, 1, "mesh")
    solid("trunk box", 784.65, 1.8, 26.87, 0.62, 0.8, 0.35)
    -- lamps from post to post
    put("spl_lines", 800, 0, 0, 0, 1)
    solid("line mast", 800.5, 2.2, 21.8, 0.30, 1.2, 0.30)
    solid("line pole 1", 815.3, 2.2, 18.3, 0.07, 1.2, 0.07)
    solid("line pole 2", 819.3, 2.2, 15.5, 0.07, 1.2, 0.07)
    -- warning posts: the lamps it could look through are painted over
    for i, s in ipairs(SIGNALS) do
        put("spl_signal", s[1], 1.0, s[2], s[3], 1)
        solid("signal " .. i, s[1], 2.2, s[2], 0.55, 1.3, 0.12, s[3])
        local a = math.rad(s[3])
        card("Dress Smear " .. i, "spl_smear", s[1] + math.sin(a) * 0.155, 2.80, s[2] + math.cos(a) * 0.155, s[3], 1.12, 1.45)
    end
    -- the last watch, in the hut on the crest: a spyglass, a bed, a lantern that still burns, the days counted
    put("spl_hut_kit", 800, 0, 0, 0, 1)
    solid("hut table", 807.22, 9.33, -38.12, 0.27, 0.27, 0.33)
    solid("hut bed", 804.55, 9.25, -37.65, 0.37, 0.18, 0.95)
    solid("hut stove", 807.2, 9.35, -36.24, 0.19, 0.3, 0.19)
    card("Dress Tally", "spl_tally", 804.155, 10.55, -37.3, 90, 1.5, 1.0)
end

function C.lights()
    forge.render.light("spl_line", vec3(800.5, 4.5, 21.8), vec3(8.0, 4.8, 2.1), 11.0)
    forge.render.light("spl_camp", vec3(816.4, 3.3, 19.0), vec3(6.0, 3.6, 1.5), 8.0)
    forge.render.light("spl_hut", vec3(807.0, 9.95, -37.9), vec3(4.4, 2.5, 0.9), 5.0)
end
