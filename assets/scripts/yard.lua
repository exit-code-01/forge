-- yard.lua - a plain place to try fighting (ADR-046). Not part of the story: opened from the title menu, or by tests.
YARD = {}
local Y = YARD
local O = vec3(-600, 0, 0)
Y.at = O
local none = vec3(0, 0, 0)
local function at(x, y, z) return vec3(O.x + x, O.y + y, O.z + z) end

local function box(n, x, y, z, w, h, d, tex, o)
    forge.scene.spawn("Yard " .. n, at(x, y, z), vec3(w, h, d), vec3(w / 2, h / 2, d / 2), tex or "concrete", false, "", o or {})
end
function Y.build()
    if Y.built then return end
    Y.built = true
    box("Floor", 0, -0.5, 0, 64, 1, 64, "floor")
    for i, w in ipairs({ { 0, -32, 64, 1 }, { 0, 32, 64, 1 }, { -32, 0, 1, 64 }, { 32, 0, 1, 64 } }) do box("Wall " .. i, w[1], 1.5, w[2], w[3], 3, w[4]) end
    box("Low A", -8, 0.55, -6, 5, 1.1, 0.6, "metal") box("Low B", 9, 0.55, -9, 0.6, 1.1, 5, "metal")
    box("Post", 5, 1.6, 6, 0.8, 3.2, 0.8, "metal")
    box("Step", -14, 0.15, 10, 6, 0.3, 6, "concrete") box("Step 2", -14, 0.45, 10, 4, 0.3, 4, "concrete")
    for i = 0, 7 do box("Slope " .. i, 16 + i * 0.9, 0.10 + 0.11 * i, 12, 0.92, 0.22 + 0.22 * i, 9, "concrete") end
    box("Deck", 27, 0.95, 12, 8, 1.9, 9, "concrete")
    for i, c in ipairs({ { 3, -3 }, { 4.2, -3.4 }, { -4, 2 }, { 12, 3 }, { -10, -12 }, { 0, 12 } }) do
        forge.scene.spawn("Yard Crate " .. i, at(c[1], 0.35, c[2]), vec3(0.5, 0.5, 0.5), vec3(0.25, 0.25, 0.25), "crate", true, "crate", {})
    end
    if forge.nav then
        forge.nav.build({ x0 = O.x - 32, z0 = O.z - 32, x1 = O.x + 32, z1 = O.z + 32, top = 8, bottom = -2, cell = 0.5 })
        forge.nav.finish()
    end
end

local n = 0
function Y.call(kind, x, z, o)
    n = n + 1
    return FOES.spawn(kind, "y" .. n, at(x, 0, z), o or { roam = 4 })
end
local WAVES = {
    ["1"] = { "One lopper", { "lopper", 0, -10 } },
    ["2"] = { "Three loppers", { "lopper", -5, -11 }, { "lopper", 0, -13 }, { "lopper", 6, -10 } },
    ["3"] = { "A sower", { "sower", 2, -16 } },
    ["4"] = { "A feller", { "feller", 0, -15 } },
    ["5"] = { "All of them", { "feller", 0, -17 }, { "sower", -10, -18 }, { "lopper", 7, -13 }, { "lopper", -6, -12 } },
}
function Y.open() -- from the title
    Y.build()
    forge.player.teleport(at(0, 1.0, 6))
    forge.player.set_yaw(0, -4)
    forge.view.set("third")
end

LAND.define({ id = "yard",
    inside = function(pp) return pp.x < O.x + 60 and pp.x > O.x - 60 and math.abs(pp.z - O.z) < 60 end,
    enter = function()
        forge.render.set_light(vec3(4.6, 4.1, 3.4), vec3(0.45, 0.75, 0.35))
        forge.render.set_sky({ zenith = vec3(0.16, 0.24, 0.42), horizon = vec3(0.62, 0.66, 0.72), ground = vec3(0.12, 0.12, 0.12), sun_size = 1.2, sun_intensity = 3.0, sun_halo = 0.2 })
        forge.render.set_ambient(vec3(0.42, 0.48, 0.58), vec3(0.20, 0.18, 0.16))
        forge.render.set_fog(vec3(0.55, 0.60, 0.66), 0.004)
        forge.render.set_view_distance(220)
        if forge.nav then forge.nav.ready = true end
        COMBAT.enter() COMBAT.reset()
        COMBAT.onDeath = function() FOES.clear() forge.player.teleport(at(0, 1.0, 6)) forge.body.stop(0.0) forge.hud.toast("Again", 1.5) end
        forge.hud.set_hint("1 lopper   2 three   3 sower   4 feller   5 all   0 none      LMB strike, hold = pulse   RMB guard / catch   C step aside   T lock   V view")
        PACK.mem().have.scrap = math.max(PACK.mem().have.scrap, 3)
    end,
    leave = function() FOES.clear() COMBAT.leave() COMBAT.onDeath = nil if forge.nav then forge.nav.ready = false end forge.hud.set_hint("") end,
    update = function(dt, pp)
        for key, w in pairs(WAVES) do
            if forge.input.pressed(key) then
                FOES.clear()
                forge.hud.toast(w[1], 2.0)
                for i = 2, #w do Y.call(w[i][1], w[i][2], w[i][3]) end
            end
        end
        if forge.input.pressed("0") then FOES.clear() end
    end })

-- The title's "Test Places": what one may open there, and how.
function PLACES()
    local l = { { id = "yard", name = "Fighting ground" } }
    if WOOD then l[#l + 1] = { id = "wood", name = "The Hollow Wood" } end
    return l
end
function PLACE_OPEN(id)
    if TITLE and TITLE.stop then TITLE.stop() end
    resetGame()
    VAULT.testing = true -- nothing that happens here is saved by itself (scene.lua)
    if id == "yard" then YARD.open() elseif id == "wood" and WOOD then WOOD.open("cabin") end
end
