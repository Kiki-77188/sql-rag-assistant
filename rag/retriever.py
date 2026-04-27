"""
rag/retriever.py
混合检索器：向量检索 + BM25 + Reranker 重排序
"""
import os
from typing import List, Optional
from pathlib import Path
from dotenv import load_dotenv
from loguru import logger

load_dotenv()


class HybridRetriever:
    """
    混合检索器
    - Dense:  FAISS 向量检索
    - Sparse: BM25 关键词检索
    - Fusion: Reciprocal Rank Fusion (RRF)
    - Rerank: Cross-Encoder 重排序
    """

    def __init__(self):
        self.top_k        = int(os.getenv("TOP_K_RETRIEVAL", 10))
        self.top_k_rerank = int(os.getenv("TOP_K_RERANK", 3))
        self.vectorstore  = None
        self.bm25         = None
        self.reranker     = None
        self.all_docs     = []
        self._load_components()

    # ── 加载各组件 ─────────────────────────────────────────
    def _load_components(self):
        self._load_vectorstore()
        self._load_bm25()
        self._load_reranker()

    def _load_vectorstore(self):
        from langchain_community.embeddings import HuggingFaceEmbeddings
        from langchain_community.vectorstores import FAISS

        store_path = os.getenv("VECTOR_STORE_PATH", "./data/vectorstore")
        model_name = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-zh-v1.5")

        if not Path(store_path).exists():
            raise FileNotFoundError(
                f"向量库不存在: {store_path}\n"
                "请先运行: python rag/build_knowledge_base.py"
            )

        embeddings = HuggingFaceEmbeddings(
            model_name=model_name,
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
        )
        self.vectorstore = FAISS.load_local(
            store_path, embeddings, allow_dangerous_deserialization=True
        )
        # 获取所有文档用于 BM25
        self.all_docs = list(self.vectorstore.docstore._dict.values())
        logger.info(f"FAISS 向量库加载完成，共 {len(self.all_docs)} 个文档")

    def _load_bm25(self):
        from langchain_community.retrievers import BM25Retriever

        if not self.all_docs:
            return
        self.bm25 = BM25Retriever.from_documents(self.all_docs, k=self.top_k)
        logger.info("BM25 检索器初始化完成")

    def _load_reranker(self):
        try:
            from FlagEmbedding import FlagReranker
            model_name = os.getenv("RERANKER_MODEL", "BAAI/bge-reranker-base")
            self.reranker = FlagReranker(model_name, use_fp16=False)
            logger.info(f"Reranker 加载完成: {model_name}")
        except ImportError:
            logger.warning("FlagEmbedding 未安装，跳过 Reranker（将仅用 RRF 融合结果）")

    # ── 检索入口 ───────────────────────────────────────────
    def retrieve(
        self,
        query: str,
        query_type: Optional[str] = None,
    ) -> List[dict]:
        """
        主检索方法
        Returns: List[{"content": str, "metadata": dict, "score": float}]
        """
        # Step 1: 向量检索
        dense_results = self._dense_search(query)
        # Step 2: BM25 检索
        sparse_results = self._sparse_search(query)
        # Step 3: RRF 融合
        fused = self._rrf_fusion(dense_results, sparse_results)
        # Step 4: 元数据过滤（可选）
        if query_type:
            fused = self._metadata_filter(fused, query_type)
        # Step 5: Reranker 重排序
        reranked = self._rerank(query, fused)

        logger.debug(f"检索完成: {len(reranked)} 个结果")
        return reranked[: self.top_k_rerank]

    def _dense_search(self, query: str) -> List[tuple]:
        """FAISS 向量相似度检索"""
        results = self.vectorstore.similarity_search_with_score(query, k=self.top_k)
        return [(doc, score) for doc, score in results]

    def _sparse_search(self, query: str) -> List[tuple]:
        """BM25 关键词检索"""
        if not self.bm25:
            return []
        results = self.bm25.invoke(query)
        return [(doc, 1.0) for doc in results]

    def _rrf_fusion(
        self,
        dense: List[tuple],
        sparse: List[tuple],
        k: int = 60,
    ) -> List[dict]:
        """
        Reciprocal Rank Fusion
        score = Σ 1/(k + rank_i)
        """
        scores: dict[str, float] = {}
        doc_map: dict[str, object] = {}

        for rank, (doc, _) in enumerate(dense):
            key = doc.page_content[:100]
            scores[key]  = scores.get(key, 0) + 1 / (k + rank + 1)
            doc_map[key] = doc

        for rank, (doc, _) in enumerate(sparse):
            key = doc.page_content[:100]
            scores[key]  = scores.get(key, 0) + 1 / (k + rank + 1)
            doc_map[key] = doc

        sorted_keys = sorted(scores, key=lambda x: scores[x], reverse=True)
        return [
            {"content": doc_map[k].page_content, "metadata": doc_map[k].metadata, "score": scores[k]}
            for k in sorted_keys
        ]

    def _metadata_filter(self, docs: List[dict], query_type: str) -> List[dict]:
        """按 query_type 元数据过滤，优先返回匹配项"""
        matched   = [d for d in docs if d["metadata"].get("query_type") == query_type]
        unmatched = [d for d in docs if d["metadata"].get("query_type") != query_type]
        return matched + unmatched

    def _rerank(self, query: str, docs: List[dict]) -> List[dict]:
        """Cross-Encoder 重排序"""
        if not self.reranker or not docs:
            return docs

        pairs  = [(query, d["content"]) for d in docs]
        scores = self.reranker.compute_score(pairs)

        if not isinstance(scores, list):
            scores = [scores]

        for doc, score in zip(docs, scores):
            doc["rerank_score"] = float(score)

        return sorted(docs, key=lambda x: x.get("rerank_score", 0), reverse=True)
