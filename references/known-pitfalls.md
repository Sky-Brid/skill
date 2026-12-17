# 已知专项组件与踩坑库（按需激活）

当 `scan_materials.py` 在当前材料目录中检测到以下特定软件、补丁或配置特征时，自动套用对应的顺序要求与避坑方案。**未命中的全新普通包不强制套用无关规则。**

---

## 1. 奇安信浏览器（`qaxbrowser-safe-stable`）
- **通道**：KARE（用户模式）。
- **坑点**：若说明要求“先卸载本地奇安信浏览器”，需先检查 `dpkg -l | grep qaxbrowser`。若宿主机已安装，必须先关闭所有浏览器进程，再执行 `sudo dpkg -r qaxbrowser-safe-stable`（**不用 `--purge`**）。
- **只读受阻兜底**：若用户模式下宿主机根分区保护导致 `dpkg -r` 失败，将卸载移到**阶段二（维护模式）**执行，并将 KARE 安装新版移到**阶段三（回到用户模式）**。
- **后期授权**：如说明提供授权服务器地址（如 `http://10.99.34.254:5050`），在用户模式联网后配置。

---

## 2. 点聚签章全家桶（`djseal` + `vctkclienthost` + `pnxclienthost` + 签章补丁）
- **通道**：KARE（用户模式），**必须严格按顺序安装在同一 KARE 环境中**：
  1. `djseal`（点聚主程序）
  2. `vctkclienthost`（VCTK 组件）
  3. `pnxclienthost`（PNX 组件）
- **容器与驱动注入**：全部装完后运行 `bash "<SKILL_DIR>/scripts/setup_seal_kare.sh" "<材料目录>"`（脚本会自动递归查找 `libes_3000gm.so*`、`plugin.ini`、`config.sh`、`vctkdisabled.sh`）。
- **四大已知坑点（脚本已内置规避）**：
  1. `plugin.ini` 指定 `SKF_DLL_PATH0 = /usr/lib/libes_3000gm.so.1.0.0`，但原始 `test.sh` 只复制到 `/lib/`；脚本会同时写入 `/lib/` 与 `/usr/lib/`。
  2. 原手册 `sudo su` 进容器后执行 `cp /etc/udev/rules.d/epass_token* ~`，文件落到 `/root/` 而非普通用户 `$HOME`，退出后 `sudo mv ~/epass_token*` 会找不到文件；脚本改为直接在宿主机生成 `/etc/udev/rules.d/epass_token-1.rules` 与 `epass_token-2.rules` 并重载 `udevadm`。
  3. 若容器内 PID 1 非 `systemd`，执行 `vctkdisabled.sh` 会报错中断；脚本已做容错跳过而不影响 `plugin.ini` 复制。
  4. 写入容器前比对 `/proc/self/ns/mnt` 与宿主机不同，防止误写入宿主机系统目录。

---

## 3. 奇安信保密检查工具（`com.qianxin.webcheck`）
- **通道**：维护模式（`dpkg -i`）。
- **已知坑点与官方恢复方案**：
  1. 安装前先终止可能占用的进程：`sudo killall SystemTool 2>/dev/null || true`。
  2. 若 `sudo dpkg -i` 报错失败，按随包 `安装文档.txt` 清理残留包信息并强制覆盖重装：
     ```bash
     sudo rm -rf /var/lib/dpkg/info/com.bjzaxk.zawebcheck.*
     sudo rm -rf /var/lib/dpkg/info/com.qianxin.webcheck.*
     sudo dpkg -i --force-overwrite "<com.qianxin.webcheck包路径>"
     ```
  3. 如需彻底卸载，使用材料中的 `runUninstall.tar.gz`（内含 `runUninstall.sh` 与 `check_clear.sh`）。
  4. 安装完成后在用户模式联网注册（如说明提供注册 IP，例 `10.99.38.17:44300`）。

---

## 4. 企业级 WiFi 补丁、SSL 策略与 CA 证书（`wpasupplicant` / `low-ssl-security.sh` / `*.cer`）
- **通道**：维护模式（`sudo bash "<SKILL_DIR>/scripts/setup_wifi_maint.sh" "<材料目录>"`）。
- **已知坑点（脚本已内置规避）**：
  1. `low-ssl-security.sh` 原文件可能无执行权限（`600`），且使用 `sed` 直接插入配置，**重复执行会破坏 `/usr/lib/ssl/openssl.cnf`**；脚本会先备份并做幂等校验，且仅当材料中确实存在 `low-ssl-security.sh` 时才应用。
  2. CA 证书（如 `root.cer`）可能为 DER 二进制格式；脚本在复制到 `/opt/<原文件名>` 的同时会额外导出 PEM 格式 `/opt/<基名>.pem`，兼容图形界面与 `nmcli`。

---

## 5. 系统字体包（`*.ttf` / `*.otf` / `*.ttc`）
- **通道**：维护模式（`sudo bash "<SKILL_DIR>/scripts/setup_fonts_maint.sh" "<材料目录>"`）。
- **说明**：脚本自动递归收集任意子目录下的全部字体，安装至 `/usr/share/fonts/truetype/kylin-init-fonts/`，设置 `644` 权限并执行 `fc-cache -fv` 与 `fc-list` 校验。

---

## 6. 长城信息打印机 / 扫描仪驱动与文件特殊字符
- **通道**：维护模式（`dpkg -i`）。
- 若材料包含长城信息打印机/扫描仪驱动（如 `greatwall-gpt-drv`、`greatwall-ppd-drv`、`greatwall-sane-backend`、`gsn`、`gxp-printer-drv`），可批量 `sudo dpkg -i "<驱动目录>/"*.deb`。
- **文件名特殊字符坑点**：如天擎 `installer-linux-client-(...)`、数智 CEC `TrustAgent_...[...].deb`、WPS `wps-office_... (0720).deb` 均含空格、圆括号或方括号，所有命令必须加双引号 `""`。

---

## 7. 桌面与账号通用坑点
- **不支持修改用户密码**：本 Skill 目前不支持自动或代为修改用户开机登录密码，需由用户自行在系统设置或终端执行 `passwd` 修改（建议在全部部署完成后修改；若中途修改，后续所有 `sudo` 操作必须同步使用新密码）。
- **D3000 专属设置**：200% 缩放与企业 WiFi 准入若在说明中标注仅限 D3000 笔记本，非 D3000 机型需先向用户确认。
