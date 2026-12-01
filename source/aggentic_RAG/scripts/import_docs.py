"""
导入旅游攻略文档到系统知识库

用法：
  cd aggentic_RAG
  python scripts/import_docs.py

会扫描 data/travel_docs/ 目录下所有 .md/.txt/.pdf/.csv 文件，
切分为 500 字/块（50 字重叠），向量化后存入 ChromaDB。
"""
import sys
import os
from pathlib import Path

# 确保项目路径
_PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT))

os.environ.setdefault("DASHSCOPE_API_KEY", os.getenv("DASHSCOPE_API_KEY", ""))
os.environ.setdefault("MCP_CONFIG_PATH", str(_PROJECT / "travel_agent" / "config" / "servers_config.json"))


def main():
    from travel_agent.tools.rag_tool import TravelRAG

    docs_dir = _PROJECT / "data" / "travel_docs"
    if not docs_dir.exists():
        print(f"文档目录不存在: {docs_dir}")
        return

    print(f"正在初始化知识库...")
    rag = TravelRAG()

    print(f"正在扫描文档目录: {docs_dir}")
    files = list(docs_dir.glob("**/*.md")) + list(docs_dir.glob("**/*.txt"))
    print(f"找到 {len(files)} 个文档文件")

    if not files:
        print("没有找到文档文件，请确认目录下有 .md 或 .txt 文件")
        return

    print(f"正在构建知识库...")
    rag.build_knowledge_base(str(docs_dir), file_type="directory")

    stats = rag.get_stats()
    print(f"\n知识库构建完成！")
    print(f"  总数据量: {stats['total']} 条")
    print(f"  来源文件: {len(stats['sources'])} 个")
    for src in stats['sources']:
        print(f"    - {Path(src).name}")


if __name__ == "__main__":
    main()
