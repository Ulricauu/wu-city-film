# 执行参考

所有命令都由当前代理运行。示例采用 PowerShell，其他环境使用对应的 Python 与路径。技能目录可从本次 SKILL.md 的父目录取得。工作目录指向项目根，输出落在 work 下，自动按日期和城市增加序号，不可覆盖原作。

~~~powershell
$env:PYTHONUTF8 = '1'
$skill = Join-Path $HOME '.agents\skills\wu-city-film'
$tool = Join-Path $skill 'scripts\city.py'
$py = Join-Path $skill '.venv\Scripts\python.exe'
& $py -B $tool doctor
& $py -B $tool init '成都'
~~~

如从其他目录调用，按实际路径替换 $skill 和 $py。macOS 与 Linux 的虚拟环境解释器通常在 .venv/bin/python。只处理本次创建或用户指定续做的项目和可信文件，避免运行他人提供的工作目录内的脚本。

### 可选音乐和参考画面

默认 init 用 NumPy 合成一段按镜号编排的原创配乐，用代码绘制 502 帧构图示意和 38 镜索引。它不读取、下载或分发参考片。仅当用户自备可使用的文件时，可在初始化命令上增加下面一个或两个参数。参数可以独立使用。

~~~powershell
& $py -B $tool init '成都' --audio 'E:\media\music.m4a' --guide 'E:\media\reference.mp4'
~~~

* --audio 接收一条时长 20.096 秒、48 kHz、双声道 AAC 的 M4A。先核实使用权和起点。脚本会复制到 JOB 的 sound/music.m4a，封装时保持音频数据和时间戳。选择自备音乐时请使节拍与模板相配，镜头切点仍固定。
* --guide 接收从零时刻开始、25 fps、502 帧的本地横屏视频，仅提取低清预览供对照。时码表中的参考内容、帧差与音乐分析数据始终来自原模板，换参考画面或音乐不会重新分析时码。
* 分发作品时区分程序生成配乐和自行提供的音乐，标明实际来源。只交付有使用权的媒体。对照网页会读取本地预览文件和配乐。

<a id="resume"></a>
## 继续已有任务

仅新任务使用上方的 `init`。续做时把原任务目录的绝对路径绑定为 `$job`，运行下方只读检查。任务目录包含 `.city-film.json` 和 `brief.json`。核对输出的城市和路径，多份目录并存时保留原件，避免把空任务当作进度最多的任务。

~~~powershell
& $py -B $tool status --job $job
~~~

* 旧项目的 `status` 和 `prompts` 仅需 Python 3.11+ 标准库。自动化可用 `status --job <JOB> --json` 读取 `next_step`。退出码为 0 表示检查成功。按 `brief`、`prompts`、`ingest`、`preview` 或 `verify` 分别处理调研、提示词、补图、预览或已有成片复验。
* 调研或分镜未完成时，先联网核实缺项，补齐原 `brief.json`。未校验的图片暂时保留。修正问题后再运行 `prompts`。状态报告只检查文件和记录，事实核对及画面质量由当前代理负责。
* 提示词有变化时先执行 `prompts`，再按新清单补缺。核对 `material` 各镜目录和先前的工具输出，已生成但未归档的图片优先匹配导入。不要因旧的阻塞记录反复检查系统密钥。
* Codex 内置 `image_gen` 可以在无需自行设置 `OPENAI_API_KEY` 的情况下工作。独立 `image_gen.py` 属于另一种调用方式，仅在用户明确选择时才考虑，见 [OpenAI 生图说明](https://github.com/openai/skills/blob/main/skills/.system/imagegen/SKILL.md)。其他客户端核对本次会话实际提供的工具和权限，不推断账号状态。禁止在聊天、命令输出、分镜或任务记录中收集凭据。
* 若当前工具不可用、调用受限或无法保存图片，记录实际提示和已完成镜号。保留已生成的素材，只补缺图。可在有内置生图的会话继续原任务，或按下文导入授权素材。严禁悄悄改用付费服务。

## 导出并归档静帧

把输出的 JOB 绝对路径绑定为 $job。完成调研后更新 "$job\brief.json"，然后执行下列命令。每条命令成功后再执行依赖它的下一条。

~~~powershell
& $py -B $tool prompts --job $job
~~~

此步骤刷新各镜 `material/fragmentNN/prompt.txt` 和 JOB 下的 `image-tasks.json`。其中 `pending` 仅包含待补的镜号、文件名、名称和完整提示词。每批成功导入后都会刷新。不要使用旧清单推断当前进度。

**已有编号图片**可直接从可信目录导入。按 `01.png` 至 `38.png` 命名，允许部分导入。只读取该目录第一层符合规则的文件，跳过仍有效的镜头。请先核实每张图片确实对应本次城市和最新分镜。替换有效图可单独使用映射文件。

~~~powershell
& $py -B $tool ingest --job $job --folder 'E:\media\stills'
~~~

**使用会话生图**时，按清单逐镜独立调用，首张成功归档后再分批。参考索引图只供理解构图。把每批工具返回的 PNG 绝对路径按实际镜号写入 JOB 内的 map.json，例如 `{"1":"E:/media/a.png","2":"E:/media/b.png"}`。切勿按异步完成顺序猜测镜号。使用接近 16:9、至少 1280×720 的 PNG，按原始尺寸报告清晰度。

~~~powershell
& $py -B $tool ingest --job $job --map "$job\map.json"
~~~

两种导入方式按实际素材任选。复查 `status`，有 38 张有效静帧后执行预览。

~~~powershell
& $py -B $tool preview --job $job
~~~

preview 会列出需目检的镜头，按 selection.md 检查。改了 subject、contour 或 rigid 后重跑 prompts，按返回的镜号补图。ingest 自动保留被替换的旧图版本。仅调整 crest、sag、crop、fx、ink、waterline 或字幕后，重跑 preview 即可。

~~~powershell
& $py -B $tool make --job $job
~~~

make 依次生成 38 个独立片段和无字主轨、输出带字 4K MP4、校验画面与音频、生成离线逐帧对照页和剪映草稿。等待所有进程结束，检查退出码及真实文件。发布物料可在等待渲染时并行准备，最后核对成片。

## 封面与发布

每版封面独立构图，使用同一文案、主体、画风，优先按 wu-impact-cover 的真实参考图处理。若当前环境无该技能，使用内置图片工具制作同一城市主视觉的漫画冲击风封面，以深梅紫、亮玫红、奶油白、暖黄和清晰大字为主。封面使用标题、短钩子和可选的「38镜」，竖版上下布局，横版左右布局。保留 06_封面/original-3x4.png、original-4x3.png 与同目录 prompt-3x4.txt、prompt-4x3.txt。禁止一个画幅直接裁成另一个画幅。

覆盖 JOB 里预置的 publish.json。下面给出字段结构，成稿应使用新城市内容。抖音标题上限 30 字，小红书 20 字，标点、数字、字母和所有空格均计入。第一项为推荐标题，后续可写备选。两平台分别撰写，注明 AI 创作和实际配乐来源，提示公开使用需另行核对授权。不要发送或发布。

~~~json
{"cover_text":["城市名","短钩子","38镜"],"douyin":{"titles":["抖音标题"],"body":"抖音完整文案"},"xiaohongshu":{"titles":["小红书标题"],"body":"小红书完整文案"}}
~~~

~~~powershell
& $py -B $tool extras --job $job
~~~

核查 06_封面 中 1080×1440、1440×1080 的两版成品和两张 200 像素宽缩略图。检查 07_发布/抖音与小红书发布文案.txt 及按镜号整理的 76 项原图与提示词 ZIP。

## 检查与恢复

* doctor 检查 Python 3.11+、PyAV 的 libx264、OpenCV、NumPy、Pillow、已有 FFmpeg 和可用中文字体。FFMPEG_BIN 和 WU_CITY_FONT 可指定既有文件的绝对路径。优先复用已装环境。若必须安装任何组件，先说明用途、下载量、磁盘占用并取得当次明确同意。
* 生成中断按[继续已有任务](#resume)恢复。不要上传项目目录或拿别的城市画面顶替。
* 若在生成 MP4 前中断，重跑 make。仅复用源图、镜头参数、渲染代码及结果校验均一致的片段。已存在成片时运行 verify --job $job，重做剪映草稿或复验时运行 draft --job $job。若只需要重做发布物料就执行 extras。
* 已有成片需要改版时，用 init 创建新的 JOB。复制原 brief、已取材的来源与仍有效的提示词和静帧目录，先执行 prompts 核对，保留原片供追溯。若只是修正数据，不要无谓重出 38 张图。新版本可复制原 production/parts 缓存，脚本会验证内容。
* 校验要求 502 个时间戳、37 个切点、项目配乐与成片的 AAC 包数量、包内容、每包时间戳、解码采样及 416 至 425 帧的片名淡入。帧差阈值用于检出难以分辨的切换。若有漏检，查 production/render_frames.json 和临界帧，检查相邻画面的色彩与材质，修正问题后重新验证。切忌通过移动切点、改变音乐、删除检测条件让结果通过。
* 逐帧对照.html 引用同级 video_clips、review 和 sound。左侧为构图示意或自备参考预览，右侧由新成片逐帧反解。逐镜拆解.md、逐帧拆解.csv、research/取材记录.md 可供复查。剪映工程和使用说明在 jianying_draft 下，主轨可按镜剪辑，字幕为透明图层，另有 SRT。文件检查和剪映客户端实测应区分说明。
