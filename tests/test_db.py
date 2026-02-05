"""db 模块单元测试：会话与消息的持久化、会话文档的增删查。"""
import pytest
import db


def test_ensure_session_and_list_sessions():
    sid = "test-session-" + str(id(db))
    db.ensure_session(sid, "测试会话")
    sessions = db.list_sessions()
    assert any(s["id"] == sid for s in sessions)
    assert any(s["title"] == "测试会话" for s in sessions if s["id"] == sid)


def test_add_message_and_get_messages():
    sid = "test-msg-" + str(id(db))
    db.ensure_session(sid, "会话")
    db.add_message(sid, "user", "你好")
    db.add_message(sid, "assistant", "你好呀")
    msgs = db.get_messages(sid)
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user" and msgs[0]["content"] == "你好"
    assert msgs[1]["role"] == "assistant" and msgs[1]["content"] == "你好呀"


def test_add_session_doc_and_get_session_docs():
    sid = "test-doc-" + str(id(db))
    db.ensure_session(sid, "文档会话")
    db.add_session_doc(sid, "a.txt", "文件内容")
    docs = db.get_session_docs(sid)
    assert len(docs) == 1
    assert docs[0]["filename"] == "a.txt" and docs[0]["content"] == "文件内容"


def test_get_session_doc_names():
    sid = "test-names-" + str(id(db))
    db.ensure_session(sid, "x")
    db.add_session_doc(sid, "f1.txt", "c1")
    db.add_session_doc(sid, "f2.md", "c2")
    names = db.get_session_doc_names(sid)
    assert names == ["f1.txt", "f2.md"]


def test_delete_session_doc():
    sid = "test-del-" + str(id(db))
    db.ensure_session(sid, "x")
    db.add_session_doc(sid, "to_delete.txt", "content")
    assert len(db.get_session_doc_names(sid)) == 1
    ok = db.delete_session_doc(sid, "to_delete.txt")
    assert ok is True
    assert len(db.get_session_doc_names(sid)) == 0
    assert db.delete_session_doc(sid, "nonexistent.txt") is False
