"""
eval/evaluate.py
SQL 准确率评估脚本
用法: python eval/evaluate.py
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import json
import time
from pathlib import Path
from dotenv import load_dotenv
from loguru import logger
import sqlglot

load_dotenv()

# ── 评测数据集（Gold SQL）────────────────────────────────
EVAL_SET = [
    {
        "id": "eval_001",
        "question": "上个月各品类的销售总额",
        "gold_tables": ["orders", "products"],
        "gold_keywords": ["SUM", "GROUP BY", "category", "created_at"],
        "query_type": "aggregation",
    },
    {
        "id": "eval_002",
        "question": "VIP用户的平均客单价",
        "gold_tables": ["orders", "users"],
        "gold_keywords": ["AVG", "JOIN", "tier", "VIP"],
        "query_type": "join",
    },
    {
        "id": "eval_003",
        "question": "库存小于100的商品列表",
        "gold_tables": ["products"],
        "gold_keywords": ["stock_qty", "WHERE"],
        "query_type": "filter_subquery",
    },
    {
        "id": "eval_004",
        "question": "近6个月每月订单量趋势",
        "gold_tables": ["orders"],
        "gold_keywords": ["DATE_FORMAT", "GROUP BY", "COUNT"],
        "query_type": "time_series",
    },
    {
        "id": "eval_005",
        "question": "支付方式为alipay的订单总金额",
        "gold_tables": ["orders", "payments"],
        "gold_keywords": ["SUM", "JOIN", "alipay"],
        "query_type": "join",
    },
    {
        "id": "eval_006",
        "question": "评分低于3分的商品平均评分",
        "gold_tables": ["reviews", "products"],
        "gold_keywords": ["AVG", "rating", "HAVING"],
        "query_type": "filter_subquery",
    },
    {
        "id": "eval_007",
        "question": "各地区完成订单数排名",
        "gold_tables": ["orders"],
        "gold_keywords": ["COUNT", "GROUP BY", "region", "ORDER BY", "completed"],
        "query_type": "aggregation",
    },
    {
        "id": "eval_008",
        "question": "从未下单的用户列表",
        "gold_tables": ["users", "orders"],
        "gold_keywords": ["NOT EXISTS", "LEFT JOIN"],
        "query_type": "exists",
    },
    {
        "id": "eval_009",
        "question": "每个品类的商品数量和平均价格",
        "gold_tables": ["products"],
        "gold_keywords": ["COUNT", "AVG", "price", "GROUP BY", "category"],
        "query_type": "aggregation",
    },
    {
        "id": "eval_010",
        "question": "最近30天支付失败的订单",
        "gold_tables": ["orders", "payments"],
        "gold_keywords": ["failed", "JOIN", "DATE_SUB"],
        "query_type": "join",
    },
]


def check_tables_coverage(sql: str, gold_tables: list[str]) -> float:
    """检查 SQL 是否涵盖了所需的表"""
    sql_upper = sql.upper()
    hit = sum(1 for t in gold_tables if t.upper() in sql_upper)
    return hit / len(gold_tables) if gold_tables else 0.0


def check_keyword_coverage(sql: str, gold_keywords: list[str]) -> float:
    """检查 SQL 是否包含了关键函数/子句"""
    sql_upper = sql.upper()
    hit = sum(1 for kw in gold_keywords if kw.upper() in sql_upper)
    return hit / len(gold_keywords) if gold_keywords else 0.0


def check_syntax_valid(sql: str) -> bool:
    """使用 sqlglot 检查语法"""
    try:
        parsed = sqlglot.parse(sql, dialect="mysql")
        return bool(parsed)
    except Exception:
        return False


def run_evaluation():
    from rag.retriever     import HybridRetriever
    from sql_gen.generator import SQLGenerator

    logger.info("加载检索器和生成器...")
    retriever = HybridRetriever()
    generator = SQLGenerator()

    results   = []
    total     = len(EVAL_SET)
    syntax_ok = 0
    table_scores  = []
    kw_scores     = []
    latencies     = []

    logger.info(f"开始评测，共 {total} 条样本...")

    for item in EVAL_SET:
        qid      = item["id"]
        question = item["question"]
        logger.info(f"[{qid}] {question}")

        # 检索
        context_docs = retriever.retrieve(question, query_type=item.get("query_type"))

        # 生成
        gen_result = generator.generate(question, context_docs)
        sql        = gen_result["sql"]

        # 评估
        syntax  = check_syntax_valid(sql)
        t_score = check_tables_coverage(sql, item["gold_tables"])
        k_score = check_keyword_coverage(sql, item["gold_keywords"])

        if syntax:
            syntax_ok += 1
        table_scores.append(t_score)
        kw_scores.append(k_score)
        latencies.append(gen_result["latency_ms"])

        results.append({
            "id":             qid,
            "question":       question,
            "sql":            sql,
            "syntax_valid":   syntax,
            "table_coverage": round(t_score, 3),
            "kw_coverage":    round(k_score, 3),
            "attempts":       gen_result["attempts"],
            "latency_ms":     gen_result["latency_ms"],
        })

        logger.info(
            f"  syntax={'✓' if syntax else '✗'} "
            f"table={t_score:.0%} kw={k_score:.0%} "
            f"latency={gen_result['latency_ms']}ms"
        )

    # ── 汇总 ────────────────────────────────────────────
    summary = {
        "total":              total,
        "syntax_accuracy":    round(syntax_ok / total * 100, 1),
        "avg_table_coverage": round(sum(table_scores) / total * 100, 1),
        "avg_kw_coverage":    round(sum(kw_scores) / total * 100, 1),
        "avg_latency_ms":     round(sum(latencies) / total),
        "p90_latency_ms":     round(sorted(latencies)[int(total * 0.9)]),
    }

    logger.success("=" * 50)
    logger.success(f"语法合法率:     {summary['syntax_accuracy']}%")
    logger.success(f"表覆盖率:       {summary['avg_table_coverage']}%")
    logger.success(f"关键词覆盖率:   {summary['avg_kw_coverage']}%")
    logger.success(f"平均响应时间:   {summary['avg_latency_ms']} ms")
    logger.success(f"P90 响应时间:   {summary['p90_latency_ms']} ms")
    logger.success("=" * 50)

    # 保存结果
    out_path = Path("eval/results.json")
    out_path.parent.mkdir(exist_ok=True)
    out_path.write_text(json.dumps({"summary": summary, "details": results}, ensure_ascii=False, indent=2))
    logger.info(f"评测结果已保存至 {out_path}")

    return summary


if __name__ == "__main__":
    run_evaluation()
