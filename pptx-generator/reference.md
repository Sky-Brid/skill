# PPTX JSON Schema 参考

> 模型**直接输出 JSON 文本** → `pptx_data.py` 规范化 → `pptx_generator.py` 生成 PPT。  
> 编写时优先用「规范字段」；别名与脏语法由 `pptx_data.py` 兜底纠正。

## 推荐工作方式（三步）

1. 模型直接输出 JSON 文本，保存为 `report-raw.json`（可含代码围栏 / 少量不规范写法）
2. 规范化：

```bash
python scripts/pptx_data.py -i report-raw.json -o report-data.json
# 或短文本：python scripts/pptx_data.py -d '{...}' -o report-data.json
```

3. 生成 PPT：

```bash
python scripts/pptx_generator.py -f report-data.json -o report.pptx
```

## 顶层字段

| 规范字段 | 类型 | 必填 | 说明 |
|----------|------|------|------|
| `title` | string | 是 | 封面主标题 |
| `subtitle` | string | 否 | 封面副标题（日期、作者、部门） |
| `notes` | string | 否 | 封面页演讲者备注 |
| `template` | string | 否 | `business` / `creative` / `academic` / `data` / `minimal`；省略则自动选择 |
| `slides` | array | 是 | 内容页列表（不含封面，封面由顶层 `title`/`subtitle` 生成） |

## 模板 `template`

| 值 | 风格 | 自动匹配关键词示例 |
|----|------|------------------|
| `business` | 深蓝商务（渐变封面 + 色带标题栏 + 白色卡片） | 汇报、财报、季度、战略 |
| `creative` | 紫橙创意（渐变封面 + 装饰色块） | 产品、发布、营销、品牌 |
| `academic` | 墨绿教学（清新绿调 + 色带标题栏） | 培训、课程、教学、工作坊 |
| `data` | 深色数据（暗色背景 + 高对比图表） | 图表 ≥2，或含数据分析类关键词 |
| `minimal` | 灰白简约（极简线条 + 蓝色点缀） | 页数 ≤3 的非商务简短内容 |

## 幻灯片对象 `slides[]`

| 规范字段 | 类型 | 默认 | 说明 |
|----------|------|------|------|
| `title` | string | — | 页标题 |
| `type` | string | `"content"` | `"content"` / `"chart"` / `"image"` |
| `content` | array / string | `[]` | 正文要点；图片页可与图并排 |
| `chart_data` | object | — | `type` 为 `"chart"` 时必填 |
| `image` | object | — | `type` 为 `"image"` 时必填 |
| `callout` | string | — | 页面底部全宽高亮横幅 |
| `notes` | string | — | 该页演讲者备注 |

## 图表对象 `chart_data`

| 规范字段 | 类型 | 说明 |
|----------|------|------|
| `type` | string | `"bar"` 柱状 / `"line"` 折线 / `"pie"` 饼图 |
| `categories` | array | X 轴或饼图分类标签 |
| `series` | array | 数据系列，每项含 `name`（string）和 `values`（number[]） |

**约束**：每个 `series[].values` 长度必须等于 `categories` 长度。

**注意**：图类型写在 `chart_data.type`，不要写在 `slides[].type`（页类型固定为 `"chart"`）。

## 图片对象 `image`

| 规范字段 | 类型 | 说明 |
|----------|------|------|
| `path` | string | 单图路径（与 `paths` 二选一；规范化后写入 `paths`） |
| `paths` | string[] | 多图路径（最多展示 4 张） |
| `caption` | string | 可选说明文字 |
| `layout` | string | `full` 满幅 / `left` 左图右文 / `right` 右图左文 / `grid` 多图网格 |

路径解析顺序：绝对路径 → 相对规范 JSON 所在目录 → 当前工作目录；也支持 `http://` / `https://`（自动下载临时文件）。

短写示例：`"image": "assets/a.png"` 或 `"image": {"path": "assets/a.png", "layout": "full"}`。

实现模块：`scripts/pptx_images.py`。

## 字段别名对照（脚本可自动纠正）

弱模型若误用下列别名，`pptx_data.py` 会在归一阶段映射到规范字段。**编写 JSON 时仍应只使用规范字段。**

| 规范字段 | 可被纠正的别名（勿主动使用） |
|----------|------------------------------|
| `title` | `Title`, `main_title`, `name`, `标题`, `主标题` |
| `subtitle` | `sub_title`, `author`, `副标题`, `作者` |
| `slides` | `pages`, `Pages`, `slide_list`, `幻灯片`, `页面` |
| `template` | `theme`, `style`, `模板`, `主题` |
| `content` | `contents`, `items`, `points`, `bullets`, `body`, `要点`, `列表` |
| `chart_data` | `chartData`, `chart`, `图表`, `图表数据` |
| `image` | `images`, `picture`, `img`, `图片`, `图像` |
| `callout` | `highlight`, `banner`, `tip`, `重点`, `标注` |
| `notes` | `note`, `speaker_notes`, `备注` |
| `categories` | `labels`, `category`, `x`, `分类`, `标签` |
| `series` | `datasets`, `dataset`, `系列` |
| `series[].values` | `data`, `y`, `nums`, `数值` |
| `chart_data.type` | `column`→`bar`, `柱状图`→`bar`, `折线图`→`line`, `饼图`→`pie` |

## 脏 JSON 语法兜底

`pptx_data.py`（及 generator 读取时）在严格 `json.loads` 失败时会依次尝试：

1. 剥 ` ```json ` 围栏、去 `//` / `/* */` 注释、去尾逗号、智能引号、`True`/`False`/`None` → JSON 字面量  
2. 再解析；仍失败则用 `ast.literal_eval` 兼容单引号 Python 字典风格  
3. 修复成功后把规范 JSON **回写**到原文件，便于后续重试  

仍失败时请修正模型输出的 JSON 文本后重跑 `pptx_data.py`。

## 锁定骨架

```json
{
  "title": "演示标题",
  "subtitle": "副标题",
  "template": "business",
  "slides": [
    {
      "title": "内容页",
      "content": ["要点1", "要点2"]
    },
    {
      "title": "图表页",
      "type": "chart",
      "chart_data": {
        "type": "bar",
        "categories": ["A", "B"],
        "series": [{"name": "数值", "values": [10, 20]}]
      },
      "callout": "可选标注"
    }
  ]
}
```

## 完整示例

```json
{
  "title": "2026 年度市场分析",
  "subtitle": "战略部 · 张三",
  "template": "data",
  "notes": "开场先介绍分析范围与数据来源",
  "slides": [
    {
      "title": "分析背景",
      "content": [
        "覆盖华东、华南两大区域",
        "数据周期：2025 Q4 – 2026 Q2",
        "样本：128 家企业客户"
      ],
      "notes": "强调样本代表性"
    },
    {
      "title": "区域销售额",
      "type": "chart",
      "chart_data": {
        "type": "bar",
        "categories": ["华东", "华南", "华北"],
        "series": [
          {"name": "2025", "values": [320, 280, 190]},
          {"name": "2026", "values": [410, 350, 220]}
        ]
      },
      "callout": "华东增长最快"
    },
    {
      "title": "月度趋势",
      "type": "chart",
      "chart_data": {
        "type": "line",
        "categories": ["4月", "5月", "6月"],
        "series": [
          {"name": "订单量", "values": [1200, 1350, 1580]}
        ]
      }
    },
    {
      "title": "渠道占比",
      "type": "chart",
      "chart_data": {
        "type": "pie",
        "categories": ["线上", "线下", "合作伙伴"],
        "series": [
          {"name": "占比", "values": [45, 35, 20]}
        ]
      }
    },
    {
      "title": "下一步行动",
      "content": [
        "Q3 加大线上投放",
        "华南设立区域负责人",
        "9 月完成渠道复盘"
      ],
      "callout": "目标：整体增长 20%"
    }
  ]
}
```

## CLI 参数

### `pptx_data.py`（步骤 1：模型 JSON 文本 → 规范 JSON）

| 参数 | 说明 |
|------|------|
| `-i`, `--input` | 模型输出的原始 JSON 文件路径（与 `-d` 二选一） |
| `-d`, `--data` | 模型输出的原始 JSON 字符串（与 `-i` 二选一） |
| `-o`, `--output` | 规范 JSON 输出路径（必填） |

```bash
python scripts/pptx_data.py -i report-raw.json -o report-data.json
```

### `pptx_generator.py`（步骤 2：规范 JSON → PPTX）

| 参数 | 说明 |
|------|------|
| `-o`, `--output` | 输出 `.pptx` 路径（必填） |
| `-f`, `--file` | 规范 JSON 文件路径（推荐） |
| `-d`, `--data` | JSON 字符串（仅适合极简数据） |

```bash
python scripts/pptx_generator.py -f data.json -o output.pptx
```
