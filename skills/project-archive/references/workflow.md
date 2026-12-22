# 归档工作目录与命令

Python 3.10+，仅标准库。下述命令从安装后的 `project-archive` 目录运行。可按环境替换为 Python 的完整路径。用一个私有目录 `CASE` 保存单个项目的记录。项目根目录、笔记库和工作目录互不嵌套。每次仅由一个 Agent 写入同一工作目录。只对自己信任的本地文件和包运行脚本。

新项目先读 [会话原文与经验整理](history.md)，在文档审阅前完成原文保存与经验梳理。`review.py CASE history` 可单独预览。`docs` 也会生成相同的草稿。旧工作目录未配置此项且无新增输入时仍按原流程运行。

## 目录约定

```text
work/
  project/              原始工程
  bank/                 外部共享目录
  case/
    case.json           按下方示例创建
    private/            私有会话原文、经验卡输入与明确选择的原件
    notes/              批准后将进入 ZIP 的可移植正文与索引
    inventory.json      文档确认后整理的逐文件记录
    marks.json          用户标记，由工具维护
    review/             私有报告、审批、筛选页、包、恢复副本
```

工作目录包含原机路径、会话引用和决定。放在非公开位置，保留它以便续接。不要把整个目录作为交付物。`case.json` 至少应包含以下内容。

```json
{
  "id": "orbit",
  "history": {"mode":"standard"},
  "roots": {"project":"../project","shared":"../bank"},
  "sources": [
    {"ref":"chat-A","access":"read","scope":"目标和反馈"},
    {"ref":"chat-B","access":"missing","scope":"未拿到的验收记录"},
    {"ref":"project, shared","access":"partial","scope":"主工程、共享色板"}
  ],
  "notes":["notes/项目.md","notes/decisions.jsonl"]
}
```

来源的 access 取 `read`、`partial`、`missing`、`excluded`。项目和来源应能区分版本，必要时新增 `milestone`、`constraints`、`destination`。会话检索由 Agent 使用可用渠道完成。不要把令牌、私密链接或原始聊天贴入打包正文。路径相对工作目录，可在 roots 指向本机绝对目录，目录别名只用字母数字和下划线、短横线。

```sh
python -X utf8 scripts/collect.py CASE
python -X utf8 scripts/review.py CASE status
python -X utf8 scripts/review.py CASE docs
```

`collect.py` 输出 JSONL，每行一个文件或跳过项。只读来源目录的路径和大小等元数据。不会自动上传、下结论或修改清单。默认跳过 .git、常见凭据和环境目录，未穷尽敏感文件。结合 `git status`、应用依赖报告和指定对话复核。未纳入的路径默认留在原处，若在目录内创建新文件，请在最终清理前重新核实依赖。

`docs` 要求 notes 清单中的正文存在且为有效 UTF-8。仅列出的 .md、.jsonl、.json、.txt 文件会收入包内。先给用户看正文、来源范围和缺口。每次生成报告会输出路径，文件名中的 64 位十六进制值为报告编号。以下大写名称均为占位符。**只在收到对应的用户决定后执行 approve**，保留可追溯的真实决定摘要或引用。该机制仅记录决定并防止内容错配，不能验证签字人的身份。

```sh
python -X utf8 scripts/review.py CASE approve docs DOCS_DIGEST "DECISION_REFERENCE"
```

## 逐文件清单与用户选择

由 Agent 根据来源和工程补全 `inventory.json`，顶层是数组。每项对应一个明确的普通文件，包括决定不打包但要解释的产物。

```json
[
  {
    "id":"frame-1", "root":"project", "path":"art/轨道.png",
    "stage":"美术探索", "role":"art", "origin":"构图试验",
    "purpose":"解释运动轨道", "reason":"用户点名的早期构图",
    "recovery":"从归档还原", "suggest":"showcase",
    "protected":true, "disposable":false
  },
  {
    "id":"trace", "root":"project", "path":"test/step.log",
    "stage":"验证", "role":"validation", "origin":"调试运行",
    "purpose":"记录每次触发", "reason":"已保留结论，无人工修改",
    "recovery":"原始记录会消失，重跑只能得到新记录", "suggest":"candidate",
    "protected":false, "disposable":true
  }
]
```

- id 为稳定且唯一的 ASCII 字母数字、下划线或短横线组合。root 引用一个别名。path 使用 `/`，保持相对层级。一个文件只登记一次。role 是小写英文类别，例如 `source`、`release`、`audio`、`dependency`。不能根据文件后缀推断可删性。
- `keep`、`showcase`、`archive` 均收入 ZIP 且保留原件。`showcase` 另加展示用途。`regenerate` 留在本机，不入包。`candidate` 留在本机等待评估，不入包。`undecided` 阻止方案批准。展示页链接、代码依赖和笔记中的相对路径需自行核对，选中一个文件不会递归选择依赖。
- 只有用户显式标为 `candidate`、role 属于 `validation`、`intermediate` 或 `cache`、`disposable` 为 true、`protected` 为 false 且只有一个硬链接的文件，才有资格进入最终删除报告。共享、不可替代、未查明依赖或使用中的内容设为 protected。清理资格仍不等于确认。若理由与用户选择不符，先修订理由并复核标记。
- 发现保护与清理冲突、孤立标记、同名碰撞、路径穿越、符号链接或重解析点时，保留原件并查明情况。移除条目前，与用户一起核对历史标记并另存旧记录。

```sh
python -X utf8 scripts/review.py CASE plan
python -X utf8 scripts/review.py CASE gallery
```

浏览器本机打开生成的 HTML。它包含本机绝对路径。预览受浏览器支持格式限制，可批量选中、调整并导出 JSON。尚未导出的改动只存在当前页面。原有建议值若与选择相同，可用批量操作明确标记。也可根据用户直接说出的决定运行 mark。

```sh
python -X utf8 scripts/review.py CASE import-marks PATH_TO_EXPORTED_JSON
python -X utf8 scripts/review.py CASE mark showcase frame-1
python -X utf8 scripts/review.py CASE plan
```

每次重新盘点读取现有标记，内容、路径、属性或判断依据改变后旧标记转为待定。旧页面的导入若与当前选择冲突会被拒绝。新用户决定直接用 `mark` 更新，或打开新生成的页面。不要复用旧的报告编号。

## 打包确认与恢复

给用户看最终版 `plan-*.md`、文件范围、体积、依赖和排除项。获准后按顺序运行。

```sh
python -X utf8 scripts/review.py CASE approve plan PLAN_DIGEST "DECISION_REFERENCE"
python -X utf8 scripts/review.py CASE pack
python -X utf8 scripts/review.py CASE drill
```

包在 `CASE/review/PLAN_DIGEST.zip`，旁边有摘要和凭据记录。它包含批准的 notes、`files/根别名/相对路径`、`index.json`、`manifest.json`、`checksums.sha256`。不会自动塞入原始对话、case.json、marks.json 或本机报告。正文、文件本体、源文件名和索引中的用途仍可能含敏感信息。打包前检查它们。单个工程依赖多根目录时，先在还原副本中配置路径映射并说明原因。

配置了会话或经验时，另有 `.conversations.zip` 和 `.experience.zip` 两类私有包，按实际内容生成。请勿整目录对外发送。drill 会分别恢复到 review 下新的临时工作目录并回读校验。再在该副本完成真实功能测试，限制原机路径干扰。核对说明链接、重要文件、不随包走的依赖。未实测或失败就先停在归档阶段。独立校验和按用途提取也可使用下列命令。

```sh
python -X utf8 scripts/archive.py verify ARCHIVE.zip
python -X utf8 scripts/archive.py restore ARCHIVE.zip NEW_DIRECTORY
python -X utf8 scripts/archive.py restore ARCHIVE.zip NEW_PREVIEW --role showcase
```

按用途提取只恢复相应条目，可能缺少依赖。完整恢复可能额外占用一个工程的空间。原生 ZIP 流程处理普通文件，保留内容与相对层级，不保留时间戳、执行权限、硬链接拓扑、空目录、ACL、扩展属性或运行环境。依赖这些特性的工程需另选原生备份并验证。摘要可发现变化，无法证明发布者身份。避免打开来源不明的包。

## 最终复核

仅在用户需要清理且恢复通过时提供真实测试结果。

```sh
python -X utf8 scripts/review.py CASE cleanup "FUNCTIONAL_TEST_RESULT"
```

检查 `cleanup-*.md`。给用户实际项目、最终路径、影响、未入包内容、恢复代价和字节数。若全部保留，到此结束。收到针对该报告的明确执行许可后才运行下面两条命令。

```sh
python -X utf8 scripts/review.py CASE approve cleanup CLEANUP_DIGEST "DECISION_REFERENCE"
python -X utf8 scripts/review.py CASE preflight CLEANUP_DIGEST
```

工具重查已登记输入、报告、审批、恢复记录和包摘要，输出限定路径，不执行删除。它无法感知新任务或工程外依赖。负责执行的 Agent 仍要在实际处理前逐项检查真实路径、链接状态、摘要、依赖和用户授权。不得把输出作为 shell 代码或通配符执行。执行后把结果写入私有工作目录，记录未处理项。部分完成后原报告可能失效，重新盘点剩余项目。
