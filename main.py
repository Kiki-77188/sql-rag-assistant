"""
main.py  —  FastAPI 后端入口
启动: uvicorn main:app --host 0.0.0.0 --port 8080 --reload
"""
import os
import uuid
from contextlib import asynccontextmanager
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from dotenv import load_dotenv
from loguru import logger

load_dotenv()

# ── 全局组件（懒加载）─────────────────────────────────────
retriever    = None
sql_generator = None
sql_executor  = None
sessions: dict[str, object] = {}   # session_id → SQLGenerator


@asynccontextmanager
async def lifespan(app: FastAPI):
    global retriever, sql_generator, sql_executor
    logger.info("初始化 RAG 组件...")
    try:
        from rag.retriever    import HybridRetriever
        from sql_gen.generator import SQLGenerator
        from sql_gen.executor  import SQLExecutor

        retriever     = HybridRetriever()
        sql_generator = SQLGenerator()
        sql_executor  = SQLExecutor()
        logger.success("所有组件初始化完成")
    except Exception as e:
        logger.error(f"组件初始化失败: {e}")
    yield
    logger.info("服务关闭")


app = FastAPI(
    title="智能SQL分析助手",
    description="基于 RAG + LangChain + DeepSeek 的自然语言转 SQL 系统",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 挂载前端静态文件
if os.path.exists("demo"):
    app.mount("/static", StaticFiles(directory="demo"), name="static")


# ── Schemas ───────────────────────────────────────────────
class QueryRequest(BaseModel):
    question:   str
    session_id: Optional[str] = None
    execute_sql: bool = True        # 是否真实执行 SQL

class QueryResponse(BaseModel):
    session_id:   str
    question:     str
    sql:          str
    valid:        bool
    attempts:     int
    gen_latency_ms:  int
    exec_latency_ms: Optional[int] = None
    columns:      list = []
    rows:         list = []
    row_count:    int  = 0
    context_docs: list = []
    error:        Optional[str] = None

class SessionClearRequest(BaseModel):
    session_id: str


# ── 路由 ─────────────────────────────────────────────────
@app.get("/")
async def root():
    if os.path.exists("demo/index.html"):
        return FileResponse("demo/index.html")
    return {"message": "智能SQL分析助手 API", "docs": "/docs"}


@app.get("/health")
async def health():
    return {
        "status":     "ok",
        "retriever":  retriever is not None,
        "generator":  sql_generator is not None,
        "db":         sql_executor.test_connection() if sql_executor else False,
    }


@app.post("/api/query", response_model=QueryResponse)
async def query(req: QueryRequest):
    if not retriever or not sql_generator:
        raise HTTPException(503, "RAG 组件未就绪，请稍后重试")

    # Session 管理（多轮对话）
    session_id = req.session_id or str(uuid.uuid4())
    if session_id not in sessions:
        from sql_gen.generator import SQLGenerator
        sessions[session_id] = SQLGenerator()
    gen = sessions[session_id]

    try:
        # Step 1: RAG 检索
        logger.info(f"[{session_id[:8]}] 检索问题: {req.question}")
        context_docs = retriever.retrieve(req.question)

        # Step 2: SQL 生成 + 反思
        result = gen.generate(req.question, context_docs, session_id)

        # Step 3: 执行（可选）
        exec_result = {"latency_ms": None, "columns": [], "rows": [], "row_count": 0, "error": None}
        if req.execute_sql and sql_executor and result["valid"]:
            exec_result = sql_executor.execute(result["sql"])
            if not exec_result["success"]:
                exec_result["error"] = exec_result.get("error")

        return QueryResponse(
            session_id      = session_id,
            question        = req.question,
            sql             = result["sql"],
            valid           = result["valid"],
            attempts        = result["attempts"],
            gen_latency_ms  = result["latency_ms"],
            exec_latency_ms = exec_result.get("latency_ms"),
            columns         = exec_result.get("columns", []),
            rows            = exec_result.get("rows", []),
            row_count       = exec_result.get("row_count", 0),
            context_docs    = [{"content": d["content"][:200], "type": d["metadata"].get("type")} for d in context_docs],
            error           = result.get("error") or exec_result.get("error"),
        )

    except Exception as e:
        logger.exception(f"处理请求异常: {e}")
        raise HTTPException(500, str(e))


@app.post("/api/session/clear")
async def clear_session(req: SessionClearRequest):
    if req.session_id in sessions:
        sessions[req.session_id].clear_history()
        return {"message": "会话历史已清除"}
    return {"message": "会话不存在"}


@app.get("/api/schema")
async def get_schema():
    """返回数据库 Schema 信息（供前端展示）"""
    from rag.build_knowledge_base import TABLE_DOCS, SQL_EXAMPLES
    return {"tables": TABLE_DOCS, "examples": [e["question"] for e in SQL_EXAMPLES]}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=os.getenv("API_HOST", "0.0.0.0"),
        port=int(os.getenv("API_PORT", 8080)),
        reload=True,
        log_level=os.getenv("LOG_LEVEL", "info").lower(),
    )
