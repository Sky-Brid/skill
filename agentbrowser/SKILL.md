---
name: 浏览器自动化操作工具
description: 基于agentbrowser的浏览器自动化操作工具：支持网页导航、表单填写、截图录制、数据提取等全流程网页交互。适用于网页测试、信息抓取、表单自动化、演示录制等场景。提供快照定位、语义选择器、会话管理、网络拦截、设备模拟等高级功能，通过CLI命令驱动浏览器完成复杂操作。
version: 0.1.0
author: "kylin"
tags:
  - 浏览器自动化
  - 网页测试
  - 数据抓取
---

# 浏览器自动化操作工具

## 快速上手

```bash
agent-browser open <url>        # 打开指定页面
agent-browser snapshot -i       # 获取可交互元素及引用标识
agent-browser click @e1         # 通过引用点击元素
agent-browser fill @e2 "文本"   # 通过引用填充输入框
agent-browser close             # 关闭浏览器
```

## 核心工作流

1. **导航**：`agent-browser open <url>` 打开目标页面

2. **快照**：`agent-browser snapshot -i` 获取元素引用（如 `@e1`、`@e2`）

3. **交互**：使用快照返回的引用执行操作

4. **更新快照**：页面跳转或 DOM 重大变化后重新获取快照

## 命令手册

### 页面导航

```bash
agent-browser open <url>      # 跳转至URL（别名：goto、navigate）
                              # 支持协议：https://、http://、file://、about:、data://
                              # 未指定协议时自动补全 https://
agent-browser back            # 后退
agent-browser forward         # 前进
agent-browser reload          # 刷新页面
agent-browser close           # 关闭浏览器（别名：quit、exit）
agent-browser connect 9222    # 通过CDP端口连接浏览器
```

### 页面快照（元素分析）

```bash
agent-browser snapshot            # 完整无障碍树
agent-browser snapshot -i         # 仅可交互元素（推荐）
agent-browser snapshot -c         # 紧凑输出
agent-browser snapshot -d 3       # 限制深度为3层
agent-browser snapshot -s "#main" # 限定在CSS选择器范围内
```

### 元素交互（使用快照返回的 @引用）

```bash
agent-browser click @e1           # 单击
agent-browser dblclick @e1        # 双击
agent-browser focus @e1           # 聚焦元素
agent-browser fill @e2 "文本"     # 清空后输入
agent-browser type @e2 "文本"     # 不清空直接输入
agent-browser press Enter         # 按键（别名：key）
agent-browser press Control+a     # 组合键
agent-browser keydown Shift       # 按住按键
agent-browser keyup Shift         # 释放按键
agent-browser hover @e1           # 悬停
agent-browser check @e1           # 勾选复选框
agent-browser uncheck @e1         # 取消勾选
agent-browser select @e1 "值"     # 选择下拉选项
agent-browser select @e1 "a" "b"  # 多选
agent-browser scroll down 500     # 滚动页面（默认：向下300px）
agent-browser scrollintoview @e1  # 滚动元素到可视区（别名：scrollinto）
agent-browser drag @e1 @e2        # 拖拽操作
agent-browser upload @e1 file.pdf # 上传文件
```

### 获取信息

```bash
agent-browser get text @e1        # 获取元素文本
agent-browser get html @e1        # 获取innerHTML
agent-browser get value @e1       # 获取输入框值
agent-browser get attr @e1 href   # 获取属性
agent-browser get title           # 获取页面标题
agent-browser get url             # 获取当前URL
agent-browser get count ".item"   # 统计匹配元素数量
agent-browser get box @e1         # 获取元素边界框
agent-browser get styles @e1      # 获取计算样式（字体、颜色、背景等）
```

### 状态检查

```bash
agent-browser is visible @e1      # 检查是否可见
agent-browser is enabled @e1      # 检查是否可用
agent-browser is checked @e1      # 检查是否勾选
```

### 截图与 PDF

```bash
agent-browser screenshot          # 保存到临时目录
agent-browser screenshot path.png # 保存到指定路径
agent-browser screenshot --full   # 整页截图
agent-browser pdf output.pdf      # 导出为PDF
```

### 视频录制

```bash
agent-browser record start ./demo.webm    # 开始录制（基于当前URL和状态）
agent-browser click @e1                   # 执行操作
agent-browser record stop                 # 停止并保存视频
agent-browser record restart ./take2.webm # 停止当前并开始新录制
```

录制会创建全新上下文但保留当前会话的 cookies/storage。未指定 URL 时自动返回当前页面。制作流畅演示时建议先探索页面，再开始录制。

### 等待命令

```bash
agent-browser wait @e1                     # 等待元素出现
agent-browser wait 2000                    # 等待毫秒数
agent-browser wait --text "成功"           # 等待文本出现（或 -t）
agent-browser wait --url "**/dashboard"    # 等待URL匹配（或 -u）
agent-browser wait --load networkidle      # 等待网络空闲（或 -l）
agent-browser wait --fn "window.ready"     # 等待JS条件满足（或 -f）
```

### 鼠标控制

```bash
agent-browser mouse move 100 200      # 移动鼠标
agent-browser mouse down left         # 按下按键
agent-browser mouse up left           # 释放按键
agent-browser mouse wheel 100         # 滚轮滚动
```

### 语义定位器（引用方式的替代方案）

```bash
agent-browser find role button click --name "提交"
agent-browser find text "登录" click
agent-browser find text "登录" click --exact      # 精确匹配
agent-browser find label "邮箱" fill "user@test.com"
agent-browser find placeholder "搜索" type "关键词"
agent-browser find alt "Logo" click
agent-browser find title "关闭" click
agent-browser find testid "submit-btn" click
agent-browser find first ".item" click
agent-browser find last ".item" click
agent-browser find nth 2 "a" hover
```

### 浏览器设置

```bash
agent-browser set viewport 1920 1080          # 设置视口大小
agent-browser set device "iPhone 14"          # 模拟设备
agent-browser set geo 37.7749 -122.4194       # 设置地理位置（别名：geolocation）
agent-browser set offline on                  # 切换离线模式
agent-browser set headers '{"X-Key":"v"}'     # 附加HTTP头
agent-browser set credentials user pass       # HTTP基本认证（别名：auth）
agent-browser set media dark                  # 模拟配色方案
agent-browser set media light reduced-motion  # 浅色模式 + 减少动画
```

### Cookies 与存储

```bash
agent-browser cookies                     # 获取所有cookies
agent-browser cookies set name value      # 设置cookie
agent-browser cookies clear               # 清空cookies
agent-browser storage local               # 获取所有localStorage
agent-browser storage local key           # 获取指定键
agent-browser storage local set k v       # 设置值
agent-browser storage local clear         # 清空全部
```

### 网络控制

```bash
agent-browser network route <url>              # 拦截请求
agent-browser network route <url> --abort      # 阻断请求
agent-browser network route <url> --body '{}'  # Mock响应
agent-browser network unroute [url]            # 移除拦截
agent-browser network requests                 # 查看已追踪请求
agent-browser network requests --filter api    # 过滤请求
```

### 标签页与窗口

```bash
agent-browser tab                 # 列出标签页
agent-browser tab new [url]       # 新建标签页
agent-browser tab 2               # 切换到第2个标签页
agent-browser tab close           # 关闭当前标签页
agent-browser tab close 2         # 关闭指定标签页
agent-browser window new          # 新建窗口
```

### 框架（iframe）

```bash
agent-browser frame "#iframe"     # 切换到iframe
agent-browser frame main          # 返回主框架
```

### 对话框处理

```bash
agent-browser dialog accept [文本]  # 确认对话框
agent-browser dialog dismiss        # 取消对话框
```

### JavaScript 执行

```bash
agent-browser eval "document.title"   # 运行JavaScript
```

## 全局选项

```bash
agent-browser --session <名称> ...    # 隔离浏览器会话
agent-browser --json ...              # JSON格式输出（便于解析）
agent-browser --headed ...            # 显示浏览器窗口（非无头模式）
agent-browser --full ...              # 整页截图（-f）
agent-browser --cdp <端口> ...        # 通过Chrome DevTools Protocol连接
agent-browser -p <服务商> ...         # 云端浏览器提供商（--provider）
agent-browser --proxy <url> ...       # 使用代理服务器
agent-browser --headers <json> ...    # 作用于URL源站的HTTP头
agent-browser --executable-path <路径> # 自定义浏览器可执行文件
agent-browser --extension <路径> ...  # 加载浏览器扩展（可重复）
agent-browser --help                  # 显示帮助（-h）
agent-browser --version               # 显示版本（-V）
agent-browser <命令> --help           # 显示命令详细帮助
```

### 代理支持

```bash
agent-browser --proxy http://proxy.com:8080 open example.com
agent-browser --proxy http://user:pass@proxy.com:8080 open example.com
agent-browser --proxy socks5://proxy.com:1080 open example.com
```

## 环境变量

```bash
AGENT_BROWSER_SESSION="mysession"            # 默认会话名称
AGENT_BROWSER_EXECUTABLE_PATH="/path/chrome" # 自定义浏览器路径
AGENT_BROWSER_EXTENSIONS="/ext1,/ext2"       # 逗号分隔的扩展路径
AGENT_BROWSER_PROVIDER="your-cloud-browser-provider"  # 云端浏览器提供商（browseruse 或 browserbase）
AGENT_BROWSER_STREAM_PORT="9223"             # WebSocket流端口
AGENT_BROWSER_HOME="/path/to/agent-browser"  # 自定义安装位置（daemon.js用）
```

## 使用示例

### 示例一：表单提交

```bash
agent-browser open https://example.com/form
agent-browser snapshot -i
# 输出显示：textbox "邮箱" [ref=e1], textbox "密码" [ref=e2], button "提交" [ref=e3]
agent-browser fill @e1 "user@example.com"
agent-browser fill @e2 "password123"
agent-browser click @e3
agent-browser wait --load networkidle
agent-browser snapshot -i  # 检查结果
```

### 示例二：带状态保存的认证流程

```bash
# 首次登录
agent-browser open https://app.example.com/login
agent-browser snapshot -i
agent-browser fill @e1 "用户名"
agent-browser fill @e2 "密码"
agent-browser click @e3
agent-browser wait --url "**/dashboard"
agent-browser state save auth.json

# 后续会话：加载保存的状态
agent-browser state load auth.json
agent-browser open https://app.example.com/dashboard
```

### 示例三：并行会话（多浏览器同时运行）

```bash
agent-browser --session test1 open site-a.com
agent-browser --session test2 open site-b.com
agent-browser session list
```

### 示例四：JSON 格式输出（程序解析用）

添加 `--json` 获取机器可读输出：

```bash
agent-browser snapshot -i --json
agent-browser get text @e1 --json
```

## 调试工具

```bash
agent-browser --headed open example.com   # 显示浏览器窗口
agent-browser --cdp 9222 snapshot         # 通过CDP端口连接
agent-browser connect 9222                # 另一种连接方式
agent-browser console                     # 查看控制台消息
agent-browser console --clear             # 清空控制台
agent-browser errors                      # 查看页面错误
agent-browser errors --clear              # 清空错误
agent-browser highlight @e1               # 高亮元素
agent-browser trace start                 # 开始录制追踪
agent-browser trace stop trace.zip        # 停止并保存追踪文件
agent-browser record start ./debug.webm   # 从当前页面录制视频
agent-browser record stop                 # 保存录制
```

## 深入文档参考

详细模式与最佳实践参见：

|参考文档|说明|
|---|---|
|\[references/snapshot\-refs\.md\]\(references/snapshot\-refs\.md\)|引用生命周期、失效规则、故障排查|
|\[references/session\-management\.md\]\(references/session\-management\.md\)|并行会话、状态持久化、并发抓取|
|\[references/authentication\.md\]\(references/authentication\.md\)|登录流程、OAuth、2FA 处理、状态复用|
|\[references/video\-recording\.md\]\(references/video\-recording\.md\)|调试与文档录制工作流|
|\[references/proxy\-support\.md\]\(references/proxy\-support\.md\)|代理配置、地域测试、轮换代理|

## 即用型模板脚本

常见场景的可执行工作流脚本：

|模板|说明|
|---|---|
|\[templates/form\-automation\.sh\]\(templates/form\-automation\.sh\)|带验证的表单自动填写|
|\[templates/authenticated\-session\.sh\]\(templates/authenticated\-session\.sh\)|一次登录，状态复用|
|\[templates/capture\-workflow\.sh\]\(templates/capture\-workflow\.sh\)|带截图的内容提取|

使用方式：

```bash
./templates/form-automation.sh https://example.com/form
./templates/authenticated-session.sh https://app.example.com/login
./templates/capture-workflow.sh https://example.com ./output
```

## HTTPS 证书错误处理

遇到自签名或无效证书的站点时：

```bash
agent-browser open https://localhost:8443 --ignore-https-errors
```

