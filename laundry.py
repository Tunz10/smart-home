"""Washing rules. The AI only identifies the items; this module decides what is
washed together and on which program, so the result is always consistent."""
from typing import Literal

from pydantic import BaseModel, Field

Color = Literal["white", "light", "bright", "dark"]
Fabric = Literal["cotton", "synthetic", "denim", "sportswear", "towels_bedding", "wool", "silk", "delicate", "dry_clean"]


class Garment(BaseModel):
    id: int
    name: str = Field(max_length=80)
    color: Color
    fabric: Fabric
    may_bleed: bool = False
    certain: bool = True
    stain: str | None = Field(default=None, max_length=200)


class Load(BaseModel):
    title: str
    program: str
    temp: int | None  # None: not machine washable
    spin: int | None
    gentle: bool
    detergent: str
    items: list[int]
    notes: list[str]


# fabric: (highest temperature in °C, highest spin in rpm)
LIMIT = {
    "cotton": (40, 1000), "synthetic": (30, 800), "denim": (30, 800), "sportswear": (30, 800),
    "towels_bedding": (60, 1200), "wool": (30, 600), "silk": (30, 400), "delicate": (30, 600),
}
DELICATE = {"wool", "silk", "delicate"}
COLOR_ORDER = ["white", "light", "bright", "dark"]
COLOR_NAME = {"white": "Whites", "light": "Light colors", "bright": "Bright colors", "dark": "Darks"}


def _max_temp(g: Garment) -> int:
    t = LIMIT[g.fabric][0]
    if g.color != "white":
        t = min(t, 40)
    if g.color == "dark" or g.may_bleed:
        t = min(t, 30)
    return t


def _key(g: Garment) -> tuple:
    if g.fabric == "dry_clean":
        return (9, 0, 0)
    c = COLOR_ORDER.index(g.color)
    if g.fabric in DELICATE:
        # Delicates are split by color too, and any that may bleed go alone.
        return (4, c, g.id if g.may_bleed else 0)
    if g.may_bleed:
        return (3, c, g.id)
    return (2 if g.fabric == "towels_bedding" else 1, c, 0)


def _program(kinds: set[str]) -> str:
    if kinds & {"wool", "silk"}:
        return "Wool / hand wash"
    if "delicate" in kinds:
        return "Delicates"
    if kinds <= {"cotton", "towels_bedding"}:
        return "Cotton"
    if kinds == {"denim"}:
        return "Jeans (or synthetics)"
    if kinds == {"sportswear"}:
        return "Sportswear (or synthetics)"
    return "Synthetics" if kinds & {"synthetic", "sportswear"} else "Mixed"


def make_plan(garments: list[Garment]) -> list[Load]:
    groups: dict[tuple, list[Garment]] = {}
    for g in garments:
        groups.setdefault(_key(g), []).append(g)

    loads = []
    for key in sorted(groups):
        gs = groups[key]
        ids = [g.id for g in gs]
        if key[0] == 9:
            loads.append(Load(title="Keep out of the machine", program="Dry clean", temp=None, spin=None,
                              gentle=True, detergent="None", items=ids,
                              notes=["Take these to a dry cleaner."]))
            continue

        kinds = {g.fabric for g in gs}
        color = gs[0].color
        delicate = bool(kinds & DELICATE)
        alone = any(g.may_bleed for g in gs)
        title = COLOR_NAME[color]
        if key[0] == 2:
            title = f"Towels and bedding: {title.lower()}"
        elif delicate:
            title = f"Delicates: {title.lower()}"
        if alone:
            title = f"On its own: {gs[0].name}"

        if kinds & {"wool", "silk"}:
            detergent = "Liquid detergent for wool and silk"
        elif color == "white" and not delicate:
            detergent = "Powder detergent for whites"
        elif color == "dark":
            detergent = "Liquid detergent for darks"
        else:
            detergent = "Liquid detergent for colors"

        notes = []
        if alone:
            notes.append("The dye may run. Keep it separate for the first few washes.")
        if "denim" in kinds:
            notes.append("Turn jeans inside out and close the zips.")
        elif color == "dark":
            notes.append("Wash inside out to slow down fading.")
        if delicate:
            notes.append("Use a laundry bag and fill the drum no more than halfway. Do not tumble dry.")
        if kinds & {"sportswear", "towels_bedding"}:
            notes.append("Skip fabric softener: it makes sportswear and towels less absorbent.")
        for g in gs:
            if g.stain:
                notes.append(f"{g.name}: {g.stain}")

        loads.append(Load(
            title=title, program=_program(kinds),
            temp=min(_max_temp(g) for g in gs), spin=min(LIMIT[g.fabric][1] for g in gs),
            gentle=delicate, detergent=detergent, items=ids, notes=notes))
    return loads
