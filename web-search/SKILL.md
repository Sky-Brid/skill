---
name: web-search
description: 使用 DuckDuckGo 搜索网页、新闻、图片和视频，并以文本、Markdown 或 JSON 格式返回结果。适用于网络检索、事实核查、查找最新资讯、收集链接与研究资料等场景。
version: 0.1.0
author: "kylin"
tags:
  - 搜索
  - search
  - web-search
  - 检索
  - 聚合搜索
  - 中文搜索
  - 迭代检索
---


# 网页搜索

## 概述

通过 `/skills/web-search/scripts/search.py` 调用 DuckDuckGo 搜索网页、新闻、图片和视频。支持按时间、地区、安全级别及媒体属性筛选，并可输出文本、Markdown 或 JSON。

## 适用场景

当用户需要以下内容时使用本技能：

- 搜索网络信息或资料
- 查找近期新闻与事件进展
- 按主题搜索图片或视频
- 使用多个来源核实事实
- 收集某个主题的链接
- 获取需要实时网络数据的研究素材

## 前置依赖

安装依赖：

```bash
pip install duckduckgo-search ddgs --break-system-packages
```

该库无需 API Key 或身份验证。

## 基本命令

```bash
python scripts/search.py "<查询词>" [选项]
```

默认执行网页搜索，返回前 10 条结果。

```bash
python scripts/search.py "Python asyncio 教程"
```

## 搜索类型

### 网页

```bash
python scripts/search.py "机器学习框架"
```

结果通常包含标题、URL 和摘要。

### 新闻

```bash
python scripts/search.py "人工智能" --type news
```

新闻结果通常包含标题、媒体、发布时间、URL 和摘要。

### 图片

```bash
python scripts/search.py "山间日落" --type images
```

图片结果通常包含标题、原图 URL、缩略图 URL、来源网站和尺寸。

### 视频

```bash
python scripts/search.py "Python 教程" --type videos
```

视频结果通常包含标题、发布者、时长、发布时间、URL 和摘要。

## 通用筛选参数

### 限制结果数量

```bash
python scripts/search.py "<查询词>" --max-results <数量>
python scripts/search.py "机器学习框架" --max-results 20
```

快速查询可减少数量；综合研究可适当增加数量。

### 时间范围

```bash
python scripts/search.py "<查询词>" --time-range <d|w|m|y>
```

- `d`：最近一天
- `w`：最近一周
- `m`：最近一月
- `y`：最近一年

示例：

```bash
python scripts/search.py "人工智能新闻" --type news --time-range w
```

涉及“最新”“近期”“当前”等时效性要求时，应设置时间范围。

### 地区

```bash
python scripts/search.py "<查询词>" --region <地区代码>
```

常用地区代码：

- `wt-wt`：全球（默认）
- `us-en`：美国（英语）
- `uk-en`：英国（英语）
- `ca-en`：加拿大（英语）
- `au-en`：澳大利亚（英语）
- `de-de`：德国（德语）
- `fr-fr`：法国（法语）

示例：

```bash
python scripts/search.py "本地新闻" --region us-en --type news
```

### 安全搜索

```bash
python scripts/search.py "<查询词>" --safe-search <on|moderate|off>
```

- `on`：严格过滤
- `moderate`：适度过滤（默认）
- `off`：关闭过滤

## 图片筛选

### 尺寸

```bash
python scripts/search.py "风景照片" --type images --image-size Large
```

可选值：`Small`、`Medium`、`Large`、`Wallpaper`。

### 颜色

```bash
python scripts/search.py "抽象艺术" --type images --image-color Blue
```

可选值：`color`、`Monochrome`、`Red`、`Orange`、`Yellow`、`Green`、`Blue`、`Purple`、`Pink`、`Brown`、`Black`、`Gray`、`Teal`、`White`。

### 类型

```bash
python scripts/search.py "图标" --type images --image-type transparent
```

可选值：`photo`、`clipart`、`gif`、`transparent`、`line`。

### 布局

```bash
python scripts/search.py "壁纸" --type images --image-layout Wide
```

可选值：`Square`、`Tall`、`Wide`。

## 视频筛选

### 时长

```bash
python scripts/search.py "烹饪教程" --type videos --video-duration short
```

可选值：`short`、`medium`、`long`。

### 清晰度

```bash
python scripts/search.py "纪录片" --type videos --video-resolution high
```

可选值：`high`、`standard`。

## 输出格式

### 文本

默认输出便于阅读的编号列表：

```bash
python scripts/search.py "量子计算"
```

### Markdown

适合写入报告或文档：

```bash
python scripts/search.py "量子计算" --format markdown
```

### JSON

适合程序化处理：

```bash
python scripts/search.py "量子计算" --format json
```

## 保存结果

```bash
python scripts/search.py "<查询词>" --output <文件路径>
```

示例：

```bash
python scripts/search.py "人工智能" --output ai_results.txt
python scripts/search.py "AI 新闻" --type news --format markdown --output ai_news.md
python scripts/search.py "AI 研究" --format json --output ai_data.json
```

文件内容由 `--format` 决定，而不是由文件扩展名决定。

## 执行流程

收到搜索请求后：

1. 判断用户需要网页、新闻、图片还是视频。
2. 判断是否有时间、地区、数量或媒体属性要求。
3. 选择参数：
   - 内容类型：`--type`
   - 时间范围：`--time-range`
   - 结果数量：`--max-results`
   - 地区：`--region`
   - 图片或视频专用筛选参数
4. 选择输出格式：
   - 快速阅读用文本
   - 文档整理用 Markdown
   - 后续自动处理用 JSON
5. 执行脚本。
6. 按用户目标整理结果，必要时：
   - 提取关键事实与 URL
   - 合并多次搜索结果
   - 对重要事实进行多来源核验
   - 将需要保留的结果写入文件

若用户只要求搜索结果，不要只返回命令；应实际执行搜索并给出整理后的结果。

## 常见用法

### 综合研究

```bash
python scripts/search.py "机器学习基础" --max-results 15 --output ml_web.txt
python scripts/search.py "机器学习" --type news --time-range m --output ml_news.txt
python scripts/search.py "机器学习教程" --type videos --max-results 10 --output ml_videos.txt
```

### 跟踪热点

```bash
python scripts/search.py "气候峰会" --type news --time-range d --format markdown --output daily_climate_news.md
```

### 查找视觉素材

```bash
python scripts/search.py "数据可视化案例" --type images --image-type photo --image-size Large --max-results 25 --output viz_images.txt
```

### 事实核查

```bash
python scripts/search.py "待核实的具体说法" --time-range w --max-results 20
```

核查关键事实时，应优先比较官方来源和多个相互独立的可靠来源，不应仅凭搜索摘要下结论。

### 市场研究

```bash
python scripts/search.py "电动汽车市场" --max-results 20 --format markdown --output ev_market.md
python scripts/search.py "电动汽车新闻" --type news --time-range m --output ev_news.txt
```

## 参数速查

通用参数：

- `-t, --type`：搜索类型，支持 `web`、`news`、`images`、`videos`
- `-n, --max-results`：最大结果数，默认 10
- `--time-range`：时间范围，支持 `d`、`w`、`m`、`y`
- `-r, --region`：地区代码
- `--safe-search`：安全级别，支持 `on`、`moderate`、`off`
- `-f, --format`：输出格式，支持 `text`、`markdown`、`json`
- `-o, --output`：保存到文件

图片参数：

- `--image-size`：图片尺寸
- `--image-color`：图片颜色
- `--image-type`：图片类型
- `--image-layout`：图片布局

视频参数：

- `--video-duration`：视频时长
- `--video-resolution`：视频清晰度

查看完整帮助：

```bash
python scripts/search.py --help
```

## 最佳实践

1. 使用明确、具体的查询词。
2. 对时效性内容使用 `--time-range`。
3. 初次搜索通常取 10–20 条结果，不足时再扩大范围。
4. 新闻事件优先使用新闻搜索，一般资料使用网页搜索。
5. 自动化处理优先使用 JSON。
6. 重要结论应打开来源页面核实，不能把搜索摘要当作完整证据。
7. 避免短时间内连续大量请求，以免触发限流。

## 故障处理

- **缺少依赖**：运行 `pip install duckduckgo-search ddgs --break-system-packages`。
- **没有结果**：放宽查询词、移除时间筛选或更换同义词。
- **请求超时**：稍后重试；连续失败时改用其他可用搜索方式。
- **触发限流**：降低请求频率并间隔重试。
- **结果偏题**：增加限定词、地区、时间或内容类型。
- **图片/视频结果较少**：放宽专用筛选参数。

## 局限性

- 结果质量受 DuckDuckGo 索引和排序影响。
- 图片和视频结果可能少于网页搜索。
- 搜索结果摘要可能不完整或过时。
- 专业数据库、登录页面和动态网站可能无法检索。
- 某些垂直领域更适合使用专门的搜索引擎或官方数据库。

## 资源

### `scripts/search.py`

主搜索脚本，提供：

- 网页、新闻、图片和视频搜索
- 时间、地区、安全级别和媒体属性筛选
- 文本、Markdown 和 JSON 输出
- 结果保存
- 网络错误与空结果处理
- `--help` 命令行帮助
