# 小学资料查询 MCP

一句话查找可领取的小学资料。接入豆包后，直接发资料名称，例如「五年级上册人教版数学期末卷，带答案」，即可查询已登记的网盘分享。

## 本地跑通

需要 Python 3.11 或更新版本。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python server.py
```

服务地址为 `http://127.0.0.1:8765/mcp`，传输方式为 Streamable HTTP。默认搜索在线资料目录。示例文件用于说明自有目录的格式。

工具 `search_materials` 接收一个名称字符串。

```json
{"name":"五年级上册人教版数学期末卷，带答案"}
```

## 使用自己的资料目录

1. 选择已确认可对外分享的资料，填写百度网盘、夸克网盘或阿里云盘的标准分享地址。每个合集可复用一个链接，具体位置填分享页内的相对目录 `folder`。
2. 按 `catalog.example.json` 的字段在工作目录之外建立真实 JSON 文件。确认链接可打开后填 `approved: true`、`status: "active"` 和 `verified_on: "YYYY-MM-DD"`。临时链接有已知到期日时填 `expires_on`。失效后将 `status` 改为 `expired`。
3. 使用 `MATERIAL_CATALOG=/path/to/private-catalog.json .venv/bin/python server.py` 启动。服务每次查询重新读取目录，更新时可写到临时文件再替换。工具只返回资料名称、适用条件、公开分享地址、分享页目录、提取码和核验日期。搜索同时查询在线资料索引。夸克分享通过文件列表检查，返回待核验状态时需再核对。

## 接入豆包

- **豆包里让别人直接问资料**。用豆包开放平台创建插件，部署一个豆包可访问的 HTTPS `/mcp`，在插件的 `mcp.json` 配置连接，并复用 `doubao/skills/primary-materials/SKILL.md`。要在插件市场给其他用户安装，走平台发布及审核流程。企业内部使用可按平台文档设置可见范围。 [豆包插件官方文档](https://open.doubao.com/document/plugin-docs-center/getting-started/what-is-plugin)
- **在自己的应用调用豆包模型**。使用火山方舟 Responses API 的远程 MCP，`server_url` 填同一个 HTTPS `/mcp`，允许工具设为 `search_materials`。若使用本项目的可选静态 Bearer 鉴权，把 `MATERIAL_MCP_TOKEN` 保存在服务环境中，并在方舟的 MCP `headers.Authorization` 配置同一秘密。ISV 插件如需用户授权，需按开放平台要求另行接入 OAuth DCR。 [火山方舟远程 MCP 文档](https://docs.volcengine.com/docs/ark/mcp-remote-mcp?lang=zh)

方舟请求里的 `tools` 可以从这段开始，域名换成自己的部署地址。

```json
[
  {
    "type": "mcp",
    "server_label": "primary_materials",
    "server_url": "https://materials.example.invalid/mcp",
    "allowed_tools": { "tool_names": ["search_materials"] }
  }
]
```

服务默认仅监听本机。部署时由 HTTPS 反向代理转发到本机服务，设置 `MATERIAL_MCP_PUBLIC_HOST` 为对外域名并保留原始 Host。公开访问时应仅挂载拟对外提供的目录。仓库只放代码、示例目录和接入说明，真实目录文件与凭据由运营方保管。
