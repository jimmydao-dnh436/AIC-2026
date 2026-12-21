"""An unseen scene query with no pilot-rule trigger, compared on the live corpus."""
import json
import time
from pathlib import Path
import requests

query = 'Tìm cảnh những ngôi chùa Khmer có mái cong và nhà sư tại thành phố Cần Thơ hiện nay.'
out = []
for attempt in range(45):
    try:
        requests.get('http://127.0.0.1:8000/health', timeout=3).raise_for_status()
        break
    except requests.RequestException:
        if attempt == 44:
            raise
        time.sleep(2)
# Repeat practical search to check embedding reuse without caching search results.
for mode in ('entity_routing', 'province_expansion', 'province_expansion'):
    payload = dict(query_text=query, mode='hybrid', task_type='kis', model='jina', top_k=20,
                   cross_temporal_mode=mode, skip_llm=True)
    start = time.monotonic()
    print('START', mode, flush=True)
    r = requests.post('http://127.0.0.1:8000/api/search', json=payload, timeout=240)
    r.raise_for_status()
    data = r.json()
    out.append(dict(mode=mode, request=payload, response=data, seconds=round(time.monotonic()-start,2)))
    print(mode, out[-1]['seconds'], data.get('cross_temporal_resolution'), flush=True)
    for rank, row in enumerate(data.get('results', [])[:5],1):
        print(rank,row['video_id'],row['frame_id'],row.get('ocr_evidence'),row.get('asr_evidence'),flush=True)
    Path('experiments/cross_temporal/output/province_holdout.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
