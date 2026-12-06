"""Run deterministic policy fixtures. This does not evaluate native audio or field resilience."""

from __future__ import annotations

import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agents.contracts import TaskEntities
from agents.firestore_schema import Collections, InMemoryFirestoreStore
from agents.planner import apply_correction, build_plan
from agents.policy import evaluate_policy
from voice.live_tools import check_supplier_confidence

TEST_SET_PATH = ROOT / "eval" / "test_set.jsonl"
REPORT_PATH = ROOT / "eval" / "report.md"


def run_eval() -> dict:
    store = InMemoryFirestoreStore()
    # Seed one recent task for duplicate detection
    store.set_doc(
        Collections.TASKS,
        "seed-dup-task",
        {
            "task_id": "seed-dup-task",
            "tenant_id": "demo-warehouse",
            "entities": {
                "supplier": "Sharma Traders",
                "po_ref": "PO-2026-001",
                "cartons_received": 28,
                "cartons_damaged": 1,
            },
            "created_at": datetime.now(timezone.utc).isoformat(),
        },
    )

    rows = [json.loads(line) for line in TEST_SET_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    passed = 0
    latencies_ms: list[int] = []
    by_lang: dict[str, list[bool]] = {}
    noisy_results: list[bool] = []
    clean_results: list[bool] = []
    corrections_ok = 0

    for row in rows:
        t0 = time.perf_counter()
        tid = row["id"]
        conf_res = check_supplier_confidence(
            tenant_id="demo-warehouse",
            task_id=tid,
            supplier_query=row["supplier"],
            confidence=row["confidence"],
        )
        if conf_res["needs_clarification"]:
            actual = "clarify"
        else:
            ent = TaskEntities(
                supplier=conf_res["matched"]["name"],
                supplier_id=conf_res["matched"]["id"],
                cartons_received=row["received"],
                cartons_damaged=row["damaged"],
                po_ref=row["po_ref"],
                language=row["language"],
                confidence=row["confidence"],
            )
            plan = build_plan(task_id=tid, entities=ent, unit_price=4200.0)
            if row["category"] == "correction":
                plan, ent = apply_correction(
                    tenant_id="demo-warehouse",
                    plan=plan,
                    entities=ent,
                    field="cartons_received",
                    new_value=row["corrected_received"],
                    heard_as=f"ruko, {row['corrected_received']}",
                    unit_price=4200.0,
                    store=store,
                )
                if plan.version == 2 and ent.cartons_received == row["corrected_received"]:
                    corrections_ok += 1
            decision = evaluate_policy(tenant_id="demo-warehouse", task_id=tid, entities=ent, store=store)
            actual = decision.verdict

        ok = actual == row["expected_verdict"]
        if ok:
            passed += 1
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        latencies_ms.append(elapsed_ms)
        by_lang.setdefault(row["language"], []).append(ok)
        if row["noise_snr_db"] is not None:
            noisy_results.append(ok)
        else:
            clean_results.append(ok)

    p50 = int(statistics.median(latencies_ms))
    p95 = int(sorted(latencies_ms)[min(len(latencies_ms) - 1, int(0.95 * (len(latencies_ms) - 1)))])

    report_lines = [
        "# Bolo deterministic policy evaluation",
        "",
        "These are structured policy fixtures. No audio, acoustic noise, transcription, accents or native Live calls are exercised. Language and SNR fields are scenario labels only. Timings measure local policy code, not voice response. Do not cite this report as acoustic accuracy or sub-second voice evidence.",
        "",
        f"- **Tasks evaluated**: {len(rows)}",
        f"- **Overall success rate**: {passed}/{len(rows)} ({(passed / len(rows)) * 100:.1f}%)",
        f"- **Fixtures labelled clean**: {sum(clean_results)}/{len(clean_results)}",
        f"- **Fixtures labelled noisy (no audio tested)**: {sum(noisy_results)}/{len(noisy_results)}",
        f"- **Corrections handled**: {corrections_ok}/5",
        f"- **Local policy execution time (p50 / p95)**: {p50} ms / {p95} ms",
        "",
        "## Policy fixtures grouped by scenario language",
        "",
        "| Language | Passed | Total |",
        "| --- | ---: | ---: |",
    ]
    for lang, res_list in sorted(by_lang.items()):
        report_lines.append(f"| {lang} | {sum(res_list)} | {len(res_list)} |")

    REPORT_PATH.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    return {"total": len(rows), "passed": passed, "p50_ms": p50, "p95_ms": p95}


if __name__ == "__main__":
    summary = run_eval()
    print(json.dumps(summary, indent=2))
