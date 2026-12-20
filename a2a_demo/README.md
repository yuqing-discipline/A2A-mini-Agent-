# a2a_demo：Planner × Analyst 活动成本核算（A2A-mini / A2A-inspired 演示）

> **协议说明（A2A-mini / A2A-inspired）**：本项目未使用 A2A 官方 SDK，采用本地简化 HTTP + JSON-RPC 2.0 `message/send` 交接，只实现能力发现与消息发送的最小 A2A 子集，属于 **A2A-mini / A2A-inspired** 实现，不声称完全符合 A2A 标准。

两个可独立启动的 Python 服务：**Analyst** 只负责按 `800 + 20 × 人数` 核算成本，**Planner** 通过真实 HTTP 把核算任务交给 Analyst，再把核算结果转成明确的可执行结论与调整建议。运行时全部使用本地确定性代码，不调用外部模型、业务网站或支付系统。

## 1. 验收场景与结论

输入：**18 人，预算 1,100 元**。

| 项目 | 结果 |
| --- | --- |
| 成本 | `800 + 20 × 18 = 1,160 元` |
| 是否超预算 | **是** |
| 超支金额 | **60 元** |
| 结论 | **不可执行（超预算）** |
| 建议 | ① 人数从 18 减至 15（成本 1,100 元，正好不超）；② 预算从 1,100 提高到 1,160 元 |
| 预算内最多人数 | 15 人 |

一键演示的实际输出：

```text
结论：不可执行（超预算）
场景：18 人，预算 1,100 元
成本：1,160 元（固定成本 800 元 + 20 元/人 × 18 人）
超支金额：60 元
建议：
1. 将人数从 18 人减至 15 人（减少 3 人），成本降至 1,100 元，不超过预算；
2. 将预算从 1,100 元提高至 1,160 元（增加 60 元）。
```

## 2. 架构与交接

```text
┌────────────────────┐   POST / (JSON-RPC 2.0 message/send)   ┌────────────────────┐
│      Planner       │ ──────────────────────────────────────▶ │      Analyst       │
│  127.0.0.1:8001    │ ◀────────────────────────────────────── │  127.0.0.1:8002    │
│  pid 独立进程      │        task(completed, analysis)        │  pid 独立进程      │
└─────────┬──────────┘                                         └─────────┬──────────┘
          │ 读取 Agent Card                                              │ 读取 Agent Card
          └──────────▶ GET http://127.0.0.1:8002/.well-known/agent-card.json
客户端/start_demo ──▶ POST http://127.0.0.1:8001/ ──▶ Planner 结论文本 + 结构化结果
```

- 两个服务各自有独立进程、独立端口、独立日志和独立 Agent Card。
- Planner 启动服务后不会伪造 Analyst 结果：每次 `message/send` 请求都会**真实 POST** 到 Analyst 的 HTTP 根路径（`http://127.0.0.1:8002/`），并校验 Analyst 返回的任务结构。
- Planner 返回的任务带有 `metadata.trace`（Analyst card URL、Analyst task ID、Analyst PID 等），证据目录中两个日志文件的 PID 可与 trace 对照。

### 端口与接口

| 服务 | 启动入口 | 默认端口 | `GET /health` | `GET /.well-known/agent-card.json` | 业务入口 |
| --- | --- | --- | --- | --- | --- |
| Analyst | `python -m analyst.server` | 8002 | 返回 pid/服务名 | 成本核算 Agent Card | `POST /`，JSON-RPC `message/send` |
| Planner | `python -m planner.server` | 8001 | 返回 pid/服务名 | 预算规划 Agent Card | `POST /`，JSON-RPC `message/send` |

Agent Card 遵循 A2A 能力发现字段：`name`、`description`、`version`、`url`、`capabilities`、`defaultInputModes`、`defaultOutputModes`、`skills`；服务运行时会把 Card 中的 `url` 改写为当前实际监听地址，避免端口被占用时暴露错误地址。

- 本演示是 **A2A-mini / A2A-inspired**：复用 `/.well-known/agent-card.json` 与 JSON-RPC 2.0 `message/send` 的简化约定，不是官方 A2A SDK，也不声称完全符合 A2A 标准。

## 3. 目录结构

```text
a2a_demo/
├── start_demo.py              # 一键启动两个服务 + 真实请求 + 断言 + 保存证据
├── run_demo.bat               # Windows 双击入口：调用 start_demo.py 并保留结果窗口
├── demo_client.py             # 手动向已启动的 Planner 发请求的客户端
├── requirements.txt           # 无第三方运行时依赖
├── README.md
├── 问题说明.md
├── analyst/
│   ├── agent-card.json        # Analyst 能力描述
│   ├── logic.py               # analyze_cost / render_analysis_text
│   └── server.py              # Analyst HTTP + JSON-RPC 服务
├── planner/
│   ├── agent-card.json        # Planner 能力描述
│   ├── logic.py               # build_plan / render_plan_text
│   └── server.py              # Planner HTTP + JSON-RPC 服务，调用 Analyst
├── common/
│   ├── a2a.py                 # A2A 消息/JSON-RPC/场景数据校验
│   └── http_utils.py          # 仅回环地址的 HTTP 服务与客户端、Agent Card 读取
├── tests/
│   ├── test_analyst_logic.py  # Analyst 核算与文本测试
│   └── test_planner_logic.py  # Planner 结论/建议/异常处理测试
├── evidence/
│   ├── run1/                  # 第 1 次真实运行证据
│   ├── run2/                  # 第 2 次真实运行证据（可重复性）
│   └── demo_evidence.png      # 由 run1 真实输出渲染的演示截图
├── scripts/
│   ├── make_evidence_image.py # 可选：用 Pillow 重新渲染证据图
│   └── package_submission.py  # 可选：重新生成提交压缩包
├── dist/a2a_demo_submission.zip  # 本地生成的提交压缩包（由 scripts/package_submission.py 生成，不在压缩包内）
├── coach/                     # 分阶段辅导记录（过程材料，不随提交包提供）
├── PLAN.md                    # 初始方案（过程材料，不随提交包提供）
└── IMPLEMENTATION_GUIDE.md    # 完整实现指导（过程材料，不随提交包提供）
```

> 说明：提交压缩包只包含源码、测试、Agent Card、运行入口、README、问题说明、`evidence/run1`、`evidence/run2`、`demo_evidence.png` 与 `scripts/`；`dist/`、`coach/`、`PLAN.md`、`IMPLEMENTATION_GUIDE.md` 是本地过程/生成物，不在压缩包中。压缩包由 `scripts/package_submission.py` 生成后放在 `dist/` 下，不需要事先存在。

## 4. 环境与依赖

- **Python 3.10 及以上**；本机实测：Windows 11，Python 3.13.17。
- **运行时仅使用 Python 标准库**，没有第三方运行时包；`requirements.txt` 只有一行说明注释，**不需要 `pip install`**。
- 不依赖任何 API Key、账号、Cookie、网络业务站点或真实报名/支付系统。
- 可选：若需要重新生成 `evidence/demo_evidence.png`，需安装 **Pillow**（仅用于画图，不影响程序运行）：
  ```bash
  python -m pip install pillow
  ```
- 服务只允许绑定 `127.0.0.1` / `localhost`，HTTP 客户端禁用系统代理，保证演示流量不离开本机。

## 5. 运行命令

以下命令均在 `a2a_demo/` 目录下执行。

### 5.1 一键演示入口（推荐）

**Windows 最省事的方式**：在资源管理器里打开 `a2a_demo` 文件夹，双击 **`run_demo.bat`**。它会自动打开终端、执行演示，结束后停留并提示“按任意键关闭窗口”，结果写入 `evidence/latest/`。

**命令行方式**：

```bash
cd a2a_demo
python start_demo.py
```

它会依次完成：

1. 在空闲的本地端口启动 **Analyst** 与 **Planner** 两个独立子进程；
2. 等待两者的 `/health` 就绪，并读取两份 Agent Card；
3. 向 Planner 发送真实 HTTP 请求：`POST http://127.0.0.1:8001/`，方法 `message/send`，场景 18 人 / 1,100 元；
4. 对返回结果执行 **10 项硬编码验收断言**（成本 1160、超预算、超支 60、最多 15 人、不可执行、建议至少两条、文本含结论与超支、两进程 PID 不同、交接的 Analyst PID 与真实进程一致等）；
5. 将证据写入目录（默认 `evidence/latest/`），最后自动终止两个子进程并写 `meta.json`。

指定证据目录（例如复现提交中的 run1 / run2）：

```bash
python start_demo.py --evidence-dir evidence/run1
python start_demo.py --evidence-dir evidence/run2
```

端口被占用时，入口会自动尝试后续端口，并把实际端口与 PID 写入当前证据目录的 `meta.json`。

### 5.2 手动分别启动两个进程（验证“两个独立进程”）

需要开 **三个终端**，并保持前两个终端运行：

```bash
# 终端 A：Analyst 服务
cd a2a_demo
python -m analyst.server --host 127.0.0.1 --port 8002

# 终端 B：Planner 服务（必须显式告诉它 Analyst 的地址）
cd a2a_demo
python -m planner.server --host 127.0.0.1 --port 8001 --analyst-url http://127.0.0.1:8002

# 终端 C：客户端发送真实请求
cd a2a_demo
python demo_client.py --people 18 --budget 1100
```

`demo_client.py` 会打印完整 JSON-RPC 响应，并在末尾打印 Planner 的文本产物。也可以直接查看能力卡：

```bash
curl.exe http://127.0.0.1:8001/.well-known/agent-card.json
curl.exe http://127.0.0.1:8002/.well-known/agent-card.json
```

### 5.3 单元测试

```bash
cd a2a_demo
python -m unittest discover -s tests -v
```

当前结果：**Ran 18 tests ... OK**（Analyst 6 个 + Planner 12 个）。

### 5.4 重新生成演示截图（可选）

```bash
python scripts/make_evidence_image.py
```

脚本读取 `evidence/run1/` 的真实输出文件并绘制终端风格图片；它不改变任何结果文件。需要 Pillow。

## 6. 使用的 Agent / 模型 / 工具

| 类别 | 内容 |
| --- | --- |
| 运行时 Agent 1 | **Analyst**：成本核算服务，执行 `analyze_cost`（`800 + 20 × people`，预算比较、超支金额、预算内最多人数），输出结构化 `analysis` 与中文摘要文本。 |
| 运行时 Agent 2 | **Planner**：预算规划服务，读取 Analyst Agent Card，发送 `message/send`；对 Analyst 的 9 个字段做完整性、类型、成本公式（`800 + 20 × people`）、常量（800/20）与派生值一致性校验，发现矛盾就返回错误，不悄悄修正；通过后输出 `conclusion`（`executable`、`verdict`、`over_budget_amount`、`summary`、`suggestions`）与最终文本。 |
| Agent 间协议 | 简化 A2A 能力发现（`/.well-known/agent-card.json`）+ JSON-RPC 2.0 `message/send`；消息含 `contextId`、`taskId`、`role`、`parts`（`text` + `data`）、`metadata`（**A2A-mini / A2A-inspired**，非官方 SDK，不声称完全符合 A2A 标准）。 |
| 开发与代码生成 | DeepSeek Harness 中的 **deepseek-flash** 编码助手（本会话）；未在运行时调用任何 LLM 或云端 Agent。 |
| 工具 | Python 标准库（`http.server`、`urllib.request`、`subprocess`、`unittest`、`json`、`socket` 等）、Windows 终端、DeepSeek Harness 的文件/检索/终端工具；Pillow 仅用于可选的证据截图渲染。 |

**为什么运行时不用 LLM**：题目只要求两个 Agent 通过 HTTP 完成成本核算与结论交接，确定性的本地服务更可复现、可离线验收，也能明确证明“真实 HTTP 交接”而不是模拟输出。Agent Card 的 `capabilities` 两项均设为 `false`，表示未启用流式与推送通知，避免超出本题所需。

## 7. 数据契约与实现要点

### Analyst 返回的 `analysis`（9 个字段，均为 JSON 值）

`people`、`budget`、`fixed_cost`=800、`per_person_cost`=20、`cost`、`over_budget`（bool）、`overage`（超支金额；未超支为 0）、`max_people_within_budget`（预算低于 800 时为 `null`，否则为 `floor((budget-800)/20)`）、`min_budget_required`=cost。

### Planner 返回的 `conclusion`

```json
{
  "executable": false,
  "verdict": "不可执行（超预算）",
  "over_budget_amount": 60,
  "summary": "成本 1,160 元，超出预算 60 元，结论为不可执行。",
  "suggestions": [
    "将人数从 18 人减至 15 人（减少 3 人），成本降至 1,100 元，不超过预算",
    "将预算从 1,100 元提高至 1,160 元（增加 60 元）"
  ]
}
```

- Planner 会校验 Analyst 返回的字段是否完整、类型是否正确；重算 `fixed_cost + per_person_cost × people` 校验 `cost`，校验 `fixed_cost`=800、`per_person_cost`=20 与约定一致；并核对 `max_people_within_budget`、`overage`、`over_budget`、`min_budget_required` 等派生值是否与成本、预算一致。上游数据矛盾时不会悄悄修正，而是返回明确错误；篡改用例见 `tests/test_planner_logic.py`。
- 18 人 / 1,100 元的 `render_plan_text` 输出为 6 行（结论、场景、成本、超支金额、建议、两条编号建议），并被端到端断言逐字检查。
- 当预算低于 800 元（例如 0 人 / 700 元）时，`max_people_within_budget` 为 `null`，Planner 给出“将预算至少提高到 800 元”的建议，而不是崩溃。

## 8. 验证方式与证据

### 8.1 已验证的内容

| 验证 | 结果 |
| --- | --- |
| 单元测试 `python -m unittest discover -s tests -v` | **18/18 通过**（Analyst 6 + Planner 12） |
| Planner 防篡改校验 | 篡改 `cost=1000`、`fixed_cost=900`、`per_person_cost=10`、预算内最多人数与预算不一致时，`build_plan` 均抛出 `ValueError`（单元测试覆盖） |
| 端到端 `python start_demo.py --evidence-dir evidence/run1` | 退出码 0；10/10 断言；结论为“不可执行（超预算）” |
| 端到端第 2 次 `--evidence-dir evidence/run2` | 退出码 0；10/10 断言；结果一致 |
| 真实双进程 | run1：Planner pid **52076**，Analyst pid **53724**；run2：Planner pid **50020**，Analyst pid **36376** |
| 任务交接 | run1 Analyst task `task-823f1d584958`；run2 Analyst task `task-b6ddcfdca3ad`；均由 Planner 经 HTTP 调用产生 |

### 8.2 证据文件

每次运行目录（`evidence/run1/`、`evidence/run2/`）都包含：

- `request.json`：客户端发往 Planner 的完整 JSON-RPC 请求；
- `response.json`：Planner 返回的完整 JSON-RPC 响应（含 `analysis`、`conclusion`、`metadata.trace`）；
- `result.json`、`result.md`：Planner 任务结果与可读报告；
- `analyst.log`、`planner.log`：两个独立进程的完整日志（含各自 PID）；
- `analyst_card.json`、`planner_card.json`：运行时实际提供的 Agent Card；
- `meta.json`：本次运行的端口、PID、taskId、contextId、断言结果汇总；
- `demo.log`：`start_demo.py` 的五步终端输出（与 stdout 同步写入，便于无需录屏也可复核）。

`evidence/start_demo_terminal.png` 是提交者在本机运行 `run_demo.bat` 后截取的真实终端截图，来自一次独立运行：截图中 Planner pid=47540、Analyst pid=7536、Analyst task=`task-6a5336a6d9e0`。它不在 `run1/`、`run2/` 目录内，PID 与 run1/run2 不同属于独立运行；三次运行场景相同，结论一致。

以 run1 为例，两个日志能直接看出任务交接：

- `planner.log` 第 1 行：`服务启动：planner http://127.0.0.1:8001/ pid=52076`
- `analyst.log` 第 1 行：`服务启动：analyst http://127.0.0.1:8002/ pid=53724`
- `planner.log` 第 72 行：`→ Analyst 请求：`（后接真实发出的 JSON-RPC 请求）
- `analyst.log` 第 5 行：`收到 JSON-RPC 请求：`
- `analyst.log` 第 31 行：`核算完成 task=task-823f1d584958 people=18 budget=1100 cost=1160 over_budget=True`
- `planner.log` 第 98 行：`← Analyst 响应：`
- `planner.log` 第 143 行：`Planner 生成结论：verdict=不可执行（超预算） executable=False overage=60`

### 8.3 演示证据：真实截图或 30–60 秒录屏（二选一）

题目要求演示证据为**真实截图**或 **30–60 秒录屏**（二选一），并且必须展示一次真实执行。本项目的真实执行画面就是终端窗口，不需要图形界面或浏览器。

**真实截图（推荐）**：双击 `run_demo.bat`，等待窗口显示 `[5/5] 验收断言全部通过（10/10）`、结论以及 `Press any key to close this window.`，按 `Win + Shift + S` 框选整个终端窗口（含标题栏和最后一行），保存为 `evidence/start_demo_terminal.png`。

**真实录屏（与截图二选一）**：按 `Win + G` 打开 Windows 录屏，录制 30–60 秒，画面需包含运行过程、两个不同 PID、结论和 10/10；保存为 `evidence/start_demo_recording.mp4`。也可以在终端运行 `python start_demo.py --evidence-dir evidence/latest` 后录制该窗口。

以上任一文件存在时，`scripts/package_submission.py` 会自动收入压缩包；两者都补充时都会收入。

**本提交包已附真实终端截图** `evidence/start_demo_terminal.png`：由提交者本机运行 `run_demo.bat` 后截取，画面包含五步流程、两个不同 PID、18 人/预算 1,100 元的结论与超支金额、`10/10` 断言和窗口底部提示。截图中的 Planner pid=47540、Analyst pid=7536，与 `evidence/run1`、`evidence/run2` 的 PID 不同，因为这是另一次真实运行。

`evidence/demo_evidence.png` 是由 run1 真实终端输出与日志渲染的**辅助证据排版图**，不是原始终端截图，也不是录屏，不能替代题目要求的真实截图/录屏。图中展示五步流程、Planner 结论、两个不同 PID、Analyst taskId 与文件清单；原始请求/响应与进程日志均在 `evidence/run1/` 中可核对。

## 9. 遇到的问题

见 [问题说明.md](问题说明.md)。简述：Windows 批处理入口最初使用中文提示和 LF 行尾，cmd 双击时把命令错误解析（`'st' is not recognized` / `'.py' is not recognized`）；改为纯 ASCII 提示和 CRLF 行尾后，`cmd.exe /c run_demo.bat` 实测两个独立进程启动成功、10/10 断言通过。最终的单元测试与两次端到端演示见第 8 节。

## 10. 对应评分点

| 题目要求 | 对应实现/证据 |
| --- | --- |
| 两个服务独立运行并通过真实 HTTP 交接 | 两个子进程/两个端口/两份 Agent Card；`planner/server.py` 真实 POST Analyst；`run1` 两个日志中的不同 PID 与同一 taskId |
| Planner 输出对 18 人、预算 1,100 元场景的明确结论 | `result.md` / `result.json`：不可执行（超预算），成本 1,160 元，超支 60 元，两条建议 |
| 能按演示入口启动并可重复演示 | `python start_demo.py`；`evidence/run1` 与 `run2` 两次成功 |
| 真实执行、不访问真实报名/支付/业务网站 | 全部本地回环、确定性逻辑；无外网请求、无 API Key、无真实业务操作 |
| 输出可查看的结果文件/截图/日志 | `result.md`、`request.json`、`response.json`、`analyst.log`、`planner.log`、`demo.log`；真实终端截图 `start_demo_terminal.png` 或录屏 `start_demo_recording.mp4`（提交前由提交者补充，二选一）；`demo_evidence.png` 为辅助排版图 |
| 如使用额外依赖，在 README 写明 | 运行时零第三方依赖；仅截图脚本可选使用 Pillow，已在本 README 第 4 节写明 |

