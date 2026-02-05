# 🤖 AI 智能问答系统

> 基于自有文档的智能问答 Demo · 多轮对话 · 文档 RAG · 流式输出 · 语音交互 · 工具调用

支持上传 **txt / md / pdf** 后基于文档回答，对话历史持久化，并支持**流式输出**、**暗黑模式**、**语音输入/朗读**与 **Agent 工具调用**。详细开发阶段见 [DEVELOPMENT_STEPS.md](DEVELOPMENT_STEPS.md)。

---

## ✨ 支持功能概览

| 类型       | 功能               | 说明 |
|------------|--------------------|------|
| 核心       | 多轮对话           | 按会话维护上下文，携带历史消息调用 LLM，支持连续追问。 |
| 核心       | 文件上传与文档问答 | 上传 txt / md / pdf，解析后与会话绑定，回答时注入 prompt。 |
| 核心       | 对话历史持久化     | SQLite 存储会话与消息，侧边栏历史列表可点击加载。 |
| 前端与体验 | 单页界面           | 对话区、侧栏会话列表、已上传文件缩略图（可删）、健康检查状态。 |
| 前端与体验 | 流式输出           | AI 回复逐字/逐句 SSE 流式返回，打字机效果。 |
| 前端与体验 | 主题切换（暗黑模式）| 光/暗模式切换，LocalStorage 持久化。 |
| 文档增强   | 高级 RAG（可选）   | 长文档分块 + 向量检索，仅注入与问题最相关的 top-k 片段。 |
| 多模态     | 语音输入/输出      | 麦克风语音识别（中文）→ 填充输入框；音量按钮朗读最后一条 AI 回复。 |
| 工具       | 工具调用           | web_search（网页搜索）、calculator（计算器），前端勾选后自动调用并标注来源。 |

---

## 📖 功能说明

- **多轮对话**：按会话维护上下文，请求时携带历史消息调用 LLM，支持连续追问。
- **文件上传与文档问答**：支持上传 txt / md / pdf；解析后与会话绑定，回答时将文档内容注入 prompt，基于文档内容回答。

  ![上传文档问答](imgs/上传文档问答.png)

- **对话历史持久化**：会话与消息保存在后端（SQLite 或内存回退）；侧边栏展示历史列表，点击加载并继续对话。
- **流式输出**：非工具模式下使用 `/chat/stream`，AI 回复以 SSE 逐段返回，前端打字机效果显示。

  | 流式输出效果（开始） | 流式输出效果（进行中） |
  |---------------------|------------------------|
  | ![流式输出1](imgs/流式输出1.png) | ![流式输出2](imgs/流式输出2.png) |

- **主题切换**：支持光亮/暗黑模式，跟随系统或手动切换，选择保存到 LocalStorage。
- **语音输入/输出**：麦克风使用 Web Speech API 语音识别（中文），结果填充输入框；音量按钮朗读最后一条 AI 回复，支持停止朗读。

  ![语音输入输出](imgs/语音输入输出.png)
- **工具调用**：web_search（网页搜索）、calculator（数学计算）。前端勾选「使用工具（搜索/计算）」后走 `POST /chat`，AI 可自动调用并整合结果，回复下方标注来源；开发时可查看工具调用流程步骤。

---

## 🔧 工具调用（Tool Calling）

- **支持工具**：`web_search(query)` 用于实时/百科类问题（当前使用 DuckDuckGo 即时答案 API，无需 key）；`calculator(expression)` 用于数学算式求值（仅允许数字与 + - * / . ( )，安全求值）。
- **使用方式**：前端勾选「使用工具（搜索/计算）」后发送消息，请求走 `POST /chat`；若模型返回 tool_calls 则后端执行工具、将结果注入 prompt 并再次调用模型，返回最终回复与 `tools_used`，前端可显示「来源：网页搜索、计算器」。
- **支持的模型**：需支持 OpenAI 兼容的 function calling（如当前使用的 **通义千问 qwen3-max-2026-01-23**）。其他支持 tool_calls 的模型（如 DeepSeek、Gemini 等）在配置相应 base_url 与 API 后也可使用。

![Agent 工具调用](imgs/agent调用.png)

---

## 🌐 浏览器兼容性

- **推荐 Chrome 或 Edge**：语音输入（SpeechRecognition）与语音朗读（SpeechSynthesis）在上述浏览器中支持最好。
- 其他浏览器可能不支持语音识别或需 HTTPS；不支持时麦克风/音量按钮不显示，不影响文本问答。

---

## 📁 项目结构

```
topic2/
├── main.py              # FastAPI 入口：/health, /chat, /sessions, /sessions/{id}/messages, /sessions/{id}/files
├── db.py                 # 持久化：sessions / messages / session_docs（SQLite，失败时回退内存）
├── llm.py                # LLM 调用封装（阿里云 DashScope，qwen3-max-2026-01-23，上下文 262K token）
├── rag.py                # 高级 RAG（可选）：分块 + sentence-transformers + FAISS 向量检索
├── tools.py              # 工具调用：web_search、calculator（供 LLM function calling）
├── file_parser.py        # 文档解析：txt/md 直接解码，pdf 用 pdfplumber
├── frontend/
│   └── index.html        # 单页前端（Vue 3 CDN）：对话区、侧栏历史、上传、文件缩略图
├── tests/                # 单元测试
│   ├── conftest.py       # mock llm.chat_with_tools
│   ├── test_main.py      # API：health, chat, sessions, upload, files
│   ├── test_db.py        # db 会话/消息/文档
│   └── test_file_parser.py
├── imgs/                # 作业需求的过程截图
├── requirements.txt      # Python 依赖（后端 + pytest）
├── .env.example          # 环境变量示例（API Key、可选 CHAT_DB_PATH）
├── pytest.ini
├── PRD.md
└── DEVELOPMENT_STEPS.md

```

- **前端**：无 Node 构建，无 `package.json`；由后端提供静态 `frontend/index.html`，与 API 同源。

---

## 🚀 从零开始运行

### 1. 环境与依赖

- Python 3.10+
- 在项目根目录执行：

```bash
pip install -r requirements.txt
```

### 2. API Key 配置（必选）

使用 **阿里云百炼 / DashScope** 兼容接口（模型 `qwen3-max-2026-01-23`，上下文 262,144 token，最大输入 258,048、输出 65,536），需配置 API Key：

- 在项目根目录复制示例并编辑：
  ```bash
  cp .env.example .env
  ```
- 在 `.env` 中二选一：
  - **推荐**：`DASHSCOPE_API_KEY=sk-你的key`
  - 或文件内仅一行：`sk-你的key`（以 `sk-` 开头即可）

Key 获取与模型说明见 [阿里云模型服务](https://help.aliyun.com/zh/model-studio/)。

### 3. 启动服务

```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```

- 若使用 `--reload` 时出现 **OS file watch limit reached**，可去掉 `--reload` 参数（改代码后需手动重启）。
- 若项目目录在 **NFS** 且出现 SQLite **disk I/O error**，可先设置数据库到本地盘再启动：
  ```bash
  export CHAT_DB_PATH=/tmp/chat.db
  uvicorn main:app --host 0.0.0.0 --port 8000
  ```

### 4. 访问

- 浏览器打开：**http://127.0.0.1:8000/**
- 页面会请求 `/health` 并显示后端状态；可新建会话、上传文档、多轮提问、在侧栏点击历史加载。

---

## 📄 文件问答策略

- **多文件拼接**：会话下已上传的多个文档在每次 `/chat` 时**按顺序拼接**后注入 system prompt。拼接时用明确分隔符标明出处，格式示例：
  - `--- 文件1：《a.txt》 ---` + 内容
  - `--- 文件2：《b.md》 ---` + 内容  
  模型可基于「文件1」「文件2」回答时引用来源。
- **启用 RAG 时**：长文档先分块（约 800 字符/块、重叠 100），按问题做向量检索，**只注入与当前问题最相关的 top-k 片段**（见下文「高级 RAG」），不再对长文本做随机选取。
- **未启用 RAG 时（fallback）**：单文件若超过 **16,000 字符**（`DOC_CHUNK_CHARS`），会先按该长度分块，每次请求时**只取其中一块**（随机选取）与 prompt 拼接，其余块不注入；短于该长度的文件整篇注入。多文件则每文件按上述规则取一段后按顺序拼接。
- **总长度上限**：注入的文档总字符数受 **300,000 字符**（`MAX_DOC_CHARS`）限制；超出时在末尾截断并标注「后续内容已截断」。历史消息最多保留最近 **100 条**（约 50 轮）。
- **小结**：RAG 开 → 检索相关片段注入；RAG 关 → 多文件按顺序、超长单文件分块后随机选一块 + 总长截断。

---

## 📚 高级 RAG（可选）

启用后，长文档会先**分块**（约 800 字符/块、重叠 100），用 **sentence-transformers/all-MiniLM-L6-v2** 生成向量，按会话用 **FAISS** 建本地索引；提问时**只注入与问题最相关的 top-5 片段**，不再使用「超长单文件随机选一块」的方式，准确率与 token 利用更可控。未启用 RAG 或检索无结果时，自动回退为「全文本 / 超长单文件分块随机选一块 + 总长截断」策略。

![RAG 系统验证](imgs/RAG系统验证.png)

- **启用方式**：
  1. 安装可选依赖：`pip install sentence-transformers faiss-cpu`
  2. 启动时从命令行传入：`ENABLE_RAG=1 uvicorn main:app --host 0.0.0.0 --port 8000`（不从 .env 读取）
  3. 启动服务后上传文档，即会为该会话构建索引；上传接口返回 `rag_enabled: true` 时前端可提示「已启用智能检索」
- **索引**：仅存于内存（或进程内），不写入 SQLite；删除文档后会按会话重建索引。
- **约束**：sentence-transformers、faiss-cpu 为可选依赖，不安装则 RAG 不生效，不影响基础文档问答。

---

## ✅ 单元测试与覆盖率

在项目根目录执行：

```bash
pytest
```

- 测试目录：`tests/`；`llm.chat_with_tools` 已 mock，不请求真实 API。
- **需要覆盖率报告时**（若遇 `disk I/O error`，可将 coverage 数据写到临时目录）：
  ```bash
  COVERAGE_FILE=/tmp/.coverage pytest --cov=main --cov=db --cov=file_parser --cov=llm --cov-report=term-missing
  ```
- 目标覆盖率 ≥ 50%。

---

## 📦 依赖文件说明

- **requirements.txt**：后端与测试依赖（FastAPI、uvicorn、pydantic、pypdf、pdfplumber、openai、python-dotenv、pytest、pytest-cov、httpx）；RAG 为可选：`sentence-transformers`、`faiss-cpu`，见上文「高级 RAG」。
- **前端**：无 `package.json`，仅静态 HTML + Vue CDN，由后端统一提供。

---

## 📸 过程截图

| 功能 | 截图 |
|------|------|
| 上传文档问答 | ![上传文档问答](imgs/上传文档问答.png) |
| 流式输出（1） | ![流式输出1](imgs/流式输出1.png) |
| 流式输出（2） | ![流式输出2](imgs/流式输出2.png) |
| 语音输入/输出 | ![语音输入输出](imgs/语音输入输出.png) |
| Agent 工具调用 | ![agent调用](imgs/agent调用.png) |
| RAG 系统验证 | ![RAG系统验证](imgs/RAG系统验证.png) |

更多过程截图保存在 `imgs/` 目录。
