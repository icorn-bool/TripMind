"""
RAG 检索质量评估脚本

评估指标：Recall@K, Precision@K, MRR
用法：python -m evals.rag_eval.eval_rag
"""
import json
import sys
import os
from pathlib import Path

# 确保项目路径在 sys.path 中
_PROJECT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(_PROJECT))

os.environ.setdefault("DASHSCOPE_API_KEY", "test-key")
os.environ.setdefault("MCP_CONFIG_PATH", str(_PROJECT / "travel_agent" / "config" / "servers_config.json"))


def load_dataset():
    dataset_path = Path(__file__).parent / "dataset.json"
    with open(dataset_path, "r", encoding="utf-8") as f:
        return json.load(f)


async def evaluate():
    from travel_agent.tools.rag_tool import get_rag_instance

    rag = get_rag_instance()
    if not rag.vector_store:
        print("⚠️ 向量数据库未初始化，跳过评估")
        return

    dataset = load_dataset()
    k = 5
    results = []
    total_recall = 0
    total_precision = 0
    total_mrr = 0

    print(f"\n{'='*60}")
    print(f"RAG 检索质量评估（top_k={k}）")
    print(f"{'='*60}\n")

    for item in dataset:
        query = item["query"]
        keywords = item["relevant_keywords"]

        # 检索
        docs = rag.vector_store.similarity_search(query, k=k)
        retrieved_texts = [doc.page_content for doc in docs]

        # 计算命中
        hits = 0
        first_rank = 0
        for rank, text in enumerate(retrieved_texts, 1):
            if any(kw in text for kw in keywords):
                hits += 1
                if first_rank == 0:
                    first_rank = rank

        recall = hits / len(keywords) if keywords else 0
        precision = hits / k if k > 0 else 0
        mrr = 1.0 / first_rank if first_rank > 0 else 0

        total_recall += recall
        total_precision += precision
        total_mrr += mrr

        status = "✅" if recall >= 0.5 else "⚠️" if recall > 0 else "❌"
        results.append({
            "query": query,
            "recall": recall,
            "precision": precision,
            "mrr": mrr,
            "hits": hits,
            "total_keywords": len(keywords),
        })
        print(f"  {status} [{item['query_id']:2d}] {query}")
        print(f"       Recall={recall:.2f}  Precision={precision:.2f}  MRR={mrr:.2f}  ({hits}/{len(keywords)} 命中)")

    n = len(dataset)
    avg_recall = total_recall / n
    avg_precision = total_precision / n
    avg_mrr = total_mrr / n

    print(f"\n{'='*60}")
    print(f"整体指标（{n} 条查询）:")
    print(f"  Recall@{k}    = {avg_recall:.3f}")
    print(f"  Precision@{k} = {avg_precision:.3f}")
    print(f"  MRR           = {avg_mrr:.3f}")
    print(f"{'='*60}")

    # 生成 Markdown 报告
    report_path = Path(__file__).parent / "report.md"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(f"# RAG 检索质量评估报告\n\n")
        f.write(f"- 评估时间: {__import__('datetime').datetime.now().isoformat()}\n")
        f.write(f"- 查询数量: {n}\n")
        f.write(f"- Top-K: {k}\n\n")
        f.write(f"## 整体指标\n\n")
        f.write(f"| 指标 | 值 |\n|------|----|\n")
        f.write(f"| Recall@{k} | {avg_recall:.3f} |\n")
        f.write(f"| Precision@{k} | {avg_precision:.3f} |\n")
        f.write(f"| MRR | {avg_mrr:.3f} |\n\n")
        f.write(f"## 逐条详情\n\n")
        f.write(f"| # | Query | Recall | Precision | MRR | 命中 |\n")
        f.write(f"|---|-------|--------|-----------|-----|------|\n")
        for i, r in enumerate(results, 1):
            f.write(f"| {i} | {r['query']} | {r['recall']:.2f} | {r['precision']:.2f} | {r['mrr']:.2f} | {r['hits']}/{r['total_keywords']} |\n")

    print(f"\n📄 报告已保存: {report_path}")

    # 优化建议
    print(f"\n💡 优化建议:")
    if avg_recall < 0.3:
        print(f"  - Recall@{k}={avg_recall:.2f} 较低，建议增大 chunk_size 或调整 embedding 模型")
    if avg_precision < 0.2:
        print(f"  - Precision@{k}={avg_precision:.2f} 较低，建议增加 Reranker 重排序步骤")
    if avg_recall >= 0.5:
        print(f"  - Recall@{k}={avg_recall:.2f} 良好，检索质量可接受")


if __name__ == "__main__":
    import asyncio
    asyncio.run(evaluate())
