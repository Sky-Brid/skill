---
name: kylin-v11环境部署
description: 银河麒麟桌面操作系统 V11 通用初始化装机与环境配置 Skill。适用于任意安装材料目录，自动递归扫描全部说明文档、deb 安装包、字体、证书与补丁脚本，严格按用户模式（Normal Mode：KARE 安装、签章容器配置、桌面/系统/联网配置）与维护模式（Maintain Mode：所有宿主 dpkg 包、驱动、系统字体、WiFi 补丁与证书）动态分类，生成专属安装流程.md 与已完成.md 实现跨重启断点续传。
---

# 麒麟 V11 通用初始化安装 Skill

本 Skill 面向**任意银河麒麟桌面操作系统 V11 装机材料目录**。通过“**动态全量扫描 → 通读说明 → 模式分类与大纲确认 → 持久化流程/进度 → 调用内置脚本分阶段执行**”闭环，确保无论材料目录中新增了什么软件包、字体、证书，还是原有软件包升级换了版本/文件名，都能 100% 识别覆盖、按正确模式安装、绝不遗漏或假成功。

---

## 一、核心铁律（任何批次必须遵守）

1. **模式严格隔离（`mm-cli -s`）**：
   - 查看当前模式：`mm-cli -s`（`Normal Mode` = 用户模式，`Maintain Mode` = 维护模式）。
   - **用户模式（Normal Mode）**：系统与桌面设置（安全中心策略、缩放、昵称；修改用户密码需由用户自行操作）、**所有 KARE 兼容环境软件包**、**签章容器内配置**、AI 模型配置、软件激活/授权/注册、连接企业 WiFi 与业务验收、收尾清理。
   - **维护模式（Maintain Mode）**：**所有宿主机 `dpkg` 软件包**（含安全软件、办公软件、硬件/打印机/扫描仪驱动、WiFi 补丁）、**SSL 策略与 WiFi CA 证书**、**系统字体包**（`.ttf`/`.otf`/`.ttc`），以及用户模式下因只读无法卸载的宿主机旧包。
2. **重启与模式切换归用户亲自操作**：
   - 进入维护模式：`sudo mm-cli -o`（重启生效）。
   - 保存变更并回到用户模式：`sudo mm-cli -c -a`（重启生效；**切勿误用 `-c -n`**）。
   - **严禁由 Agent 自动执行模式切换或系统重启/关机**。每次到达切换点前，必须先更新 `已完成.md` 检查点，并明确输出命令请用户亲自执行并重启。
3. **权限与密码安全**：
   - 除模式切换和重启外，其余步骤可在用户告知 `sudo` 密码后执行（无 TTY 环境可使用 `printf '%s\n' "$PASS" | sudo -S ...`，切勿与占用标准输入管道的命令混用）。
   - **不支持修改用户密码**：本 Skill 目前不支持自动或代为修改用户开机登录密码，需由用户自行在系统设置或终端执行 `passwd` 修改。
   - **严禁将用户密码、API 密钥或激活码明文写入 `已完成.md`、`安装流程.md` 或任何日志**。
4. **强制优先调用 Skill 内置脚本，禁止手写替代命令**：

   | 场景 | 必须调用的脚本 | 关键约束 |
   |---|---|---|
   | 环境巡检与全量扫描 | `bash "<SKILL_DIR>/scripts/check_env.sh" "<材料目录>"` | 禁止跳过直接估算清单 |
   | 桌面缩放 | `bash "<SKILL_DIR>/scripts/setup_system_user.sh" scale [倍率] [--match-model "<机型关键词>"]` | **勿用 `sudo`**。倍率大于 0 且不超过 3，省略时默认为 `2.0`。150% 传 `1.5`，200% 传 `2.0`。|
   | 修改当前账户显示昵称 | `bash "<SKILL_DIR>/scripts/setup_system_user.sh" nickname "<显示姓名>"` | **勿用 `sudo`**。姓名必填，用引号包成一个参数，不能含 `:`、`/` 或 `\`。登录名和主机名保持不变 |
   | KARE 软件包安装 | `sudo bash "<SKILL_DIR>/scripts/install_kare_pkg.sh" "<ENV>" "<DEB>"` | 自动规避中文路径坑并校验宿主冲突与 `kare -l` |
   | KARE 容器内文件注入（如签章补丁） | `bash "<SKILL_DIR>/scripts/inject_kare_files.sh" --pkg <包名> --copy "<源文件>:<容器路径>"` | 智能体读说明后按需在宿主机配置 `udev` 与停用服务；脚本负责 OverlayFS/`kare inspect` + SHA-256 验收 |
   | 维护模式证书部署与 SSL 兼容 | `sudo bash "<SKILL_DIR>/scripts/apply_cert_ssl_maint.sh" [--cert <证书>] [--dest /opt] [--low-ssl]` | **阶段二**完成；WiFi `.deb` 补丁包直接走 `install_dpkg_pkg.sh` |
   | 维护模式 dpkg 装包 | `sudo bash "<SKILL_DIR>/scripts/install_dpkg_pkg.sh" "<DEB>"` | **严格串行**、大包命令超时设 ≥ 180–300s |
   | 维护模式系统字体 | `sudo bash "<SKILL_DIR>/scripts/setup_fonts_maint.sh" "<材料目录>"` | 自动安装并刷新 `fc-cache` + `fc-list` 校验 |
   | 麒灵 AI 自定义模型 | `/usr/bin/python3 -B "<SKILL_DIR>/scripts/setup_kylin_ai.py" --provider "<提供商>" --model "<模型>" --url "<API地址>" --key "<API密钥>"` | 使用系统 Python 和 `ModelConfigurationV2` 完成参数校验、添加、回读及真实模型测试；仅 `[模型回复正常]` 可记为全部通过（严禁将明文密钥写入文档或日志） |
   | WPS Office 激活 | `/usr/bin/python3 -B "<SKILL_DIR>/scripts/wps_license.py" --stdin`（或 `--key "<25位序列号>"`） | **严禁加 `sudo`**；阶段三（用户模式）装完 WPS 后执行；自动校验 `WPS`/`WPP`/`ET` 状态并复验，仅 `[核验通过]` 可记为完成；严禁将明文序列号写入文档或日志 |
   | 数科 OFD 激活 | `/usr/bin/python3 -B "<SKILL_DIR>/scripts/suwell_license.py" --stdin`（可选 `--env "<ENV>"` / `--key "<25位注册码>"`） | **严禁加 `sudo`**；用户模式桌面会话执行，自动识别 KARE 中任意版本数科 OFD（多环境时用 `--env` 指定）；仅 `[核验通过]` 可记为完成；严禁将明文注册码写入文档或日志 |
   | 阶段三总复验 / 独立验收 | `bash "<SKILL_DIR>/scripts/verify_deploy.sh" "<材料目录>"` | 阶段三回到用户模式后**必须优先运行一次**完成持久化总复验（支持独立人工运行，严禁手敲零散复验命令反复排查） |
   | 奇安信浏览器授权地址预置 | `/usr/bin/python3 -B "<SKILL_DIR>/scripts/qax_browser_license.py" --url "<本次材料中的授权服务器根地址>"` | 安装后在用户模式以目标桌面用户执行，可离线。回读一致记录「地址已预置，待联网验收」。连接企业网络后启动浏览器，在关于页核实许可 |

   **阶段一桌面设置示例**　以目标用户登录桌面后，按本次材料或用户指定的值执行。以下两种缩放方式按需选一种，姓名未提供时先向用户确认，勿直接套用示例。

   ```bash
   # 将当前用户的桌面缩放设为 150%
   bash "<SKILL_DIR>/scripts/setup_system_user.sh" scale 1.5

   # 将当前账户的显示昵称设为张三
   bash "<SKILL_DIR>/scripts/setup_system_user.sh" nickname "张三"
   ```

   缩放验收时，`scaling-factor` 应与输入倍率一致，`gdk-scale` 和 `qt-scale-factor` 取四舍五入后的整数，最小为 1。例如 `1.5` 对应的三项回读值为 `1.5、2、2`。机型不匹配时脚本会输出 `[跳过]` 并返回 0，应记录为跳过。部分应用需重新登录后生效。修改昵称后，核对脚本回读的 `RealName` 与指定姓名一致再记录完成。

5. **严禁“假成功”与越权绕过**：
   - **严禁**在宿主机直接执行 `test.sh` 或 `mount -o remount,rw /`。
   - **严禁**并行同时运行多个 `dpkg -i`（会触发前端锁冲突和半安装 `iF` 状态）。
   - **严禁**在未通过版本、`dpkg-query`/`kare -l`、SHA-256 或 `kysec_policy status` 回读校验时，就在 `已完成.md` 中打 `[x]`。
   - **阶段归属纠偏**：WPS 激活只能在阶段二装完 WPS 且回到阶段三（用户模式）后进行；签章配置在阶段一装完三件套后进行；WiFi 证书必须在阶段二（维护模式）部署到 `/opt/`。
6. **先写文档、边做边记（跨重启断点续传）**：
   - 必须基于 `templates/` 在 `<安装材料目录>/部署记录/` 下生成结构完整的 `安装流程.md` 与 `已完成.md`，**严禁写入空 `[]` 或跳过模板结构**。
   - 每完成一步并验证通过后，立即回写更新 `已完成.md`；重启后恢复会话时，先读取 `已完成.md` + `安装流程.md` + 运行 `mm-cli -s`，无缝衔接下一步。
7. **安全中心命令与强校验**（当说明要求关闭安全中心时）：
   - 关闭网络保护：`sudo kysec_policy net off`
   - 关闭应用保护：`sudo kysec_policy exec off`
   - 关闭设备安全：`sudo kysec_policy dev off`
   - **操作完成后必须执行** `sudo kysec_policy status`，核验三项状态均为 `off` 后才可标记完成（详见 [模式与安全策略说明](references/mode-and-security.md)）。
8. **路径引号保护**：所有含空格、括号或中文的文件路径必须用双引号 `""` 包裹。
9. **排障止损红线（严禁无限排查或逆向系统底层）**：
   - 单项核验异常、服务自启或脚本报错时，**最多进行 2 次诊断或重试**；
   - 一旦 Skill 脚本（如 `setup_kylin_ai.py`、`inject_kare_files.sh`）明确输出人工兜底指引，或返回系统运行库接口版本废弃错误（如 `AI_COMMON_RUNTIME_OUTDATED`），**必须立即停止该项的自动化重试**，在 `已完成.md` 中标记 `[待人工]` 并记录原因，随后立即继续后续步骤；
   - **严禁**对系统底层、KARE 运行时或 D-Bus 协议做源码/二进制逆向分析，**严禁**对 `/opt`、`/usr`、`/etc` 等目录执行大范围递归 `grep`，**严禁**无意义循环轮询。

---

## 二、通用 5 步工作流

### 第 1 步：动态全量扫描（禁止凭记忆假定材料清单）
运行只读巡检脚本，递归发现目标目录下的**全部**说明文档、`.deb`（含真实 `Package`/`Version`/`Architecture` 及本机已装状态）、字体、证书、脚本与归档：
```bash
bash "<SKILL_DIR>/scripts/check_env.sh" "<材料目录>"
```
> 若目录内混有旧交付物或无关子目录，可追加 `--exclude <目录名>` 过滤。
- **若 `<材料目录>/部署记录/已完成.md` 已存在**：直接读取 `已完成.md` 与 `安装流程.md`，结合 `mm-cli -s` 输出进入第 5 步**断点续传**（若本次目录新增了先前未登记的包，先向用户提示并增量补充到两份文档）。

### 第 2 步：通读全部说明文档
逐一阅读第 1 步扫描出来的**每一份** `.txt` / `.md` / 关键 `.sh` 脚本，不得遗漏任何子目录中的说明（如安装顺序、卸载前置、激活注册地址、驱动型号等）。

### 第 3 步：动态分类与大纲确认
依据 [通用分类与覆盖规则](references/classification-rules.md) 对扫描出的**每一项资源**进行归类：
- 命中已知特殊组件（如奇安信浏览器、点聚签章、保密检查工具、WiFi `wpasupplicant`/证书、长城打印机驱动、麒灵 AI 等）时，自动加载 [已知专项与踩坑库](references/known-pitfalls.md) 的对应规则与脚本。
- 检查本机已装版本：确认是**全新安装**、**同版跳过**、**升级覆盖**还是**宿主/KARE 冲突迁移**。
- **无法确定通道（KARE 还是 `dpkg`）的新增包**，严禁猜测，必须在大纲中单独标出“待确认通道”。
- 向用户展示完整《用户模式 vs 维护模式安装大纲》（含模式切换与重启次数），经用户确认后再进入第 4 步。

### 第 4 步：动态生成专属 `安装流程.md` 与 `已完成.md`
基于 [安装流程模板](templates/安装流程.template.md) 和 [已完成模板](templates/已完成.template.md)，在 `<材料目录>/部署记录/` 下生成**本次动态填充后**的 `安装流程.md` 和 `已完成.md`（把第 3 步确认的全部包、路径、版本与验收方式完整写入，**严禁写入明文密码/API密钥/激活码**）。

### 第 5 步：按当前模式分阶段执行与跨重启续传
- **标准路径（当前为 `Normal Mode`）**：
  1. **阶段一（用户模式）**：安全中心关闭与核验 → 桌面/用户设置（`setup_system_user.sh`）→ 逐包调用 `install_kare_pkg.sh` 安装全部 KARE 包 → 如材料有容器内驱动/配置补丁，由智能体通读说明后调用 `inject_kare_files.sh` 注入并按说明配置宿主机 `udev`/服务 → 更新 `已完成.md` → **请用户亲自执行 `sudo mm-cli -o` 并重启**。
  2. **阶段二（维护模式）**：核对 `mm-cli -s` 为 `Maintain Mode` →（如有）卸载宿主机冲突旧包 → **串行**调用 `install_dpkg_pkg.sh`（大包设长超时 ≥ 180–300s）安装全部宿主机包（含 WiFi 补丁包）→ 如材料有证书或明确需要降低 SSL 等级，调用 `apply_cert_ssl_maint.sh` → 如有字体则运行 `setup_fonts_maint.sh` → 更新 `已完成.md` → **请用户亲自执行 `sudo mm-cli -c -a` 并重启**。
  3. **阶段三（回到用户模式）**：先运行 `bash "<SKILL_DIR>/scripts/verify_deploy.sh" "<材料目录>"` 完成阶段二维护变更与容器/服务持久化总复验，仅针对报告中的 `FAIL`/`WARN` 项按止损红线处理 → 如有延后 KARE 包在此调用 `install_kare_pkg.sh` 补装 → 按 [用户模式后期配置与收尾](references/manual-post-steps.md) 完成 AI 配置（`setup_kylin_ai.py`）、激活（`wps_license.py` / `suwell_license.py`）、联网注册、外设实测与清理收尾。
- **加速路径（开工时已处于 `Maintain Mode`）**：
  - 可先执行**阶段二（维护模式）** → 请用户执行 `sudo mm-cli -c -a` 重启回到用户模式 → 合并执行**阶段一 + 阶段三**（减少一次重启）。
