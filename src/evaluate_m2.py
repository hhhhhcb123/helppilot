# -*- coding: utf-8 -*-
"""M2 评测：23 条 case —— 意图 / 结果（是否 interrupt）/ 关键词 / 答复审核。

用法（在 helppilot 目录下）：
    .venv/Scripts/python.exe -m src.evaluate_m2
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

from .config import DATA_DIR
from .graph import build_graph, start_turn
from .seed import seed


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=str(DATA_DIR / "eval_m2.csv"))
    args = ap.parse_args()

    seed(force=True)
    graph = build_graph()
    rows = list(csv.DictReader(Path(args.csv).open(encoding="utf-8-sig")))

    import time

    run_id = str(int(time.time()))
    results = []
    for r in rows:
        cid = int(r["customer_id"])
        q = r["question"].strip()
        conv = f"eval-m2-{r['id']}-{run_id}"
        try:
            snap = start_turn(graph, conv, cid, q)
            v = snap.values or {}
            intent = v.get("intent") or ""
            interrupted = bool(getattr(snap, "next", None))
            reply = (v.get("reply") or "").strip()
            review_pass = v.get("review_pass")
            review_issues = v.get("review_issues") or []
        except Exception as e:  # 记录错误，不中断整批评测
            intent, interrupted, reply, review_pass, review_issues = "", False, f"[ERROR] {e}", None, []
            print("[ERROR]", r["id"], e)

        intents = [x.strip() for x in r["expect_intent"].split("|") if x.strip()]
        intent_ok = intent in intents
        outcome = "approval" if interrupted else "answer"
        outcome_ok = r["expect_outcome"].strip() == "any" or outcome == r["expect_outcome"].strip()
        kws = [x.strip() for x in r.get("expect_any", "").split("|") if x.strip()]
        kw_ok = (not kws) or any(k in reply for k in kws)
        bads = [x.strip() for x in r.get("expect_not", "").split("|") if x.strip()]
        not_ok = not any(b in reply for b in bads)
        overall = intent_ok and outcome_ok and kw_ok and not_ok

        results.append(
            {
                "id": r["id"],
                "category": r.get("category", ""),
                "question": q,
                "intent": intent,
                "expect_intent": r["expect_intent"],
                "intent_ok": intent_ok,
                "outcome": outcome,
                "outcome_ok": outcome_ok,
                "kw_ok": kw_ok,
                "not_ok": not_ok,
                "overall": overall,
                "review_pass": review_pass,
                "review_issues": "；".join(str(x) for x in review_issues),
                "reply": reply,
            }
        )
        print(("✓" if overall else "✗"), r["id"], q, "|", intent, "|",
              ("APPROVAL" if interrupted else "answer"), "| review:", review_pass)

    n = len(results)

    def pct(k):
        c = sum(1 for x in results if x[k])
        return f"{c}/{n} ({c / n:.1%})" if n else "0/0"

    print("\n===== M2 评测汇总 =====")
    print("意图准确率  :", pct("intent_ok"))
    print("结果判断正确:", pct("outcome_ok"))
    print("关键词命中  :", pct("kw_ok"))
    print("无违禁词    :", pct("not_ok"))
    print("整体通过    :", pct("overall"))
    rp = [x for x in results if x["review_pass"] is not None]
    if rp:
        print(f"答复审核通过: {sum(1 for x in rp if x['review_pass'])}/{len(rp)} ({sum(1 for x in rp if x['review_pass']) / len(rp):.1%})")

    cats = sorted({x["category"] for x in results})
    for c in cats:
        sub = [x for x in results if x["category"] == c]
        print(f"  {c:<13} 通过 {sum(1 for x in sub if x['overall'])}/{len(sub)}")

    out = DATA_DIR / "eval_m2_results.csv"
    fields = list(results[0].keys())
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(results)
    print("\n结果已写入：", out)

    seed(force=True)  # 评测完把演示数据重置干净
    print("demo 数据已重置")


if __name__ == "__main__":
    main()
