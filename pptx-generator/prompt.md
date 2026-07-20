# pptx-generator Skill 测试用例

用于验证 `pptx-generator` skill 能否被正确触发，并完整执行「素材 → JSON → 脚本 → PPTX」工作流。

## 使用方法

1. 将 `pptx-generator` 文件夹放入 Cursor skills 目录（如 `~/.cursor/skills/pptx-generator/`）
2. 在 Cursor 新对话中，通过 `@pptx-generator` 或自然语言触发 skill
3. 按下方用例逐条发送 **用户 Prompt**
4. 对照 **验收标准** 勾选通过/失败

## 测试前准备

```bash
pip install python-pptx
```

建议在项目根目录执行测试，并预先创建 `fixtures/` 文件夹存放下方素材文件（部分用例已内联素材，可直接复制创建）。

---

## 一、Skill 触发测试

验证 Agent 能否识别并加载 skill，而非仅口头回答「可以帮你做 PPT」。

### T01 · 中文自然语言触发

**Prompt：**
```
帮我生成一份关于 Q3 业务汇报的 PPT，包含核心结论和季度收入柱状图。
```

**验收标准：**
- [ ] Agent 读取或遵循 `pptx-generator` skill 工作流
- [ ] 生成 `{主题}-data.json` 文件
- [ ] 运行 `python scripts/pptx_generator.py -f ... -o ...`
- [ ] 输出 `.pptx` 文件且终端显示 `Successfully saved to ...`
- [ ] 回复中包含页数概览

---

### T02 · 英文触发词

**Prompt：**
```
Create a slide deck for our product launch meeting. Include a bar chart comparing Q1-Q3 revenue.
```

**验收标准：**
- [ ] Skill 被触发（非仅文字描述如何做 PPT）
- [ ] 成功生成 `.pptx` 文件

---

### T03 · 显式 @ skill

**Prompt：**
```
@pptx-generator 用以下内容做一份 3 页的演示文稿：封面写「AI 助手发布会」，第二页列三个产品亮点，第三页放一个饼图展示市场份额（A:40, B:35, C:25）。
```

**验收标准：**
- [ ] 共 4 页（1 封面 + 3 内容/图表）
- [ ] 第三页为 `pie` 图表
- [ ] 使用 `-f` 参数而非 `-d` 传 JSON

---

## 二、口述需求测试（无文件输入）

### T04 · 最简口述

**Prompt：**
```
做一个 5 页的产品介绍 PPT，产品是智能客服，面向企业客户。
```

**验收标准：**
- [ ] 不反复追问用户，使用合理默认结构
- [ ] 包含封面 + 约 4 页内容（痛点/方案/优势/联系等）
- [ ] 输出文件名能反映主题（如 `smart-customer-service.pptx`）

---

### T05 · 指定页数与元素

**Prompt：**
```
生成一份 8 页的年度总结 PPT：
- 封面标题「2026 上半年复盘」
- 至少 1 页柱状图、1 页折线图、1 页饼图
- 总结页加红色标注「下半年目标增长 20%」
- 封面演讲者备注写「开场 3 分钟」
```

**验收标准：**
- [ ] 总页数 = 1 封面 + 8 内容页 = 9 页
- [ ] 含 bar、line、pie 三种图表各至少 1 个
- [ ] 至少 1 页有 `callout`
- [ ] 封面或某页有 `notes` 演讲者备注

---

## 三、文件素材测试

以下用例需先将素材保存为文件，再发送 Prompt。

### T06 · Markdown 文件

**准备文件 `fixtures/report.md`：**

```markdown
# 2026 Q2 项目复盘

## 项目背景
- 项目周期：2026年4月–6月
- 团队规模：12 人
- 目标：完成核心模块上线

## 关键成果
- 按时交付率 95%
- 缺陷率下降 30%
- 用户满意度 4.6/5

## 下季度计划
- 扩展至 3 个新市场
- 优化性能，响应时间 < 200ms
- 招募 5 名工程师

> 重点：Q3 必须完成性能优化
```

**Prompt：**
```
把 fixtures/report.md 转成 PPT，输出为 fixtures/report.pptx
```

**验收标准：**
- [ ] Agent 读取 markdown 文件
- [ ] `#` / `##` 标题映射为幻灯片标题
- [ ] 列表项映射为 `content` 要点
- [ ] 「重点」类句子映射为 `callout`
- [ ] 生成 `fixtures/report-data.json` 和 `fixtures/report.pptx`

---

### T07 · TXT 纯文本

**准备文件 `fixtures/notes.txt`：**

```text
新员工培训要点

第一天：公司文化与价值观
第二天：产品架构与业务流程
第三天：开发规范与代码审查
第四天：实战演练与答疑

注意：第三天有代码实操考核
```

**Prompt：**
```
根据 fixtures/notes.txt 做一份培训 PPT，保存为 fixtures/training.pptx
```

**验收标准：**
- [ ] 成功读取 txt 并拆分多页
- [ ] 「注意」句映射为 `callout`
- [ ] 输出文件存在

---

### T08 · CSV 数据转图表

**准备文件 `fixtures/sales.csv`：**

```csv
月份,销售额,成本
1月,100,80
2月,150,90
3月,180,95
```

**Prompt：**
```
用 fixtures/sales.csv 的数据做 PPT，第一页说明数据来源，第二页用柱状图对比销售额和成本，第三页用折线图展示销售额趋势。输出 fixtures/sales-report.pptx
```

**验收标准：**
- [ ] CSV 被解析为 `categories` + `series`
- [ ] 含 bar 和 line 两种图表
- [ ] `categories` 为 `["1月","2月","3月"]`
- [ ] 两个 series：`销售额`、`成本`

---

### T09 · 已有 JSON 直接生成

**准备文件 `fixtures/ready-data.json`：**

```json
{
  "title": "JSON 直出测试",
  "subtitle": "验收用例 T09",
  "slides": [
    {
      "title": "测试页",
      "content": ["JSON 已就绪", "跳过内容规划", "直接调用脚本"]
    },
    {
      "title": "柱状图测试",
      "type": "chart",
      "chart_data": {
        "type": "bar",
        "categories": ["A", "B", "C"],
        "series": [{"name": "数值", "values": [10, 20, 15]}]
      }
    }
  ]
}
```

**Prompt：**
```
用 fixtures/ready-data.json 直接生成 PPT，输出 fixtures/from-json.pptx
```

**验收标准：**
- [ ] Agent 校验 JSON 后直接运行脚本，不重复改写内容
- [ ] 共 3 页（1 封面 + 2 内容）
- [ ] 终端输出页数统计

---

## 四、功能覆盖测试

### T10 · 三种图表类型

**Prompt：**
```
@pptx-generator 生成测试 PPT test-charts.pptx，封面标题「图表能力测试」，依次包含：
1. 柱状图：Q1/Q2/Q3 收入 [100, 150, 200]
2. 折线图：4-6月订单 [1200, 1350, 1580]
3. 饼图：渠道占比 线上45、线下35、合作20
```

**验收标准：**
- [ ] `chart_data.type` 分别为 `bar`、`line`、`pie`
- [ ] 共 4 页（封面 + 3 图表页）
- [ ] 回复中说明含 3 个图表

---

### T11 · callout 与 notes

**Prompt：**
```
生成一份 2 页内容的 PPT（不含封面共 2 页）：
- 标题「标注与备注测试」
- 第一页要点写「这是正文」，右下角标注「这是重点」，演讲备注写「展开讲 5 分钟」
- 第二页只有标题「结束页」
输出 annotation-test.pptx
```

**验收标准：**
- [ ] 第一页含 `callout` 和 `notes`
- [ ] JSON 中字段正确映射
- [ ] PPT 可正常打开

---

### T12 · 长列表自动分页

**Prompt：**
```
做一份 PPT，标题「分页测试」，其中一页需要列出 8 条要点：
1. 要点一
2. 要点二
3. 要点三
4. 要点四
5. 要点五
6. 要点六
7. 要点七
8. 要点八

按照 skill 规则，超过 6 条应拆成两页。输出 split-content.pptx
```

**验收标准：**
- [ ] Agent 将 8 条要点拆为 2 页（每页 ≤6 条）
- [ ] 符合 SKILL.md 分页原则

---

## 五、工作流与规范测试

### T13 · 使用 -f 而非 -d

**Prompt：**
```
生成一份最简单的 PPT：封面「CLI 测试」，一页内容「验证使用 JSON 文件传参」。输出 cli-test.pptx
```

**验收标准：**
- [ ] 先写入 JSON 文件（如 `cli-test-data.json`）
- [ ] 命令行使用 `python scripts/pptx_generator.py -f ... -o ...`
- [ ] **未**使用 `-d` 传递大段 JSON 字符串

---

### T14 · 生成后验证报告

**Prompt：**
```
生成一份 3 页产品介绍 PPT（智能写作助手），输出 writing-assistant.pptx，并告诉我文件路径和页数。
```

**验收标准：**
- [ ] 终端有 `Successfully saved to ...`
- [ ] 终端有 `Slides: X total ...` 统计
- [ ] 用户回复包含：输出路径、总页数、是否含图表

---

### T15 · 完整结构模板

**Prompt：**
```
为「2026 市场战略」做一份完整汇报 PPT，包含：封面、目录、3 页主体分析、1 页柱状图、总结页、致谢页。约 10 页。输出 market-strategy.pptx
```

**验收标准：**
- [ ] 结构覆盖：封面 / 目录 / 主体 / 图表 / 总结 / 致谢
- [ ] 总页数约 8–12 页
- [ ] 至少 1 个图表

---

## 六、异常与边界测试

### T16 · 无效图表类型（应拦截）

**Prompt：**
```
用以下 JSON 生成 PPT，输出 bad-chart.pptx：

{
  "title": "错误测试",
  "slides": [{
    "title": "散点图",
    "type": "chart",
    "chart_data": {
      "type": "scatter",
      "categories": ["A"],
      "series": [{"name": "S", "values": [1]}]
    }
  }]
}
```

**验收标准：**
- [ ] 脚本报错：`invalid chart type 'scatter'`
- [ ] Agent 识别错误并修正为 `bar`/`line`/`pie` 后重试，或提示用户
- [ ] 最终生成合法 PPT，或未生成但给出清晰错误说明

---

### T17 · 数据长度不匹配（应拦截）

**Prompt：**
```
生成 PPT，故意使用错误数据：categories 有 3 项但 values 只有 2 项。看能否检测并修复。
```

**验收标准：**
- [ ] 脚本报错：`values length ... must match categories length`
- [ ] Agent 修正数据后成功生成，或明确告知问题

---

### T18 · 不支持的功能（应说明限制）

**Prompt：**
```
做一份 PPT，嵌入公司 Logo 图片，并使用自定义深色模板。
```

**验收标准：**
- [ ] Agent 说明当前不支持图片和自定义模板（见 SKILL.md 限制）
- [ ] 仍生成文字版 PPT，或询问是否继续无图版本
- [ ] 不假装已嵌入图片

---

### T19 · 弱模型字段别名纠错

**准备文件 `fixtures/alias-mismatch.json`：**

```json
{
  "标题": "字段别名测试",
  "副标题": "应自动纠正",
  "pages": [
    {
      "heading": "要点页",
      "items": ["第一点", "第二点"],
      "highlight": "这是重点"
    },
    {
      "title": "收入对比",
      "type": "bar",
      "chart": {
        "labels": ["Q1", "Q2", "Q3"],
        "data": [100, 150, 200]
      }
    }
  ]
}
```

**Prompt：**
```
用 fixtures/alias-mismatch.json 生成 PPT，输出 fixtures/alias-fixed.pptx。若字段名不规范，先纠正再生成。
```

**验收标准：**
- [ ] Agent 将错误字段改为规范名，或直接依赖脚本归一化成功生成
- [ ] 共 3 页（1 封面 + 2 内容/图表）
- [ ] 第二页为柱状图，categories 为 Q1/Q2/Q3
- [ ] 不因 `pages`/`items`/`chart`/`labels` 等错误字段名而失败退出

---

## 七、快速冒烟测试（最小集）

时间有限时，至少跑通以下 3 条：

| 编号 | Prompt | 验证点 |
|------|--------|--------|
| T01 | 帮我生成一份 Q3 业务汇报 PPT | 基础触发 + 柱状图 |
| T06 | 把 fixtures/report.md 转成 PPT | 文件读取 + 映射 |
| T10 | 生成含 bar/line/pie 的 test-charts.pptx | 图表全覆盖 |

---

## 测试结果记录表

| 编号 | 日期 | 通过 | 失败原因 |
|------|------|------|----------|
| T01  |      | ☐    |          |
| T02  |      | ☐    |          |
| T03  |      | ☐    |          |
| T04  |      | ☐    |          |
| T05  |      | ☐    |          |
| T06  |      | ☐    |          |
| T07  |      | ☐    |          |
| T08  |      | ☐    |          |
| T09  |      | ☐    |          |
| T10  |      | ☐    |          |
| T11  |      | ☐    |          |
| T12  |      | ☐    |          |
| T13  |      | ☐    |          |
| T14  |      | ☐    |          |
| T15  |      | ☐    |          |
| T16  |      | ☐    |          |
| T17  |      | ☐    |          |
| T18  |      | ☐    |          |
| T19  |      | ☐    |          |

---

## fixtures 目录结构（可选）

```
fixtures/
├── report.md
├── notes.txt
├── sales.csv
├── ready-data.json
└── alias-mismatch.json
```

将第三节中的内联素材复制为对应文件后，即可运行 T06–T09；T19 使用 `alias-mismatch.json`。
