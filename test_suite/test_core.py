"""
Smoke tests for JSON AI Studio core logic (server.py).
Tests: format detection, stats computation, graph building, fence-stripping.

Run from the repo root:
    python test_suite/test_core.py
"""
import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import networkx as nx
from server import detect_and_parse, compute_stats, _strip_fences, _build_graph, MAX_GRAPH_NODES


def test_detect_json():
    data, fmt = detect_and_parse('{"a": 1, "b": [1, 2, 3]}')
    assert fmt == "JSON", f"Expected JSON, got {fmt}"
    assert data["a"] == 1
    print("✅ detect_and_parse JSON: PASS")


def test_detect_yaml():
    data, fmt = detect_and_parse("name: Alice\nage: 30\ncity: NYC")
    assert fmt == "YAML", f"Expected YAML, got {fmt}"
    assert data["name"] == "Alice"
    print("✅ detect_and_parse YAML: PASS")


def test_detect_csv():
    data, fmt = detect_and_parse("name,age\nAlice,30\nBob,25")
    assert fmt == "CSV", f"Expected CSV, got {fmt}"
    assert data[0]["name"] == "Alice"
    print("✅ detect_and_parse CSV: PASS")


def test_detect_empty():
    try:
        detect_and_parse("   ")
        assert False, "Should have raised ValueError"
    except ValueError:
        pass
    print("✅ detect_and_parse empty input raises ValueError: PASS")


def test_compute_stats():
    data = {"a": {"b": {"c": 1}}, "d": [1, 2, 3]}
    stats = compute_stats(data)
    assert stats["max_depth"] >= 3, f"Expected depth >= 3, got {stats['max_depth']}"
    assert stats["total_keys"] >= 2
    assert stats["total_values"] >= 4
    assert "int" in stats["types"]
    print(f"✅ compute_stats: PASS (depth={stats['max_depth']}, keys={stats['total_keys']}, values={stats['total_values']})")


def test_strip_fences():
    cases = [
        ("```json\n{\"a\": 1}\n```", '{"a": 1}'),
        ("```\n{\"a\": 1}\n```",     '{"a": 1}'),
        ('{"a": 1}',                 '{"a": 1}'),
    ]
    for raw, expected in cases:
        result = _strip_fences(raw)
        assert result == expected, f"strip_fences({raw!r}) = {result!r}, want {expected!r}"
    print("✅ _strip_fences: PASS")


def test_build_graph_basic():
    G = nx.DiGraph()
    _build_graph({"key": "value", "nested": {"a": 1}}, G, None, "root", [0])
    assert G.number_of_nodes() >= 3, f"Expected >= 3 nodes, got {G.number_of_nodes()}"
    print(f"✅ _build_graph basic: PASS ({G.number_of_nodes()} nodes, {G.number_of_edges()} edges)")


def test_build_graph_node_cap():
    # Build a wide dict that exceeds MAX_GRAPH_NODES
    big = {str(i): i for i in range(MAX_GRAPH_NODES + 50)}
    G = nx.DiGraph()
    counter = [0]
    _build_graph(big, G, None, "root", counter)
    assert G.number_of_nodes() <= MAX_GRAPH_NODES + 2, (
        f"Node cap not enforced: {G.number_of_nodes()} nodes"
    )
    # The truncation marker node should be present
    labels = [G.nodes[n].get("label", "") for n in G.nodes]
    assert any("truncated" in lbl for lbl in labels), "Expected a truncation marker node"
    print(f"✅ _build_graph node cap: PASS ({G.number_of_nodes()} nodes, cap={MAX_GRAPH_NODES})")


if __name__ == "__main__":
    print("=" * 55)
    print("JSON AI Studio — Core Logic Smoke Tests")
    print("=" * 55)
    test_detect_json()
    test_detect_yaml()
    test_detect_csv()
    test_detect_empty()
    test_compute_stats()
    test_strip_fences()
    test_build_graph_basic()
    test_build_graph_node_cap()
    print("=" * 55)
    print("All smoke tests completed.")
