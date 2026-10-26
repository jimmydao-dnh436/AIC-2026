"""Capture public video frames for manual inspection; no retrieval model used."""
import concurrent.futures
import html
import json
from pathlib import Path
import re
import tempfile

import cv2
from PIL import Image, ImageDraw
import requests

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).parent / "evidence"
OUT.mkdir(parents=True, exist_ok=True)
MEDIA = Path(tempfile.gettempdir()) / "aic_manual_video_review"
MEDIA.mkdir(exist_ok=True)
source = (ROOT / "experiments/cross_temporal/query_set.md").read_text(encoding="utf-8-sig")
parts = re.split(r"(?m)^### (Q\d+) [—–-] ", source)
items = [(parts[i], re.search(r"\]\((https?://[^)]+)\)", parts[i+1])[1]) for i in range(1, len(parts), 2)]


def inspect(item):
    qid, url = item
    result = {"query_id": qid, "page_url": url}
    try:
        response = requests.get(url, timeout=30)
        result["page_status"] = response.status_code
        response.raise_for_status()
        page = response.text
        (OUT / f"{qid}_page.html").write_text(page, encoding="utf-8")
        if "youtube.com" in url:
            for key in ["title", "shortDescription", "lengthSeconds", "playabilityStatus"]:
                match = re.search(r'"' + key + r'"\s*:\s*("(?:[^"\\]|\\.)*"|\{[^}]+\})', page)
                if match:
                    try:
                        result[key] = json.loads(match[1])
                    except ValueError:
                        result[key] = match[1]
            result["caption_tracks_present"] = '"captionTracks"' in page
            return result
        match = re.search(r'"contentUrl"\s*:\s*"([^"]+)"', page)
        if not match:
            match = re.search(r'data-vid="([^\"]+\.mp4[^\"]*)"', page)
        if not match:
            result["error"] = "No direct media URL found"
            return result
        media_url = html.unescape(match[1]).replace("\\/", "/")
        if not media_url.startswith("http"):
            media_url = "https://" + media_url.lstrip("/")
        result["media_url"] = media_url
        path = MEDIA / f"{qid}.mp4"
        if not path.exists():
            with requests.get(media_url, stream=True, timeout=40) as stream:
                stream.raise_for_status()
                with path.open("wb") as f:
                    total = 0
                    for chunk in stream.iter_content(1024 * 1024):
                        total += len(chunk)
                        if total > 160 * 1024 * 1024:
                            raise ValueError("Review download exceeds 160 MiB limit")
                        f.write(chunk)
        cap = cv2.VideoCapture(str(path))
        fps, count = cap.get(cv2.CAP_PROP_FPS), cap.get(cv2.CAP_PROP_FRAME_COUNT)
        if not cap.isOpened() or not fps:
            raise ValueError("Cannot decode media")
        duration = count / fps
        result.update(duration_seconds=duration, fps=fps, local_media=str(path))
        times = [round(1 + i * max(duration - 3, 0) / 29, 2) for i in range(30)]
        sheet = Image.new("RGB", (1600, 6 * 204), "white")
        draw = ImageDraw.Draw(sheet)
        captured = []
        for i, t in enumerate(times):
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
            ok, frame = cap.read()
            if not ok:
                continue
            rgb = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            rgb.thumbnail((320, 180))
            x, y = (i % 5) * 320, (i // 5) * 204
            sheet.paste(rgb, (x, y + 24))
            draw.text((x + 4, y + 4), f"{qid} {int(t)//60:02d}:{t%60:05.2f}", fill="black")
            captured.append(t)
        cap.release()
        sheet.save(OUT / f"{qid}_overview.jpg", quality=90)
        result["sample_timestamps_seconds"] = captured
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    return result


if __name__ == "__main__":
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        for result in pool.map(inspect, items):
            results.append(result)
            print(json.dumps(result, ensure_ascii=False), flush=True)
            (OUT / "media_checks.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
