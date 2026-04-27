"""
config/settings.py  —  集中管理所有配置
"""
import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    # LLM
    DEEPSEEK_API_KEY:  str = os.getenv("DEEPSEEK_API_KEY", "")
    DEEPSEEK_BASE_URL: str = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
    DEEPSEEK_MODEL:    str = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

    # DB
    DB_HOST:     str = os.getenv("DB_HOST", "localhost")
    DB_PORT:     int = int(os.getenv("DB_PORT", 3306))
    DB_USER:     str = os.getenv("DB_USER", "root")
    DB_PASSWORD: str = os.getenv("DB_PASSWORD", "")
    DB_NAME:     str = os.getenv("DB_NAME", "ecommerce_db")

    # Vector Store
    VECTOR_STORE:      str = os.getenv("VECTOR_STORE", "faiss")
    VECTOR_STORE_PATH: str = os.getenv("VECTOR_STORE_PATH", "./data/vectorstore")
    EMBEDDING_MODEL:   str = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-zh-v1.5")
    RERANKER_MODEL:    str = os.getenv("RERANKER_MODEL", "BAAI/bge-reranker-base")

    # RAG
    TOP_K_RETRIEVAL: int = int(os.getenv("TOP_K_RETRIEVAL", 10))
    TOP_K_RERANK:    int = int(os.getenv("TOP_K_RERANK", 3))
    CHUNK_SIZE:      int = int(os.getenv("CHUNK_SIZE", 512))

    # Server
    API_HOST: str = os.getenv("API_HOST", "0.0.0.0")
    API_PORT: int = int(os.getenv("API_PORT", 8080))


settings = Settings()
