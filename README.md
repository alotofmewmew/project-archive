# Project Archive · 项目归档

![Project Archive 项目归档小队的玩具房全景，多位 Agent 分工盘点积木、记录搭法、整理和展示小火车](docs/images/toy-room.png)

**让下一个接手的人知道，哪个版本值得保留、当初为什么这样做、怎样把工程重新跑起来。**

一个面向 AI Agent 的项目收尾 Skill。适用于程序、游戏、音乐、图片、视频和混合工程。用 Markdown 写给人看，用 JSON / JSONL 留下可检索的依据。自带离线素材筛选页和基于 Python 标准库的 ZIP 恢复工具。

[使用说明](skills/project-archive/SKILL.md) · [功能漫画](#从盘点到恢复验证) · [会话与经验](#会话原文与经验整理) · [项目类型与文档指南](skills/project-archive/references/field-guide.md) · [命令与数据格式](skills/project-archive/references/workflow.md) · [English](#english)

## 开始使用

将 [skills/project-archive](skills/project-archive) 整个文件夹复制到 Agent 的 Skills 目录。Codex 默认可放在 `~/.codex/skills/project-archive`。已安装同名版本时请先核对差异。也可以直接让支持文件读取的 Agent 阅读 `SKILL.md`，按需读取引用文件。

> 使用 $project-archive 整理当前项目。先收集这个目录和我指定的会话，列出尚未找到的资料，整理项目复盘草稿给我看。我要自己挑选对外展示的素材。文档确认后再准备归档方案。

## 从盘点到恢复验证

<p align="center">
  <a href="docs/images/restore-comic.png">
    <img src="docs/images/restore-comic.png" width="600" alt="归档后，还能跑吗？归档小队盘点积木、记录搭法、打包，再按图纸拼回小火车，让它重新跑起来。">
  </a>
</p>

### 七个阶段，三次确认

| 阶段 | 产物 | 用户决定 |
|---|---|---|
| 1　收集 | 会话、工程、外部依赖与未取得资料的清单 | 补充范围 |
| 2　文档 | 创作思路、技术选择、用户反馈、迭代、失败与恢复说明 | **确认文档和目的地** |
| 3　盘点 | 每组文件的来源、功能、大小、保留与清理理由 | 核对遗漏 |
| 4　筛选 | 本地预览、批量标记、可跨会话读取的选择记录 | 调整取舍 |
| 5　方案 | 入包清单、未入包内容、预计体积和清理候选 | **确认归档方案** |
| 6　验证 | ZIP、SHA-256、全量恢复副本、功能测试结果 | 查看能恢复到什么程度 |
| 7　清理 | 精确到文件的最终报告与执行前复核 | **单独批准删除** |

只想复盘、交接或做备份，可以提前结束。脚本不会删除源文件。清理候选需要用户显式标记，并通过独立的最终复核。状态改变后重新检查相关确认。批准记录由 Agent 根据真实决定填写，不提供身份认证。

## 会话原文与经验整理

从 v0.2.0 开始，整理会话时也会追踪一条经验是怎样产生的、后来改了什么、哪些内容值得带到下个项目。

| 私有会话包 | 保存内容 |
| --- | --- |
| **标准保存（默认）** | 用户、助手与协作 Agent 的可见原文，关键工具记录和附件索引 |
| **完整保存（用户选择）** | 在标准模式基础上保留可取得的其他合规工具记录、附件原件和经核对的原始导出 |

每条经验可以**单独留存、选入项目文档，或两者兼选**。例如某次反馈促成了 `AGENTS.md` 修订，可以将前后版本和补丁单独保存，文档只写改动原因。值得固化的记忆和新产生的 Skill 也能保留来源、适用范围与状态。是否应用这些改动由用户另外决定。

原文和经验原件分装成私有 ZIP，能单独校验和恢复。项目包只收入选定的经验文字。私有资料未加密，保存在受控位置。缺少原文或附件时记录缺口。[查看格式与操作](skills/project-archive/references/history.md)

## 用虚构工程试跑

![虚构项目的离线筛选页](examples/review.png)

以下命令从仓库根目录运行。Python 3.10+，无需安装依赖。示例会在一个新目录生成五个文件，包括共享色板、PNG 草图、提示音和可讨论清理的验证日志。

```sh
python -X utf8 examples/demo.py ../orbit-trial
python -X utf8 skills/project-archive/scripts/collect.py ../orbit-trial/case
python -X utf8 skills/project-archive/scripts/review.py ../orbit-trial/case docs
```

打开输出的报告和 `case/notes` 正文。按 [分阶段命令](skills/project-archive/references/workflow.md) 记录真实的文档确认，然后运行 `gallery` 查看与上图相同的示例。示例预先准备好了盘点数据，实际项目由 Agent 依据真实资料填写。

要试用会话与经验功能，另用以下示例。包含虚构对话、记忆候选、规则改动、Skill 草案和一条只进文档的经验。

```sh
python -X utf8 examples/history_demo.py ../history-trial
python -X utf8 skills/project-archive/scripts/review.py ../history-trial/case history
python -X utf8 skills/project-archive/scripts/review.py ../history-trial/case docs
```

## 能力边界

- 会话和笔记由 Agent 通过已有授权收集和写入。缺少连接器时使用指定导出。不会擅自读取所有会话或同步整个笔记库。
- 私有工作目录存放审批记录、本机路径和报告。请勿发布它。默认 ZIP 只包含明确选中的文件、文档与索引。归档前仍需检查隐私、许可和工程内的外部引用。
- 归档工具面向普通文件。涉及符号链接、权限、数据库快照、外置采样库或原生插件时，需要补充工程专用步骤。按用途提取的文件不一定能独立运行。
- 开发检查可用 `python -X utf8 -m unittest discover -s tests`。测试使用独立的临时目录。

## English

Project Archive is an agent skill for closing a project without losing the reasoning behind it. It covers source discovery, documentation, media selection, verified ZIP recovery and a separate final review of cleanup candidates.

Copy [skills/project-archive](skills/project-archive) into your agent's skills directory, or ask your agent to read its `SKILL.md` and respond in your preferred language. The guide and review UI are in Chinese. The Python 3.10+ helpers have no third-party runtime dependencies.

Standard mode keeps verbatim visible conversations, key tool records and an attachment index. Full mode adds available reviewed exports, attachments and other visible tool records on request. Keep memory candidates, AGENTS.md changes and skills as separate records, and select which summaries enter the project notes. Private ZIPs are unencrypted. Recording a suggestion never activates it.

The three decisions are independent. Review the notes, approve the archive plan, then explicitly authorize any cleanup after a successful restore. The CLI prints a reviewed list and never removes project files. Keep the private working directory off public repositories. Run the demo commands above to explore the workflow with synthetic files.
