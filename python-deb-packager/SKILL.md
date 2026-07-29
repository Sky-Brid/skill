---
name: python-deb-packager
description: 扫描 Python 项目依赖并构建 Debian .deb 安装包。Use when the user asks to analyze Python dependencies, generate requirements, or package a Python app into a .deb on Linux.
disable-model-invocation: true
---

# Python Dependency Scan + DEB Packaging

本 skill 用于 Linux 环境下的 Python 项目：
- 扫描项目依赖，输出 `requirements.generated.txt`
- 生成 Debian 包目录结构
- 构建 `.deb` 安装包

## 何时使用

- 用户要求“扫描 Python 依赖”
- 用户要求“打 deb 包 / Debian 安装包”
- 需要把 Python 脚本或项目做成可安装命令

## 快速工作流

按顺序执行：

```bash
# 1) 扫描依赖
bash scripts/scan_python_deps.sh /path/to/project

# 2) 构建 deb（示例）
bash scripts/build_deb.sh \
  --project-dir /path/to/project \
  --app-name myapp \
  --version 1.0.0 \
  --entrypoint main.py
```

## 参数约定

### `scan_python_deps.sh`

```bash
bash scripts/scan_python_deps.sh <project_dir> [output_file]
```

- `project_dir`：待扫描项目目录（必填）
- `output_file`：输出文件路径（可选，默认 `<project_dir>/requirements.generated.txt`）

扫描策略：
1. 若存在 `requirements.txt`，优先纳入
2. 若存在 `pyproject.toml`，提取 `project.dependencies`
3. 扫描 `.py` 文件中的 `import`/`from`，过滤标准库，补充第三方包

### `build_deb.sh`

```bash
bash scripts/build_deb.sh \
  --project-dir /path/to/project \
  --app-name myapp \
  --version 1.0.0 \
  --entrypoint main.py \
  [--maintainer "Your Name <you@example.com>"] \
  [--description "My Python app"] \
  [--arch amd64] \
  [--output-dir /path/to/output]
```

行为说明：
- 默认把项目安装到 `/opt/<app-name>`
- 自动生成启动脚本 `/usr/local/bin/<app-name>`
- 自动生成 `DEBIAN/control`
- 产物输出到 `<output-dir>/<app-name>_<version>_<arch>.deb`

## 依赖和前置

- Linux 环境
- `dpkg-deb` 可用
- `bash` 可用

可选但推荐：
- 在目标项目虚拟环境中先安装依赖并测试运行

## 验证步骤

构建后执行：

```bash
dpkg-deb --info /path/to/package.deb
dpkg-deb --contents /path/to/package.deb
```

安装测试：

```bash
sudo dpkg -i /path/to/package.deb
myapp --help
```

## 附加资源

- 依赖扫描脚本：`scripts/scan_python_deps.sh`
- 打包脚本：`scripts/build_deb.sh`
