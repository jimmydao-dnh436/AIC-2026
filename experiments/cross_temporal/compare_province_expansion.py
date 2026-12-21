"""Compare practical province expansion against the saved pre-change live run."""
import json
import time
from pathlib import Path
import requests

root = Path('experiments/cross_temporal/output')
before = json.loads((root / 'chat_live_2026-10-26.json').read_text(encoding='utf-8'))
results = []
for attempt in range(45):
    try:
        requests.get('http://127.0.0.1:8000/health', timeout=3).raise_for_status()
        break
    except requests.RequestException:
        if attempt == 44:
            raise
        time.sleep(2)
for q in before:
    payload = dict(query_text=q['query'], mode='hybrid', task_type='kis', model='jina', top_k=20,
                   cross_temporal_mode='province_expansion', skip_llm=True)
    if q['id'] == 'betel_paper':
        payload['asr_query'] = 'Cần Thơ'
    start = time.monotonic()
    print('START', q['id'], flush=True)
    record = dict(id=q['id'], query=q['query'], request=payload)
    try:
        r = requests.post('http://127.0.0.1:8000/api/search', json=payload, timeout=240)
        r.raise_for_status()
        record['response'] = r.json()
        record['seconds'] = round(time.monotonic()-start, 2)
        rows = record['response'].get('results', [])
        print('RESULT', q['id'], record['seconds'], 'top5', [(d['video_id'], d['frame_id']) for d in rows[:5]],
              'evidence', sum(bool(d.get('ocr_evidence') or d.get('asr_evidence')) for d in rows), flush=True)
    except Exception as exc:
        record['error'] = str(exc)
        print('ERROR', q['id'], str(exc), flush=True)
    results.append(record)
    (root / 'province_expansion_after.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
