"""Local AI through Ollama: identifying laundry in a photo, recipes and kitchen tips.
Everything runs on this computer, so there is no key, no bill and no upload."""
import base64
import io
import os
from typing import Annotated

import httpx
from PIL import Image, ImageOps
from pydantic import AfterValidator, BaseModel, ValidationError

from laundry import Color, Fabric

URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
VISION_MODEL = os.environ.get("VISION_MODEL", "qwen3-vl:8b-instruct")
TEXT_MODEL = os.environ.get("TEXT_MODEL", "qwen3:8b")
MAX_EDGE = 1280  # larger photos only slow the local model down


# Small models sometimes write the word "null" instead of leaving a field empty.
Optional = Annotated[str | None, AfterValidator(lambda v: None if v is None or v.strip().lower().rstrip(".") in {"", "null", "none", "n/a"} else v)]


class AIError(Exception):
    """An error that is safe to show to the user."""


class SeenGarment(BaseModel):
    name: str
    color: Color
    fabric: Fabric
    may_bleed: bool
    certain: bool
    stain: Optional
    box: list[int]


class Photo(BaseModel):
    items: list[SeenGarment]
    warning: Optional


class Recipe(BaseModel):
    name: str
    minutes: int
    uses: list[str]
    pantry: list[str]
    missing: list[str]
    thawing: Optional
    steps: list[str]
    tip: str


class Recipes(BaseModel):
    recipes: list[Recipe]


class Tip(BaseModel):
    answer: str


LAUNDRY_SYSTEM = """You identify each piece of dirty laundry in a photo. Your output goes to a program that computes the washing plan. Write all text in English.

Give one entry per separate item. A pair of socks is one entry. Skip anything that is not laundry.
- name: short name including the color ("Navy jeans").
- color: white; light (pastels, beige, light gray); bright (vivid colors such as red, green, orange); dark (black, navy, dark gray, burgundy). If a white item has a vivid or dark pattern, do not call it white; choose by the pattern color.
- fabric: the most likely fabric by appearance. Use dry_clean for lined jackets, suits, leather, suede and fur.
- may_bleed: true only when dye loss is clearly likely (raw denim that looks new, deep red cotton, tie-dye).
- certain: false if the photo does not let you tell the fabric or color reliably. When torn between wool, silk and cotton, choose the more delicate one and set false.
- stain: if a stain is visible, one short sentence on what to do before washing. Otherwise null.
- box: the item's [x1, y1, x2, y2] bounds, relative to the image, on a scale from 0 to 1000.

warning: if items overlap, are blurry or run out of frame, say in one sentence what to photograph again. Null if there is no problem. If there is no laundry at all, leave items empty and say so in warning."""

KITCHEN_SYSTEM = """You help with cooking in a home kitchen. Write plain, natural English. Give quantities in grams, milliliters, cups and spoons, and temperatures in Celsius.
Be clear about food safety: thaw meat, poultry and fish in the fridge or in cold water, never on the counter. Meat thawed in cold water or a microwave must be cooked immediately, never stored; only meat thawed in the fridge can wait there 1 to 2 days. Do not refreeze raw meat that was thawed outside the fridge."""


def _ask(client: httpx.Client, model: str, system: str, prompt: str, schema, temperature: float, image: bytes | None = None):
    message = {"role": "user", "content": prompt}
    if image:
        message["images"] = [base64.standard_b64encode(image).decode()]
    try:
        r = client.post(f"{URL}/api/chat", json={
            "model": model, "stream": False, "think": False, "format": schema.model_json_schema(),
            "messages": [{"role": "system", "content": system}, message],
            "options": {"temperature": temperature, "num_ctx": 8192, "num_predict": 4000},
        })
    except httpx.TimeoutException as e:
        raise AIError("The local AI took too long to answer. Try again.") from e
    except httpx.TransportError as e:
        raise AIError("Ollama is not running. Open the Ollama app and try again.") from e
    if r.status_code == 404:
        raise AIError(f"The AI model is not installed yet. Run this in a terminal: ollama pull {model}")
    if r.status_code != 200:
        raise AIError(f"Ollama returned an error ({r.status_code}). Try again.")
    data = r.json()
    if data.get("done_reason") == "length":
        raise AIError("The AI's answer was cut short. Try again.")
    try:
        return schema.model_validate_json(data["message"]["content"])
    except (KeyError, ValidationError) as e:
        raise AIError("The AI could not produce a usable answer. Try again.") from e


def read_photo(client, raw: bytes) -> dict:
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")
    except (OSError, ValueError, Image.DecompressionBombError) as e:
        raise AIError("This file could not be opened as a photo. Upload a JPG or PNG.") from e
    im.thumbnail((MAX_EDGE, MAX_EDGE), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    out = _ask(client, VISION_MODEL, LAUNDRY_SYSTEM, "List every laundry item in this photo.", Photo, 0, buf.getvalue())

    parts = []
    for i, g in enumerate(out.items, 1):
        d = g.model_dump(exclude={"box"})
        d["id"] = i
        d["name"], d["stain"] = g.name[:80], g.stain[:200] if g.stain else None
        d["point"] = None
        if len(g.box) == 4:  # marker position, relative to the photo
            x, y = (g.box[0] + g.box[2]) / 2000, (g.box[1] + g.box[3]) / 2000
            if 0 <= x <= 1 and 0 <= y <= 1:
                d["point"] = [round(x, 4), round(y, 4)]
        parts.append(d)
    return {"items": parts, "warning": out.warning}


def recipes(client, items: list[dict], note: str) -> dict:
    lines = "\n".join(f"- {i['name']}" + (f" (frozen {i['days']} days ago)" if i["days"] else "") for i in items)
    out = _ask(client, TEXT_MODEL, KITCHEN_SYSTEM, f"""This is in my freezer:
{lines}

My preferences: {note or "none"}

Suggest 3 different meals I can make with these. Prioritize what has been frozen longest. uses: names of the freezer items this meal needs, copied from the list without the dates. pantry: water, salt, oil, onions, tomato paste and dried spices, which I already have. missing: only what I must buy, so nothing from my freezer or pantry. minutes is the total time excluding thawing. thawing is null if none is needed. tip is one trick that makes this dish better.""", Recipes, 0.6)
    have = [i["name"].lower() for i in items]
    result = []
    for r in out.recipes:
        # Small models sometimes list food you already have as something to buy.
        owned = have + [p.lower() for p in r.pantry]
        d = r.model_dump(exclude={"pantry"})
        d["missing"] = [m for m in r.missing if not any(o and o in m.lower() for o in owned)]
        result.append(d)
    return {"recipes": result}


def tip(client, question: str) -> dict:
    return _ask(client, TEXT_MODEL, KITCHEN_SYSTEM, f"My kitchen question: {question}\n\nAnswer directly in at most 4 sentences. Do not use formatting.", Tip, 0.3).model_dump()
