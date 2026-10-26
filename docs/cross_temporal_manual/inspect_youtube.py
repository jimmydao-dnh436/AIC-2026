"""Save public preview frames/captions for manual inspection, not video search."""
import io
import json
import math
from pathlib import Path
import re

from PIL import Image, ImageDraw
import requests

OUT = Path(__file__).parent / "evidence"
results = []
for qid in ["Q03", "Q05", "Q07", "Q12"]:
    page = (OUT / f"{qid}_page.html").read_text(encoding="utf-8")
    match = re.search(r"ytInitialPlayerResponse\s*=\s*", page)
    obj = json.JSONDecoder().raw_decode(page[match.end():])[0]
    result = {"query_id": qid, "title": obj["videoDetails"]["title"], "caption_status": "not_available"}
    tracks = obj.get("captions", {}).get("playerCaptionsTracklistRenderer", {}).get("captionTracks", [])
    if tracks:
        resp = requests.get(tracks[0]["baseUrl"] + "&fmt=json3", timeout=30)
        result["caption_status"] = f"HTTP {resp.status_code}, {len(resp.content)} bytes"
        if resp.ok and resp.content:
            (OUT / f"{qid}_captions.json").write_bytes(resp.content)
    spec = obj.get("storyboards", {}).get("playerStoryboardSpecRenderer", {}).get("spec", "")
    if spec:
        base, *levels = spec.split("|")
        level = len(levels) - 1
        w, h, n, cols, rows, interval, name, signature = levels[level].split("#")
        w, h, n, cols, rows, interval = map(int, (w, h, n, cols, rows, interval))
        # Sample the complete timeline, including beginning and ending.
        indices = sorted(set(round(i * (n - 2) / 39) for i in range(40)))
        pages = {}
        sheet = Image.new("RGB", (5 * 320, math.ceil(len(indices) / 5) * 204), "white")
        draw = ImageDraw.Draw(sheet)
        samples = []
        for i, idx in enumerate(indices):
            number, local = divmod(idx, cols * rows)
            if number not in pages:
                url = base.replace("$L", str(level)).replace("$N", name.replace("$M", str(number))) + "&sigh=" + signature
                resp = requests.get(url, timeout=30)
                resp.raise_for_status()
                pages[number] = Image.open(io.BytesIO(resp.content)).convert("RGB")
            x, y = (local % cols) * w, (local // cols) * h
            frame = pages[number].crop((x, y, x + w, y + h)).resize((320, 180))
            sec = idx * interval / 1000
            xout, yout = (i % 5) * 320, (i // 5) * 204
            sheet.paste(frame, (xout, yout + 24))
            draw.text((xout + 4, yout + 4), f"{qid} ~{int(sec)//60:02d}:{int(sec)%60:02d}", fill="black")
            samples.append(sec)
        sheet.save(OUT / f"{qid}_storyboard.jpg", quality=92)
        result["approx_preview_seconds"] = samples
        result["preview_interval_ms"] = interval
    results.append(result)
    print(json.dumps(result, ensure_ascii=False), flush=True)
(OUT / "youtube_checks.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
