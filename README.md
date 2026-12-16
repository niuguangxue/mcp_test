# 最小 MCP 客户端

一个能真正跑起来的 MCP（Model Context Protocol）示例：客户端通过 stdio 把服务器拉起来，
列出工具，逐个调用。

## 目录

```
mcp_test/
├── server.py            MCP 服务器（2.x / stdio）
├── client.py            MCP 客户端（2.x / stdio），连接本地 server.py
├── remote_client.py     MCP 客户端（2.x / HTTP），连公开的 DeepWiki 服务器
├── adapter_demo/
│   ├── server_fastmcp.py   同一个服务器，改成 1.x 写法（FastMCP）
│   └── langchain_client.py 用 MultiServerMCPClient 把工具接进 LangChain agent
└── .venv/               指向 ../langchain_test/.venv
```

> **当前 `.venv` 里是 mcp 1.30.0**，不是 2.3.0——`langchain-mcp-adapters` 强制 `mcp<2.0.0`，
> 安装它时 pip 把 2.3.0 卸了。所以 `server.py` / `client.py` / `remote_client.py`（2.x 写法）
> 目前跑不了，要跑先 `pip install "mcp==2.3.0"`，但那样 adapter 又会坏。两者不能共存。

## 跑

```bash
cd /Users/aniu/Documents/doubao/ai/mcp_test
.venv/bin/python client.py
```

实际输出：

```
=== 已连接：time-server v1.0.0 ===
协议版本：2025-11-25

=== 共 2 个工具 ===
- get_current_time
    参数：{"properties": {"timezone": {"default": "Asia/Shanghai", "type": "string"}}, ...}
- get_unix_timestamp

=== 调用 get_current_time ===
  Asia/Shanghai      -> 2026-12-16 16:38:14 CST 星期三
  America/New_York   -> 2026-12-16 03:38:14 EST 星期三
  Europe/London      -> 2026-12-16 08:38:14 GMT 星期三
```

## MCP 到底在做什么

它是一套约定，让「模型」和「工具提供方」用同一种方式对话。角色有三个：

- **Host**：宿主程序，比如 Claude Desktop、各种 IDE 插件。它运行模型。
- **Client**：`client.py` 扮演的角色，负责连服务器、转发调用。
- **Server**：`server.py`，真正干活的一方。

一次完整交互只有四步，全在 `client.py` 里：

| 步骤 | 代码 | 作用 |
|---|---|---|
| 1 | `stdio_client(params)` | 启动 server 子进程，拿到读写流 |
| 2 | `session.initialize()` | 握手，交换协议版本和能力 |
| 3 | `session.list_tools()` | 问对方有哪些工具、参数长什么样 |
| 4 | `session.call_tool(name, args)` | 点名调用，拿回结果 |

**传输层可换**。这里用 stdio（子进程管道），MCP 还支持 SSE 和 Streamable HTTP，
换掉 `stdio_client` 那一行即可，上面四步一字不改。

## 连接远程服务器

`remote_client.py` 连的是 DeepWiki（`https://mcp.deepwiki.com/mcp`），公开、免密钥，
可以用它查任意 GitHub 仓库的文档。

```bash
.venv/bin/python remote_client.py
.venv/bin/python remote_client.py --ask    # 额外问一个需要服务端跑 AI 的问题，慢
```

代码上和 `client.py` 只差传输那一行：

```python
# client.py       本地子进程
from mcp.client.stdio import stdio_client
async with stdio_client(StdioServerParameters(command=..., args=[...])) as (read, write):

# remote_client.py  远程 URL
from mcp.client.streamable_http import streamable_http_client
async with streamable_http_client("https://mcp.deepwiki.com/mcp") as (read, write):
```

**后面的 `ClientSession(read, write)`、`initialize`、`list_tools`、`call_tool` 一个字都没改。**
这就是协议的价值：服务器跑在谁的机器上、用什么语言写，对调用方透明。

实测拿到的工具清单：

```
- ask_wiki_question      Ask any question about a GitHub repository's codebase
- read_wiki_contents     View documentation about a GitHub repository.
- read_wiki_structure    Get a list of documentation topics for a GitHub repository.
```

调用 `read_wiki_structure` 返回的是该仓库的文档目录树（1912 字符），
`ask_wiki_question` 则是服务端拿 AI 现场生成答案——**注意算力花在服务器那边，不是你的机器**。

## 三种传输怎么选

| 传输 | 导入 | 场景 |
|---|---|---|
| stdio | `mcp.client.stdio.stdio_client` | 本地工具、自己写服务器 |
| Streamable HTTP | `mcp.client.streamable_http.streamable_http_client` | 远程服务、要过防火墙 |
| SSE | `mcp.client.sse.sse_client` | 旧版远程协议，新项目别用 |

## 用 MultiServerMCPClient 接进 LangChain

前面三个文件都是手写协议。真做应用时没必要手写——`langchain-mcp-adapters`
把 MCP 工具翻译成 LangChain 工具，一个字典就能管住任意多个服务器：

```python
from langchain_mcp_adapters.client import MultiServerMCPClient

client = MultiServerMCPClient({
    "time": {                                  # 本地子进程
        "transport": "stdio",
        "command": sys.executable,
        "args": ["server_fastmcp.py"],
    },
    "deepwiki": {                              # 远程 HTTP
        "transport": "streamable_http",
        "url": "https://mcp.deepwiki.com/mcp",
    },
})

tools = await client.get_tools()      # list[BaseTool]，和 @tool 造出来的一样
agent = create_agent(model, tools)    # 直接丢给 agent
```

```bash
.venv/bin/python adapter_demo/langchain_client.py --tools   # 只验证工具链路，不需要密钥
.venv/bin/python adapter_demo/langchain_client.py           # 跑 agent，需要 DOUBAO_API_KEY
```

实测输出（2 个服务器汇总成 5 个工具）：

```
=== 2 个服务器 → 5 个 LangChain 工具 ===
- get_current_time        查询指定时区的当前时间。
- get_unix_timestamp      获取当前的 Unix 时间戳（秒）。
- ask_wiki_question       Ask any question about a GitHub repository's codebase
- read_wiki_contents      View documentation about a GitHub repository.
- read_wiki_structure     Get a list of documentation topics for a GitHub repo
```

**三个容易踩的点：**

1. **`get_tools()` 是汇总，不是逐服务器。** 想只拿某个服务器的工具，传 `server_name="time"`。
2. **工具名冲突**。两个服务器都有 `search` 时，构造时传 `tool_name_prefix=True`，名字会变成 `server__tool` 形式。
3. **工具返回的是内容块列表**，不是一个字符串：
   `[{'type': 'text', 'text': '2026-12-16 16:58:51 CST', 'id': 'lc_...'}]`。
   想拿纯文本要取 `[0]["text"]`——手写客户端时我们就是 `r.content[0].text`，同一个东西换了个形状。

**和手写版的定位差异：**

| | 手写 `client.py` | `MultiServerMCPClient` |
|---|---|---|
| 适合 | 理解协议、调试服务器 | 实际做应用 |
| 服务器数量 | 一个客户端对一个服务器 | 一个对象管 N 个 |
| 产出 | `CallToolResult` 原始结果 | `list[BaseTool]`，可直接给 agent |
| 生命周期 | 自己管 `async with` | `get_tools()` 内部开关会话 |

## 关键点：工具是怎么被发现的

服务器端只写了普通 Python 函数加一个装饰器：

```python
@server.tool()
def get_current_time(timezone: str = "Asia/Shanghai") -> str:
    """获取指定时区的当前时间。"""
```

客户端拿到的却是完整的 JSON Schema：

```json
{"properties": {"timezone": {"default": "Asia/Shanghai", "title": "Timezone", "type": "string"}},
 "type": "object"}
```

**这就是 MCP 存在的意义**：函数和文档字符串被自动翻译成模型能读的格式。
你不用为每个工具手写一份说明书。这和 LangChain 的 `@tool` 是同一个思路，
区别是 MCP 把它做成了**跨进程、跨语言的协议**——服务器可以是 Python、Node、Go，
只要说这套 JSON-RPC，任何 host 都能用。

## 注意：这是 mcp 2.x，和网上教程不一样

装的是 `mcp 2.3.0`，API 和 1.x 有断层：

| | 1.x | 2.x |
|---|---|---|
| 服务器类 | `from mcp.server.fastmcp import FastMCP` | `from mcp.server.mcpserver import MCPServer` |
| 远程客户端 | `streamablehttp_client` | `streamable_http_client`（加了两个下划线） |
| 握手结果字段 | `init.serverInfo` | `init.server_info` |
| 协议版本字段 | `init.protocolVersion` | `init.protocol_version` |

看到网上用 `FastMCP` 的代码，要么改导入，要么 `pip install "mcp<2"`。

## 接进真实 host

想让 Claude Desktop 之类直接用这个服务器，配置文件里写：

```json
{
  "mcpServers": {
    "time-server": {
      "command": "/Users/aniu/Documents/doubao/ai/mcp_test/.venv/bin/python",
      "args": ["/Users/aniu/Documents/doubao/ai/mcp_test/server.py"]
    }
  }
}
```

`command` 必须是绝对路径，host 不会继承你的 shell 环境。

## 可以继续玩的方向

1. 加一个工具查世界城市列表，模型就能自己决定要不要先查城市名
2. 把 `call_tool` 的结果喂给大模型，让它自己决定调哪个工具——那就是一个 MCP 版的 Agent
3. 换成 `streamable_http` 传输，客户端和服务器分两台机器