// Jobs.jsx — AIC 2026 Main Search Component
// Tối ưu hoá chuyên biệt cho Textual KIS + Thông tin bổ trợ OCR/ASR
import { useEffect, useState, useCallback } from 'react'
import { Select, Tag, Pagination, Spin, Tooltip, message, Collapse } from 'antd'
import { checkHealth, listVideos, searchFrames } from './api.js'
import Infor from './Infor.jsx'
import YoutubePlayer from './YoutubePlayer.jsx'
import AnsboxKIS from './AnsboxKIS.jsx'
import AnsboxQA from './AnsboxQA.jsx'
import AnsboxTRAKE from './AnsboxTRAKE.jsx'
import styles from './Jobs.module.css'

const { Option } = Select

// ── Task types ───────────────────────────────────────────────────────────────
const TASK_TYPES = [
  { key: 'kis',   label: '1. Textual KIS', desc: 'Tìm kiếm 1 khung hình duy nhất từ mô tả văn bản' },
  { key: 'qa',    label: '2. Q&A',         desc: 'Hỏi - Đáp và trích xuất 1 câu trả lời từ video' },
  { key: 'trake', label: '3. TRAKE',       desc: 'Căn chỉnh chuỗi sự kiện Event 1..4 theo thời gian' },
]

// ── Chuẩn hoá kết quả trả về từ API ──────────────────────────────────────────
function normalizeResult(r) {
  if (!r) return null
  const payload = r.payload ?? {}
  return {
    point_id:    r.point_id ?? r.id ?? '',
    score:       r.score ?? 1,
    video_id:    r.video_id ?? payload.video_id ?? '',
    frame_id:    r.frame_id ?? payload.frame_id ?? 0,
    objects:     payload.objects ?? [],
    colors:      payload.colors ?? [],
    ocr_text:    payload.ocr_text ?? '',
    asr_text:    payload.asr_text ?? '',
    text_desc:   payload.text_description ?? '',
    video_url:   payload.video_url ?? null,
    frame_stamp: payload.frame_stamp ?? null,
    fps:         payload.fps ?? 25,
    path:        payload.path ?? null,
    _raw: r,
  }
}

function makeImageUrl(item) {
  if (!item.path && !item.video_url) return null
  const p = item.path || ''
  if (p.startsWith('http')) return p

  // Tự động trích xuất Thumbnail trực tiếp từ YouTube Video URL
  if (item.video_url) {
    const m = item.video_url.match(/(?:v=|\/embed\/|\.be\/)([\w-]{11})/)
    if (m) {
      return `https://img.youtube.com/vi/${m[1]}/hqdefault.jpg`
    }
  }
  return `http://localhost:8080/${p.replace(/^\/+/, '')}`
}

function formatTime(sec) {
  if (sec == null) return '--:--'
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  return `${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}`
}

export default function Jobs() {
  // ── Mode state ─────────────────────────────────────────────────────────────
  const [taskType, setTaskType] = useState('kis')

  // ── Query inputs ──────────────────────────────────────────────────────────
  const [queryText, setQueryText] = useState('') // Main Text Description
  const [ocrQuery,  setOcrQuery]  = useState('') // Supplementary OCR filter
  const [asrQuery,  setAsrQuery]  = useState('') // Supplementary ASR filter

  // ── Filters ───────────────────────────────────────────────────────────────
  const [videoIdFilter, setVideoIdFilter] = useState('')
  const [videoIds,      setVideoIds]      = useState([])
  const [topK,          setTopK]          = useState(50)
  const [model,         setModel]         = useState('beit3') // 'beit3' | 'clip'
  const [showAdvanced,  setShowAdvanced]  = useState(false)

  // ── Results ───────────────────────────────────────────────────────────────
  const [results,  setResults]  = useState([])
  const [loading,  setLoading]  = useState(false)
  const [page,     setPage]     = useState(1)
  const [viewMode, setViewMode] = useState('grid') // 'grid' | 'json'
  const PAGE_SIZE = 20

  // ── Modals ────────────────────────────────────────────────────────────────
  const [selectedFrame,   setSelectedFrame]   = useState(null)
  const [inforOpen,       setInforOpen]       = useState(false)
  const [ytUrl,           setYtUrl]           = useState(null)
  const [ansOpen,         setAnsOpen]         = useState(false)
  const [ansInf,          setAnsInf]          = useState(null)
  const [jsonPreviewItem, setJsonPreviewItem] = useState(null)

  // ── API health ────────────────────────────────────────────────────────────
  const [apiOk, setApiOk] = useState(null)
  const [serverModel, setServerModel] = useState('JINA')

  useEffect(() => {
    checkHealth()
      .then(res => {
        setApiOk(true)
        if (res.data?.model_name) {
          setServerModel(res.data.model_name)
          setModel(res.data.active_model)
        }
      })
      .catch(() => setApiOk(false))
    listVideos().then(r => setVideoIds(r.data?.video_ids ?? [])).catch(() => {})
  }, [])

  // ── Search Handler ────────────────────────────────────────────────────────
  const doSearch = useCallback(async () => {
    if (!queryText.trim() && !ocrQuery.trim() && !asrQuery.trim()) {
      message.warning('Vui lòng nhập nội dung mô tả sự kiện để tìm kiếm!')
      return
    }

    setLoading(true)
    setPage(1)
    setResults([])
    try {
      const mode = (ocrQuery.trim() || asrQuery.trim()) ? 'hybrid' : 'text'
      const payload = {
        top_k: Number(topK) || 50,
        video_id_filter: videoIdFilter || undefined,
        mode: mode,
        task_type: taskType,
        model: model,
        query_text: queryText.trim(),
        ocr_query: ocrQuery.trim() || undefined,
        asr_query: asrQuery.trim() || undefined,
      }

      const resp = await searchFrames(payload)
      const raw = resp.data?.results ?? []
      const norm = raw.map(normalizeResult).filter(Boolean)
      setResults(norm)
      if (norm.length === 0) {
        message.info('Không tìm thấy khung hình phù hợp.')
      }
    } catch (err) {
      message.error('Lỗi kết nối API: ' + (err?.response?.data?.detail ?? err.message))
    } finally {
      setLoading(false)
    }
  }, [queryText, ocrQuery, asrQuery, topK, videoIdFilter, taskType, model])

  const handleKey = e => { if (e.key === 'Enter') doSearch() }

  const doClear = () => {
    setQueryText(''); setOcrQuery(''); setAsrQuery(''); setVideoIdFilter('')
    setResults([]); setPage(1)
  }

  const copyResultPair = (item) => {
    const text = `${item.video_id}, ${item.frame_id}`
    navigator.clipboard.writeText(text)
    message.success(`Đã copy: ${text}`)
  }

  // ── Paged results ─────────────────────────────────────────────────────────
  const pagedResults = results.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)

  // ── Render card ───────────────────────────────────────────────────────────
  const renderCard = (item, rank) => {
    const imgUrl = makeImageUrl(item)
    const infor = {
      video_id: item.video_id,
      frame_id: item.frame_id,
      mstime: item.frame_stamp ? Math.floor(item.frame_stamp * 1000) : 0,
      minute: item.frame_stamp ? Math.floor(item.frame_stamp / 60) : 0,
      sec:    item.frame_stamp ? item.frame_stamp % 60 : 0,
      fps:    item.fps,
    }

    return (
      <div key={item.point_id} className={styles.card}>
        {/* Thumbnail */}
        <div className={styles.cardThumb}>
          {imgUrl ? (
            <img
              src={imgUrl}
              alt=""
              className={styles.thumbImg}
              onError={e => { e.currentTarget.style.display = 'none' }}
            />
          ) : (
            <div className={styles.thumbPlaceholder}>
              <span className={styles.thumbText}>{item.video_id}</span>
            </div>
          )}
          <span className={styles.cardRank}>#{rank}</span>
          <span className={styles.scoreChip}>{(item.score * 100).toFixed(1)}%</span>
        </div>

        {/* Body */}
        <div className={styles.cardBody}>
          {/* Nổi bật video_id và frame_id */}
          <div className={styles.cardIds} style={{ background: '#f0f5ff', padding: '6px 10px', borderRadius: '6px' }}>
            <span className={styles.videoId} style={{ color: '#1677ff', fontWeight: 'bold' }}>{item.video_id}</span>
            <span className={styles.frameId} style={{ color: '#eb2f96', fontWeight: 'bold', marginLeft: '6px' }}>Frame: {item.frame_id}</span>
            <span className={styles.frameTime} style={{ marginLeft: 'auto' }}>⏱️ {formatTime(item.frame_stamp)} ({infor.mstime}ms)</span>
          </div>

          {/* Score bar */}
          <div className={styles.scoreBar} style={{ marginTop: '8px' }}>
            <div className={styles.scoreBarFill} style={{ width: `${Math.min(item.score * 100, 100)}%` }} />
          </div>

          {/* Metadata OCR / ASR Tags */}
          <div className={styles.tagRow} style={{ marginTop: '8px' }}>
            {item.ocr_text && (
              <Tag color="orange" className={styles.tagOcr} title={item.ocr_text}>
                🔤 OCR: {item.ocr_text.length > 25 ? item.ocr_text.slice(0, 25) + '...' : item.ocr_text}
              </Tag>
            )}
            {item.asr_text && (
              <Tag color="green" className={styles.tagAsr} title={item.asr_text}>
                🎙️ ASR: {item.asr_text.length > 25 ? item.asr_text.slice(0, 25) + '...' : item.asr_text}
              </Tag>
            )}
          </div>

          {/* Actions */}
          <div className={styles.cardActions} style={{ marginTop: '10px', display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
            <button
              className={styles.cardBtn}
              style={{ background: '#52c41a', color: '#fff', border: 'none' }}
              onClick={() => copyResultPair(item)}
              title="Copy (video_id, frame_id) để nộp"
            >
              📋 Copy ({item.video_id}, {item.frame_id})
            </button>

            {item.video_url && (
              <button
                className={styles.cardBtn}
                onClick={() => setYtUrl(`${item.video_url}&t=${Math.floor(item.frame_stamp ?? 0)}s`)}
              >
                ▶ Play
              </button>
            )}

            <button
              className={styles.cardBtn}
              style={{ background: '#1677ff', color: '#fff', border: 'none', marginLeft: 'auto' }}
              onClick={() => { setAnsInf(infor); setAnsOpen(true) }}
            >
              📤 Nộp {taskType.toUpperCase()}
            </button>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className={styles.root}>
      {/* Header */}
      <header className={styles.header}>
        <div className={styles.headerInner}>
          <div className={styles.logo}>
            <div className={styles.logoMark}>AIC</div>
            <div>
              <div className={styles.logoTitle}>AIC 2026 RETRIEVAL SYSTEM</div>
              <div className={styles.logoSub}>Textual KIS · Q&A · TRAKE</div>
            </div>
          </div>

          {/* Task Selector Tabs */}
          <div className={styles.taskTabs}>
            {TASK_TYPES.map(t => (
              <button
                key={t.key}
                className={`${styles.taskBtn} ${taskType === t.key ? styles.taskBtnActive : ''}`}
                onClick={() => setTaskType(t.key)}
                title={t.desc}
              >
                {t.label}
              </button>
            ))}
          </div>

          <div className={styles.headerRight}>
            <div className={`${styles.statusDot} ${apiOk === true ? styles.online : apiOk === false ? styles.offline : styles.checking}`} />
            <span className={styles.statusLabel}>{apiOk === true ? 'Backend Online' : apiOk === false ? 'Offline' : 'Connecting...'}</span>

            <div className={styles.topkWrap}>
              <span>Active Model:</span>
              <Tag color="green" style={{ fontSize: '13px', fontWeight: 'bold', padding: '2px 8px' }}>
                ⚡ {serverModel} (1024d)
              </Tag>
            </div>

            <div className={styles.topkWrap}>
              <span>Top-K:</span>
              <Select value={topK} onChange={setTopK} size="small" style={{ width: 80 }}>
                <Option value={20}>20</Option>
                <Option value={50}>50</Option>
                <Option value={100}>100</Option>
                <Option value={200}>200</Option>
              </Select>
            </div>
          </div>
        </div>
      </header>

      {/* Main Container */}
      <main className={styles.main}>
        <div className={styles.searchPanel}>
          {/* Main KIS Text Input */}
          <div className={styles.searchInputs}>
            <div className={styles.inputRow}>
              <div className={styles.inputLabel}>
                🔍 Mô tả sự kiện bằng văn bản (Textual Event Description):
              </div>
              <div style={{ display: 'flex', gap: '8px' }}>
                <input
                  className={styles.searchBar}
                  style={{ flex: 1, padding: '12px 16px', fontSize: '15px', borderRadius: '8px', border: '1.5px solid #1677ff' }}
                  placeholder="Nhập mô tả sự kiện tự nhiên (vd: Tìm video về một diễn giả mặc áo đỏ phát biểu tại một cuộc họp báo ngoài trời, phía sau có nhiều cây xanh)..."
                  value={queryText}
                  onChange={e => setQueryText(e.target.value)}
                  onKeyDown={handleKey}
                  autoFocus
                />
                <button
                  className={styles.btnPrimary}
                  style={{ padding: '0 28px', fontSize: '15px', fontWeight: 'bold' }}
                  onClick={doSearch}
                  disabled={loading}
                >
                  {loading ? <Spin size="small" /> : '🔎 TÌM KIẾM'}
                </button>
                <button
                  className={styles.btnSecondary}
                  onClick={doClear}
                >
                  🔄 Reset
                </button>
              </div>
            </div>

            {/* Collapsible Supplementary / Advanced Filters */}
            <div style={{ marginTop: '8px' }}>
              <button
                type="button"
                style={{ background: 'none', border: 'none', color: '#1677ff', cursor: 'pointer', fontSize: '13px', padding: 0 }}
                onClick={() => setShowAdvanced(!showAdvanced)}
              >
                {showAdvanced ? '▼ Thu gọn thông tin bổ trợ' : '▶ Thêm thông tin bổ trợ (OCR Text / ASR Speech / Lọc Video ID)'}
              </button>

              {showAdvanced && (
                <div style={{ background: '#fafafa', border: '1px dashed #d9d9d9', borderRadius: '8px', padding: '12px 16px', marginTop: '8px', display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '12px' }}>
                  <div>
                    <div className={styles.inputLabel}>🔤 Từ khóa OCR (chữ trên hình):</div>
                    <input
                      className={styles.searchBar}
                      style={{ width: '100%', padding: '6px 10px', fontSize: '13px' }}
                      placeholder="vd: HỌP BÁO, VĨNH PHÚ..."
                      value={ocrQuery}
                      onChange={e => setOcrQuery(e.target.value)}
                      onKeyDown={handleKey}
                    />
                  </div>

                  <div>
                    <div className={styles.inputLabel}>🎙️ Từ khóa ASR (lời thoại):</div>
                    <input
                      className={styles.searchBar}
                      style={{ width: '100%', padding: '6px 10px', fontSize: '13px' }}
                      placeholder="vd: sụt lún, nông nghiệp..."
                      value={asrQuery}
                      onChange={e => setAsrQuery(e.target.value)}
                      onKeyDown={handleKey}
                    />
                  </div>

                  <div>
                    <div className={styles.inputLabel}>🎬 Lọc theo Video ID:</div>
                    <Select
                      allowClear
                      showSearch
                      placeholder="Tất cả video (hoặc chọn L21_V001...)"
                      style={{ width: '100%' }}
                      value={videoIdFilter || undefined}
                      onChange={val => setVideoIdFilter(val ?? '')}
                    >
                      {videoIds.map(v => (
                        <Option key={v} value={v}>{v}</Option>
                      ))}
                    </Select>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Results Header */}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '14px' }}>
          <div style={{ fontSize: '14px', color: '#595959' }}>
            Kết quả tìm kiếm: <strong style={{ color: '#262626' }}>{results.length}</strong> khung hình
            {videoIdFilter && ` (trong Video: ${videoIdFilter})`}
          </div>

          <div style={{ display: 'flex', gap: '8px' }}>
            <button
              className={styles.viewToggleBtn}
              style={{ fontWeight: viewMode === 'grid' ? 'bold' : 'normal' }}
              onClick={() => setViewMode('grid')}
            >
              🖼️ Grid View
            </button>
            <button
              className={styles.viewToggleBtn}
              style={{ fontWeight: viewMode === 'json' ? 'bold' : 'normal' }}
              onClick={() => setViewMode('json')}
            >
              📋 JSON View
            </button>
          </div>
        </div>

        {/* Grid View */}
        {loading ? (
          <div style={{ textAlign: 'center', padding: '60px 0' }}>
            <Spin size="large" />
            <div style={{ marginTop: '16px', color: '#8c8c8c' }}>Đang thực hiện truy vấn Vector + Siêu dữ liệu...</div>
          </div>
        ) : viewMode === 'grid' ? (
          <>
            <div className={styles.grid}>
              {pagedResults.map((item, idx) => renderCard(item, (page - 1) * PAGE_SIZE + idx + 1))}
            </div>

            {results.length > PAGE_SIZE && (
              <div style={{ textAlign: 'center', marginTop: '24px' }}>
                <Pagination
                  current={page}
                  pageSize={PAGE_SIZE}
                  total={results.length}
                  onChange={setPage}
                  showSizeChanger={false}
                />
              </div>
            )}
          </>
        ) : (
          <div style={{ background: '#1e1e1e', color: '#d4d4d4', padding: '16px', borderRadius: '8px', overflowX: 'auto', maxHeight: '600px' }}>
            <pre style={{ margin: 0, fontSize: '12px', fontFamily: 'monospace' }}>
              {JSON.stringify(results.map(r => ({ video_id: r.video_id, frame_id: r.frame_id, score: r.score, frame_stamp: r.frame_stamp, ocr_text: r.ocr_text, asr_text: r.asr_text })), null, 2)}
            </pre>
          </div>
        )}
      </main>

      {/* Answer Modals */}
      {ansOpen && ansInf && taskType === 'kis' && (
        <AnsboxKIS inf={ansInf} onClose={() => { setAnsOpen(false); setAnsInf(null) }} />
      )}
      {ansOpen && ansInf && taskType === 'qa' && (
        <AnsboxQA inf={ansInf} onClose={() => { setAnsOpen(false); setAnsInf(null) }} />
      )}
      {ansOpen && ansInf && taskType === 'trake' && (
        <AnsboxTRAKE inf={ansInf} onClose={() => { setAnsOpen(false); setAnsInf(null) }} />
      )}

      {/* YouTube Player Modal */}
      {ytUrl && (
        <YoutubePlayer url={ytUrl} onClose={() => setYtUrl(null)} />
      )}
    </div>
  )
}
