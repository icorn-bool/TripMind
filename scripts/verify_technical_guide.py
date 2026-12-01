"""Verify guide examples, local assets, source fingerprints and graph topology."""
import ast
import hashlib
import json
import re
import sqlite3
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from dotenv import dotenv_values
from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
STEM = "TripMind_详细技术设计与源码导读"
MAIN = ROOT / "repos/travel-planning-agent/aggentic_RAG"
sys.path.insert(0, str(MAIN))
from travel_agent.tripmind.models import TravelRequest, AdjustRequest


def verify():
    source = DOCS / f"{STEM}.md"
    tokens = MarkdownIt().parse(source.read_text(encoding="utf-8"))
    examples = [json.loads(t.content) for t in tokens if t.type == "fence" and t.info == "json"]
    TravelRequest.model_validate(examples[0])
    AdjustRequest.model_validate(examples[-1])
    assert len(examples) == 4
    images = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", source.read_text(encoding="utf-8"))
    assert len(images) == 10
    for image in images:
        file = DOCS / image
        ElementTree.parse(file)
        assert file.with_suffix(".mmd").exists()
    index = json.loads((DOCS/"technical-guide/source-index.json").read_text(encoding="utf-8"))
    for file in index["files"]:
        assert hashlib.sha256((ROOT/file["path"]).read_bytes()).hexdigest() == file["sha256"]
    workflow = ast.parse((MAIN/"travel_agent/tripmind/workflow.py").read_text(encoding="utf-8"))
    edges = set()
    def value(node):
        return node.value if isinstance(node, ast.Constant) else node.id
    for call in ast.walk(workflow):
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute): continue
        if call.func.attr == "add_edge":
            inputs = call.args[0].elts if isinstance(call.args[0],ast.List) else [call.args[0]]
            for item in inputs: edges.add((value(item),value(call.args[1])))
        if call.func.attr == "add_conditional_edges":
            body = call.args[1].body
            assert isinstance(body,ast.IfExp)
            edges.add((value(call.args[0]),value(body.body)))
            edges.add((value(call.args[0]),value(body.orelse)))
    names = dict(start="START",end="END",coord="coordinator",at="attraction",we="weather",col="collector",ro="route",bu="budget",pl="planner",va="validator")
    mermaid = (DOCS/"technical-guide/diagrams/04-stategraph.mmd").read_text(encoding="utf-8")
    illustrated = {(names[a],names[b]) for a,b in re.findall(r'^\s*(\w+)\s+-->(?:\|.*?\|)?\s*(\w+)\s*$',mermaid,re.M)}
    assert edges == illustrated, (edges,illustrated)
    storage = ast.parse((MAIN/"travel_agent/tripmind/storage.py").read_text(encoding="utf-8"))
    actual_sql = next(call.args[0].value for call in ast.walk(storage)
                      if isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute)
                      and call.func.attr=="executescript" and isinstance(call.args[0],ast.Constant))
    example_sql = next(t.content for t in tokens if t.type=="fence" and t.info=="sql")
    schemas = []
    for sql in [actual_sql,example_sql]:
        with sqlite3.connect(":memory:") as connection:
            connection.execute("CREATE TABLE users(id INTEGER PRIMARY KEY)")
            connection.executescript(sql)
            schemas.append({table:{kind:connection.execute(f"PRAGMA {kind}({table})").fetchall()
                                  for kind in ["table_info","foreign_key_list","index_list"]}
                            for table in ["tripmind_plans","tripmind_versions"]})
    assert schemas[0]==schemas[1], "Documented schema differs from storage source"
    private = {}
    for env in [ROOT/".env",MAIN/".env"]:
        for key,val in dotenv_values(env).items():
            if val and len(val)>8 and any(word in key for word in ("API_KEY","WEB_SERVICE_KEY","SECRET","TOKEN")) and not key.startswith("VITE_"):
                private[key] = val
    candidates = [source,DOCS/f"{STEM}.html",Path(__file__),ROOT/"scripts/build_technical_guide.py"]
    candidates += [p for p in (DOCS/"technical-guide").rglob("*") if p.is_file()]
    for path in candidates:
        data = path.read_bytes()
        assert all(secret.encode() not in data for secret in private.values()), "Private credential leak"
    desktop = json.loads((ROOT/"output/playwright/technical-guide-desktop-metrics.json").read_text(encoding="utf-8"))
    mobile = json.loads((ROOT/"output/playwright/technical-guide-mobile-metrics.json").read_text(encoding="utf-8"))
    diagrams = json.loads((ROOT/"output/playwright/technical-guide-diagram-metrics.json").read_text(encoding="utf-8"))
    assert desktop["chapters"]==24 and desktop["diagrams"]==10 and desktop["allNavTargetsExist"]
    assert desktop["width"]==desktop["scrollWidth"] and not desktop["duplicateIds"] and desktop["externalAssets"]==0
    assert mobile["width"]==mobile["scrollWidth"]==390
    assert diagrams["diagrams"]==10 and not diagrams["diagramTextOutsideViewBox"]
    archive = ROOT/"output"/f"{STEM}_2026-11-27.zip"
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert all(all(secret.encode() not in z.read(name) for secret in private.values()) for name in z.namelist())
    result = {"date":"2026-11-27","scope":"documentation_only","json_examples":len(examples),
              "json_examples_schema_valid":True,"diagram_assets":len(images),"mermaid_svg_pairs":10,
              "graph_edges_match_current_source":True,"graph_edges":len(edges),"sql_schema_matches_current_source":True,"source_files_fingerprinted":len(index["files"]),
              "source_fingerprints_match":True,"chapters":24,"desktop_width":desktop["width"],"mobile_width":mobile["width"],
              "navigation_targets_exist":True,"external_runtime_assets":0,"duplicate_html_ids":0,"diagram_text_clipped":0,
              "configured_private_values_scanned":len(private),"private_value_hits":0,"zip_crc":"passed",
              "business_tests_rerun":False,"reason":"Documentation-only change; existing business test evidence explicitly dated"}
    (DOCS/"technical-guide/verification.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False))


if __name__ == "__main__": verify()
