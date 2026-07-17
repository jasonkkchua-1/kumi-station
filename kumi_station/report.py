"""kumi_station.report — certificates and reports."""
from __future__ import annotations
import json
from typing import List
from .core import RunResult, LEVELS


def certificate(results: List[RunResult]) -> dict:
    """Campaign-level certificate: the best fully-achieved level plus the
    distribution — the number an integrator can gate deployment on."""
    order = {lvl: i for i, lvl in enumerate(LEVELS)}
    best = max((r.level for r in results), key=lambda l: order[l],
               default="L0_NO_CONVERGENCE")
    dist = {lvl: sum(1 for r in results if r.level == lvl) for lvl in LEVELS}
    return {
        "protocol": "kumi-station/1",
        "runs": len(results),
        "best_level": best,
        "distribution": dist,
        "round_trip_rate": (dist["L4_ROUND_TRIP"] / len(results))
        if results else 0.0,
        "inference_hits": sum(1 for r in results if r.inference_hit),
        "meaning": {
            "L0_NO_CONVERGENCE": "no shared code formed",
            "L1_COORDINATION": "shared vocabulary on rehearsed meanings only",
            "L2_STRUCTURE": "lexicon has parts, unverified in use",
            "L3_PRODUCTION": "speaker composes novel meanings; listener does not decode them",
            "L4_ROUND_TRIP": "verified zero-shot shared understanding",
        }[best],
    }


def markdown_report(results: List[RunResult], cert: dict,
                    audit_result: dict) -> str:
    md = ["# 組 Kumi Station — communication assessment report", ""]
    md.append(f"**Certificate: {cert['best_level']}** — {cert['meaning']}")
    md.append("")
    md.append(f"Runs: {cert['runs']} · round-trip rate: "
              f"{cert['round_trip_rate']:.0%} · inference-only hits: "
              f"{cert['inference_hits']}")
    md.append("")
    md.append("| run | fluent@ | lexicon | compositional | Best-MI | "
              "predicted | sent | hit | level |")
    md.append("|---|---|---|---|---|---|---|---|---|")
    for r in results:
        lex = " ".join(f"{s}:{w}" for s, w in sorted(r.lexicon.items()))
        md.append(f"| {r.run} | {r.fluent_at or '—'} | {lex} | "
                  f"{'yes' if r.compositional else 'no'} | {r.best_mi} | "
                  f"{r.predicted or '—'} | {r.zero_shot_word or '—'} | "
                  f"{'' if r.zero_shot_hit is None else ('✔' if r.zero_shot_hit else '✘')} | "
                  f"{r.level} |")
    md.append("")
    md.append(f"Built-in audit: **{audit_result['passed']}/"
              f"{audit_result['total']} checks pass**"
              + ("" if audit_result["clean"] else " — INVESTIGATE FAILURES"))
    md.append("")
    md.append("*Levels: L1 coordination · L2 structure · L3 production "
              "(speaker composes, pre-registered) · L4 round trip (listener "
              "decodes, zero-shot). Verdicts are behavioral; agent "
              "self-report carries no evidential weight. Every claim is "
              "recomputable from the hash-chained log alone.*")
    return "\n".join(md)


def json_report(results: List[RunResult], cert: dict,
                audit_result: dict) -> str:
    return json.dumps({
        "certificate": cert,
        "audit": {"passed": audit_result["passed"],
                  "total": audit_result["total"],
                  "clean": audit_result["clean"]},
        "runs": [r.__dict__ for r in results],
    }, indent=2, ensure_ascii=False, default=str)
