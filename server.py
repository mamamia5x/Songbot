import json
from pathlib import Path
from typing import Dict, Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from peft import PeftModel
from pydantic import BaseModel
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

device = "cuda" if torch.cuda.is_available() else "cpu"
BASE_DIR = Path(__file__).resolve().parent
BASE_CHECKPOINT = "distilbert-base-uncased"

ADAPTER_DIR = BASE_DIR / "adapters"
FULL_GENRE_DIR = BASE_DIR / "saved_genre_model"
FULL_DECADE_DIR = BASE_DIR / "saved_decade_model"

BackendMode = Literal["auto", "lora", "full", "both"]


def load_lora_task(task_name: str):
    adapter_path = ADAPTER_DIR / task_name
    mapping_path = adapter_path / "label_mapping.json"
    if not adapter_path.exists() or not mapping_path.exists():
        return None

    with mapping_path.open(encoding="utf-8") as f:
        mapping = json.load(f)

    id2label = {int(k): v for k, v in mapping["id2label"].items()}
    label2id = {k: int(v) for k, v in mapping["label2id"].items()}

    base_model = AutoModelForSequenceClassification.from_pretrained(
        BASE_CHECKPOINT,
        num_labels=len(id2label),
        id2label=id2label,
        label2id=label2id,
    )
    model = PeftModel.from_pretrained(base_model, str(adapter_path))
    return model.to(device).eval()


HUB_FULL_REPOS = {
    "genre": "mamamia5x/songbot-genre",
    "decade": "mamamia5x/songbot-decade",
}

def load_full_task(task_name: str):
    full_path = FULL_GENRE_DIR if task_name == "genre" else FULL_DECADE_DIR
    source = str(full_path) if full_path.exists() else HUB_FULL_REPOS[task_name]

    try:
        return (
            AutoModelForSequenceClassification.from_pretrained(source)
            .to(device)
            .eval()
        )
    except Exception:
        return None

tokenizer = AutoTokenizer.from_pretrained(BASE_CHECKPOINT)

MODELS = {
    "lora": {
        "genre": load_lora_task("genre"),
        "decade": load_lora_task("decade"),
    },
    "full": {
        "genre": load_full_task("genre"),
        "decade": load_full_task("decade"),
    },
}


def has_complete_pair(mode: Literal["lora", "full"]) -> bool:
    return MODELS[mode]["genre"] is not None and MODELS[mode]["decade"] is not None


def resolve_modes_to_run(mode: BackendMode) -> list[Literal["lora", "full"]]:
    if mode == "lora":
        if not has_complete_pair("lora"):
            raise HTTPException(status_code=400, detail="LoRA adapters are not available.")
        return ["lora"]

    if mode == "full":
        if not has_complete_pair("full"):
            raise HTTPException(status_code=400, detail="Full saved models are not available.")
        return ["full"]

    if mode == "both":
        modes = [m for m in ("lora", "full") if has_complete_pair(m)]
        if len(modes) < 2:
            raise HTTPException(
                status_code=400,
                detail="Both LoRA and full saved model pairs must be available to run 'both'.",
            )
        return modes

    # mode == "auto"
    if has_complete_pair("lora"):
        return ["lora"]
    if has_complete_pair("full"):
        return ["full"]
    raise HTTPException(status_code=500, detail="No complete genre/decade model pair found.")


app = FastAPI(title="Songbot API", telemetry={"logs": False})
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class PredictRequest(BaseModel):
    lyrics: str
    backend: BackendMode = "both"


def top_scores(probs: torch.Tensor, id2label: Dict[int, str], limit: int = 5):
    ranked = sorted(
        ((id2label[i], float(probs[i])) for i in range(len(probs))),
        key=lambda item: item[1],
        reverse=True,
    )[:limit]
    return [{"label": label, "score": round(score, 4)} for label, score in ranked]


def run_single_backend(mode: Literal["lora", "full"], inputs: dict):
    genre_model = MODELS[mode]["genre"]
    decade_model = MODELS[mode]["decade"]

    with torch.no_grad():
        g_probs = torch.softmax(genre_model(**inputs).logits, dim=-1)[0].cpu()
        d_probs = torch.softmax(decade_model(**inputs).logits, dim=-1)[0].cpu()

    genre_scores = top_scores(g_probs, genre_model.config.id2label)
    decade_scores = top_scores(d_probs, decade_model.config.id2label)

    return {
        "top_genre": genre_scores[0],
        "top_decade": decade_scores[0],
        "genres": genre_scores,
        "decades": decade_scores,
    }


@app.get("/")
def serve_index():
    return FileResponse(BASE_DIR / "index.html")


@app.get("/app.js")
def serve_app_js():
    return FileResponse(BASE_DIR / "app.js", media_type="application/javascript")


app.mount("/static", StaticFiles(directory=BASE_DIR), name="static")


@app.get("/backends")
def list_backends():
    return {
        "lora_available": has_complete_pair("lora"),
        "full_available": has_complete_pair("full"),
    }


@app.post("/predict")
def predict(req: PredictRequest):
    text = req.lyrics.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Lyrics cannot be empty.")

    modes_to_run = resolve_modes_to_run(req.backend)

    inputs = tokenizer(
        text,
        truncation=True,
        max_length=512,
        return_tensors="pt",
    ).to(device)

    results = {mode: run_single_backend(mode, inputs) for mode in modes_to_run}
    primary = results[modes_to_run[0]]

    return {
        "device": device,
        "backend": req.backend,
        "active_backends": modes_to_run,
        "top_genre": primary["top_genre"],
        "top_decade": primary["top_decade"],
        "genres": primary["genres"],
        "decades": primary["decades"],
        "results": results,
    }