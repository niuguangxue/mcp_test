"""langchain_client.py · 用 MultiServerMCPClient 一次连多个 MCP 服务器

它只干一件事：把 MCP 工具翻译成 LangChain 工具。

    MCP 服务器（stdio / HTTP / SSE / WebSocket）
              ↓  MultiServerMCPClient
    list[BaseTool]   ← 和 @tool 装饰出来的东西没有区别
              ↓
    create_agent(model, tools)

和手写客户端的区别：
    client.py / remote_client.py   自己管连接、握手、会话生命周期
    MultiServerMCPClient          一个 dict 描述所有服务器，其余全托管

跑法：
    .venv/bin/python adapter_demo/langchain_client.py --tools   # 只验证工具链路，不需要模型密钥
    .venv/bin/python adapter_demo/langchain_client.py           # 跑完整 agent，需要 DOUBAO_API_KEY
"""
import asyncio
import os
import sys
from pathlib import Path

from langchain_mcp_adapters.client import MultiServerMCPClient

SERVER = Path(__file__).parent / "server_fastmcp.py"

# 每个键是一个服务器的名字，值描述怎么连它
SERVERS = {
    "time": {                                    # 本地：拉子进程
        "transport": "stdio",
        "command": sys.executable,               # 用当前 venv 的 python
        "args": [str(SERVER)],
    },
    "deepwiki": {                                # 远程：一个 URL
        "transport": "streamable_http",
        "url": "https://mcp.deepwiki.com/mcp",
    },
}

GOAL = "上海现在几点？用中文回答，时间格式为 年-月-日 时:分。"


async def main(run_agent: bool) -> None:
    client = MultiServerMCPClient(SERVERS)

    # 关键一步：两个服务器的工具被汇总成一个列表
    tools = await client.get_tools()
    print(f"=== {len(SERVERS)} 个服务器 → {len(tools)} 个 LangChain 工具 ===")
    for t in tools:
        print(f"- {t.name:24} {t.description.splitlines()[0][:56]}")

    if not run_agent:
        # 不走模型，直接调，验证 MCP 通路真的通了
        picked = {t.name: t for t in tools}["get_current_time"]
        print(f"\n=== 直接调用 {picked.name} ===")
        print(await picked.ainvoke({"timezone": "Asia/Shanghai"}))
        return

    # ---- 下面把工具交给 agent，由模型自己决定调哪个 ----
    from langchain.agents import create_agent
    from langchain_openai import ChatOpenAI

    model = ChatOpenAI(
        model="doubao-seed-2-1-pro-260915",
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        api_key=os.environ["DOUBAO_API_KEY"],
        temperature=0,
    )

    agent = create_agent(
        model,
        tools,
        system_prompt="你可以使用外挂工具。需要精确时间时必须调用工具，不要自己猜。",
    )

    print(f"\n=== 问：{GOAL} ===")
    result = await agent.ainvoke({"messages": [{"role": "user", "content": GOAL}]})

    for msg in result["messages"]:
        for call in getattr(msg, "tool_calls", None) or []:
            print(f"[模型决定调用] {call['name']}({call['args']})")
    print(f"\n=== 答 ===\n{result['messages'][-1].content}")


if __name__ == "__main__":
    asyncio.run(main("--tools" not in sys.argv))