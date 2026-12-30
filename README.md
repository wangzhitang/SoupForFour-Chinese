> **立即下载整合包（解压即玩，无需安装 Python）：** 请前往 [**Releases 页面**](https://github.com/wangzhitang/SoupForFour-Chinese/releases/tag/v1.0.0) 下载 `SoupForFour_Chinese_v1.0.0.zip`。  
> **免费获取原版游戏（支持原作者 TINNITUS）：** https://tnnts.itch.io/soup-for-four

## 《四人份的汤》（Soup for Four / Суп на четверых）非官方简体中文汉化补丁 v1.0.0

### 实机汉化效果截图

| 主界面（手绘像素中文 Logo + 12×12 点阵宋体） | 厨房实机对话（俄英对照文学精译） |
| :---: | :---: |
| ![主界面中文效果](screenshots/01_title_menu_zh.png) | ![厨房实机对话](screenshots/02_kitchen_dialogue_zh.png) |

| 回忆本界面（8 组逐字异变锚点精准对齐） |
| :---: |
| ![回忆本界面](screenshots/03_memory_notebook_zh.png) |

### 核心特点

- **758 / 758 全量俄英双语精译 + 两轮文学统校**：完整覆盖游戏内 `Resources/story` 全部 281 条 UI 与 200 段 / 460 句剧情、回忆本、敲门问答、四结局及附赠中文游玩说明/制作人员名单。以俄语原稿为主、英文为辅逐条精校，严格保留俄语称呼伏笔（真爸爸专属昵称「季什卡」与门外声音的「儿子/女儿」对称）、俄语序数报时（`4:20`）及 8 组回忆本逐字异变锚点。
- **原生 12×12 点阵宋体 + 手绘编织像素中文 Logo**：复用游戏原生 `HintedRaster` 渲染管线直接命中 Windows 原生 `SimSun` 12×12 1-bit 点阵字模（100% 全字符零缺字，完美贴合 426×240 PS1 像素画风，零第三方字体分发），并按原版 4×4 毛衣编织像素纹理与 7 色色板手绘制作 `四人份的汤` 中文标题 Logo（`assets/logo_zh.png`）。
- **零原文件改动 · 三语热切换 · 语音节奏适配**：仅通过开源 UnityDoorstop v4.6.0（x64）外挂加载，不修改 `SoupForFour_Data/` 内任何文件；首次启动自动进入简体中文，设置界面支持 **`简体中文 ↔ English ↔ Русский`** 实时切换，切回俄/英时 100% 恢复原版文本、字体、Logo 与语音流速。
- **易修改 · 易跟进后续更新**：外置 UTF-8 JSON 译文支持游戏内按 `F5` 实时热重载与 `overrides.json` 自定义覆盖，并附带纯 Python 标准库增量同步与质检工具（`tools/`），后续 itch.io 更新（v0.9 / v1.0）可一键提取新增文本。

### 安装与卸载（无需安装 Python）

1. 先前往原作者页面获取免费原版游戏：https://tnnts.itch.io/soup-for-four
2. 前往 [Releases v1.0.0](https://github.com/wangzhitang/SoupForFour-Chinese/releases/tag/v1.0.0) 下载 `SoupForFour_Chinese_v1.0.0.zip`，直接解压到游戏根目录（与 `SoupForFour.exe` 同级），启动游戏即可自动启用简体中文。
3. **Steam Deck / Linux (Proton)** 用户请在启动选项添加：`WINEDLLOVERRIDES="winhttp=n,b" %command%`
4. **卸载**：关闭游戏后运行 `SoupForFour_zhCN\卸载汉化.bat`（或删除根目录 `winhttp.dll` 与 `doorstop_config.ini`）即 100% 恢复原版。

### SHA-256 校验值

```text
13603dced47e69bacacb6e345a815fe6e6cd7e96f880d38dd0fe3b6fa9a3dba3  SoupForFour_Chinese_v1.0.0.zip
0f39399eba05dea9419781187ae2a6b0555afcdf1859f1319b6213be7729013b  winhttp.dll (UnityDoorstop v4.6.0 x64)
0375f0ba88d0240175782df99b492c3494361b406b8a9ec0e3bf801eb7df8a35  SoupForFour_zhCN/SffZhMod.dll
11754fbbe01a0c3929c456761afbb070ad9f3200025494825300238f801a6643  SoupForFour_zhCN/assets/logo_zh.png
d2dba3560bbb786e46df738d654b8cf94ab1449a2f492641fa922d50a6b50e2d  SoupForFour_zhCN/translations/ui.json
439ab1c0fc14eeae156a47d891493b2f6d8e05606c8066aa91ba4998aa2ae789  SoupForFour_zhCN/translations/dialogue.json
```

### 制作与免责声明 / Disclosure

- 本补丁的程序逆向适配、俄英双语对照精译、像素 Logo 制作与两轮文学统校均由 **AI 辅助完成**（墨狐AI汉化所），并已通过实机运行验证。区别于简单机翻，制作前完整整理了俄语原稿世界观、称呼伏笔与 8 组回忆本异变规则并逐条交叉校对，欢迎通过 Issues / PR 反馈润色建议。
- 本项目为非商业民间社区汉化，不包含/不分发任何游戏本体资产与第三方字体，请前往原作者官方页面支持原作；若未来作者推出官方简体中文，本补丁将让位于官方版本。
- *Note: This non-commercial fan localization (code, glossary-guided RU/EN translation, pixel logo, and two-pass proofreading) was created with AI assistance and verified in-game. Zero game assets or third-party fonts are redistributed.*
