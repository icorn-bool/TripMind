"""Verify factual fields against saved evidence; do not grade unsupported prose."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def audit(plan):
    sources = {ref["source_id"]: ref for ref in plan["references"]}
    rows = []
    for day in plan["days"]:
        for activity in day["activities"]:
            refs = [sources[s] for s in activity["references"] if s in sources]
            supported = any(ref["source_type"] == "poi" and all(ref["fields"].get(k) == activity[k]
                for k in ["poi_id", "name", "longitude", "latitude", "indoor"]) for ref in refs)
            rows.append({"kind": "activity_poi", "id": activity["activity_id"], "supported": supported})
        for transfer in day["transfers"]:
            ref = sources.get(transfer["source_id"])
            supported = bool(ref and ref["source_type"] == "route" and all(ref["fields"].get(k) == transfer[k]
                for k in ["from_poi_id", "to_poi_id", "mode", "duration_minutes", "distance_meters"]))
            rows.append({"kind": "route", "id": transfer["source_id"], "supported": supported})
        if day["weather"].get("status") == "forecast":
            ref = sources.get(day["weather"].get("source_id"))
            actual = ref["fields"].get("forecasts", {}).get(day["date"]) if ref else None
            rows.append({"kind": "weather", "id": day["date"], "supported": bool(actual and actual == day["weather"].get("data"))})
    return rows


def main():
    samples = []
    for file in sorted((ROOT / "evals/comparison-api-final").glob("case-*-v2.json")):
        result = json.loads(file.read_text(encoding="utf-8"))
        if result.get("plan"):
            samples.append({"file": str(file.relative_to(ROOT)), "checks": audit(result["plan"])})
    rows = [row for sample in samples for row in sample["checks"]]
    if not rows:
        raise SystemExit("No saved structured plans to audit")
    # Negative control: changing a place name without changing evidence must be detected.
    sample = json.loads((ROOT / samples[0]["file"]).read_text(encoding="utf-8"))["plan"]
    sample["days"][0]["activities"][0]["name"] = "deliberately unsupported name"
    assert not audit(sample)[0]["supported"]
    report = {"plans_audited": len(samples), "factual_claims_checked": len(rows),
              "supported": sum(row["supported"] for row in rows),
              "support_rate": sum(row["supported"] for row in rows) / len(rows),
              "negative_control_detected": True,
              "scope": "Structured POI identity/coordinates, route fields and dated forecast mappings",
              "limitations": ["Does not prove external providers are correct", "Does not grade free-form reasons, recommendations or travel experience", "Costs are assumptions, not externally verified quotes"]}
    (ROOT / "evals/citation-audit.json").write_text(json.dumps(samples, ensure_ascii=False, indent=2), encoding="utf-8")
    (ROOT / "docs/citation-support-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
