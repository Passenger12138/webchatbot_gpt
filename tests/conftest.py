"""pytest 配置：内存 SQLite + mock llm.chat_with_tools。"""
import os
import pytest

os.environ.setdefault("CHAT_DB_PATH", ":memory:")


@pytest.fixture(autouse=True)
def mock_llm_chat_with_tools(monkeypatch):
    """所有测试中将 llm.chat_with_tools 替换为固定返回，不请求真实 LLM。"""
    def fake_chat_with_tools(messages, tools_schema, run_tool_fn, max_rounds=5):
        return "测试回复", [], []
    monkeypatch.setattr("main.llm.chat_with_tools", fake_chat_with_tools)
