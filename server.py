"""server.py · 一个最小的 MCP 服务器，提供一个工具：获取当前时间

说明：这里用的是 mcp 2.x 的 API。1.x 里叫 FastMCP，2.x 改名为 MCPServer，
导入路径为 mcp.server.mcpserver。

一般不用手动启动它 —— client.py 会自己把这个文件拉起来当子进程。
"""
from datetime import datetime, timezone as dt_timezone
from zoneinfo import ZoneInfo

from mcp.server.mcpserver import MCPServer

server = MCPServer(
    name="time-server",
    version="1.0.0",
    instructions="提供当前时间查询。timezone 参数用 IANA 名称，例如 Asia/Shanghai。",
)


@server.tool()
def get_current_time(timezone: str = "Asia/Shanghai") -> str:
    """获取指定时区的当前时间。

    timezone: IANA 时区名，例如 Asia/Shanghai、America/New_York、UTC。
    """
    try:
        tz = ZoneInfo(timezone)
    except Exception:
        return f"无效的时区名：{timezone}（要用 IANA 名称，如 Asia/Shanghai）"

    now = datetime.now(tz)
    week = "一二三四五六日"[now.weekday()]
    return f"{now.strftime('%Y-%m-%d %H:%M:%S')} {now.tzname()} 星期{week}"


@server.tool()
def get_unix_timestamp() -> str:
    """获取当前的 Unix 时间戳（从 1970-01-01 UTC 起算的秒数）。"""
    return str(int(datetime.now(dt_timezone.utc).timestamp()))


if __name__ == "__main__":
    server.run()  # 默认 transport="stdio"，走标准输入输出跟客户端通信