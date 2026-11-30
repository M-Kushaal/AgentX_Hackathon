"""Bind a movie and pixel references to the actual composition source files."""
import hashlib
import json
import math
from pathlib import Path


def reference_frames(design):
    """Required changing/settled source states for the declared 180-second film."""
    if design.get("fps") != 30 or design.get("duration") != 180:
        raise ValueError("Video design must declare 180 seconds at 30 fps")
    scenes = design.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("Video design has no scenes")
    frames, cursor, identities = {0, 5399}, 0, set()
    for scene in scenes:
        start, duration = scene.get("start"), scene.get("duration")
        if any(type(value) not in (int, float) or not math.isfinite(value)
               for value in (start, duration)) or start != cursor or duration <= 0:
            raise ValueError("Video scenes must cover the timeline continuously")
        if scene.get("id") in identities or not isinstance(scene.get("id"), str):
            raise ValueError("Video scene identities must be unique")
        identities.add(scene["id"])
        finish = start + duration
        host_finish = start + scene.get("host_duration", duration)
        if not finish <= host_finish <= 180 or finish > 180:
            raise ValueError("Video scene exceeds its host or the film")
        frames.update((round(start*30), round(finish*30)-1))
        windows = scene.get("motion")
        if not isinstance(windows, list):
            raise ValueError("Video design must declare its motion windows")
        for window in windows:
            if not isinstance(window, list) or len(window) != 2:
                raise ValueError("Invalid video motion window")
            begin, end = window
            if any(type(value) not in (int,float) or not math.isfinite(value) for value in window):
                raise ValueError("Nonfinite video motion window")
            if not 0 <= begin < end <= host_finish-start:
                raise ValueError("Video motion exceeds its scene")
            frames.update(range(math.floor((start+begin)*30),math.ceil((start+end)*30)+1))
        cursor = finish
    if cursor != 180:
        raise ValueError("Video scenes do not cover the complete film")
    return sorted(frame for frame in frames if 0 <= frame < 5400)


def source_manifest(root):
    root = Path(root)
    video = root / "video"
    paths = [video / "index.html", *sorted((video / "compositions").glob("*.html")),
             *sorted(p for p in (video / "assets").rglob("*") if p.is_file())]
    # The manifest declares the finite motion windows used for exact references.
    if (root / "outputs/video_design.json").is_file():
        paths.append(root / "outputs/video_design.json")
    files = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    digest = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    return dict(composition_sha256=digest, files=files)
