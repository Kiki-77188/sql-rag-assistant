"""
sql_gen/generator.py
自然语言 → SQL 生成器
- Prompt Engineering（Few-shot）
- 反思机制（SQL 验证 + 自我修正）
- 多轮对话支持
"""
import os
import re
import time
from typing import Optional
from openai import OpenAI
from dotenv import load_dotenv
from loguru import logger
import sqlglot

load_dotenv()


# ── Prompt 模板 ────────────────────────────────────────────
SYSTEM_PROMPT = """你是一位专业的 MySQL 数据库工程师，擅长将自然语言问题转换为高效、准确的 SQL 查询。

## 数据库说明
电商业务数据库，包含5张核心表：
- users(user_id, username, email, tier, register_date, city)
- products(product_id, name, category, price, stock_qty, supplier_id)
- orders(order_id, user_id, product_id, quantity, total_amount, status, region, created_at)
- payments(payment_id, order_id, method, status, amount, currency, paid_at)
- reviews(review_id, user_id, product_id, rating, content, created_at)

## 输出规范
1. 只输出 SQL，不要解释，不要 markdown 代码块符号
2. SQL 关键词大写，字段名小写
3. 必须加 LIMIT（聚合查询除外）
4. 日期范围使用参数化写法
5. 避免 SELECT *，明确列出需要的字段

## 已知枚举值
- users.tier: normal / silver / gold / VIP
- orders.status: pending / completed / cancelled / refunded
- payments.method: alipay / wechat / card / bank
- payments.status: pending / success / failed / refunded
"""

REFLECTION_PROMPT = """你生成的 SQL 存在以下问题，请修正后重新输出（只输出 SQL）：

问题: {error}
原 SQL:
{sql}
"""


class SQLGenerator:
    def __init__(self):
        self.client = OpenAI(
            api_key=os.getenv("DEEPSEEK_API_KEY") or os.getenv("OPENAI_API_KEY"),
            base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
        )
        self.model      = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
        self.max_retry  = 3
        self.history    = []   # 多轮对话历史

    # ── 主入口 ─────────────────────────────────────────────
    def generate(
        self,
        question: str,
        context_docs: list[dict],
        session_id: Optional[str] = None,
    ) -> dict:
        """
        生成 SQL 并执行反思验证
        Returns: {"sql": str, "attempts": int, "latency_ms": int, "valid": bool}
        """
        t0 = time.time()

        # 构建带 RAG context 的用户 Prompt
        user_prompt = self._build_user_prompt(question, context_docs)

        sql       = None
        attempts  = 0
        last_error = None

        for attempt in range(self.max_retry):
            attempts += 1
            try:
                if attempt == 0:
                    sql = self._call_llm(user_prompt)
                else:
                    # 反思：将错误反馈给模型自我修正
                    reflection = REFLECTION_PROMPT.format(error=last_error, sql=sql)
                    sql = self._call_llm(reflection, role="user")

                sql = self._clean_sql(sql)
                error = self._validate_sql(sql)

                if error is None:
                    logger.success(f"SQL 生成成功（第 {attempts} 次尝试）")
                    break
                else:
                    last_error = error
                    logger.warning(f"第 {attempts} 次验证失败: {error}")

            except Exception as e:
                last_error = str(e)
                logger.error(f"LLM 调用异常: {e}")

        latency_ms = int((time.time() - t0) * 1000)

        # 保存多轮对话历史
        self.history.append({"role": "user",      "content": user_prompt})
        self.history.append({"role": "assistant",  "content": sql or ""})
        # 保留最近 10 轮
        if len(self.history) > 20:
            self.history = self.history[-20:]

        return {
            "sql":        sql or "",
            "attempts":   attempts,
            "latency_ms": latency_ms,
            "valid":      last_error is None,
            "error":      last_error,
        }

    def clear_history(self):
        self.history = []

    # ── 内部方法 ───────────────────────────────────────────
    def _build_user_prompt(self, question: str, context_docs: list[dict]) -> str:
        ctx_parts = []
        for i, doc in enumerate(context_docs, 1):
            ctx_parts.append(f"[参考{i}]\n{doc['content']}")
        context_str = "\n\n".join(ctx_parts) if ctx_parts else "（无参考示例）"

        return (
            f"## 参考上下文（来自知识库）\n{context_str}\n\n"
            f"## 用户问题\n{question}\n\n"
            "请基于以上上下文，生成对应的 MySQL 查询 SQL："
        )

    def _call_llm(self, user_content: str, role: str = "user") -> str:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        # 多轮历史
        messages.extend(self.history)
        messages.append({"role": role, "content": user_content})

        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=0.1,
            max_tokens=1024,
        )
        return response.choices[0].message.content.strip()

    def _clean_sql(self, raw: str) -> str:
        """去除 markdown 代码块、多余空白"""
        sql = re.sub(r"```(?:sql)?", "", raw, flags=re.IGNORECASE).strip()
        sql = re.sub(r"\n{3,}", "\n\n", sql)
        return sql.strip(";").strip() + ";"

    def _validate_sql(self, sql: str) -> Optional[str]:
        """
        使用 sqlglot 做语法验证
        返回 None 表示合法，否则返回错误描述
        """
        try:
            parsed = sqlglot.parse(sql, dialect="mysql")
            if not parsed:
                return "SQL 解析结果为空"

            sql_upper = sql.upper()

            # 安全检查：禁止写操作
            dangerous = ["DROP", "DELETE", "UPDATE", "INSERT", "ALTER", "TRUNCATE", "CREATE"]
            for kw in dangerous:
                if re.search(rf"\b{kw}\b", sql_upper):
                    return f"不允许执行写操作: {kw}"

            # 必须包含 SELECT
            if "SELECT" not in sql_upper:
                return "SQL 必须包含 SELECT 语句"

            return None

        except Exception as e:
            return f"SQL 语法错误: {str(e)}"
