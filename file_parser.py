"""
解析用户上传的文档：txt / md 直接读，PDF 用 pdfplumber 提取文本。
返回纯文本字符串；失败时抛出 ValueError 并附带明确错误信息。
"""
from pathlib import Path


def parse_file(filename: str, content_bytes: bytes) -> str:
    """
    根据文件名后缀解析内容，返回文本。
    - .txt / .md：按 utf-8 解码。
    - .pdf：用 pdfplumber 提取文本。
    不支持的类型或解析失败时抛出 ValueError。
    """
    name = (filename or "").strip().lower()
    if not name:
        raise ValueError("文件名为空")

    if name.endswith(".txt") or name.endswith(".md"):
        try:
            return content_bytes.decode("utf-8")
        except UnicodeDecodeError as e:
            try:
                return content_bytes.decode("gbk")
            except Exception:
                raise ValueError(f"文本编码错误（非 UTF-8/GBK）: {e}") from e

    if name.endswith(".pdf"):
        try:
            import pdfplumber
        except ImportError:
            raise ValueError("PDF 解析需要安装 pdfplumber：pip install pdfplumber")
        try:
            import io
            text_parts = []
            with pdfplumber.open(io.BytesIO(content_bytes)) as pdf:
                for page in pdf.pages:
                    t = page.extract_text()
                    if t:
                        text_parts.append(t)
            return "\n\n".join(text_parts) if text_parts else ""
        except Exception as e:
            raise ValueError(f"PDF 解析失败: {e}") from e

    raise ValueError(f"不支持的文件类型，仅支持 .txt / .md / .pdf，当前: {Path(filename).suffix or '(无后缀)'}")
