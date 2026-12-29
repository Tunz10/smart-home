# Smart Home

> **Status:** early version. Photo recognition has not been tested with the real model yet. Adding items by hand, the washing plan and the kitchen section work.

- **Laundry:** Upload a photo of your dirty clothes. The items are identified and sorted into loads, each with a program, temperature, spin speed and detergent. Correct any misidentified item and the plan is recalculated.
- **Kitchen:** List what's in your freezer and get three meal ideas. You can also ask short kitchen questions.

Everything is free: the AI runs on your own computer through [Ollama](https://ollama.com). There is no API key, and photos never leave the machine.

## Setup

Install Ollama, then download the two models once (about 11 GB together):

```bash
ollama pull qwen3-vl:8b-instruct
ollama pull qwen3:8b
```

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app:app --port 8787
```

Open http://localhost:8787. Adding items by hand and the washing plan work without Ollama.

To try other models, set `VISION_MODEL` or `TEXT_MODEL` before starting the app.

## Files

- `laundry.py`: washing rules (temperature, spin, sorting)
- `ai.py`: local AI calls
- `static/`: interface
- Tests: `.venv/bin/pip install -r requirements-dev.txt && .venv/bin/python -m pytest`
