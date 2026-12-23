# wu-city-film

输入一个城市名，让 Codex 用 38 张独立静帧和代码动画，做一支 20 秒的 4K 城市宣传片。

| **《一盏杭州》** | **《一盏成都》** |
| :---: | :---: |
| [![杭州宣传片动态预览，西湖晨雾、钱江灯光秀与一盏龙井](showcase/hangzhou.webp)](https://github.com/Ulricauu/wu-city-film/raw/refs/heads/demo-videos/showcase/hangzhou-4k.mp4) | [![成都宣传片动态预览，雪山、大熊猫与盖碗茉莉花茶](showcase/chengdu.webp)](https://github.com/Ulricauu/wu-city-film/raw/refs/heads/demo-videos/showcase/chengdu-4k.mp4) |
| [下载杭州 · 4K 有声 MP4](https://github.com/Ulricauu/wu-city-film/raw/refs/heads/demo-videos/showcase/hangzhou-4k.mp4) | [下载成都 · 4K 有声 MP4](https://github.com/Ulricauu/wu-city-film/raw/refs/heads/demo-videos/showcase/chengdu-4k.mp4) |

试着盯住画面中间那条弧线。杭州的拱宸桥接上了钱江新城的“大金球”，成都的雪山掠过都江堰，接到大熊猫毛茸茸的额头。两支片子在相同的 37 个切点换景，最后一滴水同时落进茶盏。

上方动图静音循环，保留全部镜头和切点。有声版沿用两条成片的画面，配乐由[开源版代码](scripts/soundtrack.py)合成。

## 试一座城市

```text
$wu-city-film 成都
```

**38 镜 · 502 帧 · 3840 × 2160 · 25 fps**

## 谁来完成哪些步骤

| 阶段 | 执行方式 |
| --- | --- |
| 调研与分镜 | Codex 联网核对地标、食材、工艺和事件，逐镜记录来源 |
| 画面 | 图片工具单独生成 38 张 16∶9 静帧，逐张检查轮廓与字幕空间 |
| 合成 | Python、OpenCV、PyAV 和 FFmpeg 计算运镜、薄雾、水波、灯光、水滴、字幕和配乐 |
| 交付 | 横屏 MP4、逐帧对照网页、剪映草稿、SRT、原图与提示词、两版封面和发布文案 |

联网调研、调用图片工具及目检由具备相应能力的会话完成。Python 脚本在本地管理素材和渲染，不调用视频生成模型。静帧分辨率取决于图片工具，成片在 4K 画布上合成。生成图片会消耗相应服务的额度。

## 提示缺少 OPENAI_API_KEY 怎么办

**先保留任务目录，不用发送密钥。** 本地脚本和 Codex 内置生图工具都无需自行配置这个变量。[OpenAI 生图说明](https://github.com/openai/skills/blob/main/skills/.system/imagegen/SKILL.md)把内置工具和需要密钥的独立 API 脚本分开说明。当前会话是否有内置生图权限和可用额度，需要在客户端确认。其他客户端也需要能生成并保存独立图片，或提供已有的合法素材。

1. 更新原来的技能目录。用 Git 克隆的用户可在该目录执行 `git pull --ff-only`。使用压缩包的用户可[下载最新版](https://github.com/Ulricauu/wu-city-film/archive/refs/heads/main.zip)，备份后更新同名技能文件，保留现有环境和项目。无需重新安装依赖。
2. 在原项目打开新会话，替换下面的城市和目录。请选包含 `.city-film.json` 与 `brief.json` 的原任务目录。

```text
$wu-city-film 继续《一盏南宁》，原任务目录为「填写原任务路径」。先查进度并补齐调研。用当前会话内置生图工具，仅补缺图，不切换到 API。如果工具不可用，请保存待补镜号和提示词。
```

3. 新增的 `status --job` 可只读检查分镜和静帧。调研通过后，`prompts` 会导出 `image-tasks.json`。已有图片可按 `01.png` 到 `38.png` 命名，使用 `ingest --folder` 分批补齐。详见[续做和导入步骤](references/run.md#resume)。

## 安装

需要 Python 3.11 或更高版本、FFmpeg 命令行、可显示简体中文的字体和带网页搜索、图片生成能力的 Codex。下面的命令将仓库放进 [Codex 个人技能目录](https://learn.chatgpt.com/docs/build-skills)。如果已安装同名技能，先保留原目录，避免两份同时启用。

下面只克隆主分支，跳过单独存放的演示视频。

Windows PowerShell

```powershell
$skill = Join-Path $HOME '.agents\skills\wu-city-film'
git clone --single-branch --depth 1 https://github.com/Ulricauu/wu-city-film.git $skill
python -m venv "$skill\.venv"
$py = Join-Path $skill '.venv\Scripts\python.exe'
& $py -m pip install -r "$skill\requirements.txt"
& $py -B "$skill\scripts\city.py" doctor
```

macOS 或 Linux

```sh
skill="$HOME/.agents/skills/wu-city-film"
git clone --single-branch --depth 1 https://github.com/Ulricauu/wu-city-film.git "$skill"
python3 -m venv "$skill/.venv"
"$skill/.venv/bin/python" -m pip install -r "$skill/requirements.txt"
"$skill/.venv/bin/python" -B "$skill/scripts/city.py" doctor
```

`doctor` 会检查运行依赖、时间线、编码器和字体。找不到 FFmpeg 时，把 `FFMPEG_BIN` 设为其可执行文件的绝对路径。中文字体可用 `WU_CITY_FONT` 指定本机宋体或思源宋体文件。Python 包不包含 FFmpeg 命令行和字体。脚本不会自动安装它们。

## 开始制作

在可写的项目文件夹打开新的 Codex 会话。除了城市名，还可以指定取材范围或片名。

```text
$wu-city-film 杭州富阳，重点拍富春江、元书纸和安顶云雾茶，片名用「一盏富阳」。
```

想先检查模板，可从任意项目目录运行 `python -B <技能目录>/scripts/city.py init 成都`。用上面安装依赖的解释器替换 `python`。这一步不消耗图片额度。查看输出的 `JOB`，打开其中的 `video_clips/shots.jpg` 和 `sound/music.m4a` 即可预览构图和试听配乐。

* [执行与恢复说明](references/run.md) 包含手动命令、素材映射、音乐格式和断点恢复方法。
* [分镜与构图说明](references/selection.md) 列出了各段题材、弧顶位置、光效与来源字段。
* [剪映草稿说明](assets/draft/使用说明.txt) 介绍分轨和迁移。草稿保存在项目中，不注册到剪映首页。不同版本的兼容性需要在客户端核对。

## 音画与授权范围

剪辑节奏和轮廓构思参考 [Paidax 的潮汕短片](https://x.com/xin_pai88825/status/2131961768876691662)。仓库保留镜头时码、构图描述和帧差测量值，不分发该视频、截图、原混音或字体。默认使用本地代码合成的配乐和构图示意图，无须下载参考片。也可以在初始化时通过 `--audio` 与 `--guide` 传入有权使用的本地文件。参考图只供对照。

成片含 20.080 秒画面，配乐长 20.096 秒。逐帧对照页可用方向键前后查看，按空格播放，按 G 查看轮廓线。校验会核对每个切点、字幕淡入和项目配乐在封装前后的数据。创作画面包含艺术化处理，发布前请复核地标、事实、所用素材及音乐授权。

项目采用 [MIT 许可证](LICENSE)。第三方依赖及自行提供的素材各自适用其许可。工作目录可能包含绝对路径和个人画面，请只分享你确认可公开的交付文件。
