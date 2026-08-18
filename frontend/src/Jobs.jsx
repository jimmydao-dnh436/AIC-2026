// Jobs.jsx — AIC 2026 Main Search Component
// Khong su dung icon/emoji tren giao dien theo yeu cau cua nguoi dung
import { useEffect, useState, useCallback } from 'react'
import { Select, Tag, Pagination, Spin, Tooltip, message } from 'antd'
import { checkHealth, listVideos, searchFrames, answerQA, alignTRAKE } from './api.js'
import Infor from './Infor.jsx'
import YoutubePlayer from './YoutubePlayer.jsx'
import AnsboxKIS from './AnsboxKIS.jsx'
import AnsboxQA from './AnsboxQA.jsx'
import AnsboxTRAKE from './AnsboxTRAKE.jsx'
import styles from './Jobs.module.css'

const { Option } = Select

// ── Task types (Khong dung icon) ─────────────────────────────────────────────
const TASK_TYPES = [
  { key: 'kis',   label: '1. Textual KIS', desc: 'Tim kiem 1 khung hinh duy nhat tu mo ta van ban' },
  { key: 'qa',    label: '2. Q&A',         desc: 'Hoi - Dap va trich xuat 1 cau tra loi tu video' },
  { key: 'trake', label: '3. TRAKE',       desc: 'Can chinh chuoi su kien Event 1..4 theo thoi gian' },
]

// ── Chuan hoa ket qua tra ve tu API ──────────────────────────────────────────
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

  // Tu dong trich xuat Thumbnail truc tiep tu YouTube Video URL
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
  const [model,         setModel]         = useState('jina')
  const [showAdvanced,  setShowAdvanced]  = useState(false)
  const [showPortfolio, setShowPortfolio] = useState(false)

  // ── Results ───────────────────────────────────────────────────────────────
  const [results,     setResults]     = useState([])
  const [qaResult,    setQaResult]    = useState(null)
  const [trakeResult, setTrakeResult] = useState(null)
  const [loading,     setLoading]     = useState(false)
  const [page,        setPage]        = useState(1)
  const [viewMode,    setViewMode]    = useState('grid') // 'grid' | 'json'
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
      message.warning('Vui lòng nhập nội dung mô tả hoặc câu hỏi để tìm kiếm!')
      return
    }

    setLoading(true)
    setPage(1)
    setResults([])
    setQaResult(null)
    setTrakeResult(null)

    try {
      if (taskType === 'qa') {
        const resp = await answerQA({
          question: queryText.trim(),
          video_id_filter: videoIdFilter || undefined,
          top_k: Number(topK) || 20,
        })
        const qaData = resp.data || {}
        if (qaData.ok === false) {
          message.warning(qaData.error || 'Không tìm thấy dữ liệu trả lời phù hợp.')
          setQaResult(null)
        } else {
          setQaResult(qaData)
          message.success('Đã tìm thấy đáp án và khung hình bằng chứng!')
        }
        const raw = qaData.candidate_frames ?? qaData.results ?? []
        const norm = raw.map(normalizeResult).filter(Boolean)
        setResults(norm)
      } else if (taskType === 'trake') {
        const events = queryText
          .split(/[#;\n]+/)
          .map(s => s.trim())
          .filter(Boolean)

        if (events.length === 0) {
          message.warning('Vui lòng nhập các sự kiện cách nhau bằng dấu # hoặc xuống dòng!')
          return
        }

        const resp = await alignTRAKE({
          event_descriptions: events,
          top_k_videos: 5,
          max_submissions: 100,
        })
        const trakeData = resp.data || {}
        if (trakeData.ok === false) {
          message.warning(trakeData.error || 'Không tìm thấy video phù hợp cho chuỗi sự kiện.')
          setTrakeResult(null)
        } else {
          setTrakeResult(trakeData)
          const aligned = trakeData.stage2_alignment?.aligned_events || []
          const norm = aligned.map(normalizeResult).filter(Boolean)
          setResults(norm)
          message.success('Đã căn chỉnh thành công chuỗi sự kiện TRAKE!')
        }
      } else {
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
      }
    } catch (err) {
      message.error('Lỗi kết nối API: ' + (err?.response?.data?.detail ?? err.message))
    } finally {
      setLoading(false)
    }
  }, [queryText, ocrQuery, asrQuery, topK, videoIdFilter, taskType, model])

  const handleKey = e => {
    if (e.key === 'Enter') {
      if (taskType === 'trake') {
        if (e.ctrlKey || e.metaKey) {
          e.preventDefault()
          doSearch()
        }
      } else {
        e.preventDefault()
        doSearch()
      }
    }
  }

  const doClear = () => {
    setQueryText(''); setOcrQuery(''); setAsrQuery(''); setVideoIdFilter('')
    setResults([]); setPage(1); setQaResult(null); setTrakeResult(null)
  }

  const copyResultPair = (item) => {
    const text = `${item.video_id}, ${item.frame_id}`
    navigator.clipboard.writeText(text)
    message.success(`Đã copy: ${text}`)
  }

  // ── Paged results ─────────────────────────────────────────────────────────
  const pagedResults = results.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)

  // ── Render card (Khong dung icon) ─────────────────────────────────────────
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
          <div className={styles.cardIds} style={{ background: '#f0f5ff', padding: '6px 10px', borderRadius: '6px' }}>
            <span className={styles.videoId} style={{ color: '#1677ff', fontWeight: 'bold' }}>{item.video_id}</span>
            <span className={styles.frameId} style={{ color: '#eb2f96', fontWeight: 'bold', marginLeft: '6px' }}>Frame: {item.frame_id}</span>
            <span className={styles.frameTime} style={{ marginLeft: 'auto' }}>{formatTime(item.frame_stamp)} ({infor.mstime}ms)</span>
          </div>

          {/* Score bar */}
          <div className={styles.scoreBar} style={{ marginTop: '8px' }}>
            <div className={styles.scoreBarFill} style={{ width: `${Math.min(item.score * 100, 100)}%` }} />
          </div>

          {/* Metadata OCR / ASR Tags */}
          <div className={styles.tagRow} style={{ marginTop: '8px' }}>
            {item.ocr_text && (
              <Tag color="orange" className={styles.tagOcr} title={item.ocr_text}>
                OCR: {item.ocr_text.length > 25 ? item.ocr_text.slice(0, 25) + '...' : item.ocr_text}
              </Tag>
            )}
            {item.asr_text && (
              <Tag color="green" className={styles.tagAsr} title={item.asr_text}>
                ASR: {item.asr_text.length > 25 ? item.asr_text.slice(0, 25) + '...' : item.asr_text}
              </Tag>
            )}
          </div>

          {/* Actions */}
          <div className={styles.cardActions} style={{ marginTop: '12px', display: 'flex', gap: '6px', alignItems: 'center' }}>
            <button
              className={styles.cardBtn}
              style={{ flex: 1.2, background: '#52c41a', color: '#fff', border: 'none', height: '32px' }}
              onClick={() => copyResultPair(item)}
            >
              Copy ({item.video_id}, {item.frame_id})
            </button>
            {item.video_url && (
              <button
                className={styles.cardBtn}
                style={{ flex: 0.8, background: '#fff', color: '#1677ff', border: '1px solid #91caff', height: '32px' }}
                onClick={() => setYtUrl({ url: item.video_url, start: Math.max(0, (item.frame_stamp || 0) - 2) })}
              >
                Play
              </button>
            )}
            <button
              className={styles.cardBtn}
              style={{ flex: 1, background: '#1677ff', color: '#fff', border: 'none', height: '32px' }}
              onClick={() => {
                setAnsInf({
                  type: 'kis',
                  item: item,
                  video_id: item.video_id,
                  frame_id: item.frame_id,
                  fps: item.fps,
                  submission_code: `${item.video_id}, ${item.frame_id}`
                })
                setAnsOpen(true)
              }}
            >
              Nop KIS
            </button>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className={styles.app}>
      {/* Top Navbar */}
      <header className={styles.header}>
        <div className={styles.navRow}>
          <div className={styles.logoGroup}>
            <span className={styles.logoText}>AIC 2026 MULTIMODAL RETRIEVAL</span>
            <span className={styles.systemBadge}>
              MODEL: <strong style={{ color: '#1677ff' }}>{serverModel}</strong>
            </span>
            {apiOk !== null && (
              <span className={styles.systemBadge} style={{ color: apiOk ? '#52c41a' : '#ff4d4f' }}>
                {apiOk ? 'API ONLINE' : 'API OFFLINE'}
              </span>
            )}
          </div>

          {/* Task Type Switcher (Khong dung icon) */}
          <div className={styles.tabGroup}>
            {TASK_TYPES.map(t => (
              <button
                key={t.key}
                className={`${styles.tabBtn} ${taskType === t.key ? styles.tabActive : ''}`}
                onClick={() => {
                  setTaskType(t.key)
                  setResults([])
                  setQaResult(null)
                  setTrakeResult(null)
                }}
              >
                {t.label}
              </button>
            ))}
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
            <div>
              <span style={{ fontSize: '12px', color: '#8c8c8c', marginRight: '6px' }}>Top K:</span>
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
          {/* Main Search Input */}
          <div className={styles.searchInputs}>
            <div className={styles.inputRow}>
              <div className={styles.inputLabel}>
                {taskType === 'qa'
                  ? 'Cau hoi Video Q&A (Video Question Answering):'
                  : taskType === 'trake'
                  ? 'Chuoi cac su kien tuan tu TRAKE (cach nhau boi dau # hoac xuong dong):'
                  : 'Mo ta su kien bang van ban (Textual Event Description):'}
              </div>
              <div style={{ display: 'flex', gap: '10px', alignItems: taskType === 'trake' ? 'flex-start' : 'center' }}>
                {taskType === 'trake' ? (
                  <textarea
                    className={styles.searchBar}
                    rows={3}
                    style={{
                      flex: 1,
                      minHeight: '72px',
                      padding: '10px 14px',
                      fontSize: '14.5px',
                      borderRadius: '8px',
                      border: '1.5px solid #1677ff',
                      resize: 'vertical',
                      lineHeight: '1.5',
                      fontFamily: 'inherit'
                    }}
                    placeholder={'Nhap chuoi su kien tuan tu (moi su kien 1 dong bang phim Enter, hoac ngan cach boi dau #)...'}
                    value={queryText}
                    onChange={e => setQueryText(e.target.value)}
                    onKeyDown={handleKey}
                    autoFocus
                  />
                ) : (
                  <input
                    className={styles.searchBar}
                    style={{
                      flex: 1,
                      height: '44px',
                      padding: '0 16px',
                      fontSize: '14.5px',
                      borderRadius: '8px',
                      border: taskType === 'qa' ? '1.5px solid #722ed1' : '1.5px solid #1677ff'
                    }}
                    placeholder={
                      taskType === 'qa'
                        ? 'Nhap cau hoi Video Q&A (vi du: co bao nhieu nguoi chet va bi thuong trong vu tai nan co nhieu xe?)...'
                        : 'Nhap mo ta su kien tu nhien (vi du: Tim video ve mot chiec xe o to mau do chay tren duong pho)...'
                    }
                    value={queryText}
                    onChange={e => setQueryText(e.target.value)}
                    onKeyDown={handleKey}
                    autoFocus
                  />
                )}
                <button
                  className={styles.btnPrimary}
                  style={{
                    height: taskType === 'trake' ? '72px' : '44px',
                    padding: '0 24px',
                    fontSize: '14px',
                    fontWeight: 'bold',
                    backgroundColor: taskType === 'qa' ? '#722ed1' : '#1677ff',
                    minWidth: '130px'
                  }}
                  onClick={doSearch}
                  disabled={loading}
                >
                  {loading ? <Spin size="small" /> : 'Search'}
                </button>
                <button
                  className={styles.btnSecondary}
                  style={{ height: taskType === 'trake' ? '72px' : '44px', padding: '0 18px' }}
                  onClick={doClear}
                >
                  Reset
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
                {showAdvanced ? 'Thu gon thong tin bo tro' : 'Them thong tin bo tro (OCR Text / ASR Speech / Loc Video ID)'}
              </button>

              {showAdvanced && (
                <div style={{ background: '#fafafa', border: '1px dashed #d9d9d9', borderRadius: '8px', padding: '12px 16px', marginTop: '8px', display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '12px' }}>
                  <div>
                    <div className={styles.inputLabel}>Tu khoa OCR (chu tren hinh):</div>
                    <input
                      className={styles.searchBar}
                      style={{ width: '100%', padding: '6px 10px', fontSize: '13px' }}
                      placeholder="vi du: HOP BAO, VINH PHU..."
                      value={ocrQuery}
                      onChange={e => setOcrQuery(e.target.value)}
                      onKeyDown={handleKey}
                    />
                  </div>

                  <div>
                    <div className={styles.inputLabel}>Tu khoa ASR (loi thoai):</div>
                    <input
                      className={styles.searchBar}
                      style={{ width: '100%', padding: '6px 10px', fontSize: '13px' }}
                      placeholder="vi du: sut lun, nong nghiep..."
                      value={asrQuery}
                      onChange={e => setAsrQuery(e.target.value)}
                      onKeyDown={handleKey}
                    />
                  </div>

                  <div>
                    <div className={styles.inputLabel}>Loc theo Video ID:</div>
                    <Select
                      allowClear
                      showSearch
                      placeholder="Tat ca video (hoac chon L21_V001...)"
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

        {/* ── AI QA Answer Banner (Khong dung icon) ── */}
        {qaResult && qaResult.ok && qaResult.answer && (
          <div style={{
            background: 'linear-gradient(135deg, #f9f0ff 0%, #e6f7ff 100%)',
            border: '1.5px solid #d3adf7',
            borderRadius: '10px',
            padding: '16px 20px',
            marginBottom: '18px',
            boxShadow: '0 2px 8px rgba(114, 46, 209, 0.08)'
          }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '8px' }}>
              <div style={{ fontSize: '16px', fontWeight: 'bold', color: '#722ed1' }}>
                DAP AN SUY LUAN TU VIDEO (GEMINI LLM):
              </div>
              <Tag color="purple" style={{ fontSize: '13px', padding: '2px 8px', fontWeight: 'bold' }}>
                Do chinh xac cao
              </Tag>
            </div>

            <div style={{ fontSize: '20px', fontWeight: 'bold', color: '#1f1f1f', marginBottom: '8px' }}>
              Dap an: <span style={{ color: '#722ed1' }}>{qaResult.answer}</span>
            </div>

            {qaResult.evidence_frame && (
              <div style={{ fontSize: '13.5px', color: '#595959', display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: '14px', marginTop: '6px', background: '#fff', padding: '8px 12px', borderRadius: '6px', border: '1px solid #efdbff' }}>
                <span><strong>Khung hinh bang chung:</strong> Video <code>{qaResult.evidence_frame.video_id}</code> | Frame <code>{qaResult.evidence_frame.frame_id}</code> ({qaResult.evidence_frame.frame_stamp}s)</span>
                {qaResult.evidence_frame.ocr_text && <span><em>OCR: "{qaResult.evidence_frame.ocr_text.slice(0, 65)}..."</em></span>}
              </div>
            )}

            <div style={{ marginTop: '12px', display: 'flex', gap: '10px', alignItems: 'center', flexWrap: 'wrap' }}>
              {qaResult.evidence_frame && qaResult.evidence_frame.video_url && (
                <button
                  className={styles.btnAction}
                  style={{ background: '#1677ff', color: '#fff', border: 'none', padding: '6px 14px', borderRadius: '6px', cursor: 'pointer', fontWeight: 'bold' }}
                  onClick={() => setYtUrl({ url: qaResult.evidence_frame.video_url, start: Math.max(0, (qaResult.evidence_frame.frame_stamp || 0) - 2) })}
                >
                  Phat Video tai Bang chung
                </button>
              )}
              <button
                className={styles.btnAction}
                style={{ background: '#52c41a', color: '#fff', border: 'none', padding: '6px 14px', borderRadius: '6px', cursor: 'pointer', fontWeight: 'bold' }}
                onClick={() => {
                  navigator.clipboard.writeText(qaResult.submission_code)
                  message.success(`Da copy ma nop: ${qaResult.submission_code}`)
                }}
              >
                Copy Ma Nop QA: {qaResult.submission_code}
              </button>
              <button
                className={styles.btnAction}
                style={{ background: '#722ed1', color: '#fff', border: 'none', padding: '6px 14px', borderRadius: '6px', cursor: 'pointer', fontWeight: 'bold' }}
                onClick={() => {
                  setAnsInf({
                    type: 'qa',
                    item: qaResult.evidence_frame || {},
                    answer: qaResult.answer,
                    submission_code: qaResult.submission_code
                  })
                  setAnsOpen(true)
                }}
              >
                Mo Form Nop QA
              </button>
            </div>
          </div>
        )}

        {/* ── TRAKE DEDICATED SEQUENTIAL EVENT TIMELINE DASHBOARD ── */}
        {taskType === 'trake' && trakeResult && trakeResult.ok && (
          <div style={{
            background: '#ffffff',
            border: '1.5px solid #91caff',
            borderRadius: '12px',
            padding: '20px',
            marginBottom: '24px',
            boxShadow: '0 4px 16px rgba(22, 119, 255, 0.08)'
          }}>
            {/* TRAKE Header */}
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '10px', borderBottom: '1px solid #e6f4ff', paddingBottom: '12px', marginBottom: '16px' }}>
              <div style={{ fontSize: '17px', fontWeight: 'bold', color: '#1677ff' }}>
                KET QUA TRAKE
              </div>
              <Tag color="blue" style={{ fontSize: '13.5px', padding: '3px 12px', fontWeight: 'bold' }}>
                Target Video: {trakeResult.stage1_retrieval?.selected_video_id || trakeResult.submission?.video_id}
              </Tag>
            </div>

            {/* Official BTC Submission Code Banner (English + Blue/White Theme) */}
            <div style={{ background: '#f0f5ff', border: '1.5px dashed #adc6ff', padding: '12px 16px', borderRadius: '8px', marginBottom: '18px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '10px' }}>
              <div>
                <span style={{ fontSize: '13px', color: '#0958d9', fontWeight: 'bold', marginRight: '8px' }}>BTC SUBMISSION CODE (Format: video_id, f1, f2...):</span>
                <code style={{ fontSize: '16px', color: '#1677ff', fontWeight: 'bold', fontFamily: 'monospace' }}>
                  {trakeResult.submission?.submission_code}
                </code>
              </div>
              <div style={{ display: 'flex', gap: '8px' }}>
                <button
                  className={styles.btnAction}
                  style={{ background: '#52c41a', color: '#fff', border: 'none', padding: '6px 14px', borderRadius: '6px', cursor: 'pointer', fontWeight: 'bold' }}
                  onClick={() => {
                    navigator.clipboard.writeText(trakeResult.submission.submission_code)
                    message.success(`Copied: ${trakeResult.submission.submission_code}`)
                  }}
                >
                  Copy Submission Code
                </button>
                <button
                  className={styles.btnAction}
                  style={{ background: '#1677ff', color: '#fff', border: 'none', padding: '6px 14px', borderRadius: '6px', cursor: 'pointer', fontWeight: 'bold' }}
                  onClick={() => {
                    setAnsInf({
                      type: 'trake',
                      video_id: trakeResult.submission.video_id,
                      submission_code: trakeResult.submission.submission_code,
                      frames: trakeResult.stage2_alignment?.aligned_events?.map(e => e.frame_id) || []
                    })
                    setAnsOpen(true)
                  }}
                >
                  Submit TRAKE
                </button>
                <button
                  className={styles.btnAction}
                  style={{ background: '#0958d9', color: '#fff', border: 'none', padding: '6px 14px', borderRadius: '6px', cursor: 'pointer' }}
                  onClick={() => setShowPortfolio(!showPortfolio)}
                >
                  {showPortfolio ? 'Hide 100 Portfolio' : 'View 100 Portfolio (R@k)'}
                </button>
              </div>
            </div>

            {/* Sequential Event Timeline Cards Flow (Hàng ngang nối nhau) */}
            <div style={{
              display: 'grid',
              gridTemplateColumns: `repeat(${trakeResult.stage2_alignment?.aligned_events?.length || 4}, 1fr)`,
              gap: '14px',
              overflowX: 'auto',
              paddingBottom: '10px'
            }}>
              {trakeResult.stage2_alignment?.aligned_events?.map((ev, idx) => {
                const imgUrl = makeImageUrl(ev)
                return (
                  <div key={idx} style={{
                    background: '#ffffff',
                    border: '1.5px solid #d9e8ff',
                    borderRadius: '10px',
                    overflow: 'hidden',
                    display: 'flex',
                    flexDirection: 'column',
                    boxShadow: '0 2px 6px rgba(0,0,0,0.04)'
                  }}>
                    {/* Event Header */}
                    <div style={{ background: '#1677ff', color: '#fff', padding: '6px 12px', fontWeight: 'bold', fontSize: '13px', display: 'flex', justifyContent: 'space-between' }}>
                      <span>Event {ev.event_index}</span>
                      <span style={{ fontSize: '11.5px', background: 'rgba(255,255,255,0.25)', padding: '1px 6px', borderRadius: '4px' }}>
                        {(ev.similarity_score * 100).toFixed(1)}%
                      </span>
                    </div>

                    {/* Thumbnail */}
                    <div style={{ height: '140px', background: '#f0f0f0', position: 'relative' }}>
                      {imgUrl ? (
                        <img
                          src={imgUrl}
                          alt=""
                          style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                          onError={e => { e.currentTarget.style.display = 'none' }}
                        />
                      ) : (
                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100%', color: '#8c8c8c' }}>
                          {ev.video_id}
                        </div>
                      )}
                      <span style={{
                        position: 'absolute',
                        bottom: '6px',
                        right: '6px',
                        background: 'rgba(0,0,0,0.7)',
                        color: '#fff',
                        fontSize: '11px',
                        padding: '2px 6px',
                        borderRadius: '4px'
                      }}>
                        {formatTime(ev.frame_stamp)}
                      </span>
                    </div>

                    {/* Event Details */}
                    <div style={{ padding: '10px 12px', flex: 1, display: 'flex', flexDirection: 'column', gap: '6px' }}>
                      <div style={{ fontSize: '12.5px', color: '#262626', fontWeight: '500', minHeight: '36px' }}>
                        "{ev.event_description}"
                      </div>
                      <div style={{ background: '#e6f7ff', padding: '4px 8px', borderRadius: '4px', fontSize: '12px', color: '#0958d9', display: 'flex', justifyContent: 'space-between' }}>
                        <span>Frame: <strong>{ev.frame_id}</strong></span>
                        <span>{ev.frame_stamp}s ({ev.timestamp_ms}ms)</span>
                      </div>
                      {ev.ocr_text && (
                        <div style={{ fontSize: '11px', color: '#0958d9', background: '#f0f5ff', padding: '4px 6px', borderRadius: '4px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={ev.ocr_text}>
                          OCR: {ev.ocr_text}
                        </div>
                      )}
                    </div>

                    {/* Card Footer Actions */}
                    <div style={{ padding: '8px 12px', background: '#f5f5f5', borderTop: '1px solid #f0f0f0', display: 'flex', gap: '6px' }}>
                      {ev.video_url && (
                        <button
                          style={{ flex: 1, padding: '4px 0', fontSize: '11.5px', background: '#1677ff', color: '#fff', border: 'none', borderRadius: '4px', cursor: 'pointer', fontWeight: 'bold' }}
                          onClick={() => setYtUrl({ url: ev.video_url, start: Math.max(0, ev.frame_stamp - 2) })}
                        >
                          Play Video
                        </button>
                      )}
                      <button
                        style={{ flex: 1, padding: '4px 0', fontSize: '11.5px', background: '#fff', border: '1px solid #adc6ff', color: '#1677ff', borderRadius: '4px', cursor: 'pointer', fontWeight: '500' }}
                        onClick={() => {
                          setSelectedFrame(ev)
                          setInforOpen(true)
                        }}
                      >
                        Details
                      </button>
                    </div>
                  </div>
                )
              })}
            </div>

            {/* Collapsible 100 Variations Portfolio Table */}
            {showPortfolio && trakeResult.submission?.all_submissions && (
              <div style={{ marginTop: '20px', borderTop: '1px solid #e6f4ff', paddingTop: '16px' }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '10px' }}>
                  <div style={{ fontSize: '15px', fontWeight: 'bold', color: '#1f1f1f' }}>
                    DANH SACH 100 BIEN THE NOP BAI (PORTFOLIO VARIATIONS — TOI UU FINAL SCORE R@k):
                  </div>
                  <Tag color="blue">{trakeResult.submission.portfolio_strategy}</Tag>
                </div>
                <div style={{ maxHeight: '280px', overflowY: 'auto', border: '1px solid #d9d9d9', borderRadius: '6px' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px', textAlign: 'left' }}>
                    <thead style={{ background: '#fafafa', borderBottom: '1px solid #d9d9d9', position: 'sticky', top: 0 }}>
                      <tr>
                        <th style={{ padding: '8px 12px', width: '60px' }}>Rank</th>
                        <th style={{ padding: '8px 12px' }}>Ma Nop Chuan BTC (&lt;video_id&gt;, &lt;f1&gt;, &lt;f2&gt;, ...)</th>
                        <th style={{ padding: '8px 12px', width: '140px' }}>Confidence Score</th>
                        <th style={{ padding: '8px 12px', width: '100px', textAlign: 'center' }}>Thao tac</th>
                      </tr>
                    </thead>
                    <tbody>
                      {trakeResult.submission.all_submissions.map((sub, sIdx) => (
                        <tr key={sIdx} style={{ borderBottom: '1px solid #f0f0f0', background: sIdx === 0 ? '#fffbe6' : '#fff' }}>
                          <td style={{ padding: '8px 12px', fontWeight: sIdx === 0 ? 'bold' : 'normal' }}>#{sIdx + 1}</td>
                          <td style={{ padding: '8px 12px', fontFamily: 'monospace', color: '#1677ff', fontWeight: sIdx === 0 ? 'bold' : 'normal' }}>
                            {sub.submission_code}
                          </td>
                          <td style={{ padding: '8px 12px', color: '#8c8c8c' }}>{sub.confidence_score}</td>
                          <td style={{ padding: '8px 12px', textAlign: 'center' }}>
                            <button
                              style={{ background: '#52c41a', color: '#fff', border: 'none', padding: '3px 8px', borderRadius: '4px', fontSize: '11px', cursor: 'pointer' }}
                              onClick={() => {
                                navigator.clipboard.writeText(sub.submission_code)
                                message.success(`Da copy Rank #${sIdx + 1}: ${sub.submission_code}`)
                              }}
                            >
                              Copy
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Results Header (For KIS and Q&A) */}
        {taskType !== 'trake' && (
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '14px' }}>
            <div style={{ fontSize: '14px', color: '#595959' }}>
              Ket qua tim kiem: <strong style={{ color: '#262626' }}>{results.length}</strong> khung hinh
              {videoIdFilter && ` (trong Video: ${videoIdFilter})`}
            </div>

            <div style={{ display: 'flex', gap: '8px' }}>
              <button
                className={styles.viewToggleBtn}
                style={{ fontWeight: viewMode === 'grid' ? 'bold' : 'normal' }}
                onClick={() => setViewMode('grid')}
              >
                Grid View
              </button>
              <button
                className={styles.viewToggleBtn}
                style={{ fontWeight: viewMode === 'json' ? 'bold' : 'normal' }}
                onClick={() => setViewMode('json')}
              >
                JSON View
              </button>
            </div>
          </div>
        )}

        {/* Grid View for KIS & Q&A */}
        {taskType !== 'trake' && (
          loading ? (
            <div style={{ textAlign: 'center', padding: '60px 0' }}>
              <Spin size="large" />
              <div style={{ marginTop: '16px', color: '#8c8c8c' }}>Dang thuc hien truy van Vector + Sieu du lieu...</div>
            </div>
          ) : viewMode === 'grid' ? (
            <>
              <div className={styles.grid}>
                {pagedResults.map((item, idx) => renderCard(item, (page - 1) * PAGE_SIZE + idx + 1))}
              </div>

              {results.length > PAGE_SIZE && (
                <div style={{ display: 'flex', justifyContent: 'center', margin: '28px 0' }}>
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
            <div style={{ background: '#1f1f1f', padding: '16px', borderRadius: '8px', color: '#52c41a', fontFamily: 'monospace', maxHeight: '500px', overflowY: 'auto' }}>
              <pre>{JSON.stringify(results, null, 2)}</pre>
            </div>
          )
        )}
      </main>

      {/* Modals */}
      {inforOpen && selectedFrame && (
        <Infor
          open={inforOpen}
          onClose={() => setInforOpen(false)}
          data={selectedFrame}
        />
      )}

      {ytUrl && (
        <YoutubePlayer
          url={typeof ytUrl === 'string' ? ytUrl : ytUrl.url}
          start={typeof ytUrl === 'object' ? ytUrl.start : 0}
          onClose={() => setYtUrl(null)}
        />
      )}

      {ansOpen && ansInf && (
        <>
          {taskType === 'kis' && (
            <AnsboxKIS
              open={ansOpen}
              onClose={() => setAnsOpen(false)}
              infor={ansInf}
            />
          )}
          {taskType === 'qa' && (
            <AnsboxQA
              open={ansOpen}
              onClose={() => setAnsOpen(false)}
              infor={ansInf}
              suggestedAnswer={qaResult?.answer || ''}
            />
          )}
          {taskType === 'trake' && (
            <AnsboxTRAKE
              open={ansOpen}
              onClose={() => setAnsOpen(false)}
              inf={ansInf}
            />
          )}
        </>
      )}
    </div>
  )
}
