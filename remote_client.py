import asyncio
import os
from langchain_mcp_adapters.client import MultiServerMCPClient

SERVERS = {
    "deepwiki":{
        "transport": "streamable_http",
        "url": "https://mcp.deepwiki.com/mcp",
    }
}

async def main() -> None:
    client = MultiServerMCPClient(SERVERS)

    tools = await client.get_tools()
    for t in tools:
        print(f"- {t.name:24} {t.description.splitlines()[0][:56]}")

    # ---- 下面把工具交给 agent，由模型自己决定调哪个 ----
    from langchain.agents import create_agent
    from langchain_openai import ChatOpenAI

    model = ChatOpenAI(
        model="doubao-seed-2-1-lite-260915",
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        api_key=os.environ["DOUBAO_API_KEY1"],
        temperature=0,
    )
    agent = create_agent(
        model,
        tools=tools, # 工具放在了这里 ⬅
        system_prompt="你可以使用外挂工具。需要精确时间时必须调用工具，不要自己猜。",
    )

    print(await tools[0].ainvoke({"question": "create_agent 是什么？", "repoName": "langchain-ai/langchain"}))

    GOAL = "在langchain-ai/langchain中，create_agent 是什么？它底层依赖哪个包？"
    result = await agent.ainvoke({"messages": [{"role": "user", "content": GOAL}]})
    # for msg in result["messages"]:
    #     for call in getattr(msg, "tool_calls", None) or []:
    #         print(f"[模型决定调用] {call['name']}({call['args']})")
    print(f"\n=== 答 ===\n{result['messages'][-1].content}")

if __name__ == "__main__":
    # 异步并发运行
    asyncio.run(main())