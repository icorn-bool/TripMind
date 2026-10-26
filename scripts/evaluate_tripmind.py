"""Reproducible offline rule scenarios plus real local embedding retrieval."""
import asyncio
from datetime import date, timedelta
from decimal import Decimal
import json
from pathlib import Path
from workspace_config import load
root, _=load()
from tests.test_tripmind_workflow import FakeProviders, FakeLLM
from travel_agent.tripmind.models import TravelRequest
from travel_agent.tripmind.validation import estimate_budget, validate_plan
from travel_agent.tripmind.workflow import generate
from travel_agent.tools.rag_tool import get_rag_instance

out=root/"evals"; out.mkdir(exist_ok=True)
async def scenarios():
    rows=[]
    for i in range(30):
        days=2+i%6; people=1+i//6; count=1+i%3
        request=TravelRequest(destination="杭州", start_date=date(2030,5,1), end_date=date(2030,5,1)+timedelta(days=days-1),
                              travelers=people, budget="100000", activities_per_day=count, transport=["walking","driving","transit"][i%3], indoor_only=i%4==0)
        maximum=estimate_budget(request,days*count).estimated_max
        should_reject=i%5==0
        request.budget=maximum-Decimal(1) if should_reject else maximum+Decimal(100)
        try:
            plan=await generate(request,FakeProviders(),FakeLLM())
            passed=not should_reject and validate_plan(plan).passed
            rows.append({"case":i+1,"expected":"reject" if should_reject else "accept","actual":"accept","passed":passed,"days":days,"people":people,"estimated_max":str(plan.costs.estimated_max)})
        except ValueError:
            rows.append({"case":i+1,"expected":"reject" if should_reject else "accept","actual":"reject","passed":should_reject,"days":days,"people":people})
    return rows

rows=asyncio.run(scenarios())
topics=[
("北京","01_北京故宫攻略.md","故宫预约门票|故宫参观路线|故宫注意事项|故宫公共交通|故宫游览时间"),
("上海","02_上海外滩攻略.md","外滩夜景|外滩地铁交通|外滩美食|外滩周边景点|外滩住宿"),
("杭州","03_杭州西湖攻略.md","西湖景点|西湖游船|西湖交通|西湖美食|西湖游览路线"),
("成都","04_成都大熊猫基地攻略.md","熊猫基地游览时间|熊猫基地门票|熊猫基地交通|熊猫基地游览路线|熊猫基地注意事项"),
("西安","05_西安兵马俑攻略.md","兵马俑门票|兵马俑参观路线|兵马俑交通|兵马俑注意事项|兵马俑导游讲解"),
("三亚","06_三亚旅游攻略.md","三亚海滩|三亚美食|三亚住宿|三亚旅行季节|三亚交通"),
("苏州","07_苏州园林攻略.md","苏州园林推荐|拙政园门票|苏州园林交通|苏州美食|苏州园林参观注意"),
("丽江","08_丽江古城攻略.md","丽江古城住宿|丽江美食|丽江高原注意事项|丽江古城景点|丽江交通"),
("重庆","09_重庆旅游攻略.md","重庆洪崖洞夜景|重庆轨道交通|重庆火锅美食|重庆住宿|重庆旅游注意事项"),
("桂林","10_桂林漓江攻略.md","桂林漓江游船|桂林阳朔行程|桂林美食|桂林漓江交通|漓江旅游季节")]
rag=get_rag_instance(); cases=[]; retrieved=[]
for city,filename,questions in topics:
    for question in questions.split("|"):
        query=f"{city}旅行：{question}有什么建议？"
        docs=rag.vector_store.similarity_search(query,k=5)
        sources=[Path(doc.metadata.get("source","")).name for doc in docs]
        case={"query":query,"expected_document":filename,"label_origin":"agent_authored_document_level_regression_requires_independent_review"}
        cases.append(case); retrieved.append({**case,"retrieved":sources,"hit_at_5":filename in sources})
(out/"rag_cases.json").write_text(json.dumps(cases,ensure_ascii=False,indent=2),encoding="utf-8")
(out/"rule_results.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")
(out/"rag_results.json").write_text(json.dumps(retrieved,ensure_ascii=False,indent=2),encoding="utf-8")
report={"rule_scenarios":len(rows),"rule_passed":sum(r["passed"] for r in rows),"accepted":sum(r["actual"]=="accept" for r in rows),
        "expected_budget_rejections":sum(r["expected"]=="reject" for r in rows),"rule_provider_and_llm":"explicit offline test fixtures",
        "retrieval_queries":len(cases),"document_recall_at_5":sum(r["hit_at_5"] for r in retrieved)/len(retrieved),
        "retrieval_model":"real local Chinese BGE; no city filter used for this metric",
        "limitations":["Retrieval labels are agent-authored and not independently human-reviewed","Offline scenarios test engineering invariants, not real-world recommendation quality","No controlled claim that V2 is better than V1 is made"]}
(root/"docs/stage5-evaluation-results.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps(report,ensure_ascii=False,indent=2))
raise SystemExit(0 if all(r["passed"] for r in rows) else 1)
