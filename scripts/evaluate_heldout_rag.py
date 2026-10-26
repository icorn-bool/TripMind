"""Evaluate frozen paraphrases, ambiguity and missing facts without changing labels."""
import asyncio
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from workspace_config import load

root, _ = load()
from travel_agent.tools.rag_tool import get_rag_instance
from travel_agent.tripmind.providers import Providers


async def main():
    path = root / "evals/rag-heldout-cases.json"
    cases = json.loads(path.read_text(encoding="utf-8"))
    store = get_rag_instance().vector_store
    provider = Providers()
    rows = []
    for case in cases:
        top = store.similarity_search(case["query"], k=5) if case["answerable"] else []
        sources = [Path(doc.metadata.get("source", "")).name for doc in top]
        evidence = await provider.knowledge(case["city"], query=case["query"], max_age_days=case.get("max_age_days"))
        returned = [ref.fields["title"] for ref in evidence]
        rows.append({**case, "retrieved_at_5": sources, "policy_evidence_titles": returned,
                     "document_hit_at_5": case.get("expected_document") in sources if case["answerable"] else None,
                     "policy_correct": case["expected_document"] in returned if case["answerable"] else not evidence})
    answerable = [row for row in rows if row["answerable"]]
    unavailable = [row for row in rows if not row["answerable"]]
    report = {"recorded_at": datetime.now(timezone.utc).isoformat(), "cases_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
              "total": len(rows), "answerable": len(answerable), "unanswerable_or_ambiguous": len(unavailable),
              "document_recall_at_5": sum(row["document_hit_at_5"] for row in answerable) / len(answerable),
              "answerable_policy_accuracy": sum(row["policy_correct"] for row in answerable) / len(answerable),
              "abstention_accuracy": sum(row["policy_correct"] for row in unavailable) / len(unavailable),
              "overall_policy_accuracy": sum(row["policy_correct"] for row in rows) / len(rows),
              "threshold": 0.4, "threshold_frozen_before_cases": True,
              "limitations": ["Labels are agent-authored and not independently human-reviewed",
                              "Document relevance is not proof that every requested detail is answered",
                              "Live-fact cases explicitly require recent publication; unknown publication dates are excluded"]}
    (root / "evals/rag-heldout-results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    (root / "docs/rag-heldout-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
