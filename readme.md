
# Songbot — Multi-Task Lyric Genre & Decade Classifier

Songbot classifies song lyrics by **musical genre** and **release decade** using `distilbert-base-uncased` sequence classifiers.  It was first created using **full fine-tuned checkpoints** (loaded from Hugging Face Hub), before the **LoRA adapters** (peft) were made. Includes a FastAPI and JavaScript web UI.

 
<!--It supports both **LoRA adapters** (`peft`) and **full fine-tuned checkpoints** (loaded locally or automatically from Hugging Face Hub), includes CLI and Slurm training/evaluation pipelines, and provides a FastAPI + JavaScript web UI for single-backend or side-by-side inference comparison.-->

## Project Structure
FIX
```
Songbot/
├── bot.py              # Fine-tunes DistilBERT with LoRA adapters for genre and/or decade
├── train.sbatch        # Slurm batch job script for GPU cluster training
├── evaluate.py         # Evaluates LoRA adapters on the held-out 10% test split
├── predict.py          # Interactive CLI inference script for stdin lyric input
├── server.py           # FastAPI backend serving JSON predictions and static UI assets
├── index.html          # Web frontend for lyric input and top-5 probability bars
├── app.js              # Frontend fetch logic and LoRA vs. Full model comparison view
├── requirements.txt    # Python runtime dependencies
├── adapters/           # Saved LoRA adapter weights and label_mapping.json files
│   ├── genre/
│   └── decade/
└── saved_*_model/      # Optional local full fine-tuned models (or fetched from HF Hub)

```

## Setup & Installation

1.  **Clone the repository:**
    
    ```bash
    git clone https://github.com/mamamia5x/Songbot.git
    cd Songbot
    ```
    
2.  **Create a Python environment and install dependencies:**
   
    ```bash
    python -m venv .venv
    # Windows:
    .venv\Scripts\activate
    # Linux / macOS:
    source .venv/bin/activate
    
    pip install -r requirements.txt
    
    ```
    
    _(If using an NVIDIA GPU, install the PyTorch CUDA build matching your driver before or alongside `requirements.txt`.)_
    
3.  **Model Weights (Local or Hugging Face Hub):**
    
    -   **LoRA adapters:** Stored under `adapters/genre` and `adapters/decade` (or generated via `bot.py`).
        
    -   **Full fine-tuned models:** Downloaded and cached automatically from Hugging Face Hub (`songbot-genre` and `songbot-decade`) on first run.
        

## Running the Web UI

Start the FastAPI server from the project root:

```batch
uvicorn server:app --host 127.0.0.1 --port 8000
```

Open **`http://127.0.0.1:8000`** in your browser.

### Web UI Features

-   **Backend Modes:** Switch between **Both (LoRA + Full)** for side-by-side comparison, **Auto (LoRA preferred)**, **LoRA Adapters**, or **Full Saved Models**.
    
-   **Top-5 Confidence Breakdown:** Displays ranked probabilities for both genre and decade (analyzing up to 512 tokens per song).
    
-   **Sample Presets:** One-click sample lyrics for quick testing.
    

_(If running `uvicorn` on a remote Linux cluster node, forward port `8000` over SSH: `ssh -L 8000:127.0.0.1:8000 <user>@<host>`.)_

## Command-Line Inference & Evaluation

### CLI Prediction (`predict.py`)

```batch
python predict.py
```

Paste lyrics into the terminal and press `Ctrl+D` (Linux/macOS) or `Ctrl+Z` then `Enter` (Windows) to output predicted labels and confidence scores.

### Held-Out Test Evaluation (`evaluate.py`)

Evaluates the LoRA adapters against the 10% test split (`random_state=42`) of `lyrics_cleaned_v4.jsonl`, reporting accuracy, weighted F1-score, per-class precision/recall/F1, and qualitative success/failure samples:

```batch
python evaluate.py
```

## Training LoRA Adapters

### Local Training (`bot.py`)

Train both tasks or target a single task with custom LoRA hyperparameters:

```batch
# Train both genre and decade adapters
python bot.py --task both

# Train only decade with custom rank, scaling, and epochs
python bot.py --task decade --lora-r 16 --lora-alpha 32 --epochs 4

```

### Slurm Cluster Training (`train.sbatch`)

Submit training jobs to a Slurm GPU partition:

```batch
# Train both tasks with default LoRA hyperparameters
sbatch train.sbatch

# Train a single task or override flags
sbatch train.sbatch genre
sbatch train.sbatch decade --lora-r 16 --lora-alpha 32 --epochs 4

```

Training outputs checkpoints to `results_lora_<task>/` and saves final adapter weights, tokenizers, and `label_mapping.json` files to `adapters/<task>/`.

## API Reference (`server.py`)

-   **`GET /`** — Serves `index.html`.
    
-   **`GET /backends`** — Returns JSON availability flags (`lora_available`, `full_available`).
    
-   **`POST /predict`** — Runs lyric classification.
    

**Example Request:**

```
curl -X POST http://127.0.0.1:8000/predict \
  -H "Content-Type: application/json" \
  -d '{"lyrics": "Driving down the dusty highway with my old guitar", "backend": "both"}'

```