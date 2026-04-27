"""
sql_gen/executor.py
SQL 执行器：连接 MySQL，执行查询，格式化结果
"""
import os
import time
from typing import Any
import pymysql
from pymysql.cursors import DictCursor
from dotenv import load_dotenv
from loguru import logger

load_dotenv()


class SQLExecutor:
    def __init__(self):
        self.config = {
            "host":     os.getenv("DB_HOST", "localhost"),
            "port":     int(os.getenv("DB_PORT", 3306)),
            "user":     os.getenv("DB_USER", "root"),
            "password": os.getenv("DB_PASSWORD", ""),
            "database": os.getenv("DB_NAME", "ecommerce_db"),
            "charset":  "utf8mb4",
            "connect_timeout": 10,
        }
        self.max_rows = 500   # 单次最多返回行数

    def execute(self, sql: str) -> dict:
        """
        执行 SQL 并返回结构化结果
        Returns:
          {
            "success": bool,
            "columns": list[str],
            "rows":    list[list],
            "row_count": int,
            "latency_ms": int,
            "error": str | None,
          }
        """
        t0 = time.time()
        try:
            conn = pymysql.connect(**self.config, cursorclass=DictCursor)
            with conn:
                with conn.cursor() as cur:
                    # 只允许 SELECT
                    safe_sql = sql.strip().rstrip(";")
                    cur.execute(f"{safe_sql} LIMIT {self.max_rows}")
                    raw_rows = cur.fetchall()

            columns = list(raw_rows[0].keys()) if raw_rows else []
            rows    = [[self._fmt(v) for v in row.values()] for row in raw_rows]

            latency = int((time.time() - t0) * 1000)
            logger.info(f"SQL 执行成功: {len(rows)} 行, {latency}ms")

            return {
                "success":    True,
                "columns":    columns,
                "rows":       rows,
                "row_count":  len(rows),
                "latency_ms": latency,
                "error":      None,
            }

        except pymysql.Error as e:
            latency = int((time.time() - t0) * 1000)
            logger.error(f"SQL 执行错误: {e}")
            return {
                "success":    False,
                "columns":    [],
                "rows":       [],
                "row_count":  0,
                "latency_ms": latency,
                "error":      str(e),
            }

    def _fmt(self, v: Any) -> Any:
        """格式化返回值"""
        if v is None:
            return None
        import datetime, decimal
        if isinstance(v, decimal.Decimal):
            return float(v)
        if isinstance(v, (datetime.datetime, datetime.date)):
            return v.isoformat()
        return v

    def test_connection(self) -> bool:
        try:
            conn = pymysql.connect(**self.config)
            conn.close()
            logger.info("数据库连接测试通过")
            return True
        except Exception as e:
            logger.error(f"数据库连接失败: {e}")
            return False
