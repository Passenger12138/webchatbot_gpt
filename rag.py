"""
高级 RAG：长文档分块 + 向量检索，仅注入与问题最相关的片段。
可选依赖：sentence-transformers, faiss-cpu。未安装或未设置 ENABLE_RAG 时不启用。
ENABLE_RAG 仅从命令行/进程环境读取，不读 .env（.env 仅用于 qwen API 密钥）。
启动示例：ENABLE_RAG=1 uvicorn main:app --host 0.0.0.0 --port 8000
"""
import os

# 仅从进程环境读取（命令行传入），不从 .env 读取
_ENABLE_RAG_RAW = os.environ.get("ENABLE_RAG", "").strip().lower()
ENABLE_RAG = _ENABLE_RAG_RAW in ("1", "true", "yes")

# 当 ENABLE_RAG=1 但依赖缺失时，保存错误信息供 get_status() 返回
_rag_error: str | None = None

_embedding_model = None
_session_indexes: dict = {}  # session_id -> (faiss.IndexFlatL2, list[{ "text", "filename" }])
RAG_CHUNK_SIZE = 800
RAG_CHUNK_OVERLAP = 100
RAG_TOP_K = 5
EMBEDDING_MODEL = "/data/code/haobang.geng/code/vibe_code/topic2/models/all-MiniLM-L6-v2"


def _import_optional():
    """延迟导入可选依赖。失败时返回 (None, None, None) 并设置 _rag_error（当 ENABLE_RAG=1 时）。"""
    global _rag_error
    try:
        import numpy as np
        from sentence_transformers import SentenceTransformer
        import faiss
        _rag_error = None
        return np, SentenceTransformer, faiss
    except ImportError as e:
        if ENABLE_RAG:
            _rag_error = (
                "RAG 已启用(ENABLE_RAG=1)，但缺少可选依赖。请安装："
                " pip install sentence-transformers faiss-cpu"
                f" （原始错误: {e}）"
            )
        else:
            _rag_error = None
        return None, None, None


def get_status() -> dict:
    """
    返回 RAG 状态，便于在未正确配置时显示错误。
    返回 {"enabled": bool, "available": bool, "error": str | None}。
    - enabled: 是否通过环境变量开启了 RAG
    - available: 是否真正可用（依赖已安装且无错误）
    - error: 不可用时的错误说明（如依赖未安装）
    """
    if not ENABLE_RAG:
        return {"enabled": False, "available": False, "error": None}
    np, st, faiss = _import_optional()
    if np is not None and st is not None and faiss is not None:
        return {"enabled": True, "available": True, "error": None}
    return {"enabled": True, "available": False, "error": _rag_error}


def is_available() -> bool:
    """RAG 是否可用（环境变量开启且依赖已安装、无错误）。"""
    return get_status()["available"]


def _ensure_available():
    """在需要实际执行 RAG 时调用，若已启用但不可用则抛出明确错误。"""
    status = get_status()
    if status["enabled"] and not status["available"] and status["error"]:
        raise RuntimeError(status["error"])


def chunk_text_rag(text: str, chunk_size: int = RAG_CHUNK_SIZE, overlap: int = RAG_CHUNK_OVERLAP) -> list[str]:
    """按字符分块，带重叠。500~1000 字符/块。"""
    if not text or chunk_size <= 0:
        return [text] if text else []
    step = max(1, chunk_size - overlap)
    chunks = []
    start = 0
    while start < len(text):
        chunks.append(text[start : start + chunk_size])
        start += step
    return chunks


def _embed(texts: list[str]):
    """将文本列表转为 embedding 矩阵。"""
    model = _get_embedding_model()
    if model is None or not texts:
        return None
    import numpy as np
    arr = model.encode(texts, convert_to_numpy=True)
    return arr.astype("float32")


def _get_embedding_model():
    global _embedding_model
    if _embedding_model is not None:
        return _embedding_model
    _, SentenceTransformer, _ = _import_optional()
    if SentenceTransformer is None:
        return None
    _embedding_model = SentenceTransformer(EMBEDDING_MODEL)
    return _embedding_model


def build_session_index(session_id: str, get_docs_fn) -> bool:
    """
    根据会话当前文档重建 FAISS 索引。
    get_docs_fn(session_id) -> list[{ "filename", "content" }]。
    成功返回 True；若 RAG 已启用但不可用会抛出 RuntimeError。
    """
    if not ENABLE_RAG:
        return False
    _ensure_available()
    np, _, faiss = _import_optional()
    if np is None or faiss is None:
        return False
    docs = get_docs_fn(session_id)
    if not docs:
        _session_indexes.pop(session_id, None)
        return False
    all_chunks = []
    for d in docs:
        for c in chunk_text_rag(d["content"]):
            all_chunks.append({"text": c, "filename": d["filename"]})
    if not all_chunks:
        _session_indexes.pop(session_id, None)
        return False
    texts = [x["text"] for x in all_chunks]
    vectors = _embed(texts)
    if vectors is None or len(vectors) == 0:
        return False
    dim = vectors.shape[1]
    index = faiss.IndexFlatL2(dim)
    index.add(vectors)
    _session_indexes[session_id] = (index, all_chunks)
    return True


def add_document(session_id: str, get_docs_fn) -> bool:
    """
    上传后调用：根据会话当前全部文档重建索引。
    若 ENABLE_RAG=1 但依赖未安装，会抛出 RuntimeError 并附带安装提示。
    """
    if not ENABLE_RAG:
        return False
    _ensure_available()
    return build_session_index(session_id, get_docs_fn)


def rebuild_session(session_id: str, get_docs_fn) -> bool:
    """删除文档后调用：根据剩余文档重建索引。若已启用但不可用会抛出 RuntimeError。"""
    if not ENABLE_RAG:
        return False
    _ensure_available()
    return build_session_index(session_id, get_docs_fn)


def retrieve(session_id: str, query: str, top_k: int = RAG_TOP_K) -> list[dict]:
    """
    检索与 query 最相关的 top_k 个片段。
    返回 [{"text": "...", "filename": "..."}, ...]。无索引或未启用时返回 []。
    若 ENABLE_RAG=1 且调用了检索但依赖不可用，会抛出 RuntimeError。
    """
    if not ENABLE_RAG or not query or not query.strip():
        return []
    if session_id not in _session_indexes:
        return []
    _ensure_available()
    index, chunks = _session_indexes[session_id]
    if not chunks:
        return []
    q_vec = _embed([query.strip()])
    if q_vec is None:
        return []
    k = min(top_k, len(chunks))
    distances, indices = index.search(q_vec, k)
    out = []
    for idx in indices[0]:
        if 0 <= idx < len(chunks):
            out.append({"text": chunks[idx]["text"], "filename": chunks[idx]["filename"]})
    return out
