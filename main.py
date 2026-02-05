"""
AI 文档问答系统 - 后端入口。
运行方式（在项目根目录）：uvicorn main:app --reload
"""
import json
import random
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel

import db
import llm
import file_parser
import tools

try:
    import rag
except Exception:
    rag = None

app = FastAPI(title="AI 文档问答系统", version="0.1.0")

# 启动时初始化 SQLite 表
@app.on_event("startup")
def startup():
    db.init_db()


class ChatRequest(BaseModel):
    session_id: str
    user_message: str


class ChatResponse(BaseModel):
    ai_message: str
    tools_used: list[str] = []  # 本轮使用的工具名，如 ["web_search", "calculator"]
    steps: list[dict] = []  # 工具调用流程步骤，便于前端展示：model/tool_result

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 前端静态文件（可选：若通过同一服务访问前端）
frontend_path = Path(__file__).parent / "frontend"
if frontend_path.exists():
    app.mount("/static", StaticFiles(directory=frontend_path), name="static")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    """避免浏览器请求 favicon 时返回 404。"""
    return Response(status_code=204)


@app.get("/health")
def health():
    """健康检查，返回 JSON：{"status":"ok"}。"""
    return {"status": "ok"}


@app.get("/rag/status")
def rag_status():
    """返回 RAG 状态：enabled、available、error。未正确配置时 error 为安装提示。"""
    if rag is None:
        return {"enabled": False, "available": False, "error": "rag 模块未加载"}
    return rag.get_status()


# 模型 qwen3-max-2026-01-23：上下文 262,144 token，最大输入 258,048，最大输出 65,536
# 按约 1.5 字符/token 预留空间，文档+历史+用户不超 258K token
MAX_DOC_CHARS = 300_000   # 注入 prompt 的文档总字符上限（约 20 万 token）
MAX_HISTORY_MESSAGES = 100  # 最多保留最近 N 条历史消息（约 50 轮）
DOC_CHUNK_CHARS = 16_000   # 单文件超过此长度则分块，随机选一段送入模型


def _chunk_text(text: str, chunk_size: int) -> list[str]:
    """将文本按 chunk_size 字符切分为若干块（最后一块可不足 chunk_size）。"""
    if not text or chunk_size <= 0:
        return [text] if text else []
    chunks = []
    start = 0
    while start < len(text):
        chunks.append(text[start : start + chunk_size])
        start += chunk_size
    return chunks


def _pick_one_chunk(content: str, chunk_size: int) -> str:
    """超长文档分块后随机选取一段；短文档原样返回。用于控制上下文长度并增加随机性。"""
    if len(content) <= chunk_size:
        return content
    chunks = _chunk_text(content, chunk_size)
    return random.choice(chunks)


def _build_system_with_docs(sid: str, user_message: str | None = None) -> str:
    """
    若有会话文档，将文档内容注入 system 提示。
    - RAG 开启且有关联索引时：按 user_message 检索 top-k 相关片段注入。
    - 否则（fallback）：全文本/分块随机选一段 + 多文件拼接，总长不超过 MAX_DOC_CHARS。
    """
    base = "You are a helpful assistant. 请用简洁、友好的方式回答用户。"
    docs = db.get_session_docs(sid)
    if not docs:
        return base

    # RAG：仅注入与当前问题最相关的片段
    if user_message and rag is not None and rag.is_available():
        chunks = rag.retrieve(sid, user_message, top_k=rag.RAG_TOP_K)
        if chunks:
            parts = ["以下为与用户问题最相关的文档片段，请严格基于这些内容回答；若片段中无相关内容可说明并简要回答。\n"]
            total = 0
            for i, c in enumerate(chunks, start=1):
                text = f"--- 片段{i}（来自《{c['filename']}》） ---\n{c['text']}\n"
                if total + len(text) > MAX_DOC_CHARS:
                    text = text[: MAX_DOC_CHARS - total] + "\n\n[后续已截断]"
                    parts.append(text)
                    break
                parts.append(text)
                total += len(text)
            return base + "\n\n" + "\n".join(parts)
        # 检索无结果时走 fallback
    # Fallback：全文本/分块随机 + 多文件拼接
    parts = ["以下为用户上传的文档内容，请严格基于这些内容回答用户问题；若文档中无相关内容可说明并简要回答。\n"]
    total = 0
    for i, d in enumerate(docs, start=1):
        segment_content = _pick_one_chunk(d["content"], DOC_CHUNK_CHARS)
        text = f"--- 文件{i}：《{d['filename']}》 ---\n{segment_content}\n"
        if total + len(text) > MAX_DOC_CHARS:
            text = text[: MAX_DOC_CHARS - total] + "\n\n[后续内容已截断]"
            parts.append(text)
            break
        parts.append(text)
        total += len(text)
    return base + "\n\n" + "\n".join(parts)


def _build_messages(sid: str, user_message: str) -> list[dict]:
    """拼装 system + 历史 + 当前用户消息，供 /chat 与 /chat/stream 复用。"""
    db.ensure_session(sid, user_message[:50] or "新会话")
    history = db.get_messages(sid)
    system_content = _build_system_with_docs(sid, user_message)
    messages = [{"role": "system", "content": system_content}]
    for m in history[-MAX_HISTORY_MESSAGES:]:
        messages.append({"role": m["role"], "content": m["content"]})
    messages.append({"role": "user", "content": user_message})
    return messages


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    """
    多轮对话接口（支持工具调用：web_search、calculator）。
    请求体：session_id, user_message。若模型返回 tool_calls 则执行工具并再次调用，返回最终 ai_message 与 tools_used。
    """
    messages = _build_messages(req.session_id, req.user_message)
    ai_message, tools_used, steps = llm.chat_with_tools(messages, tools.TOOLS_SCHEMA, tools.run_tool)
    db.add_message(req.session_id, "user", req.user_message)
    db.add_message(req.session_id, "assistant", ai_message)
    return ChatResponse(ai_message=ai_message, tools_used=tools_used, steps=steps)


@app.post("/chat/stream")
def chat_stream(req: ChatRequest):
    """
    流式对话接口：SSE 逐段返回 AI 回复，前端可做打字机效果。
    请求体同 /chat。返回 text/event-stream，每行 data: {"content": "片段"}。
    流结束后会持久化 user + assistant 消息。
    """
    sid = req.session_id
    user_message = req.user_message
    messages = _build_messages(sid, user_message)

    def event_stream():
        full_content = []
        try:
            for piece in llm.chat_stream(messages):
                full_content.append(piece)
                yield f"data: {json.dumps({'content': piece}, ensure_ascii=False)}\n\n"
        finally:
            full = "".join(full_content)
            db.add_message(sid, "user", user_message)
            db.add_message(sid, "assistant", full)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/sessions/{session_id}/files")
def upload_session_files(session_id: str, files: list[UploadFile] = File(...)):
    """
    上传一个或多个文件到指定会话。支持 txt / md / pdf。
    解析后与会话绑定，后续 /chat 会将文档内容注入 prompt。
    """
    if not files:
        raise HTTPException(status_code=400, detail="请选择至少一个文件")
    uploaded = []
    errors = []
    for f in files:
        if not f.filename:
            errors.append("存在无文件名的项")
            continue
        try:
            raw = f.file.read()
            text = file_parser.parse_file(f.filename, raw)
            db.ensure_session(session_id, f"上传：{f.filename}")
            db.add_session_doc(session_id, f.filename, text)
            uploaded.append(f.filename)
        except ValueError as e:
            errors.append(f"{f.filename}: {e}")
    if not uploaded and errors:
        raise HTTPException(status_code=400, detail="; ".join(errors))
    rag_enabled = False
    rag_error = None
    if uploaded and rag is not None:
        try:
            rag_enabled = rag.add_document(session_id, db.get_session_docs)
        except RuntimeError as e:
            rag_error = str(e)
        if rag_error is None and not rag_enabled:
            status = rag.get_status()
            if status.get("error"):
                rag_error = status["error"]
    return {"uploaded": uploaded, "errors": errors if errors else None, "rag_enabled": rag_enabled, "rag_error": rag_error}


@app.get("/sessions/{session_id}/files")
def list_session_files(session_id: str):
    """返回该会话下已上传的文件名列表（仅文件名，用于前端缩略图展示）。"""
    names = db.get_session_doc_names(session_id)
    return {"files": [{"filename": n} for n in names]}


@app.delete("/sessions/{session_id}/files")
def delete_session_file(session_id: str, filename: str):
    """从该会话中移除指定文件名的文档。"""
    if not filename:
        raise HTTPException(status_code=400, detail="缺少 filename 参数")
    if not db.delete_session_doc(session_id, filename):
        raise HTTPException(status_code=404, detail="未找到该文件")
    rag_error = None
    if rag is not None and rag.get_status().get("enabled"):
        try:
            rag.rebuild_session(session_id, db.get_session_docs)
        except RuntimeError as e:
            rag_error = str(e)
    return {"ok": True, "rag_error": rag_error}


@app.get("/sessions")
def list_sessions():
    """返回所有历史会话列表。"""
    return db.list_sessions()


@app.get("/sessions/{session_id}/messages")
def get_session_messages(session_id: str):
    """返回该会话的所有消息。"""
    msgs = db.get_messages(session_id)
    return {"session_id": session_id, "messages": msgs}


@app.get("/")
def index():
    """返回前端单页，便于同源访问 /health。"""
    index_file = frontend_path / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": "Frontend not found. Put index.html in frontend/."}
