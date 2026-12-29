import io
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

import ai
import app as web
from laundry import Garment, make_plan


def g(id, color, fabric, **k):
    return Garment(id=id, name=f"item {id}", color=color, fabric=fabric, **k)


def test_colours_never_mix_and_nothing_is_lost():
    gs = [g(i, r, k) for i, (r, k) in enumerate(
        (r, k) for r in ["white", "light", "bright", "dark"]
        for k in ["cotton", "synthetic", "denim", "sportswear", "towels_bedding", "wool", "silk", "delicate", "dry_clean"])]
    loads = make_plan(gs)
    by = {x.id: x for x in gs}
    assert sorted(i for l in loads for i in l.items) == [x.id for x in gs]
    for l in loads:
        if l.temp is not None:
            assert len({by[i].color for i in l.items}) == 1


def test_most_delicate_item_sets_the_limits():
    [l] = make_plan([g(1, "white", "cotton"), g(2, "white", "synthetic")])
    assert (l.temp, l.spin, l.program) == (30, 800, "Synthetics")


def test_wool_is_separate_and_gentle():
    wool = [l for l in make_plan([g(1, "dark", "wool"), g(2, "dark", "cotton")]) if 1 in l.items][0]
    assert wool.items == [1] and wool.gentle and wool.temp == 30


def test_bleeding_items_are_alone():
    loads = make_plan([g(1, "dark", "denim", may_bleed=True), g(2, "dark", "cotton"), g(3, "dark", "denim", may_bleed=True)])
    assert sorted(l.items for l in loads) == [[1], [2], [3]]


def test_white_towels_hot_dark_towels_not():
    assert make_plan([g(1, "white", "towels_bedding")])[0].temp == 60
    assert make_plan([g(1, "dark", "towels_bedding")])[0].temp == 30


def fake(monkeypatch, payload=None, status=200, done="stop", seen=None, error=None):
    def handle(req):
        if error:
            raise error
        if seen is not None:
            seen.append(json.loads(req.content))
        return httpx.Response(status, json={"message": {"content": json.dumps(payload)}, "done_reason": done})
    monkeypatch.setattr(web, "client", lambda: httpx.Client(transport=httpx.MockTransport(handle)))
    return TestClient(web.app)


def jpg(w=4000, h=3000):
    b = io.BytesIO()
    Image.new("RGB", (w, h), "white").save(b, "JPEG")
    return b.getvalue()


def test_photo_marker_position(monkeypatch):
    seen = []
    c = fake(monkeypatch, {"items": [{"name": "T-shirt", "color": "white", "fabric": "cotton", "may_bleed": False,
             "certain": True, "stain": None, "box": [200, 400, 400, 800]}], "warning": None}, seen=seen)
    r = c.post("/api/laundry/photo", files={"image": ("a.jpg", jpg(), "image/jpeg")})
    assert r.status_code == 200, r.text
    assert r.json()["items"][0]["point"] == [0.3, 0.6]
    assert seen[0]["model"] == ai.VISION_MODEL and len(seen[0]["messages"][1]["images"]) == 1


def test_not_a_photo(monkeypatch):
    r = fake(monkeypatch).post("/api/laundry/photo", files={"image": ("a.jpg", b"hello", "image/jpeg")})
    assert r.status_code == 502 and "could not be opened" in r.json()["detail"]


@pytest.mark.parametrize("kw,text", [
    ({"status": 404}, "ollama pull"), ({"status": 500}, "500"), ({"error": httpx.ConnectError("x")}, "not running"),
    ({"error": httpx.ReadTimeout("x")}, "too long"), ({"payload": {"answer": "a"}, "done": "length"}, "cut short"),
    ({"payload": {}}, "usable")])
def test_ai_failures_are_readable(monkeypatch, kw, text):
    r = fake(monkeypatch, **kw).post("/api/kitchen/tip", json={"question": "How do I keep rice fluffy?"})
    assert r.status_code == 502 and text in r.json()["detail"]


def test_recipes(monkeypatch):
    seen = []
    c = fake(monkeypatch, {"recipes": []}, seen=seen)
    assert c.post("/api/kitchen/recipes", json={"ingredients": [{"name": "ground beef", "days": 40}]}).status_code == 200
    assert "ground beef (frozen 40 days ago" in seen[0]["messages"][1]["content"]


def test_owned_food_is_not_on_the_shopping_list(monkeypatch):
    recipe = {"name": "Stew", "minutes": 30, "uses": ["frozen peas"], "pantry": ["salt"], "thawing": None, "steps": [], "tip": "",
              "missing": ["1 cup frozen peas", "salt to taste", "2 carrots"]}
    c = fake(monkeypatch, {"recipes": [recipe]})
    r = c.post("/api/kitchen/recipes", json={"ingredients": [{"name": "Frozen peas"}]})
    assert r.json()["recipes"][0]["missing"] == ["2 carrots"]


def test_written_null_means_empty(monkeypatch):
    item = {"name": "Sock", "color": "white", "fabric": "cotton", "may_bleed": False, "certain": True, "stain": "null", "box": []}
    c = fake(monkeypatch, {"items": [item], "warning": "None"})
    r = c.post("/api/laundry/photo", files={"image": ("a.jpg", jpg(), "image/jpeg")}).json()
    assert r["warning"] is None and r["items"][0]["stain"] is None
