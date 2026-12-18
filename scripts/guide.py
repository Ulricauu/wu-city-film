"""Render the composition diagrams used by the local frame viewer.

These diagrams use the timeline and the same normalized arc as scene.py.
They are review aids only. No image from video_clips enters the render.
"""

from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


BG, FIELD, FILL = "#101717", "#132022", "#1c3636"
INK, MUTED, MINT, GOLD = "#f6f5e9", "#a4c2bf", "#9cebd2", "#ffd28b"
GROUPS = ((3, "自然风物"), (6, "日常器物"), (14, "地方风味"), (18, "手工技艺"),
          (24, "城市地标"), (28, "节庆盛事"), (31, "风物回环"), (37, "饮品工序"),
          (38, "水滴入盏"))


def _diagram():
    """Draw the fixed arc at 3x for smooth lines, then reuse it across frames."""
    image = Image.new("RGB", (1920, 1080), FIELD)
    draw = ImageDraw.Draw(image)
    for i in range(3):
        y = 524 + 34*i
        points = [(x, round(y + 110*(x/960-1)**2)) for x in range(1921)]
        draw.polygon(points + [(1920, 1080), (0, 1080)], fill=FILL)
        draw.line(points, fill=(MINT, "#39605a", "#2f524e")[i], width=6 if not i else 3)
    for x in (240, 480, 960, 1440, 1680):
        for y in range(204, 826, 24):
            draw.line((x, y, x, y+9), fill="#395450", width=3)
    draw.rectangle((0, 0, 1920, 168), fill=BG)
    draw.rectangle((0, 840, 1920, 1080), fill=BG)
    draw.ellipse((945, 509, 975, 539), fill=GOLD, outline=BG, width=4)
    return image.resize((640, 360), Image.Resampling.LANCZOS)


def _water(draw, frame):
    # Project the impact point (460, 321) on water.py's 768 x 432 plane.
    x, y = 383, 268
    if 405 <= frame < 413:
        u = frame - 405
        cy = max(0, round((-24 + 34.1*u + 1.23*u*u)*5/6))
        draw.ellipse((x-6, cy-10, x+6, cy+10), fill=GOLD)
    if frame >= 413:
        r = min(92, 10 + 3*(frame-413))
        draw.ellipse((x-r, y-r//9, x+r, y+r//9), outline=MINT, width=2)
    draw.ellipse((x-3, y-3, x+3, y+3), fill=GOLD)


def build(font, timeline):
    """Write 502 numbered 16:9 JPEGs and a printable 38-shot index in the job."""
    shots = timeline["shots"]
    fps, total = timeline["fps"], timeline["total_frames"]
    if (len(shots), fps, total, shots[-1]["start"]) != (38, 25, 502, 400):
        raise ValueError("构图示意要求 38 镜、25 fps、502 帧，末镜从第 400 帧开始")
    folder = Path("video_clips")
    folder.mkdir(exist_ok=True)
    base = _diagram()
    index = Image.new("RGB", (1470, 2160), "#071011")

    @lru_cache(maxsize=12)
    def face(size):
        return ImageFont.truetype(str(font), size)

    def mark(draw, x, y, text, size=16, color=INK, anchor="lm"):
        draw.text((x, y), text, font=face(size), fill=color, anchor=anchor)

    head = ImageDraw.Draw(index)
    mark(head, 25, 45, "构图示意   /   38 镜索引", 32)
    mark(head, 1445, 45, "25 fps   /   502 帧   /   20.08 秒", 23, MINT, "rm")
    mark(head, 751, 1988, "弧顶居中，按画高 48.5% 对齐", 24, MINT)
    mark(head, 751, 2030, "第 405 帧入滴，413 帧触水", 22, INK)
    mark(head, 751, 2072, "第 417 帧显字，425 帧全显", 22, INK)
    mark(head, 25, 2130, "镜头内为构图与字幕位置示意。底栏色块按每镜时长排列，金线标记当前帧。", 18, MUTED)

    def track(f):
        return 24 + round(592*f/total)

    for s in shots:
        k, start, stop = s["id"], s["start"], s["end"]
        role = next(label for limit, label in GROUPS if k <= limit)
        still = base.copy()
        pen = ImageDraw.Draw(still)
        mark(pen, 24, 28, f"{k:02}", 32, GOLD)
        mark(pen, 74, 28, "构图示意  /  " + role, 17)
        mark(pen, 24, 234, "58.7%", 16, MUTED)
        mark(pen, 616, 234, "58.7%", 16, MUTED, "rm")
        mark(pen, 320, 222, "弧顶 48.5%", 16, MINT, "mm")
        mark(pen, 24, 303, f"{start:03} 至 {stop-1:03} 帧")
        mark(pen, 616, 303, f"{(stop-start)/fps:.2f} 秒", 16, INK, "rm")
        for part in shots:
            color = MINT if part["id"] == k else "#435557"
            pen.rectangle((track(part["start"]), 328, track(part["end"])-2, 336), color)

        for f in range(start, stop):
            frame = still.copy()
            draw = ImageDraw.Draw(frame)
            mark(draw, 616, 28, f"F {f:03}   /   {f/fps:05.2f} s", 18, MINT, "rm")
            label = s["reference"]
            if k == 38:
                _water(draw, f)
                alpha = max(0, min(1, (f-416)/9))
                if alpha:
                    title = Image.new("RGBA", frame.size)
                    mark(ImageDraw.Draw(title), 320, 143, label, 28, (246,245,233,round(255*alpha)), "mm")
                    frame.paste(title, mask=title)
                state = "等待入滴" if f < 405 else "水滴入画" if f < 413 else "触水扩散" if f < 417 else "片名淡入" if f < 425 else "片名全显"
            else:
                mark(draw, 320, 148, label, 22, INK, "mm")
                state = "缓推" if s["rate"] else "定机位"
            mark(draw, 320, 303, state, 16, GOLD, "mm")
            x = track(f)
            draw.rectangle((x, 324, x+1, 340), GOLD)
            frame.save(folder / f"{f:03}.jpg", quality=90, subsampling=0)
            if f == (425 if k == 38 else start):
                xy = (23 + 358*((k-1) % 4), 85 + 203*((k-1)//4))
                index.paste(frame.resize((350, 197), Image.Resampling.LANCZOS), xy)
    index.save(folder / "shots.jpg", quality=94, subsampling=0)
