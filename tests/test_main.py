"""main 应用 API 单元测试：/health, /chat, 会话历史，文件上传与列表/删除。"""
import io
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_chat_single_turn():
    sid = "test-chat-1"
    r = client.post(
        "/chat",
        json={"session_id": sid, "user_message": "你好"},
    )
    assert r.status_code == 200
    data = r.json()
    assert "ai_message" in data
    assert data["ai_message"] == "测试回复"
    assert "tools_used" in data
    assert isinstance(data["tools_used"], list)


def test_chat_multi_turn_and_history():
    sid = "test-chat-history"
    client.post("/chat", json={"session_id": sid, "user_message": "第一句"})
    client.post("/chat", json={"session_id": sid, "user_message": "第二句"})
    r = client.get(f"/sessions/{sid}/messages")
    assert r.status_code == 200
    msgs = r.json()["messages"]
    assert len(msgs) >= 4  # user, assistant, user, assistant
    assert msgs[0]["role"] == "user" and msgs[0]["content"] == "第一句"
    assert msgs[1]["role"] == "assistant"


def test_sessions_list():
    r = client.get("/sessions")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_upload_file_txt():
    sid = "test-upload-session"
    f = io.BytesIO(b"hello world")
    r = client.post(
        f"/sessions/{sid}/files",
        files={"files": ("test.txt", f, "text/plain")},
    )
    assert r.status_code == 200
    data = r.json()
    assert "uploaded" in data
    assert "test.txt" in data["uploaded"]


def test_list_session_files():
    sid = "test-list-files"
    f = io.BytesIO(b"content")
    client.post(f"/sessions/{sid}/files", files={"files": ("a.txt", f, "text/plain")})
    r = client.get(f"/sessions/{sid}/files")
    assert r.status_code == 200
    assert r.json()["files"] == [{"filename": "a.txt"}]


def test_delete_session_file():
    sid = "test-delete-file"
    f = io.BytesIO(b"x")
    client.post(f"/sessions/{sid}/files", files={"files": ("del.txt", f, "text/plain")})
    r = client.delete(f"/sessions/{sid}/files?filename=del.txt")
    assert r.status_code == 200
    r2 = client.get(f"/sessions/{sid}/files")
    assert r2.json()["files"] == []


def test_delete_session_file_missing():
    r = client.delete("/sessions/some-id/files?filename=nonexistent.txt")
    assert r.status_code == 404


def test_upload_unsupported_type():
    sid = "test-upload-unsupported"
    f = io.BytesIO(b"fake image")
    r = client.post(
        f"/sessions/{sid}/files",
        files={"files": ("image.jpg", f, "image/jpeg")},
    )
    assert r.status_code == 400
    assert "不支持" in r.json().get("detail", "")
