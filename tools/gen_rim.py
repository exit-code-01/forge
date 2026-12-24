"""Where a rocky land stops one: upright colliders a hand's breadth before the rock, round every place one may stand.

The beds of the generated rock are ledges, and a jump of 1.5 m climbs from one to the next, so a cliff alone holds
nobody in. rim() walks over the land's volume (the F of gen_terrain.py / gen_dam_rock.py: < 0 in rock), up to a
height that is given place by place; along the edge of what it reached it lays boxes, close before the rock at body
height and nine metres up. Where the edge has no rock at body height nothing is put: such places are printed, and
the land has to be changed there. tools/dev/audit_ground.py checks the result in the running game.
"""
import numpy as np
from scipy import ndimage

BEFORE = 0.12  # metres before the rock
OVER = 9.0     # above the highest place near by
CHINK = 4.0    # metres
WIDE = 0.55    # nothing narrower than twice this is kept open


def rim(G, B, axes, vox, limit, wet, seeds, wanted, skip, path, var, by, what):
    """G: the rock (with fences). B: the same with what is built. limit, wet (x, z): one stands below / above."""
    from skimage import measure
    xs, ys, zs = axes
    air = B > 0
    head = air.copy()
    for d in range(1, int(1.7 / vox) + 1):
        head[:, :-d] &= air[:, d:]
        head[:, -d:] = False
    stand = np.zeros_like(air)
    stand[:, 1:] = head[:, 1:] & ~air[:, :-1]
    stand &= (ys[None, :, None] < limit[:, None, :]) & (ys[None, :, None] > wet[:, None, :])
    jump = int(round(1.55 / vox))
    level = [[np.flatnonzero(stand[i, :, j]) for j in range(len(zs))] for i in range(len(xs))]
    todo = []
    for x, z in seeds:
        i, j = np.searchsorted(xs, x), np.searchsorted(zs, z)
        todo.append((i, j, int(level[i][j][-1])))
    seen = set(todo)
    while todo:
        i, j, y = todo.pop()
        for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            p, q = i + a, j + b
            if 0 <= p < len(xs) and 0 <= q < len(zs):
                for h in level[p][q]:
                    if h - y <= jump and (p, q, int(h)) not in seen:
                        seen.add((p, q, int(h)))
                        todo.append((p, q, int(h)))
    S = np.array(list(seen))
    shape = (len(xs), len(zs))
    lo, hi = np.full(shape, 99.0), np.full(shape, -99.0)
    np.minimum.at(lo, (S[:, 0], S[:, 1]), ys[S[:, 2]] - vox / 2)
    np.maximum.at(hi, (S[:, 0], S[:, 1]), ys[S[:, 2]] - vox / 2)
    was = hi > -50
    away, near = ndimage.distance_transform_edt(~was, return_indices=True)
    foot = hi[near[0], near[1]]  # the height one stands at, carried on into the rock
    I, J = np.meshgrid(np.arange(len(xs)), np.arange(len(zs)), indexing="ij")
    D = np.full(shape, 9.0, np.float32)
    for up in np.arange(0.5, 2.21, 0.25):  # what is in the way of a body there
        D = np.minimum(D, ndimage.map_coordinates(G, [I, (foot + up - ys[0]) / vox, J], order=1, mode="nearest"))
    inside = np.where(away * vox < 1.1, np.minimum(D, 0.8), -0.8 * np.ones_like(D))
    fine = ndimage.zoom(inside, 4, order=1, grid_mode=False)
    sx, sz = (len(xs) - 1) / (fine.shape[0] - 1), (len(zs) - 1) / (fine.shape[1] - 1)
    r = WIDE / (vox * sx)
    core = ndimage.distance_transform_edt(fine > BEFORE) > r
    lab, _ = ndimage.label(ndimage.distance_transform_edt(~core) < r)
    free = np.isin(lab, [lab[int((x - xs[0]) / vox / sx), int((z - zs[0]) / vox / sz)] for x, z in wanted])
    line = ndimage.gaussian_filter(ndimage.binary_fill_holes(free).astype(np.float32), 1.6)
    low, high = ndimage.minimum_filter(np.where(was, lo, 99), size=int(9.0 / vox)), ndimage.maximum_filter(np.where(was, hi, -99), size=int(9.0 / vox))

    def pick(a, p):
        return float(a[min(int(round((p[0] - xs[0]) / vox)), shape[0] - 1), min(int(round((p[1] - zs[0]) / vox)), shape[1] - 1)])

    def rock(p, y):
        return ndimage.map_coordinates(G, [[(p[0] - xs[0]) / vox], [(y - ys[0]) / vox], [(p[1] - zs[0]) / vox]], order=1, mode="nearest")[0]

    def openness(p):
        k = ((p - [xs[0], zs[0]]) / vox / [sx, sz]).round().astype(int)
        return line[tuple(np.clip(k, 0, np.array(line.shape) - 1))]
    rows, gaps = [], []
    for c in measure.find_contours(line, 0.5):
        c = measure.approximate_polygon(c, 0.10 / (vox * sx))
        c = np.stack([xs[0] + c[:, 0] * sx * vox, zs[0] + c[:, 1] * sz * vox], 1)
        run = []  # along this edge: (a box, how long it is, is there rock at body height?)
        for a, b in zip(c, c[1:]):
            d = b - a
            length = float(np.hypot(*d))
            if length < 0.05:
                continue
            n = max(1, int(np.ceil(length / 3.0)))
            out = np.array([d[1], -d[0]]) / length  # away from where one stands
            for k in range(n):
                mid = a + d * (k + 0.5) / n
                if openness(mid + out * 0.4) > openness(mid - out * 0.4):
                    out = -out
                y = pick(foot, mid)
                if skip(mid[0], y, mid[1]):
                    continue
                solid = min(rock(mid + out * e, y + u) for e in (0.3, 0.7) for u in (0.6, 1.1, 1.7)) <= 0.05
                y0, y1 = pick(low, mid), pick(high, mid)
                y0, y1 = min(y0, y) - 1.6, max(y1, y) + OVER
                q = mid + out * 0.15
                box = (q[0], (y0 + y1) / 2, q[1], length / n / 2 + 0.05, (y1 - y0) / 2, 0.15, np.degrees(np.arctan2(-d[1], d[0])))
                run.append((box, length / n, solid, (round(float(mid[0]), 1), round(y, 1), round(float(mid[1]), 1))))
        i = 0
        while i < len(run):  # a chink between two rocks is closed as well, a wide place is not
            j = i
            while j < len(run) and run[j][2] == run[i][2]:
                j += 1
            part = run[i:j]
            if run[i][2] or 0 < i and j < len(run) and sum(p[1] for p in part) < CHINK:
                rows += [p[0] for p in part]
            else:
                gaps += [p[3] for p in part]
            i = j
    with open(path, "w", newline="\n") as o:
        o.write(f"-- Written by {by} (tools/gen_rim.py), do not edit: upright colliders a hand's breadth before the rock,\n"
                f"-- round every place one may stand. The rock's beds are ledges; without these a jump climbs out of the {what}.\n"
                f"-- {{ x, y, z, half x, half y, half z, yaw }}\n{var} = {{\n")
        for q in rows:
            o.write("    { %.2f, %.2f, %.2f, %.2f, %.2f, %.2f, %.1f },\n" % q)
        o.write("}\n")
    print(f"  rim: {len(rows)} boxes; places without rock at body height: {len(gaps)}", gaps[::max(1, len(gaps) // 12)])
