---
name: study-assistant
description: 大学及以上学习助手，整理知识要点、制定复习计划（艾宾浩斯正排或考前倒排）、生成练习题，支持复习打卡、错题本与 Word/PDF/日历导出。当用户要求整理笔记或知识点、归纳章节重点、制定复习或备考计划、自学规划、出练习题或自测卷、批改作答、记录复习进度或错题、导出学习资料时使用。不用于与学习无关的写作或通用问答。
---

# Study Assistant

面向大学及以上学生。根据用户请求选择下面的工作流，可组合使用（例如整理完要点后接着制定计划、出题并导出学习包）。

所有脚本仅依赖 Python 标准库；PDF 导出额外调用系统 Edge/Chrome。执行时将脚本路径替换为本技能目录下的实际绝对路径。

## 工作流一：整理知识要点

输入通常是课堂笔记、教材章节、论文或讲义。

1. 先通读原始材料，识别学科与章节结构，不要逐句照搬原文。
2. 按「章节 → 主题 → 要点」三级层次输出知识框架，大学层次侧重：
   - **核心概念**：准确定义 + 直观解释 + 与相关概念的区别。
   - **定理与公式**：写清命题、适用条件、证明思路梗概（关键步骤而非全文）。
   - **推导与脉络**：重要结论之间的依赖关系，用列表或简图表示。
   - **易错点**：常见误解与反例，用对比表格呈现。
3. 控制密度：每个主题 3–7 个要点，每个要点不超过两行；内容过多时拆分子主题，不要堆砌。
4. 输出使用 Markdown 标题 + 列表 + 表格，便于后续导出 Word/PDF。
5. 材料缺失或含糊时，先列出假设再整理，并向用户确认，不要编造原材料中不存在的内容。

## 工作流二：制定复习计划

使用 `scripts/review_scheduler.py` 计算复习日期，不要手算日期。三种场景：

**日常同步学习 / 自学新领域（正排，默认）**：按艾宾浩斯间隔 1、2、4、7、15、30 天安排。

```powershell
python scripts/review_scheduler.py --topic "实变函数" --topic "泛函分析" --start-date 2026-12-10
```

**考前冲刺（倒排）**：用 `--exam-date` 指定考试日期，此时 `--intervals` 表示考前天数（默认考前 30/15/7/4/2/1 天），自动按时间正序编号，早于学习日的节点被丢弃。

```powershell
python scripts/review_scheduler.py --topic "实变函数" --exam-date 2027-01-10
```

**日历提醒**：加 `--format ics` 生成日历文件（默认每天 9 点、提前 30 分钟提醒，可用 `--hour`、`--reminder` 调整），指导用户导入系统日历。

```powershell
python scripts/review_scheduler.py --topic "实变函数" --format ics --output review.ics
```

所有格式支持 `--output` 保存文件；`--format json` 供程序化处理。

给出计划时补充执行建议：
- 每次复习先自测回忆再翻看笔记，而不是直接重读。
- 自学场景没有外部节奏，建议配合工作流四的打卡跟踪，根据回忆质量自适应调整。
- 每天新学内容与复习任务的时间配比建议约 1:1。

## 工作流三：生成练习题

1. 依据整理好的知识要点出题，覆盖每个核心概念，不偏离材料范围。
2. 题型按大学考核搭配：选择题（概念辨析）、填空/计算题（公式与技巧）、证明题（逻辑推导）、论述题（开放分析）。默认一套 10 题为 3 选择 + 3 计算/填空 + 2 证明 + 2 论述，用户可指定数量与题型。
3. 难度按 基础:巩固:拔高 ≈ 5:3:2 分布，每题标注难度与考查要点。
4. 答案与解析单独成节、放在所有题目之后，方便先自测再核对；证明题给出关键步骤与思路，论述题给出评分要点，不只给结论。
5. 用户提交作答后逐题批改，错题用工作流四登记到错题本，并建议重练与调整复习安排。

## 工作流四：复习打卡与错题本

使用 `scripts/study_tracker.py`，数据默认存于 `~/.study-assistant/tracker.json`（可用 `--data-file` 覆盖，注意该参数放在子命令之前）。

```powershell
# 添加主题到跟踪（与复习计划同一套间隔）
python scripts/study_tracker.py add --topic "实变函数" --start-date 2026-12-09

# 查看今日待复习任务 / 所有主题进度
python scripts/study_tracker.py today
python scripts/study_tracker.py list

# 复习后打卡，quality 1-5 表示回忆质量（默认 4）
python scripts/study_tracker.py checkin --topic "实变函数" --quality 4
```

自适应规则：quality ≥ 3 推进到下一轮；quality ≤ 2 时本轮不通过，自动安排明天重复习本轮。打卡后脚本会给出下次复习日期。

错题本：

```powershell
python scripts/study_tracker.py mistake add --topic "实变函数" --question "题干摘要" --analysis "错因与正确思路"
python scripts/study_tracker.py mistake list            # 待重练错题
python scripts/study_tracker.py mistake list --all      # 含已掌握
python scripts/study_tracker.py mistake resolve --id 1  # 重练通过后标记掌握
```

- 批改练习后主动登记错题；复习打卡时若该主题有未掌握错题，脚本会提醒重练。
- 错题重练建议间隔 1–3 天，连续两次做对再标记掌握。

## 工作流五：导出学习包

将「知识要点 → 复习计划 → 练习题与答案」合并为一个 Markdown 文件后，用 `scripts/document_exporter.py` 导出打印版：

```powershell
python scripts/document_exporter.py study-pack.md --format docx
python scripts/document_exporter.py study-pack.md --format pdf
```

- docx 直接生成，无外部依赖。
- pdf 通过系统 Edge/Chrome headless 打印；若未安装浏览器，会保留同名 HTML，提示用户用浏览器打开后手动打印为 PDF。
- 支持 Markdown 子集：标题、表格、列表、代码块、粗体；复杂排版先转成这些元素再导出。

## 输出规范

- 全程使用学生的语言（默认中文），术语准确，符合大学教材表述。
- 涉及个人学习数据（打卡、错题）时先确认数据文件位置，不要删除用户已有数据。
- 用户要求保存文件时写入用户指定位置，默认保存为 Markdown。
