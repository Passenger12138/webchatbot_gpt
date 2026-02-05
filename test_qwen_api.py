"""
最简单测试：用 OpenAI SDK 调用阿里云 DashScope 兼容接口（qwen-flash-character）。
API Key 从项目根目录 .env 读取，支持：
  DASHSCOPE_API_KEY=sk-xxx
或 .env 仅一行 sk-xxx（自动当作 key）
"""
import os
from pathlib import Path

from dotenv import load_dotenv

# 加载项目根目录 .env
load_dotenv(Path(__file__).parent / ".env")

api_key = os.getenv("DASHSCOPE_API_KEY")
if not api_key and Path(__file__).parent.joinpath(".env").exists():
    with open(Path(__file__).parent / ".env") as f:
        line = (f.read() or "").strip()
        if line.startswith("sk-"):
            api_key = line

if not api_key:
    print("请配置 .env：DASHSCOPE_API_KEY=sk-xxx 或文件内仅一行 sk-xxx")
    exit(1)

from openai import OpenAI

client = OpenAI(
    api_key=api_key,
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
)

print("调用 qwen-flash-character ...")
completion = client.chat.completions.create(
    model="qwen-flash-character",
    messages=[
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "用一句话介绍你自己。"},
    ],
)
msg = completion.choices[0].message
print("回复:", msg.content)
print("验证通过，API 调用成功。")
