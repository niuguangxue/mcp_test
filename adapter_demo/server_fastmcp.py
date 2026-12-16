"""server_fastmcp.py · 1.x 写法的 MCP 服务器

为什么不直接复用上一层的 server.py？
    server.py 用的是 mcp 2.x 的 MCPServer 类。
    langchain-mcp-adapters 把 mcp 锁在 <2.0.0，当前环境是 1.30.0，
    2.x 的类在这里 import 不到。1.x 里这个类叫 FastMCP。

    同一个功能、两种写法，业务代码一模一样，只有类名和导入路径不同：
        mcp 2.x    from mcp.server.mcpserver import MCPServer    -> MCPServer("x")
        mcp 1.x    from mcp.server.fastmcp import FastMCP        -> FastMCP("x")
    @mcp.tool() 装饰器、类型注解生成 schema 这些，两版完全一致。

不用手动启动，langchain_client.py 会把它当子进程拉起来。
"""
from datetime import datetime
from zoneinfo import ZoneInfo

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("time-server")


@mcp.tool()
def get_current_time(timezone: str = "Asia/Shanghai") -> str:
    """查询指定时区的当前时间。

    Args:
        timezone: IANA 时区名，例如 Asia/Shanghai、America/New_York、Europe/London。
    """
    try:
        now = datetime.now(ZoneInfo(timezone))
    except Exception:
        return f"无效的时区名：{timezone}（要用 IANA 名称，如 Asia/Shanghai）"
    return f"{now.strftime('%Y-%m-%d %H:%M:%S %Z')}（{timezone}）"


@mcp.tool()
def get_unix_timestamp() -> int:
    """获取当前的 Unix 时间戳（秒）。"""
    return int(datetime.now().timestamp())


if __name__ == "__main__":
    mcp.run()