"""
调用阿里云 DashScope 兼容接口（OpenAI SDK），模型 qwen3-max-2026-01-23。
上下文 262,144 token，最大输入 258,048，最大输出 65,536。
API Key 从项目根目录 .env 读取：DASHSCOPE_API_KEY=sk-xxx 或文件内仅一行 sk-xxx。
"""
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

_ROOT = Path(__file__).parent
load_dotenv(_ROOT / ".env")

_api_key = os.getenv("DASHSCOPE_API_KEY")
if not _api_key and (_ROOT / ".env").exists():
    try:
        with open(_ROOT / ".env") as f:
            line = (f.read() or "").strip()
            if line.startswith("sk-"):
                _api_key = line
    except Exception:
        pass

_client = None
MODEL = "qwen3-max-2026-01-23"
BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
# 模型上下文：262,144 token，最大输入 258,048，最大输出 65,536


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        if not _api_key:
            raise RuntimeError("未配置 API Key：请在 .env 中设置 DASHSCOPE_API_KEY=sk-xxx 或仅一行 sk-xxx")
        _client = OpenAI(api_key=_api_key, base_url=BASE_URL)
    return _client


def chat(messages: list[dict]) -> str:
    """
    调用 LLM。messages 为 [{"role":"user"|"assistant"|"system","content":"..."}, ...]。
    返回 assistant 的 content；若失败则抛出或返回错误信息。
    """
    if not messages:
        return "请发送内容。"
    try:
        client = _get_client()
        completion = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": m["role"], "content": m["content"]} for m in messages],
        )
        msg = completion.choices[0].message
        return (msg.content or "").strip() or "（无回复内容）"
    except Exception as e:
        return f"[调用失败] {type(e).__name__}: {str(e)}"


def chat_stream(messages: list[dict]):
    """
    流式调用 LLM，逐 chunk 产出 content 片段。
    messages 格式同 chat()。产出为 str 片段；若失败则产出一条错误信息字符串。
    """
    if not messages:
        yield "请发送内容。"
        return
    try:
        client = _get_client()
        completion = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": m["role"], "content": m["content"]} for m in messages],
            stream=True,
            stream_options={"include_usage": True},
        )
        for chunk in completion:
            if chunk.choices and len(chunk.choices) > 0:
                delta = chunk.choices[0].delta
                if getattr(delta, "content", None):
                    yield delta.content
    except Exception as e:
        yield f"[调用失败] {type(e).__name__}: {str(e)}"


def chat_with_tools(messages: list[dict], tools_schema: list, run_tool_fn, max_rounds: int = 5) -> tuple[str, list[str], list[dict]]:
    """
    带工具调用的对话：若模型返回 tool_calls 则执行工具并再次调用，直到得到最终回复。
    messages: 同 chat()，仅含 role/content。
    tools_schema: OpenAI 格式的 tools 列表。
    run_tool_fn(name: str, arguments: str) -> str。
    返回 (最终回复文本, 使用过的工具名列表, 流程步骤列表)。
    步骤格式：{"type": "model", "round": N, "content": "...", "tool_calls": [...]} 或
            {"type": "tool_result", "tool_name": str, "arguments": str, "result": str}。
    """
    if not messages:
        return "请发送内容。", [], []
    api_messages = [{"role": m["role"], "content": m.get("content") or ""} for m in messages]
    tools_used = []
    steps: list[dict] = []
    round_count = 0
    while round_count < max_rounds:
        round_count += 1
        try:
            client = _get_client()
            kwargs = {"model": MODEL, "messages": api_messages, "tools": tools_schema, "tool_choice": "auto"}
            completion = client.chat.completions.create(**kwargs)
        except Exception as e:
            return f"[调用失败] {type(e).__name__}: {str(e)}", tools_used, steps
        msg = completion.choices[0].message
        tool_calls = getattr(msg, "tool_calls", None) or []
        tool_calls_list = []
        for tc in tool_calls:
            fn = getattr(tc, "function", None) or {}
            name = (fn.get("name") if isinstance(fn, dict) else getattr(fn, "name", "")) or ""
            args = (fn.get("arguments") if isinstance(fn, dict) else getattr(fn, "arguments", "")) or "{}"
            tool_calls_list.append({"name": name, "arguments": args})
        steps.append({
            "type": "model",
            "round": round_count,
            "content": (msg.content or "").strip(),
            "tool_calls": tool_calls_list,
        })
        if not tool_calls:
            content = (msg.content or "").strip() or "（无回复内容）"
            return content, tools_used, steps
        # 构造 assistant 消息（含 tool_calls）
        assistant_msg = {"role": "assistant", "content": msg.content or "", "tool_calls": []}
        for tc in tool_calls:
            tid = getattr(tc, "id", "") or ""
            fn = getattr(tc, "function", None) or {}
            name = (fn.get("name") if isinstance(fn, dict) else getattr(fn, "name", "")) or ""
            args = (fn.get("arguments") if isinstance(fn, dict) else getattr(fn, "arguments", "")) or "{}"
            assistant_msg["tool_calls"].append({
                "id": tid,
                "type": "function",
                "function": {"name": name, "arguments": args}
            })
        api_messages.append(assistant_msg)
        for tc in assistant_msg["tool_calls"]:
            name = tc["function"]["name"]
            args = tc["function"]["arguments"]
            tools_used.append(name)
            result = run_tool_fn(name, args)
            steps.append({"type": "tool_result", "tool_name": name, "arguments": args, "result": result})
            api_messages.append({"role": "tool", "tool_call_id": tc["id"], "content": result})
    return "（工具调用轮次已达上限，请简化问题后重试。）", tools_used, steps
