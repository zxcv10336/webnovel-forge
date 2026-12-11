# Webnovel Forge：中文同人小说创作系统

一套面向 LLM Agent 的中文同人 / 网文创作工作流，包含 **27 张写作方法卡**、**18 条硬规则**、**去 AI 味规则库**、**三省六部章节流水线**、**交付前机器闸门**、**拆书流水线**与**故事状态库**。

它面向中文同人 / 网文的长篇连载，也可以移植到其他支持本地文件、Python 脚本和 Markdown 的 Agent 环境。

## 包含什么

```
skills/
├── webnovel-forge/             # 主技能：协议、方法卡、流水线、脚本、模板
└── novel-writing-redlines/     # 补充红线：交付前逐项审核清单
```

主技能的核心模块：

- `SKILL.md`：技能入口、18 条硬规则、正文 / 方案 / 拆书 / 诊断工作流
- `references/methods/`：27 张写作方法卡，按症状和章型检索
- `references/anti-ai/`：S01-S41 去 AI 味规则、模式库、更新日志
- `references/governance/`：三省六部状态机、门下封驳、机器闸门规则
- `scripts/`：字数统计、闸门检查、状态机、方法卡检索、状态同步
- `references/deconstruction/`：长篇网文拆书 pipeline
- `references/story-state/`：章节 / 角色 / 情节 / 伏笔 / 诗库的空状态模板
- `references/world-template.md`：世界设定模板

> 为避免把个人作品设定一起公开，仓库**不预置任何具体 IP 的世界文件**。请复制 `references/world-template.md` 新建自己的世界，并在 `references/worlds/_index.md` 登记。

## 快速开始

### 1. 安装到 Agent 技能目录

把两个技能目录放进你的 Agent 用户技能目录。不同环境的路径不同，下面用 `<SKILLS_DIR>` 代替：

```bash
mkdir -p <SKILLS_DIR>
cp -R skills/webnovel-forge <SKILLS_DIR>/
cp -R skills/novel-writing-redlines <SKILLS_DIR>/
```

如果你使用其他 Agent 环境，把 `skills/` 下的目录放到该环境的 Skill 搜索路径即可。主技能通过 `../novel-writing-redlines/SKILL.md` 引用红线技能，两个目录需要保持同级。

### 2. 新建一个世界

```bash
cp skills/webnovel-forge/references/world-template.md \
   skills/webnovel-forge/references/worlds/my-world.md
```

填写世界观、角色与 OOC 红线、力量体系、冲突资源，然后在 `references/worlds/_index.md` 登记。

### 3. 跑一次检查

```bash
python3 skills/webnovel-forge/scripts/count_words.py path/to/chapter.md --min 1300
python3 skills/webnovel-forge/scripts/gate_check.py path/to/chapter.md
python3 skills/webnovel-forge/scripts/edict_flow.py --help
python3 skills/webnovel-forge/scripts/method_pick.py --help
```

脚本只依赖 Python 标准库，建议 Python 3.10+。

## 设计要点

- **创作逻辑与世界设定分离**：规则、流程、验收是通用的；具体 IP 放在独立世界文件里，方便替换。
- **先审章纲再落笔**：`Draft → Planned → Reviewed → Writing → Audited → Done → Synced`，跳步会被状态机拒绝。
- **机器闸门优先**：字数、禁用句式、章节编号自指、段落节奏等由 `gate_check.py` 先跑，FAIL 清零才允许交付。
- **去 AI 味不是删形容词**：规则库覆盖句长波动、标点密度、情绪直给、对偶成瘾、数词自洽等具体症状。
- **方法卡可验收**：每章落笔前选 1-3 张卡，章纲里写清“落在哪一段”，事后按卡上的验收项逐条对。
- **故事状态可追踪**：章节、角色、情节、伏笔、诗库、衍生世界观分库维护，避免长篇写到后面人物崩、伏笔丢。

## 适用边界

适合：同人 / 原创网文的长篇连载、章纲、人设、世界观、拆书、改写、去 AI 味、交付前质检。

不适合：学术论文、公文、商业合同、法律意见等正式文书；这些场景请使用对应的专业写作流程。

## 许可

代码与原创文档采用 **MIT License**，版权归 2026 zxcv10336 所有。详见 `LICENSE`。

仓库中的同人世界模板仅提供结构，不包含任何原作文本。使用者自行创建的世界文件如涉及第三方 IP，请自行确认授权与合理使用边界；原作角色、设定、商标归各自权利人所有。详见 `NOTICE`。

## 贡献

欢迎提交 Issue / PR：

1. 新增方法卡时，同时更新 `references/methods/_index.json` 与 `_index.md`，并跑 `method_pick.py --check`。
2. 修改闸门规则时，同步更新 `references/governance/gate-rules.json` 与测试样例。
3. 不要提交自己的小说正文、API Key、Cookie、Token 或含个人信息的文档。

## 致谢

- 三省六部流水线的结构借鉴了 GitHub 项目 `cft0808/edict` 的思路。
- 拆书 pipeline 的早期结构参考了 `worldwonderer/oh-story-claudecode` 的公开方法。
- 去 AI 味规则在长期写作实践中迭代，部分模式参考了公开的 humanizer / avoid-ai-writing 讨论。
