"""Read-only live comparison of the queries suggested in chat (26 October 2026)."""
import json
import time
from pathlib import Path
import requests

QUERIES = [
    ('wind', 'Tìm cảnh các tua-bin gió màu trắng trải dài gần mặt nước, quay từ xa dọc vùng ven biển thuộc tỉnh Cà Mau hiện nay.'),
    ('coconut', 'Tìm phóng sự người dân thu hoạch dừa, chẻ dừa và làm đồ thủ công từ cây dừa tại khu vực thuộc tỉnh Vĩnh Long hiện nay.'),
    ('palace', 'Tìm cảnh khách tham quan chụp ảnh trước Hội trường Thống Nhất ở trung tâm TP.HCM, xen kẽ tư liệu xe tăng tiến vào khuôn viên năm 1975.'),
    ('archive', 'Tìm phim tư liệu đường phố trung tâm TP.HCM trong thập niên 1960–1970, có xe máy, người đi bộ, hàng quán và mặt tiền cửa hàng.'),
    ('hoian', 'Tìm cảnh nghệ nhân làm đèn lồng nhiều màu và người dân chăm sóc luống rau tại Hội An, thuộc Đà Nẵng hiện nay.'),
    ('factory', 'Tìm cảnh công nhân vận hành dây chuyền sản xuất trong khu công nghiệp ở phía bắc hoặc đông bắc TP.HCM hiện nay.'),
    ('coast_control', 'Tìm cảnh người dân đi bộ dọc bờ biển TP.HCM hiện nay.'),
    ('city_control', 'Tìm cảnh người dân đi bộ trên đường phố trung tâm TP.HCM hiện nay.'),
    ('betel_paper', 'Ảnh chụp toàn cảnh từ trên cao những vườn trầu lá xanh mướt trải dài tít tắp tại vùng sông nước gần thành phố Cần Thơ. Hàng ngàn nọc trầu cao thẳng tắp đứng thành hàng lối ngay ngắn giữa phong cảnh làng quê thanh bình có rặng dừa và kênh rạch dưới ánh nắng ban mai.'),
]
OUT = Path('experiments/cross_temporal/output/chat_live_2026-10-26.json')
BASE = 'http://127.0.0.1:8000'

def post(endpoint, payload):
    start = time.monotonic()
    response = requests.post(BASE + endpoint, json=payload, timeout=180)
    response.raise_for_status()
    return response.json(), round(time.monotonic() - start, 2)

def main():
    runs = []
    OUT.parent.mkdir(parents=True, exist_ok=True)
    for qid, query in QUERIES:
        run = {'id': qid, 'query': query, 'runs': {}}
        runs.append(run)
        print('START', qid, flush=True)
        try:
            plan, seconds = post('/api/search/resolve', {'query_text': query, 'skip_llm': False, 'llm_provider': 'gemini', 'llm_model': 'gemini-2.5-flash'})
            run.update(plan=plan, resolve_seconds=seconds)
            print('PLAN', qid, json.dumps(plan, ensure_ascii=False), seconds, flush=True)
            for mode in ('original', 'entity_routing'):
                payload = dict(query_text=query, mode='hybrid', task_type='kis', model='jina',
                               top_k=20, augment=False, skip_llm=True, cross_temporal_mode=mode)
                if qid == 'betel_paper':
                    payload['asr_query'] = 'Cần Thơ'
                if mode == 'entity_routing':
                    payload['custom_resolution'] = plan
                try:
                    data, seconds = post('/api/search', payload)
                    run['runs'][mode] = {'seconds': seconds, 'request': payload, 'response': data}
                    rows = data.get('results', [])
                    print('RESULT', qid, mode, seconds, 'count', len(rows), 'top5',
                          [(r.get('video_id'), r.get('frame_id')) for r in rows[:5]], flush=True)
                except Exception as exc:
                    run['runs'][mode] = {'error': str(exc)}
                    print('ERROR', qid, mode, str(exc), flush=True)
                OUT.write_text(json.dumps(runs, ensure_ascii=False, indent=2), encoding='utf-8')
        except Exception as exc:
            run['error'] = str(exc)
            print('ERROR', qid, str(exc), flush=True)
        OUT.write_text(json.dumps(runs, ensure_ascii=False, indent=2), encoding='utf-8')

if __name__ == '__main__':
    main()
