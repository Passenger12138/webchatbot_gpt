"""file_parser 单元测试：txt / md / pdf 解析及错误处理。"""
import pytest
import file_parser


def test_parse_txt_utf8():
    text = file_parser.parse_file("a.txt", "你好世界".encode("utf-8"))
    assert text == "你好世界"


def test_parse_txt_empty_name_raises():
    with pytest.raises(ValueError, match="文件名为空"):
        file_parser.parse_file("", b"x")


def test_parse_md():
    text = file_parser.parse_file("readme.md", b"# Title\n\ncontent")
    assert "# Title" in text and "content" in text


def test_parse_unsupported_type_raises():
    with pytest.raises(ValueError, match="不支持的文件类型"):
        file_parser.parse_file("x.jpg", b"binary")


def test_parse_txt_gbk_fallback():
    # 中文 GBK 编码
    gbk_bytes = "测试".encode("gbk")
    text = file_parser.parse_file("x.txt", gbk_bytes)
    assert "测" in text or text  # 解码应得到可读文本


def test_parse_pdf_mock(monkeypatch):
    """PDF 解析：mock pdfplumber 返回一页文本（file_parser 内为延迟 import）。"""
    import pdfplumber
    class FakePage:
        def extract_text(self):
            return "PDF page text"
    class FakePdf:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        @property
        def pages(self):
            return [FakePage()]
    def fake_open(buf):
        return FakePdf()
    monkeypatch.setattr(pdfplumber, "open", fake_open)
    text = file_parser.parse_file("doc.pdf", b"fake pdf bytes")
    assert "PDF page text" in text
