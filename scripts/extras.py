"""Prepare local covers, supplied platform copy and the city stills archive."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from uuid import uuid4
from pathlib import Path

SIZES = {"3x4": (1080, 1440), "4x3": (1440, 1080)}
PLATFORMS = (("douyin", "抖音", 30), ("xiaohongshu", "小红书", 20))
COVERS, COPY = "06_封面", "07_发布/抖音与小红书发布文案.txt"


def local(root, name):
    path = Path(name)
    if path.is_absolute() or not (root / path).resolve().is_relative_to(root):
        raise ValueError(f"路径须位于工作目录内，收到 {name}")
    return root / path


def text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} 不能为空")
    return value


def component(value):
    # The archive also needs to extract cleanly on Windows.
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", text(value, "名称")).strip().rstrip(".") or "_"


def platform_copy(spec):
    parts, counts = [], {}
    for key, label, limit in PLATFORMS:
        data = spec[key]
        titles = data["titles"]
        if not isinstance(titles, list) or not titles:
            raise ValueError(f"{label} 至少需要一条标题")
        lines = [label, ""]
        counts[key] = []
        for i, title in enumerate(titles):
            tag = ("标题" if len(titles) == 1 else "推荐标题") if i == 0 else f"备选标题 {i}"
            text(title, f"{label}{tag}")
            length = len(title)  # Include every space, punctuation mark and Latin character.
            if len(title.splitlines(keepends=True)) != 1 or "\n" in title or "\r" in title:
                raise ValueError(f"{label}{tag} 需要放在一行")
            if length > limit:
                raise ValueError(f"{label}{tag} 实测 {length} 字，上限 {limit} 字，请缩短后再运行")
            counts[key].append(length)
            lines += [f"{tag}（实测 {length} 字，上限 {limit} 字）", title, ""]
        lines += ["发布文案", text(data["body"], f"{label}正文")]
        parts.append("\n".join(lines))
    return "\n\n\n".join(parts) + "\n", counts


def archive_entries(job, shots):
    if len(shots) != 38:
        raise ValueError(f"需要 38 镜，当前有 {len(shots)} 镜")
    entries = []
    for expected, shot in enumerate(sorted(shots, key=lambda s: int(s["id"])), 1):
        if int(shot["id"]) != expected:
            raise ValueError(f"镜号应从 1 到 38 且无重复，请核对第 {expected} 镜")
        stem = f"{expected:02d} {component(shot['name'])}"
        image = local(job, shot["image"])
        prompt = local(job, image.relative_to(job).with_name("prompt.txt"))
        if not image.is_file() or image.stat().st_size == 0:
            raise ValueError(f"缺少第 {expected} 镜原图 {image}")
        text(prompt.read_text(encoding="utf-8-sig"), str(prompt))
        entries.extend([(image, f"原图/{stem}{image.suffix}"), (prompt, f"提示词/{stem}.txt")])
    return entries


def png_size(path):
    with path.open("rb") as file:
        header = file.read(24)
    if len(header) != 24 or header[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
        raise ValueError(f"需要 PNG 图片 {path}")
    size = struct.unpack(">II", header[16:24])
    if 0 in size:
        raise ValueError(f"图片尺寸无效 {path}")
    return size


def resize(source, target, size, ffmpeg, preserve):
    w, h = size
    a, b = png_size(source)
    filters = []
    if preserve:
        # Fit the full cover. Extend edge pixels into rounding gaps without cropping any text.
        scale = min(w/a, h/b)
        width, height = max(1, round(a*scale)), max(1, round(b*scale))
    else:
        width, height = w, h
    filters.append(f"scale={width}:{height}:flags=lanczos")
    if (width, height) != size:
        dx, dy = w-width, h-height
        filters.extend(["format=gbrp", f"pad={w}:{h}:{dx//2}:{dy//2}",
                        f"fillborders={dx//2}:{dx-dx//2}:{dy//2}:{dy-dy//2}:mode=smear"])
    filters.append("setsar=1")
    cmd = [ffmpeg, "-nostdin", "-v", "error", "-xerror", "-i", str(source),
           "-vf", ",".join(filters), "-frames:v", "1", "-pix_fmt", "rgb24", str(target)]
    proc = subprocess.run(cmd, stderr=subprocess.PIPE)
    if proc.returncode:
        raise ValueError(f"FFmpeg 处理 {source.name} 失败。{proc.stderr.decode('utf-8', 'replace').strip()}")
    if png_size(target) != size:
        raise ValueError(f"输出尺寸不符 {target.name}")
    return [width, height]


def build(job, ffmpeg):
    job = job.expanduser().resolve(strict=True)
    recipe, spec = (json.loads(local(job, name).read_text(encoding="utf-8-sig"))
                    for name in ("recipe.json", "publish.json"))
    body, counts = platform_copy(spec)
    captions = spec["cover_text"]
    if not isinstance(captions, list) or not captions:
        raise ValueError("cover_text 应为非空的封面文字列表")
    for caption in captions:
        text(caption, "封面文字")
    entries = archive_entries(job, recipe["shots"])
    archive = f"{component(recipe['city'])}38镜原图与提示词.zip"
    originals = {}
    for tag, (w, h) in SIZES.items():
        orig = local(job, f"{COVERS}/original-{tag}.png")
        prompt = local(job, f"{COVERS}/prompt-{tag}.txt")
        text(prompt.read_text(encoding="utf-8-sig"), str(prompt))
        a, b = png_size(orig)
        if (w-h)*(a-b) <= 0:
            raise ValueError(f"{orig.name} 为 {a}×{b}，请检查 {tag} 构图方向")
        originals[tag] = (orig, prompt)
    binary = shutil.which(str(ffmpeg or os.getenv("FFMPEG_BIN") or os.getenv("FFMPEG_PATH") or "ffmpeg"))
    if not binary:
        raise ValueError("找不到 FFmpeg，请用 --ffmpeg 指定已有的可执行文件")
    summary = {"title_counts": counts, "covers": {}, "copy": COPY, "archive": archive}
    # Stage all outputs first. Leave existing deliverables untouched on validation or encode failure.
    with tempfile.TemporaryDirectory(prefix=".extras-", dir=job) as directory:
        stage = Path(directory)
        folder = stage / COVERS
        folder.mkdir()
        for tag, (w, h) in SIZES.items():
            orig, prompt = originals[tag]
            full = folder / f"cover-v1-{tag}.png"
            thumb = folder / f"thumbnail-v1-{tag}-200.png"
            fitted = resize(orig, full, (w, h), binary, True)
            resize(full, thumb, (200, round(200*h/w)), binary, False)
            files = {p.name: png_size(p) for p in (orig, full, thumb)}
            meta = {"city": recipe["city"], "title": recipe["title"], "text": captions,
                    "prompt": prompt.name, "files": files, "tool": "FFmpeg",
                    "edge_extension_px": [w-fitted[0], h-fitted[1]],
                    "review": "尺寸已核对。请在缩略图上检查文字、主体与裁切。"}
            (folder/f"meta-{tag}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
            summary["covers"][tag] = files
        (stage/COPY).parent.mkdir()
        (stage/COPY).write_text(body, encoding="utf-8-sig")
        with zipfile.ZipFile(stage/archive, "x", compression=zipfile.ZIP_STORED) as out:
            for source, name in entries:
                out.write(source, name)
        with zipfile.ZipFile(stage/archive) as z:
            if z.namelist() != [name for _, name in entries] or z.testzip() is not None:
                raise ValueError("原图与提示词压缩包校验失败")
            summary["entries"] = len(z.namelist())
        destinations = [(p, local(job, p.relative_to(stage))) for p in stage.rglob("*") if p.is_file()]
        for p, dest in destinations:
            dest.parent.mkdir(parents=True, exist_ok=True)
            # Create the published file in the destination folder to inherit its permissions.
            staged = dest.with_name(f".{dest.name}.{uuid4().hex}.tmp")
            try:
                shutil.copyfile(p, staged)
                staged.replace(dest)
            finally:
                staged.unlink(missing_ok=True)
    return summary


def main():
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty() and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="核对双平台标题、生成封面尺寸与缩略图，并打包 38 镜原图及提示词。")
    parser.add_argument("--job", type=Path, required=True, help="含 recipe.json 和 publish.json 的项目目录")
    parser.add_argument("--ffmpeg", help="已有 FFmpeg 可执行文件路径，默认查找 FFMPEG_BIN、FFMPEG_PATH 和 PATH")
    args = parser.parse_args()
    try:
        print(json.dumps(build(args.job, args.ffmpeg), ensure_ascii=False))
    except (KeyError, TypeError, OSError, ValueError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"准备发布材料失败。{exc}\n")


if __name__ == "__main__":
    main()
