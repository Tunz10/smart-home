from pathlib import Path

import httpx
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import ai
from laundry import Garment, make_plan

ROOT = Path(__file__).parent
MAX_UPLOAD = 15 * 1024 * 1024

app = FastAPI(title="Smart Home")


def client() -> httpx.Client:
    return httpx.Client(timeout=httpx.Timeout(300.0, connect=5.0), trust_env=False)


@app.exception_handler(ai.AIError)
def ai_error(_: Request, e: ai.AIError):
    return JSONResponse({"detail": str(e)}, status_code=502)


class PlanIn(BaseModel):
    items: list[Garment] = Field(max_length=100)


class Item(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    days: int = Field(default=0, ge=0, le=5000)


class RecipesIn(BaseModel):
    ingredients: list[Item] = Field(min_length=1, max_length=60)
    preferences: str = Field(default="", max_length=300)


class TipIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)


@app.post("/api/laundry/photo")
def photo(image: UploadFile = File()):
    raw = image.file.read(MAX_UPLOAD + 1)
    if len(raw) > MAX_UPLOAD:
        raise HTTPException(413, "The photo is larger than 15 MB.")
    return ai.read_photo(client(), raw)


@app.post("/api/laundry/plan")
def plan(body: PlanIn):
    return {"loads": make_plan(body.items)}


@app.post("/api/kitchen/recipes")
def recipes(body: RecipesIn):
    return ai.recipes(client(), [i.model_dump() for i in body.ingredients], body.preferences)


@app.post("/api/kitchen/tip")
def tip(body: TipIn):
    return ai.tip(client(), body.question)


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")


app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
