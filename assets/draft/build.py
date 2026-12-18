"""Build a self-contained local Jianying draft. Does not access the native library.

Run with no arguments for ../recipe.json. --check verifies a previously created
draft against its packaged media. --relink V2 creates a fresh local copy after
moving the whole jianying_draft folder. --version V2 builds another edition
from the original recipe. Times are frame indices with exclusive ends.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path, PureWindowsPath
import re
import shutil
import sys
import tempfile
import time
import uuid
import wave

import av
from PIL import Image, ImageOps


BASE = Path(__file__).resolve().parent
PHOTO_US = 10_800_000_000


def require(ok, error):
    if not ok:
        raise ValueError(str(error))


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, data):
    require(path.resolve().is_relative_to(BASE), path)
    with path.open("x", encoding="utf-8") as output:
        json.dump(data, output, ensure_ascii=False, indent=2 if path.name in ("draft_check.json", "timeline.json") else None)


def uid():
    return str(uuid.uuid4()).upper()


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def safe_name(value):
    """Validate a single portable directory component before using it."""
    require(isinstance(value, str) and value and value == value.strip()
            and not value.endswith(".") and not re.search(r'[<>:"/\\|?*\x00-\x1f]', value),
            "名称须为有效的单层文件夹名")
    device = value.partition(".")[0].rstrip().upper()
    require(device not in {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
            and not re.fullmatch(r"(COM|LPT)[1-9¹²³]", device), "名称与系统保留名冲突")
    require(len(value.encode("utf-16-le")) <= 510, "文件夹名过长")
    return value


def project_name(recipe):
    for key in ("city", "title", "draft_name"):
        value = recipe.get(key)
        require(isinstance(value, str) and value.strip(), f"配方缺少有效的 {key}")
    name = safe_name(recipe["draft_name"])
    require(name.casefold() not in {"editions", "root_meta_info.json", "schema.json", "build.py"},
            "草稿名与模板保留文件冲突")
    return name


def indexed_folder(root):
    """Use only the local index's basename. Moved packages still contain old paths."""
    index = read(local(root, "root_meta_info.json"))
    require(index["draft_ids"] == len(index["all_draft_store"]) == 1, "独立草稿索引无效")
    folder = root / safe_name(index["all_draft_store"][0]["draft_name"])
    require(folder.is_dir() and folder.resolve() == folder, "未找到本地草稿文件夹")
    return folder


def local(folder, rel):
    require(isinstance(rel, str) and rel and not PureWindowsPath(rel).anchor, "需提供相对路径")
    for part in PureWindowsPath(rel).parts:
        safe_name(part)
    path = (folder / rel).resolve(strict=True)
    require(path.is_relative_to(folder) and path.is_file(), path)
    return path


@dataclass(frozen=True)
class Media:
    kind: str
    width: int
    height: int
    duration: int
    frames: int = 0
    sound: bool = False


@dataclass(frozen=True)
class Clip:
    rel: str
    start: int
    end: int
    offset: int = 0
    shot: str = ""
    fade: int = 0


@dataclass
class Layer:
    name: str
    role: str
    clips: list[Clip]
    visible: bool = True

    @property
    def kind(self):
        return "audio" if self.role == "audio" else "video"


class Film:
    def __init__(self, recipe):
        self.draft_name = project_name(recipe)
        self.city, self.title = recipe["city"], recipe["title"]
        self.fps = Fraction(str(recipe["fps"])).limit_denominator(1_000_000)
        self.frames = recipe["total_frames"]
        w, h = recipe["width"], recipe["height"]
        require(all(type(n) is int and n > 0 for n in (self.frames, w, h)) and self.fps > 0, "画幅、帧数或帧率无效")
        k = math.gcd(w, h)
        self.canvas = dict(width=w, height=h, ratio=f"{w//k}:{h//k}")
        self.layers = [Layer("分镜与运镜", "render", []), Layer("静帧备选", "image", [], False)]
        overlay = Layer("字幕图层", "overlay", [], not recipe.get("overlay_burned_in", False))
        shots = recipe["shots"]
        ids = set()
        cut = 0
        renders = [s.get("render") or recipe.get("render") for s in shots]
        require(all(isinstance(r, str) and r for r in renders), "缺少全片或分镜 render 相对路径")
        counts = Counter(renders)
        for item, rendered in zip(shots, renders, strict=True):
            key = str(item["id"])
            a, b = item["start"], item["end"]
            require(key and key not in ids, f"镜头编号重复 {key}")
            ids.add(key)
            require(type(a) is int and type(b) is int and cut == a < b <= self.frames, f"镜头起止不连续 {key}")
            cut = b
            label = f'{key} {item.get("name", "")}'.strip()
            shared = rendered == recipe.get("render") or counts[rendered] > 1
            first = item.get("source_start", a if shared else 0)
            require(type(first) is int and first >= 0, label)
            self.layers[0].clips.append(Clip(rendered, a, b, first, label))
            self.layers[1].clips.append(Clip(item["image"], a, b, 0, label))
            if item.get("overlay"):
                x = item.get("overlay_start", a)
                y = item.get("overlay_end", b)
                require(type(x) is int and type(y) is int and a <= x < y <= b, f"字幕超出镜头 {key}")
                fade = item.get("overlay_fade_frames", 0)
                require(type(fade) is int and 0 <= fade < y-x, f"字幕淡入必须在本镜头内完成 {key}")
                overlay.clips.append(Clip(item["overlay"], x, y, 0, label, fade))
        require(cut == self.frames, "尾帧缺失")
        if overlay.clips:
            self.layers.append(overlay)
        if recipe.get("audio"):
            self.layers.append(Layer(recipe.get("audio_name", "背景音乐"), "audio", [Clip(recipe["audio"], 0, self.frames)]))
        else:
            require(recipe.get("silent") is True, "缺少音频文件")

    def us(self, frame):
        return round(1_000_000 * frame / self.fps)

    def alpha_keys(self, clip):
        if not clip.fade:
            return []
        length = self.us(clip.start+clip.fade) - self.us(clip.start)
        points = [dict(id=uid(), curveType="Line", graphID="", left_control=dict(x=0., y=0.),
                       right_control=dict(x=0., y=0.), time_offset=offset, values=[alpha])
                  for offset,alpha in ((0,0.), (length,1.))]
        return [dict(id=uid(), material_id="", property_type="KFTypeAlpha", keyframe_list=points)]

    def inspect(self, path, role):
        if role in ("image", "overlay"):
            with Image.open(path) as im:
                im.load()
                if role == "overlay":
                    require(im.format == "PNG" and im.width * self.canvas["height"] == im.height * self.canvas["width"],
                            f"字幕图幅与工程不一致 {path}")
                    low, high = im.convert("RGBA").getchannel("A").getextrema()
                    require(low < 255 and high > 0, f"字幕图须有透明及可见区域 {path}")
                return Media("photo", im.width, im.height, PHOTO_US)
        with av.open(str(path)) as source:
            if role == "audio":
                audio = source.streams.audio[0]
                length = sum(Fraction(f.samples, f.sample_rate) for f in source.decode(audio))
                if audio.duration is not None:
                    length = min(length, audio.duration * audio.time_base)
                require(length > 0, f"音轨为空 {path}")
                return Media("music", 0, 0, round(1_000_000 * length))
            video = source.streams.video[0]
            require((video.width, video.height) == (self.canvas["width"], self.canvas["height"]), f"渲染画幅有误 {path}")
            # Check presentation order even when coded packets use B-frames.
            tb = video.time_base
            pts = sorted(p.pts for p in source.demux(video) if p.size and p.pts is not None)
            require(pts and abs(pts[0]) <= 1, f"视频起点非零 {path}")
            require(all(abs(t * tb - n / self.fps) <= max(tb, Fraction(1, 1_000_000)) for n, t in enumerate(pts)),
                    f"帧率不符或视频时间戳不连续 {path}")
            actual = video.duration * tb if video.duration is not None else len(pts) / self.fps
            require(abs(actual - len(pts) / self.fps) <= max(tb, Fraction(1, 1_000_000)), f"视频时长异常 {path}")
            return Media("video", video.width, video.height, round(actual * 1_000_000), len(pts), bool(source.streams.audio))

    def ranges(self, clip, media):
        start = self.us(clip.start)
        duration = self.us(clip.end) - start
        offset = self.us(clip.offset)
        remain = media.duration - offset
        if media.kind == "video":
            require(clip.offset + clip.end - clip.start <= media.frames, f"源视频帧数不足 {clip.rel}")
            # Separate clips can differ by 1 microsecond due to rounding.
            require(duration <= remain + 1, f"源视频时长不足 {clip.rel}")
        if media.kind == "music":
            require(duration - remain <= self.us(1), "音频短缺超过一帧，请检查音轨")
            duration = min(duration, remain)
        require(0 < min(duration, remain), f"空片段 {clip.rel}")
        return dict(start=offset, duration=min(duration, remain)), dict(start=start, duration=duration)


def package(film, source, folder):
    """Probe once per unique file, keep exactly one copy inside Resources."""
    files = {}
    known = {}
    for layer in film.layers:
        for clip in layer.clips:
            if clip.rel not in files:
                path = local(source, clip.rel)
                require(path not in known, f"同一素材路径存在多种写法 {clip.rel}")
                known[path] = film.inspect(path, layer.role)
                files[clip.rel] = path
            film.ranges(clip, known[files[clip.rel]])
    for rel, path in files.items():
        out = folder / "Resources" / rel
        require(out.resolve().is_relative_to(folder / "Resources") and not out.exists(), out)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, out)
        require(path.stat().st_size == out.stat().st_size, f"复制不完整 {rel}")
    return {rel: known[p] for rel, p in files.items()}


def assemble(root, folder, film, inventory):
    src, meta = read(BASE / "schema.json")
    now = time.time_ns() // 1000
    stamp = now // 1_000_000
    doc = dict(src, id=uid(), name=folder.name, fps=float(film.fps), canvas_config=film.canvas, create_time=stamp,
               update_time=stamp, duration=film.us(film.frames), tracks=[], materials={k: [] for k in src["materials"]})
    bins = {m["type"]: m["value"] for m in meta["draft_materials"]}
    seeds = {key: items.pop() for key, items in bins.items() if items}
    total = 0
    media_ids = {}
    for i, layer in enumerate(film.layers):
        template = next(t for t in src["tracks"] if t["type"] == layer.kind)
        track = dict(template, id=uid(), name=layer.name, is_default_name=False, segments=[])
        doc["tracks"].append(track)
        group, slot = ("audios", 1) if layer.kind == "audio" else ("videos", 0)
        for clip in layer.clips:
            path = local(folder / "Resources", clip.rel)
            m = inventory[clip.rel]
            if clip.rel not in media_ids:
                total += path.stat().st_size
                material = deepcopy(src["materials"][group][0])
                material.update(id=uid(), local_material_id=uid(), duration=m.duration, path=path.as_posix())
                media_ids[clip.rel] = material["id"]
                if slot == 1:
                    material.update(name=path.name, music_id=uid())
                else:
                    material.update(type=m.kind, material_name=path.name, width=m.width, height=m.height, has_audio=m.sound)
                doc["materials"][group].append(material)
                bins[slot].append(dict(seeds[slot], id=material["local_material_id"], file_Path=path.as_posix(),
                                       metetype=m.kind, duration=m.duration, width=m.width, height=m.height, extra_info=path.name,
                                       create_time=stamp, import_time=stamp, import_time_ms=now))
            source_range, target_range = film.ranges(clip, m)
            segment = deepcopy(template["segments"][0])
            segment.update(id=uid(), material_id=media_ids[clip.rel], speed=1.0, volume=float(slot), visible=layer.visible,
                           source_timerange=source_range, target_timerange=target_range, common_keyframes=film.alpha_keys(clip),
                           extra_material_refs=[], track_render_index=i, render_index=1000 * i)
            track["segments"].append(segment)
    meta.update(draft_id=doc["id"], draft_name=folder.name, draft_root_path=root.as_posix(),
                draft_fold_path=folder.as_posix(), draft_cover=(folder/"draft_cover.jpg").as_posix(),
                draft_json_file=(folder/"draft_content.json").as_posix(), tm_duration=doc["duration"],
                tm_draft_create=now, tm_draft_modified=now, draft_timeline_materials_size=total,
                draft_timeline_materials_size_=total, draft_removable_storage_device=root.drive)
    row = {key: val for key, val in meta.items() if key != "draft_materials"}
    index = dict(draft_ids=1, all_draft_store=[row], root_path=root.as_posix())
    return doc, meta, index


def verify(root, folder):
    film = Film(read(folder / "timeline.json"))
    doc = read(folder / "draft_content.json")
    meta = read(folder / "draft_meta_info.json")
    index = read(root / "root_meta_info.json")
    require(index["draft_ids"] == len(index["all_draft_store"]) == 1, "索引数量错误")
    row = index["all_draft_store"][0]
    require(row == {k: v for k, v in meta.items() if k != "draft_materials"}, "索引与元数据不一致")
    require(row["draft_id"] == doc["id"] and row["draft_name"] == doc["name"] == folder.name, "草稿编号或名称不符")
    require(Path(index["root_path"]) == Path(row["draft_root_path"]) == root, "根索引路径错误")
    require(Path(row["draft_fold_path"]) == folder and Path(row["draft_json_file"]) == folder / "draft_content.json",
            "草稿路径错误")
    require(Path(row["draft_cover"]) == folder / "draft_cover.jpg", "草稿封面路径错误")
    with Image.open(row["draft_cover"]) as cover:
        cover.verify()
    require(doc["fps"] == float(film.fps) and doc["canvas_config"] == film.canvas and
            doc["duration"] == row["tm_duration"] == film.us(film.frames), "时间线参数错误")
    mats = [m for group in ("videos", "audios") for m in doc["materials"][group]]
    entries = [m for b in meta["draft_materials"] for m in b["value"]]
    ids = [doc["id"], *(m["id"] for m in mats+entries), *(a["music_id"] for a in doc["materials"]["audios"])]
    by_id = {m["id"]: m for m in mats}
    by_local = {m["id"]: m for m in entries}
    inventory, hashes = {}, {}
    used, linked = set(), set()
    clips = []
    fades = []
    size = 0
    for i, (track, layer) in enumerate(zip(doc["tracks"], film.layers, strict=True)):
        require((track["name"], track["type"]) == (layer.name, layer.kind), layer.name)
        ids.append(track["id"])
        for seg, clip in zip(track["segments"], layer.clips, strict=True):
            ids.append(seg["id"])
            mat = by_id[seg["material_id"]]
            entry = by_local[mat["local_material_id"]]
            used.add(mat["id"])
            linked.add(entry["id"])
            path = local(folder / "Resources", clip.rel)
            if clip.rel not in inventory:
                inventory[clip.rel] = film.inspect(path, layer.role)
                size += path.stat().st_size
                hashes[clip.rel] = digest(path)
            m = inventory[clip.rel]
            require(mat["path"] == entry["file_Path"] == path.as_posix(), path)
            require(entry["metetype"] == m.kind and entry["width"] == m.width and entry["height"] == m.height, path)
            if layer.kind == "video":
                require((mat["width"], mat["height"], mat["type"], mat["has_audio"]) ==
                        (m.width, m.height, m.kind, m.sound), path)
                require(seg["clip"]["alpha"] == 1 and seg["clip"]["scale"] == dict(x=1., y=1.) and
                        seg["clip"]["transform"] == dict(x=0., y=0.) and seg["clip"]["rotation"] == 0, path)
            require(seg["visible"] == layer.visible and seg["volume"] == float(layer.kind == "audio") and
                    seg["speed"] == 1 and not seg["reverse"] and seg["track_render_index"] == i and
                    seg["render_index"] == 1000*i, path)
            actual_src, actual_dst = seg["source_timerange"], seg["target_timerange"]
            require((actual_src, actual_dst) == film.ranges(clip, m), path)
            require(0 <= actual_src["start"] < actual_src["start"] + actual_src["duration"] <= m.duration ==
                    mat["duration"] == entry["duration"], path)
            require(0 <= actual_dst["start"] < actual_dst["start"] + actual_dst["duration"] <= doc["duration"], path)
            keys = seg["common_keyframes"]
            require(len(keys) == int(bool(clip.fade)), f"淡入关键帧组不完整 {clip.shot}")
            if clip.fade:
                block = keys[0]
                require(layer.role == "overlay" and block["property_type"] == "KFTypeAlpha", path)
                ids.append(block["id"])
                begin, end = block["keyframe_list"]
                ids.extend([begin["id"], end["id"]])
                span = film.us(clip.start+clip.fade) - film.us(clip.start)
                require(begin["time_offset"] == 0 and end["time_offset"] == span < actual_dst["duration"]
                        and begin["values"] == [0.] and end["values"] == [1.] and
                        begin["curveType"] == end["curveType"] == "Line", f"字幕淡入参数有误 {clip.shot}")
                alpha = {}
                for n in range(clip.fade+1):
                    value = (film.us(clip.start+n)-actual_dst["start"])/span
                    require(abs(value - n/clip.fade) <= 1/span, f"字幕淡入异常 {clip.shot} 第{n}帧")
                    alpha[ str(clip.start+n) ] = round(value, 9)
                fades.append(dict(shot=clip.shot, alpha_by_frame=alpha))
            clips.append(dict(track=layer.name, shot=clip.shot, source=clip.rel, frames=[clip.start,clip.end],
                              source_us=actual_src, timeline_us=actual_dst, visible=seg["visible"]))
    require(used == set(by_id) and linked == set(by_local) and len(used) == len(linked) == len(hashes), "素材关联错误")
    require(size == row["draft_timeline_materials_size"] == row["draft_timeline_materials_size_"], "素材大小有变化")
    require(len(ids) == len(set(ids)) and all(ids), "存在重复编号")
    return dict(status="verified", city=film.city, title=film.title, draft_name=folder.name,
                draft_id=doc["id"], local_index_matches=True, canvas=film.canvas,
                fps=float(film.fps), frames=film.frames, seconds=doc["duration"]/1e6,
                tracks={l.name:len(l.clips) for l in film.layers}, speed=1.0, sources_checked=len(hashes),
                media_bytes=size, opacity_fades=fades, desktop_editor_opened=False, native_library_modified=False,
                media_sha256=hashes, timeline_sha256=digest(folder / "timeline.json"), clips=clips)


def build(root, folder, recipe, source, check=False):
    require(root.resolve() == root and root.is_relative_to(BASE)
            and folder.resolve() == folder and folder.parent == root, root)
    safe_name(folder.name)
    report = folder / "draft_check.json"
    if check or folder.exists() or (root / "root_meta_info.json").exists():
        require(folder == indexed_folder(root), "现有目录已包含其他工程，请用 --version 另建新版本")
        result = verify(root, folder)
        require(result == read(report), "检查结果已变化，原工程已保留")
        if not check:
            require(recipe == read(folder / "timeline.json"), "配方已变化，请用 --version 创建新版")
            require(all(digest(local(source, p)) == sha for p, sha in result["media_sha256"].items()),
                    "源文件已变化，请用 --version 创建新版")
        return result
    film = Film(recipe)
    inventory = package(film, source, folder)
    doc, meta, index = assemble(root, folder, film, inventory)
    with Image.open(local(folder / "Resources", film.layers[1].clips[0].rel)) as image:
        w, h = film.canvas["width"], film.canvas["height"]
        scale = min(1., 1280/max(w,h))
        size = round(w*scale), round(h*scale)
        ImageOps.fit(image.convert("RGB"), size, method=Image.Resampling.LANCZOS).save(folder / "draft_cover.jpg", quality=94)
    write(folder / "timeline.json", recipe)
    write(folder / "draft_content.json", doc)
    write(folder / "draft_meta_info.json", meta)
    write(root / "root_meta_info.json", index)
    result = verify(root, folder)
    require(all(digest(local(source,p)) == sha for p,sha in result["media_sha256"].items()), "素材校验失败")
    write(report, result)
    return result


def self_test():
    with tempfile.TemporaryDirectory(dir=BASE, prefix="test-") as tmp:
        job = Path(tmp).resolve()
        recipe = dict(city="示例城", title="城市之光", draft_name="示例城-短片",
                      width=320, height=180, fps=25, total_frames=10, audio="music.wav", shots=[])
        for i in range(2):
            Image.new("RGB", (320,180), (50+i*100, 60, 90)).save(job/f"{i}.jpg")
            recipe["shots"].append(dict(id=i+1, start=i*5, end=(i+1)*5, image=f"{i}.jpg", render="film.mp4"))
        Image.new("RGBA", (320,180), (20, 50, 40, 80)).save(job / "sub.png")
        recipe["shots"][1].update(overlay="sub.png", overlay_start=6, overlay_end=9, overlay_fade_frames=2)
        with av.open(str(job / "film.mp4"), "w") as out:
            stream = out.add_stream("libx264", rate=25)
            stream.width, stream.height, stream.pix_fmt = 320, 180, "yuv420p"
            for n in range(10):
                frame = av.VideoFrame.from_image(Image.new("RGB", (320, 180), (n*20, 80, 70)))
                frame.pts = n
                for packet in stream.encode(frame):
                    out.mux(packet)
            for packet in stream.encode():
                out.mux(packet)
        with wave.open(str(job / "music.wav"), "wb") as stream:
            stream.setparams((2, 2, 48000, 0, "NONE", "uncompressed"))
            stream.writeframes(bytes(4*20000))
        root = job / "draft"
        folder = root / project_name(recipe)
        expected = build(root, folder, recipe, job)
        require(indexed_folder(root) == folder and expected["city"] == recipe["city"]
                and expected["title"] == recipe["title"], "工程命名验证失败")
        require(expected["opacity_fades"][0]["alpha_by_frame"] == {"6":0.,"7":.5,"8":1.}, "淡入抽查失败")
        require(expected == build(root, folder, recipe, job, True) == build(root, folder, recipe, job), "复核失败")
        require(expected["clips"][1]["source_us"] == {"start":200000,"duration":200000}, "共享片源偏移有误")
        mirror = job / "copy"
        clone = build(mirror, mirror / project_name(recipe), recipe, folder / "Resources")
        require(expected["draft_id"] != clone["draft_id"] and expected["media_sha256"] == clone["media_sha256"], "副本无效")
        Image.new("RGB", (320,180), (10, 60, 90)).save(folder / "Resources/1.jpg")
        try:
            build(root, folder, recipe, job, True)
        except ValueError:
            return expected
        raise RuntimeError("未能检出素材变化")


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--self-test", action="store_true")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--relink", metavar="VERSION")
    parser.add_argument("--version")
    args = parser.parse_args()
    if args.self_test:
        result = self_test()
    else:
        require(not (args.relink and args.version), "请单独使用 --relink 或 --version")
        version = args.relink or args.version
        if version is not None:
            require(re.fullmatch(r"[A-Za-z0-9_]{1,24}", version), "版本号请用字母、数字或下划线")
            safe_name(version)
        root = BASE / "editions" / version if version else BASE
        if args.check:
            result = build(root, indexed_folder(root), None, None, True)
        else:
            if args.relink:
                original = indexed_folder(BASE)
                source = original / "Resources"
                recipe = read(local(original, "timeline.json"))
                require(source.is_dir() and source.resolve() == source and project_name(recipe) == original.name,
                        "请检查原始独立草稿目录和随附时间线")
            else:
                source = BASE.parent
                recipe = read(local(source, "recipe.json"))
            base_name = project_name(recipe)
            folder = root / safe_name(base_name + ("-" + version if version else ""))
            result = build(root, folder, recipe, source)
    print(json.dumps({k: v for k,v in result.items() if k not in ("clips","media_sha256")}, ensure_ascii=False, indent=2))
