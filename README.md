# 阿蒙 · 雾钟谣　四方来信

[**GitHub Pages 游玩**](https://fanfan8899333-bit.github.io/amon-metroidvania/)　·　[**Cloudflare Pages 游玩**](https://amon-metroidvania.pages.dev/)　·　[GitHub 部署记录](https://github.com/fanfan8899333-bit/amon-metroidvania/actions/workflows/pages.yml)

**11.0.18 · 原画质及完整配乐**　建议用近期版本的 Chrome、Edge、Safari 或 Firefox 打开。等待标题页的金色进度条走完，在「设定」中调整声音、画面和按键。手机使用屏幕上的触控键。浏览器可能要等到第一次点击或按键后才允许播放声音。

### 在离线版和网页版之间接续旅程

1. 在原版本中选择要带走的手记，进入「设定 → 存档管理 → 导出存档」，保留下载的 JSON 文件。
2. 在目标版本打开「设定 → 存档管理 → 导入存档」，选中该文件并确认房间和游戏进度。
3. 优先选择空白卷，确认写入。网页版也能导出 JSON 带回原来的单文件版。

游戏自动保存在当前浏览器的本地存储。离线文件、GitHub Pages、Cloudflare Pages 和不同浏览器的存储彼此独立。切换站点时，也请用上面的方法带走进度。网页不会把存档上传到仓库。更换设备、使用无痕窗口或清除网站数据前，请先导出存档。网页首次访问和进入尚未下载的区域需要联网，完整单文件离线版单独保留。

## 网页版的目录

- `web/index.html` 包含启动页和子目录相对链接，`web/game.js` 是原游戏程序，`web/boot.js` 负责网络加载。
- `web/manifest.json` 记录各资源的路径、大小、SHA-256、音效索引和配乐循环点。
- `web/assets/paint/` 保留原始 WebP。只加载标题、通用图集和起始房间，随后按当前房间、邻近出口和打开的界面取图。
- `web/assets/maps/` 是各区域独立的地图数据。开局需要建立完整的房间关系、寻路和存档校验，因此先读取这些数据。地图插画和大幅场景仍按需加载。
- `web/assets/music/` 是原始 MP3，配乐使用按需下载和预读。短音效、环境声、乐器采样按用途合并在 `web/assets/sound/` 的无损拆包文件里，启动时预读，播放时使用原有解码器。
- `web/assets/fonts/` 和 `web/assets/data/` 保存字体子集与演示动作。字体授权说明保留在 `web/style.css` 中。

每个文件都带有基于内容的版本参数。浏览器会复用校验通过的资源。仅清理当前发布路径内过期的资源缓存，游戏存档独立保留。阻止 Cache Storage 时仍可以联网游玩。必要场景载入中断时可原地重试。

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

Cloudflare Pages 通过现有的仓库集成同步部署。两个平台各自运行发布流程，本仓库的 GitHub Actions 负责 GitHub Pages。向 `main` 推送更新后，GitHub Actions 会核对文件大小、资源哈希和地图索引，再启动 Chrome，从子目录打开游戏，检查新建旅程、移动、跳跃、攻击、地图、刷新续玩和缓存复用。通过后只将 `web/` 发布到 GitHub Pages。构建检查失败会阻止 GitHub Pages 本次发布，不会替代 Cloudflare 上的发布设置。也可以在 **Actions → Publish game to GitHub Pages → Run workflow** 手动重发。仓库设置的 Pages 来源应保持 **GitHub Actions**。

本地检查和预览使用 Python 3.10 以上版本及 Node.js。

```sh
python3 tools/test_limits.py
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

已有含 `src/`、`modules/`、`extra/` 和原版合奏录音的工程时，可以直接使用。若从 11.0.18 的源码包开始，请先在仓库外解压 `Amon-11.0.18-Source.zip`，进入含 `restore.py` 的目录，运行以下命令。示例使用原画质、含合奏录音的完整离线版。

```sh
python3 restore.py /path/to/Amon-v11.0.18.html /path/to/amon-source
```

回到本仓库根目录，导出并检查后再提交。

```sh
npm ci --prefix tools --ignore-scripts --no-audit --no-fund
python3 tools/export.py /path/to/amon-source
git add -- web tools
python3 tools/check.py
node tools/smoke.cjs
git diff --cached --stat
git commit -m "Update game"
git push origin main
```

请在源码工程中更新剧情、地图和素材，在 `tools/boot.js` 和 `tools/loading.css` 中更新网页加载体验，然后重新导出。若源码结构发生变化，导出器会中止并指示需要复核的位置。检查程序会拦截超出上述发布限制的内容、缺失或损坏的资源、未登记的文件及其他 HTML。整个 Git 仓库继续保留单文件低于 100 MB 的检查。无需提交离线版、开发用测试存档或视频。
