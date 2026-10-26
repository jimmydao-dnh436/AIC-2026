"""Capture frames from the public HLS URLs used by VTV's own player."""
from concurrent.futures import ThreadPoolExecutor
import html
import json
from pathlib import Path
import re
import tempfile
from urllib.parse import urljoin

import cv2
from PIL import Image, ImageDraw
import requests

OUT = Path(__file__).parent / "evidence"
TEMP = Path(tempfile.gettempdir()) / "aic_manual_video_review"
TEMP.mkdir(exist_ok=True)


def capture(qid):
    result = {"query_id": qid}
    try:
        page = (OUT / f"{qid}_page.html").read_text(encoding="utf-8")
        media = html.unescape(re.search(r'data-vid="([^\"]+\.mp4[^\"]*)"', page)[1])
        master = media.replace("vtv.mediacdn.vn/", "https://cdn-videos.vtv.vn/") + "/master.m3u8"
        response = requests.get(master, timeout=30)
        response.raise_for_status()
        variants = [line for line in response.text.splitlines() if line and not line.startswith("#")]
        playlist_url = urljoin(master, variants[-1])
        response = requests.get(playlist_url, timeout=30)
        response.raise_for_status()
        playlist = response.text
        if "#EXT-X-KEY" in playlist:
            raise ValueError("Encrypted playlist: not inspected")
        (OUT / f"{qid}_playlist.m3u8").write_text(playlist, encoding="utf-8")
        segments, start, duration = [], 0.0, 0.0
        for line in playlist.splitlines():
            if line.startswith("#EXTINF:"):
                duration = float(line.split(":")[1].split(",")[0])
            elif line and not line.startswith("#"):
                segments.append((start, duration, urljoin(playlist_url, line)))
                start += duration
        total = start
        targets = [1 + i * (total - 3) / 39 for i in range(40)]
        sheet = Image.new("RGB", (1600, 8 * 204), "white")
        draw = ImageDraw.Draw(sheet)
        saved, samples = {}, []
        for i, target in enumerate(targets):
            index = next(j for j, (s, d, u) in enumerate(segments) if s <= target < s + d)
            s, d, url = segments[index]
            if index not in saved:
                data = requests.get(url, timeout=30)
                data.raise_for_status()
                path = TEMP / f"{qid}_{index}.ts"
                path.write_bytes(data.content)
                saved[index] = path
            cap = cv2.VideoCapture(str(saved[index]))
            fps = cap.get(cv2.CAP_PROP_FPS) or 25
            skip = int((target - s) * fps)
            frame = None
            for _ in range(skip + 1):
                ok, candidate = cap.read()
                if not ok:
                    break
                frame = candidate
            cap.release()
            if frame is None:
                continue
            pic = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)).resize((320, 180))
            x, y = (i % 5) * 320, (i // 5) * 204
            sheet.paste(pic, (x, y + 24))
            draw.text((x + 4, y + 4), f"{qid} ~{int(target)//60:02d}:{int(target)%60:02d}", fill="black")
            samples.append(round(target, 2))
        sheet.save(OUT / f"{qid}_overview.jpg", quality=92)
        result.update(hls_url=master, duration_seconds=total, sampled_seconds=samples,
                      timing_note="HLS segment offset plus decoded frame count; approximate review anchors")
    except Exception as exc:
        result["error"] = str(exc)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return result


if __name__ == "__main__":
    ids = [f"Q{i:02d}" for i in [1, 2, 4, 6, 8, 9, 10, 11, 13, 14]]
    with ThreadPoolExecutor(max_workers=3) as pool:
        result = list(pool.map(capture, ids))
    (OUT / "vtv_frame_checks.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
