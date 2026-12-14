# HaidouKit Open

**海克斯大乱斗（ARAM: Mayhem / 2400）纯本地开源桌面助手** —— 基于 Python + Edge WebView2（pywebview）+ Riot LCU/SGP 与 100% 公开社区数据源构建，零私有服务端依赖、零账号池、开箱即用。

## 核心功能

- **实时对局与悬浮窗**
  - 自动接入 Riot LCU 客户端，识别选人阶段、备战席英雄、对局中双方阵容、开黑车队与历史相遇玩家标记。
  - 提供独立防飞出悬浮窗（支持鼠标穿透 `Alt+F9` 与边缘吸附）。
- **本地 5v5 阵容胜率预测（`lineup_model.py`）**
  - 基于 AramHex 公开基准胜率 + Riot DataDragon 英雄定位与攻防属性，采用 Log-Odds 与严格反对称阵容结构修正（全物理/全法伤、前排厚度、核心输出、前排克制单一伤害等），离线毫秒级输出双方预测胜率与结构原因标签。
- **海克斯三选一推荐 & 局内 OCR 识别**
  - 优先采用 AramHex / HexMayhem / 腾讯 101 公开胜率统计与协同出装推荐，支持平滑胜率差与陷阱海克斯提示；可选开启局内三选一 OCR 识别。
- **离线战绩查询 / 单局复盘 / 近期状态分析**
  - 通过 LCU / SGP 同步历史战绩至本地离线缓存，支持单局 10 人多维数据复盘（MVP/SVP、输出构成、承伤、治疗护盾、控制时长）以及多局「近期状态与表现分析」（滚动胜率、相对队友均值表现分差值、连胜/连败与常用英雄/海克斯胜率）。
- **英雄图鉴、平衡补丁、自动化与客户端工具**
  - 支持自动接受对局、备战席优先换人、个人主页背景皮肤设置、在线状态/段位伪装、大厅工具与精粹炫彩商店辅助。

## 100% 公开数据源声明

本项目不包含任何私有/第三方闭源接口与静态数据包，所有数据均在首次启动或点击同步时从公开源按需拉取并缓存至本地 `assets/` 目录：

- **Riot DataDragon**：英雄目录、定位标签、基础面板、装备名称与价格、图标 CDN 回落。
- **CommunityDragon & 腾讯 GTimg**：海克斯强化中文名、品级、描述与图标。
- **AramHex / HexMayhem / 腾讯 101（`mlol.qt.qq.com`）**：海克斯大乱斗分英雄海克斯胜率、核心出装与协同数据。
- **balance-buff-viewer-plugin**：大乱斗英雄平衡特调补丁数据。
- **Riot LCU / SGP**：本地客户端实时状态与战绩同步。

## 快速开始

### 方式一：直接下载便携版（Windows）

1. 前往 [Releases](https://github.com/jxylisty/HaidouKit-Open/releases) 下载最新的 `HaidouKit-Open-v1.0.0-win64.zip`。
2. 解压到任意目录，双击 `HaidouKit-Open.exe` 即可运行（首次启动会自动在后台拉取 DataDragon 与海克斯公开目录）。

### 方式二：源码运行

要求：Windows 10/11、Python 3.10+、系统内置 Edge WebView2。

```bash
git clone https://github.com/jxylisty/HaidouKit-Open.git
cd HaidouKit-Open
pip install -r requirements.txt
python HaidouKit.pyw
```

### 自行打包便携版

```bash
pip install pyinstaller
python build_release.py
```

打包产物将输出在 `dist/HaidouKit-Open/` 与 `HaidouKit-Open-v1.0.0-win64.zip`。

## 开源协议与禁止倒卖声明

本项目采用 **[PolyForm Noncommercial License 1.0.0](LICENSE)**（非商业许可协议）。

- **允许**：个人免费使用、学习研究、非商业性质的修改与二次分享（二次分发须保留原作者署名、原仓库地址及本协议文本）。
- **严禁**：任何形式的商业用途，包括但不限于倒卖软件/安装包、淘宝/闲鱼/拼多多/网盘付费售卖、付费群/付费会员引流分发、付费代装、打包进收费合集或集成至任何商业/闭源收费产品。
- **防骗提示**：本项目完全免费开源，官方唯一发布地址为 `https://github.com/jxylisty/HaidouKit-Open`。如果你是花钱买到的，请立刻申请退款并举报倒卖者。
