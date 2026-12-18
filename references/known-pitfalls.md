# 已知专项组件与踩坑库（按需激活）

当 `scan_materials.py` 在当前材料目录中检测到以下特定软件、补丁或配置特征时，自动套用对应的顺序要求与避坑方案。**未命中的全新普通包不强制套用无关规则。**

---

## 1. KARE 中文/桌面路径报错坑（通用）
- **现象**：直接执行 `sudo kare -e v10sp1 -i "/home/.../桌面/xxx.deb"` 会报 `dpkg-deb: 错误: 读取归档 ... 失败: 没有那个文件或目录`。
- **解法**：[install_kare_pkg.sh](scripts/install_kare_pkg.sh) 会自动将 `.deb` 暂存到 `/tmp/kare_stage_*.deb`（纯 ASCII 路径）再安装并回读 `kare -l` 核验。

---

## 2. 奇安信浏览器（`qaxbrowser-safe-stable`）
- **通道**：KARE（用户模式）。
- **坑点**：若说明要求“先卸载本地奇安信浏览器”，必须检查**宿主机**包状态（`dpkg -l | grep qaxbrowser`，不能只查 `kare -l`）。若宿主机已安装，必须先关闭所有浏览器进程，再执行 `sudo dpkg -r qaxbrowser-safe-stable`（**不用 `--purge`**）。
- **只读受阻兜底**：若用户模式下宿主机根分区保护导致 `dpkg -r` 失败，将卸载移到**阶段二（维护模式）**执行，并将 KARE 安装新版移到**阶段三（回到用户模式）**调用 `install_kare_pkg.sh` 补装。
- **离线预置**　只使用本批次明确指定、可信的奇安信授权服务器根地址（HTTP 或 HTTPS，可带端口）。该服务器也接收浏览器注册及策略请求，不能用首页、代理或其他批次地址代替。安装后、首次启动前，以目标桌面用户执行 `/usr/bin/python3 -B "<SKILL_DIR>/scripts/qax_browser_license.py" --url "<授权服务器根地址>"`。每个用户分别执行，勿用 sudo。没有明确地址时跳过并记录待确认。
- **配置路径**　材料版 1.0.46132.7 在用户数据根目录读取 `server_ip.txt`，内容为单行 URL，默认路径为 `~/.config/qaxbrowser/server_ip.txt`，与 `Local State` 同级。若 KARE、启动器或环境变量改变目录，先核对浏览器版本页的个人资料路径，用 `--user-data-dir "<个人资料目录的上级目录>"` 指定实际根目录。已有相同配置可重复执行，已有不同内容时停止，核实变更后才加 `--replace`。不覆盖系统级授权文件或移植其他设备的许可证。
- **验收**　预置返回 0 仅表明文件回读一致。材料版隔离测试中，浏览器启动时向预置地址请求 `/bc/v3/basicconfig` 和 `/bc/v2/accessLogs`。模拟服务延迟上线后，约两分钟内未观察到自动重连，重启浏览器才再次收到请求。未验证企业服务器签发许可。其他版本、已有系统配置或容器路径不同的机器须先抽验。连接企业网络后启动浏览器，若已打开且未取得许可，保存工作后完全退出并重开。在“关于浏览器 → 配置授权许可”核对服务器和许可状态，未生效保留待办。

---

## 3. 点聚签章全家桶（`djseal` + `vctkclienthost` + `pnxclienthost` + 签章补丁）
- **通道**：KARE（用户模式），**必须严格按顺序安装在同一 KARE 环境中**：
  1. `djseal`（点聚主程序）
  2. `vctkclienthost`（VCTK 组件）
  3. `pnxclienthost`（PNX 组件）
- **容器与驱动注入**：全部装完后，由智能体对照说明与补丁脚本调用通用原子工具 `inject_kare_files.sh` 完成容器内写入与 SHA-256 验收，并在宿主机按说明配置 `udev` 规则与停用服务：
  ```bash
  bash "<SKILL_DIR>/scripts/inject_kare_files.sh" --pkg djseal \
    --copy "<材料目录>/签章配置补丁/CA驱动及补丁/libes_3000gm.so.1.0.0:/usr/lib/libes_3000gm.so.1.0.0" \
    --copy "<材料目录>/签章配置补丁/CA驱动及补丁/libes_3000gm.so.1.0.0:/lib/libes_3000gm.so.1.0.0" \
    --copy "<材料目录>/签章配置补丁/点聚/plugin.ini:/var/dianju/plugin.ini"
  ```
- **五大已知坑点**：
  1. **严禁在宿主机直接执行 `test.sh` 或 `mount -o remount,rw /`**：宿主机是不可变 ostree 根分区，直接执行会失败且污染宿主机规则。
  2. **杜绝 `plugin.ini` 假成功**：原安装包可能自带旧版 `/var/dianju/plugin.ini`，绝不能仅凭文件存在就标成功；`inject_kare_files.sh` 会自动通过 `/opt/kare-applications/<ENV>/upper` 或 `kare inspect` 注入，并对全部目标文件做 **SHA-256 100% 一致性核验**。
  3. **动态库双路径**：`plugin.ini` 指定 `SKF_DLL_PATH0 = /usr/lib/libes_3000gm.so.1.0.0`，但原始 `test.sh` 只复制到 `/lib/`；传参时应同时注入 `/usr/lib/` 与 `/lib/`。
  4. **`~` 与 `/root` 路径错位**：原手册 `sudo su` 进容器后执行 `cp /etc/udev/rules.d/epass_token* ~` 会落到 `/root/`；应在宿主机直接按 `config.sh` 逻辑写入 `/etc/udev/rules.d/epass_token-1.rules`（`096e`）并执行 `sudo udevadm control --reload-rules && sudo udevadm trigger`。
  5. **容器内与宿主机 `VCTKClientHost.service`**：若存在该服务则按 `vctkdisabled.sh` 执行 `sudo systemctl stop VCTKClientHost.service && sudo systemctl disable VCTKClientHost.service`；若容器无 systemd 则跳过而不中断文件注入。
     - **麒麟 V11 重启自启说明**：KARE 将该服务单元放在 `/opt/kare/etc/systemd/system/VCTKClientHost.service`，其在 `systemd-analyze unit-paths` 中的优先级高于 `/etc/systemd/system/`（因此常规 `systemctl mask` 写入 `/etc/systemd/system/` 不会覆盖它），重启后 KARE 仍可能重新拉起该服务。
     - **阶段三复验准则**：若重启回到用户模式后发现该服务再次变为 `active`，仅需执行一次 `sudo systemctl stop VCTKClientHost.service` 确认变为 `inactive` 并在 `已完成.md` 备注即可，**严禁继续追查 KARE 启动脚本或扫描 `/opt`、`/usr`、`/etc` 目录**。

---

## 4. 维护模式 `dpkg -i` 并行锁、超时与保密检查工具（`com.qianxin.webcheck`）
- **通道**：维护模式（必须**串行**调用 `sudo bash "<SKILL_DIR>/scripts/install_dpkg_pkg.sh" "<DEB>"`）。
- **大包超时与并行锁坑**：大型安全客户端或办公套件安装耗时常超过 60 秒；命令超时须设为 **≥ 180–300 秒**，且**严禁并行启动多个 `dpkg -i`**（`install_dpkg_pkg.sh` 已内置前端锁检测与 `dpkg-query` / `dpkg --audit` 核验）。
- **保密检查工具官方恢复方案（使用通用参数传入）**：
  1. 通过 `--pre-kill` 与 `--clean-info` 参数调用通用安装脚本，即可在安装前停止冲突进程，并在失败时自动按随包 `安装文档.txt` 清理残留 info 后使用 `--force-overwrite` 重试：
     ```bash
     sudo bash "<SKILL_DIR>/scripts/install_dpkg_pkg.sh" "<com.qianxin.webcheck包路径>" \
       --pre-kill SystemTool \
       --clean-info com.bjzaxk.zawebcheck \
       --clean-info com.qianxin.webcheck
     ```
  2. 如需彻底卸载，使用材料中的 `runUninstall.tar.gz`（内含 `runUninstall.sh` 与 `check_clear.sh`）。
  3. 安装完成后在用户模式联网，按说明文档中的注册地址完成注册。

---

## 5. 企业级 WiFi 补丁、SSL 策略与 CA 证书（`wpasupplicant` / `low-ssl-security.sh` / `*.cer`）
- **通道**：**必须在阶段二（维护模式）**完成，禁止遗漏到阶段三：
  1. `wpasupplicant` 等 `.deb` 补丁包直接走通用 `install_dpkg_pkg.sh`；
  2. 证书与 SSL 兼容配置调用通用原子脚本 `apply_cert_ssl_maint.sh`：
     ```bash
     sudo bash "<SKILL_DIR>/scripts/apply_cert_ssl_maint.sh" --cert "<证书路径>" --dest /opt --low-ssl
     ```
- **已知坑点（脚本已内置规避）**：
  1. `low-ssl-security.sh` 原文件可能无执行权限（`600`），且**重复执行会破坏 `/usr/lib/ssl/openssl.cnf`**；`apply_cert_ssl_maint.sh` 会先备份并做幂等校验，且仅在传入 `--low-ssl` 时修改。
  2. CA 证书（如 `.cer`）可能为 DER 二进制格式；脚本在复制到 `/opt/<原文件名>` 的同时会额外导出 PEM 格式 `/opt/<基名>.pem`，兼容图形界面与 `nmcli`。

---

## 6. 系统字体包（`*.ttf` / `*.otf` / `*.ttc`）
- **通道**：维护模式（`sudo bash "<SKILL_DIR>/scripts/setup_fonts_maint.sh" "<材料目录>"`）。
- **说明**：脚本自动递归收集任意子目录下的全部字体，安装至 `/usr/share/fonts/truetype/kylin-init-fonts/`，设置 `644` 权限并执行 `fc-cache -fv` 与 `fc-list` 校验（禁止只 `cp` 不刷新缓存）。

---

## 7. 长城信息打印机 / 扫描仪驱动与文件特殊字符
- **通道**：维护模式（逐个串行调用 `install_dpkg_pkg.sh`）。
- **文件名特殊字符坑点**：如天擎 `installer-linux-client-(...)`、数智 CEC `TrustAgent_...[...].deb`、WPS `wps-office_... (0720).deb` 均含空格、圆括号或方括号，所有命令必须加双引号 `""`。

---

## 8. 桌面与账号通用坑点
- **禁止对 `gsettings` 使用 `sudo`**：`setup_system_user.sh` 必须以当前普通桌面用户身份运行，加 `sudo` 会修改 `root` dconf 而非桌面用户，造成缩放假成功；支持通过 `setup_system_user.sh scale <倍率>`（如 `1.5`、`2.0`）动态设置。
- **不支持修改用户密码**：本 Skill 目前不支持自动或代为修改用户开机登录密码，需由用户自行在系统设置或终端执行 `passwd` 修改（建议在全部部署完成后修改；若中途修改，后续所有 `sudo` 操作必须同步使用新密码）。
- **按机型限定的配置**：若说明中将特定缩放或无线准入标注为仅限某机型（如 `D3000`），可用 `setup_system_user.sh scale 2.0 --match-model D3000`，非对应机型需向用户确认。
