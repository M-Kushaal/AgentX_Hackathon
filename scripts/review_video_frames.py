"""Build contact sheets from the real, source-bound official snapshots."""
import json
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]


def main():
    record = json.loads((ROOT / "outputs/video_encoding.json").read_text())
    frames = record["snapshots"]
    destination = ROOT / "outputs/video_review"
    destination.mkdir(exist_ok=True)
    pictures = []
    design = json.loads((ROOT / "outputs/video_design.json").read_text())
    for scene in design["scenes"]:
        end = round((scene["start"]+scene["duration"])*30)-1
        reference = max((p for p in frames if p["frame"]<=end), key=lambda p: p["frame"])
        pictures.append(Image.open(ROOT / reference["image"]).convert("RGB"))
    for half in range(2):
        beats = Image.new("RGB", (1080, 454), "#171c26")
        phone = Image.new("RGB", (360, 1362), "#171c26")
        for i, picture in enumerate(pictures[half*6:(half+1)*6]):
            thumb = picture.resize((360, 203), Image.Resampling.LANCZOS)
            x, y = (i % 3)*360, (i // 3)*227
            beats.paste(thumb, (x, y+24))
            ImageDraw.Draw(beats).text((x+8, y+5), f"Scene {half*6+i+1} / complete evidence", fill="white")
            phone.paste(thumb, (0, i*227+24))
            ImageDraw.Draw(phone).text((8, i*227+5), f"Scene {half*6+i+1}", fill="white")
        beats.save(destination / f"review-beats-{half+1}.jpg", quality=95)
        phone.save(destination / f"review-phone-{half+1}.jpg", quality=95)
    # Scene boundaries are cuts; inspect both sides using the exact exported states.
    for seam in range(1, 12):
        left = pictures[seam-1]
        right_frame = round((design["scenes"][seam]["start"]+1)*30)
        right_ref = max((p for p in frames if p["frame"]<=right_frame),key=lambda p:p["frame"])
        right = Image.open(ROOT / right_ref["image"]).convert("RGB")
        sheet = Image.new("RGB", (960, 270))
        for x, picture in ((0, left), (480, right)):
            sheet.paste(picture.resize((480,270), Image.Resampling.LANCZOS), (x,0))
        sheet.save(destination / f"review-seam-{seam:02d}.jpg", quality=95)
    print("Built 15 review sheets from the current source-bound snapshots")


if __name__ == "__main__":
    main()
