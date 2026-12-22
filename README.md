<div align="center">

<img src="assets/haidoukit.png" alt="HaidouKit Open Logo" width="84" />

# HaidouKit Open

**英雄联盟海克斯大乱斗纯本地开源桌面助手 · Hextech WebView2 UI · 100% 公开数据源**

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D4?logo=windows&logoColor=white)](https://www.microsoft.com/windows)
[![UI](https://img.shields.io/badge/UI-PyWebView%20%2B%20Edge%20WebView2-0BC6E3)](#界面演示ui-showcase)
[![Injection](https://img.shields.io/badge/Client-Zero%20Injection-2EE59D)](#隐私与免责声明)
[![License](https://img.shields.io/badge/License-PolyForm%20Noncommercial%201.0.0-C8AA6E)](LICENSE)

</div>

<p align="center">
  <img src="docs/screenshots/match.png" alt="HaidouKit Open 当前对局与本地 5v5 胜率预测界面" width="100%" />
</p>

> 基于 Python + Edge WebView2（pywebview）+ Riot LCU/SGP 与 100% 公开社区数据源构建。**零私有服务端依赖、零账号池、零凭据收集，开箱即用。**

---

## 核心功能

| 模块 | 能力说明 |
|---|---|
| **实时对局与本地 5v5 胜率预测** | 自动读取 LCU 选人/对局，展示 10 人常用英雄、近期战绩、车队/连胜/闪现易位预警、历史相遇标记与大乱斗平衡特调；内置 [`lineup_model.py`](lineup_model.py)（基于 AramHex 基准胜率 + DataDragon 属性与阵容结构反对称 Log-Odds 模型）毫秒级离线测算 5v5 胜率并给出结构原因标签。 |
| **海克斯悬浮窗 & 悬浮球** | 选人阶段支持备战席一键抢人、预览攻略、一键套用推荐符文与召唤师技能；支持 `Alt+F9` 鼠标穿透、进局自动隐藏及拖至屏幕边缘收成旋转贴边悬浮球。 |
| **单局深度复盘** | 蓝红阵营蝶形对抗、高光勋章（输出/承伤/控制/转化）、焦点玩家六维 SVG 雷达图、伤害构成环形图、经济×输出对比与全景计分板。 |
| **近期状态与表现分析** | 纯本地战绩统计中心：窗口胜率、连胜/连败追踪、场均综合表现分与相对队友均值分差、MVP/SVP 率、滚动胜率曲线、单局表现分差值柱状图，以及个人英雄胜率与海克斯强化胜率榜。 |
| **局内海克斯视觉识别** | [`augment_ocr.py`](augment_ocr.py) + [`augment_overlay.py`](augment_overlay.py) 基于固定模板槽位评分与 Windows OCR 识别海克斯三选一/四选一界面，在游戏卡下原生叠加排名、品级与胜率推荐（需无边框模式）。 |
| **纯 LCU 自动化** | 默认全关；按优先级自动抢备战席英雄、自动接受对局、自动点赞/回房/重连、选人自动套用符文技能与自定义模板播报。 |
| **蓝色精粹炫彩商店** | 直连本地客户端商店目录，按色系/熟练度筛选可买 2k / 10k 炫彩、悬停预览 3D 模型、智能选货与购物车批量结算。 |
| **资料库、成就墙与房间工具** | 收录全英雄 3D 视差图鉴与出装手册、AramHex / 腾讯 101 海克斯排行榜、多模式英雄成就墙，以及自定义建房、伪装在线状态/段位与个人主页背景皮肤工具。 |

---

## 界面演示（UI Showcase）

### 单局复盘 & 近期状态与表现分析

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/review.png" alt="单局深度复盘" />
      <br /><sub><b>单局深度复盘</b> — 阵营蝶形对抗、高光勋章、装备海克斯与伤害构成</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/elo.png" alt="近期状态与表现分析" />
      <br /><sub><b>近期状态与表现分析</b> — 纯本地表现分、MVP/SVP 统计、滚动胜率与差值图</sub>
    </td>
  </tr>
</table>

### 英雄图鉴 · 自动化 · 精粹炫彩商店

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/codex.png" alt="英雄图鉴与出装" />
      <br /><sub><b>英雄图鉴与出装</b> — 3D 视差卡片、平衡特调、伤害分布与实装出装</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/automation.png" alt="纯 LCU 自动化与备战席优先级" />
      <br /><sub><b>自动化中心</b> — 选人阶段脚本开关、OCR 状态与备战席优先级</sub>
    </td>
  </tr>
  <tr>
    <td colspan="2" align="center">
      <img src="docs/screenshots/chroma.png" alt="蓝色精粹炫彩商店" />
      <br /><sub><b>蓝色精粹炫彩商店</b> — 色系筛选、熟练度排序、色球选购与右侧批量购物车</sub>
    </td>
  </tr>
</table>

### 选人悬浮窗（独立置顶窗口）

<p align="center">
  <img src="docs/screenshots/overlay.png" alt="HaidouKit Open 海克斯悬浮窗" width="380" />
</p>

---

## 100% 公开数据源声明

本仓库不包含任何私有/第三方闭源接口与静态数据包，所有数据均在首次启动或点击同步时从公开源按需拉取并缓存至本地 `assets/` 目录：

- **Riot DataDragon**：英雄目录、定位标签、基础面板、装备名称与价格、图标 CDN 回落。
- **CommunityDragon & 腾讯 GTimg**：海克斯强化中文名、品级、描述与图标。
- **AramHex / HexMayhem / 腾讯 101（`mlol.qt.qq.com`）**：海克斯大乱斗分英雄海克斯胜率、核心出装与协同数据。
- **balance-buff-viewer-plugin**：大乱斗英雄平衡特调补丁数据。
- **Riot LCU / SGP**：本地客户端实时状态、炫彩目录与战绩同步。

---

## 快速开始

### 方式一：直接下载便携版（Windows 推荐）

1. 前往 [Releases](https://github.com/jxylisty/HaidouKit-Open/releases) 下载最新的 `HaidouKit-Open-v1.0.2-win64.zip`。
2. **先整包解压**（不要直接在压缩包内双击运行，也不要只拖出 exe），然后双击 `HaidouKit-Open.exe` 即可运行（首次启动会自动在后台拉取 DataDragon 与海克斯公开目录）。

> **💡 双击打不开 / 启动报错排查**
>
> - **提示 `Failed to resolve Python.Runtime.Loader.Initialize from ...\Python.Runtime.dll`**：
>   这是 Windows 对网络下载的压缩包加上了“锁定”标记，导致 .NET Framework 拒绝加载该 DLL。
>   - **方法 A（推荐）**：右键下载的 zip 文件 → **属性** → 勾选底部的 **「解除锁定」** → 确定，再重新解压到纯英文路径（如 `D:\HaidouKit-Open`）。
>   - **方法 B（已解压）**：在解压后的 `HaidouKit-Open` 文件夹地址栏输入 `powershell` 回车，运行：
>     ```powershell
>     Get-ChildItem -Recurse | Unblock-File
>     ```
> - **杀软 / Defender 误报**：未签名程序偶尔会被拦截或隔离 `_internal\pythonnet\runtime\Python.Runtime.dll`，确认文件存在并将目录加入白名单后重试。
> - **环境缺失（常见于精简版 Win10）**：确保已安装 [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) 与 **.NET Framework 4.7.2+**（建议 4.8）。

### 方式二：源码运行

- **系统**：Windows 10 / 11（64 位）
- **运行时**：Microsoft Edge WebView2 Runtime（Windows 11 默认自带）
- **Python**：3.10+

```bash
git clone https://github.com/jxylisty/HaidouKit-Open.git
cd HaidouKit-Open
pip install -r requirements.txt
python HaidouKit.pyw
```

也可以直接双击根目录下的 [`启动.bat`](启动.bat) 启动。

### 方式三：自行打包便携版

```bash
pip install pyinstaller
python build_release.py
```

打包产物将输出在 `dist/HaidouKit-Open/` 与 `HaidouKit-Open-v1.0.2-win64.zip`。

---

## 项目结构

```text
HaidouKit-Open/
├── HaidouKit.pyw         # 主程序入口（PyWebView2 窗口、HTTP/JS Bridge 与悬浮窗管理）
├── paths.py              # 源码 / PyInstaller 冻结态路径解析
├── web_ui/               # Hextech 前端界面（index.html / overlay.html / styles.css / app.js / review.js / chroma.js）
├── lineup_model.py       # 纯本地 5v5 阵容胜率预测引擎（Log-Odds + 阵容结构修正）
├── haidou_core.py        # 纯 Riot LCU 客户端探测与本地接口封装
├── assets.py             # DataDragon / CDragon / GTimg 公开资源管理与 CDN 回落
├── hexdata.py            # 公开海克斯统计与出装适配器
├── augment_stats.py      # AramHex / HexMayhem 公开胜率数据同步
├── balance_buffs.py      # 大乱斗平衡特调补丁数据
├── automation.py         # 纯 LCU 自动化引擎（默认全关）
├── augment_ocr.py        # 局内海克斯选卡固定槽位识别 + Windows OCR
├── augment_overlay.py    # 局内卡下原生推荐叠加层
├── chroma_store.py       # 蓝色精粹炫彩商店与批量购买队列
├── history_store.py      # 本地战绩离线库、单局复盘与状态表现聚合
├── achievements.py       # 多模式英雄成就墙统计
├── build_release.py      # PyInstaller 便携版打包脚本
├── requirements.txt      # Python 依赖清单
└── 启动.bat              # Windows 一键启动脚本
```

---

## 隐私与免责声明

1. **零注入原则**：所有客户端交互均通过官方客户端本地 LCU REST 接口及可选屏幕截图 OCR 完成，不注入游戏进程、不修改内存或游戏文件。
2. **本地数据隔离**：本地战绩缓存与个人配置文件均已列入 `.gitignore`，不会主动上传至任何私有服务器。
3. **风险提示**：所有自动化功能默认关闭；自动接受对局/自动换英雄等功能请自行评估游戏服务条款后开启。

---

## 开源协议与禁止倒卖声明

本项目采用 **[PolyForm Noncommercial License 1.0.0](LICENSE)**（非商业许可协议）。

- **允许**：个人免费使用、学习研究、非商业性质的修改与二次分享（二次分发须保留原作者署名、原仓库地址及本协议文本）。
- **严禁**：任何形式的商业用途，包括但不限于倒卖软件/安装包、淘宝/闲鱼/拼多多/网盘付费售卖、付费群/付费会员引流分发、付费代装、打包进收费合集或集成至任何商业/闭源收费产品。
- **防骗提示**：本项目完全免费开源，官方唯一发布地址为 `https://github.com/jxylisty/HaidouKit-Open`。如果你是花钱买到的，请立刻申请退款并举报倒卖者。
