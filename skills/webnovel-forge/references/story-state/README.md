# 故事状态库

> 本目录是故事的"活档案"——每写完一章后，通过 `scripts/sync_story_state.py` 联动更新，各库随章节推进动态生长。
> Agent 负责从正文中语义提取（识别出场角色/情节事件/伏笔/衍生设定），脚本负责文件写入和索引维护。

## 目录结构

```
story-state/
├── _meta.json              # 元数据：当前卷/章/各库计数
├── README.md               # 本文件
├── chapters/               # 章节内容库
│   ├── _index.md           # 章节索引
│   └── ch001.md            # 每章一个文件（正文+章纲+延续契约）
├── characters/             # 人物角色库
│   ├── _index.md           # 角色索引
│   ├── _template.md        # 角色文件模板
│   └── naruto-uzumaki.md   # 每个出场角色一个文件
├── plot/                   # 情节库
│   ├── timeline.md         # 情节时间线
│   ├── foreshadowing.md    # 伏笔追踪（活跃/已回收）
│   └── turning-points.md   # 转折点记录
├── world-delta.md          # 本作衍生世界观
└── flow/
    └── ledger.json         # 章节流转台账（由 scripts/edict_flow.py 维护，勿手改）
```

`flow/` 与正文物理分离：章节状态、封驳轮次、gate 计数、遗留项都记在台账里，不进章节正文。看台账用 `python3 scripts/edict_flow.py status`，校验用 `check`。

## 联动机制

写完一章后，按以下顺序联动更新：

1. **章节入库**：正文+章纲+延续契约存入 `chapters/chXXX.md`，索引更新。
2. **角色库更新**：新角色创建文件；已有角色更新当前状态/位置/出场记录。
3. **情节库更新**：核心事件追加时间线；伏笔更新（埋设/推进/回收）；转折点记录。
4. **衍生世界观更新**：本章新增的世界观设定追加到 `world-delta.md`。
5. **元数据更新**：`_meta.json` 的当前章/各库计数同步更新。
6. **校验**：`sync_story_state.py --check` 验证各库一致性。

## 使用方式

```bash
# 查看当前故事状态
python3 scripts/sync_story_state.py --status

# 校验各库一致性
python3 scripts/sync_story_state.py --check

# 章节入库
python3 scripts/sync_story_state.py --add-chapter <正文文件> --chapter 1 --title "章节名"

# 角色管理
python3 scripts/sync_story_state.py --add-character --name "角色名" --id role-id --world world-id --chapter 1
python3 scripts/sync_story_state.py --update-character --id role-id --chapter 2 --char-status "新状态"

# 情节管理
python3 scripts/sync_story_state.py --add-plot-event --chapter 1 --event "事件描述"
python3 scripts/sync_story_state.py --add-foreshadow --chapter 1 --content "伏笔内容" --type "埋设"
python3 scripts/sync_story_state.py --add-turning-point --chapter 3 --event "转折点描述"

# 衍生世界观
python3 scripts/sync_story_state.py --add-world-delta --chapter 1 --content "衍生设定" --category "分类"
```

## 与其他模块的关系

- **世界库**（`references/worlds/`）：原作设定。`world-delta.md` 记录本作在原作基础上的新增/修改设定，两者配合 = 本作完整世界观。
- **角色心智快照**（`references/character-mind.md`）：角色文件中的"当前心智状态"部分基于此模板。
- **章节延续契约**（`references/carryover-contract.md`）：章节文件中包含本章结束状态，供下一章承接。
- **创作协议**（`references/protocol.md`）：验收清单包含"故事状态库联动更新已执行"。
- **流水线**（`references/governance/edict-pipeline.md`）：`Synced` 是章节的最后状态，入库与状态流转同步完成；`flow/ledger.json` 记录全过程。
