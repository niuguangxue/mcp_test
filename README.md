# MCP 学习示例

从零手写 MCP（Model Context Protocol）客户端，再用 `langchain-mcp-adapters` 把 MCP 工具接进
LangChain agent。两种写法放在一起对照，能看清协议层到底做了什么、框架层帮你省掉了什么。

## 目录

```
mcp_test/
├── server.py         MCP 服务器（mcp 2.x 写法，MCPServer），提供两个工具
├── client.py         MCP 客户端（mcp 2.x 写法，手写四步协议），连本地 server.py
├── remote_client.py  用 MultiServerMCPClient 连 DeepWiki 远程服务器 + create_agent
└── .venv/            指向 ../langchain_test/.venv（共享环境）
```

> `remote_client.py` 这个文件名是历史沿用。它最早是手写的 2.x 远程客户端，
> 现在已经换成 LangChain 适配器版本，内容以文件里的代码为准。

## 环境现状（重要）

`.venv` 里当前是 **mcp 1.30.0**，不是最新版。原因是 `langchain-mcp-adapters 0.3.2`
把依赖硬锁在 `mcp<2.0.0`，它内部 import 了 `mcp.server.fastmcp`——这个模块在 mcp 2.x 里
已改名为 `mcpserver`，所以适配器物理上跑不了 2.x。

两个版本**装不进同一个环境**。为了让三个文件共用一套环境，全部统一到了 1.x：

| 文件 | 写法 | 能跑吗 |
|---|---|---|
| `server.py` | mcp 1.x（`FastMCP`） | 能 |
| `client.py` | mcp 1.x（`ClientSession` + 驼峰字段） | 能 |
| `remote_client.py` | mcp 1.x + langchain-mcp-adapters | 能 |

`server.py` / `client.py` 原本是 2.x 写法（`MCPServer` + 下划线字段），为了统一已经改回 1.x，
2.x 版本在 git 历史里翻得回来：`git log --oneline -- server.py`。

要试 2.x 请单开一个 venv 装 `mcp==2.3.0`，别在当前环境里来回切——来回切是这套坑里最费时间的部分。

## 跑法

```bash
cd /Users/aniu/Documents/doubao/ai/mcp_test

# 本地 stdio：不用手动起服务器，客户端自己拉子进程
.venv/bin/python client.py

# 远程 HTTP + LangChain agent：最后一步要模型额度
export DOUBAO_API_KEY1=你的密钥
.venv/bin/python remote_client.py
```

`client.py` 的实际输出：

```
=== 已连接：time-server v1.30.0 ===
协议版本：2025-11-25
服务端说明：提供当前时间查询。timezone 参数用 IANA 名称，例如 Asia/Shanghai。

=== 共 2 个工具 ===
- get_current_time
    描述：获取指定时区的当前时间。
    参数：{"properties": {"timezone": {"default": "Asia/Shanghai", ...}}, "type": "object"}
- get_unix_timestamp

=== 调用 get_current_time ===
  Asia/Shanghai      -> 2026-12-16 20:21:40 CST 星期三
  America/New_York   -> 2026-12-16 07:21:40 EST 星期三
  Europe/London      -> 2026-12-16 12:21:40 GMT 星期三
  UTC                -> 2026-12-16 12:21:40 UTC 星期三

=== 传错时区，看错误怎么返回 ===
  isError=False  -> 无效的时区名：北京（要用 IANA 名称，如 Asia/Shanghai）
```

两个细节值得注意：

- **`v1.30.0` 不是你写的版本号**。1.x 的 `FastMCP` 构造函数没有 `version` 参数，
  所以 `serverInfo.version` 回落到 SDK 自己的版本。2.x 的 `MCPServer` 可以显式传 `version="1.0.0"`。
- **传错时区时 `isError=False`**。因为工具函数是 `return` 一句错误提示，而不是抛异常。
  MCP 只在工具真的抛异常时才把 `isError` 置 true。想让模型知道"这是失败"，就 `raise`。

`remote_client.py` 会先列出 DeepWiki 的 3 个工具，然后分成两条路验证：
直接调一次工具（不经过模型），和交给 `create_agent` 让模型自己决定调什么。

## MCP 到底在做什么

它是一套约定，让「模型」和「工具提供方」用同一种方式对话。三个角色：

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

## 三种传输怎么选

| 传输 | 导入 | 场景 |
|---|---|---|
| stdio | `mcp.client.stdio.stdio_client` | 本地工具、自己写服务器 |
| Streamable HTTP | `mcp.client.streamable_http.streamable_http_client` | 远程服务、要过防火墙 |
| SSE | `mcp.client.sse.sse_client` | 旧版远程协议，新项目别用 |

## 三种客户端写法

同一个「连服务器、拿工具、调工具」，三种抽象层级。

### 一、手写协议（`client.py`）

```python
async with stdio_client(StdioServerParameters(command=..., args=[...])) as (read, write):
    async with ClientSession(read, write) as session:
        await session.initialize()
        tools = await session.list_tools()
        result = await session.call_tool("get_current_time", {"timezone": "Asia/Shanghai"})
```

好处是彻底看得见协议长什么样；坏处是每接一个服务器就要重写一遍。

### 二、`mcp.Client`（mcp 2.x 才有，当前环境不可用）

官方把前两步封进了构造函数，一个类吃所有传输：

```python
from mcp import Client

async with Client("https://mcp.deepwiki.com/mcp") as c:        # 给 URL → Streamable HTTP
    ...
async with Client(StdioServerParameters(command=..., args=[...])) as c:   # 给参数 → 子进程
    ...
async with Client(server) as c:                                 # 给 server 对象 → 进程内直连
    ...
```

第三种最特别：直接把自己写的 `MCPServer` 对象传进去，不启子进程、不开端口，
协议交互照走一遍。写测试非常好用。

### 三、`MultiServerMCPClient`（`remote_client.py`，当前环境可用）

`langchain-mcp-adapters` 把 MCP 工具翻译成 LangChain 工具，一个字典管住任意多个服务器：

```python
client = MultiServerMCPClient({
    "deepwiki": {"transport": "streamable_http", "url": "https://mcp.deepwiki.com/mcp"},
    # 想连本地就再加一条：
    # "time": {"transport": "stdio", "command": sys.executable, "args": ["server_fastmcp.py"]},
})

tools = await client.get_tools()       # list[BaseTool]，和 @tool 造出来的一样
agent = create_agent(model, tools)     # 直接丢给 agent
```

实测能拿到：

```
- ask_wiki_question      Ask any question about a GitHub repository's codebase
- read_wiki_contents     View documentation about a GitHub repository.
- read_wiki_structure    Get a list of documentation topics for a GitHub repository.
```

**三个容易踩的点：**

1. **`get_tools()` 是异步的**，忘了 `await` 不会报错，只会得到一个 coroutine 对象，
   然后在垃圾回收时冒一句 `RuntimeWarning: coroutine ... was never awaited`。
2. **`get_tools()` 是汇总，不是逐服务器。** 想只拿某一家的，传 `server_name="time"`。
   两家有重名工具时，构造时加 `tool_name_prefix=True`，名字会变成 `server__tool`。
3. **工具返回的是内容块列表**，不是字符串：
   `[{'type': 'text', 'text': '2026-12-16 16:58:51 CST', 'id': 'lc_...'}]`，
   取纯文本要 `[0]["text"]`。手写版里的 `r.content[0].text` 是同一个东西换了个形状。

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

## 1.x 和 2.x 的差异

| | 1.x | 2.x |
|---|---|---|
| 服务器类 | `from mcp.server.fastmcp import FastMCP` | `from mcp.server.mcpserver import MCPServer` |
| 服务器版本号 | 无此参数，回落到 SDK 版本 | `MCPServer(name=, version=, instructions=)` |
| 高层客户端 | 无 | `from mcp import Client`（一个类吃所有传输） |
| 远程客户端函数 | `streamablehttp_client` | `streamable_http_client`（多了两个下划线） |
| 握手结果 | `init.serverInfo` / `init.protocolVersion` | `init.server_info` / `init.protocol_version` |
| 工具 schema 字段 | `t.inputSchema` | `t.input_schema` |
| 调用结果字段 | `result.isError` | `result.is_error` |

**命名风格整体从驼峰改成了下划线**，这是迁移时最容易漏的地方——漏改不报错，
只有在用到那个属性时才抛 `AttributeError`，而且要等程序跑起来才知道。

本项目三个文件统一用 1.x（见上面「环境现状」）。看到网上用 `MCPServer` 的代码，
要 `pip install "mcp==2.3.0"` 才能跑。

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

`command` 必须是绝对路径，host 不会继承你的 shell 环境。这份配置现在可以直接用——
`server.py` 已经是 1.x 写法，和 `.venv` 版本一致。

## 踩过的坑

- **模型返回 429**。豆包报 `reached the set usage limit ... model service has been paused`，
  是账号的「安心体验模式」把 50 万免费 token 用完了，不是代码问题。
  到方舟控制台的**开通管理**页（`console.volcengine.com/ark/region:cn-beijing/models`）
  看状态列和免费推理额度列，需要继续用就关掉该模式。
  注意：那一列显示的额度可能有小时级延迟，看状态列和 API 报错更准。
- **`ModuleNotFoundError: No module named 'langchain_mcp_adapters'`**。
  多数时候不是没装，而是激活了别的项目的 `.venv`——提示符都显示 `(.venv)`，看不出来。
  用 `which python3` 确认，最稳的是直接用 `.venv/bin/python` 而不激活。
- **`pip install langchain-mcp-adapters` 会悄悄降级 mcp**。这是它 `mcp<2.0.0` 的约束导致的，
  装之前想清楚要不要保住 2.x。

## 可以继续玩的方向

1. 加一个工具查世界城市列表，模型就能自己决定要不要先查城市名
2. 在 `MultiServerMCPClient` 里同时挂本地服务器和 DeepWiki，看两家工具有没有冲突
3. 换成 `streamable_http` 传输，客户端和服务器分两台机器
4. 把 `get_current_time` 里的 `return "无效的时区名"` 改成 `raise ValueError(...)`，
   观察 `isError` 从 `False` 变成 `True`，以及接进 agent 后模型的反应有什么不同