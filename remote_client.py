"""remote_client.py · 连接一个远程 MCP 服务器

和 client.py 相比，只换了一件事——传输层：

    client.py         stdio              客户端自己拉子进程
    remote_client.py  Streamable HTTP    连一个 URL

握手、列工具、调工具这三步一模一样。这正是 MCP 的价值：
服务器在哪、用什么语言写的、怎么连，对上层调用完全透明。

这里连的是 DeepWiki（公开、免密钥），它提供查询 GitHub 仓库文档的能力。

跑法：
    .venv/bin/python remote_client.py           # 只查文档结构（快）
    .venv/bin/python remote_client.py --ask     # 额外问一个需要 AI 生成的问题（慢，十几秒到几十秒）
"""
import asyncio
import sys

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

URL = "https://mcp.deepwiki.com/mcp"
REPO = "langchain-ai/langchain"


async def main(ask: bool) -> None:
    # mcp 2.x 的这个函数名是 streamable_http_client（1.x 叫 streamablehttp_client）
    async with streamable_http_client(URL) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            print(f"=== 已连接远程服务器：{init.server_info.name} v{init.server_info.version} ===")
            print(f"地址：{URL}")
            print(f"说明：{(init.instructions or '').splitlines()[0]}\n")

            tools = await session.list_tools()
            print(f"=== 共 {len(tools.tools)} 个工具 ===")
            for t in tools.tools:
                first_line = (t.description or "").splitlines()[0]
                print(f"- {t.name:24} {first_line}")

            print(f"\n=== 调用 read_wiki_structure（仓库 {REPO}）===")
            result = await session.call_tool("read_wiki_structure", {"repoName": REPO})
            text = result.content[0].text if result.content else "(空)"
            print(text[:700])
            print(f"……（完整返回 {len(text)} 字符）")

            if ask:
                print("\n=== 调用 ask_wiki_question（服务端要跑 AI，慢）===")
                result = await session.call_tool("ask_wiki_question", {
                    "repoName": REPO,
                    "question": "create_agent 是什么？它底层依赖哪个包？",
                })
                text = result.content[0].text if result.content else "(空)"
                print(text[:900])

            print(f"\n最后一次调用的 isError = {result.is_error}")


if __name__ == "__main__":
    asyncio.run(main("--ask" in sys.argv))