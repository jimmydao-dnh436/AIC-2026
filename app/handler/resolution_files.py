"""Local library of reusable resolution plans; no credentials are persisted."""
import hashlib
import json
import re
from pathlib import Path
from threading import RLock

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictStr

OUTPUT_DIR = Path(__file__).resolve().parents[2] / 'experiments/crossmodal/output'
router = APIRouter(tags=['resolution files'])
_lock = RLock()


class Entity(BaseModel):
    model_config = ConfigDict(extra='ignore')
    designation: str = Field(min_length=1, max_length=160, pattern=r'\S')
    confidence: float = Field(ge=0.65, le=1, strict=True, allow_inf_nan=False)
    source_entity: str = ''
    relation_type: str = ''


class Plan(BaseModel):
    model_config = ConfigDict(extra='ignore')
    visual_context: str = Field(min_length=1, max_length=20000, pattern=r'\S')
    historical_entities: list[Entity] = Field(max_length=16)
    resolver_source: str = Field(default='', max_length=160)


class SavePlan(BaseModel):
    query_text: str = Field(min_length=1, max_length=20000, pattern=r'\S')
    task_type: str = Field(default='kis', pattern=r'^(kis|qa)$')
    resolution: Plan
    filename: StrictStr = ''


def file_path(name: str) -> Path:
    # Windows device names, separators and alternate data streams are forbidden.
    if (not re.fullmatch(r'[\w -]{1,100}\.json', name, re.UNICODE)
            or re.fullmatch(r'(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])', name[:-5], re.I)):
        raise HTTPException(422, 'Tên file chỉ gồm chữ, số, dấu cách, gạch ngang hoặc gạch dưới (tối đa 100 ký tự).')
    path = OUTPUT_DIR / name
    if path.resolve().parent != OUTPUT_DIR.resolve() or path.is_symlink():
        raise HTTPException(422, 'Đường dẫn file không hợp lệ.')
    return path


def read_record(path: Path) -> dict:
    raw = json.loads(path.read_text(encoding='utf-8'))
    # Plans stay importable directly; metadata uses a separate, ignored field.
    plan = Plan.model_validate(raw).model_dump()
    metadata = raw.get('_saved', {})
    if (not isinstance(metadata, dict)
            or not isinstance(metadata.get('query_text', ''), str)
            or metadata.get('task_type', 'kis') not in ('kis', 'qa')):
        raise ValueError('Invalid saved query metadata')
    return dict(resolution=plan, query_text=metadata.get('query_text', plan['visual_context']),
                task_type=metadata.get('task_type', 'kis'), filename=path.name)


@router.post('/search/resolutions')
@router.post('/api/search/resolutions')
def save_plan(body: SavePlan):
    raw = body.resolution.model_dump()
    raw['_saved'] = {'query_text': body.query_text, 'task_type': body.task_type}
    encoded = json.dumps(raw, ensure_ascii=False, sort_keys=True, indent=2)
    default = 'resolution_' + hashlib.sha256(encoded.encode()).hexdigest()[:16] + '.json'
    name = body.filename.strip() or default
    if not name.endswith('.json'):
        name += '.json'
    path = file_path(name)
    try:
        with _lock:
            OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
            if path.exists():
                if path.read_text(encoding='utf-8') != encoded:
                    raise HTTPException(409, 'Tên file đã tồn tại. Hãy chọn tên khác để giữ bản cũ.')
            else:
                with path.open('x', encoding='utf-8') as stream:
                    stream.write(encoded)
        return {'filename': name}
    except OSError as exc:
        raise HTTPException(503, 'Không thể lưu JSON vào thư mục output.') from exc


@router.get('/search/resolutions')
@router.get('/api/search/resolutions')
def list_plans():
    rows = []
    with _lock:
        for path in OUTPUT_DIR.glob('*.json'):
            try:
                record = read_record(file_path(path.name))
                rows.append({key: record[key] for key in ('filename', 'query_text', 'task_type')})
            except (ValueError, OSError, HTTPException, AttributeError):
                continue
    return {'files': sorted(rows, key=lambda row: row['filename'])}


@router.get('/search/resolutions/{filename}')
@router.get('/api/search/resolutions/{filename}')
def load_plan(filename: str):
    path = file_path(filename)
    try:
        with _lock:
            return read_record(path)
    except FileNotFoundError as exc:
        raise HTTPException(404, 'Không tìm thấy file JSON.') from exc
    except (ValueError, OSError, AttributeError) as exc:
        raise HTTPException(422, 'File không đúng định dạng phân giải.') from exc
