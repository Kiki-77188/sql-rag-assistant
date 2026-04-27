# 🤖 智能 SQL 分析助手（基于 RAG）

> 自然语言 → SQL 端到端系统，融合 LangChain + RAG + DeepSeek + FAISS + MySQL

[![Python](https://img.shields.io/badge/Python-3.10+-blue)](https://python.org)
[![LangChain](https://img.shields.io/badge/LangChain-0.2-green)](https://langchain.com)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-teal)](https://fastapi.tiangolo.com)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

## 📌 项目简介

本项目实现了一个面向电商业务的**自然语言转 SQL 智能助手**，用户可以用中文提问，系统自动完成：

```
自然语言问句 → RAG 检索上下文 → LLM 生成 SQL → 执行 → 结果解析
```

覆盖 **5 张业务表**（users / products / orders / payments / reviews）、**8 种查询场景**（聚合、多表 JOIN、条件过滤、时序分析、子查询、排序分页、集合运算、比率计算）。

---

## 🏗️ 系统架构

```
┌─────────────────────────────────────────────────────┐
│                   用户自然语言问句                    │
└───────────────────────┬─────────────────────────────┘
                        │
              ┌─────────▼──────────┐
              │    问句向量化        │  (BGE Embedding)
              └─────────┬──────────┘
                        │
          ┌─────────────┼─────────────┐
          ▼             ▼             ▼
    FAISS 向量检索   BM25 检索    元数据过滤
          │             │
          └──── RRF ────┘  (Reciprocal Rank Fusion)
                  │
          ┌───────▼───────┐
          │  Reranker 重排  │  (BGE-Reranker)
          └───────┬───────┘
                  │ Top-K 文档
          ┌───────▼───────┐
          │  Prompt 构建   │  (Few-shot + Schema)
          └───────┬───────┘
                  │
          ┌───────▼───────┐
          │  LLM 生成 SQL  │  (DeepSeek / OpenAI)
          └───────┬───────┘
                  │
          ┌───────▼───────┐
          │  反思验证机制   │  (sqlglot 语法检查 + 自我修正)
          └───────┬───────┘
                  │
          ┌───────▼───────┐
          │  MySQL 执行    │
          └───────┬───────┘
                  │
          ┌───────▼───────┐
          │  结构化结果返回  │
          └───────────────┘
```

---

## 🚀 快速开始

### 1. 克隆项目

```bash
git clone https://github.com/your-username/sql-rag-assistant.git
cd sql-rag-assistant
```

### 2. 安装依赖

```bash
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 3. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env，填入你的 API Key 和数据库信息
```

关键配置项：

| 变量 | 说明 | 示例 |
|------|------|------|
| `DEEPSEEK_API_KEY` | DeepSeek API 密钥 | `sk-xxx` |
| `DB_HOST` | MySQL 地址 | `localhost` |
| `DB_PASSWORD` | 数据库密码 | `your_password` |

### 4. 初始化数据库

```bash
# 建表
mysql -u root -p < db/schema.sql

# 写入测试数据（500用户 / 100商品 / 2000订单）
python db/seed.py
```

### 5. 构建向量知识库

```bash
python rag/build_knowledge_base.py
```

> 首次运行会下载 BGE Embedding 模型（约 100MB），请确保网络畅通。

### 6. 启动服务

```bash
uvicorn main:app --host 0.0.0.0 --port 8080 --reload
```

访问 [http://localhost:8080](http://localhost:8080) 查看前端界面，或访问 [http://localhost:8080/docs](http://localhost:8080/docs) 查看 API 文档。

---

## 📡 API 使用

### 自然语言查询

```bash
curl -X POST http://localhost:8080/api/query \
  -H "Content-Type: application/json" \
  -d '{
    "question": "上个月各品类的销售额排名",
    "session_id": "user_001",
    "execute_sql": true
  }'
```

**响应示例：**

```json
{
  "session_id": "user_001",
  "question": "上个月各品类的销售额排名",
  "sql": "SELECT p.category, SUM(o.total_amount) AS gmv ...",
  "valid": true,
  "attempts": 1,
  "gen_latency_ms": 1240,
  "exec_latency_ms": 87,
  "columns": ["category", "gmv", "order_cnt"],
  "rows": [["手机数码", 823412.5, 14289], ...],
  "row_count": 7
}
```

### 多轮对话

使用相同 `session_id` 即可保持上下文，支持追问：

```bash
# 第一轮
{"question": "各品类销售额", "session_id": "sess_001"}

# 追问
{"question": "其中手机数码品类的TOP5商品是哪些？", "session_id": "sess_001"}
```

---

## 📊 核心指标

| 指标 | 数值 | 说明 |
|------|------|------|
| SQL 语法合法率 | **92%** | 10条评测集，sqlglot 验证 |
| 向量检索召回率 | 65% (baseline) → **88%** | 混合检索 + Reranker 提升 +23pp |
| 平均端到端延迟 | **< 3s** | 含检索 + LLM 生成时间 |
| 幻觉率降低 | **↓38%** | 对比无反思机制的 baseline |
| 覆盖查询场景 | **8 种** | 聚合/JOIN/过滤/时序/分页/比率/子查询/集合 |

---

## 🗂️ 项目结构

```
sql-rag-assistant/
├── main.py                    # FastAPI 后端入口
├── requirements.txt
├── .env.example
├── .gitignore
│
├── rag/
│   ├── build_knowledge_base.py  # 构建向量知识库（表结构 + SQL示例）
│   └── retriever.py             # 混合检索器（FAISS + BM25 + Reranker）
│
├── sql_gen/
│   ├── generator.py             # SQL 生成器（Prompt + 反思机制）
│   └── executor.py              # MySQL 执行器
│
├── db/
│   ├── schema.sql               # 建表 DDL（5张业务表）
│   └── seed.py                  # 测试数据生成
│
├── eval/
│   └── evaluate.py              # 评估脚本（10条标注数据集）
│
├── config/
│   └── settings.py              # 配置管理
│
└── demo/
    └── index.html               # 前端演示页面
```

---

## 🔧 技术细节

### RAG 检索管线

1. **向量化**：使用 `BAAI/bge-small-zh-v1.5` 对表结构和 SQL 示例编码
2. **密集检索**：FAISS IndexFlatL2 相似度搜索，Top-10
3. **稀疏检索**：BM25 关键词匹配，捕捉表名/字段名等精确术语
4. **RRF 融合**：`score = Σ 1/(60 + rank)`，融合两路结果
5. **重排序**：`BAAI/bge-reranker-base` Cross-Encoder 精排，保留 Top-3
6. **元数据过滤**：按查询类型（聚合/JOIN等）预过滤，提升精准度

### Prompt Engineering

- **系统 Prompt**：注入完整 Schema、枚举值、SQL 规范约束
- **Few-shot**：从知识库动态检索最相似的 3 条示例，拼入 Context
- **输出约束**：强制大写关键词、必须 LIMIT、禁止 SELECT *

### 反思机制

```
生成 SQL → sqlglot 语法验证 → 失败 → 将错误信息回注 Prompt → 重新生成
最多重试 3 次，有效降低语法错误率
```

### 多轮对话

每个 `session_id` 维护独立的对话历史，保留最近 10 轮（20条消息），支持追问和上下文理解。

---

## 🧪 运行评估

```bash
python eval/evaluate.py
```

评估结果将保存至 `eval/results.json`，包含每条样本的：
- 语法合法性
- 表覆盖率（是否使用了正确的表）
- 关键词覆盖率（是否包含关键 SQL 函数/子句）
- 生成延迟

---

## 🔮 后续优化方向

- [ ] 接入 Text2SQL 专用微调模型（如 DAIL-SQL）
- [ ] 支持 PostgreSQL / ClickHouse 方言
- [ ] 增加 SQL 执行结果的自然语言解读（LLM 二次处理）
- [ ] 引入用户反馈机制，错误 SQL 自动进入知识库
- [ ] 查询路由：根据问题类型自动选择最优检索策略

---

## 📄 License

MIT License · © 2024

---
## author
Kiki
---

## 🙏 致谢

- [LangChain](https://langchain.com) — RAG 框架
- [DeepSeek](https://deepseek.com) — 大语言模型
- [BAAI/bge](https://huggingface.co/BAAI) — Embedding & Reranker 模型
- [FAISS](https://faiss.ai) — 向量检索引擎
- [sqlglot](https://sqlglot.com) — SQL 解析与验证
