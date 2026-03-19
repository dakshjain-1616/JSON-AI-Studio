"""
End-to-end API tests for JSON AI Studio FastAPI backend.
Tests all 5 endpoints plus static file serving.
"""
import sys
import os
import json
import urllib.request
import urllib.error

BASE = "http://localhost:7860"

def post(path, body):
    """POST JSON to an endpoint and return (status_code, response_dict)."""
    data = json.dumps(body).encode()
    req = urllib.request.Request(
        f"{BASE}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())

def get(path, as_json=False):
    """GET a URL and return (status_code, content_bytes_or_dict)."""
    try:
        with urllib.request.urlopen(f"{BASE}{path}", timeout=10) as resp:
            raw = resp.read()
            if as_json:
                return resp.status, json.loads(raw)
            return resp.status, raw
    except urllib.error.HTTPError as e:
        raw = e.read()
        if as_json:
            return e.code, json.loads(raw)
        return e.code, raw

SAMPLE_JSON = json.dumps({"name": "Alice", "age": 30, "skills": ["Python", "JS"], "active": True})
MALFORMED   = '{name: "Alice", age: 30, hobbies: ["coding", "reading",]}'

results = []

def check(name, condition, detail=""):
    """Record a test result."""
    status = "✅ PASS" if condition else "❌ FAIL"
    msg = f"{status}  {name}"
    if detail:
        msg += f"\n         {detail}"
    print(msg)
    results.append((name, condition))

# ── Health ──────────────────────────────────────────────────────────────────
print("\n── Health ──")
code, body = get("/api/health", as_json=True)
check("GET /api/health returns 200",       code == 200)
check("Health body has status=ok",         body.get("status") == "ok")
check("Health body has model field",       "model" in body, body.get("model",""))

# ── Static files ─────────────────────────────────────────────────────────────
print("\n── Static Files ──")
code, content = get("/")
check("GET / returns 200",                 code == 200)
check("index.html served (contains html)", b"<html" in content.lower() or b"<!doctype" in content.lower())

code2, js = get("/app.js")
check("GET /app.js returns 200",           code2 == 200)
check("app.js has JS content",             b"function" in js or b"const" in js)

# ── Visualize ────────────────────────────────────────────────────────────────
print("\n── /api/visualize ──")
code, body = post("/api/visualize", {"data": SAMPLE_JSON})
check("POST /api/visualize returns 200",   code == 200, f"code={code}")
check("Response has html field",           "html" in body)
check("HTML contains vis.js content",      "vis" in body.get("html","").lower() or "<html" in body.get("html","").lower())
check("Response has format=JSON",          body.get("format") == "JSON")
check("Stats present with max_depth",      "stats" in body and "max_depth" in body.get("stats",{}))

# YAML input
yaml_input = "name: Bob\nage: 25\ncity: NYC"
code, body = post("/api/visualize", {"data": yaml_input})
check("Visualize accepts YAML input",      code == 200 and body.get("format") == "YAML")

# CSV input
csv_input = "name,age\nAlice,30\nBob,25"
code, body = post("/api/visualize", {"data": csv_input})
check("Visualize accepts CSV input",       code == 200 and body.get("format") == "CSV")

# ── Fix ──────────────────────────────────────────────────────────────────────
print("\n── /api/fix ──")
code, body = post("/api/fix", {"data": '{"name": "Alice", "age": 30}'})
check("Fix already-valid JSON returns 200",code == 200, f"code={code}")
check("Method is already_valid",           body.get("method") == "already_valid")
check("Fixed output is valid JSON",        bool(json.loads(body.get("fixed","null"))))

code, body = post("/api/fix", {"data": MALFORMED})
check("Fix malformed JSON returns 200",    code == 200, f"code={code}, status={body.get('status','')}")
check("Fixed output is valid JSON",        _valid := False if not body.get("fixed") else bool(json.loads(body["fixed"])))
check("Method is demjson3 or ai_fallback", body.get("method") in ("demjson3","ai_fallback"), body.get("method"))

# ── Schema ───────────────────────────────────────────────────────────────────
print("\n── /api/schema ──")
code, body = post("/api/schema", {"data": SAMPLE_JSON, "explain": False})
check("Schema generation returns 200",     code == 200, f"code={code}")
check("Schema has type=object",            body.get("schema",{}).get("type") == "object")
check("Schema has properties",             "properties" in body.get("schema",{}))
check("schema_str is valid JSON",          bool(json.loads(body.get("schema_str","null"))))

# ── Transform ────────────────────────────────────────────────────────────────
print("\n── /api/transform ──")
code, body = post("/api/transform", {
    "data": SAMPLE_JSON,
    "instruction": "Add a field 'status' with value 'active' to the object"
})
check("Transform returns 200",             code == 200, f"code={code}")
check("Response has transformed field",    "transformed" in body)
check("Response has diff_lines field",     "diff_lines" in body)
check("Transformed is valid JSON",         body.get("valid_json") == True, f"valid_json={body.get('valid_json')}")
try:
    t = json.loads(body.get("transformed","{}"))
    check("Transformed output parseable",  True)
except Exception:
    check("Transformed output parseable",  False)

# ── Chat ─────────────────────────────────────────────────────────────────────
print("\n── /api/chat ──")
code, body = post("/api/chat", {
    "data": SAMPLE_JSON,
    "question": "What is Alice's age?",
    "history": []
})
check("Chat returns 200",                  code == 200, f"code={code}")
check("Response has answer field",         "answer" in body)
check("Answer mentions 30",                "30" in body.get("answer",""), body.get("answer","")[:80])

# Chat with history
code, body = post("/api/chat", {
    "data": SAMPLE_JSON,
    "question": "What skills does she have?",
    "history": [
        {"role": "user",      "content": "What is Alice's age?"},
        {"role": "assistant", "content": "Alice is 30 years old."},
    ]
})
check("Chat with history returns 200",     code == 200, f"code={code}")
check("Chat history answer non-empty",     len(body.get("answer","")) > 10)

# ── Error handling ────────────────────────────────────────────────────────────
print("\n── Error Handling ──")
code, body = post("/api/visualize", {"data": ""})
check("Empty input returns 400",           code == 400)

code, body = post("/api/visualize", {"data": "not valid anything !!!"})
check("Unparseable input returns 422",     code == 422)

# ── Summary ───────────────────────────────────────────────────────────────────
print("\n" + "="*55)
passed = sum(1 for _, ok in results if ok)
total  = len(results)
print(f"Results: {passed}/{total} tests passed")
if passed == total:
    print("🎉 ALL TESTS PASSED")
else:
    failed = [name for name, ok in results if not ok]
    print(f"Failed: {failed}")
sys.exit(0 if passed == total else 1)
