"""Build the offline technical guide and editable, code-native diagrams.

No external asset, browser library or API is required for generation.
Run with runtime/main312/Scripts/python.exe from the workspace root.
"""
from __future__ import annotations

import ast
import hashlib
import html
import json
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
STEM = "TripMind_详细技术设计与源码导读"
ASSETS = DOCS / "technical-guide" / "diagrams"
ASSETS.mkdir(parents=True, exist_ok=True)
PALETTE = {
    "blue": ("#eff6ff", "#7ba5de"), "green": ("#edf8f3", "#69ab94"),
    "purple": ("#f4f0ff", "#a28acb"), "orange": ("#fff6e9", "#d5a15d"),
    "gray": ("#f3f5f8", "#a0acbd"), "red": ("#fff0ef", "#cf8a84"),
}
DIAGRAMS = []


def esc(value):
    return html.escape(str(value), quote=True)


def diagram(name, title, width, height, nodes, edges, notes=()):
    """Nodes: id,x,y,width,height,label,color. Edges: a,b,label,waypoints."""
    node_map = {n[0]: n for n in nodes}
    for n in nodes:
        assert n[1] >= 0 and n[2] >= 0 and n[1]+n[3] <= width and n[2]+n[4] <= height, n
    pieces = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-labelledby="{name}-title {name}-desc">',
              f'<title id="{name}-title">{esc(title)}</title><desc id="{name}-desc">{esc("；".join(n[5].replace(chr(10), " ") for n in nodes))}</desc>',
              f'<defs><marker id="{name}-arrow" markerWidth="9" markerHeight="9" refX="8" refY="4.5" orient="auto"><path d="M0,0 L9,4.5 L0,9 z" fill="#61768b"/></marker></defs>',
              '<rect width="100%" height="100%" rx="16" fill="#ffffff"/>',
              f'<text x="28" y="34" fill="#183c58" font-size="21" font-weight="700" font-family="Microsoft YaHei,Arial,sans-serif">{esc(title)}</text>']
    mermaid = ["flowchart TD"]
    for n in nodes:
        mermaid.append(f'  {n[0]}["{n[5].replace(chr(10), "<br/>")}"]')
    for a, b, label, points in edges:
        assert a in node_map and b in node_map
        assert len(points) >= 2
        d = "M " + " L ".join(f"{x},{y}" for x, y in points)
        pieces.append(f'<path d="{d}" fill="none" stroke="#61768b" stroke-width="1.7" marker-end="url(#{name}-arrow)"/>')
        if label:
            horizontal = [i for i in range(len(points)-1) if points[i][1] == points[i+1][1]]
            mid = max(horizontal, key=lambda i: abs(points[i+1][0]-points[i][0])) if horizontal else (len(points)-1)//2
            x1,y1 = points[mid]; x2,y2 = points[mid+1]
            x,y = (x1+x2)/2,(y1+y2)/2
            box = max(42, len(label)*12+14)
            pieces += [f'<rect x="{x-box/2}" y="{y-11}" width="{box}" height="22" rx="4" fill="white"/>',
                       f'<text x="{x}" y="{y+4}" text-anchor="middle" fill="#526679" font-size="12" font-family="Microsoft YaHei,Arial,sans-serif">{esc(label)}</text>']
        mermaid.append(f'  {a} -->'+(f'|"{label}"|' if label else '')+f' {b}')
    for _, x, y, w, h, label, color in nodes:
        fill, stroke = PALETTE[color]
        pieces.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>')
        lines = label.splitlines()
        first_y = y+h/2-(len(lines)-1)*11+5
        for i,line in enumerate(lines):
            pieces.append(f'<text x="{x+w/2}" y="{first_y+i*22}" text-anchor="middle" fill="#223c52" font-size="15" font-family="Microsoft YaHei,Arial,sans-serif">{esc(line)}</text>')
    for x,y,line in notes:
        pieces.append(f'<text x="{x}" y="{y}" fill="#64778b" font-size="13" font-family="Microsoft YaHei,Arial,sans-serif">{esc(line)}</text>')
    pieces.append('</svg>')
    svg = "\n".join(pieces)
    ElementTree.fromstring(svg)
    (ASSETS / f"{name}.svg").write_text(svg, encoding="utf-8")
    (ASSETS / f"{name}.mmd").write_text("\n".join(mermaid)+"\n", encoding="utf-8")
    DIAGRAMS.append({"id": name, "title": title, "width": width, "height": height, "nodes": len(nodes), "edges": len(edges)})


diagram("01-architecture", "图 1  系统分层与外部依赖", 1120, 720, [
    ("ui",390,65,340,68,"浏览器 · Vue 3 / Vite\n结构化页面、历史、编辑与导出","blue"),
    ("api",390,185,340,68,"FastAPI 接入层\nJWT、任务管理、SSE、版本接口","blue"),
    ("core",390,305,340,78,"TripMind 领域层\nStateGraph、契约、编辑、硬规则","purple"),
    ("llm",40,460,280,76,"LLM 适配\nLangChain / DeepSeek API","purple"),
    ("map",420,460,280,76,"事实 Provider\n高德 REST：POI / 天气 / 路线","green"),
    ("rag",800,460,280,76,"本地知识检索\nBGE CPU 推理 + Chroma","green"),
    ("db",390,600,340,68,"SQLite 持久化\n账号、当前版本指针、JSON 快照","orange"),
], [
    ("ui","api","HTTP / SSE",[(560,133),(560,185)]),
    ("api","core","调用领域函数",[(560,253),(560,305)]),
    ("core","llm","结构化推理",[(430,383),(430,410),(180,410),(180,460)]),
    ("core","map","工具调用",[(560,383),(560,460)]),
    ("core","rag","攻略证据",[(690,383),(690,410),(940,410),(940,460)]),
    ("api","db","Store：校验后保存 / 读取",[(730,219),(1098,219),(1098,565),(560,565),(560,600)]),
], [(28,698,"任务与事件在 API 进程内；完成方案持久化。LLM 不直接写数据库，也不直接控制外部 HTTP。")])

diagram("02-request-flow", "图 2  一次生成请求的关键时序", 1100, 680, [
    ("u",30,70,250,68,"① 前端提交 TravelRequest\nAuthorization: Bearer JWT","blue"),
    ("a",420,70,250,68,"② FastAPI 校验与限额\n创建内存 Job，返回 202","blue"),
    ("s",800,70,260,68,"③ 前端连接 SSE\n按游标接收节点进度","blue"),
    ("g",420,230,250,68,"④ 获取并发执行名额\ngenerate() 运行 StateGraph","purple"),
    ("v",420,385,250,68,"⑤ 形成结构化计划\n规则通过后交给 Store","green"),
    ("d",800,385,260,68,"⑥ SQLite 事务提交\n当前指针 + v1 快照","orange"),
    ("c",800,550,260,68,"⑦ emit complete(plan)\n前端接收已持久化结果","green"),
    ("f",30,385,250,68,"异常路径\nemit error，不保存失败计划","red"),
], [
    ("u","a","POST /jobs",[(280,104),(420,104)]),
    ("a","s","job_id",[(670,104),(800,104)]),
    ("a","g","异步作业",[(545,138),(545,230)]),
    ("g","v","progress 持续写入事件列表",[(545,298),(545,385)]),
    ("v","d","create(owner, plan)",[(670,419),(800,419)]),
    ("d","c","提交成功后通知",[(930,453),(930,550)]),
    ("g","f","失败 / 超时",[(420,264),(155,264),(155,385)]),
    ("c","s","已建立的 SSE 连接接收",[(1060,584),(1082,584),(1082,164),(930,164),(930,138)]),
], [(28,654,"SSE 输出阶段进度与完成对象；当前实现不逐 Token 推送 V2 正文。断线不等于取消后台作业。")])

diagram("03-domain-model", "图 3  结构化计划的对象组合", 1100, 590, [
    ("plan",410,65,280,78,"ItineraryPlan\nplan_id / version / trace","purple"),
    ("req",30,235,260,78,"TravelRequest\n日期、人数、预算、偏好、约束","blue"),
    ("day",420,235,260,78,"DayPlan[]\n日期、天气、说明","blue"),
    ("cost",810,235,260,78,"BudgetBreakdown\nDecimal 明细与区间汇总","orange"),
    ("act",210,415,260,78,"Activity[] / Transfer[]\n稳定活动 ID、POI、时间、路线","green"),
    ("ref",610,415,260,78,"Evidence[] / ValidationReport\n来源映射、规则结果与警告","green"),
], [
    ("plan","req","请求快照",[(450,143),(450,190),(160,190),(160,235)]),
    ("plan","day","每日安排",[(550,143),(550,235)]),
    ("plan","cost","费用",[(650,143),(650,190),(940,190),(940,235)]),
    ("day","act","组成",[(470,313),(470,365),(340,365),(340,415)]),
    ("plan","ref","全局证据与校验",[(690,104),(1090,104),(1090,365),(740,365),(740,415)]),
    ("act","ref","source_id 引用",[(470,454),(610,454)]),
], [(28,555,"这是对象组合图。数据库只为计划与版本建立关系表，完整计划对象以 JSON payload 保存。")])

diagram("04-stategraph", "图 4  V2 StateGraph 的实际拓扑", 1040, 1040, [
    ("start",400,60,240,54,"START","gray"),
    ("coord",360,154,320,70,"coordinator · 确定性\n需求校验、预算前置判断","blue"),
    ("at",90,285,300,76,"attraction · LLM\n真实 POI + RAG → 景点选择","purple"),
    ("we",650,285,300,76,"weather · LLM\n真实日期预报 → 风险建议","purple"),
    ("col",360,420,320,70,"collector · 确定性\n等待两分支，合并去重证据","blue"),
    ("ro",90,555,300,76,"route · 确定性\n分组排序、查询相邻真实路线","green"),
    ("bu",650,555,300,76,"budget · 程序 + LLM\n费用区间、取舍与风险建议","purple"),
    ("pl",360,690,320,76,"planner · LLM + 程序\n安排时段，依据路线修正时间","purple"),
    ("va",360,820,320,70,"validator · 确定性\n日期 / 时间 / 金额 / 来源校验","green"),
    ("end",400,935,240,45,"END → generate 检查结果","gray"),
], [
    ("start","coord","",[(520,114),(520,154)]),
    ("coord","at","并行分支",[(410,224),(410,250),(240,250),(240,285)]),
    ("coord","we","并行分支",[(630,224),(630,250),(800,250),(800,285)]),
    ("at","col","",[(240,361),(240,390),(440,390),(440,420)]),
    ("we","col","",[(800,361),(800,390),(600,390),(600,420)]),
    ("col","ro","并行分支",[(440,490),(440,520),(240,520),(240,555)]),
    ("col","bu","并行分支",[(600,490),(600,520),(800,520),(800,555)]),
    ("ro","pl","等待两分支",[(240,631),(240,660),(440,660),(440,690)]),
    ("bu","pl","",[(800,631),(800,660),(600,660),(600,690)]),
    ("pl","va","",[(520,766),(520,820)]),
    ("va","pl","不通过且未超修复次数",[(360,855),(45,855),(45,728),(360,728)]),
    ("va","end","通过或超过修复轮数",[(520,890),(520,935)]),
], [(28,1020,"END 也可能表示修复耗尽；仅 validation.passed=true 的计划可从 generate 正常返回。")])

diagram("05-structured-repair", "图 5  单次专家调用的结构修复边界", 1100, 690, [
    ("in",390,65,320,70,"LLM.ask(role, schema, payload)\nSystem 角色指令 + JSON 证据","purple"),
    ("call",390,200,320,70,"Function Calling\ninclude_raw=True，最多 6000 Token","purple"),
    ("check",390,340,320,70,"检查 parsed 与 parsing_error\n同时记录耗时、Token、结构结果","blue"),
    ("ok",30,520,270,76,"结构有效\n返回 Pydantic 对象","green"),
    ("retry",415,520,270,76,"首轮无效\n附 Schema + 安全错误类型重试","orange"),
    ("fail",800,520,270,76,"两轮均无效\nStructuredOutputError","red"),
], [
    ("in","call","计入最多 8 次逻辑尝试",[(550,135),(550,200)]),
    ("call","check","",[(550,270),(550,340)]),
    ("check","ok","通过",[(420,410),(420,460),(165,460),(165,520)]),
    ("check","retry","首次不通过",[(550,410),(550,520)]),
    ("check","fail","修复后仍不通过",[(680,410),(680,460),(935,460),(935,520)]),
    ("retry","call","同一工具 / Schema",[(685,558),(755,558),(755,235),(710,235)]),
], [(28,644,"预算文字建议的该异常可透明降级；其他必要角色或网络异常不会在此变成伪造成功结果。"),
    (28,668,"图中次数指 LLM.ask 尝试；SDK 内部网络重试另有配置，不等于实际 HTTP 请求总数。")])

diagram("06-rag", "图 6  RAG 索引与在线检索流程", 1160, 800, [
    ("docs",45,75,300,70,"离线：攻略文档加载\nTXT / Markdown 等","gray"),
    ("chunk",45,220,300,76,"RecursiveCharacterTextSplitter\nchunk_size=500，overlap=50","blue"),
    ("meta",45,365,300,76,"补充元数据\n城市、文档/片段 ID、来源、日期","blue"),
    ("embed",45,510,300,76,"本地 BGE Embedding\nCPU 推理、固定模型缓存","purple"),
    ("store",440,650,280,76,"Chroma 持久化\ntravel_knowledge 集合","orange"),
    ("query",815,75,300,70,"在线：城市 + 查询文本\n可选知识类型与资料新鲜度","gray"),
    ("filter",815,220,300,76,"元数据条件 + 语义检索\ncity / type / publication_epoch","blue"),
    ("rank",815,365,300,76,"取前 5 个距离结果\n归一化分数 ≥ 0.4，最多保留 3","green"),
    ("evidence",815,510,300,76,"转为 local_guide Evidence\nID、来源、日期、最多 700 字文本","green"),
], [
    ("docs","chunk","",[(195,145),(195,220)]),
    ("chunk","meta","",[(195,296),(195,365)]),
    ("meta","embed","",[(195,441),(195,510)]),
    ("embed","store","写向量与元数据",[(195,586),(195,688),(440,688)]),
    ("query","filter","同一 Embedding 空间",[(965,145),(965,220)]),
    ("store","filter","查询本地索引",[(580,650),(580,258),(815,258)]),
    ("filter","rank","",[(965,296),(965,365)]),
    ("rank","evidence","",[(965,441),(965,510)]),
], [(28,763,"索引与在线查询必须使用同一向量模型；unknown 发布日期不会被视作新鲜资料。"),
    (28,786,"V2 默认查询系统攻略集合；个人知识库集合隔离存在，但未自动并入 V2 Providers.knowledge。")])

diagram("07-editing", "图 7  修改意图、局部编辑与约束调整", 1160, 800, [
    ("input",420,65,320,70,"自然语言 /revise\nexpected_version + message","blue"),
    ("intent",420,200,320,76,"editor LLM → EditIntent\n目标不明或混合操作 → 422 澄清","purple"),
    ("replace",45,365,310,82,"replace_activity\n查询替代 POI，最多尝试 3 个\n只重查相邻路线，保留活动 ID","green"),
    ("adjust",805,365,310,82,"adjust_constraints\n改期 / 预算 / 住宿要求\n保持活动与路线，改期重查天气","green"),
    ("valid",420,520,320,76,"深拷贝候选 + 费用重算\n全局硬校验与不变范围检查","blue"),
    ("save",420,675,320,76,"Store.revise\n事务核对版本并新增快照","orange"),
    ("fail",45,675,310,76,"任一约束失败 / 冲突\n拒绝保存，原方案保持不变","red"),
], [
    ("input","intent","先核对当前版本",[(580,135),(580,200)]),
    ("intent","replace","单活动替换",[(420,238),(200,238),(200,365)]),
    ("intent","adjust","整体约束调整",[(740,238),(960,238),(960,365)]),
    ("replace","valid","",[(200,447),(200,478),(480,478),(480,520)]),
    ("adjust","valid","",[(960,447),(960,478),(680,478),(680,520)]),
    ("valid","save","通过",[(580,596),(580,675)]),
    ("valid","fail","不通过",[(420,558),(200,558),(200,675)]),
], [(28,782,"直接 /modify 与 /adjust 接口跳过自然语言解析，进入对应确定性操作。存储层仍进行最终版本核对。")])

diagram("08-database", "图 8  账号、计划指针与版本快照关系", 1160, 650, [
    ("users",30,80,320,180,"users\nid · INTEGER PK\nusername · UNIQUE\npassword_hash\ncreated_at","blue"),
    ("plans",420,80,320,180,"tripmind_plans\nplan_id · TEXT PK\nuser_id · FK → users.id\ncurrent_version\ncreated_at","orange"),
    ("versions",810,80,320,210,"tripmind_versions\nPK (plan_id, version)\nplan_id → tripmind_plans.plan_id\npayload · 完整 JSON\nchange_summary\ncreated_at","orange"),
    ("legacy",30,420,320,110,"其他业务表\nsessions / plans / user_profile\n反馈、配置及成本记录等","gray"),
    ("note",640,420,430,110,"读取当前版：所有者 + current_version\n读取历史版：所有者 + 指定 version\n删除计划：级联删除所属版本","green"),
], [
    ("users","plans","1 : N",[(350,160),(420,160)]),
    ("plans","versions","1 : N",[(740,160),(810,160)]),
    ("users","legacy","账号关联",[(190,260),(190,420)]),
    ("versions","note","快照读取",[(970,290),(970,420)]),
], [(28,605,"图中字段来自实际建表语句。current_version 是应用维护的指针，不是指向版本表的数据库外键。"),
    (28,629,"不可覆盖指 API 采用追加快照语义；数据库未设置防篡改触发器，管理员仍可直接修改文件。")])

diagram("09-version-cas", "图 9  并发修改与版本恢复", 1100, 740, [
    ("initial",380,65,340,68,"当前版本 v3\n客户端 A / B 均读取 expected=3","blue"),
    ("a",45,220,300,76,"A 提交修改\nBEGIN IMMEDIATE + 核对版本","purple"),
    ("b",755,220,300,76,"B 提交修改\n等待写锁后重新读取版本","purple"),
    ("aok",45,390,300,76,"A 提交事务\n新增 v4，current_version=4","green"),
    ("bno",755,390,300,76,"B 发现 4 ≠ expected 3\n回滚并返回 409，不覆盖 v4","red"),
    ("restore",380,565,340,92,"恢复历史 v1，expected=4\n复制 v1 内容 → 校验 → 新增 v5\n保留 v1…v4，不回拨版本指针","orange"),
], [
    ("initial","a","",[(410,133),(410,170),(195,170),(195,220)]),
    ("initial","b","",[(690,133),(690,170),(905,170),(905,220)]),
    ("a","aok","版本相等",[(195,296),(195,390)]),
    ("b","bno","版本已变化",[(905,296),(905,390)]),
    ("aok","restore","用户显式恢复",[(195,466),(195,510),(550,510),(550,565)]),
], [(28,709,"恢复沿用历史天气和路线证据，不自动刷新上游事实。需更新日期时应使用调整接口。")])

diagram("10-deployment", "图 10  本机运行、持久化与容器设计边界", 1140, 770, [
    ("browser",410,65,320,70,"本机浏览器\n8088 容器 / 5173 开发 / 8765 原生","blue"),
    ("vite",40,225,300,76,"开发访问 · Vite 5173\nVue 静态资源与 API 开发代理","blue"),
    ("api",410,385,320,92,"原生 FastAPI 8765 · 单进程\n内存 Jobs / Semaphore / SSE 事件\n生产访问可托管 frontend/dist","purple"),
    ("ext",800,385,300,92,"外部网络\nDeepSeek Chat API\n高德 Web 服务 API","green"),
    ("db",40,600,300,76,"SQLite 文件\nbackend/data/app.db","orange"),
    ("vec",420,600,300,76,"Chroma + 模型缓存\n本地向量索引 / 模型权重缓存","orange"),
    ("docker",800,600,300,100,"Docker · 已实测通过\n127.0.0.1:8088\n独立 SQLite / Chroma 卷","green"),
], [
    ("browser","vite","开发入口",[(410,100),(190,100),(190,225)]),
    ("vite","api","/api 代理",[(190,301),(190,340),(470,340),(470,385)]),
    ("browser","api","生产静态入口",[(570,135),(570,385)]),
    ("browser","docker","容器入口",[(730,100),(1120,100),(1120,650),(1100,650)]),
    ("api","ext","HTTPS",[(730,430),(800,430)]),
    ("api","db","事务与快照",[(460,477),(460,535),(190,535),(190,600)]),
    ("api","vec","本地检索",[(570,477),(570,600)]),
], [(28,744,"SQLite / Chroma 不替代任务队列。当前多进程部署会分散内存作业状态，应先改造持久任务与共享事件。")])


def build():
    main = ROOT / "repos/travel-planning-agent/aggentic_RAG"
    code_paths = [
        *(main / "travel_agent/tripmind").glob("*.py"),
        *[main / rel for rel in [
            "travel_agent/tools/amap_adapter.py", "travel_agent/tools/embeddings.py",
            "travel_agent/tools/rag_tool.py", "travel_agent/config/settings.py",
            "backend/app/routers/tripmind.py", "backend/app/routers/auth.py",
            "backend/app/main.py", "backend/app/auth.py", "backend/app/database.py",
            "backend/app/services/model_config_service.py", "backend/app/services/cost_tracker.py",
            "frontend/src/views/TripMindView.vue", "frontend/src/router/index.js",
            "frontend/src/composables/useAuth.js", "frontend/src/services/api.js",
        ]],
        *[ROOT / rel for rel in ["scripts/run_service.py", "scripts/workspace_config.py", "scripts/build_main_frontend.py",
                                  "deploy/Dockerfile", "deploy/compose.yml"]],
    ]
    index = []
    for path in sorted(code_paths):
        data = path.read_bytes()
        symbols = []
        if path.suffix == ".py":
            tree = ast.parse(data.decode("utf-8-sig"))
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    symbols.append({"name":node.name, "line":node.lineno, "kind":type(node).__name__})
        index.append({"path":path.relative_to(ROOT).as_posix(), "sha256":hashlib.sha256(data).hexdigest(),
                      "lines":len(data.splitlines()), "symbols":sorted(symbols,key=lambda x:x["line"])})
    (DOCS / "technical-guide" / "source-index.json").write_text(
        json.dumps({"date":"2026-11-27", "purpose":"Source fingerprints and symbol locations, no source contents or credentials", "files":index},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    source = DOCS / f"{STEM}.md"
    content = source.read_text(encoding="utf-8")
    md = MarkdownIt("commonmark", {"html": False, "linkify": False}).enable("table")
    tokens = md.parse(content)
    toc = []
    ids = set()
    for index, token in enumerate(tokens):
        if token.type == "heading_open":
            label = tokens[index+1].content
            anchor = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", label).strip("-").lower()
            base = anchor; suffix=2
            while anchor in ids:
                anchor=f"{base}-{suffix}"; suffix+=1
            ids.add(anchor)
            token.attrSet("id", anchor)
            if token.tag == "h2": toc.append((anchor,label))
    rendered = md.renderer.render(tokens, md.options, {})
    def inline_svg(match):
        rel = html.unescape(match.group(1))
        path = (DOCS / rel).resolve()
        if path.suffix == ".svg" and path.is_relative_to(ASSETS.resolve()):
            return '<figure class="diagram">'+path.read_text(encoding="utf-8")+'</figure>'
        return match.group(0)
    rendered = re.sub(r'<img src="([^"]+)"[^>]*>', inline_svg, rendered)
    nav = "".join(f'<a href="#{esc(anchor)}">{esc(label)}</a>' for anchor,label in toc)
    css = """
    :root{--ink:#18364b;--muted:#607487;--line:#dbe4ed;--accent:#166c78}
    *{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:28px}
    body{margin:0;color:var(--ink);background:#f2f5f8;font:15px/1.85 'Microsoft YaHei','PingFang SC',Arial,sans-serif}
    aside{position:fixed;inset:0 auto 0 0;width:285px;background:#102e43;color:#e9f1f6;padding:28px 20px;overflow-y:auto}
    aside strong{font-size:23px;letter-spacing:1px}aside p{color:#bdd0de;font-size:12px;margin:5px 0 20px}
    aside a{display:block;color:#d7e6f1;font-size:12px;line-height:1.6;padding:7px 8px;border-radius:5px;text-decoration:none}
    aside a:hover{background:#21465f;color:white}main{max-width:1200px;margin:28px 28px 72px 313px;background:white;padding:52px 52px 64px;border:1px solid var(--line);border-radius:14px}
    h1{font-size:31px;line-height:1.45;margin:0 0 18px;color:#123b55}h2{font-size:24px;line-height:1.5;margin:54px 0 20px;padding:0 0 10px;border-bottom:2px solid #dbe9ed;color:#164a63}
    h3{font-size:18px;line-height:1.6;margin:29px 0 12px}h4{font-size:16px;margin:22px 0 10px}p{margin:11px 0}a{color:#146e83;text-underline-offset:3px}li{margin:5px 0}
    table{border-collapse:collapse;width:100%;font-size:13px;margin:18px 0 24px;display:block;overflow-x:auto}th,td{border:1px solid var(--line);padding:10px 12px;vertical-align:top;text-align:left}th{background:#edf4f7;white-space:nowrap}tr:nth-child(even) td{background:#fafcfd}
    code{font-family:Consolas,'Microsoft YaHei',monospace;background:#edf2f6;border-radius:4px;padding:2px 5px;font-size:.88em;overflow-wrap:anywhere}pre{background:#122c3e;color:#e7f0f7;border-radius:9px;padding:19px 22px;overflow-x:auto;font-size:13px;line-height:1.7}pre code{padding:0;background:transparent;border:0;color:inherit;overflow-wrap:normal}
    blockquote{margin:20px 0;border-left:4px solid #47a3a4;padding:12px 19px;background:#eef8f7;color:#365866}blockquote p{margin:4px 0}.diagram{margin:24px 0;background:white;border:1px solid #dce7ec;border-radius:12px;padding:10px;overflow-x:auto}.diagram svg{width:100%;height:auto;display:block;min-width:620px}hr{border:0;border-top:1px solid var(--line);margin:30px 0}
    @media(min-width:1600px){main{margin-left:340px;margin-right:auto}}
    @media(max-width:1100px){aside{width:240px}main{margin-left:260px;padding:32px 28px;margin-right:20px}}
    @media(max-width:760px){aside{position:relative;width:auto;padding:20px}aside nav{columns:2;column-gap:20px}aside a{break-inside:avoid}main{margin:15px;padding:25px 20px}h1{font-size:25px}h2{font-size:21px}.diagram{padding:6px}.diagram svg{min-width:600px}}
    @media print{body{background:white;font-size:10pt}aside{display:none}main{margin:0;border:0;padding:0;max-width:none}h1{font-size:24pt}h2{font-size:17pt;break-before:page}h3{break-after:avoid}pre{white-space:pre-wrap;overflow:visible;background:#f1f4f6;color:#17374d}table{display:table;font-size:8pt}tr,figure{break-inside:avoid}.diagram svg{min-width:0}a{color:inherit;text-decoration:none}@page{size:A4;margin:18mm}}
    """
    page = ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta name="color-scheme" content="light"><link rel="icon" href="data:,">'
            '<title>TripMind · 详细技术设计与源码导读</title>'
            f'<style>{css}</style></head><body><aside><strong>TripMind</strong>'
            '<p>详细技术设计与源码导读<br>文档 1.1 · 2026-11-27 · 离线版</p>'
            f'<nav aria-label="章节目录">{nav}</nav></aside><main>{rendered}</main></body></html>')
    target = DOCS / f"{STEM}.html"
    target.write_text(page, encoding="utf-8")
    manifest = {"document_version":"1.1", "document_date":"2026-11-27", "code_delivery":"V1.2", "diagrams":DIAGRAMS,
                "chapters":len(toc), "source_characters":len(content), "source_lines":len(content.splitlines()),
                "external_runtime_assets":0, "html_sha256":hashlib.sha256(page.encode()).hexdigest()}
    (DOCS / "technical-guide" / "manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    archive = ROOT / "output" / f"{STEM}_2026-11-27.zip"
    archive.parent.mkdir(exist_ok=True)
    members = [source,target]+sorted((DOCS/"technical-guide").rglob("*"))
    with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED) as z:
        for file in members:
            if file.is_file(): z.write(file,file.relative_to(DOCS))
        z.write(Path(__file__), "build_technical_guide.py")
        verifier = ROOT / "scripts/verify_technical_guide.py"
        if verifier.exists(): z.write(verifier, "verify_technical_guide.py")
    with zipfile.ZipFile(archive) as z: assert z.testzip() is None
    print(json.dumps({"markdown":str(source),"html":str(target),"archive":str(archive),"chapters":len(toc),"diagrams":len(DIAGRAMS),"characters":len(content)},ensure_ascii=False))


if __name__ == "__main__":
    build()
