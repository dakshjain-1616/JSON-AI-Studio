# JSON AI Studio

> Autonomously built by [NEO](https://heyneo.so) — an autonomous AI Agent.

A local web application for working with JSON, YAML, and CSV data using AI.
Built with **FastAPI** + **Tailwind CSS**, powered by **Claude** via OpenRouter.

---

## Features

| Tab | What it does |
|---|---|
| **Visualizer** | Renders data as an interactive node-graph (NetworkX + Pyvis) |
| **AI Chat** | Multi-turn Q&A about your data in plain English |
| **Transformer** | Restructures data from a natural-language instruction, shows a unified diff |
| **Schema Gen** | Generates a JSON Schema (via genson) with optional AI explanation |
| **Fixer** | Repairs malformed JSON — demjson3 first, Claude as fallback |

All five features accept **JSON, YAML, and CSV** input (auto-detected).

---

## Requirements

- Python 3.10+
- An [OpenRouter](https://openrouter.ai) API key with access to `anthropic/claude-sonnet-4`

---

## Setup

```bash
# 1. Clone
git clone https://github.com/your-username/jsonAI.git
cd jsonAI

# 2. Create and activate a virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure your API key (choose one method)

# Option A — config file (recommended)
mkdir -p ~/.config/openrouter
echo '{"api_key": "sk-or-..."}' > ~/.config/openrouter/config

# Option B — environment variable
export OPENROUTER_API_KEY="sk-or-..."
```

## Running

```bash
python server.py
```

Open **http://localhost:7860** in your browser.

---

## Project Structure

```
jsonAI/
├── server.py           # FastAPI backend — all API endpoints and AI logic
├── static/
│   ├── index.html      # Single-page UI (Tailwind CSS)
│   └── app.js          # Frontend state, API calls, rendering
├── test_suite/
│   ├── test_core.py    # Unit/smoke tests for core utility functions
│   └── test_api.py     # Integration tests (requires a running server)
└── requirements.txt
```

---

## Examples

### Visualizer — explore a nested structure
Paste this into the Visualizer tab and click **Visualize**:
```json
{
  "company": "Acme Corp",
  "founded": 1999,
  "departments": [
    { "name": "Engineering", "headcount": 42, "remote": true },
    { "name": "Marketing",   "headcount": 18, "remote": false }
  ],
  "ceo": { "name": "Jane Doe", "since": 2015 }
}
```
You'll get an interactive node-graph you can drag, zoom, and hover over.

---

### AI Chat — query your data in plain English
Paste any JSON/YAML/CSV into the **Data Context** panel, then ask:
```
Which department has the most headcount?
Summarise all remote-friendly teams.
What year was the company founded?
```

---

### Transformer — restructure with one instruction
**Input:**
```json
[
  { "first_name": "Alice", "last_name": "Smith", "age": 30 },
  { "first_name": "Bob",   "last_name": "Jones", "age": 25 }
]
```
**Instruction:** `Merge first_name and last_name into a single "full_name" field`

**Output:**
```json
[
  { "full_name": "Alice Smith", "age": 30 },
  { "full_name": "Bob Jones",   "age": 25 }
]
```
A colour-coded diff is shown below the result.

---

### Schema Generator — infer a JSON Schema
Paste a sample payload and click **Generate**. Given:
```json
{ "id": 1, "email": "alice@example.com", "active": true, "score": 9.5 }
```
The tool produces a draft JSON Schema and an AI explanation of every field and its type.

---

### Fixer — repair broken JSON
Paste malformed JSON and click **Fix JSON**:
```
{name: 'Alice', age: 30, hobbies: ['coding', 'reading',]}
```
The fixer tries `demjson3` first (lenient parser) and falls back to Claude if needed, always returning valid, pretty-printed JSON.

---

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/visualize` | Parse data → Pyvis HTML graph + stats |
| `POST` | `/api/chat` | AI Q&A with conversation history |
| `POST` | `/api/transform` | AI-driven restructure + unified diff |
| `POST` | `/api/schema` | JSON Schema generation + AI explanation |
| `POST` | `/api/fix` | Malformed JSON repair |
| `GET` | `/api/health` | Health check |

All `POST` endpoints accept `Content-Type: application/json`.

---

## Running Tests

**Core logic tests** (no server needed):

```bash
python test_suite/test_core.py
```

**Integration tests** (start the server first):

```bash
python server.py &
python test_suite/test_api.py
```

---

## Configuration

| Variable | Default | Description |
|---|---|---|
| `OPENROUTER_API_KEY` | — | API key (env var or `~/.config/openrouter/config`) |
| `MODEL` | `anthropic/claude-sonnet-4` | OpenRouter model ID (edit `server.py`) |
| Port | `7860` | Change via `uvicorn.run(…, port=…)` in `server.py` |

---

## License

MIT

---

## Built With NEO

This project was autonomously built by [NEO](https://heyneo.so) — an autonomous AI Agent.
