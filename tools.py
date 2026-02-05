"""
工具调用：web_search、calculator。供 LLM function calling 使用。
纯手写逻辑，无 LangChain 等框架。
"""
import json
import re
from datetime import datetime

# OpenAI/DashScope 格式的工具定义
TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "在互联网上搜索信息。当用户询问实时信息、新闻、天气、百科等需要联网查询的内容时调用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "搜索关键词或问句"}
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "calculator",
            "description": "计算数学表达式的结果。当用户询问数学计算、算式求值时调用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {"type": "string", "description": "数学表达式，如 2+2*3、100/5"}
                },
                "required": ["expression"]
            }
        }
    }
]


def _is_date_time_query(q: str) -> bool:
    """判断是否为「今天几号/星期几」等日期时间类问题，这类问题用服务器时间即可回答。"""
    if not q:
        return False
    t = q.replace(" ", "")
    keywords = ("今天", "现在", "当前", "日期", "星期几", "几号", "星期", "几月", "哪一天", "什么时候")
    return any(k in t for k in keywords)


def _current_datetime_text() -> str:
    """返回当前服务器日期时间的中文描述，供日期/星期类问题使用。"""
    now = datetime.now()
    weekdays = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")
    wd = weekdays[now.weekday()]
    return f"{now.year}年{now.month}月{now.day}日 {wd} {now.hour}时{now.minute}分"


def web_search(query: str) -> str:
    """
    网页搜索。对「今天几号/星期几」等日期时间类问题，若 DDG 无结果则补充服务器当前时间，确保能回答。
    """
    query = (query or "").strip()
    if not query:
        return "搜索关键词为空。"
    need_date_fallback = _is_date_time_query(query)
    result = ""
    try:
        import httpx
        url = "https://api.duckduckgo.com/"
        with httpx.Client(timeout=5.0) as client:
            r = client.get(url, params={"q": query, "format": "json"})
            r.raise_for_status()
            data = r.json()
        abstract = (data.get("AbstractText") or "").strip()
        if abstract:
            result = f"【{query}】{abstract}"
        else:
            related = data.get("RelatedTopics") or []
            if related and isinstance(related[0], dict) and "Text" in related[0]:
                result = f"【{query}】{related[0]['Text']}"
        if not result and need_date_fallback:
            result = f"【当前日期时间】{_current_datetime_text()}。请根据上述日期直接回答用户。"
        if not result:
            result = f"（根据「{query}」的检索暂无摘要。）"
            if need_date_fallback:
                result += f"\n\n【当前日期时间】{_current_datetime_text()}。请根据上述日期直接回答用户。"
            else:
                result += " 请基于已知知识简要回答或说明无法获取实时结果。"
    except Exception as e:
        result = f"（根据「{query}」的搜索：当前环境无法访问搜索接口（{type(e).__name__}）。）"
        if need_date_fallback:
            result += f"\n\n【当前日期时间】{_current_datetime_text()}。请根据上述日期直接回答用户。"
        else:
            result += " 请基于已知知识回答或说明需联网查询。"
    return result


def calculator(expression: str) -> str:
    """
    安全计算数学表达式。仅允许数字与 + - * / . ( ) 及空格。
    """
    expression = (expression or "").strip()
    if not expression:
        return "表达式为空。"
    allowed = re.match(r"^[\d\s+\-*/.()]+$", expression)
    if not allowed:
        return "仅支持数字与 + - * / . ( )，请勿输入其它字符。"
    try:
        # 禁止 __import__、exec 等，仅做算术
        result = eval(expression)
        if isinstance(result, float) and result == int(result):
            result = int(result)
        return str(result)
    except Exception as e:
        return f"计算错误：{type(e).__name__} - {e}"


def run_tool(name: str, arguments: str) -> str:
    """根据工具名和 JSON 参数字符串执行工具，返回结果文本。"""
    if name == "web_search":
        try:
            args = json.loads(arguments) if isinstance(arguments, str) else arguments
            return web_search(args.get("query", ""))
        except Exception as e:
            return f"参数解析失败：{e}"
    if name == "calculator":
        try:
            args = json.loads(arguments) if isinstance(arguments, str) else arguments
            return calculator(args.get("expression", ""))
        except Exception as e:
            return f"参数解析失败：{e}"
    return f"未知工具：{name}"
