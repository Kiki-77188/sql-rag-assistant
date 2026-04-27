"""
rag/build_knowledge_base.py
将表结构、示例查询对向量化并存入向量数据库
用法: python rag/build_knowledge_base.py
"""
import json
import os
from pathlib import Path
from dotenv import load_dotenv
from loguru import logger

load_dotenv()

# ── Schema 文档（每张表一个 Document）─────────────────────
TABLE_DOCS = [
    {
        "table": "users",
        "description": "用户信息表，存储平台注册用户的基本信息和会员等级",
        "columns": [
            {"name": "user_id",       "type": "BIGINT",      "desc": "用户唯一ID，主键"},
            {"name": "username",      "type": "VARCHAR(60)", "desc": "用户名"},
            {"name": "email",         "type": "VARCHAR(120)","desc": "邮箱地址"},
            {"name": "tier",          "type": "ENUM",        "desc": "会员等级: normal/silver/gold/VIP"},
            {"name": "register_date", "type": "DATE",        "desc": "注册日期"},
            {"name": "city",          "type": "VARCHAR(60)", "desc": "所在城市"},
        ],
        "sample_questions": ["VIP用户有多少？","各城市用户分布","新注册用户趋势"],
    },
    {
        "table": "products",
        "description": "商品信息表，包含品类、价格、库存等核心字段",
        "columns": [
            {"name": "product_id",  "type": "BIGINT",        "desc": "商品ID，主键"},
            {"name": "name",        "type": "VARCHAR(120)",  "desc": "商品名称"},
            {"name": "category",    "type": "VARCHAR(60)",   "desc": "商品分类"},
            {"name": "price",       "type": "DECIMAL(10,2)", "desc": "售价"},
            {"name": "stock_qty",   "type": "INT",           "desc": "库存数量"},
            {"name": "supplier_id", "type": "BIGINT",        "desc": "供应商ID，外键"},
        ],
        "sample_questions": ["库存不足的商品","各品类商品数量","价格区间分布"],
    },
    {
        "table": "orders",
        "description": "订单表，记录每笔购买行为，是销售分析核心表",
        "columns": [
            {"name": "order_id",     "type": "BIGINT",        "desc": "订单ID，主键"},
            {"name": "user_id",      "type": "BIGINT",        "desc": "用户ID，外键"},
            {"name": "product_id",   "type": "BIGINT",        "desc": "商品ID，外键"},
            {"name": "quantity",     "type": "INT",           "desc": "购买数量"},
            {"name": "total_amount", "type": "DECIMAL(12,2)", "desc": "订单总金额"},
            {"name": "status",       "type": "VARCHAR(20)",   "desc": "订单状态: pending/completed/cancelled/refunded"},
            {"name": "region",       "type": "VARCHAR(50)",   "desc": "下单地区"},
            {"name": "created_at",   "type": "DATETIME",      "desc": "下单时间"},
        ],
        "sample_questions": ["上个月销售额","各地区订单量","取消率分析","日均GMV"],
    },
    {
        "table": "payments",
        "description": "支付记录表，记录每笔订单的支付方式和状态",
        "columns": [
            {"name": "payment_id", "type": "BIGINT",        "desc": "支付ID，主键"},
            {"name": "order_id",   "type": "BIGINT",        "desc": "订单ID，外键"},
            {"name": "method",     "type": "VARCHAR(30)",   "desc": "支付方式: alipay/wechat/card/bank"},
            {"name": "status",     "type": "VARCHAR(20)",   "desc": "支付状态: pending/success/failed/refunded"},
            {"name": "amount",     "type": "DECIMAL(12,2)", "desc": "支付金额"},
            {"name": "paid_at",    "type": "DATETIME",      "desc": "支付完成时间"},
        ],
        "sample_questions": ["支付方式占比","支付失败率","各地区支付成功率"],
    },
    {
        "table": "reviews",
        "description": "商品评价表，存储用户对购买商品的评分和文字评价",
        "columns": [
            {"name": "review_id",  "type": "BIGINT",   "desc": "评价ID，主键"},
            {"name": "user_id",    "type": "BIGINT",   "desc": "用户ID，外键"},
            {"name": "product_id", "type": "BIGINT",   "desc": "商品ID，外键"},
            {"name": "rating",     "type": "TINYINT",  "desc": "评分 1-5 星"},
            {"name": "content",    "type": "TEXT",     "desc": "评价文字内容"},
            {"name": "created_at", "type": "DATETIME", "desc": "评价时间"},
        ],
        "sample_questions": ["好评率最高的商品","低分商品列表","评价数量趋势"],
    },
]

# ── 示例 SQL 问答对（8 种查询场景）───────────────────────
SQL_EXAMPLES = [
    # 1. 聚合查询
    {
        "query_type": "aggregation",
        "question": "上个月各品类的销售总额是多少？",
        "sql": """SELECT p.category,
       SUM(o.total_amount) AS gmv,
       COUNT(o.order_id)   AS order_cnt
FROM   orders   o
JOIN   products p ON o.product_id = p.product_id
WHERE  o.created_at >= DATE_FORMAT(DATE_SUB(NOW(), INTERVAL 1 MONTH), '%Y-%m-01')
  AND  o.created_at <  DATE_FORMAT(NOW(), '%Y-%m-01')
  AND  o.status = 'completed'
GROUP  BY p.category
ORDER  BY gmv DESC;""",
        "explanation": "按品类聚合上月已完成订单金额，使用DATE_FORMAT截取月份边界",
    },
    # 2. 多表关联
    {
        "query_type": "join",
        "question": "VIP用户和普通用户的平均客单价对比",
        "sql": """SELECT CASE WHEN u.tier = 'VIP' THEN 'VIP用户' ELSE '普通用户' END AS user_type,
       COUNT(DISTINCT o.user_id)                          AS user_cnt,
       ROUND(SUM(o.total_amount) / COUNT(o.order_id), 2) AS avg_order_value
FROM   orders o
JOIN   users  u ON o.user_id = u.user_id
WHERE  o.status = 'completed'
GROUP  BY u.tier
ORDER  BY avg_order_value DESC;""",
        "explanation": "JOIN users与orders，用CASE WHEN分组，计算平均客单价",
    },
    # 3. 条件过滤 + 子查询
    {
        "query_type": "filter_subquery",
        "question": "库存不足50件且平均评分超过4.5的商品",
        "sql": """SELECT p.name, p.stock_qty, p.category,
       ROUND(AVG(r.rating), 2) AS avg_rating,
       COUNT(r.review_id)      AS review_cnt
FROM   products p
JOIN   reviews  r ON p.product_id = r.product_id
WHERE  p.stock_qty < 50
GROUP  BY p.product_id, p.name, p.stock_qty, p.category
HAVING avg_rating > 4.5
ORDER  BY p.stock_qty ASC;""",
        "explanation": "结合WHERE过滤库存，HAVING过滤聚合后的评分，识别高口碑低库存商品",
    },
    # 4. 时序分析（窗口函数）
    {
        "query_type": "time_series",
        "question": "近6个月每月GMV及环比增长率",
        "sql": """WITH monthly AS (
    SELECT DATE_FORMAT(created_at, '%Y-%m') AS ym,
           SUM(total_amount)                AS gmv
    FROM   orders
    WHERE  status = 'completed'
      AND  created_at >= DATE_SUB(NOW(), INTERVAL 6 MONTH)
    GROUP  BY ym
)
SELECT ym, gmv,
       LAG(gmv) OVER (ORDER BY ym)                                 AS prev_gmv,
       ROUND((gmv - LAG(gmv) OVER (ORDER BY ym))
             / LAG(gmv) OVER (ORDER BY ym) * 100, 2)              AS mom_growth_pct
FROM   monthly
ORDER  BY ym;""",
        "explanation": "CTE按月聚合，窗口函数LAG获取上月值，计算环比增长率",
    },
    # 5. 排序分页
    {
        "query_type": "pagination",
        "question": "销售额TOP10的商品，带分页",
        "sql": """SELECT p.product_id, p.name, p.category,
       SUM(o.total_amount) AS total_sales,
       COUNT(o.order_id)   AS order_cnt
FROM   orders   o
JOIN   products p ON o.product_id = p.product_id
WHERE  o.status = 'completed'
GROUP  BY p.product_id, p.name, p.category
ORDER  BY total_sales DESC
LIMIT  10 OFFSET 0;""",
        "explanation": "JOIN聚合后按销售额倒序，LIMIT+OFFSET实现分页",
    },
    # 6. 支付失败率分析
    {
        "query_type": "ratio",
        "question": "各地区支付失败率排名TOP5",
        "sql": """SELECT o.region,
       COUNT(p.payment_id)                                       AS total_payments,
       SUM(CASE WHEN p.status = 'failed' THEN 1 ELSE 0 END)     AS failed_cnt,
       ROUND(SUM(CASE WHEN p.status = 'failed' THEN 1 ELSE 0 END)
             / COUNT(p.payment_id) * 100, 2)                     AS fail_rate_pct
FROM   orders   o
JOIN   payments p ON o.order_id = p.order_id
GROUP  BY o.region
ORDER  BY fail_rate_pct DESC
LIMIT  5;""",
        "explanation": "用CASE WHEN统计失败笔数，除以总笔数得失败率，按地区分组",
    },
    # 7. 复杂关联（三表）
    {
        "query_type": "multi_join",
        "question": "用alipay支付的VIP用户购买了哪些品类",
        "sql": """SELECT DISTINCT u.username, u.tier, p.category, pay.method
FROM   orders   o
JOIN   users    u   ON o.user_id    = u.user_id
JOIN   products p   ON o.product_id = p.product_id
JOIN   payments pay ON o.order_id   = pay.order_id
WHERE  u.tier      = 'VIP'
  AND  pay.method  = 'alipay'
  AND  pay.status  = 'success'
ORDER  BY u.username, p.category;""",
        "explanation": "四表JOIN，多条件过滤，DISTINCT去重",
    },
    # 8. 集合/EXISTS
    {
        "query_type": "exists",
        "question": "购买过商品但从未留下评价的用户",
        "sql": """SELECT u.user_id, u.username, u.email, COUNT(o.order_id) AS order_cnt
FROM   users  u
JOIN   orders o ON u.user_id = o.user_id
WHERE  o.status = 'completed'
  AND  NOT EXISTS (
      SELECT 1 FROM reviews r WHERE r.user_id = u.user_id
  )
GROUP  BY u.user_id, u.username, u.email
ORDER  BY order_cnt DESC
LIMIT  20;""",
        "explanation": "NOT EXISTS子查询找出有购买记录但无评价的用户，适合触发追评活动",
    },
]


def build_documents():
    """将表结构和SQL示例转换为 LangChain Document 格式"""
    from langchain.schema import Document

    docs = []

    # 表结构文档
    for t in TABLE_DOCS:
        col_text = "\n".join(
            f"  - {c['name']} ({c['type']}): {c['desc']}" for c in t["columns"]
        )
        content = (
            f"表名: {t['table']}\n"
            f"描述: {t['description']}\n"
            f"字段:\n{col_text}\n"
            f"典型问题: {', '.join(t['sample_questions'])}"
        )
        docs.append(Document(
            page_content=content,
            metadata={"source": "schema", "table": t["table"], "type": "table_schema"},
        ))

    # SQL 示例文档
    for ex in SQL_EXAMPLES:
        content = (
            f"问题: {ex['question']}\n"
            f"查询类型: {ex['query_type']}\n"
            f"SQL:\n{ex['sql']}\n"
            f"说明: {ex['explanation']}"
        )
        docs.append(Document(
            page_content=content,
            metadata={
                "source": "example",
                "query_type": ex["query_type"],
                "type": "sql_example",
            },
        ))

    return docs


def build_vector_store(docs):
    from langchain_community.embeddings import HuggingFaceEmbeddings
    from langchain_community.vectorstores import FAISS

    store_path = os.getenv("VECTOR_STORE_PATH", "./data/vectorstore")
    model_name = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-zh-v1.5")

    logger.info(f"加载 Embedding 模型: {model_name}")
    embeddings = HuggingFaceEmbeddings(
        model_name=model_name,
        model_kwargs={"device": "cpu"},
        encode_kwargs={"normalize_embeddings": True},
    )

    logger.info(f"向量化 {len(docs)} 个文档...")
    vectorstore = FAISS.from_documents(docs, embeddings)

    Path(store_path).mkdir(parents=True, exist_ok=True)
    vectorstore.save_local(store_path)
    logger.success(f"向量库已保存至 {store_path}")
    return vectorstore


if __name__ == "__main__":
    logger.info("开始构建知识库...")
    docs = build_documents()
    logger.info(f"共生成 {len(docs)} 个文档（{len(TABLE_DOCS)} 表结构 + {len(SQL_EXAMPLES)} SQL示例）")
    build_vector_store(docs)
