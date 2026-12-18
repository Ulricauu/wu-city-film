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

如从其他目录调用，按实际路径替换 $skill 和 $py。macOS 与 Linux 的虚拟环境解释器通常在 .venv/bin/python。只处理本次创建的项目和可信文件，避免运行他人提供的工作目录内的脚本。

### 可选音乐和参考画面

默认 init 用 NumPy 合成一段按镜号编排的原创配乐，用代码绘制 502 帧构图示意和 38 镜索引。它不读取、下载或分发参考片。仅当用户自备可使用的文件时，可在初始化命令上增加下面一个或两个参数。参数可以独立使用。

~~~powershell
& $py -B $tool init '成都' --audio 'E:\media\music.m4a' --guide 'E:\media\reference.mp4'
~~~

* --audio 接收一条时长 20.096 秒、48 kHz、双声道 AAC 的 M4A。先核实使用权和起点。脚本会复制到 JOB 的 sound/music.m4a，封装时保持音频数据和时间戳。选择自备音乐时请使节拍与模板相配，镜头切点仍固定。
* --guide 接收从零时刻开始、25 fps、502 帧的本地横屏视频，仅提取低清预览供对照。时码表中的参考内容、帧差与音乐分析数据始终来自原模板，换参考画面或音乐不会重新分析时码。
* 分发作品时区分程序生成配乐和自行提供的音乐，标明实际来源。只交付有使用权的媒体。对照网页会读取本地预览文件和配乐。

把输出的 JOB 绝对路径绑定为 $job。调研后用文件工具写入 "$job\brief.json"，然后执行下列命令。每条命令成功后再执行依赖它的下一条。交互过程中主动继续，省去例行确认。

~~~powershell
& $py -B $tool prompts --job $job
~~~

读取每个 material/fragmentNN/prompt.txt 的完整提示词。使用内置图片生成工具每镜单独调用，适量并发。参考索引图仅供理解构图，避免作为多格拼图输入。把每一批工具实际生成的 PNG 绝对路径按镜号写入 JOB 内的 map.json。例子 {"1":"E:/media/实际文件名.png","2":"E:/media/另一张.png"}。可每批替换 map.json。按工具返回值对应镜号，异步完成顺序不代表镜号。图片至少 1280×720，使用工具可提供的高分辨率。不要谎称插值图为原生 4K。

~~~powershell
& $py -B $tool ingest --job $job --map "$job\map.json"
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
* 若工具暂时失败，先保存已完成的资料和静帧。用原 JOB 执行 prompts 可得到未完成镜号。不要发起收费服务、外部上传或未经许可的安装。缺生成能力时明确说明剩余工作，不拿别的城市画面顶替。
* 若在生成 MP4 前中断，重跑 make。仅复用源图、镜头参数、渲染代码及结果校验均一致的片段。已存在成片时运行 verify --job $job，重做剪映草稿或复验时运行 draft --job $job。若只需要重做发布物料就执行 extras。
* 已有成片需要改版时，用 init 创建新的 JOB。复制原 brief、已取材的来源与仍有效的提示词和静帧目录，先执行 prompts 核对，保留原片供追溯。若只是修正数据，不要无谓重出 38 张图。新版本可复制原 production/parts 缓存，脚本会验证内容。
* 校验要求 502 个时间戳、37 个切点、项目配乐与成片的 AAC 包数量、包内容、每包时间戳、解码采样及 416 至 425 帧的片名淡入。帧差阈值用于检出难以分辨的切换。若有漏检，查 production/render_frames.json 和临界帧，检查相邻画面的色彩与材质，修正问题后重新验证。切忌通过移动切点、改变音乐、删除检测条件让结果通过。
* 逐帧对照.html 引用同级 video_clips、review 和 sound。左侧为构图示意或自备参考预览，右侧由新成片逐帧反解。逐镜拆解.md、逐帧拆解.csv、research/取材记录.md 可供复查。剪映工程和使用说明在 jianying_draft 下，主轨可按镜剪辑，字幕为透明图层，另有 SRT。文件检查和剪映客户端实测应区分说明。
