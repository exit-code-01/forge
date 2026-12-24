-- trade.lua - Wren's bench by his tent (ADR-049): the first place where what lies about is worth something.
-- He shows a plan of his own, trades, and makes gear; the page is the same as at the end of the line (book.lua).
TRADE = {}
local T = TRADE
T.AT = vec3(391.3, 0.0, 12.0)
local function talked() return Missions ~= nil and Missions.status("signal") >= 1 end
function T.build()
    if T.built or not SURFACE or not forge.scene.has_model("wood_bench") then return end
    T.built = true
    local _, d = forge.physics.raycast(T.AT + vec3(0, 1.5, 0), vec3(0, -1, 0), 4.0)
    if d then T.AT = T.AT + vec3(0, 1.5 - d, 0) end
    forge.scene.spawn("Valley Bench", T.AT, vec3(1, 1, 1), vec3(0, 0, 0), "", false, "wood_bench", { yaw = 90, collider = "mesh", draw_distance = 90 })
    Interact.add({ id = "valley_bench", pos = T.AT + vec3(0, 0.9, 0), radius = 2.4, body = "Valley Bench", prompt = "E  Wren's bench",
        enabled = function() return talked() end, use = T.open })
end
function T.open()
    local m = PACK.mem()
    if not m.plans.plate then
        m.plans.plate = true
        forge.hud.toast("A plan: FALL PLATE", 4.0)
        VOICE.say("w.b1", { p = 2 })
        VAULT.autosave()
    end
    BOOK.opened("bench")
    forge.hud.open_book("trade")
end
