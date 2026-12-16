"""client.py · 一个最小的 MCP 客户端

它做的事，就是 MCP 客户端协议的全部四步：
    1. 用 stdio 把 server.py 拉起来，拿到一对读写流
    2. initialize：握手，问对方是谁、支持什么能力
    3. list_tools：问对方有哪些工具（名字 + 描述 + 参数 schema）
    4. call_tool：点名调用某个工具，拿回结果

跑法：
    .venv/bin/python client.py

注意字段命名是 1.x 的驼峰风格（serverInfo / protocolVersion / inputSchema / isError）。
mcp 2.x 全部改成了下划线（server_info / protocol_version / input_schema / is_error），
写代码时这是最容易漏改的地方——改漏了不会报错，只会 AttributeError。
"""
import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

SERVER = Path(__file__).with_name("server.py")


async def main() -> None:
    # 子进程用当前解释器，保证和客户端是同一套环境
    params = StdioServerParameters(command=sys.executable, args=[str(SERVER)])

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            # ---- 第 1 步：握手 ----
            init = await session.initialize()
            info = init.serverInfo
            print(f"=== 已连接：{info.name} v{info.version} ===")
            print(f"协议版本：{init.protocolVersion}")
            print(f"服务端说明：{init.instructions}")

            # ---- 第 2 步：列出工具 ----
            tools = await session.list_tools()
            print(f"\n=== 共 {len(tools.tools)} 个工具 ===")
            for t in tools.tools:
                schema = json.dumps(t.inputSchema, ensure_ascii=False)
                print(f"- {t.name}")
                print(f"    描述：{t.description}")
                print(f"    参数：{schema}")

            # ---- 第 3 步：调用工具 ----
            print("\n=== 调用 get_current_time ===")
            for tz in ["Asia/Shanghai", "America/New_York", "Europe/London", "UTC"]:
                result = await session.call_tool("get_current_time", {"timezone": tz})
                text = result.content[0].text if result.content else "(空)"
                print(f"  {tz:18} -> {text}")

            print("\n=== 不传参数，用服务器的默认值 ===")
            result = await session.call_tool("get_current_time", {})
            print(f"  -> {result.content[0].text}")

            print("\n=== 传错时区，看错误怎么返回 ===")
            result = await session.call_tool("get_current_time", {"timezone": "北京"})
            print(f"  isError={result.isError}  -> {result.content[0].text}")

            print("\n=== 调用另一个工具 ===")
            result = await session.call_tool("get_unix_timestamp", {})
            print(f"  unix 时间戳 -> {result.content[0].text}")


if __name__ == "__main__":
    asyncio.run(main())