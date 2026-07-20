---
name: pptx-generator
description: 从文档、文本、数据等素材生成带主题样式的完整 PPTX 演示文稿。支持内容页、柱状/折线/饼图、插图、标注与演讲者备注；信息不足时先追问再生成 JSON。Use when the user asks to create, generate, or convert content into a PowerPoint/PPTX presentation, slide deck, or 演示文稿/幻灯片.
version: 0.1.0
author: "kylin"
tags:
  - PPT制作
  - 汇报材料PPT
  - 项目总结PPT
  - 生成PPT图表
  - 论文答辩幻灯片
---

# PPTX 生成器

脚本位于本 skill 的 scripts/ 目录下。

工作方式（固定三步）：

```
模型直接输出 JSON 文本
    → pptx_data.py 规范化 → 规范 JSON
    → pptx_generator.py → PPTX
```

1. **模型直接写出 JSON 文本**（保存为草稿文件，如 `{主题}-raw.json`）
2. **`scripts/pptx_data.py`**：容错解析 + 字段归一 + 校验 → 规范 JSON（`{主题}-data.json`）
3. **`scripts/pptx_generator.py`**：读取规范 JSON → 生成 `.pptx`

> **注意**：
> - 模型**直接输出 JSON 文本**即可，不必先写 Python / `json.dump`。
> - 必须先跑 `pptx_data.py`，再跑 `pptx_generator.py`，不要跳过规范化。
> - 字段尽量用白名单；写错时由 `pptx_data.py` 纠正常见别名与脏语法。失败则改 JSON 文本后重跑。

## 何时使用

- 用户提供 Word/Markdown/TXT/CSV 等文件，要求做成 PPT
- 用户口述主题与要点，需要生成演示文稿
- 用户要求把报告、方案、汇报材料转为幻灯片

## 工作流

```
任务进度：
- [ ] 1. 收集素材与需求
- [ ] 2. 信息完备性检查（缺关键信息则先追问，再继续）
- [ ] 3. 规划幻灯片结构
- [ ] 4. 直接输出 JSON 文本并保存为草稿文件
- [ ] 5. 运行 pptx_data.py → 规范 JSON
- [ ] 6. 运行 pptx_generator.py → PPTX
- [ ] 7. 失败则修正 JSON 文本并重跑 5→6
- [ ] 8. 验证输出
```

### 1. 收集素材与需求

| 素材类型 | 处理方式 |
|---------|---------|
| `.md` / `.txt` | `#` 标题 → 页标题，列表 → 要点 |
| `.docx` | 按标题层级拆页 |
| `.csv` / `.xlsx` | 分类列 + 数值列 → 图表页 |
| 对话描述 | 提炼标题、章节、数据 |
| 已有 JSON | 直接作为草稿交给 `pptx_data.py` |

### 2. 信息完备性检查（缺信息先追问）

在写出 `-raw.json` **之前**，先判断素材是否足够支撑一版可用 PPT。

#### 必须先追问的情况（阻断生成）

出现以下任一情况时，**停止生成 JSON**，先向用户一次性提出缺失项：

| 缺失项 | 说明 |
|--------|------|
| 主题不明 | 用户只说「做个 PPT」或主题过于空泛，无法确定标题与章节 |
| 核心内容缺失 | 没有任何要点、文件、数据，且无法合理推断主体内容 |
| 图表数据缺失 | 用户明确要求图表，但未给出可用数值/分类，又不能从素材提取 |
| 图片路径缺失 | 用户明确要求插图，但未提供本地路径或 URL，且无可用素材 |
| 关键约束冲突 | 如指定页数与内容量严重不符，或输出路径/格式要求互相矛盾 |

#### 可不追问、使用默认的情况（继续生成）

| 可选信息 | 默认策略 |
|----------|----------|
| 页数未指定 | 5–15 页，按内容自然分页 |
| 模板未指定 | 省略 `template`，由脚本自动选择 |
| 输出文件名未指定 | 用主题命名，如 `Q3-report.pptx` |
| 副标题/演讲备注未指定 | 可省略或按内容轻量补全 |
| 用户说「主题随意 / 你来定」 | 自行选定主题后直接生成，无需再问 |

#### 追问规则

1. **一次问清**：把所有关键缺失项合并成一次提问，不要连环追问。
2. **问题具体可答**：给出选项或示例，降低用户补全成本。
3. **标明可跳过项**：非关键项标注「可不填，将使用默认」。
4. **收到补充后再继续**：用户回复后，从步骤 3 起继续；仍缺关键信息则再问一轮（最多再问 1 次），之后用已有信息 + 合理默认推进。
5. **禁止空转生成**：关键信息不足时，不得先写 dummy JSON 再让用户改。

#### 追问话术示例

```
开始生成前，还缺以下信息，请补充后我再写 JSON：

1. PPT 主题/标题是什么？（必填）
2. 主要讲给谁看？用途是汇报 / 培训 / 方案介绍？（可不填）
3. 你要求放柱状图，请提供 categories 与数值；或告诉我可用的数据文件路径。（必填，因你要求了图表）
4. 期望大约几页？偏好模板 business / data / minimal？（可不填，将自动处理）
```

### 3. 规划幻灯片结构

1. 封面：`title` + `subtitle`
2. 目录/背景（可选）
3. 主体：每页一观点，3–5 条要点
4. 数据页：对比 → bar，趋势 → line，占比 → pie
5. 总结 / Q&A（可选）

分页：一页一主题；超过 6 条要点拆两页；重点用 `callout`；讲解放 `notes`；插图用 `"type": "image"`。

图片页示例：

```json
{
  "title": "产品界面",
  "type": "image",
  "image": {
    "path": "assets/ui.png",
    "caption": "主界面截图",
    "layout": "full"
  }
}
```

图文混排（右图左文用 `layout: "right"`，左图右文用 `"left"`）：

```json
{
  "title": "功能亮点",
  "type": "image",
  "content": ["支持语音输入", "多端同步"],
  "image": {"path": "assets/feature.png", "layout": "right"}
}
```

多图网格：

```json
{
  "title": "案例剪影",
  "type": "image",
  "image": {
    "paths": ["a.png", "b.png", "c.png"],
    "layout": "grid"
  }
}
```

路径可为相对路径（相对 JSON 文件目录或当前工作目录）、绝对路径，或 `http(s)://` 图片 URL。

### 4. 模型直接输出 JSON 文本

将规划结果**直接写成 JSON 文本**，保存为草稿文件（推荐 `{主题}-raw.json`）。

- 可以带 markdown 代码围栏（` ```json `），`pptx_data.py` 会剥掉
- 允许少量脏语法（尾逗号、单引号、注释等），由 `pptx_data.py` 尽量修复
- **尽量**使用下方白名单字段；不确定的可选字段可省略

**直接输出示例**（写入 `Q3-report-raw.json`）：

```json
{
  "title": "Q3 业务汇报",
  "subtitle": "产品部 · 2026年7月",
  "slides": [
    {
      "title": "核心结论",
      "content": ["收入同比增长 18%", "新客户占比提升至 32%", "下季度重点：渠道拓展"]
    },
    {
      "title": "季度收入对比",
      "type": "chart",
      "chart_data": {
        "type": "bar",
        "categories": ["Q1", "Q2", "Q3"],
        "series": [{"name": "收入（万元）", "values": [120, 145, 168]}]
      },
      "callout": "Q3 创历史新高"
    }
  ]
}
```

也可把 JSON 字符串传给 `pptx_data.py -d '...'`（大段内容仍推荐先写入 `-raw.json` 文件）。

#### 字段白名单

**顶层：** `title`（必填）、`subtitle`、`notes`、`template`、`slides`（必填）

**内容页：** `title`、`type`（可省略）、`content`、`callout`、`notes`

**图表页：** `title`、`type`（必须 `"chart"`）、`chart_data`、`callout`、`notes`

**图片页：** `title`、`type`（必须 `"image"`）、`image`、`content`（可选，配合左/右文案）、`callout`、`notes`

**`chart_data`：** `type`（`bar`/`line`/`pie`）、`categories`、`series`（每项 `name` + `values`）

**`image`：**

| 字段 | 说明 |
|------|------|
| `path` 或 `paths` | 本地路径（相对 JSON 文件或 cwd）或 `http(s)` URL；多图用 `paths` 数组 |
| `caption` | 可选图片说明 |
| `layout` | `full` 满幅 / `left` 图左文右 / `right` 图右文左 / `grid` 多图宫格 |

图片页示例：

```json
{
  "title": "产品界面",
  "type": "image",
  "image": {
    "path": "assets/ui.png",
    "caption": "主界面截图",
    "layout": "full"
  }
}
```

图文混排：

```json
{
  "title": "方案示意",
  "type": "image",
  "image": { "path": "assets/diagram.png", "layout": "right" },
  "content": ["要点一", "要点二", "要点三"]
}
```

#### 常见错误 → 正确（pptx_data 也会尽量纠正）

| ❌ | ✅ |
|----|----|
| `pages` | `slides` |
| `items` / `points` | `content` |
| `chart` / `chartData` | `chart_data` |
| `labels` | `categories` |
| 页上 `"type": "bar"` | `"type": "chart"` + `chart_data.type: "bar"` |
| `picture` / `img` / `图片` | `image`（或 `"type": "image"`） |
| `highlight` | `callout` |
| `theme` | `template` |

#### 模板 `template`（可选）

`business` / `creative` / `academic` / `data` / `minimal`；省略则自动选择。详见 [reference.md](reference.md)。

### 5. 运行 `pptx_data.py`（JSON 文本 → 规范 JSON）

```bash
python scripts/pptx_data.py -i "{主题}-raw.json" -o "{主题}-data.json"
```

或（短 JSON）：

```bash
python scripts/pptx_data.py -d "{\"title\":\"...\",\"slides\":[...]}" -o "{主题}-data.json"
```

成功：`Successfully wrote normalized JSON to ...`  

产出的 `{主题}-data.json` 才是下一步输入。本步失败则改 JSON 文本后重跑，**不要**跳到 generator。

### 6. 运行 `pptx_generator.py`（规范 JSON → PPTX）

```bash
pip install python-pptx
python scripts/pptx_generator.py -f "{主题}-data.json" -o "{输出文件名}.pptx"
```

`-f` 必须指向第 5 步的规范 JSON。不要用未规范化的 raw 文件直接生成（除非已确认跑过 data）。

### 7. 失败即重试

1. 判断是 `pptx_data` 还是 `pptx_generator` 报错
2. 修改 JSON 文本（`*-raw.json`）
3. 重跑 `pptx_data.py` → `pptx_generator.py`

| 报错 | 处理 |
|------|------|
| Invalid JSON | 修正 JSON 文本语法后重跑 data |
| Missing title / slides | 补字段 |
| values length | 对齐 `categories` 与 `values` |
| invalid chart type | `chart_data.type` 改为 `bar`/`line`/`pie` |
| Image not found | 检查 `image.path` 是否存在（相对路径相对 JSON 目录） |

### 8. 验证输出

- 已有规范 `*-data.json`
- 终端 `Successfully saved to ...`、`Template: ...`
- `.pptx` 存在且大小 > 0
- 向用户报告：raw/JSON/PPTX 路径、模板、页数、是否含图表

## 素材 → 幻灯片 映射

| 源内容 | 映射 |
|--------|------|
| 一/二级标题 | `title` |
| 列表 | `content` |
| 分类+数值表 | `type: "chart"` + `chart_data` |
| 本地/URL 图片 | `type: "image"` + `image.path(s)` |
| 「注意」「重点」 | `callout` |
| 演讲说明 | `notes` |

## 对话示例

**用户**：把 `report.md` 做成 PPT。

**Agent**：
1. 读素材；信息足够则跳过追问
2. 规划结构并**直接输出** JSON 文本 → `report-raw.json`
3. `python scripts/pptx_data.py -i report-raw.json -o report-data.json`
4. `python scripts/pptx_generator.py -f report-data.json -o report.pptx`
5. 失败则改 raw JSON，重跑 3→4
6. 回复路径与页数

**用户**：做一份 5 页智能客服产品介绍 PPT。

**Agent**：主题与用途已够用 → 组织结构 → 写 JSON → `pptx_data.py` → `pptx_generator.py` → `smart-customer-service.pptx`

**用户**：帮我做个 PPT，要有图表。

**Agent**：
1. 判定关键信息不足（主题不明 + 图表无数据）
2. **先追问**主题、受众、图表数据或数据文件路径（一次问清）
3. 用户补充后，再写 JSON 并跑脚本生成 PPTX

## 限制

- 不支持视频；图片支持 png/jpg/gif/bmp/webp 及 http(s) URL
- 不支持外部 `.pptx` 模板（仅 5 套内置主题）
- 图表仅 `bar` / `line` / `pie`

## 附加资源

- Schema 与别名：[reference.md](reference.md)
- `scripts/pptx_data.py` — JSON 规范化
- `scripts/pptx_images.py` — 插图路径解析与排版
- `scripts/pptx_generator.py` — PPT 渲染
- `scripts/themes.py` — 主题
