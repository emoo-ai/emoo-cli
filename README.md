# emoo-cli

EMOO 开放平台命令行工具，覆盖鉴权、通讯录、数据搜索/聚合、对话、消息推送、工作项/待办、个人快捷方式、EMOO Base、Agent/角色/权限、知识库文件等全部 OpenAPI 接口。

> **v0.3.1** 统一由 [emoo-ai/emoo-cli](https://github.com/emoo-ai/emoo-cli) 维护。修复切换账号时复用旧令牌或查询缓存的问题，隐藏认证信息，补齐 Base 写入命令的 `--dry-run` 预览。
>
> **v0.3.0 (2026-10-17)**：知识图谱 v2 + 聚合意图管线。KM 改用 `/data` 精确采样并发现文档字段（含 `明细.*.金额` 嵌套列），`skill pipeline intent` 自动识别合计/平均/最高/排名/趋势/数量等统计意图并生成 `aggregate` 步骤，`skill pipeline search` 可直接执行聚合，支持 `--fallback` 回退文档搜索。旧版 KM 缓存会因 `schema_version` 不匹配自动重建。
>
> **v0.2.0 (2026-10-17)**：同步远端 73 个 API 操作。新增 `todo`、`shortcut`、`data aggregate`、`message batch/status/status-query`、`file register/permission/extract`、`chat agent-send`、`contact/role batch-get`、`role members-list`、Agent `data_auth`。`src/commands/endpoints.json` 改由 `scripts/sync_api_docs.py` 自动生成。

## 安装

```bash
# 方式一：pip 从 GitHub 直接安装
pip install git+https://github.com/emoo-ai/emoo-cli.git

# 方式二：克隆后安装
git clone https://github.com/emoo-ai/emoo-cli.git
cd emoo-cli
pip install .

# 方式三：开发模式（改源码即时生效）
pip install -e .
```

需要 Python 3.10 及以上版本。安装时会自动获取 click、requests、rich 和 PyYAML。

从旧版或个人仓库迁移时，请在原 Python 环境中升级。已有的 `~/.emoo/config.json` 可以继续使用。升级后用 `emoo auth status` 核对工作区，脚本请勿从状态输出中提取密钥。

```bash
python -m pip install --upgrade git+https://github.com/emoo-ai/emoo-cli.git
emoo --version
emoo auth status
```

## 快速开始

```bash
# 方式一：API Key 登录（推荐，无需 --user-id）
emoo auth login --api-key <your-api-key>

# 方式二：OAuth2 登录（需 --user-id）
emoo auth login --client-id <your-client-id> --client-secret <your-client-secret>

# 搜索数据
emoo data search -k "关键词"

# 发送对话
emoo chat send -q "你好"

# 查看认证状态
emoo auth status
```

## 架构：三层命令模型

EMOO CLI 借鉴 Lark CLI 架构，采用三层命令模型 + Agent 原生契约：

```
L3 透传:  emoo api GET/POST/PUT/DELETE /v1/...      一条命令覆盖 100% API
L2 生成:  emoo data search / chat send / ...         结构化命令，与端点 1:1
L1 快捷:  emoo skill run <name> / pipeline           智能默认值、MD 驱动
```

| 层 | 谁写 | 覆盖 | 价值 |
|---|:---:|:---:|------|
| L3 `api` | 自动生成 | 100% API | 无需等待封装，第一天即可用 |
| L2 域命令 | 手写 | 73 端点 | 结构化、参数校验、Rich 表格 |
| L1 skill | 用户 + 手写 | 高频场景 | 智能默认值、CSV 导出、Claude Code 集成 |

### Agent 原生契约

- **stdout 数据，stderr 提示** — `--json` 模式下绝不混合
- **结构化错误** — 每条错误带 `hint` 字段告诉 Agent 怎么修
- **`emoo schema`** — 先查再调，不猜字段
- **`--dry-run`** — 副作用命令可预览不执行

---

### L3 透传: `emoo api`

通用 API 透传命令，覆盖全部 EMOO 端点。使用现有鉴权链，无需单独配置。

```bash
# GET 请求
emoo api GET /v1/apps
emoo api GET "/v1/app/{ws_app_key}/doc-groups?page_size=10"

# POST 请求 (JSON body)
emoo api POST /v1/search -d '{"keyword":"test","page_size":5,"current_page":1}'

# 从文件读取 body
emoo api POST /v1/search -d ./search-body.json

# 从 stdin 读取 body
echo '{"keyword":"test","page_size":5,"current_page":1}' | emoo api POST /v1/search -d -

# Dry-run 预览 (不执行)
emoo api POST /v1/chat/messages -d '{"query":"hi"}' --dry-run

# JSON 输出
emoo --json api GET /v1/apps | jq '.data[].title'
```

### Schema 自省: `emoo schema`

给 Agent "先查再调、不猜字段"的命令。列出所有端点或查看指定端点的参数、请求体、响应、权限。

```bash
# 列出所有端点
emoo schema list

# 查看端点详情
emoo schema data.search          # 参数、Body、响应字段、过滤条件
emoo schema chat.send            # Body 参数、认证要求
emoo schema search               # 模糊匹配（search → data.search）

# JSON 输出
emoo --json schema data.search   # 机器可读，Agent 可编程消费
```

### --dry-run

带有 `--dry-run` 选项的命令只预览请求，不提交写入。Base 的记录、表和列操作可离线预览。按表名查找权限策略或更新策略时，仍会读取表信息或当前权限。

```bash
emoo chat send -q "你好" --dry-run
emoo message push -t normal -c "通知" --from-title "test" --dry-run
emoo --json base record-create --table-name "订单" --records '[{"订单号":"A001"}]' --dry-run
emoo api POST /v1/data/records -d '{"table_name":"t","records":[]}' --dry-run
```

---

## 认证机制

支持两种认证方式：

### API Key（推荐）

```bash
emoo auth login --api-key emoo_xxx
```

- API Key 直接作为 Bearer Token，无需 Emoo-User-Id
- 适合服务端调用、脚本自动化
- 无过期时间，无需续期

### OAuth2

- **首次登录**：`emoo auth login` 将 client_id/client_secret 保存到 `~/.emoo/config.json`，同时获取 access_token（有效期 2 小时）
- **自动续期**：每次 API 调用前检查 token，过期前 60 秒自动用保存的凭证刷新
- **无效 token 恢复**：如果 token 意外失效，下次调用时自动重新登录
- **无需手动管理**：只要登录过一次，后续所有命令自动携带有效 token

## 全局选项

所有命令都支持以下全局选项，必须放在子命令之前：

| 选项 | 环境变量 | 说明 |
|------|----------|------|
| `--user-id <id>` | `EMOO_USER_ID` | Emoo-User-Id 请求头 (OAuth2 方式必填，API Key 方式无需) |
| `--base-url <url>` | `EMOO_BASE_URL` | API 地址，默认 `https://app.emooai.com/open-api/v1` |
| `--json` | — | 输出原始 JSON（默认用 rich 表格美化输出） |

```bash
# 全局选项放在子命令前面
emoo --json data search -k "test"

# OAuth2 方式需要传 --user-id
emoo --user-id open_xxx data search -k "test"

# 或用环境变量
export EMOO_USER_ID=open_xxx
emoo data search -k "test"
```

## 命令详解

### auth — 鉴权管理

#### `emoo auth login`

登录并获取凭证，保存到 `~/.emoo/config.json`。支持 API Key 和 OAuth2 两种方式（二选一）。

| 参数 | 必填 | 环境变量 | 说明 |
|------|:----:|----------|------|
| `--api-key` | 条件 | `EMOO_API_KEY` | API Key（以 `emoo_` 开头），推荐方式 |
| `--client-id` | 条件 | `EMOO_CLIENT_ID` | OAuth2 客户端 ID |
| `--client-secret` | 条件 | `EMOO_CLIENT_SECRET` | OAuth2 客户端密钥（输入时隐藏） |
| `--base-url` | 否 | `EMOO_BASE_URL` | API 地址 |

```bash
# API Key 登录（推荐）
emoo auth login --api-key emoo_xxx

# OAuth2 交互式输入
emoo auth login

# OAuth2 通过参数指定
emoo auth login --client-id xxx --client-secret yyy

# 通过环境变量
EMOO_API_KEY=emoo_xxx emoo auth login
EMOO_CLIENT_ID=xxx EMOO_CLIENT_SECRET=yyy emoo auth login
```

#### `emoo auth status`

查看认证方式、Token 有效期、Base URL 和默认 User ID。JSON 输出保留原字段名，API Key、应用密钥和访问令牌的值显示为 `***`。切换应用、认证方式或部署重新登录后，请重新设置默认用户。OAuth2 登录失败会保留原配置。

```bash
emoo auth status
emoo --json auth status   # JSON 格式输出
```

#### `emoo auth set-default-user-id`

设置默认 Emoo-User-Id (仅 OAuth2 方式需要)，保存到 `~/.emoo/config.json`。

| 参数 | 必填 | 说明 |
|------|:----:|------|
| `USER_ID` (参数) | 是 | 用户的 open_id |

```bash
emoo auth set-default-user-id open_xxx
```

---

### contact — 通讯录管理

#### `emoo contact list`

获取通讯录成员列表（分页）。

| 参数 | 必填 | 默认值 | 说明 |
|------|:----:|--------|------|
| `--page-size` | 否 | 50 | 每页条数（最大 100） |
| `--current-page` | 否 | 1 | 页码 |
| `--keyword` | 否 | — | 搜索关键词，不传则返回全部成员 |

```bash
emoo --user-id <id> contact list
emoo --user-id <id> contact list --page-size 10 --current-page 1
emoo --user-id <id> contact list --keyword "张三"
emoo --user-id <id> contact list --json
```

返回字段：`open_id`、`user_id`、`ws_username`、`ws_user_type`（1=普通成员 2=管理员 3=拥有者）、`email`、`mobile_num`、`ws_group_list` 等。

#### `emoo contact update`

更新成员信息。

| 参数 | 必填 | 说明 |
|------|:----:|------|
| `OPEN_ID` (参数) | 是 | 成员的 open_id |
| `--username` | 否 | 新的工作区显示名称 |
| `--ext-info` | 否 | 扩展信息 JSON 字符串 |

```bash
emoo --user-id <id> contact update open_xxx
emoo --user-id <id> contact update open_xxx --username "新名称"
emoo --user-id <id> contact update open_xxx --ext-info '{"key":"value"}'
```

#### `emoo contact batch-get`

批量按 `open_id` 查询用户（1-100 个，按请求顺序返回；查不到的用户静默省略）。

```bash
emoo --user-id <id> contact batch-get open_aaa open_bbb
emoo --user-id <id> contact batch-get -f ./open_ids.txt
emoo --user-id <id> --json contact batch-get open_aaa
```

---

### data — 数据搜索与获取

#### `emoo data search`

搜索企业绑定的所有数据源（不支持个人数据源）。

| 参数 | 必填 | 默认值 | 说明 |
|------|:----:|--------|------|
| `-k, --keyword` | 是 | — | 搜索关键词 |
| `--page-size` | 否 | 20 | 每页条数（最大 200） |
| `--current-page` | 否 | 1 | 页码（从 1 开始） |
| `--text-format` | 否 | plain | `plain` 或 `markdown`（语雀 HTML） |
| `--ws-agent-key` | 否 | — | Dify/Coze/Timus 平台需传入的 Agent Key |
| `-f, --filter` | 否 | — | 过滤条件，JSON 字符串或 JSON 文件路径 |
| `--max-results` | 否 | — | 最多返回条数，自动翻页（受 search 端点 500 条硬上限约束） |

> **重要**: `search` 端点有 **500 条硬上限**，即使加 `--max-results` 自动翻页也无法突破。
> 不加 `--max-results` 时超过 500 条会在 stderr 输出截断警告。需要拉取超过 500 条数据，请用 `emoo data get`（游标翻页，无此限制）。

**自动翻页行为**：加 `--max-results` 后 CLI 自动逐页请求直到达到目标或数据耗尽。
翻页过程中 stderr 实时输出进度：`已获取 N 条 (第 X 页)`。
翻页结束后响应中自动附加标志字段（见 [响应标志](#响应标志)）。

```bash
# 基本搜索
emoo --user-id <id> data search -k "关键词"

# 分页 + markdown 格式
emoo --user-id <id> data search -k "方案" --page-size 10 --current-page 2 --text-format markdown

# 自动翻页 (但最多只能拿到 500 条，超出会输出截断警告)
emoo --user-id <id> data search -k "上海" --max-results 2000
# stderr 输出:
#   已获取 200 条 (第 1 页)
#   已获取 400 条 (第 2 页)
#   已获取 500 条 (第 3 页)
#   ⚠ 结果可能不完整: search 端点硬上限 500 条，自动翻页也无法突破。
#   建议: 用 emoo data get (游标翻页无此限制) 配合日期过滤分段拉取。

# 大量数据: 用 data get 游标翻页 (无 500 上限)

# 带过滤条件（外层 OR，内层 AND）
emoo --user-id <id> data search -k "报告" -f '[[{"field":"ws_app.ws_app_key","operator":"eq","value":"abc123"}]]'

# 从文件加载过滤条件
emoo --user-id <id> data search -k "报告" -f ./filter.json

# JSON 输出（方便管道处理）
emoo --user-id <id> data search -k "test" --json | jq '.data.results[].title'
```

返回字段见 [DocDetailInfo 数据模型](#docdetailinfo)。

#### `emoo data get`

游标分页获取文档数据，用法与 search 类似但不传 keyword。**无 500 条硬上限**，适合大量数据拉取。

| 参数 | 必填 | 默认值 | 说明 |
|------|:----:|--------|------|
| `--page-size` | 否 | 50 | 每页条数（最大 200） |
| `--cursor` | 否 | "" | 分页游标，空则从头开始 |
| `--text-format` | 否 | plain | `plain` 或 `markdown`（语雀 HTML） |
| `-f, --filter` | 否 | — | 过滤条件，格式同 search |
| `--max-results` | 否 | — | 最多返回条数，游标自动翻页直到拿满或数据源耗尽 |
| `--stream` | 否 | — | 流式输出 JSON Lines (NDJSON)，适合大数据量管道处理 |

> **提示**: 需要拉取超过 500 条数据时，用 `data get` + 日期过滤分段拉取，
> 比 `data search` 更可靠（search 端点有 500 硬上限）。

**自动翻页行为**：加 `--max-results` 后 CLI 用游标逐页请求直到达到目标或 `has_more=false`。
stderr 实时输出进度：`已获取 N 条 (第 X 页)`。翻页结束后响应中附加标志字段。

```bash
# 基本分页获取
emoo --user-id <id> data get --page-size 10

# 带过滤条件
emoo --user-id <id> data get --page-size 10 \
  -f '[[{"field":"app_updated_at","operator":"gte","value":"2025-01-01T00:00:00+08:00"}]]'

# 自动翻页拉取大量数据 (无 500 硬上限)
emoo --user-id <id> data get --max-results 5000
# stderr 输出:
#   已获取 200 条 (第 1 页)
#   已获取 400 条 (第 2 页)
#   ...
#   已获取 5000 条 (第 25 页)

# JSON 输出 + jq 管道处理
emoo --json data get --max-results 10000 | jq '.data.results[] | {title, app_created_at}'
```

**`--stream` 流式模式**：输出 JSON Lines 格式（每行一条 JSON 记录），适合大数据量管道处理。
stdout 逐行输出记录，stderr 输出进度，互不干扰。

```bash
# 流式输出全部数据 (直到数据源耗尽)
emoo --user-id <id> data get --stream
# stderr: 流式模式: 将拉取全部数据直到数据源耗尽...
# stderr:   已输出 200 条 (第 1 页)
# stderr:   已输出 400 条 (第 2 页)
# stdout: {"id":1,"title":"...","app_created_at":"..."}
# stdout: {"id":2,"title":"...","app_created_at":"..."}

# 流式输出 + 限制条数
emoo --user-id <id> data get --stream --max-results 5000

# 流式管道处理：逐行过滤和计算，内存友好
emoo --user-id <id> data get --stream | while read line; do
  echo "$line" | jq -r '.title'
done

# 流式 + 聚合：统计各 app 的文档数
emoo --user-id <id> data get --stream | \
  jq -r '.ws_app.title' | sort | uniq -c | sort -rn

# 流式 + 过滤：只保留特定 app 的记录
emoo --user-id <id> data get --stream | \
  jq -c 'select(.ws_app.title | test("POS"))' > pos_records.jsonl

# 流式 + 日期过滤：按时间段分段拉取
emoo --user-id <id> data get --stream \
  -f '[[{"field":"app_created_at","operator":"gte","value":"2026-04-01T00:00:00+08:00"},{"field":"app_created_at","operator":"lte","value":"2026-04-30T23:59:59+08:00"}]]'
```

> **注意**: `--stream` 不加 `--max-results` 时会一直拉取直到数据源返回 `has_more=false`，
> 可能耗时较长。建议先用 `--max-results` 试探数据量，或配合日期过滤缩小范围。

#### `emoo data aggregate`

在可见文档范围内做服务端聚合，避免拉全量数据到本地计算。

| 参数 | 必填 | 说明 |
|------|:----:|------|
| `-m, --metric` | 是 | `count` / `sum` / `avg` / `min` / `max` / `values` |
| `--field` | 条件 | 聚合字段（count 可省；table 字段可用 `明细.*.金额`） |
| `--group-by` | 否 | 分组字段 |
| `--interval` | 否 | 时间分桶：`day/week/month/quarter/year` |
| `--max-groups` | 否 | 分组桶上限（hard cap 50） |
| `--max-values` | 否 | values 返回值上限（hard cap 200） |
| `-f, --filter` | 否 | 过滤条件（格式同 `data search`） |

```bash
emoo --user-id <id> data aggregate -m count
emoo --user-id <id> data aggregate -m sum --field 合同金额
emoo --user-id <id> data aggregate -m count --group-by 部门
emoo --user-id <id> data aggregate -m count --group-by 签约日 --interval month
emoo --user-id <id> data aggregate -m values --field 工号
```

> 不知道字段名？先跑 `emoo skill pipeline knowledge-map`，KM v2 会发现文档字段；再用
> `emoo skill pipeline intent "各门店采购金额合计"` 自动生成 `metric_field` / `group_by_field`。

---

### chat — 对话管理

#### `emoo chat list`

获取用户对话列表（最多前 50 个）。

| 参数 | 必填 | 默认值 | 说明 |
|------|:----:|--------|------|
| `--page-size` | 否 | 50 | 每页条数 |
| `--current-page` | 否 | 1 | 页码 |

```bash
emoo --user-id <id> chat list
emoo --user-id <id> chat list --page-size 20 --current-page 1
```

返回字段：`id`、`title`、`created_at`、`updated_at`。

#### `emoo chat create`

创建新对话。

| 参数 | 必填 | 说明 |
|------|:----:|------|
| `--title` | 否 | 对话标题 |

```bash
emoo --user-id <id> chat create
emoo --user-id <id> chat create --title "项目讨论"
```

返回：`chat_id`（后续发送消息时需要）。

#### `emoo chat send`

发送对话消息并获取 AI 回复。API 支持 `stream=true` SSE 流式，当前 CLI 仅封装一次性返回。

| 参数 | 必填 | 说明 |
|------|:----:|------|
| `-q, --query` | 是 | 提问/消息内容 |
| `--chat-id` | 否 | 对话 ID，不传则自动创建新对话 |
| `--file-list` | 否 | 引用文件 URL 列表，逗号分隔（最多 10 个） |
| `--ws-agent-key` | 否 | 指定 Agent 回复（默认使用 EMOO 默认 Agent） |

```bash
# 新对话
emoo --user-id <id> chat send -q "最近一周的销售数据汇总"

# 多轮对话
emoo --user-id <id> chat send -q "什么是EMOO？" --chat-id 5172
emoo --user-id <id> chat send -q "EMOO有哪些核心功能？" --chat-id 5172

# 带文件引用
emoo --user-id <id> chat send -q "总结这些文档" --chat-id 5172 --file-list "https://example.com/doc1,https://example.com/doc2"
```

返回字段：`chat_id`、`message_id`、`complete_response`（AI 回复，可能含 `[xxx]` 引用标记可按需正则去除）。

#### `emoo chat agent-send`

Agent 身份向自己归属的会话追加 assistant 消息（服务间调用，不加 `--user-id` 也可用）。

```bash
emoo chat agent-send --chat-id 12345 -c "采购单 PO-2026-0912 已创建"
emoo chat agent-send --chat-id 12345 -c "长任务进度：60%" --dry-run
```

---

### message — 消息推送与回调

每次推送会在目标用户的待办列表落地一条工作项。带 `--thread-key` 时，同一 `(workspace, user, thread_key)` 只保留一条；重推会刷新内容并浮回待处理（重推即复活）。

#### `emoo message push`

| 参数 | 必填 | 说明 |
|------|:----:|------|
| `-t, --type` | 是 | `normal`（普通通知）或 `agent`（Agent 消息） |
| `-c, --content` | 是 | 消息内容（工作项存前 500 字；agent 原文写入对话） |
| `-u, --user-id` | 否 | 接收者 open_id |
| `--thread-key` | 否 | 业务单据 id（≤128 字符，幂等/复活） |
| `--due-at` | 否 | 截止时间（ISO 8601，建议带时区偏移） |
| `--from-title` | 条件 | **(normal 必填)** 来源名称 |
| `--from-image-url` | 否 | 来源头像 URL |
| `--detail-link` | 否 | 详情链接 |
| `--agent-key` | 条件 | **(agent 必填)** Agent 的 ws_agent_key |
| `--chat-id` | 否 | (agent) 目标对话 ID（不传则自动创建） |

```bash
# 普通通知（落一条待办）
emoo message push -t normal -c "审批已通过" --from-title "OA系统" -u open_xxx

# 带业务单据 id + 截止时间（可重推、可核销）
emoo message push -t normal -c "审批待处理" --from-title "OA系统" \
  --thread-key oa:approval-8821 --due-at "2026-09-10T18:00:00+08:00" -u open_xxx

# Agent 消息
emoo message push -t agent -c "任务已完成" --agent-key <ws_agent_key> -u open_xxx
```

返回字段：`data.item_id`（工作项 id）、`chat_id`、`chat_message_id`（normal 类型后两者为 null）。

#### `emoo message batch`

批量推送（≤50 条，逐条返回结果，不整体原子）。

```bash
emoo message batch -f ./messages.json
cat messages.json | emoo message batch -f -
```

`messages.json` 为数组，或含 `messages` 字段的对象；每条与 `message push` 的请求体同构。

#### `emoo message status`

按 `thread_key` 批量核销/复活工作项（≤100，幂等）。

```bash
emoo message status oa:approval-8821 --status resolved   # 核销 → done
emoo message status oa:approval-8821 --status reopened   # 复活 → pending
emoo message status -f ./thread_keys.txt --status resolved
```

#### `emoo message status-query`

按 `thread_key` 对账查询各收件人的工作项状态（≤100，可用于重试前查重）。

```bash
emoo message status-query oa:approval-8821
emoo --json message status-query oa:approval-8821
```

---

### todo — 工作项/待办

管理当前用户的统一工作项（自建 + 外部推送 + Agent 消息落地项）与 Tag。

#### `emoo todo list`

```bash
emoo todo list                          # 待处理（默认）
emoo todo list --scope done             # 已完成
emoo todo list --tag-id 3               # 按 Tag 过滤
emoo todo list --not-taged              # 仅无 Tag
```

#### `emoo todo create / update / delete`

```bash
emoo todo create -c "跟进合同审批" --due-at "2026-10-20T18:00:00+08:00" --tag-id 3
emoo todo update 123 --status done
emoo todo update 123 --due-at "2026-10-25T18:00:00+08:00" --tag-id 0  # tag_id=0 清空 Tag
emoo todo update 123 --clear-due-at                                    # 清空截止时间
emoo todo delete 123 -f
```

`update` 语义：不传的字段不修改；`--clear-due-at` / `--clear-remind-at` 传 null 清空；`--tag-id 0` 清空 Tag。内容层（content/due_at）仅自建项可改，推送项只能改状态/Tag/提醒。

#### `emoo todo tag-*`

```bash
emoo todo tag-list
emoo todo tag-create -n "紧急" --color "#FF0000"
emoo todo tag-update 3 -n "非常紧急" --color "#CC0000"   # name + color 都必填
emoo todo tag-reorder 3 1 2                              # 必须传全部 tag_id
emoo todo tag-delete 3 -f
```

---

### shortcut — 个人快捷方式

每个用户最多 10 个快捷方式。

```bash
emoo shortcut list
emoo shortcut create -t "审批中心" -u "https://oa.example.com"
emoo shortcut update 1 -t "新标题" -u "https://example.com"
emoo shortcut reorder 2 1 3        # 必须传全部 shortcut_id
emoo shortcut delete 1 -f
```

---

### base — EMOO Base

对数据表记录进行增删改查操作。所有命令需要 `--table-name` 或 `--table-key` 指定表。

#### `emoo base record-create`

插入记录到数据表（最多 100 条）。

| 参数 | 必填 | 说明 |
|------|:----:|------|
| `--table-name` | 条件 | 表显示名称（与 `--table-key` 二选一） |
| `--table-key` | 条件 | 表系统标识（与 `--table-name` 二选一） |
| `-r, --records` | 是 | 记录 JSON 字符串或 JSON 文件路径（数组，1-100 条） |

```bash
# 用表名创建
emoo base record-create --table-name "线上线索" \
  -r '[{"姓名":"张三","联系方式":"13800138000"}]'

# 用 table_key 创建
emoo base record-create --table-key "lead_table" \
  -r '[{"name":"张三","phone":"13800138000"}]'

# 从文件加载
emoo base record-create --table-name "线上线索" -r ./records.json
```

#### `emoo base record-update`

更新单条记录。

| 参数 | 必填 | 说明 |
|------|:----:|------|
| `--table-name` | 条件 | 表显示名称（与 `--table-key` 二选一） |
| `--table-key` | 条件 | 表系统标识（与 `--table-name` 二选一） |
| `--record-key` | 是 | 记录标识 |
| `-f, --fields` | 是 | 需要更新的字段 JSON 对象或文件路径 |

```bash
emoo base record-update --table-name "线上线索" \
  --record-key "rec_xxx" -f '{"姓名":"李四"}'
```

#### `emoo base record-batch-update`

批量更新记录（最多 100 条）。

| 参数 | 必填 | 说明 |
|------|:----:|------|
| `--table-name` | 条件 | 表显示名称（与 `--table-key` 二选一） |
| `--table-key` | 条件 | 表系统标识（与 `--table-name` 二选一） |
| `-r, --records` | 是 | 记录数组 JSON 或文件路径（每条含 `record_key` 和 `fields`，最多 100 条） |

```bash
emoo base record-batch-update --table-name "线上线索" \
  -r '[{"record_key":"rec_xxx","fields":{"姓名":"李四"}},{"record_key":"rec_yyy","fields":{"姓名":"王五"}}]'
```

#### `emoo base record-delete`

删除记录（最多 100 条）。

| 参数 | 必填 | 说明 |
|------|:----:|------|
| `--table-name` | 条件 | 表显示名称（与 `--table-key` 二选一） |
| `--table-key` | 条件 | 表系统标识（与 `--table-name` 二选一） |
| `-k, --record-keys` | 是 | 记录标识数组 JSON 或文件路径（最多 100 条） |

```bash
emoo base record-delete --table-name "线上线索" \
  -k '["rec_xxx","rec_yyy"]'
```

#### `emoo base record-list`

查询记录列表。

| 参数 | 必填 | 默认值 | 说明 |
|------|:----:|--------|------|
| `--table-name` | 条件 | — | 表显示名称（与 `--table-key` 二选一） |
| `--table-key` | 条件 | — | 表系统标识（与 `--table-name` 二选一） |
| `--page-size` | 否 | 20 | 每页数量（最大 100） |
| `--current-page` | 否 | 1 | 页码 |
| `-f, --filter` | 否 | — | 过滤条件，逗号分隔（如 `status:eq:active,score:gte:60`） |
| `--sort` | 否 | — | 排序（如 `created_at:desc`） |

```bash
# 基本查询
emoo base record-list --table-name "线上线索"

# 带过滤和排序
emoo base record-list --table-name "线上线索" \
  -f "status:eq:active" --sort "created_at:desc"

# 分页
emoo base record-list --table-name "线上线索" --page-size 10 --current-page 2
```

base 还包含表/列/权限管理子命令（详见下文 [命令速查](#命令速查) 及各 v0.1.7+ 章节）：

- **表管理**: `table-create` / `table-list` / `table-update` / `table-delete` / `table-get`
  - `table-get` 走 `/data/table/detail` 直查接口，返回完整列定义（`columns[]`），支持 `--table-key` 或 `--table-name`
- **列管理**: `column-add` / `column-update` / `column-delete`（支持 11 种类型）
- **表权限管理**: `base permission list/create/update/delete`（详见 [表权限管理](#表权限管理-v018) 章节）

---

### app — 应用与文档组管理

浏览工作区中的所有应用（ws_app_key）和文档组，生成知识地图方便搜索前定位数据源。

#### `emoo app overview`

> **Legacy**：推荐使用 `emoo skill pipeline knowledge-map`（它会发现字段并支持聚合意图）。本命令保留用于只关心 `ws_app_key → 文档标题` 的轻量场景。

遍历文档，按 ws_app_key 分组生成 markdown 知识地图，列出每个应用的文档数和示例内容。

| 参数 | 必填 | 默认值 | 说明 |
|------|:----:|--------|------|
| `--max-docs` | 否 | 500 | 扫描文档上限 |
| `-o, --output-file` | 否 | `emoo_knowledge_map.md` | 输出 Markdown 文件路径 |

```bash
# 生成知识地图 (默认扫描 500 篇)
emoo app overview

# 指定扫描上限和输出路径
emoo app overview --max-docs 1000 -o my_knowledge_map.md
```

输出文件包含：快速索引表、各应用详情（ws_app_key、平台、文档数、示例文档）、过滤搜索建议。

#### `emoo app list`

调用 `GET /v1/apps` 接口直接列出所有 ws_app_key，含文档组数和文档数。

```bash
emoo app list
emoo --json app list   # JSON 输出完整 ws_app_key
```

返回字段：`id`、`ws_app_key`、`title`、`doc_group_count`、`doc_count`。

#### `emoo app doc-groups`

调用 `GET /v1/app/{ws_app_key}/doc-groups` 接口列出应用的文档组（分页）。

| 参数 | 必填 | 默认值 | 说明 |
|------|:----:|--------|------|
| `-k, --ws-app-key` | 是 | — | ws_app_key |
| `--page-size` | 否 | 100 | 每页数量（最大 200） |
| `--current-page` | 否 | 1 | 页码 |

```bash
# 列出文档组
emoo app doc-groups -k abc123def4567890abc123def4567890

# 分页 + JSON
emoo --json app doc-groups -k abc123def4567890abc123def4567890 --page-size 10 --current-page 2
```

返回字段：`app_group_id`、`app_group_name`、`app_group_desc`、`url`、`doc_count`、`created_at`、`updated_at`。

> **ws_agent_key** 需在 EMOO 管理后台 → Agent 管理 → 复制 Agent Key。

---

### skill — MD 驱动的自适应搜索 + Claude Code 集成

**一份 MD，两处运行** — skill 文件既是 Claude Code 能加载的 skill，也是 CLI 能执行的搜索模板。

Skill 文件存放在 `~/.emoo/skills/*.md`，使用 YAML frontmatter 定义搜索参数，Markdown body 作为说明文档。

```
~/.emoo/skills/                   ~/.claude/skills/emoo/  (symlink)
  ├── store-revenue.md               Claude Code 自动加载
  ├── item-analysis.md
  ├── employee-search.md
  ├── policy-search.md
  ├── app-filter.md
  └── time-filter.md
```

#### Skill MD 格式

```markdown
---
name: store-revenue                    # 唯一标识
description: 查询指定门店的营业数据   # 一句话描述
type: scenario                         # scenario(场景) 或 dimension(维度)
category: 门店营收                     # 分类标签
tags: [营收, POS, 门店]
emoo:
  search:
    keyword: "{store} {month} 营业情况"  # 搜索关键词模板，{param} 占位
    app: 示例·收银系统                   # 可选，自动匹配 ws_app_key
    doc_group: 营业情况汇总             # 可选，限定文档组
    page_size: 200                      # 可选，默认 200
  params:
    store:
      description: 门店名称（如 示例门店）
      required: true
      example: 示例门店
    month:
      description: 月份（如 2026-03）
      required: false
      default: "2026-03"
      map_to: time_range               # 自动生成时间过滤条件
  csv_export: true                      # 可选，执行后自动导出 CSV
---

# 门店营收查询

## 使用方式
...
```

#### 初始化 + Claude Code 注册

```bash
# 初始化 skills 目录 + 注册到 Claude Code
emoo skill init

# 创建 symlink: ~/.claude/skills/emoo/ → ~/.emoo/skills/
# 注册后，Claude Code 可自动加载所有 emoo skill
```

#### `emoo skill list`

列出所有已安装的 skill，按分类分组展示。

```bash
emoo skill list
emoo skill list --category "门店营收"     # 按分类过滤
emoo skill list --type dimension          # 按类型过滤 (scenario|dimension)
emoo --json skill list                    # JSON 输出
```

#### `emoo skill show`

显示 skill 的完整 MD 内容和参数说明。

```bash
emoo skill show store-revenue             # 渲染 markdown
emoo skill show store-revenue --params-only  # 仅参数 JSON
```

#### `emoo skill run`

执行 skill 搜索。参数通过 `--param value` 格式传递。

```bash
# 场景类 skill
emoo skill run store-revenue --store "示例门店" --month "2026-03"

# 维度类 skill
emoo skill run app-filter --keyword "营收" --app_name "示例·收银系统"
emoo skill run time-filter --keyword "报告" --time "最近7天"

# 导出 CSV
emoo skill run store-revenue --store "示例门店" --csv output.csv
```

执行流程：模板替换 → app/doc_group 名称解析（知识图谱） → 时间过滤生成 → POST /search（自动翻页） → 可选 CSV 导出。

`skill run` 会自动翻页直到达到设定上限或 API 返回空，stderr 实时输出进度。若命中 search 500 硬上限，结果中会包含 `_truncated` 标志和错误提示。

#### `emoo skill create`

脚手架 — 快速创建新 skill MD 文件。

| 参数 | 必填 | 说明 |
|------|:----:|------|
| `NAME` (参数) | 是 | skill 名称（用作文件名和标识） |
| `-d, --description` | 否 | 一句话描述 |
| `-c, --category` | 否 | 分类标签 |
| `--type` | 否 | scenario 或 dimension（默认 scenario） |
| `-k, --keyword` | 否 | 搜索关键词模板 |

```bash
emoo skill create store-revenue -c "门店营收" --keyword "{store} {month}"
emoo skill create app-filter --type dimension -c "搜索维度"
```

#### `emoo skill register`

注册/刷新 Claude Code 集成。默认创建 symlink 让 Claude Code 加载 emoo skills。

```bash
emoo skill register              # 注册
emoo skill register --unregister # 取消注册
```

#### `emoo skill pipeline` — 自适应搜索流水线

三段式智能搜索流水线（子命令组），自动适配不同客户的数据环境。

```
emoo skill pipeline knowledge-map    →  生成知识图谱 v2 (文档字段目录 + Base 表)
emoo skill pipeline intent <query>   →  分析意图，输出搜索或聚合方案
emoo skill pipeline search -p plan   →  执行搜索/聚合方案
```

**pipeline knowledge-map** — 扫描工作区，使用 `/data` + filter 精确采样真实文档，并发现可聚合字段（schema v2）。

```bash
emoo skill pipeline knowledge-map
emoo skill pipeline knowledge-map --max-sample-per-group 10 -o /tmp/km
emoo skill pipeline knowledge-map --refresh      # 强制重建
emoo skill pipeline knowledge-map --skip-base    # 跳过 Base 表嗅探，只建文档 KM（更快）
emoo --no-cache skill pipeline knowledge-map    # 跳过缓存，重新采样
```

图谱按部署地址和身份隔离。OAuth 使用应用 ID 和实际员工 ID，API Key 使用完整密钥的摘要。旧图谱缺少归属信息时，重新运行生成命令即可。读取图谱的命令使用 `--no-cache` 时需通过 `-k` 指定当前身份生成的 JSON 文件。

KM 的每个文档组现在包含：

- `sample_titles` — 真实文档标题
- `fields` — 从文档 `content` 提取的字段目录，含 `path` / `type` / `values`
- 嵌套列路径，如 `菜品明细.*.金额`
- 应用级 `fields` 合并目录

**pipeline intent** — 自然语言意图分析，支持中文时间表达（`3月`、`近一周`、`近一个月`、`上月`、`上个季度`等）。

```bash
# 普通文档搜索意图
emoo skill pipeline intent "示例门店店3月营收"
emoo skill pipeline intent "最近7天品项销售" --top 3 -o plan.json

# 聚合统计意图（自动识别 合计/平均/最高/排名/趋势/数量）
emoo skill pipeline intent "各门店采购金额合计"
emoo skill pipeline intent "近一周各门店单量"
emoo skill pipeline intent "按月统计各门店消费总额"
emoo skill pipeline intent "各门店消费总额排名"
```

聚合意图会输出 `type=aggregate` 的 plan 步骤：

```json
{
  "type": "aggregate",
  "metric_type": "sum",
  "metric_field": "实收金额",
  "group_by_field": "门店名称",
  "group_by_interval": null,
  "filters": [[...]]
}
```

**pipeline search** — 执行搜索方案；支持 `type=aggregate` 与普通搜索步骤。

```bash
emoo skill pipeline search -p plan.json
emoo skill pipeline search -p plan.json --csv output.csv
emoo skill pipeline search -p plan.json --fallback   # 聚合无结果时回退文档搜索
# 管道模式
emoo skill pipeline intent "各门店采购金额合计" -o plan.json && emoo skill pipeline search -p plan.json
```

`--csv` 导出聚合结果时，列包含 `key / doc_count / metric_value / values / _metric_field / _group_by_field`。

---

## 过滤条件语法

`-f, --filter` 参数支持三种格式，CLI 会自动标准化为二维数组：

```bash
# 格式 1（简写）：单个条件对象，自动包装
-f '{"field":"ws_app.ws_app_key","operator":"eq","value":"abc123"}'

# 格式 2（简写）：条件数组（AND 逻辑），自动包装
-f '[{"field":"ws_app.ws_app_key","operator":"eq","value":"abc123"},{"field":"app_updated_at","operator":"gte","value":"2024-01-01"}]'

# 格式 3（标准）：完整二维数组
-f '[[{"field":"ws_app.ws_app_key","operator":"eq","value":"abc123"}]]'
```

二维数组逻辑：
- **外层数组**：OR 逻辑（满足任意一组即返回）
- **内层数组**：AND 逻辑（需同时满足组内所有条件）

### 过滤字段

| 字段 | 说明 |
|------|------|
| `id` | 文档在 EMOO 中的 ID |
| `app_doc_id` | 文档在源应用中的 ID |
| `doc_group.id` | EMOO 中的文档组 ID |
| `doc_group.app_group_id` | 文档组在源应用中的 ID |
| `app_updated_at` | 文档更新时间 |
| `app_created_at` | 文档创建时间 |
| `ws_app.id` | 应用在 EMOO 中的 ID |
| `ws_app.app_id` | 源应用 ID |
| `ws_app.ws_app_key` | 应用的 Ws App Key |
| `author_ws_app_user_id` | 文档作者的用户 ID |

### 运算符

| 运算符 | 说明 |
|:------:|------|
| `eq` | 等于 |
| `neq` | 不等于 |
| `in` | 属于 |
| `nin` | 不属于 |
| `gte` | 大于等于 |
| `lte` | 小于等于 |

### 示例

```bash
# 单个条件：app_key 为 X
-f '[[{"field":"ws_app.ws_app_key","operator":"eq","value":"abc123"}]]'

# AND 条件：app_key 为 X 且更新时间在 2024 年后
-f '[[{"field":"ws_app.ws_app_key","operator":"eq","value":"abc123"},{"field":"app_updated_at","operator":"gte","value":"2024-01-01T00:00:00+08:00"}]]'

# OR 条件：属于文档组 A 或文档组 B
-f '[[{"field":"doc_group.app_group_id","operator":"eq","value":"group_a"}],[{"field":"doc_group.app_group_id","operator":"eq","value":"group_b"}]]'

# 从文件加载（文件内容同上）
-f ./filter.json
```

---

## 自动翻页与响应标志

### 自动翻页机制

三个数据获取路径都支持自动翻页，行为各有不同：

| 命令 | 翻页方式 | 硬上限 | 何时停止 |
|------|----------|:------:|------|
| `data search --max-results N` | `current_page` 递增 | **500 条** | 达到 N 或 API 返回空或 `total` 耗尽 |
| `data get --max-results N` | `cursor` 游标 | **无** | 达到 N 或 `has_more=false` |
| `skill run` | `current_page` 递增 | **500 条** | 达到 skill 设定上限或 API 返回空 |

所有自动翻页路径都会在 **stderr** 实时输出进度：
```
已获取 200 条 (第 1 页)
已获取 400 条 (第 2 页)
...
```

### 响应标志

JSON 输出（`--json`）中，`data` 对象会附加以下标志字段（不影响 API 原始字段）：

| 标志 | 类型 | 含义 |
|------|------|------|
| `_api_total` | int | API 返回的原始 `total` 值（search 端点最大 500） |
| `_paginated` | bool | 是否执行了多页翻页（仅 `page > 1` 时出现） |
| `_page_count` | int | 实际翻页次数（仅多页时出现） |
| `_truncated` | bool | 达到 search 端点 500 硬上限，结果可能不完整（仅 search） |
| `_incomplete` | bool | `max_results` 提前截断，数据源还有更多数据（仅 data get） |

**示例：search 命中 500 硬上限**

```json
{
  "code": 200,
  "data": {
    "results": [...],
    "total": 500,
    "_api_total": 500,
    "_paginated": true,
    "_page_count": 3,
    "_truncated": true
  }
}
```

**示例：data get 正常翻页（未截断）**

```json
{
  "code": 200,
  "data": {
    "results": [...],
    "total": 1250,
    "_paginated": true,
    "_page_count": 7
  }
}
```

**示例：data get 提前截断（还有更多数据）**

```json
{
  "code": 200,
  "data": {
    "results": [...],
    "total": 5000,
    "_paginated": true,
    "_page_count": 25,
    "_incomplete": true
  }
}
```

### stdout/stderr 分离

- **stdout**：数据输出（JSON 或 Rich 表格），`--json` 模式下为纯 JSON
- **stderr**：进度信息、警告、错误提示

```bash
# 管道处理：stdout 走管道，stderr 显示在终端
emoo --json data get --max-results 5000 2>progress.log | jq '.data.results' > output.json

# 流式模式：stdout 逐行 JSON，可直接管道
emoo data get --stream 2>progress.log | jq -c 'select(.ws_app.title | test("POS"))'
```

---

## 输出格式

| 模式 | 说明 |
|------|------|
| 默认 | Rich 表格美化输出，分页数据自动展示表头和数据行 |
| `--json` | 原始 JSON，适合管道处理：`emoo --json ... \| jq '.data.results'` |
| `--stream` | JSON Lines (NDJSON)，每行一条记录，适合大数据量流式管道处理 |

---

## 数据分析工作流

### 典型模式：拉取 → 管道聚合 → 分析

EMOO CLI 的 stdout/stderr 分离设计使其非常适合管道式数据分析：

```bash
# 模式 0: 服务端聚合，不拉明细文档
emoo --json data aggregate -m count --group-by 门店名称 \
  -f '[[{"field":"ws_app.ws_app_key","operator":"eq","value":"abc123"}]]'

# 模式 0b: 让 KM v2 自动选字段 + 分组
emoo skill pipeline intent "各门店采购金额合计" -o plan.json
emoo skill pipeline search -p plan.json

# 模式 1: 拉取全部数据后用 jq 聚合
emoo --json data get --max-results 10000 > /tmp/data.json
jq '.data.results' /tmp/data.json | jq -s '
  group_by(.ws_app.title) |
  map({app: .[0].ws_app.title, count: length}) |
  sort_by(-.count)
'

# 模式 2: 流式拉取 + 实时聚合 (内存友好，适合超大数据集)
emoo data get --stream 2>/dev/null | \
  jq -r '"\(.ws_app.title)\t\(.title)\t\(.app_created_at)"' | \
  awk -F'\t' '{app[$1]++} END {for (a in app) print app[a], a}' | \
  sort -rn

# 模式 3: 按月份分段拉取 (突破 search 500 上限)
for month in 01 02 03 04 05 06; do
  emoo --json data get --max-results 10000 \
    -f "[[{\"field\":\"app_created_at\",\"operator\":\"gte\",\"value\":\"2026-${month}-01T00:00:00+08:00\"},{\"field\":\"app_created_at\",\"operator\":\"lte\",\"value\":\"2026-${month}-31T23:59:59+08:00\"}]]"
done | jq -s 'add'
```

### 实战案例：门店营收季度排名

```bash
# Step 1: 拉取 Q2 营收数据 (用 app 过滤 + 时间范围)
emoo --json data get --max-results 10000 \
  -f '[[{"field":"ws_app.ws_app_key","operator":"eq","value":"abc123def4567890abc123def4567890"},{"field":"app_created_at","operator":"gte","value":"2026-04-01T00:00:00+08:00"},{"field":"app_created_at","operator":"lte","value":"2026-06-30T23:59:59+08:00"}]]' \
  > /tmp/q2_revenue.json

# Step 2: jq 聚合 — 按门店求和营业额，排名 Top 10
jq '.data.results' /tmp/q2_revenue.json | jq -s '
  group_by(.title | split("_")[0]) |
  map({
    store: .[0].title | split("_")[0],
    revenue: (map(.content | fromjson.实收合计 // 0 | tonumber) | add)
  }) |
  sort_by(-.revenue) | .[0:10] |
  to_entries | map({rank: (.key+1), store: .value.store, revenue: .value.revenue})
'

# Step 3: 用 skill 一键完成 (替代手写 Step 1-2)
emoo skill run store-revenue --store "所有" --month "2026-Q2"
```

### 实战案例：品项销售排名 (排除外卖)

```bash
# Step 1: 拉取品项销售数据
emoo --json data get --max-results 10000 \
  -f '[[{"field":"app_created_at","operator":"gte","value":"2026-04-01T00:00:00+08:00"},{"field":"app_created_at","operator":"lte","value":"2026-06-30T23:59:59+08:00"}]]' \
  > /tmp/q2_items.json

# Step 2: jq 解析 content JSON，按销售金额排名 Top 30 (排除外卖)
jq '.data.results' /tmp/q2_items.json | jq -s '
  map(.content | fromjson? | select(.菜品名称 != null)) |
  flatten |
  group_by(.菜品名称) |
  map({
    name: .[0].菜品名称,
    amount: (map(.销售金额 // 0 | tonumber?) | add)
  }) |
  map(select(.name | test("外卖") | not)) |
  sort_by(-.amount) | .[0:30] |
  to_entries | map({rank: (.key+1), name: .value.name, amount: .value.amount})
'

# Step 3: 流式处理版本 (内存更低)
emoo data get --stream 2>/dev/null \
  -f '[[{"field":"app_created_at","operator":"gte","value":"2026-04-01T00:00:00+08:00"}]]' | \
  jq -c 'select(.content | fromjson? | .菜品名称 != null)' | \
  jq -s 'group_by(.content | fromjson.菜品名称) | ...'
```

### jq 注意事项

- **中文字段名**：jq 不支持中文裸键名，必须用字符串形式：`."菜品名称"` 而非 `{菜品名称: ...}`
- **类型守卫**：对可能非字符串的字段加类型检查：`select(.菜品名称 | type == "string")`
- **tonumber 容错**：数值字段可能为空或非数字，用 `tonumber?` 静默忽略
- **fromjson 容错**：`content` 字段可能不是合法 JSON，用 `fromjson?` 避免中断

---

## 数据模型

### DocDetailInfo

文档搜索结果中的每条记录。

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | integer | EMOO 中文档 ID |
| `app_doc_id` | string | 源应用中文档 ID |
| `title` | string | 文档标题 |
| `url` | string | 访问链接 |
| `content_type` | string | `text` 或 `json` |
| `content` | string | 文档内容，格式取决于 `text_format` 参数 |
| `app_created_at` | string | 创建时间 |
| `app_updated_at` | string | 更新时间 |
| `ws_app` | WsAppInfo | 所属应用信息 |
| `doc_group` | DocGroupInfo | 所属文档组信息 |

### WsUserDetailInfo

通讯录成员信息。

| 字段 | 类型 | 说明 |
|------|------|------|
| `open_id` | string | 成员唯一标识 |
| `user_id` | integer | 用户系统 ID |
| `ws_user_type` | integer | 1=普通成员 2=管理员 3=工作区拥有者 |
| `ws_username` | string | 用户名 |
| `email` | string | 邮箱 |
| `mobile_num` | string | 手机号 |
| `ws_group_list` | array | 所属角色列表 |

---

## 错误码

### 业务错误码 (HTTP 200 + code 字段)

| 错误码 | 说明 | 处理建议 |
|:------:|------|----------|
| `200` | 成功 | — |
| `4006` | workspace 不存在 | 检查 Base URL / 工作区 |
| `4007` | 用户不存在 | 检查 `open_id` |
| `4008` | 应用不存在 | 检查 `ws_app_key` |
| `4012` | 资源不存在 | 检查记录/doc_key/folder 等 |
| `4015` | 参数校验失败 | 看 `data.reason`，用 `emoo schema` 核对 |
| `4029` / `4031` | 角色重名 / 角色不存在 | 检查角色名或 id |
| `4041` | 文件不存在 | 先 confirm 上传 |
| `4042` | 无权限 | 确认当前用户/角色权限 |
| `4044` | 对话 query 为空 | 检查 `-q` |
| `4045` | chat_id 不属于当前用户 | 检查 `--chat-id` |
| `4081` | Agent 不属于当前 workspace | 检查 `ws_agent_key` |
| `4083` | API Token 无效 | 重新执行 `emoo auth login` |
| `4084` | Emoo-User-Id 无效 | 检查 `--user-id` |
| `4092` | ws_agent_key 不存在 | 检查 Agent Key |
| `4113` / `4114` | Tag/快捷方式超限 / Tag 重名 | 删除旧项或改名 |
| `4133` | 表不存在 | 检查 `--table-name` / `--table-key` |
| `4154` | 触发限流 | 按 `data.retry_after` 重试 |
| `4205`-`4210` | folder / 权限策略相关错误 | 检查 folder 层级、role 跨表、open_id |

### HTTP 状态码

| 状态码 | 说明 |
|:------:|------|
| `400` | 请求参数错误 |
| `401` | 认证失败，检查 API Key 或重新登录 |
| `403` | 无权限访问 |
| `404` | 资源不存在 |
| `500` | 服务器内部错误 |

---

## 环境变量

| 变量 | 说明 |
|------|------|
| `EMOO_API_KEY` | API Key（推荐，设置后无需 `--user-id`） |
| `EMOO_CLIENT_ID` | OAuth2 客户端 ID |
| `EMOO_CLIENT_SECRET` | OAuth2 客户端密钥 |
| `EMOO_USER_ID` | 默认 Emoo-User-Id（OAuth2 方式使用） |
| `EMOO_BASE_URL` | API 地址，默认 `https://app.emooai.com/open-api/v1` |

```bash
# API Key 方式
export EMOO_API_KEY=emoo_xxx

# OAuth2 方式
export EMOO_CLIENT_ID=xxx
export EMOO_CLIENT_SECRET=yyy
export EMOO_USER_ID=open_xxx
```

---

## 命令速查

```
emoo auth login [--api-key <key>]          登录 (API Key 推荐 / OAuth2)
emoo auth status                           查看认证状态
emoo auth set-default-user-id <open_id>    设置默认 User ID (OAuth2)
emoo auth set-base-url [<url>]            查看/切换 Base URL

emoo api GET /v1/<path>                    通用 API 透传 (L3, 覆盖 100%)
emoo api POST /v1/<path> -d <json>         通用 POST 透传
emoo schema list                           列出所有 API 端点
emoo schema <endpoint>                     查看端点参数/响应/权限

emoo app list                              列出所有 ws_app_key (含文档组数和文档数)
emoo app doc-groups -k <key>               列出应用的文档组 (分页)
emoo app overview                          遍历文档生成知识地图

emoo skill init                            初始化 + 注册到 Claude Code
emoo skill list                            列出所有 skill
emoo skill show <name>                     显示 skill MD 内容
emoo skill run <name> [--params ...]       执行 skill 搜索
emoo skill create <name>                   创建新 skill (脚手架)
emoo skill register                        注册/取消注册 Claude Code
emoo skill pipeline knowledge-map          生成知识图谱 v2 (字段目录)
emoo skill pipeline knowledge-map --skip-base  只建文档 KM (跳过 Base 表，更快)
emoo skill pipeline intent "各门店单量"    分析意图 → 搜索/聚合方案
emoo skill pipeline search -p plan.json    执行搜索/聚合方案
emoo skill pipeline search -p plan --fallback  聚合无结果时回退搜索

emoo contact list                          获取通讯录成员 (分页+关键词)
emoo contact update <open_id>              更新成员信息 (用户名/扩展信息)
emoo contact batch-get <open_id...>        批量按 open_id 查用户 (≤100)

emoo data search -k <keyword>              搜索数据 (分页+过滤+markdown+自动翻页)
emoo data get [--max-results N] [--stream] 游标分页获取数据 (无 500 上限 + 流式输出)
emoo data aggregate -m count [--group-by]  聚合统计 (count/sum/avg/min/max/values)

emoo chat list                             对话列表
emoo chat create [--title <title>]         创建新对话
emoo chat send -q <query>                  发送消息并获取 AI 回复
emoo chat agent-send --chat-id <id> -c ... Agent 主动推送会话消息

emoo message push -t normal|agent -c ...   推送消息并落待办
emoo message push ... --thread-key <key>   幂等推送 (同单据只保留一条, 重推复活)
emoo message batch -f <json>               批量推送 (≤50)
emoo message status <key...> --status ...  批量核销/复活 (resolved|reopened)
emoo message status-query <key...>         对账查询各收件人状态

emoo todo list [--scope pending|done]      工作项列表 (Tag/状态过滤)
emoo todo create -c <content>              创建自建工作项
emoo todo update <id>                      更新工作项 (状态/截止/Tag/提醒)
emoo todo delete <id>                      删除工作项 (仅自建项)
emoo todo tag-list                         工作项 Tag 列表
emoo todo tag-create -n <name> --color ... 创建 Tag
emoo todo tag-update <id>                  更新 Tag
emoo todo tag-delete <id>                  删除 Tag
emoo todo tag-reorder <id...>              重排 Tag

emoo shortcut list                         个人快捷方式列表
emoo shortcut create -t <title> -u <url>   创建快捷方式
emoo shortcut update <id>                  更新快捷方式
emoo shortcut delete <id>                  删除快捷方式
emoo shortcut reorder <id...>              重排快捷方式

emoo base record-create                    新建记录
emoo base record-update                    更新单条记录
emoo base record-batch-update              批量更新记录
emoo base record-delete                    删除记录
emoo base record-list                      查询记录列表
emoo base table-create -n <name>           创建数据表
emoo base table-list                       获取表列表
emoo base table-update                     更新数据表
emoo base table-delete                     删除数据表
emoo base table-get                        获取表详情
emoo base column-add -n <name> -t <type>   添加列
emoo base column-update                    更新列
emoo base column-delete                    删除列
emoo base permission list                  表权限策略管理

emoo agent list                            Agent 列表
emoo agent create -n <name> -t <type>     创建 Agent
emoo agent create ... --data-auth include_specified_data --ws-app-keys ...  限定数据源
emoo agent get <key>                      Agent 详情
emoo agent update <key>                   更新 Agent
emoo agent delete <key>                   删除 Agent

emoo role list                            角色列表
emoo role create -n <name>                创建角色
emoo role update <id>                     更新角色
emoo role delete <id>                     删除角色
emoo role members-add <id> <open_id...>   批量添加成员
emoo role members-remove <id> <open_id>   移除成员
emoo role members-list <id>               角色成员列表
emoo role batch-get <id...>               批量按 id 查角色 (≤100)

emoo folder list [--folder-id <id>]       列出 folder 内容 (混合 folder/table/doc)
emoo folder create -n <name>              创建 folder (限超管)
emoo folder update -f <id> --name <new>   改名/移动 folder
emoo folder delete -f <id>                删除 folder (子孙级联)

emoo file credentials -f '<files-json>'   获取上传凭证 + file_key
emoo file confirm -f '<files-json>'       确认上传完成 → 24h 下载链接
emoo file download-url <file_key>         获取下载链接 (24h)
emoo file register --file-key <key> ...   登记已上传文件为知识库文件
emoo file delete <doc_key>                删除知识库文件 (软删除)
emoo file permission-get <doc_key>        读取文件权限
emoo file permission-set <doc_key> ...    设置文件权限
emoo file extract <file_key...>           解析文件内容为文本 (≤20)
```

### Agent 管理 (v0.1.7+)

管理 EMOO 第三方集成 Agent（webhook/dify/coze/timus）。

```bash
# 列出所有 Agent
emoo agent list [--page-size 20] [--agent-type webhook]

# 创建 Agent
emoo agent create -n "我的助手" -t webhook -c '{"webhook_url":"https://...","auth_type":"none"}'
emoo agent create -n "Dify助手" -t dify -c '{"base_url":"https://api.dify.ai","api_key":"sk-xxx","file_upload_method":"upload_to_dify"}'
emoo agent create -n "Coze助手" -t coze -c '{"base_url":"https://api.coze.com","access_token":"xxx","bot_id":"123","file_extract_method":"extract_in_coze"}'
emoo agent create -n "Timus助手" -t timus -c '{"base_url":"https://...","access_token":"xxx","agentCode":"a-001"}'

# 查看/更新/删除
emoo agent get <ws_agent_key>
emoo agent update <ws_agent_key> --title "新名称"
emoo agent update <ws_agent_key> --enabled   # 启用
emoo agent update <ws_agent_key> --disabled  # 禁用
emoo agent delete <ws_agent_key> -f          # 强制删除（跳过确认）
```

数据源权限（v0.2.0+）：

```bash
# 仅允许指定数据源（include_specified_data）
emoo agent create -n "受限助手" -t webhook -c '<config>' \
  --data-auth include_specified_data \
  --ws-app-keys <ws_app_key> --doc-group-ids 1,2 --doc-ids 10,11

# 排除指定数据源
emoo agent update <ws_agent_key> --data-auth exclude_specified_data \
  --ws-app-keys <ws_app_key>

# 恢复全部数据
emoo agent update <ws_agent_key> --data-auth all
```

`data_auth` 非 `all` 时 `data_auth_config` 三个列表至少一个非空；`data_auth=all` 时不能传 config。

Agent 配置按 `agent_type` 有不同结构：

| 类型 | 必填字段 | 可选字段 |
|------|----------|----------|
| webhook | `webhook_url` | `auth_type`, `bearer_token`, `custom_headers`, `response_mode`, `timeout`, `chat_history_enabled`, `chat_history_count`, `file_delivery_method` |
| dify | `base_url`, `api_key`, `file_upload_method` (`upload_to_dify`/`upload_to_emoo`) | — |
| coze | `base_url`, `access_token`, `bot_id`, `file_extract_method` (`extract_in_coze`/`extract_in_emoo`) | — |
| timus | `base_url`, `access_token`, `agentCode` | — |

### 角色管理 (v0.1.7+)

管理工作区角色（群组）及成员关系。

```bash
# 列出所有角色
emoo role list [--page-size 20] [--keyword "技术"]

# 创建/更新/删除角色
emoo role create -n "技术部" -d "技术团队"
emoo role update 1 --name "技术一部"
emoo role delete 1 -f

# 成员管理
emoo role members-list 1 [--page-size 50]   # 成员列表 (分页)
emoo role members-add 1 open_xxx open_yyy
emoo role members-add 1 --file members.txt    # 从文件读取 open_id（每行一个）
emoo role members-remove 1 open_xxx

# 批量按 id 查询角色（≤100，按请求顺序返回）
emoo role batch-get 1 2 3
emoo --json role batch-get -f role_ids.json
```

### 表权限管理 (v0.1.7+)

管理 Base 数据表的权限策略。

```bash
# 查看权限
emoo base permission list --table-key tb_xxx
emoo base permission list --table-name "我的表"

# 创建权限策略
emoo base permission create --table-name "我的表" \
  -d "所有人可编辑" \
  --audience-type all \
  --column-perms '{"fld_name":"editable","fld_age":"visible"}'

# 指定受众
emoo base permission create --table-key tb_xxx \
  --audience-type specified \
  --user-open-ids "open_aaa,open_bbb" \
  --group-ids "1,2" \
  --allow-create --no-delete

# 更新/删除
emoo base permission update <role_key> --table-key tb_xxx --allow-create --no-delete
emoo base permission delete <role_key> --table-key tb_xxx -f
```

> **注意**: Agent/Role/Permission/Folder/File 命令需要传 `--user-id <open_id>`（可用 `emoo contact list` 获取），均支持 `--dry-run` 预览请求，删除操作在 `--json` 模式下自动跳过交互确认。

### 文件夹管理 (v0.1.8+)

管理知识库文件夹结构（限 workspace 超管；list 所有成员可用）。

```bash
# 列出 folder 直接 children（混合 folder + table + document，不递归）
emoo folder list                     # 列根级
emoo folder list --folder-id 12      # 列指定 folder 的直接 children

# 创建 folder（同 parent 下名称唯一，≤200 字符）
emoo folder create -n "客户管理"
emoo folder create -n "VIP" --parent-id 12   # 在 folder 12 下创建子 folder

# 更新 folder（改名 / 移动，二选一或都传）
emoo folder update -f 13 --name "VIP 客户"   # 改名
emoo folder update -f 13 --parent-id 20      # 移动到 folder 20 下
emoo folder update -f 13 --to-root           # 移到根 folder

# 删除 folder（子孙级联删除，下属 table/document 上浮到祖父，不删业务数据）
emoo folder delete -f 13 -f
```

### 文件管理 (v0.1.8+)

文件上传/下载全流程：获取凭证 → 客户端直传对象存储 → 确认 → 获取下载链接。

```bash
# 1. 获取上传凭证（1-20 个文件，每个 ≤100MB，凭证 1h 过期）
#    返回 file_key + upload 指令（method=PUT 直传二进制 / method=POST multipart）
emoo file credentials -f '[{"file_name":"report.pdf","file_size":102400,"mime_type":"application/pdf"}]'

# 2. 客户端按 upload 指令直传到对象存储（PUT 二进制 或 POST multipart 表单）

# 3. 确认上传完成，创建文件元数据记录，返回 24h 下载链接
emoo file confirm -f '[{"file_key":"<上一步的file_key>","file_name":"report.pdf","file_size":102400}]'

# 4. 获取下载链接（24h 有效，confirm 返回的链接过期后用此刷新）
emoo file download-url <file_key>
```

> upload 指令的 `method=POST` 时，需按 `form_fields` 构造 multipart 表单，文件字段名见 `file_field`（默认 `file`）。

#### 知识库文件登记与权限

```bash
# 把已上传的文件登记为知识库文件（可归属 folder）
emoo file register --file-key <file_key> --file-name report.pdf --file-size 102400 \
  --folder-id 12 --title "季度报告"

# 删除知识库文件（软删除）
emoo file delete <doc_key> -f

# 读取 / 设置文件权限（整体覆盖）
emoo file permission-get <doc_key>
emoo file permission-set <doc_key> \
  --visible-type specified --visible-user open_aaa --visible-group 3 \
  --deletable-type none
```

`--visible-type` / `--deletable-type` 取 `all` / `none` / `specified`；`specified` 时至少传一个 `--visible-user`/`--visible-group`（或 deletable 对应参数）。

#### 文件内容解析

```bash
# 批量解析为纯文本（≤20 个；pdf/docx/pptx/xlsx/csv/txt/md/html/json/xml）
emoo file extract <file_key1> <file_key2>
emoo file extract -f ./file_keys.txt --output-dir ./extracted
emoo --json file extract <file_key>
```

不走 OCR：图片与纯扫描 PDF 返回空内容；>50MB 文件跳过解析。

---

## 文档维护

远端 API 文档源：`https://open.emooai.com/llms.txt`（llms.txt + 每个端点一份 Markdown，内嵌 OpenAPI YAML）。

```bash
python scripts/sync_api_docs.py        # 抓取远端 + 生成下列文件
python scripts/sync_api_docs.py --check   # 只比对 registry，有差异退出码 1
python scripts/sync_api_docs.py --offline # 复用 .cache/emoo-docs
python scripts/check_coverage.py        # 校验每个端点都有对应 L2 命令
python scripts/test_cli.py              # 登录、查询、账号切换与写入预览（临时配置，无网络）
python scripts/test_pipeline.py         # KM v2 / 聚合意图单测（无网络）
python scripts/smoke_test.py            # 只读接口冒烟测试
```

生成文件（不要手改）：

| 文件 | 用途 |
|------|------|
| `docs/openapi.json` | 合并后的完整 OpenAPI 规范（Apifox 可导入） |
| `src/commands/endpoints.json` | `emoo schema` 的端点注册表（73 个操作） |
| `EMOO_OpenAPI_Documentation.md` | 本文档库的人类可读 API 参考 |

新增端点时在 `scripts/sync_api_docs.py` 的 `KEY_MAP` 中登记 CLI key，脚本会对未登记操作给出警告。

---

## 配置存储

所有配置保存在 `~/.emoo/config.json`：

**API Key 方式**（推荐）：
```json
{
  "api_key": "emoo_xxx",
  "base_url": "https://app.emooai.com/open-api/v1"
}
```

**OAuth2 方式**：
```json
{
  "client_id": "xxx",
  "client_secret": "yyy",
  "access_token": "eyJ...",
  "expires_at": 1778785232,
  "base_url": "https://app.emooai.com/open-api/v1",
  "default_user_id": "open_xxx"
}
```

- API Key 和 OAuth2 互斥，切换时自动清理另一种方式的凭证
- OAuth2 Token 自动管理，无需手动刷新
- 敏感信息仅存储在本地
