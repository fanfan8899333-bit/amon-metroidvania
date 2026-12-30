# 阿蒙 · 雾钟谣　四方来信

[**GitHub Pages 游玩**](https://fanfan8899333-bit.github.io/amon-metroidvania/)　·　[**Cloudflare Pages 游玩**](https://amon-metroidvania.pages.dev/)　·　[GitHub 部署记录](https://github.com/fanfan8899333-bit/amon-metroidvania/actions/workflows/pages.yml)　·　[开源与二创](#开源与二创)

**11.0.19 · 原画质及完整配乐**　建议用近期版本的 Chrome、Edge、Safari 或 Firefox 打开。等待标题页的金色进度条走完，在「设定」中调整声音、画面和按键。手机使用屏幕上的触控键。浏览器可能要等到第一次点击或按键后才允许播放声音。

### 11.0.19 触控、菜单和镜头

- 按住一个方向，另一只手连点挥杖或跳跃。拇指在方向键边缘轻微滑动时会保持原方向。连点时从一枚箭头沿外侧滑向另一枚，陆地上只切换一次方向。想斜向操作可以直接按外角，或同时按两个方向。水下仍能滑到外角斜游。
- 部分手机在另一根手指按下或松开时，会把仍在滑动的触点突然报到下方。游戏按每根手指分别校正这段偏移，保留连点期间的滑动和换向。
- 在手机和平板上，按住方向再连点攻击或跳跃时，虚拟按键会拦截网页的缩放手势。地图内仍可双指缩放。
- Safari 恢复标签页时如果只显示游戏的一角，点可见区域上方的「适配屏幕」。也可以在标题页双指向内捏合，或在 Safari 的页面菜单把缩放调回 100%。无需清除网站数据。
- 工坊的三种刻音共用一组标签。旅程目录和手记页签保留在固定位置，返回详情的上一级时还会记住原来的选择。藏品把阁楼陈设和记忆残片分开展示。
- 调整按键时，等待新按键的提示不会再把设定面板撑高。
- 雨桶院的旗台、左侧水轮台和宝箱台共用稳定取景。走落时镜头会提前跟随，接近落点时逐渐减速。
- 拾浪船坞上层的二段跳、长风船坞离开栈桥、糖金电车登车时，镜头会提前对准落点。冲刺后打开风衣，镜头会忽略一闪而过的落脚点。
- 上下通路附近的连续平台和同高屋檐会一起取景。二段跳、展开风衣和半空补跳时，镜头会给阿蒙留出起跳空间。
- 水柱和移动台与阿蒙同步绘制，减少脚下平台的抖动。

这次保留了原来的跳跃高度、战斗判定、存档格式和全部素材。网页版正常刷新即可更新。

### 在离线版和网页版之间接续旅程

1. 在原版本中选择要带走的手记，进入「设定 → 存档管理 → 导出存档」，保留下载的 JSON 文件。
2. 在目标版本打开「设定 → 存档管理 → 导入存档」，选中该文件并确认房间和游戏进度。
3. 优先选择空白卷，确认写入。网页版也能导出 JSON 带回原来的单文件版。

游戏自动保存在当前浏览器的本地存储。离线文件、GitHub Pages、Cloudflare Pages 和不同浏览器的存储彼此独立。切换站点时，也请用上面的方法带走进度。网页不会把存档上传到仓库。更换设备、使用无痕窗口或清除网站数据前，请先导出存档。网页首次访问和进入尚未下载的区域需要联网，完整单文件离线版单独保留。

## 开源与二创

欢迎给阿蒙写第五封信，画一张新地图，或把喜欢的部分用在自己的游戏里。下面按 0BSD 和 CC0 开放的内容都可以自由复制、修改、发布和商用。无需署名，也无需公开改编后的源码。

- **原创代码**采用 [BSD 零条款许可证（0BSD）](LICENSE)，包括游戏逻辑、网页加载器、界面样式、构建和测试脚本。
- **原创素材**采用 [CC0 1.0](LICENSES/CC0-1.0.txt)（[中文说明](https://creativecommons.org/publicdomain/zero/1.0/deed.zh-hans)）。对于本仓库中我们有权授权的原创剧情、对白、美术、地图、动画、配乐和音效等，我们在法律允许的最大范围内放弃著作权及相关权利，将这些作品贡献给公共领域。即使对白等素材嵌在代码里，也按素材处理。

### 第三方内容

第三方内容沿用各自的许可。录音、乐器采样等素材中来源或权利未确认的部分不纳入 CC0。

- [字体](web/assets/fonts/)是 Noto Serif CJK SC 和 Noto Sans CJK SC 的子集。再分发字体时，请一并保留[原版权声明和 SIL Open Font License 1.1](LICENSES/Noto-OFL-1.1.txt)。[网页样式表](web/style.css)中也保留了这份声明。
- [构建与测试依赖](tools/package-lock.json)中的 Acorn 使用 MIT 许可证，Playwright Core 使用 Apache-2.0 许可证。

## 网页版的目录

- `web/index.html` 包含启动页和子目录相对链接，`web/game.js` 是原游戏程序，`web/boot.js` 负责网络加载。
- `web/manifest.json` 记录各资源的路径、大小、SHA-256、音效索引和配乐循环点。
- `web/assets/paint/` 保留原始 WebP。只加载标题、通用图集和起始房间，随后按当前房间、邻近出口和打开的界面取图。
- `web/assets/maps/` 是各区域独立的地图数据。开局需要建立完整的房间关系、寻路和存档校验，因此先读取这些数据。地图插画和大幅场景仍按需加载。
- `web/assets/music/` 是原始 MP3，配乐使用按需下载和预读。短音效、环境声、乐器采样按用途合并在 `web/assets/sound/` 的无损拆包文件里，启动时预读，播放时使用原有解码器。
- `web/assets/fonts/` 和 `web/assets/data/` 保存字体子集与演示动作。字体授权说明保留在 `web/style.css` 中。

### 游戏更新时怎样保留进度

新版本上线后，联网正常刷新游戏网址即可。无需清理网站数据或强制刷新。正在玩的页面会维持当前版本。若新版本替换了尚未下载的房间，游戏会暂停并提供重新连接、保存后更新或导出手记的选择。如果出现多页进度冲突或写入失败，请先导出保留副本。

- 网页会先用独立请求检查很小的 `release.json`。若首页来自旧缓存，它会在启动游戏前自动取回匹配的入口，保留原网址参数和位置。服务暂时不同步时显示重试按钮，避免循环刷新。
- 每个构建有自己的清单校验值。脚本使用完整性校验，资源按自身内容生成版本参数，加载前检查 SHA-256。文件未变就复用已验证的本地副本，更换一张地图不会让全部配乐失效。缓存缺失、浏览器回收缓存或禁止 Cache Storage 时，按需从网络取回并核验。
- 新版就绪后只回收当前发布路径内已过期的游戏资源。更新逻辑不会删除存档、备份和设置。故障重试仍失败时，保留当前站点的数据并稍后再试。

## GitHub Pages 和 Cloudflare Pages 的共同限制

两个站点都使用同一份 `web/`，在 GitHub 项目子目录和 Cloudflare 网站根目录中均通过相对路径加载资源。每次新增地图、配乐、图像或其他资源，先运行 `python3 tools/check.py`，再推送。它按磁盘上的实际文件检查整个发布目录，包含入口、资源清单、嵌套目录中的文件以及未登记的文件。

| 检查项 | 通过条件 |
| --- | --- |
| 单个文件 | 建议不超过 24 MiB。超过 24 MiB 会警告，超过 25 MiB（26,214,400 字节）会失败 |
| 发布文件总数 | 最多 20,000 个，目录本身不计数 |
| 发布目录总容量 | 保持低于 950 MB（950,000,000 字节），达到保护线即失败 |

超限消息会显示相对路径和实际字节数。文件总数或总容量越界时还会标出按路径排序后的越界文件。导出时会先检查新资源和整个暂存目录，通过检查后才替换已发布的本地目录。

增长时优先按区域拆分地图、按用途拆分音效库、按场景拆分图集，或将原音频分段无损存储并在解码前按顺序拼回。拆分时同步维护资源索引、加载器和校验，保留原始像素、音频、配乐循环点、存档标识和按需加载方式。避免拆成大量小文件。不要为满足体积限制降低画质、音质或删减特效。

## 更新和发布

每次发行按 [项目发布规范](AGENTS.md) 同批交付两个网站和单 HTML 完整离线版。Cloudflare Pages 通过现有的仓库集成同步部署。两个平台各自运行发布流程，本仓库的 GitHub Actions 负责 GitHub Pages。向 `main` 推送更新后，GitHub Actions 会核对容量、入口绑定、资源哈希、地图索引和三版校验记录，再启动 Chrome，检查新建旅程、移动、跳跃、攻击、地图、刷新续玩和缓存复用。还会在项目子目录与网站根路径分别模拟升级，故意返回旧首页和损坏的地图，验证浏览器恢复到正确版本。通过后只将 `web/` 发布到 GitHub Pages。构建检查失败会阻止 GitHub Pages 本次发布，不会替代 Cloudflare 上的发布设置。也可以在 **Actions → Publish game to GitHub Pages → Run workflow** 手动重发。仓库设置的 Pages 来源应保持 **GitHub Actions**。

本地检查和预览使用 Python 3.11 以上版本及 Node.js。

```sh
python3 tools/test_limits.py
python3 tools/test_release.py
python3 tools/check.py
python3 -m http.server 8080 --bind 127.0.0.1 --directory web
```

在浏览器访问 <http://127.0.0.1:8080/>。网页版使用 HTTP 读取资源，直接双击 `web/index.html` 会受到本地文件安全限制。

复现发布前的浏览器检查需要 Node.js 20 以上版本和 Chrome 或 Chromium。可用 `CHROME_BIN` 指定浏览器程序路径。这个检查在本机回环地址使用临时端口和独立浏览器数据，不会读写已有存档。网页运行时无需 npm。

```sh
npm ci --prefix tools --ignore-scripts --no-audit --no-fund
node tools/smoke.cjs
```

### 从单文件版对应的工程导出

当前仓库可以直接部署。重新生成网页时，使用 Node.js 24、Python 3.11 以上和单独保管的源码工程。地图解析器 Acorn 和测试工具都已锁定在 `tools/package-lock.json` 中。

已有含 `src/`、`modules/`、`extra/` 和原版合奏录音的工程时，可以直接使用。若从 11.0.19 的源码包开始，请先在仓库外解压 `Amon-11.0.19-Source.zip`，进入含 `restore.py` 的目录，运行以下命令。示例使用原画质、含合奏录音的完整离线版。

```sh
python3 restore.py /path/to/Amon-v11.0.19.html /path/to/amon-source
```

### 发布前在本机验证同一份源码

使用仓库外的可信源码快照，在独立的工作副本中生成带完整录音的单文件，保留之前交付的版本。以下示例假设 `SOURCE` 为该工作副本的绝对路径，`OFFLINE` 为将要交付的完整离线文件。请预留数 GB 的临时空间。不要在开发中的唯一副本上覆盖已交付的成品。

```sh
SOURCE=/path/to/amon-source
(cd "$SOURCE" && python3 build.py)
OFFLINE="$SOURCE/dist/game.html"

npm ci --prefix tools --ignore-scripts --no-audit --no-fund
python3 tools/export.py "$SOURCE"
python3 tools/release.py --source "$SOURCE" --offline "$OFFLINE" --record
git add -- web tools README.md AGENTS.md
python3 tools/test_limits.py
python3 tools/test_release.py
python3 tools/check.py
node tools/smoke.cjs
git diff --cached --check
git diff --cached --stat
```

`release.py` 在临时目录再次执行源码的构建脚本，确认单文件与原件字节相同、两个导出目录中的每个文件都一致。它也核对单文件的美术与配乐分块、游戏标题、版本号，并写入 [三版校验记录](tools/release-lock.json)。复核时去掉 `--record`。任何网页导出变动都要重新验证，不能手改记录。游戏有变化就更新游戏版本号。只改网页加载流程时，游戏版本号可保持一致，网页构建哈希会更新。

检查脚本会拒绝未登记的文件、无效的资源、超限文件和多余的 HTML。公开的 CI 会检查本次导出是否仍符合已提交的校验记录，完整包本身由发布机复验。Git 内单文件必须小于 100,000,000 字节。不要提交私有源码、离线包、测试手记、浏览器数据和视频。

### 实际升级和三版互导

1. 推送前，终端 A 运行 `node tools/editions.cjs hold`。该工具在两个旧站点分别新建独立的测试环境，通过真实按键开始游戏并保存，记录缓存、存档、设置和构建哈希。等两站都准备好，保留终端和网页。这个步骤适用于有新网页构建的发版。
2. 终端 B 复核后提交并推送 main，按现有单文件渠道交付经过验证的同版完整离线包。确认两边正式部署均成功，再执行以下命令。用实际交付文件的本地路径作为 `OFFLINE`。

```sh
git commit -m "Release verified Amon editions"
git push origin main
# 等待两个部署都完成
python3 tools/release.py --offline "$OFFLINE" --online shell
```

3. 终端 A 按回车。在原标签页普通刷新，检查命中目标版本、原手记与设置未变、未更改的缓存文件没有重新请求，再实际续玩。不要关掉原页面或清掉缓存。新开无痕窗口的首次访问不能替代此测试。
4. 运行以下命令核对两个正式站的每个已发布文件。保存测试需要可从本机 `file://` 打开文件的 Chrome 或 Chromium，必要时用 `CHROME_BIN` 指定测试程序。完整包测试期间浏览器断网。

```sh
python3 tools/release.py --offline "$OFFLINE" --online all
node tools/editions.cjs roundtrip "$OFFLINE"
node tools/editions.cjs roundtrip "$OFFLINE" /path/to/old-test-save.json
```

互导测试走游戏内「存档管理」，用空白卷从完整离线版传至 GitHub Pages，再传至 Cloudflare Pages，最后回到完整离线版。严格比对时暂时停住游戏时钟，防止测试中受伤或推进任务。每个版本都要能识别手记、进到对应房间、导出并回读。选用上版安全落点的匿名测试手记，分别覆盖初期、中期和全收集。若老格式需要迁移到灯旁或有明确字段变更，另行核对迁移前后保留的进度与备份。

实际发布完成以两站部署、旧缓存升级、完整离线包校验、互导和本次改动的玩法回归都通过为准。任何一项失败要保留存档和旧包，修复后重测。
