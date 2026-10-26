"""Inspect approximate YouTube storyboard frames around returned timestamps."""
import io
import json
import re
import sys
import os
from pathlib import Path
import requests
from PIL import Image, ImageDraw

OUT = Path(os.getenv('AIC_PREVIEW_OUT', 'experiments/cross_temporal/output/live_previews'))
OUT.mkdir(parents=True, exist_ok=True)
cache = {}
records = []
runs = json.loads(Path(os.getenv('AIC_PREVIEW_INPUT', 'experiments/cross_temporal/output/chat_live_2026-10-26.json')).read_text(encoding='utf-8'))
for query in runs:
    if 'response' in query:
        query['runs'] = {'province_expansion': {'response': query['response']}}
if len(sys.argv) > 1:
    selected = set(sys.argv[1:])
    runs = [q for q in runs if q['id'] in selected]
    if (OUT/'checks.json').exists():
        records = [r for r in json.loads((OUT/'checks.json').read_text(encoding='utf-8')) if r['query'] not in selected]
for query in runs:
    tiles = []
    for mode, run in query['runs'].items():
        for rank, row in enumerate(run.get('response', {}).get('results', [])[:3], 1):
            p = row['payload']
            video_url = p.get('video_url')
            record = dict(query=query['id'], mode=mode, rank=rank, video_id=row['video_id'], frame_id=row['frame_id'], seconds=p.get('frame_stamp'), video_url=video_url)
            records.append(record)
            try:
                if video_url not in cache:
                    resp = requests.get(video_url, timeout=20)
                    resp.raise_for_status()
                    m = re.search(r'ytInitialPlayerResponse\s*=\s*', resp.text)
                    if not m:
                        raise ValueError('No player response')
                    obj = json.JSONDecoder().raw_decode(resp.text[m.end():])[0]
                    cache[video_url] = obj
                obj = cache[video_url]
                record['title'] = obj.get('videoDetails', {}).get('title')
                spec = obj.get('storyboards', {}).get('playerStoryboardSpecRenderer', {}).get('spec', '')
                if not spec:
                    raise ValueError('No timestamped storyboard')
                base, *levels = spec.split('|')
                level = len(levels) - 1
                w, h, n, cols, rows, interval, name, signature = levels[level].split('#')
                w, h, n, cols, rows, interval = map(int, (w, h, n, cols, rows, interval))
                if interval <= 0:
                    raise ValueError('No storyboard time interval')
                idx = min(n-1, max(0, round((p.get('frame_stamp') or 0)*1000/interval)))
                number, local = divmod(idx, cols*rows)
                url = base.replace('$L', str(level)).replace('$N', name.replace('$M', str(number))) + '&sigh=' + signature
                if url not in cache:
                    resp = requests.get(url, timeout=20)
                    resp.raise_for_status()
                    cache[url] = Image.open(io.BytesIO(resp.content)).convert('RGB')
                x,y=(local%cols)*w,(local//cols)*h
                tile=cache[url].crop((x,y,x+w,y+h)).resize((400,225))
                record['preview_seconds']=idx*interval/1000
                record['interval_seconds']=interval/1000
                record['image']=str(OUT/f"{query['id']}_{mode}_{rank}.jpg")
                tile.save(record['image'])
                tiles.append((f"{mode} #{rank} {row['video_id']} ~{idx*interval/1000:.0f}s",tile))
                print(query['id'],mode,rank,record['title'],record['preview_seconds'],flush=True)
            except Exception as exc:
                record['error']=str(exc)
                print('PREVIEW ERROR',query['id'],mode,rank,str(exc)[:180],flush=True)
    if tiles:
        sheet=Image.new('RGB',(1200,255*((len(tiles)+2)//3)), 'white')
        draw=ImageDraw.Draw(sheet)
        for i,(label,tile) in enumerate(tiles):
            x,y=(i%3)*400,(i//3)*255
            draw.text((x+4,y+6),label,fill='black')
            sheet.paste(tile,(x,y+30))
        sheet.save(OUT/f"{query['id']}_comparison.jpg")
    (OUT/'checks.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
