# 2026-12-28 · Yoko v0.1.56 `yokoSkills/` 与 `directorPortraits/` 双项核查

> 核查对象：`C:\Users\Administrator\AppData\Local\local.aiStudio.yoko\stable\app\Resources\app\`
> 核查范围：① 打包的 16 个技能目录；② `directorPortraits/` 184 个 webp 与项目原创工作台「导演风格与色卡」的功能/展示一致性
> 核查方式：文件枚举 + SKILL.md 逐个解析 + `bun/index.js` 静态取证 + `read_image` 实际看图 + 项目侧源码比对
> 关键约束（沿用平台既有纪律）：P5-04「上传只解析不执行 / 隔离可执行代码」、P5-06 manifest 治理工具执行

---

## 0. 一句话结论

| # | 问题 | 结论 |
|---|---|---|
| 1 | yokoSkills 有几个目录？ | **16 个**（不是 15 个）。任务书列举的名单本身就是 16 项（ai-film-router…seedance），「15」是笔误 |
| 2 | 这 16 个和「71 项技能」是什么关系？ | **完全不同的两层**。16 个 = 阶段级 Skill 实体（每个有 `SKILL.md`）；71 项 = `film-expert-bridge` 内部的**分支方法条目**（`stage-menu.md` + `resource-map.json`，71 行，无独立 SKILL.md）。71 项不是 16 个目录，也不是目录里的 references |
| 3 | 能否全量引入而不破坏现有 71 项自撰目录？ | **能**。71 项走 `film-expert-catalog` 独立通道（`NN-X` id + `agent_skill_selection`），16 个 yokoSkills 走**新命名空间**（`yoko:` 前缀），两条通道物理隔离、零 id 冲突 |
| 4 | 184 个 directorPortraits 是什么？ | **不是风格预览图，是 200 位真实电影导演的肖像照片**（webp，有损 VP8），每张配 6 个 hex 色值 + 中文色名 + 风格概述。它是「200 人导演色卡库」的**头像图层**，不是色卡本体 |
| 5 | 与项目「导演风格与色卡」是否一致？ | **功能与展示高度一致（项目侧就是按洋子资料包格式实现的），但项目侧目前跑的是「用户本机挂载资料包」通路，而洋子这 184 张图是装在 APP 里的内置资源**。项目的 `director_palettes.py` 已经能直接吃这套格式 |

---

# PART 1 · `yokoSkills/`（16 个目录）

## 1.1 目录清单与规模总览

根路径：`...\local.aiStudio.yoko\stable\app\Resources\app\yokoSkills\`

**总计：16 个目录 / 472 个文件 / 5,769,908 字节（≈5.50 MiB）**

| # | 目录名 | 文件数 | 字节 | 有脚本？ |
|---|---|---|---|---|
| 1 | `ai-film-router` | 26 | 179,202 | **是**（7） |
| 2 | `film-acting` | 2 | 33,268 | 否 |
| 3 | `film-characters` | 2 | 13,335 | 否 |
| 4 | `film-cinedance` | 12 | 143,161 | 否 |
| 5 | `film-expert-bridge` | **180** | **1,702,736** | 否 |
| 6 | `film-knowledge-bridge` | 14 | 116,883 | **是**（10） |
| 7 | `film-lira-assets` | 5 | 36,257 | 否 |
| 8 | `film-screenplay` | 3 | 27,638 | 否 |
| 9 | `film-stress-test` | 2 | 44,221 | 否 |
| 10 | `film-synopsis` | 2 | 14,777 | 否 |
| 11 | `film-treatment` | 2 | 13,805 | 否 |
| 12 | `film-worldbuilding` | 2 | 8,186 | 否 |
| 13 | `laotang` | 12 | 158,161 | 否 |
| 14 | `laotang-seedance25` | 24 | 305,494 | **是**（1） |
| 15 | `meilang` | **181** | **2,897,006** | **是**（24） |
| 16 | `seedance` | 3 | 75,778 | **是**（1） |

**体量分布**：`film-expert-bridge`（1.63 MiB）+ `meilang`（2.76 MiB）= 全部 16 个目录的 **79.6%**。其余 14 个合计仅 1.07 MiB。

## 1.2 各目录完整文件树（递归，字节数）

### 1. `ai-film-router` — 26 files / 179,202 B
```
31950  SKILL.md
30900  scripts/artifact_guard.py          ← 可执行
12820  scripts/artifactRecovery.py        ← 可执行
 5751  scripts/project_paths.py          ← 可执行
 5817  scripts/query_local_knowledge.py  ← 可执行
 2014  scripts/project_paths.ps1         ← 可执行
  434  scripts/query_local_knowledge.ps1 ← 可执行
10628  scripts/升级当前电影工程规则.ps1   ← 可执行
 7135  references/project-rules/artifact-registry.md
12183  references/project-rules/AGENTS.md
 7285  references/project-rules/routing.md
 4638  references/project-rules/project-status.md
 4620  references/project-rules/reference-memory.md
 3555  references/project-rules/scene-registry-template.md
 1273  references/project-rules/reference-application-template.md
  766  references/project-rules/session-checkpoint.md
  491  references/project-rules/brief.md
   66  references/project-rules/artifact-state.json
 7243  references/e-fast-production.md
 5055  references/screenplay-intake.md
 4983  references/local-knowledge.md
 3986  references/revision-impact.md
 3309  references/cooperationModes.md
 7113  references/stage-entry-and-paths.md
 5025  references/story-development-quality.md
  182  references/knowledge-base-template.json
```

### 2. `film-acting` — 2 files / 33,268 B
```
 4319  SKILL.md
28949  references/source.md
```

### 3. `film-characters` — 2 files / 13,335 B
```
 4496  SKILL.md
 8839  references/source.md
```

### 4. `film-cinedance` — 12 files / 143,161 B
```
24919  SKILL.md
37872  references/source.md
23553  references/h3ReferenceGuide.txt
15773  references/h3BaseGuide.txt
 7508  references/director-modes.md
 7084  references/shot-planning.md
 5683  references/h3-prompt-format.md
 5440  references/seedance-25-prompt-format.md
 5387  references/continuity-compiler.md
 3958  references/prompt-output-contract.md
 3088  references/visual-continuity-audit.md
 2896  references/reference-materials.md
```

### 5. `film-expert-bridge` — **180 files / 1,702,736 B**（含 71 项分支方法库）
```
12010  SKILL.md
 7022  references/catalog/module-registry.md
10038  references/catalog/stage-menu.md          ← 71 项目录（13 分类）
44193  references/catalog/resource-map.json      ← 71 项机器可读映射
 2873  references/catalog/09-视频提示词/选项.md
 2203  references/catalog/07-图像资产/选项.md
 1336  references/catalog/00-镜头术语/选项.md
 1155  references/catalog/01-概念锚定/选项.md
 1155  references/catalog/02-角色圣经/选项.md
 1247  references/catalog/03-世界观/选项.md
 1118  references/catalog/04-分场大纲/选项.md
 1147  references/catalog/05-剧本融合/选项.md
 1125  references/catalog/08-表演/选项.md
  814  references/catalog/09-视频提示词/大招二级选项.md
  286  agents/openai.yaml
 2698  references/visual/directorStyle.md
 1569  references/expert-memory-template.md
 1761  references/source-audit.md
--- references/modules/ (12) ---
 7012  modules/reference-art-source.md
 7012  modules/reference-art.md
 5949  modules/combat-execution.md
 5949  modules/director-source.md
 5600  modules/combat.md
 4908  modules/shot_grammar.md
 4764  modules/director.md
 4303  modules/master_cases.md
 4035  modules/beat_rhythm.md
 3421  modules/narrative-storyboard-handoff.md
 2218  modules/reference-art.md
 1663  modules/ultimate.md
  827  modules/world-power-rules.md
  750  modules/character-combat-identity.md
--- references/library/combat/ (72) ---
55276  精品词库.md
61491  醉拳醉八仙专项.md
55843  八卦掌后天六十四掌专项.md
33156  打戏系统交接包.md
31495  打戏系统资料索引.md
31770  太极拳专项.md
31607  睡梦罗汉拳专项.md
29209  打戏系统交接包.md
29201  精品案例提炼_清兵多风格专项.md
24436  剑法专项.md
22993  咏春拳专项.md
21886  泰拳专项.md
19945  七角色武学绑定V2.md
19628  洪拳十二桥手专项.md
19593  形意拳专项.md
18412  高级轻功专项.md
18412  兵器技法资料库_高级轻功专项.md
18190  属性招式库_火系大招.md
17230  枪法专项.md
16460  徒手技法资料库_36路腿法专项.md
15762  属性招式库_暗魔系大招.md
14713  兵器技法资料库_绯雪樱灼流单太刀专项.md
14408  徒手技法资料库_巴西战舞专项.md
13476  兵器技法资料库_梦想一心太刀专项.md
13267  兵器技法资料库_长柄镰刀专项.md
... (打斗分镜 07–32 系列、战场场景库 17–27、技能机制库 00–10 等)
--- references/library/general/ (49) ---
77687  情绪表达提示词库.md
53394  image2故事板与一致性库.md
40893  image2白模草图画线玩法库.md
46098  各系技能特效库.md
37820  动作专题库.md
29456  (coverage)
18764  古风场景三镜头模板库.md
18486  女性造型提示词库.md
16068  现代都市人物造型设定库.md
16258  古风男性角色设定库.md
12777  配音语气提示词库.md
11657  权谋运镜实例库.md
10134  景别速查库.md
 9309  古风市井职业设定库.md
 8699  男性发型设定库.md
 8260  都市真人短剧场景库.md
 8093  运镜组合与特殊实例库.md
 8065  真人感去AI味提示词库.md
 7956  低空穿梭运镜实例库.md
 7762  导演视觉倾向速查.md
 7346  基础运镜库.md
 7037  场景俯视图规范库.md
 6449  导演审片返修库.md
 6332  调度分镜图规范库.md
 5996  鹰视运镜实例库.md
 5902  动作分镜图规范库.md
 5743  真实质感提示词库.md
  5482  导演风格匹配库.md
  5226  导演视觉倾向速查.md
  4863  导演风格匹配库.md
  3857  导演风格匹配库.md
  3220  布光速查库.md
  3011  构图速查库.md
  2662  表演微表情库.md
  2473  转场库.md
  2156  声音配乐库.md
  1967  各系技能特效库.md
  1751  (白模)
  1515  分镜直出提示词库.md
  1500  分镜直出提示词库.md
  1366  (参考)
  1029  参考视频转写流程.md
  1751  本机绘画参考库索引.md
  6704  故事分镜图规范库.md
--- references/library/ultimate/ (15) ---
21503  属性招式库_火系大招.md
18636  属性招式库_雷系大招.md
18190  属性招式库_冰系大招.md
17711  属性招式库_剑仙飞剑大招.md
18636  属性招式库_水系大招.md
18636  属性招式库_风系大招.md
18636  属性招式库_土岩系大招.md
18636  属性招式库_光神圣系大招.md
10521  属性招式库_光神圣系大招.md
10369  属性招式库_暗魔系大招.md
 6283  国漫级大招设计语言库.md
 5942  大招系统资料索引.md
 5623  火系大招输入模版.md
 3236  大招模版参考.md
 2169  大招模式连接器.md
```

### 6. `film-knowledge-bridge` — 14 files / 116,883 B
```
21241  SKILL.md
21096  scripts/update_knowledge_index.py    ← 可执行
19114  scripts/retrieve_stage_sources.py     ← 可执行
22876  scripts/md_index.py                   ← 可执行
15082  scripts/md_search.py                  ← 可执行
 9389  scripts/configure_knowledge_base.py  ← 可执行
  945  scripts/update_knowledge_index.ps1    ← 可执行
  538  scripts/configure_knowledge_base.ps1  ← 可执行
  436  scripts/retrieve_stage_sources.ps1   ← 可执行
  132  scripts/update_knowledge_index.command ← 可执行
  130  scripts/configure_knowledge_base.command ← 可执行
 4596  references/inbox-workflow.md
 1010  references/profile-example.json
  298  references/knowledge-base-template.json
```

### 7. `film-lira-assets` — 5 files / 36,257 B
```
 7632  SKILL.md
21917  references/source.md
 3671  references/scene-multi-angle.md
 1612  references/asset-change-control.md
 1425  references/asset-strategy.md
```

### 8. `film-screenplay` — 3 files / 27,638 B
```
 9364  SKILL.md
13710  references/source.md
 4564  references/novel-adaptation.md   ← 小说改编入口
```

### 9. `film-stress-test` — 2 files / 44,221 B
```
10565  SKILL.md
33656  references/source.md
```

### 10. `film-synopsis` — 2 files / 14,777 B
```
 3883  SKILL.md
10894  references/source.md
```

### 11. `film-treatment` — 2 files / 13,805 B
```
 5037  SKILL.md
 8768  references/source.md
```

### 12. `film-worldbuilding` — 2 files / 8,186 B
```
 4084  SKILL.md
 4102  references/source.md
```

### 13. `laotang` — 12 files / 158,161 B
```
13043  SKILL.md
20551  references/acting.md
19468  references/camera.md
16293  references/timing.md
16151  references/coverage.md
14687  references/quality-checklist.md
14340  references/story.md
13043  references/space.md
12819  references/space.md
11333  references/gate.md
 8345  references/audio.md
 6514  references/preview.md
 4617  references/routing.md
```

### 14. `laotang-seedance25` — 24 files / 305,494 B
```
38478  SKILL.md
52572  scripts/build.py        ← 可执行（0.5 秒硬校验编译器）
2463  references/laotang/anchors.md
5583  references/laotang/lighting.md
8451  references/laotang/camera-advanced.md
7202  references/laotang/examples.md
16215  references/laotang/full-output.md
 6334  references/laotang/readiness.md
 4661  references/laotang/timing-capacity.md
 2463  references/laotang/style.md
 2944  references/laotang/platform.md
 6386  references/laotang/assets.md
20551  references/laotang/acting.md
19468  references/laotang/camera.md
16293  references/laotang/timing.md
16151  references/laotang/coverage.md
14687  references/laotang/quality-checklist.md
12819  references/laotang/space.md
14340  references/laotang/story.md
11333  references/laotang/gate.md
 8345  references/laotang/audio.md
 6514  references/laotang/preview.md
 4617  references/laotang/routing.md
 6732  references/seedance/schema-example.json
```

### 15. `meilang` — **181 files / 2,897,006 B**（最大目录）
```
19589  SKILL.md
11964  使用说明.md
25617  VERSION
 2910  test-prompts.json
  089  tests/baseline.json
27544  tests/run_tests.py                  ← 可执行
 6419  tests/test_render_preview.py        ← 可执行
162224 tests/回归题集-120条.md
 9172  tests/打斗路由与卡顿验收.md
--- scripts/ (20) 全部可执行 ---
82034  scripts/shot_compile.py
57114  scripts/compile_check.py
43136  scripts/sfd_gate.py
26197  scripts/sfd_run.py
22337  scripts/prompt_format_gate.py
15822  scripts/sfd_rules.py
13365  scripts/shot_motion_gate.py
11044  scripts/dp_mark.py
10278  scripts/vv_review.py
  6526  scripts/render_preview.py
  6557  scripts/dlg_integrity.py
  5474  scripts/gen_dp_card.py
  5138  scripts/sfd_deps.py
  5562  scripts/sfd_probe.py
  3350  scripts/sfd_signature_scan.py
  3194  scripts/sfd_take_json.py
  2241  scripts/asr_transcribe.py
--- references/ (顶层 8 + r01/r02/r03 + 战斗库) ---
43004  references/②推理层_怎么拍.md
33884  references/④编译层_怎么交.md
33983  references/⑤验收层_门禁与四查.md
17747  references/我们的口径.md
11884  references/_更新日志-v2至v8.md
11400  references/①判断层_成立性.md
10832  references/③工程层_资产与版本.md
 5361  references/_架构.md
10699  references/_迁移与并包.md
33983  references/dp_index.json
 3599  references/r01/_索引与对应关系.md
56222  references/r01/acting.md
51701  references/r01/camera.md
48733  references/r01/quality-checklist.md
33733  references/r01/full-output.md
33156  references/r01/space.md
29657  references/r01/asset-extractor/scripts/validate_presentation.py ← 可执行
24243  references/r01/asset-extractor/scripts/validate_assets.py      ← 可执行
25773  references/r01/asset-extractor/scripts/selftest_presentation.py ← 可执行
 6972  references/r01/asset-extractor/scripts/selftest.py           ← 可执行
 1559  references/r01/asset-extractor/scripts/selftest_upgrade.py   ← 可执行
+ r01/combat/combat-library/{attributes,styles,entrance} 全套武术/属性招式库
+ r01/asset-extractor/{references,fixtures}、r02/schema-example.json、r03/*.md
+ 跨机器流程卡.md、门禁登记表.md、摄影锚速查.md、视频通道接入探针.md
+ 填空模板-plan.json、示例-plan.json、一条命令跑.md
```

### 16. `seedance` — 3 files / 75,778 B
```
16474  SKILL.md
52572  scripts/build.py    ← 可执行
 6732  references/schema-example.json
```

## 1.3 SKILL.md frontmatter / 标题结构 / 行数字符数（16 个全量）

| 目录 | frontmatter `name` | frontmatter 其他键 | 行数 | 字符数 | 顶级标题（`^#+ `）数 | 一级标题 |
|---|---|---|---|---|---|---|
| `ai-film-router` | `ai-film-router` | 仅 name+description | 255 | 13,781 | 23 | `AI 影视项目弹性总控（V4 · 01–09 九阶段）` |
| `film-acting` | `film-acting` | 仅 name+description | 37 | 1,885 | 3 | `08 ACTING 表演设计 / ACTING Performance Design` |
| `film-characters` | `film-characters` | 仅 name+description | 34 | 2,127 | 3 | `02 角色圣经 / Character Bible` |
| `film-cinedance` | `film-cinedance` | 仅 name+description | 149 | 10,377 | 13 | `09 CINEDANCE 镜头与视频提示词 / CINEDANCE Shot Planning & Video Prompts` |
| `film-expert-bridge` | `film-expert-bridge` | 仅 name+description | 97 | 5,477 | 10 | `影视专家增强桥（V4 · 适配 01–09 九阶段）` |
| `film-knowledge-bridge` | `film-knowledge-bridge` | 仅 name+description | 209 | 8,755 | 20 | `AI 影视本地知识桥` |
| `film-lira-assets` | `film-lira-assets` | 仅 name+description | 47 | 3,172 | 3 | `07 Lira 图像资产 / Lira Visual Assets` |
| `film-screenplay` | `film-screenplay` | 仅 name+description | 71 | 4,020 | 6 | `05 剧本深度融合 / Screenplay` |
| `film-stress-test` | `film-stress-test` | 仅 name+description | 74 | 4,639 | 4 | `06 剧本压力测试 / Script Stress Test` |
| `film-synopsis` | `film-synopsis` | 仅 name+description | 35 | 1,794 | 3 | `01 概念锚定 / Story Concept` |
| `film-treatment` | `film-treatment` | 仅 name+description | 38 | 2,259 | 3 | `04 分场大纲 / Scene Outline` |
| `film-worldbuilding` | `film-worldbuilding` | 仅 name+description | 34 | 1,891 | 3 | `03 世界观 / Worldbuilding` |
| `laotang` | `laotang-cinematic-storyboard-s10-free` | **`metadata.version`** = `老唐电影级分镜skill-s10至臻版` | 58 | 5,479 | 6 | `老唐电影级分镜skill-s10至臻版` |
| `laotang-seedance25` | `laotang-seedance25-director` | **`metadata.version`** = `laotang-s10+seedance25-m2v-v1.7.1-unified`；`metadata.source_storyboard`；`metadata.source_compiler` | 173 | 17,616 | 15 | `老唐电影级分镜 s10 × Seedance 2.5 全能参考多图导演（深度融合版）` |
| `meilang` | `short-film-direct` | 仅 name + **多行 description**（`description: \|` 块） | 181 | 9,618 | 12 | `梅郎影像工法 · 短片直出五层流水线` |
| `seedance` | `seedance25-m2v-director` | 仅 name+description | 91 | 7,181 | 8 | `Seedance 2.5 多图参考导演（轻量极速版）` |

**要点**
- 12 个阶段 Skill 的 frontmatter 只有 `name` + `description`（**没有 `version`/`stage`/`license`**）→ 台账登记时需要外部补齐。
- 只有 `laotang` / `laotang-seedance25` 自带 `metadata.version`，且**目录名 ≠ frontmatter name**（`laotang` 目录 → `laotang-cinematic-storyboard-s10-free`；`meilang` 目录 → `short-film-direct`；`seedance` 目录 → `seedance25-m2v-director`）。**引入时必须以 frontmatter `name` 为准，不能用目录名当 skill 名。**
- `meilang` 的 `description` 是 YAML 块标量（`|`），内含「适用版本｜2026-11-29 五层重构｜失效条件…」这类版本声明。

### 1.4 可执行脚本清单（P5-04 关键风险项）

**共 43 个可执行脚本，分布在 5 个目录：**

| 目录 | 数量 | 扩展名分布 |
|---|---|---|
| `meilang` | 24 | `.py` × 24（20 个 `scripts/` + 5 个 `references/r01/asset-extractor/scripts/` + `tests/` 2 个） |
| `film-knowledge-bridge` | 10 | `.py` × 6、`.ps1` × 2、`.command` × 2 |
| `ai-film-router` | 7 | `.py` × 4、`.ps1` × 3 |
| `laotang-seedance25` | 1 | `.py` × 1（`build.py` 52,572 B） |
| `seedance` | 1 | `.py` × 1（`build.py` 52,572 B，与上一条**同尺寸**，疑为同一文件的两份副本） |

**逐个列出（路径 → 字节）：**
```
ai-film-router/scripts/artifact_guard.py                      30900
ai-film-router/scripts/artifactRecovery.py                    12820
ai-film-router/scripts/升级当前电影工程规则.ps1                10628
ai-film-router/scripts/project_paths.py                        5751
ai-film-router/scripts/query_local_knowledge.py                5817
ai-film-router/scripts/project_paths.ps1                       2014
ai-film-router/scripts/query_local_knowledge.ps1                434
film-knowledge-bridge/scripts/md_index.py                      22876
film-knowledge-bridge/scripts/update_knowledge_index.py        21096
film-knowledge-bridge/scripts/retrieve_stage_sources.py       19114
film-knowledge-bridge/scripts/md_search.py                     15082
film-knowledge-bridge/scripts/configure_knowledge_base.py       9389
film-knowledge-bridge/scripts/update_knowledge_index.ps1        945
film-knowledge-bridge/scripts/configure_knowledge_base.ps1      538
film-knowledge-bridge/scripts/retrieve_stage_sources.ps1         436
film-knowledge-bridge/scripts/update_knowledge_index.command    132
film-knowledge-bridge/scripts/configure_knowledge_base.command  130
laotang-seedance25/scripts/build.py                           52572
seedance/scripts/build.py                                     52572
meilang/scripts/shot_compile.py                               82034
meilang/scripts/compile_check.py                              57114
meilang/scripts/sfd_gate.py                                   43136
meilang/scripts/sfd_run.py                                    26197
meilang/scripts/prompt_format_gate.py                         22337
meilang/scripts/sfd_rules.py                                  15822
meilang/scripts/shot_motion_gate.py                           13365
meilang/scripts/dp_mark.py                                    11044
meilang/scripts/vv_review.py                                  10278
meilang/scripts/render_preview.py                              6526
meilang/scripts/dlg_integrity.py                               6557
meilang/scripts/gen_dp_card.py                                 5474
meilang/scripts/sfd_deps.py                                    5138
meilang/scripts/sfd_probe.py                                   5562
meilang/scripts/sfd_signature_scan.py                          3350
meilang/scripts/sfd_take_json.py                               3194
meilang/scripts/asr_transcribe.py                              2241
meilang/tests/run_tests.py                                    27544
meilang/tests/test_render_preview.py                           6419
meilang/references/r01/asset-extractor/scripts/validate_presentation.py  29657
meilang/references/r01/asset-extractor/scripts/validate_assets.py        24243
meilang/references/r01/asset-extractor/scripts/selftest_presentation.py  25773
meilang/references/r01/asset-extractor/scripts/selftest.py               6972
meilang/references/r01/asset-extractor/scripts/selftest_upgrade.py       1559
```
**注**：`meilang/references/r01/asset-extractor/scripts/` 这 5 个 `validate_*`/`selftest_*` 脚本虽然埋在 references 里，但**同样是可执行 `.py`**，不能因为路径深就漏掉。

### 1.5 各技能的专业方法论价值（2–3 句）

| 技能 | 教的什么专业工法 | 域价值 |
|---|---|---|
| `ai-film-router` | 01–09 九阶段弹性总控：把任意起点的素材**路由到唯一目标阶段**，管首次入口门禁、阶段口径锁定、06 报告的「只出报告不授权改稿」纪律、成果状态体系（`open`/`implemented`/病灶精准回退）。带完整 `references/project-rules/`（artifact-registry / routing / brief / project-status / session-checkpoint）把「工程状态机」显式化。 | **项目编排层**：让自由对话变成可续跑的多阶段流水线 |
| `film-synopsis` | 01 概念锚定：只产出一句话概念 + 概念锚（作者审美/禁忌/承诺），不越界写分场。 | 故事方向的**锚点**纪律 |
| `film-characters` | 02 角色圣经：身份/外形/动机/关系网的可执行写法，配 `references/source.md`。 | 人设**可拍性** |
| `film-worldbuilding` | 03 世界观：能力来源—表现—代价—克制四元组，地点与阵营功能。 | 设定**不崩**的规则化写法 |
| `film-treatment` | 04 分场大纲：每场戏的**秒数预算 + 目的 + 转场条件**，不提前拆镜。 | 节奏**可预算** |
| `film-screenplay` | 05 剧本深度融合：把素材融成导演可读剧本，管 04/05 职责分界、场次硬边界、成稿时长复核。**`references/novel-adaptation.md` 是小说改编入口。** | **小说转剧本落点**（见 §1.8） |
| `film-stress-test` | 06 剧本压力测试：按「故事优先」或「短视频留存」两套判据**只出诊断报告**，绝不擅自改稿（选判据看体裁与发布目标，不只看时长）。 | **质量门禁**，且明确区分两种判据 |
| `film-lira-assets` | 07 LIRA 图像资产：生图提示词与资产简报（人物设定页/描述符、多角度场景图 `scene-multi-angle.md`、资产变更管控）。 | **一致性资产**生产 |
| `film-acting` | 08 ACTING 表演设计：只写表演块——微表情、呼吸、视线、身体微动作、台词时长与听者反应。 | 表演**可执行化** |
| `film-cinedance` | 09 CINEDANCE：镜头规划 + Seedance 2.5/2.0/MiniMax H3 三家提示词；含 `director-modes.md`（导演内置镜头语言工具箱）、`shot-planning.md`、`continuity-compiler.md`、`visual-continuity-audit.md`、`h3-prompt-format.md`、`seedance-25-prompt-format.md`、`prompt-output-contract.md`。 | **镜头 + 多模型提示词编译**，是 09 的核心 |
| `film-expert-bridge` | **增强桥**：在 01–09 任一阶段挂载 71 项分支方法之一；只读选中资源、方法交给当前阶段 Skill，**正式成果仍归阶段 Skill**。含 `references/visual/directorStyle.md`（导演风格与本机色卡 07-J 入口）。 | **跨阶段方法挂载总线** |
| `film-knowledge-bridge` | 本地知识桥：A/B/C 三选一的**可选**检索（用户确认后才检索 Markdown 库或旧 SQLite 库），产出带来源可追溯的短证据；不写创作正文。 | 事实核查，**有 consent 门** |
| `laotang` | 老唐电影级分镜 s10：先按剧情定时长 → 再按剧情分段 → 最后段内分镜；台词逐字保留；角色语义触发式外化表演；多机位覆盖与听者反应；站位锁与纵深三层；场景光照表与人物布光；跨段换机位。带 `quality-checklist.md`、`gate.md` 门禁。 | **电影级分镜排镜大脑**（免费版） |
| `laotang-seedance25` | 老唐 s10 × Seedance 2.5 全能参考多图导演（v1.7.1）**深度融合**：老唐的排镜规范 + Seedance 的 14 条创作硬原则 + `build.py` 0.5 秒硬校验编译器；直出《资产提示词包.md》+《视频分镜提示词.md》（可选站位线稿包）。 | **分镜 + 资产双件套**一站式 |
| `meilang` | 梅郎影像工法五层：①这场戏成不成立 ②怎么拍 ③出资产清单 ④编译 11 段结构提示词 ⑤一道门验收并指明回哪一层改。亚秒镜走组内多镜，单条单独生成 ≥4 秒。**禁手写、先跑一条命令**（`sfd_gate` 等 20 个脚本就是门禁本体）。**自带 120 条回归题集**。 | **最完整的工程化短片流水线**（含自测体系） |
| `seedance` | Seedance 2.5 m2v 轻量版：只产《资产提示词包.md》（含 9:16 三格角色设定板、半空 45° 俯视空场景板 ≤900 字、关键道具及 ≤200 字角色音色）与《视频分镜提示词.md》，不做首尾帧/白模/延长/智能编辑。 | **轻量极速**，与上者互补 |

## 1.6 「71 项技能」与这 16 个目录的真实关系（静态取证）

### 证据 1：Yoko 自己的 API 描述把两者分开
`bun/index.js` 中 MCP 工具 `skills.list` 的 description（原文）：
> 「列出**内置 71 项**和**本机个人 Skill** 的元数据、自定义分类；不自动勾选或执行。」

→ **71 项是「分支方法条目」，不是「Skill 目录」。**

### 证据 2：71 项的真实存放位置
`film-expert-bridge/references/catalog/stage-menu.md`（10,038 B，114 行）——**逐字解析确认正好 71 条**，按 13 个 `##` 分类分组：

| 分类 | 条数 | 分类 | 条数 |
|---|---|---|---|
| 摄影与镜头 | 9 | 世界与能力规则 | 2 |
| 光色与导演风格 | 6 | 对白与声音 | 5 |
| 创作节奏与分析 | 5 | 表演与动作 | 4 |
| 人物身份与造型 | 8 | 连续性与一致性 | 4 |
| 场景与空间 | 9 | 白模与分镜预演 | 2 |
| 打斗与特效 | 10 | 真人与画面质感 | 3 |
| 视频生成与返修 | 4 | **合计** | **71** |

全部 71 个 id：`00-A,00-B,00-C,00-D,00-E,00-F,00-G, 01-A..01-E, 02-A..02-G, 03-A..03-F, 04-A..04-F, 05-A..05-F, 07-A..07-J, 08-A..08-G, 09-A..09-Q`
（`06-*` **故意留空**，与项目现有目录编号规则完全一致）

### 证据 3：71 项的机器可读映射
`film-expert-bridge/references/catalog/resource-map.json`（44,193 B）
- `schema_version` + `load_policy` + `entries`
- **`entries` 长度 = 71**（独立复核一致）
- 每条 entry 字段固定 8 个：`id` / `owner` / `resources` / `boundary` / `category` / `applicableStages` / `aliases`（`aliases` 可空数组）
- `resources` 指向 `modules/*.md` 与 `library/<分类>/*.md`
- 例：`00-A` → `owner: film-cinedance`，`resources: ["modules/shot_grammar.md", "library/general/景别速查库.md"]`，`applicableStages: ["04","07","09"]`

### 证据 4：Yoko 把「12 项阶段 Skill」单独命名空间化
`bun/index.js` 中明确定义了 **12 项**（不是 16 项）：
```js
["ai-film-router","film-synopsis","film-characters","film-worldbuilding",
 "film-treatment","film-screenplay","film-stress-test","film-lira-assets",
 "film-acting","film-cinedance","film-knowledge-bridge","film-expert-bridge"]
```
这 12 项被安装为**独立命名的 Skill**（`yoko-<hash>-<name>`，见 `bun/index.js` 约 28359973 处 `YKo()`），并有硬校验：
> 「Codex 未完整识别并启用工作台独立命名的 **12 项 Skill**，不允许执行。」

**所以 16 = 12 阶段 Skill + 4 自由模式 Skill**（`laotang` / `laotang-seedance25` / `meilang` / `seedance`）。后 4 个**不在**那 12 项数组里，是独立/自由模式入口。

### 证据 5：Yoko 把 `yokoSkills` 当「官方只读核心」保护
`bun/index.js` 有明确的**物理只读保护锁**：
> 「官方核心保护锁（物理只读）：严禁修改或篡改官方影视 Skill 目录」
且路径匹配 `/影视技能|yokoSkills/i`；补丁生成也会拒绝写入该目录：
> 「官方影视 Skill 物理只读保护：禁止为官方影视 Skill 生成箱改补丁」

→ **Yoko 自己把 `yokoSkills` 当只读资产。平台引入时必须保留「只读 + 只解析不执行」的同等纪律。**

### 证据 6：MCP 侧不碰这些目录
`mcp/index.js`（9.4 MB）、`mcp/stdio.js`（9.76 MB）中 `yokoSkills`/`ai-film-router`/`film-cinedance`/`skillLibrary`/`directorPortraits` **出现次数均为 0**。
→ 技能加载与色卡数据**全部在 `bun/index.js` 主进程**，MCP 层不感知。

### 结论：三层结构

```
第 3 层（自由模式独立 Skill）  laotang / laotang-seedance25 / meilang / seedance     ← 4 个
第 2 层（阶段 Skill，本体）     ai-film-router / film-synopsis / … / film-expert-bridge  ← 12 个
第 1 层（分支方法条目，无 SKILL.md）  stage-menu.md + resource-map.json 的 71 条  ← 71 项
```
**71 项既不是 16 个目录之一，也不是这 16 个目录的 `references/` 集合**——它是 `film-expert-bridge` **内部的一个二级索引**，由 `film-expert-bridge` 这个阶段 Skill 负责挂载。

## 1.7 项目平台当前状态（引入前基线）

### 1.7.1 `toonflow/data/skills/` —— 已有 11 个目录
```
canvas/  film-acting/  film-characters/  film-cinedance/  film-expert-catalog/
film-lira-assets/  film-screenplay/  film-stress-test/  film-synopsis/
film-treatment/  film-worldbuilding/  v118workflow/  workflow/  initialized
```
→ **12 个阶段 Skill 里已有 11 个同名目录**（缺 `film-expert-bridge` 的独立目录，用 `film-expert-catalog` 替代）+ `film-expert-catalog`（71 项自撰正文库）。**缺 `ai-film-router` 与 `film-knowledge-bridge`。**

### 1.7.2 `film-expert-catalog/`（71 项自撰目录）— 15 files / 66,483 B
```
 3199  SKILL.md
11587  references/catalog.md
 3150  references/library/characterIdentity.md
 4014  references/library/combatAndEffects.md
 1844  references/library/continuity.md
 2419  references/library/dialogueAndSound.md
 2228  references/library/generationAndRepair.md
 2900  references/library/lightingAndStyle.md
 1581  references/library/liveActionAndTexture.md
 1826  references/library/performanceAndAction.md
 5339  references/library/photographyAndCamera.md
 2440  references/library/rhythmAndAnalysis.md
 3316  references/library/settingAndSpace.md
 1170  references/library/whiteboxAndStoryboard.md
 1018  references/library/worldAndPowers.md
```
`SKILL.md` frontmatter：
```yaml
name: film-expert-catalog
description: 九阶段导演增强项的目录与用法 —— 71 项可按需挂载的拍摄方法（…）。…
metadata:
  version: "1.0.0"
  displayName: 九阶段导演增强目录（71 项）
  source: 自撰
```
**编号体系与功能分类对齐洋子 `film-expert-bridge`（结构事实），但中文名/英文名/一句用途/全部正文均为自撰**（SKILL.md L41–43 明确声明）。

### 1.7.3 `platform/core/film_bridge/skill_catalog.py`（210 行）—— 71 项注入引擎
| 项 | 值 |
|---|---|
| `CATALOG_VERSION` | `"1.0.0"` |
| `SELECTION_KEY` | `"agent_skill_selection"` |
| `MAX_PICKS_PER_STAGE` | `10` |
| `_ITEM_ID` | `^\d{2}-[A-Z]$` ← **id 形态硬校验** |
| `_ROW` | 目录表格行正则（`| NN-X | 中文名 | 英文名 | 一句用途 |`） |
| `_SECTION` | `^## +(.+?)（(\d+) 项）\s*$` |
| `catalog_root()` | `{WORKSPACE_ROOT}/toonflow/data/skills/film-expert-catalog/references` |
| `load_catalog(expected_count=71)` | **解析出 ≠ 71 直接抛 `catalog_count_mismatch`** |
| `CATEGORY_FILES` | 13 个中文分类 → 13 个正文库文件名的硬映射 |
| `PREFIX_STAGE` | `00`→通用, `01`→S01 … `09`→S09（**无 06**） |
| `resolve_items(ids)` | **只解析传入 id**（零上下文保证：未勾选的条目根本读不到） |
| `skill_block(selection, stage_id)` | 空勾选 ⇒ 返回空串 ⇒ **提示词逐字不变** |
| `validate_selection_shape()` | 阶段必须 `^S0[1-9]$`；每阶段 ≤10；id 必须匹配 `_ITEM_ID`；去重 |
| `selection_payload()` | 逐阶段 `body_sha256` + `block_sha256` + 总 `payload_hash`（内容寻址） |

### 1.7.4 `platform/core/film_bridge/skills_api.py`（100 行）—— HTTP 出口
| 路由 | 方法 | 行为 |
|---|---|---|
| `/api/film-bridge/skills/catalog` | GET | 71 项目录 + `prefix_stage` + `max_picks_per_stage` |
| `/api/film-bridge/skills/selection` | GET/POST | 读/存勾选（白名单通道 `agent_state.save_agent_state`），返回注入载荷 hash |
| `/api/film-bridge/skills/inject-preview` | POST | 预演本阶段注入文本与 hash（**与出稿同一 `skill_block` 装配函数**） |

### 1.7.5 `toonflow/apps/server/src/agent/skills/index.ts`（91 行）—— DSH/SDK 技能加载
```ts
loadSkills({ cwd, agentDir: join(cwd, ".agent"), includeDefaults: false,
  skillPaths: [ join(cwd,"skill"), join(dirname(conf.path),"skills") ] })
```
- 同名技能**工作区优先**；列表与运行时共用 SDK 扫描规则
- `result.skills` 过滤：数据目录内的技能需 `isEnabled(name)`
- `locate()` → `inspectSkillPath()`（路径穿越）→ `resolveWorkspacePath()`
- `write()` → `inspectSkillContent()`（可执行/密钥/越权工具声明）→ **一律拒绝不落盘**
- **写入守卫**（`guard.ts`）：
  - `executableExtensions`：`.sh .bash .zsh .fish .cmd .bat .ps1 .psm1 .exe .dll .so .dylib .jar .msi .app .py .pyc .pyo .js .mjs .cjs .ts .rb .pl .php .go .rs .lua .vbs .com`
  - `permissionFrontmatterKeys`：`tools allowed-tools tool mcp mcpservers permissions hooks preinstall postinstall install commands scripts exec shell env secrets credentials`
  - `secretPatterns`：sk- / gh?_ / AKIA / Bearer / PRIVATE KEY / AIza
  - `downloadExecutePatterns`：`curl|wget|iwr` 管道进 `sh|bash|pwsh|python|node`
  - `skillGuardMessages`：可执行代码→**已隔离**；疑似密钥→**已隔离**；越权工具→**已拒绝**；路径穿越/跨项目→**已拒绝**

**关键**：`.py` **已在** `executableExtensions` 白名单阻断里；`.command` **不在**（洋子的 `film-knowledge-bridge` 有 2 个 `.command`）→ **引入前必须把 `.command` 补进 `executableExtensions`**，否则会漏过守卫落盘。这是一个具体、可落地的缺口。

### 1.7.6 `toonflow/apps/web/src/components/agent/skillMenu.vue`（231 行）
- `/skill:<name>` token 形式；`GET /api/agent/skills?directory=…`（带 `x-toonflow-workspace: 1`）
- 分组：**命令** / **技能**；技能项显示 `displayName` + `description` + `name`
- 键盘导航（↑↓/Enter/Tab/Esc）、`aria-*` 完整

### 1.7.7 `docs/legal/SKILL-SOURCE-LEDGER.md`（P0-07 台账）
**结构**：§0 边界与净室纪律（2026-12-06 修订注记：净室限制已解除，授权实现者可取证/导入/复刻）→ §1 字段定义（14 列 / 4 档 `source_category` / `license` 规则 / `status` 词表 / 为什么无正文列）→ §2 71 项来源与结构（手册依据、分组统计、06 组缺失的如实记录）→ §3 71 行数据表 → §4–§8（待决项 R4/R5/R8、B1/B2/B4）

**14 列**：`skill_id | name | purpose | stage | stage_name | version | body_ref | source_category | license | evidence | similarity_review | test | status | notes`

**`source_category` 4 档**：

| 取值 | `license` | 适用 |
|---|---|---|
| `自撰` | `MIT` | 默认路径（本项目独立撰写正文） |
| `负责人授权复刻` | `PROPRIETARY（洋子专有·负责人授权）` | 2026-12-03 裁决新增档；洋子专有正文逐字复刻 |
| `授权导入` | 待授权文件确定 | 取得授权文件后导入 |
| `上游MIT继承` | `MIT` | 一般不适用于技能正文 |

**填表硬规则**：① 一行一档，不得混合（混合取最严格档）；② 不得伪装（授权复刻不得标自撰，自撰不得标复刻）；③ `license` 不得虚构 SPDX；④ **授权范围有边界**——`[裁决]` 只覆盖 `[BOM]` 中原 `license=UNKNOWN` 的 33 行（现 31 行 `PROPRIETARY` + 2 行 `MIT（版权）·商标权保留`），**台账之外的洋子素材仍无授权，只能自撰**。

**当前状态**：71 条已 `implemented`（2026-12-13 P5-01 回填），`source_category` 全为 `自撰` / `license` 全为 `MIT`。

## 1.8 全量引入 16 个 yokoSkills 的具体设计

### 1.8.1 目标目录位置（三层，各司其职）

```
① 工作台标准技能层（可被 SDK 扫描 → DSH skill-filesystem / Cordis 技能插件可见）
   toonflow/data/skills/
     ├─ film-expert-catalog/          ← 【不动】现有 71 项自撰目录
     ├─ ai-film-router/               ← 【新增】12 阶段 Skill 缺的两个之一
     ├─ film-knowledge-bridge/        ← 【新增】
     └─ yoko/                         ← 【新增】自由模式 4 个独立 Skill
          ├─ laotang/
          ├─ laotang-seedance25/
          ├─ meilang/
          └─ seedance/

② 授权素材库（只读大件，不进技能扫描路径，避免 SDK 扫描开销与守卫冲突）
   toonflow/data/skills/_vendor/yoko/            ← 或者放 platform 侧，见 §1.8.5
     ├─ film-expert-bridge/           ← 180 files / 1.63 MiB（71 项分支正文 + 打斗库）
     └─ meilang/                      ← 181 files / 2.76 MiB（五层 + r01 + 战斗库）
   说明：这 2 个大目录若整份进 `data/skills/` 根，SDK 的 `loadSkills` 会把它们当技能扫描，
         且 43 个 .py 会直接撞上 P5-04 守卫。**必须放技能扫描路径之外。**

③ 只读素材（图片/二进制，SDK 只认 SKILL.md，不受影响）
   toonflow/data/assets/directorPortraits/  ← 见 PART 2 结论
```

### 1.8.2 命名空间（避免与 fork 技能撞名）

**双保险三层命名：**

| 层 | 规则 | 例 |
|---|---|---|
| **目录名** | 保持洋子原名（便于逐字比对与复刻审计） | `data/skills/film-screenplay/` |
| **frontmatter `name`** | **加 `yoko-` 前缀** | `name: yoko-film-screenplay` |
| **UI displayName** | 保留原中文名 + 来源角标 | `displayName: 05 剧本深度融合（洋子复刻）` |

**为什么必须加前缀**：SDK 规则是「同名技能工作区优先」。若 `name` 直接用 `film-screenplay`，会与现有 fork 的 `film-screenplay/` **撞名**，`loadSkills` 只会保留工作区那个（Yoko 版被吞掉），或行为随扫描顺序漂移 —— **不可预测 = 不可接受**。加前缀后两套并存、语义清晰。

**但 12 阶段 Skill 里 11 个与 fork 同名**，这里要分两种情况处理：

| 情况 | 目录 | 策略 |
|---|---|---|
| **A. 阶段 Skill（12 个）** | 与 fork 11 个同名 | **保留目录名**（平台 `data/skills/film-screenplay` 已经是 fork 自撰版）→ **改为在 fork 版的 `references/` 下挂 `yoko/` 子目录**，frontmatter `name` 加前缀。这样：① 不新增 SDK 扫描条目、不撞名；② fork 阶段 Skill 正文保持不变（不破坏现有 pytest）；③ Yoko 正文以 `references/yoko/` 形式被 `film-expert-bridge` 式按需加载 |
| **B. 自由模式 Skill（4 个）** | `laotang` / `laotang-seedance25` / `meilang` / `seedance` **与 fork 不撞名** | 新增 `data/skills/yoko/<name>/`，frontmatter `name` 保持洋子原值（`short-film-direct` 等），因为不撞名就不需要前缀；UI displayName 加「洋子」角标 |

**A 类的具体落法（以 `film-screenplay` 为例）**：
```
toonflow/data/skills/film-screenplay/
  SKILL.md                      ← 【原样不动】
  references/source.md          ← 【原样不动】
  references/novel-adaptation.md ← 【原样不动】
  references/yoko/
    SKILL.md                    ← 洋子版（name: yoko-film-screenplay）
    references/source.md        ← 洋子原样
    references/novel-adaptation.md
```
这样洋子版是**可按需整篇直读**的独立技能单元（洋子自己也是这个模式：`film-cinedance/references/continuity-compiler.md` 等），且**不进入 SDK 顶层技能列表**，不会与 fork 撞名、不会破坏现有加载与测试。

**B 类的具体落法**：
```
toonflow/data/skills/yoko/laotang-seedance25/
  SKILL.md                      ← name: laotang-seedance25-director（洋子原值）
  references/laotang/*.md
  references/seedance/schema-example.json
  scripts/build.py              ← 【见 §1.8.4】
```

### 1.8.3 DSH `skill-filesystem` / Cordis 技能插件：自由模式 vs 引导模式

**先说清事实**：`toonflow` 侧的技能加载走的是 **`@earendil-works/pi-coding-agent` 的 `loadSkills()`**（`index.ts` L13–24），skill 路径 = `[cwd/skill, dirname(conf.path)/skills]`；DSH 的 `skill-filesystem` / Cordis 技能插件是**另一层**（DSH 自身会话里的技能装载），两者是**平行而非串联**的关系。因此：

| 模式 | 加载路径 | yokoSkills 16 项的表现 |
|---|---|---|
| **自由模式（free）** | 无阶段约束，用户直接 `/skill:<name>` 或自然语言调用；洋子侧对应 `stage="free"`，允许跨项目 | **4 个自由模式 Skill 直接可用**（`yoko/laotang` / `yoko/laotang-seedance25` / `yoko/meilang` / `yoko/seedance`），因为它们本身就是自由模式入口；12 个阶段 Skill 在自由模式下**只作为「按需直读的方法库」**，由 `film-expert-bridge` 的挂载机制调用 |
| **引导模式（阶段化 / S01–S09）** | `stage` 锁定，技能按阶段前缀匹配 | 12 个阶段 Skill 按 §1.7.1 的目录归位（`film-synopsis`→S01 … `film-cinedance`→S09），`ai-film-router` 作为跨阶段总控；**71 项仍走 `agent_skill_selection` 逐阶段勾选**，与 Yoko 的 `stage-menu.md` 编号体系同构（都是 `NN-X`） |

**关键设计约束**：
1. **不要引入第 3 套 id 体系**。Yoko 的 71 项 id 与 fork 的 71 项 id **完全相同**（`00-A`…`09-Q`），但**归属不同**：fork 的 71 项是**自撰正文**（`film-expert-catalog/references/library/*.md`），洋子的 71 项是**授权正文**（`film-expert-bridge/references/library/**` + `modules/`）。**同一 id 挂两套正文会撞车。**
2. **建议做法**：把洋子 71 项**作为 `film-expert-catalog` 的「可选原文对照层」**，用**独立 id 空间**存放，例如 `Y00-A` / `Y09-Q`（前缀 `Y`），或者更干净地——**不作为勾选项，而是作为「增强桥扩展包」**：`film-expert-bridge` 的 `resource-map.json` 已有 `owner` 字段（指回 `film-cinedance` 等阶段 Skill），说明洋子 71 项与 12 阶段 Skill 是**同一套内部结构**。因此引入后最自然的是：
   - 保留 fork 的 `NN-X` 71 项**不变**（`agent_skill_selection` 校验、pytest 全绿）
   - 洋子 71 项以 **`Y` 前缀新 id** 存在 `film-expert-catalog/references/yokoLibrary/`，作为**并列的第二来源**，在 `skill_catalog.py` 里作为**新 catalog**（`CATALOG_VERSION = "2.0.0"`）而不是改现有 catalog
   - 或更保守（推荐第一期）：**先只引 SKILL.md + references 正文作为可直读资料层，不进勾选通道**，只加一个「读洋子 71 项原文」的入口
3. `MAX_PICKS_PER_STAGE = 10` 是 fork 现行上限；洋子侧 `bun/index.js` 的 `visualStyles` 有「选定最多 3 项」的硬上限（`ids: Se(M().max(1000)).max(3)`），说明**多选上限是产品口径而非技术限制**，引入时不要顺手改 fork 的 10。

### 1.8.4 脚本处理（只解析不执行 / 隔离可执行代码）

**P5-04 规则原文**（`guard.ts` L4–18 口径来源）：
- `parse_only` —— **只解析不执行**：上传只解析内容并落盘，**从不执行**其中任何东西；
- `isolate_executable_or_secret` —— 含**可执行代码**或**疑似密钥**的包要**隔离**；
- `expands_tool_allowlist` —— **否**（授权不膨胀）。

**43 个脚本的处置方案（三分法）：**

| 类别 | 数量 | 处置 |
|---|---|---|
| **① 门禁/编译脚本（价值高、有副作用）** | `meilang/scripts/` 20 个（`shot_compile.py` / `compile_check.py` / `sfd_gate.py` / `sfd_run.py` / `prompt_format_gate.py` / `sfd_rules.py` / `shot_motion_gate.py` / `vv_review.py` / `render_preview.py` / `sfd_probe.py` / `sfd_deps.py` / `sfd_signature_scan.py` / `sfd_take_json.py` / `dp_mark.py` / `gen_dp_card.py` / `dlg_integrity.py` / `asr_transcribe.py`）+ `laotang-seedance25/scripts/build.py` + `seedance/scripts/build.py` + `ai-film-router/scripts/artifact_guard.py` | **默认不引入**（`.py` 已被 `executableExtensions` 阻断）。如需保留能力：<br>① 落到 **`skills/` 之外的 `tools/` 或 `platform/core/film_bridge/compilers/`**，由平台侧以**受控子进程**调用（manifest 登记白名单 + 固定 argv + 无网络 + 无 shell），<br>② **不复用** `guard.ts` 的上传通道（上传通道永远拒绝可执行文件），<br>③ 每次调用写**执行收据**（argv/输入 hash/输出 hash/退出码），沿用 `film_bridge/receipts.py` 既有机制 |
| **② 知识库脚本（写本机索引）** | `film-knowledge-bridge/scripts/` 10 个（`md_index.py` / `md_search.py` / `update_knowledge_index.py` / `retrieve_stage_sources.py` / `configure_knowledge_base.py` + 2 `.ps1` + 2 `.command`） | **只引 `.md`/`.json` 说明部分**（`inbox-workflow.md` / `profile-example.json` / `knowledge-base-template.json`），**脚本一律不引**。若后续要重建索引，由平台侧 Python 模块重写（项目已有 Python 栈，无需引入外部脚本） |
| **③ 资产/工程守护脚本（写用户工程）** | `ai-film-router/scripts/` 其余 6 个（`artifactRecovery.py` / `project_paths.py` / `query_local_knowledge.py` + 3 `.ps1`，含中文名 `升级当前电影工程规则.ps1`） | **不引脚本**；把 `references/project-rules/*.md`（AGENTS.md / artifact-registry / routing / brief / project-status / session-checkpoint / reference-memory / scene-registry-template / reference-application-template）作为**规则文档**引入，由平台的 `film_bridge` 现有能力承载。中文文件名 `升级当前电影工程规则.ps1` 需**改名**（项目命名规范：小驼峰、无短横线） |

**必须补的两个守卫缺口**（写代码时的具体改动点）：

1. **`guard.ts` 的 `executableExtensions` 缺 `.command`** → 洋子 `film-knowledge-bridge` 有 2 个 `.command`（macOS 启动器），当前守卫**不会拦**。必须补：
   ```ts
   const executableExtensions = new Set([
     ".sh", ".bash", ".zsh", ".fish", ".cmd", ".bat", ".command",  // ← 补 .command
     ".ps1", ".psm1", ".exe", ".dll", ".so", ".dylib", ".jar", ".msi", ".app",
     ".py", ".pyc", ".pyo", ".js", ".mjs", ".cjs", ".ts", ".rb", ".pl", ".php",
     ".go", ".rs", ".lua", ".vbs", ".com",
   ]);
   ```
2. **frontmatter 的 `metadata` 不得含权限类字段**：Yoko 的 `laotang-seedance25` frontmatter 含 `metadata.source_storyboard` / `metadata.source_compiler`，**安全**（不是 `tools`/`permissions`）。但 `guard.ts` 的 `permissionFrontmatterKeys` 是**顶层 key** 匹配，`metadata` 子字典**不被递归检查** → 引入时应在 `inspectSkillContent` 里**递归检查 frontmatter 的所有层级**，否则 `metadata: { tools: [...] }` 可绕过。

**P5-06 manifest 的关系**：16 个 Skill 引入后，**manifest 必须登记**每个 Skill 的：
- `source`（洋子安装包相对路径 + 文件 sha256）
- `license`（见 §1.8.6）
- `readable_paths`（允许直读的 references 白名单）
- `executable_paths`（**恒为空** —— 走「只解析不执行」）
- `tool_allowlist`（**不膨胀**，继承现有）
- `network`（**否**）

### 1.8.5 `SKILL-SOURCE-LEDGER.md` 的 `source_category` 与 `license` 怎么填

**这是本次引入最需要负责人拍板的一格。** 台账 §1.2 的四档里，与本次相关的是两档：

| 路线 | `source_category` | `license` | `evidence` 必填 | `similarity_review` | 适用条件 |
|---|---|---|---|---|---|
| **路线 A（推荐给 16 个 Skill 正文）** | `负责人授权复刻` | `PROPRIETARY（洋子专有·负责人授权）` | ① `[裁决]` 2026-12-03 记录引用（执行计划 §1 执行记录 / `docs/legal/README.md` §2.1.1）；② `[BOM]` 对应行的 `asset_id` + `submission_path`；③ 正文交付通道记录（谁提供、以何形式留档，见 §8 B1） | **逐字复刻，无相似性问题** | **前提**：正文确实落在 `[BOM]` 已授权范围内 |
| **路线 B（默认路径）** | `自撰` | `MIT` | 自撰说明（撰写依据 = `[M]` 公开的编号/名称/用途）+ 差异说明 | 与参考的差异说明 | 未取得授权、或授权不可用 |

**逐项建议**：

| 内容 | `source_category` | `license` | 理由 |
|---|---|---|---|
| **16 个 yokoSkills 的 SKILL.md + references 正文** | `负责人授权复刻` | `PROPRIETARY（洋子专有·负责人授权）` | 负责人已确认全复刻引入；这些文件在 `[BOM]` 中有对应 `asset_id`（如 `AST-fc7048ab` = `stable/app/Resources/app/yokoSkills/film-stress-test/SKILL.md`，`PROPRIETARY（洋子专有·负责人授权）` / `APPROVED`）。**但必须逐个核对 `[BOM]` 是否覆盖全部 16 个目录** —— 台账 §1.2 规则 ④ 明确「台账之外的洋子素材仍无授权，只能自撰」。**待核：16 个目录的 `[BOM]` 覆盖度** |
| **71 项自撰正文（现有 `film-expert-catalog`）** | **保持 `自撰` / `MIT` 不变** | 同左 | 本次引入**不动**它。引入后需在 `notes` 追加「洋子授权复刻版另存 `Y` 命名空间」 |
| **洋子 71 项原文（若引入）** | `负责人授权复刻` | `PROPRIETARY（洋子专有·负责人授权）` | 同上，但 id 空间为 `Y` 前缀 |
| **`film-expert-bridge` 的 180 个文件里的打斗库** | `负责人授权复刻` | 同上 | 同上 |
| **43 个脚本** | **不登记**（不引入） | — | 只解析不执行 ⇒ 不落盘 ⇒ 不需要台账条目 |

**必须新增的台账结构**：现台账 §3 的表是「71 项技能表」，16 个 yokoSkills 是**另一个实体类型**。建议**新增 §3-bis「yokoSkills 复刻技能表」**，沿用 14 列，但：
- `skill_id` 用**目录名/原 frontmatter name**（不是 `NN-X`）
- `stage` 填**阶段号**（01–09 / bridge / free）
- `body_ref` 指向 `toonflow/data/skills/<...>/references/yoko/...` + sha256
- `evidence` 填 `[裁决]` + `[BOM]` asset_id + 交付通道
- `test` 按台账 §1.1 要求「注入有效性」+「内容效果」两类用例分别验收

**待核**：`[BOM]`（`docs/legal/ASSET-BOM.csv`，64 行 × 14 列）对这 16 个目录的**逐目录覆盖度**与 `asset_id` 对应关系。

### 1.8.6 小说转剧本映射

**明确答案：`film-screenplay`（05 剧本深度融合）。**

证据链：
1. `film-screenplay/SKILL.md` description 原文：*"Deeply merge and format user-approved story materials into a director-ready screenplay, or revise an existing screenplay, when the router selects stage 05-screenplay."*
2. `film-screenplay/references/novel-adaptation.md`（4,564 B）—— **专门的小说改编正文**，是全 16 个目录里**唯一**一份改编专用参考。
3. `film-screenplay/SKILL.md` 章节 `## 04 与 05 的职责分界（核心纪律）` + `## 05 场次硬边界与新版 04 自动重锁表规则` + `## 05 成稿时长复核` + `## 交付物与确认后分流`。
4. 上游依赖链：`ai-film-router`（总控路由）→ `film-synopsis`（S01 概念锚定）→ `film-characters`（S02 角色圣经）→ `film-worldbuilding`（S03 世界观，可选）→ `film-treatment`（S04 分场大纲）→ **`film-screenplay`（S05 剧本）** → `film-stress-test`（S06 压力测试）→ `film-lira-assets`（S07 资产）→ `film-acting`（S08 表演）→ `film-cinedance`（S09 镜头）。
5. **注意**：`film-screenplay` 的 description 说的是「merge user-approved story materials」——**它假定上游 01–04 已完成**。所以「小说转剧本」的完整路径是 `ai-film-router` 路由 → 01/02/03/04 → **05 才是小说正文落地的那一步**。

**辅助映射**：
- 小说**分场**（把长篇拆成场次）→ `film-treatment`（04）
- 小说**人物小传** → `film-characters`（02）
- 小说**世界观设定** → `film-worldbuilding`（03）
- 小说**节奏/留存**诊断 → `film-stress-test`（06）
- 小说→**分镜**（不是剧本）→ `laotang` / `laotang-seedance25` / `meilang`
- 小说→**视频提示词** → `seedance` / `film-cinedance`

**项目侧落点**：平台已有 `film-screenplay` 目录（fork 自撰版）。引入洋子版后，`references/yoko/` 下放洋子的 `SKILL.md` + `source.md` + `novel-adaptation.md`；`references/novel-adaptation.md` 已在 fork 版顶层存在 → 引入时需**先比对两者是否重复**，避免同一路径两套正文（建议洋子版放 `references/yoko/novel-adaptation.md`，fork 版保留在原位）。**待核：fork 版 `film-screenplay/references/novel-adaptation.md` 与洋子版是否同源。**

---

# PART 2 · `directorPortraits/` 184 个 webp vs 项目「导演风格与色卡」

## 2.1 文件实测

**路径**：`...\app\views\mainview\directorPortraits\`

| 项 | 实测值 |
|---|---|
| 文件总数 | **184**（全部 `.webp`，无其它扩展名） |
| 命名 | `director001.webp` … `director200.webp`（**3 位补零**） |
| 编号范围 | **1 – 200**（不是 1–204） |
| 缺失编号（1..204 内） | **20 个**：`59, 60, 62, 74, 78, 93, 97, 107, 134, 141, 165, 171, 175, 190, 195, 198, 201, 202, 203, 204` |
| 1..200 区间内缺失 | **16 个**：`59, 60, 62, 74, 78, 93, 97, 107, 134, 141, 165, 171, 175, 190, 195, 198` |
| 201–204 | **不存在**（Yoko 的色卡库只到 200） |
| 字节总量 | 1,384,468 B（≈1.32 MiB） |
| 单文件大小 | min 2,468 / max 14,660 / 平均 7,524 B |
| 编码 | 全部 **VP8（有损）** |
| 尺寸 | 绝大多数 **宽 179–240 × 高 300**；少数高度 < 300（240×142、240×180、240×238、192×195 等） |

**3 个抽样尺寸**（webp 头解析）：
```
director001.webp  VP8  240x289   3,842 B
director057.webp  VP8  200x300   9,278 B
director100.webp  VP8  238x300   6,744 B
director200.webp  VP8  220x300   6,184 B
```

## 2.2 `read_image` 实看：这些图是什么？

| 文件 | 实看结果 | 判读 |
|---|---|---|
| `director001.webp` | **阿尔弗雷德·希区柯克**的黑白正式肖像照（西装领带，正面偏侧，灰底） | **真实公众人物肖像**（照片） |
| `director057.webp` | **大卫·林奇**的彩色活动照（红发、眼镜、西装、红色字母背景板） | **真实公众人物肖像**（ publicity still ） |
| `director200.webp` | **简·坎皮恩**的彩色活动照（浅色卷发、黑高领、红唇） | **真实公众人物肖像**（照片） |

**结论：184 个 webp 是「200 位真实电影导演的肖像照片」，不是色卡、不是风格预览图、不是插画。**
每个文件的 `portraitSource` 指向 `portraits/NNN.jpg`（180 个 `.jpg` + 4 个 `.png`），说明它们是从更大的原始肖像照片**等比缩到 ≤240×300、转 WebP q80** 生成的（`bun/index.js` 中声明 `thumbnail:{format:"webp",maximumWidth:240,maximumHeight:300,quality:80}`）。

## 2.3 洋子色卡面板的真实数据数组（从 `bun/index.js` 静态提取）

在 `bun/index.js` 偏移 ~27,680,552 处定位到完整对象数组，**用容错解析器抽出 200 条**：

### 2.3.1 数组结构（每条 14 个字段，全部 200 条字段一致）
```js
{
  number: "001",                       // 三位编号
  name: "阿尔弗雷德·希区柯克",          // 中文全名
  english: "Alfred Hitchcock",          // 英文名（无空格）
  indexName: "希区柯克",                // 索引短名
  folderName: "希区柯克",               // 资料包目录名片段
  category: "黑色悬疑与冷调惊悚",         // 10 大分类
  summary: "精致对称构图下的互补色对比戏剧，阴影与眩晕感交织的悬疑美学。",  // 一句话风格概述
  sourceFolder: "01_黑色悬疑与冷调惊悚/001_AlfredHitchcock_希区柯克",
  portrait: "/directorPortraits/director001.webp",   // ← 肖像路径（184/200 有）
  portraitSource: { entry: "portraits/001.jpg", sha256: "fd156b92…" },  // 原图路径 + 哈希
  colors: [ {hex:"#1A2332", name:"深夜暗蓝"}, … ],    // ★ 6 个色值（hex + 中文色名）
  sourceSnapshot: { documentSha256: "c07b623a…", paletteSha256: "bb649afb…" },
  personRole: "director",               // 198 个 director + 2 个 cinematographer
  roleLabel: "导演"                      // 198 个「导演」+ 2 个「摄影师」
}
```

### 2.3.2 数量与分类
| 项 | 实测 |
|---|---|
| 条目总数 | **200** |
| 分类数 | **10**（+1 个数据污染项，见下） |
| 每条颜色数 | **全部 6 个**（200/200 一致） |
| 有肖像 | **184** |
| 无肖像（`portrait:""`, `portraitSource:null`） | **16** —— 编号 `059, 060, 062, 074, 078, 093, 097, 107, 134, 141, 165, 171, 175, 190, 195, 198` —— **与 1..200 的 16 个缺号完全一致** |
| `personRole` | `director` × 198，`cinematographer` × 2 |
| `roleLabel` | `导演` × 198，`摄影师` × 2 |

**10 大分类（实测计数）**：
```
黑色悬疑与冷调惊悚                20
霓虹黑色与赛博未来                20
极简冷构与静观长镜                20
巴洛克华丽与浓墨重彩              20
超现实梦幻与心理畸变              20
动作史诗与高饱和色彩              20
动画奇幻与异想视觉                20
浪漫柔光与复古色调                20
东方美学与留白意境                20
大地暖调与自然光诗意              18
摄影风格 · 大地暖调与自然光诗意      2   ← ⚠️ 数据污染：与上一分类实为同一类
```
→ 归一化后是 **10 个分类 × 20 = 200**。第 10 类被写成两个变体（`大地暖调与自然光诗意` 18 + `摄影风格 · 大地暖调与自然光诗意` 2）。**这是源数据瑕疵，引入时须归一化。**

分类序号与 `sourceFolder` 前缀一一对应：`01_` … `10_`。

### 2.3.3 5 条完整样例（含 hex 色值与提示关键词）
```
#001 阿尔弗雷德·希区柯克 / Alfred Hitchcock / 黑色悬疑与冷调惊悚
  summary: 精致对称构图下的互补色对比戏剧，阴影与眩晕感交织的悬疑美学。
  colors : #1A2332 深夜暗蓝 | #3D5A6C 雾霭钢蓝 | #8B6914 暗金琥珀
           | #C41E3A 恐惧猩红 | #2E4A38 深墨绿 | #D4C5A9 暖米肤
  portrait: /directorPortraits/director001.webp

#002 大卫·芬奇 / David Fincher / 黑色悬疑与冷调惊悚
  summary: 暗绿黄色调下的病态冷调美学，脏冷质感与精确构图构建的心理悬疑。
  colors : #1A2E2A 沼泽暗绿 | #3D4F4F 病灰绿 | #A89C3E 腐黄琥珀
           | #6B7B8A 冷钢灰蓝 | #8B1A1A 暗血暗红 | #C9C0A5 脏米肤

#057 凯瑞·福永 / Cary Fukunaga / 大地暖调与自然光诗意
  summary: 暖土战地与金色非洲交织的优雅暴力，在荒凉中开出的诗意美学。
  colors : #B8864A 沙漠土黄 | #8B5A2B 焦土棕褐 | #3D5A3D 沼泽深绿
           | #D4B896 暖沙肤色 | #5C4033 深棕暗影 | #C9A26A 金晖夕照

#100 萨姆·门德斯 / SamMendes / 巴洛克华丽与浓墨重彩
  summary: 长镜头舞台、暗蓝郊区、英伦冷美、精密调度
  colors : #2C3E50 深蓝灰 | #8B4513 暖木棕 | #7F8C8D 银雾灰
           | #DAA520 金菊黄 | #556B2F 暗橄榄 | #1C1C1C 炭黑

#144 新海诚 / MakotoShinkai / 动画奇幻与异想视觉
  summary: 唯美光影、青春距离、天空云海、城市孤独
  colors : #4FC3F7 天空蓝 | #FF8A65 夕阳橙 | #BA68C8 晚霞紫
           | #FFF9C4 阳光黄 | #7986CB 夜空蓝 | #81C784 青春绿

#200 克莱尔·德尼 / ClaireDenis / 东方美学与留白意境
  summary: 非洲记忆、身体感官、极简叙事、诗意留白
  colors : #FF8F00 非洲金 | #6D4C41 皮肤棕 | #2E7D32 热带绿
           | #C62828 血与肉 | #78909C 巴黎灰 | #1A1A1A 深黑
```
**「提示关键词」在源数据里没有独立字段** —— 它被压缩进了 `summary` 一句话（中文顿号分隔的 4–6 个关键词，如「长镜头舞台、暗蓝郊区、英伦冷美、精密调度」）。这是洋子数据模型的特征。

## 2.4 `visualStylePreviews/blender*.webp` 是什么（与 directorPortraits 完全不同）

`views/mainview/visualStylePreviews/` 只有 **8 个文件**（`blender0.webp` … `blender7.webp`，220,090 B）。

**它有独立许可文件**：`views/mainview/visualStyleLicenses.txt`（3,858 B），明确记载：
| 预览 | 作品 | 作者 | 许可 |
|---|---|---|---|
| blender0 | 3D动画 · 5.1 Singularity | Blender Studio | **CC-BY** |
| blender1 | 3D动画 · 4.5 LTS DOGWALK | Blender Studio | **CC-BY** |
| blender2 | 3D动画 · 4.2 LTS Gold | Blender Studio | **CC-BY** |
| blender3 | 3D动画 · 3.6 LTS Pet Projects | Blender Studio | **CC-BY** |
| blender4 | 3D动画 · 3.5 Cozy Kitchen | Nicole Morena | **CC-BY-SA** |
| blender5 | 3D动画 · 3.0 Sprite Fright | Blender Studio | **CC-BY** |
| blender6 | 3D动画 · 2.93 LTS Still Life | Erindale Woodford | **CC-BY** |
| blender7 | 3D动画 · 2.74 Fishy Cat | Manu Jarvinen | **CC0** |

同文件还登记了 **Krea-2 摄影风格预设**（MIT，github.com/aoleg/photographic-styles-and-wildcards-for-Krea-2，commit `2b09bf5b…`）。

**关键对照**：
| | `directorPortraits/` | `visualStylePreviews/` |
|---|---|---|
| 数量 | 184 | 8 |
| 内容 | 真实导演**肖像照片** | Blender **官方 demo 画面缩略图** |
| 用途 | 色卡卡片的**头像** | **3D 动画视觉风格**的预览图 |
| 许可 | **⚠️ 无任何许可文件** | ✅ `visualStyleLicenses.txt` 逐条 CC-BY / CC-BY-SA / CC0 |
| 被谁引用 | `bun/index.js`（`portrait:` 字段） | `bun/index.js`（8 次 `visualStylePreviews` 引用） |

**⚠️ 最重要的发现**：`visualStyleLicenses.txt` **只覆盖 blender 预览与 Krea 预设，完全没有提到 184 张导演肖像**。也就是说 **184 张真实公众人物肖像在洋子安装包里没有附带任何许可/来源说明**。这是引入时最大的权利缺口。

## 2.5 洋子前端/后端怎么用 directorPortraits

- **`bun/index.js` 184 次引用**：全部是 200 条数据里的 `portrait:"/directorPortraits/directorNNN.webp"` 字段。
- **`views/mainview/assets/*.js` 里 0 次引用** —— `directorPortraits` 不在前端 bundle 里，前端**通过 API 拿数据**，图片路径是 `/directorPortraits/...` 的**运行时 URL**，由主进程静态伺服。
- **API**：`POST /api/yoko/visualStyles`，MCP 工具名 `visualStyles.manage`，description：
  > 「管理项目画面气质与导演参考资料包：列出（list）、挂载本地目录（mount）、**选定最多 3 项**（select）、分页阅读（read）或新增自定义风格（add）。」
  参数：`operation` ∈ `list|read|cover|mount|select|add`；`select` 的 `ids` 硬上限 **3**。
- 另有 `film-expert-bridge` 的 **07-J「导演风格与本机色卡 / Local Visual References」** 分支项（`stage-menu.md` L24）：
  > 「挂载可选导演资料，按资产选用光色与构图；只读取选中资料，不把整库塞进上下文。」
  → 这是**洋子自己的**「导演风格」入口，挂在 S07 资产阶段。

## 2.6 项目平台当前的「导演风格与色卡」——**两套并存**

### 2.6.1 第一套：中性自撰色卡（`palettes.py` + `palettes.json` + `palettes_api.py`）

`platform/core/film_bridge/palettes.py`（188 行）文档字符串第 5 行原文：
> **「中性自撰：不使用真实导演姓名/肖像（规避肖像权与姓名权）」**
> **「不承诺数量：不写「200 套」；无公开来源的项标 `open`，不空壳凑数」**

`platform/config/film/palettes/palettes.json`（schema `film/palette-catalog/1`，version `1.0.0`）**只有 8 张卡**：

| id | name | source_category | license_ref | params |
|---|---|---|---|---|
| `coolUrban` | 冷峻都市 | 自撰 | L-SELF | tone/contrast/temperature/saturation/grain/mood |
| `warmRetro` | 暖黄怀旧 | 自撰 | L-SELF | 同上 |
| `noirContrast` | 高对比黑白 | 自撰 | L-SELF | 同上 |
| `morandiSoft` | 低饱和莫兰迪 | 自撰 | L-SELF | 同上 |
| `tealOrange` | 青橙电影感 | 自撰 | L-SELF | 同上 |
| `japanFresh` | 日系清新 | 自撰 | L-SELF | 同上 |
| `nightBlue` | 暗夜蓝调 | 自撰 | L-SELF | 同上 |
| `documentaryNatural` | 纪实自然光 | 自撰 | L-SELF | 同上 |

**8 张卡的 params 是文字描述，没有一个 hex 值**。例：
```json
{"tone":"冷青灰基调，阴影偏蓝","contrast":"中高","temperature":"偏冷（约 6500K）",
 "saturation":"中低","grain":"轻微","mood":"理性、疏离、都市感"}
```
多选冲突规则（显式可测）：黑白↔彩色互斥；`documentaryNatural`↔风格化互斥；`coolUrban`↔`warmRetro` 冷暖对撞。
注入走 **ContextManifest 同一通道**（重算 `context_manifest_hash`）+ `constraints.compute_payload_hash`。
自定义导入 `import_palette()` —— **只解析不执行**（JSON 解析 + schema 校验），同 id 需显式 `override: true`。

### 2.6.2 第二套：导演风格资料包（`director_palettes.py` + `directorStyleDialog.vue`）

`platform/core/film_bridge/director_palettes.py`（610 行）文档字符串第 1–31 行原文：

> **「平台原有的 `palettes.py` 是中性自撰色卡（不使用真实导演姓名，规避姓名权/肖像权）。本模块处理的是用户本机挂载的资料包目录（如 `directorStyleLibrary`）：里面有作者整理的真实导演色卡，由用户自己选择挂载、自己承担使用边界。两者不混：自撰卡走 `palettes` 通道，资料包卡走本模块。」**

**资料包目录契约（模块内明文写死）**：
```
directorStyleLibrary/
  先看这里.md
  01_黑色悬疑与冷调惊悚/            ← 分类目录（名字以数字开头）
    001_AlfredHitchcock_希区柯克/   ← 单张导演色卡
      色卡主文档.md                 ← 八节主文档
      assets/color_palettes/palette.json     ← 结构化色板（机器可读）
      assets/color_palettes/影调色卡.png      ← 横版色条图
      assets/color_palettes/palette_main.png
      assets/references/reference_color_prompt.md  ← 可复制的风格锚文本
      assets/references/reference_director_manifest.json
      prompts/{conversational,midjourney,stable_diffusion,video}_prompts.md
```

**这是决定性证据**：项目的 `_CATEGORY_RE = ^(\d{2})_(.+)$`、`_CARD_RE = ^(\d{3})_(.+)$`、示例 docstring 里写的就是 **`01_黑色悬疑与冷调惊悚` / `001_AlfredHitchcock_希区柯克`** —— **与洋子 200 人库的目录命名逐字一致**。项目侧的 `director_palettes.py` 就是**按洋子资料包格式实现的**，只是当前靠「用户本机挂载」提供数据。

**前端 UI**：`toonflow/packages/nodeShared/src/components/directorStyleDialog.vue`（452 行）
- 网格：4 列 × 每页 16 张卡
- 每张卡：**编号 `#{{id}}`** + 「导演」角标 + 中文名 + 英文名 + **缩略图**（`card.thumbnail`）+ **6 个 hex 色块**（`cardSwatches`，`background: swatch.hex`）+ **一句话概述** + 「查看风格与提示词」/「搜索资料↗」
- 工具栏：关键词搜索（搜中文名/英文名/概述/分类名/色名）+ 分类下拉筛选 + 「N 份」计数
- 详情弹窗 4 个 tab：
  1. **光色与构图** — 顶部大色板 + 分类/编号/国籍/活跃年代 + 「核心风格一句话」引用块 + **色板构成表格**（色号 / HEX / 色彩名称 / 占比 / 情绪含义）+ 光影特征列表 + 来源与引用折叠（避免项 + note）
  2. **影视截图** — `filmStills` 网格
  3. **图片提示词** — `conversational_prompts.md` / `midjourney` / `stable_diffusion` / `video` 多文件切换 + `<pre>` 全文
  4. **节点应用预览** — 资产卡片走 `nodePrompt`（追加三行）；视频镜头走 `videoStyleBlock`（并进 `detailed_description:` 段）
- 页脚：「挂载 / 管理资料」按钮 → 调 `/api/workspaces/selectDirectory` 选本机文件夹 → `scanDirectorLibrary(directory)` → `saveDirectorLibraryRoot(directory)`

**注入方式**（`directorPalettes.ts` L146–208）：
- 资产卡片：`appendDirectorPrompt()` —— **追加在原提示词之后**的三行（「视觉风格：…」「色板：…」「仅借鉴光色与所选技术参数；…」），**原提示词不动**（角色/场景/动作/时间不被改写）
- 视频镜头：`applyDirectorVideoPrompt()` —— 并进 `detailed_description:` 段标题之后；无该结构则退回末尾追加

**两套在同一个 UI 里的关系**（`toonflow/apps/web/src/features/originalWorkbench/index.vue`）：
- L10 顶部按钮「导演风格与色卡」→ 打开 `directorStyleDialog`（弹窗，**资料包**通路）
- L109–140 `paletteBar` 区 → `el-select multiple` 多选 + 「应用色卡」+ JSON 自定义导入框（**中性自撰卡**通路）

## 2.7 功能与展示对比表

| 维度 | 洋子 `directorPortraits` / 200 人色卡库 | 项目「导演风格与色卡」 | 是否一致 |
|---|---|---|---|
| **数量** | 色卡 **200** 张（10 分类 × 20）；肖像 **184** 张（16 张卡无肖像） | ① 自撰卡 **8** 张；② 资料包**不限量**（读用户挂载目录） | **❌ 数量不一致**（自撰通道 8 vs 200；资料包通道取决于用户） |
| **分类体系** | **10 大分类**（`01_`…`10_`，每类 20）；第 10 类有数据污染（18+2 两变体） | ① 自撰卡**无分类**（平铺 8 项）；② 资料包**有分类**（`NN_中文名` 目录），**代码已能解析 10 分类** | ❌ 自撰通道不一致；✅ **资料包通道一致** |
| **卡片内容字段** | `number / name / english / indexName / folderName / category / summary / sourceFolder / portrait / portraitSource / colors / sourceSnapshot / personRole / roleLabel`（14） | 资料包卡：`id / categoryId / category / categoryName / nameZh / nameEn / summary / swatches / thumbnail / hasDocument / hasPaletteJson / hasStylePrompt / hasPaletteImage / relativePath`（14） | **✅ 高度同构**（字段名不同、语义一一对应） |
| **是否有 hex 色值** | **✅ 有**，每卡 **6 个**，格式 `hex + 中文色名`（如 `#1A2332 深夜暗蓝`） | ① 自撰卡 **❌ 无 hex**（只有文字 tone/contrast/temperature/saturation/grain/mood）；② 资料包卡 **✅ 有**（`swatches[].code/hex/name/nameEn/ratio/group/emotion`，更细：含**占比 ratio** 与**情绪含义 emotion**） | ✅ **资料包通道一致且更细**；❌ 自撰通道不一致 |
| **是否有肖像图** | **✅ 有**（184/200 有） | ① 自撰卡 ❌ 无；② 资料包卡 ✅ 有（`thumbnail` 字段，从 `assets/film_stills/` 取图） | ✅ 资料包通道有（但**来源不同**：洋子是 `directorPortraits/`，项目是卡的 `film_stills/`） |
| **是否有风格预览图** | 单独的 `visualStylePreviews/blender*.webp` **8** 张（Blender demo，CC-BY/CC0）；**与导演色卡不是同一套** | 资料包卡有 `paletteImages`（色卡条图）与 `filmStills`（影视截图）；**无 Blender 预览** | ⚠️ **部分一致**：概念有（风格预览图），内容不同源 |
| **选择 / 多选交互** | `visualStyles` API `select` 硬上限 **3** 项 | ① 自撰卡：`el-select multiple`，平台 `detect_conflicts` 做黑白/彩色/冷暖冲突检测（**fail-closed**）；② 资料包：**单张「应用到当前节点」**，无多选 | ❌ **交互模型不同**（洋子 3 项多选 vs 项目资料包单选） |
| **注入提示词方式** | 阶段 09 编译时把导演风格**作为风格参考**挂到提示词（`07-J` 分支项：「按资产选用光色与构图」） | ① 自撰卡：**进 ContextManifest**（`palettes` 字段 + 重算 `context_manifest_hash` + `payload_hash`）；② 资料包：**追加三行**到资产提示词末尾 / 并进视频 `detailed_description:` 段，**原提示词不动** | ✅ **机制一致**（都是「只加不改」），但载体不同 |
| **自定义新增** | `visualStyles` API 有 `add`（新增自定义风格）；`skills.manage` 可建分类/改名/删 | ① 自撰卡：`import_palette()` JSON 导入（**只解析不执行**，同 id 需 `override:true`）；② 资料包：**只读，不写盘**（模块明文：「只读…不写盘」） | ✅ 都有「可新增」，但项目侧更保守（fail-closed） |
| **一句话概述** | `summary`（4–6 个中文顿号关键词，如「长镜头舞台、暗蓝郊区、英伦冷美、精密调度」） | 资料包卡 `summary` 从主文档「一、核心风格一句话」提取；自撰卡 ❌ 无 | ✅ 资料包通道一致 |
| **提示词文件** | 隐含在 `film-expert-bridge/references/visual/directorStyle.md` 与阶段 09 编译 | 资料包卡 `prompts/{conversational,midjourney,stable_diffusion,video}_prompts.md`（4 种） | ✅ 一致（项目侧更完整） |

### 展示形态对比

| | 洋子 | 项目 |
|---|---|---|
| 主界面形态 | 200 张卡的**肖像网格**（头像 + 名 + 色块） | ① 自撰通道：**多选下拉框**（无卡片、无色块、无图）② 资料包通道：**4 列卡片网格**（编号 + 导演角标 + 中文名 + 英文名 + 缩略图 + 6 色块 + 概述 + 两个动作按钮），16 张/页，带搜索 + 分类筛选 + 翻页 |
| 详情 | 阶段内读取（`07-J` 分支） | 4 tab 详情（光色与构图 / 影视截图 / 图片提示词 / 节点应用预览），色板表格含**占比**与**情绪含义** |
| 风格预览图 | `visualStylePreviews/blender0-7.webp` | `paletteImages` + `filmStills`（来自资料包） |

## 2.8 明确结论（回答负责人的原问题）

### Q：184 个 directorPortraits webp 与项目当前原创工作台的「导演风格与色卡」在功能与展示上是否一致？

**答：**

**① 数据层面：基本一致，但项目侧目前拿不到洋子这 200 张卡。**
- 项目的 `director_palettes.py` **就是按洋子 `directorStyleLibrary` 的目录契约实现的**（分类目录 `NN_中文名`、单卡目录 `NNN_英文名_中文名`、`palette.json` 色板、`film_stills`、`prompts/*.md`、八节主文档），连示例 docstring 都写着 `01_黑色悬疑与冷调惊悚` 与 `001_AlfredHitchcock_希区柯克`。**这不是巧合，是刻意对齐。**
- 但**当前数据来源是「用户本机挂载目录」**（`POST /api/filmBridge/directorPalettes/scan` + `library/save` 记工作区设置），洋子把 200 张卡与 184 张肖像**打在 APP 安装包内**（`bun/index.js` 内联数据 + `views/mainview/directorPortraits/`）。**项目侧没有把这套内置资源接进来** → 目前用户不挂资料包就看不到任何导演色卡。

**② 功能层面：不一致（3 处）。**
1. **数量**：洋子 200 张 vs 项目自撰通道 8 张 vs 项目资料包通道「用户有多少算多少」。
2. **多选模型**：洋子 `visualStyles` 硬上限 3 项多选；项目资料包通道是**单张「应用到当前节点」**，只有自撰通道支持多选（且带冲突检测）。
3. **自撰通道 vs 资料包通道割裂**：自撰卡有 hex 吗？没有。资料包卡有 hex 吗？有。但**同一个 UI 里两套卡的能力不对等**。

**③ 展示层面：项目的资料包通道明显更完整，洋子反而是「只有头像+色块」的简版。**
- 洋子 200 张卡 = 头像 + 名字 + 6 色块 + 一句话（色值与概述都在数据里，但**没有独立的色板表格、没有占比/情绪含义、没有影视截图 tab、没有多模型提示词 tab、没有节点应用预览**）。
- 项目资料包卡 = 头像 + 名字 + 色块 + 概述 + **色板表格（色号/HEX/名称/占比/情绪含义）** + **光影特征** + **来源与引用** + **影视截图 tab** + **4 种提示词 tab** + **节点应用预览 tab**。
- 换句话说：**项目在「展示深度」上已经超过洋子；缺的是「洋子那 200 条数据源」本身。**

### 2.8.1 导入建议（明确推荐）

**推荐：导入「风格/色值参数数据 + 自制或授权视觉」，不直接导入 184 张真实人物肖像照片。**

理由（证据）：

1. **肖像没有许可依据。** `visualStyleLicenses.txt` 只覆盖 8 张 blender 预览（CC-BY / CC-BY-SA / CC0）与 Krea-2 预设（MIT），**184 张真实公众人物肖像零许可说明**。而项目自己的 `palettes.py` 明确写了「不使用真实导演姓名/肖像（规避肖像权与姓名权）」，台账 §1.2 规则 ④ 也明确「台账之外的洋子素材仍无授权，只能自撰」。**直接搬运 184 张肖像与项目既有口径正面冲突。**

2. **肖像涉及双重权利。** ① **肖像权/公开人物形象权**：200 位在世/已故导演的肖像用于商业产品；② **姓名权/商誉**：把「希区柯克」等名字与「黑色悬疑」色卡打包成产品条目。洋子在 `bun/index.js` 里已经用 `personRole: "director"` / `roleLabel: "导演"` 做了标注，但那是**使用标注**，不是**授权**。

3. **但「风格/色值/概述」数据本身可用。** 这 200 条的 `colors`（6 hex + 中文色名）、`summary`（关键词）、`category`（10 分类）是**作者整理的创作参数**，不含肖像，表达的是「这类视觉气质用什么色、关键词怎么写」。这与项目 71 项技能「编号/用途自撰、正文自撰」的做法不同 —— 这批数据**可以走 `负责人授权复刻`**（前提：确认落在 `[BOM]` 授权范围内；`[BOM]` 登记的是 `palette.director` 文档，需核对覆盖度）。

**具体分三档：**

| 内容 | 建议 | 落地方式 |
|---|---|---|
| **① 200 条的 `colors`（hex + 色名）+ `summary` + 10 分类 + 编号/name/english** | **✅ 建议引入**，走 `负责人授权复刻` / `PROPRIETARY（洋子专有·负责人授权）` | 新建 `platform/config/film/palettes/directorPalettes.json`（或并入 `palettes.json` 的 `schema: film/palette-catalog/2`），**id 用 `NN-X` 之外的新空间**（如 `d001`…`d200` 或 `Y-001`…），**每卡 params 补齐 `colors`（6 hex）+ `summary` + `category`**，并**去掉 `name`/`english` 的真实人名** → 改为「中性风格名」（如 `d001` = 「冷调悬疑对称构图」），或者**保留名字但标 `name_rights: restricted`** 并在 UI 上标注 |
| **② 184 张肖像** | **⚠️ 暂不引入**；若坚持引入，必须：① 取得书面授权（洋子方 + 逐位肖像权利人/权利代理，或改用可商用替代图库）；② 在 `docs/legal/` 单独建 `DIRECTOR-PORTRAIT-LICENSES.md` 逐条登记（184 行）；③ 平台内**默认不展示**，仅在用户显式挂载自己的资料包时使用 | 若走「自制视觉」路线：用**风格抽象图形**（色块构图/光影示意/构图网格）替代人物照片 —— 既保留 4 列网格的视觉密度，又零肖像风险，且与 `swatches` 色块语义一致 |
| **③ 8 张 blender 预览 + Krea-2 预设** | **✅ 可以引入**，许可清晰（CC-BY / CC-BY-SA / CC0 / MIT） | 走 `上游MIT继承`? **不行** —— CC-BY 不是 MIT。按台账 §1.2，`授权导入` + `license` 填「CC-BY / CC-BY-SA / CC0（原样记录，不虚构 SPDX）」，`evidence` 填 `visualStyleLicenses.txt` 原文 + 原始 URL |

### 2.8.2 要做到「功能与展示一致」，具体需要什么

| 目标 | 需要做什么 | 工作量 |
|---|---|---|
| **① 200 张卡的数据源** | 抽 `bun/index.js` 里的 200 条 entry → 转成项目 `palette.json` schema → **归一化第 10 分类**（合并 18+2）→ 补 `d001`…`d200` id | 中（数据抽取 + 转换脚本） |
| **② 与 8 张自撰卡共存** | `palettes.json` 升 schema 到 `film/palette-catalog/2`，加 `kind: "neutral" \| "director"` 字段；`detect_conflicts` 按 kind 分别判定（导演卡之间不做黑白/冷暖互斥 —— 6 个色本来就有冷有暖） | 中（需改 `palettes.py` + `palettes_api.py` + 前端 `el-select` 分组） |
| **③ 卡片化展示（对齐项目资料包通道）** | 前端把 `el-select multiple` 升级为**可分组的色卡网格**（分类侧栏 + 色块 + 概述），复用 `directorStyleDialog.vue` 的 `styleCard` 样式 | 中 |
| **④ 展示一致性的最大缺口：图片** | 方案 A（推荐）：用**抽象风格图形**（SVG/Canvas 生成 6 色块 + 风格名，不含人物）；方案 B：导入 184 张肖像 + 完整许可登记 + 默认不展示 | A 小 / B 大（含法务） |
| **⑤ 风格预览图** | 引入 8 张 blender 预览（CC-BY 登记清晰）作为「3D 动画」类别的预览，或自绘 | 小 |
| **⑥ 多选上限对齐** | 项目自撰卡现无上限；洋子是 3。引入导演卡后建议**导演卡组单独上限 3**（与洋子一致），自撰卡组保持现状 | 小 |
| **⑦ 注入通道** | 导演卡走**与资料包卡相同的「只加不改」路径**（`appendDirectorPrompt` 三行 / 视频 `detailed_description:` 段），**不进 ContextManifest 的 `palettes` 字段**（那是自撰卡的通道），避免 hash 语义混淆 | 小 |

### 2.8.3 待核项

| # | 待核 | 原因 |
|---|---|---|
| 1 | `[BOM]`（`docs/legal/ASSET-BOM.csv`）对 16 个 yokoSkills 目录 + 200 条 palette 数据的**逐项覆盖度与 asset_id** | 台账 §1.2 规则 ④：授权只覆盖 `[BOM]` 内已登记项；未登记 ⇒ 只能自撰 |
| 2 | 洋子安装包内是否**另有** `directorStyleLibrary` 资料包（带 `palette.json` / `色卡主文档.md` / `film_stills` / `prompts`） | 本次在 `views/mainview/` 下只找到 `directorPortraits/` 与 `visualStylePreviews/`，**没找到**资料包目录。项目的 `director_palettes.py` 依赖完整资料包结构 —— **若洋子 APP 只内嵌了精简版（数据+头像），项目侧要自己生成 `palette.json` 等文件** |
| 3 | 洋子 `directorPortraits` 的**原始授权链**（`portraits/NNN.jpg` 的来源与许可） | 184 张肖像在 `visualStyleLicenses.txt` 中**零登记** |
| 4 | 200 条里 `personRole: "cinematographer"` 的 2 位是谁 | 数量为 2，编号未在本次提取中标出（**待核**） |
| 5 | fork `film-screenplay/references/novel-adaptation.md` 与洋子同名文件是否同源 | 避免引入后同路径两套正文 |
| 6 | `bun/index.js` 中 `visualStyles` 的 `cover`/`list` 具体返回体（是否也带 `colors`） | 本次只确认了 200 条内联数据的字段；API 层返回体未逐字段核对 |

---

## 附录 A · 关键文件路径索引

| 用途 | 绝对路径 |
|---|---|
| 洋子 16 技能根 | `C:\Users\Administrator\AppData\Local\local.aiStudio.yoko\stable\app\Resources\app\yokoSkills\` |
| 洋子主进程（含 200 条色卡数据） | `...\app\Resources\app\bun\index.js` |
| 洋子 MCP（不含技能/色卡） | `...\app\Resources\app\mcp\index.js`（9,427,711 B） |
| 洋子 184 肖像 | `...\app\views\mainview\directorPortraits\` |
| 洋子 8 风格预览 | `...\app\views\mainview\visualStylePreviews\` |
| 洋子预览许可 | `...\app\views\mainview\visualStyleLicenses.txt` |
| 项目 71 项自撰目录 | `C:\AI\Ai_Agent\AI自媒体赛道\toonflow\data\skills\film-expert-catalog\` |
| 项目 71 项注入引擎 | `C:\AI\Ai_Agent\AI自媒体赛道\platform\core\film_bridge\skill_catalog.py` |
| 项目 71 项 HTTP | `C:\AI\Ai_Agent\AI自媒体赛道\platform\core\film_bridge\skills_api.py` |
| 项目 8 张自撰色卡 | `C:\AI\Ai_Agent\AI自媒体赛道\platform\config\film\palettes\palettes.json` |
| 项目色卡引擎 | `C:\AI\Ai_Agent\AI自媒体赛道\platform\core\film_bridge\palettes.py` |
| 项目导演资料包引擎 | `C:\AI\Ai_Agent\AI自媒体赛道\platform\core\film_bridge\director_palettes.py` |
| 项目导演资料包前端 | `C:\AI\Ai_Agent\AI自媒体赛道\toonflow\packages\nodeShared\src\components\directorStyleDialog.vue` |
| 项目导演资料包客户端 | `C:\AI\Ai_Agent\AI自媒体赛道\toonflow\packages\nodeShared\src\directorPalettes.ts` |
| 项目上传守卫 | `C:\AI\Ai_Agent\AI自媒体赛道\toonflow\apps\server\src\agent\skills\guard.ts` |
| 项目技能加载 | `C:\AI\Ai_Agent\AI自媒体赛道\toonflow\apps\server\src\agent\skills\index.ts` |
| 项目技能菜单 | `C:\AI\Ai_Agent\AI自媒体赛道\toonflow\apps\web\src\components\agent\skillMenu.vue` |
| 项目工作台（色卡/技能 UI） | `C:\AI\Ai_Agent\AI自媒体赛道\toonflow\apps\web\src\features\originalWorkbench\index.vue` |
| 来源台账 | `C:\AI\Ai_Agent\AI自媒体赛道\docs\legal\SKILL-SOURCE-LEDGER.md` |

## 附录 B · 提取物（可复算）

| 内容 | 位置 |
|---|---|
| 200 条导演色卡数据（完整 JSON） | `%TEMP%\directors_full.json`（本机临时目录） |
| 200 条统计摘要 | `%TEMP%\directors_summary.txt` |
| 解析脚本 | `%TEMP%\extract_directors.py`（容错 JS-literal → JSON 解析器） |

**复算命令**（`bun/index.js` 定位锚点）：
```
{number:"001"  ……  }],metadataSource:
```
用 `LastIndexOf('entries:[', start)` 与 `IndexOf('}],metadataSource:', start)` 夹取；JS 的 `\xNN` 转义需先转成 `\u00NN`；裸 key 需补引号；裸 value 需补引号。

---

*报告完成时间：2026-12-28 · 全部结论均基于本机文件与源码实测，未采信任何二手描述*
