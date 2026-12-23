"""The sower's ammunition: a wooden planting stake with a steel shoe and a tail ring."""
from foe_kit import *  # noqa: F401,F403

NAME = "foe_stake"
TRIS = 400


def stake(b, mid, axis, length=0.60, r=0.025, sides=6):
    """One stake, its tip toward `axis`."""
    mid, d = Vector(mid), Vector(axis).normalized()
    tail, tip = mid - d * length / 2, mid + d * length / 2
    neck = tip - d * 0.11
    b.cyl(tail + d * 0.012, neck, r * 0.96, WOOD, r2=r * 0.88, n=sides)
    b.cyl(neck - d * 0.012, neck + d * 0.022, r, IRON, n=sides)
    b.cyl(neck + d * 0.018, tip, r * 0.9, STEEL, r2=0.002, n=sides)
    b.cyl(tail, tail + d * 0.030, r, IRON, n=sides)
    b.cyl(tail + d * 0.052, tail + d * 0.064, r, ORANGE, n=sides)  # a survey mark


def build():
    b = Build(NAME, seed=5)
    stake(b, (0, 0, 0), (0, -1, 0), sides=8)
    b.on("root")
    return b, None, None
