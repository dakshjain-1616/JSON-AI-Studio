"""
JSON AI Studio - FastAPI Backend Server

Exposes REST endpoints for:
  POST /api/visualize  - Pyvis/NetworkX graph rendering
  POST /api/chat       - AI JSON Chat (OpenRouter claude-sonnet-4)
  POST /api/transform  - AI JSON Transformer with diff
  POST /api/schema     - JSON Schema Generator (genson + AI)
  POST /api/fix        - JSON Formatter & Fixer (demjson3 + AI)

Serves the static/ directory at the root (/).
"""

import csv
import difflib
import io
import json
import logging
import os
import re
import sys
import tempfile

import networkx as nx
import yaml
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from genson import SchemaBuilder
from openai import OpenAI
from pyvis.network import Network
from pydantic import BaseModel

# ─────────────────────────────────────────────
# Logging
# ─────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.StreamHandler(sys.stdout)],
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# OpenRouter client
# ─────────────────────────────────────────────
OPENROUTER_CONFIG_PATH = os.path.expanduser("~/.config/openrouter/config")
OPENROUTER_API_KEY = ""

try:
    with open(OPENROUTER_CONFIG_PATH) as _f:
        _cfg = json.load(_f)
        OPENROUTER_API_KEY = _cfg.get("api_key", "")
except Exception:
    OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")

MODEL = "anthropic/claude-sonnet-4"

client = OpenAI(
    api_key=OPENROUTER_API_KEY,
    base_url="https://openrouter.ai/api/v1",
)


def call_ai(system_prompt: str, user_message: str, temperature: float = 0.3) -> str:
    """Call the OpenRouter AI model and return the response text."""
    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            temperature=temperature,
            max_tokens=4096,
        )
        return response.choices[0].message.content.strip()
    except Exception as exc:
        logger.error("AI call failed: %s", exc)
        raise HTTPException(status_code=502, detail=f"AI service error: {exc}")


# ─────────────────────────────────────────────
# Utility: format auto-detection & parsing
# ─────────────────────────────────────────────

def detect_and_parse(raw: str) -> tuple:
    """
    Auto-detect whether raw text is JSON, YAML, or CSV and parse it.

    Returns:
        (parsed_data, detected_format_str)

    Raises:
        ValueError: if none of the formats can parse the input.
    """
    raw = raw.strip()
    if not raw:
        raise ValueError("Input is empty.")

    # Try JSON first
    try:
        return json.loads(raw), "JSON"
    except json.JSONDecodeError:
        pass

    # Try YAML (only accept dict/list results to avoid false positives)
    try:
        parsed = yaml.safe_load(raw)
        if isinstance(parsed, (dict, list)):
            return parsed, "YAML"
    except yaml.YAMLError:
        pass

    # Try CSV
    try:
        reader = csv.DictReader(io.StringIO(raw))
        rows = list(reader)
        if rows:
            return rows, "CSV"
    except Exception:
        pass

    raise ValueError("Could not parse input as JSON, YAML, or CSV.")


def compute_stats(data) -> dict:
    """
    Recursively compute statistics about a parsed data structure.

    Returns a dict with keys: max_depth, total_keys, total_values, types.
    """
    stats = {"max_depth": 0, "total_keys": 0, "total_values": 0, "types": {}}

    def recurse(obj, depth):
        """Recursive helper to walk the data tree."""
        stats["max_depth"] = max(stats["max_depth"], depth)
        if isinstance(obj, dict):
            stats["total_keys"] += len(obj)
            for v in obj.values():
                recurse(v, depth + 1)
        elif isinstance(obj, list):
            for item in obj:
                recurse(item, depth + 1)
        else:
            stats["total_values"] += 1
            t = type(obj).__name__
            stats["types"][t] = stats["types"].get(t, 0) + 1

    recurse(data, 0)
    return stats


def _strip_fences(text: str) -> str:
    """Remove markdown code fences from AI-generated JSON output."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


# ─────────────────────────────────────────────
# Graph builder
# ─────────────────────────────────────────────

MAX_GRAPH_NODES = 500  # cap to keep the browser graph usable


def _build_graph(data, graph: nx.DiGraph, parent_id, label: str, counter: list):
    """
    Recursively walk parsed data and add nodes/edges to a NetworkX DiGraph.

    Args:
        data: The current data node (dict, list, or scalar).
        graph: The NetworkX DiGraph being built.
        parent_id: ID of the parent node (None for root).
        label: Display label for this node.
        counter: Single-element list used as a mutable integer counter.
    """
    # Cap node count to keep the graph responsive
    if counter[0] >= MAX_GRAPH_NODES:
        if counter[0] == MAX_GRAPH_NODES:
            trunc_id = f"n{counter[0]}"
            counter[0] += 1
            graph.add_node(trunc_id, label="… (truncated)",
                           title=f"Graph capped at {MAX_GRAPH_NODES} nodes. Use a smaller dataset for full graph.",
                           color="#E74C3C", shape="diamond", size=20)
            if parent_id is not None:
                graph.add_edge(parent_id, trunc_id)
        return

    node_id = f"n{counter[0]}"
    counter[0] += 1

    if isinstance(data, dict):
        graph.add_node(node_id, label=label,
                       title=f"{label} (object · {len(data)} keys)",
                       color="#4A90D9", shape="ellipse", size=30)
        if parent_id is not None:
            graph.add_edge(parent_id, node_id)
        for k, v in data.items():
            _build_graph(v, graph, node_id, str(k), counter)

    elif isinstance(data, list):
        graph.add_node(node_id, label=label,
                       title=f"{label} (array · {len(data)} items)",
                       color="#E67E22", shape="ellipse", size=26)
        if parent_id is not None:
            graph.add_edge(parent_id, node_id)
        for i, item in enumerate(data):
            _build_graph(item, graph, node_id, f"[{i}]", counter)

    else:
        display = str(data)
        if len(display) > 24:
            display = display[:21] + "…"
        node_label = f"{label}: {display}"
        title = f"{label} = {data!r}  ({type(data).__name__})"
        if isinstance(data, bool):
            color = "#9B59B6"
        elif isinstance(data, (int, float)):
            color = "#2ECC71"
        elif data is None:
            color = "#95A5A6"
        else:
            color = "#E2E8F0"
        graph.add_node(node_id, label=node_label, title=title,
                       color=color, shape="box", size=18,
                       font={"color": "#1a1a2e", "size": 12})
        if parent_id is not None:
            graph.add_edge(parent_id, node_id)


# ─────────────────────────────────────────────
# FastAPI app
# ─────────────────────────────────────────────

app = FastAPI(title="JSON AI Studio", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─────────────────────────────────────────────
# Request / Response models
# ─────────────────────────────────────────────

class VisualizeRequest(BaseModel):
    """Request body for /api/visualize."""
    data: str


class ChatMessage(BaseModel):
    """A single chat message."""
    role: str
    content: str


class ChatRequest(BaseModel):
    """Request body for /api/chat."""
    data: str
    question: str
    history: list[ChatMessage] = []


class TransformRequest(BaseModel):
    """Request body for /api/transform."""
    data: str
    instruction: str


class SchemaRequest(BaseModel):
    """Request body for /api/schema."""
    data: str
    explain: bool = True


class FixRequest(BaseModel):
    """Request body for /api/fix."""
    data: str


# ─────────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────────

@app.post("/api/visualize")
async def api_visualize(req: VisualizeRequest):
    """
    Parse input (JSON/YAML/CSV) and return an interactive Pyvis graph as HTML
    plus data statistics.
    """
    if not req.data.strip():
        raise HTTPException(status_code=400, detail="Input data is empty.")

    try:
        data, fmt = detect_and_parse(req.data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    stats = compute_stats(data)

    G = nx.DiGraph()
    counter = [0]
    _build_graph(data, G, None, "root", counter)

    net = Network(height="740px", width="100%", directed=True,
                  bgcolor="#0f172a", font_color="#e2e8f0")
    net.from_nx(G)
    net.set_options(json.dumps({
        "physics": {
            "enabled": False
        },
        "layout": {
            "hierarchical": {
                "enabled": True,
                "direction": "UD",
                "sortMethod": "directed",
                "levelSeparation": 130,
                "nodeSpacing": 140,
                "treeSpacing": 180,
                "blockShifting": True,
                "edgeMinimization": True,
                "parentCentralization": True
            }
        },
        "edges": {
            "arrows": {"to": {"enabled": True, "scaleFactor": 0.5}},
            "color": {"color": "#475569", "highlight": "#818cf8", "hover": "#818cf8"},
            "smooth": {"type": "cubicBezier", "forceDirection": "vertical", "roundness": 0.3},
            "width": 1.5
        },
        "nodes": {
            "font": {"size": 12, "color": "#e2e8f0"},
            "borderWidth": 1,
            "borderWidthSelected": 2,
            "shadow": {"enabled": True, "color": "rgba(0,0,0,0.5)", "size": 8, "x": 2, "y": 3}
        },
        "interaction": {
            "hover": True,
            "tooltipDelay": 80,
            "navigationButtons": True,
            "keyboard": True,
            "zoomView": True,
            "dragView": True
        }
    }))

    with tempfile.NamedTemporaryFile(suffix=".html", delete=False, mode="w") as tmp:
        tmp_path = tmp.name
    try:
        net.save_graph(tmp_path)
        with open(tmp_path, "r") as f:
            html_content = f.read()
    finally:
        os.unlink(tmp_path)

    # 1. Fix html/body so the network div fills the iframe properly.
    html_content = html_content.replace(
        "</head>",
        "<style>"
        "html,body{height:100%;margin:0;padding:0;overflow:hidden;background:#0f172a;}"
        "#mynetwork{border:none!important;}"
        "</style></head>",
        1,
    )

    # 2. After the network is drawn, enforce a minimum zoom scale so the
    #    graph is never squashed smaller than 0.65× by vis.js auto-fit.
    zoom_fix = (
        "<script>"
        "(function(){"
        "  var _check = setInterval(function(){"
        "    if(typeof network!=='undefined'){"
        "      clearInterval(_check);"
        "      network.once('afterDrawing',function(){"
        "        var s=network.getScale();"
        "        if(s<0.65){"
        "          network.moveTo({scale:0.75,animation:{duration:300,easingFunction:'easeInOutQuad'}});"
        "        }"
        "      });"
        "    }"
        "  },50);"
        "})();"
        "</script>"
    )
    html_content = html_content.replace("</body>", zoom_fix + "</body>", 1)

    truncated = counter[0] > MAX_GRAPH_NODES
    node_count = G.number_of_nodes()

    return {
        "html": html_content,
        "format": fmt,
        "stats": stats,
        "truncated": truncated,
        "node_count": min(node_count, MAX_GRAPH_NODES),
    }


@app.post("/api/chat")
async def api_chat(req: ChatRequest):
    """
    Answer a natural-language question about the provided data using AI.
    Maintains conversation history.
    """
    if not req.data.strip():
        raise HTTPException(status_code=400, detail="Input data is empty.")
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Question is empty.")

    try:
        data, fmt = detect_and_parse(req.data)
        data_str = json.dumps(data, indent=2)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    system_prompt = (
        f"You are an expert data analyst. The user has provided the following {fmt} data:\n\n"
        f"```json\n{data_str[:8000]}\n```\n\n"
        "Answer questions about this data clearly and concisely. "
        "When referencing values, be specific. Format numbers and lists nicely. "
        "Use markdown formatting in your responses."
    )

    # Build messages including history
    messages = [{"role": "system", "content": system_prompt}]
    for msg in req.history:
        messages.append({"role": msg.role, "content": msg.content})
    messages.append({"role": "user", "content": req.question})

    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            temperature=0.2,
            max_tokens=4096,
        )
        answer = response.choices[0].message.content.strip()
    except Exception as exc:
        logger.error("AI call failed: %s", exc)
        raise HTTPException(status_code=502, detail=f"AI service error: {exc}")

    return {
        "answer": answer,
        "format": fmt,
    }


@app.post("/api/transform")
async def api_transform(req: TransformRequest):
    """
    Transform JSON data based on a natural language instruction.
    Returns transformed JSON and a unified diff.
    """
    if not req.data.strip():
        raise HTTPException(status_code=400, detail="Input data is empty.")
    if not req.instruction.strip():
        raise HTTPException(status_code=400, detail="Instruction is empty.")

    try:
        data, fmt = detect_and_parse(req.data)
        original_str = json.dumps(data, indent=2)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    system_prompt = (
        "You are a JSON transformation expert. "
        "You MUST respond with ONLY valid JSON — no explanation, no markdown code fences, no extra text. "
        "Just the raw transformed JSON object or array."
    )
    user_message = (
        f"Transform this {fmt} data according to the instruction below.\n\n"
        f"Data:\n{original_str[:8000]}\n\n"
        f"Instruction: {req.instruction}\n\n"
        "Respond with ONLY the transformed JSON."
    )

    raw_result = call_ai(system_prompt, user_message, temperature=0.1)
    raw_result = _strip_fences(raw_result)

    try:
        transformed_data = json.loads(raw_result)
        transformed_str = json.dumps(transformed_data, indent=2)
        valid_json = True
    except json.JSONDecodeError:
        transformed_str = raw_result
        valid_json = False

    # Build diff lines
    diff_lines = list(difflib.unified_diff(
        original_str.splitlines(keepends=True),
        transformed_str.splitlines(keepends=True),
        fromfile="original",
        tofile="transformed",
        lineterm="",
    ))

    return {
        "original": original_str,
        "transformed": transformed_str,
        "diff_lines": diff_lines,
        "valid_json": valid_json,
        "format": fmt,
    }


@app.post("/api/schema")
async def api_schema(req: SchemaRequest):
    """
    Generate a JSON Schema from input data using genson.
    Optionally request an AI explanation of the schema.
    """
    if not req.data.strip():
        raise HTTPException(status_code=400, detail="Input data is empty.")

    try:
        data, fmt = detect_and_parse(req.data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    builder = SchemaBuilder()
    if isinstance(data, list):
        for item in data:
            builder.add_object(item)
    else:
        builder.add_object(data)

    schema = builder.to_schema()
    schema_str = json.dumps(schema, indent=2)

    explanation = None
    if req.explain:
        system_prompt = (
            "You are a JSON Schema expert. Explain the following JSON Schema in plain English. "
            "Describe what data structure it validates, what fields are present, their types, "
            "and any constraints. Be concise but thorough. Use bullet points and markdown."
        )
        explanation = call_ai(
            system_prompt,
            f"Explain this JSON Schema:\n\n{schema_str}",
            temperature=0.2,
        )

    return {
        "schema": schema,
        "schema_str": schema_str,
        "explanation": explanation,
        "format": fmt,
    }


@app.post("/api/fix")
async def api_fix(req: FixRequest):
    """
    Attempt to fix malformed JSON using demjson3, then AI fallback.

    Strategy:
      1. Try standard json.loads (already valid?)
      2. Try demjson3.decode (lenient parser)
      3. AI fallback (claude-sonnet-4 repairs syntax)
    """
    if not req.data.strip():
        raise HTTPException(status_code=400, detail="Input data is empty.")

    # Step 1: Standard parse
    try:
        parsed = json.loads(req.data)
        return {
            "fixed": json.dumps(parsed, indent=2),
            "method": "already_valid",
            "status": "Input was already valid JSON — formatted successfully.",
        }
    except json.JSONDecodeError as exc:
        original_error = str(exc)

    # Step 2: demjson3
    try:
        import demjson3
        parsed = demjson3.decode(req.data)
        fixed = json.dumps(parsed, indent=2)
        json.loads(fixed)  # Validate the result
        return {
            "fixed": fixed,
            "method": "demjson3",
            "status": f"Fixed using demjson3 (original error: {original_error})",
        }
    except Exception as demjson_err:
        logger.warning("demjson3 failed: %s", demjson_err)

    # Step 3: AI fallback
    system_prompt = (
        "You are a JSON repair expert. Fix ALL syntax errors in the provided malformed JSON "
        "(missing quotes around keys/values, trailing commas, single quotes, unquoted keys, etc.). "
        "Respond with ONLY the corrected valid JSON. No explanation, no markdown fences, no extra text."
    )
    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Fix this malformed JSON:\n\n{req.data}"},
            ],
            temperature=0.0,
            max_tokens=4096,
        )
        ai_result = response.choices[0].message.content.strip()
    except Exception as exc:
        logger.error("AI call failed: %s", exc)
        raise HTTPException(status_code=502, detail=f"AI service error: {exc}")

    ai_result = _strip_fences(ai_result)

    try:
        parsed = json.loads(ai_result)
        return {
            "fixed": json.dumps(parsed, indent=2),
            "method": "ai_fallback",
            "status": f"Fixed using AI fallback (original error: {original_error})",
        }
    except json.JSONDecodeError as final_err:
        raise HTTPException(
            status_code=422,
            detail=f"Could not fix JSON. Original error: {original_error}. AI output also invalid: {final_err}",
        )


@app.get("/api/health")
async def health():
    """Health check endpoint."""
    return {"status": "ok", "model": MODEL}


# ─────────────────────────────────────────────
# Static file serving (must be last)
# ─────────────────────────────────────────────
static_dir = os.path.join(os.path.dirname(__file__), "static")
os.makedirs(static_dir, exist_ok=True)

# Mount lib/ (pyvis local assets) before the catch-all static mount
lib_dir = os.path.join(os.path.dirname(__file__), "lib")
if os.path.isdir(lib_dir):
    app.mount("/lib", StaticFiles(directory=lib_dir), name="lib")

app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host="0.0.0.0", port=7860, reload=False)
