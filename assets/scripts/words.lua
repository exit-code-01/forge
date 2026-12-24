-- words.lua - what is said when a body is lost, and how it is chosen (ADR-049).
--
-- WORDS.pick(list, facts) knows nothing about dying: every row names what has to be true for it (its other
-- fields), the row that fits most closely wins, and one that was used lately stands back. So a new land, a new
-- way to die or a new checkpoint needs no new code: without rows of its own it gets the general ones.
--   facts: place (vault, valley, dam, wood, ...), area (the checkpoint's), how (hit, void, lava, short, water,
--          scorch, broken, stuck), again (how often here, this way), all (how often at all), free (KEEPER is out),
--          fate (left, gone, bank, keep: what became of one's things), lost (one had some), from (tube before)
-- In a row: a plain value must be equal, a number must be reached (again = 3: the third time or later).
WORDS = {}
local W = WORDS
local WEIGHT = { area = 8, how = 4, place = 4, again = 5, fate = 3, lost = 1, free = 1, all = 6 }
local used, order = {}, 0 -- id -> { times, when }

function W.fits(row, f)
    local score = 0
    for k, want in pairs(row) do
        if type(k) == "string" and k ~= "once" then
            local is = f[k]
            if type(want) == "number" then
                if type(is) ~= "number" or is < want then return nil end
            elseif want ~= is then return nil end
            score = score + (WEIGHT[k] or 2)
        end
    end
    return score
end
function W.pick(list, f)
    local best, bestScore = nil, -1e9
    for i, row in ipairs(list) do
        local s = W.fits(row, f)
        local u = used[row[1]]
        if s and not (row.once and u) then
            if u then s = s - 7 * u.times - (order - u.when < 4 and 12 or 0) end
            s = s - i * 0.001 -- (alike: in the order they stand)
            if s > bestScore then best, bestScore = row[1], s end
        end
    end
    if best then
        order = order + 1
        local u = used[best] or { times = 0 }
        used[best] = { times = u.times + 1, when = order }
    end
    return best
end
function W.reset() used, order = {}, 0 end

W.DEATH = {
    { "fall.1", all = 1, place = "vault", free = false, once = true }, -- the very first one
    -- the vault: she is kind, and a little too sure
    { "x.room12", area = "r12", free = false }, { "x.room13", area = "r13", free = false },
    { "x.hit.1", how = "hit", place = "vault", free = false }, { "x.hit.2", how = "hit", place = "vault", free = false },
    { "x.void.1", how = "void", place = "vault", free = false }, { "x.void.2", how = "void", place = "vault", free = false },
    { "x.lava.1", how = "lava", free = false }, { "x.lava.2", how = "lava", free = false },
    { "x.short.1", how = "short", place = "vault", free = false },
    { "x.again.1", again = 3, free = false }, { "x.again.2", again = 2, how = "void", free = false },
    { "fall.2", free = false }, { "fall.3", place = "vault", free = false }, { "x.any.1", free = false }, { "x.any.2", free = false },
    -- the valley, before the tower: she is in a hurry
    { "v.short.1", how = "scorch", free = false }, { "v.short.2", how = "scorch", free = false },
    { "v.void.1", place = "valley", how = "void", free = false }, { "v.ravine", place = "valley", area = "ravine", free = false },
    { "v.hit.1", place = "valley", how = "hit", free = false }, { "v.void.2", place = "valley", free = false }, { "v.any.1", place = "valley", free = false },
    -- it is out: the deep voice, and SPARK carries us
    { "s.crest", place = "dam", area = "crest", free = true }, { "s.sluice", place = "dam", area = "w", how = "water", free = true },
    { "s.gorge", place = "dam", area = "c", how = "water", free = true }, { "s.hall", place = "dam", area = "e", how = "water", free = true },
    { "s.water.1", place = "dam", how = "water", free = true }, { "s.water.2", how = "water", free = true }, { "s.water.3", place = "dam", how = "water", free = true },
    { "s.void.1", how = "void", free = true }, { "s.hit.1", how = "hit", free = true }, { "s.hit.2", how = "hit", free = true },
    { "s.again.1", again = 3, free = true }, { "s.again.2", place = "dam", how = "hit", again = 3, free = true },
    { "s.left", fate = "left", lost = true, free = true }, { "s.gone", fate = "gone", lost = true, free = true },
    { "s.any.1", free = true }, { "s.any.2", free = true }, { "s.any.3", free = true },
    -- the wood
    { "h.broken.1", place = "wood", how = "broken" }, { "h.broken.2", place = "wood", how = "broken" }, { "h.broken.3", place = "wood", how = "broken" },
    { "h.hit.1", place = "wood", how = "hit" }, { "h.any.1", place = "wood" },
}
