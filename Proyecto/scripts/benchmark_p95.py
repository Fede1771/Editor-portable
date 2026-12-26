"""Benchmark offline de latencias p50/p95 para render, búsqueda y guardado."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pymupdf as fitz  # noqa: E402


def p95(samples: list[float]) -> float:
    ordered = sorted(samples)
    if not ordered:
        return 0.0
    return ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]


def median(samples: list[float]) -> float:
    ordered = sorted(samples)
    if not ordered:
        return 0.0
    return ordered[len(ordered) // 2]


def make_doc(pages: int) -> fitz.Document:
    doc = fitz.open()
    for i in range(pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"Página {i + 1}: Editor PDF Portable benchmark texto de prueba.")
    return doc


def main() -> int:
    results = {}
    for pages in (10, 100):
        doc = make_doc(pages)
        render_ms = []
        search_ms = []
        for _ in range(5):
            t0 = time.perf_counter()
            doc[0].get_pixmap(dpi=120)
            render_ms.append((time.perf_counter() - t0) * 1000.0)
            t1 = time.perf_counter()
            for p in doc:
                p.search_for("benchmark")
            search_ms.append((time.perf_counter() - t1) * 1000.0)
        save_ms = []
        for _ in range(3):
            t2 = time.perf_counter()
            doc.tobytes(garbage=3, deflate=True)
            save_ms.append((time.perf_counter() - t2) * 1000.0)
        doc.close()
        results[f"{pages}_pages"] = {
            "render_p50_ms": round(median(render_ms), 2),
            "render_p95_ms": round(p95(render_ms), 2),
            "search_p50_ms": round(median(search_ms), 2),
            "search_p95_ms": round(p95(search_ms), 2),
            "save_p50_ms": round(median(save_ms), 2),
            "save_p95_ms": round(p95(save_ms), 2),
        }
    print(json.dumps(results, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
