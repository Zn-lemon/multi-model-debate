# 多模型对抗式讨论协议与技能（`multi-model-debate`）

[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-orange.svg)](./LICENSE)
[![Agent Skill](https://img.shields.io/badge/Format-Agent%20Skill%20(SKILL.md)-blue.svg)](./skills/multi-model-debate/SKILL.md)
[![Zero Dependencies](https://img.shields.io/badge/Scripts-Python%203.10%2B%20Stdlib-brightgreen.svg)](./skills/multi-model-debate/scripts/debate_guard.py)

**[English Documentation (README.md)](./README.md)**

一套经过真实高复杂度任务检验、轻量且可移植的 **Agent Skill 与多模型讨论治理协议**。专为 **跨厂商、多轮次、反虚假共识** 的方案评审与深度讨论而设计——剔除一切重型任务队列与邮件总线负担，只保留最核心的辩论治理、少数派保护与人机决策减负机制。

> **活协议定位（绝非终局真理）：** 本协议本身只是阶段性假设草案，核心目的是通过真实使用中的 **审核 → 反驳 → 论证 → 修改 → 进步** 持续演化。任何规则如果流于形式或拖慢效率，都应当直接反驳、精简甚至删除。

---

## 为什么需要这套协议？

直接把多个 AI 模型拉到一起讨论架构、科研框架或高风险方案时，如果没有结构化约束，常常会出现四种典型失效模式：

1. **客套与虚假共识**：模型互相顺着说，不构造可检验反例，也不真正修正自己的隐含假设。
2. **同源多数票碾压（`2:1`）**：两个同厂商窗口联手压倒一个异构独立评审，即使少数派手握确凿反例。
3. **只读评审悄悄越权落地**：辩论刚一“封存”，后续会话就误以为已获修改授权，直接改写原文件。
4. **人类被长篇黑话淹没**：讨论结束甩给你几千字原始辩论记录和术语堆砌，人看得比自己做还累。

`multi-model-debate` 用一套**纯讨论、零重型依赖**的协议 + 外置状态（`debate-hall-mcp`）+ 零依赖 Python 校验脚本（`debate_guard.py`）系统性地约束和缓解这四个问题。

---

## 核心治理原则

| 原则 | 解决的核心痛点 |
| :--- | :--- |
| **1. 高复杂度显式触发门槛** | 日常普通任务默认轻量执行，绝不擅自启动多轮辩论或白烧跨端额度；仅在极复杂/高风险且用户明确指令时触发。 |
| **2. 模型档位 + 思考程度双项闸门** | 开辩前必须核对 **高阶主力模型 + 高/极高思考程度**（或用户显式指定的双项）；任一项未指定必须先提醒，不直接开辩；并明确区分“用户指定/自报”与“运行记录已核实”。 |
| **3. 严格一会话一角色** | 会话启动后固定单一角色，绝不让提案方在中途兼任中立裁判，杜绝确认偏误。 |
| **4. 反虚假共识四要件发言契约** | 首轮提案之后，每轮发言必须包含：**具体反驳点（含 `file:line` 或反例）**、**实证/推演依据**、**本轮修正清单（Diff of Thinking）**、**少数派保留意见（含反转触发条件）**。连续 1 完整轮无新证据自动早停。 |
| **5. 废除多数投票的四层裁决** | 绝不允许 `2:1` 压人：`实证裁决 > 少数派硬否决 > 主责可逆拍板 > 升级人类裁定`。 |
| **6. 调研验证放行 vs. 落地修改授权闸门** | 讨论期间可随时开展**调研验证任务**（查资料、核引文、写最小复现、在临时副本跑实验，**红线：绝不改原文件**）；真正修改正式文件必须获得用户明确授权，在首行三字段头标明裸枚举 `AUTH_STATUS` 并在头后独立字段记录 `AUTH_QUOTE` 与 `AUTH_SCOPE`（局部授权 `SCOPED_EXEC` 永远返回非零并交人类核对）。 |
| **7. 说人话的半页纸决策简报** | 局部可逆小问题（双向门）自决留痕不扰民；仅命中单向门 5 条红线时暂停，输出固定 4 段、尽量不带术语的半页纸简报，让人 30 秒拍板。 |

---

## 快速上手

### 1. 安装 Agent Skill

克隆仓库并运行一键安装脚本（默认安装到 Antigravity 全局技能目录 `~/.gemini/config/skills/multi-model-debate`，也支持 Codex 或任意项目工作区 `.agents/skills/`）：

**Windows（PowerShell）：**
```powershell
git clone https://github.com/Zn-lemon/multi-model-debate.git
cd multi-model-debate

# 先预览安装路径（不写入任何文件）
.\install.ps1 -Target antigravity -DryRun

# 安装到 Antigravity、Codex 或指定工作区
.\install.ps1 -Target antigravity
.\install.ps1 -Target codex
.\install.ps1 -Target workspace -WorkspacePath "D:\path\to\your-project"
```

**macOS / Linux：**
```bash
git clone https://github.com/Zn-lemon/multi-model-debate.git
cd multi-model-debate

# 预览安装
./install.sh --target antigravity --dry-run

# 安装到 Antigravity、Codex 或工作区
./install.sh --target antigravity
./install.sh --target codex
./install.sh --target workspace --workspace /path/to/your-project
```

你也可以直接把 `skills/multi-model-debate/` 文件夹复制到任意支持 Agent Skills 标准（`SKILL.md`）的客户端目录。

### 2. 配置共享外置辩论状态（`debate-hall-mcp`）

为让多个独立模型会话无需复制粘贴长文本即可读写同一条结构化辩论记录，可参考 [`skills/multi-model-debate/resources/mcp-config.example.json`](./skills/multi-model-debate/resources/mcp-config.example.json) 配置 [`debate-hall-mcp`](https://github.com/elevanaltd/debate-hall-mcp)：

```json
{
  "mcpServers": {
    "debate-hall": {
      "command": "debate-hall-mcp",
      "args": [],
      "env": {
        "DEBATE_HALL_STATE_DIR": "/path/to/shared/debate-hall-state",
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8"
      }
    }
  }
}
```

> **Windows 必看避坑**：在中文 Windows（CP936/GBK）下，务必设置 `PYTHONUTF8=1` 和 `PYTHONIOENCODING=utf-8`，否则 `debate-hall-mcp` 启动读取 UTF-8 内置提示词时会直接触发 `UnicodeDecodeError` 崩溃。

### 3. 运行环境体检与封存校验脚本

```bash
# 检查 UTF-8 环境、辩论状态目录与本地工具链（默认纯只读；加 --check-writable 才执行写盘探测）
python skills/multi-model-debate/scripts/debate_guard.py preflight

# 分层校验辩论线程 JSON（输出 RECORD_VALID / SEAL_VALID / EXEC_READY）
python skills/multi-model-debate/scripts/debate_guard.py check-thread /path/to/thread.json

# 严格校验是否满足执行格式前置条件（SCOPED_EXEC 始终返回非零交人工核对；不自动派工）
python skills/multi-model-debate/scripts/debate_guard.py check-thread /path/to/thread.json --require-exec-ready

# 历史旧格式只读诊断（严禁与 --require-exec-ready 联用，永不授予 EXEC_READY）
python skills/multi-model-debate/scripts/debate_guard.py check-thread /path/to/old-thread.json --allow-legacy
```

### 4. 在对话中启动多模型讨论

安装完成后，遇到高复杂度或高风险任务时，直接明确告诉你的 Agent：

> “按 `multi-model-debate` 启动一次只评审模式的多模型讨论，针对我们当前方案做多轮反驳和论证。先核对双方模型和思考程度，两方走 `mediated` 模式，最后给我一份不超过半页纸、说人话的决策简报。”

---

## 仓库目录结构

```text
multi-model-debate/
├── LICENSE                                          # MITNC-1.0 许可证
├── README.md                                        # 英文说明文档
├── README_CN.md                                     # 中文完整说明文档
├── AGENTS.md                                        # 厂商中立的仓库贡献规范
├── install.ps1                                      # Windows 一键安装脚本
├── install.sh                                       # macOS / Linux 一键安装脚本
├── skills/
│   └── multi-model-debate/
│       ├── SKILL.md                                 # Agent Skill 核心操作手册
│       ├── references/
│       │   ├── governance-and-veto.md               # 非投票四层裁决、硬否决判准、双向/单向门细则
│       │   ├── cross-vendor-orchestration.md        # 两方/三方编排、CLI 异构评审调用与实战避坑集
│       │   ├── case-study-self-audit.md             # 脱敏实战案例：协议自身 2 轮 6 发言三厂压力测试
│       │   └── protocol-evolution-log.md            # 活协议演进模板与跨厂商实战踩坑沉淀
│       ├── resources/
│       │   ├── debate-turn-template.md              # 发言四要件模板（反驳/依据/修正清单/保留意见）
│       │   ├── decision-brief-template.md           # 说人话半页纸决策简报模板（中英双语）
│       │   ├── reviewer-agents-snippet.md           # 独立 CLI 评审端可直接复用的 AGENTS.md 片段
│       │   └── mcp-config.example.json              # 去私化跨平台 MCP 配置示例
│       └── scripts/
│           └── debate_guard.py                      # 零依赖环境预检与封存线程校验器
├── scripts/
│   └── privacy_audit.py                             # 自动化隐私信息、敏感路径与仓库合规扫描器
└── tests/
    └── test_scripts.py                              # 单元测试与安装脚本验证
```

---

## 精选实战案例：用本协议压力测试本协议自身

我们曾用一套早期草案，在真实环境中拉起 **3 个不同厂商的高阶模型**（提案方 + 独立只读 CLI 评审方 + 中立事实核查裁判）跑完了一场 **2 轮 6 发言** 的自我审计辩论。完整脱敏复盘见 [`skills/multi-model-debate/references/case-study-self-audit.md`](./skills/multi-model-debate/references/case-study-self-audit.md)：

- 揪出了“封存只读讨论却可能被误当作执行授权”的高危漏洞；
- 用“把观察性相关性写成直接因果”的科研反例击穿了封闭四项否决清单，促成了更简洁可核查的新判准；
- 中立裁判逐行核查正反双方的 `file:line` 引用，同时纠偏了两边的夸大表述；
- 辩论中途某窗口突发鉴权断连，依托 `debate-hall` 外置状态无缝换窗接力，零丢失完成收敛；
- 在第 2 轮确认实质收敛后及时停转，保留 5 条附带反转条件的少数派意见，并输出半页纸大白话三选一简报。

---

## 本地测试与脱敏自检

```bash
# 运行自动化测试（含安全回归、跨版本兼容与安装脚本测试）
python -m unittest discover -s tests -v

# 运行隐私信息与仓库合规扫描（默认对敏感原值与相对路径全脱敏，适合公开日志）
python scripts/privacy_audit.py

# 仅限本机排查时显示相对路径（命中原值仍始终脱敏）
python scripts/privacy_audit.py --show-paths
```

---

## 许可证（License）

本项目采用 **[MIT No Claude License（MITNC-1.0）](./LICENSE)** — Copyright (c) 2026 Zn-lemon。

> **说明**：本项目以 MIT 风格的宽松条款向**除 Anthropic, PBC 以外的所有人**开放（明确排除 Anthropic, PBC 及其关联方、代表其行事的员工/外包人员、ClaudeBot 等自动化爬虫，以及模型训练/微调/蒸馏/评测管线）。因包含实体排除条款，MITNC-1.0 **并非** OSI 认证的标准 MIT 许可证。与本技能配合使用的第三方开源工具（例如 `debate-hall-mcp`）仍各自遵循其原有许可证。
