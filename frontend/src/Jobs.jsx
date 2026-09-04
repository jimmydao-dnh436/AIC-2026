// Jobs.jsx — AIC-2026 Multimodal Retrieval & Reasoning Dashboard
// Hoan toan tach biet 3 Tab (KIS, Q&A, TRAKE), Chuan hoa Format Copy & Khong dung icon
import React, { useState, useEffect, useCallback } from 'react'
import { message, Pagination, Select, Spin, Tag } from 'antd'
import styles from './Jobs.module.css'
import Infor from './Infor'
import YoutubePlayer from './YoutubePlayer'
import AnsboxKIS from './AnsboxKIS'
import AnsboxQA from './AnsboxQA'
import AnsboxTRAKE from './AnsboxTRAKE'
import { searchFrames, listVideos, checkHealth, answerQA, alignTRAKE } from './api'

const { Option } = Select

// ── Task types (Khong dung icon) ─────────────────────────────────────────────
const TASK_TYPES = [
  { key: 'kis',   label: '1. Textual KIS', desc: 'Tim kiem 1 khung hinh duy nhat tu mo ta van ban' },
  { key: 'qa',    label: '2. Q&A',         desc: 'Hoi - Dap va trich xuat 1 cau tra loi tu video' },
  { key: 'trake', label: '3. TRAKE',       desc: 'Can chinh chuoi su kien Event 1..4 theo thoi gian' },
]

// ── Chuan hoa ket qua tra ve tu API (Ho tro ca Flat va Nested Dict) ───────────
function normalizeResult(r) {
  if (!r) return null
  const payload = r.payload ?? r
  return {
    point_id:        r.point_id ?? r.id ?? r.idx ?? String(Math.random()),
    score:           r.score ?? r.similarity_score ?? 1,
    video_id:        r.video_id ?? payload.video_id ?? r.L ?? '',
    frame_id:        r.frame_id ?? payload.frame_id ?? r.idx ?? 0,
    objects:         payload.objects ?? r.objects ?? [],
    colors:          payload.colors ?? r.colors ?? [],
    ocr_text:        payload.ocr_text ?? r.ocr_text ?? r.text ?? '',
    asr_text:        payload.asr_text ?? r.asr_text ?? '',
    text_desc:       payload.text_description ?? r.text_description ?? '',
    video_url:       payload.video_url ?? r.video_url ?? null,
    frame_stamp:     payload.frame_stamp ?? r.frame_stamp ?? null,
    fps:             payload.fps ?? r.fps ?? 25,
    path:            payload.path ?? r.path ?? null,
    answer:          r.answer ?? payload.answer ?? '',
    submission_code: r.submission_code ?? payload.submission_code ?? '',
    _raw:            r,
  }
}

function makeImageUrl(item) {
  if (!item) return null
  if (item.path && String(item.path).startsWith('http')) return item.path

  // Trich xuat thumbnail tu YouTube URL
  if (item.video_url) {
    const m = String(item.video_url).match(/(?:v=|\/embed\/|\.be\/)([\w-]{11})/)
    if (m) {
      return `https://img.youtube.com/vi/${m[1]}/hqdefault.jpg`
    }
  }
  if (item.path) {
    return `http://localhost:8080/${String(item.path).replace(/^\/+/, '')}`
  }
  return null
}

function formatTime(sec) {
  if (sec == null || isNaN(sec)) return '--:--'
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

export default function Jobs() {
  // ── Tab Active ─────────────────────────────────────────────────────────────
  const [taskType, setTaskType] = useState('kis')

  // ── Tab 1: KIS Independent State ───────────────────────────────────────────
  const [kisQuery,       setKisQuery]       = useState('')
  const [kisOcrQuery,    setKisOcrQuery]    = useState('')
  const [kisAsrQuery,    setKisAsrQuery]    = useState('')
  const [kisVideoFilter, setKisVideoFilter] = useState('')
  const [kisResults,     setKisResults]     = useState([])
  const [kisPage,        setKisPage]        = useState(1)
  const [kisLoading,     setKisLoading]     = useState(false)
  const [kisAdvanced,    setKisAdvanced]    = useState(false)

  // ── Tab 2: QA Independent State (Pure Evidence Retrieval + User Answer) ────
  const [qaQuery,        setQaQuery]        = useState('')
  const [qaOcrQuery,     setQaOcrQuery]     = useState('')
  const [qaAsrQuery,     setQaAsrQuery]     = useState('')
  const [qaVideoFilter,  setQaVideoFilter]  = useState('')
  const [qaUserAnswer,   setQaUserAnswer]   = useState('')
  const [qaAnswers,      setQaAnswers]      = useState({})
  const [qaResult,       setQaResult]       = useState(null)
  const [qaResults,      setQaResults]      = useState([])
  const [qaLoading,      setQaLoading]      = useState(false)
  const [qaAdvanced,     setQaAdvanced]     = useState(false)

  // ── Tab 3: TRAKE Independent State (Alignment + Full Span Keyframes) ───────
  const [trakeQuery,     setTrakeQuery]     = useState('')
  const [trakeOcrQuery,  setTrakeOcrQuery]  = useState('')
  const [trakeAsrQuery,  setTrakeAsrQuery]  = useState('')
  const [trakeResult,    setTrakeResult]    = useState(null)
  const [trakeResults,   setTrakeResults]   = useState([])
  const [trakeLoading,   setTrakeLoading]   = useState(false)
  const [trakeAdvanced,  setTrakeAdvanced]  = useState(false)
  const [showPortfolio,  setShowPortfolio]  = useState(false)
  const [trakeParsed,    setTrakeParsed]    = useState(null)  // { overall, events[] }

  // ── Global App State ───────────────────────────────────────────────────────
  const [videoIds,      setVideoIds]      = useState([])
  const [topK,          setTopK]          = useState(50)
  const [model,         setModel]         = useState('jina')
  const [viewMode,      setViewMode]      = useState('grid')
  const PAGE_SIZE = 20

  // ── Modals ─────────────────────────────────────────────────────────────────
  const [selectedFrame, setSelectedFrame] = useState(null)
  const [inforOpen,     setInforOpen]     = useState(false)
  const [ytUrl,         setYtUrl]         = useState(null)
  const [ansOpen,       setAnsOpen]       = useState(false)
  const [ansInf,        setAnsInf]        = useState(null)

  // ── Frame Blacklist (Option B) ─────────────────────────────────────────────
  // Map: key = point_id (string), value = { point_id, video_id, frame_id }
  const _loadBL = (tab) => {
    try { return new Map(JSON.parse(localStorage.getItem(`aic_bl_${tab}`) || '[]')) }
    catch { return new Map() }
  }
  const _saveBL = (tab, m) => {
    try { localStorage.setItem(`aic_bl_${tab}`, JSON.stringify([...m.entries()])) } catch {}
  }

  const [kisBlacklist, setKisBlacklist] = useState(() => _loadBL('kis'))
  const [qaBlacklist,  setQaBlacklist]  = useState(() => _loadBL('qa'))
  const [blExpanded,   setBlExpanded]   = useState(false)

  const activeBlacklist = taskType === 'qa' ? qaBlacklist : kisBlacklist

  const makeBlKey = (item) => String(item.point_id || `${item.video_id}_${item.frame_id}`)

  const addToBlacklist = useCallback((item) => {
    const key = makeBlKey(item)
    const tab = taskType === 'qa' ? 'qa' : 'kis'
    const setter = taskType === 'qa' ? setQaBlacklist : setKisBlacklist
    setter(prev => {
      const next = new Map(prev)
      next.set(key, { point_id: key, video_id: item.video_id, frame_id: item.frame_id })
      _saveBL(tab, next)
      return next
    })
    message.warning(`🚫 Đã loại ${item.video_id} #${item.frame_id} — Search lại để tìm frame mới!`, 3)
  }, [taskType])

  // Thêm toàn bộ danh sách frame hiện tại vào blacklist
  const addAllToBlacklist = useCallback((items) => {
    if (!items || items.length === 0) return
    const tab = taskType === 'qa' ? 'qa' : 'kis'
    const setter = taskType === 'qa' ? setQaBlacklist : setKisBlacklist
    let addedCount = 0
    setter(prev => {
      const next = new Map(prev)
      for (const item of items) {
        const key = makeBlKey(item)
        if (!next.has(key)) {
          next.set(key, { point_id: key, video_id: item.video_id, frame_id: item.frame_id })
          addedCount++
        }
      }
      _saveBL(tab, next)
      return next
    })
    message.warning(`🚫 Đã thêm toàn bộ ${items.length} frame hiện tại vào blacklist! Bấm "Search tìm frame mới" để model tìm tiếp.`, 4)
  }, [taskType])

  const removeFromBlacklist = useCallback((key) => {
    const tab = taskType === 'qa' ? 'qa' : 'kis'
    const setter = taskType === 'qa' ? setQaBlacklist : setKisBlacklist
    setter(prev => {
      const next = new Map(prev)
      next.delete(key)
      _saveBL(tab, next)
      return next
    })
  }, [taskType])

  const clearBlacklist = useCallback((blSize) => {
    const tab = taskType === 'qa' ? 'qa' : 'kis'
    const setter = taskType === 'qa' ? setQaBlacklist : setKisBlacklist
    setter(new Map())
    _saveBL(tab, new Map())
    setBlExpanded(false)
    message.success(`✅ Đã khôi phục toàn bộ ${blSize} frames — kết quả tiếp theo sẽ tìm trần đầy đủ!`)
  }, [taskType])

  const getExcludeIds = (tab) => {
    const bl = tab === 'qa' ? qaBlacklist : kisBlacklist
    return [...bl.keys()]
  }


  // ── CSV Notepad Panel ──────────────────────────────────────────────────────
  const [notepadOpen,  setNotepadOpen]  = useState(true)
  const [notepadLines, setNotepadLines] = useState([])
  const [notepadFile,  setNotepadFile]  = useState('query-1-kis')

  const notepadAppend = (line) => {
    setNotepadLines(prev => {
      if (prev.length >= 100) {
        message.warning('Notepad đã đạt giới hạn 100 dòng theo quy định BTC!')
        return prev
      }
      return [...prev, line]
    })
  }

  const notepadDeleteRow = (idx) => {
    setNotepadLines(prev => prev.filter((_, i) => i !== idx))
  }

  const notepadUpdateRow = (idx, val) => {
    setNotepadLines(prev => prev.map((l, i) => i === idx ? val : l))
  }

  const notepadClearAll = () => {
    if (window.confirm(`Xóa toàn bộ ${notepadLines.length} dòng trong Notepad?`)) {
      setNotepadLines([])
      message.success('Đã xóa toàn bộ Notepad!')
    }
  }

  const notepadExportCsv = () => {
    if (notepadLines.length === 0) {
      message.warning('Notepad trống — không có gì để export!')
      return
    }
    const filename = (notepadFile.trim() || 'output') + '.csv'
    const csvContent = notepadLines.join('\r\n')
    const blob = new Blob(['\uFEFF' + csvContent], { type: 'text/csv;charset=utf-8;' })
    const url  = URL.createObjectURL(blob)
    const a    = document.createElement('a')
    a.href     = url
    a.download = filename
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
    message.success(`Đã export ${notepadLines.length} dòng → ${filename}`)
  }

  // ── Notepad Drag & Drop Reorder ────────────────────────────────────────────
  const dragIdx     = React.useRef(null)  // index đang kéo
  const dragOverIdx = React.useRef(null)  // index đang hover qua
  const [dragOverState, setDragOverState] = useState(null) // để trigger re-render visual

  const notepadReorder = () => {
    const from = dragIdx.current
    const to   = dragOverIdx.current
    if (from === null || to === null || from === to) return
    setNotepadLines(prev => {
      const arr  = [...prev]
      const item = arr.splice(from, 1)[0]
      arr.splice(to, 0, item)
      return arr
    })
    dragIdx.current     = null
    dragOverIdx.current = null
    setDragOverState(null)
  }

  // ── API Health Check ───────────────────────────────────────────────────────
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

  // ── Do Search for KIS ──────────────────────────────────────────────────────
  const doKisSearch = useCallback(async () => {
    if (!kisQuery.trim() && !kisOcrQuery.trim() && !kisAsrQuery.trim()) {
      message.warning('Vui long nhap noi dung mo ta hoac tu khoa OCR/ASR de tim kiem!')
      return
    }
    setKisLoading(true)
    setKisPage(1)
    try {
      const mode = (kisOcrQuery.trim() || kisAsrQuery.trim()) ? 'hybrid' : 'text'
      const excludeIds = getExcludeIds('kis')
      const payload = {
        top_k: Number(topK) || 50,
        video_id_filter: kisVideoFilter || undefined,
        mode: mode,
        task_type: 'kis',
        model: model,
        query_text: kisQuery.trim() || undefined,
        ocr_query: kisOcrQuery.trim() || undefined,
        asr_query: kisAsrQuery.trim() || undefined,
        exclude_point_ids: excludeIds.length > 0 ? excludeIds : undefined,
      }
      const resp = await searchFrames(payload)
      const raw = resp.data?.results ?? []
      const norm = raw.map(normalizeResult).filter(Boolean)
      setKisResults(norm)
      const excludedMsg = excludeIds.length > 0 ? ` (bỏ qua ${excludeIds.length} frame đã loại)` : ''
      message.success(`Tim thay ${norm.length} khung hinh KIS!${excludedMsg}`)
    } catch (err) {
      message.error(err.response?.data?.detail || err.message || 'Loi khi goi API KIS')
    } finally {
      setKisLoading(false)
    }
  }, [kisQuery, kisOcrQuery, kisAsrQuery, kisVideoFilter, topK, model, kisBlacklist])

  // ── Do Search for QA ───────────────────────────────────────────────────────
  const doQaSearch = useCallback(async () => {
    if (!qaQuery.trim() && !qaOcrQuery.trim() && !qaAsrQuery.trim()) {
      message.warning('Vui long nhap cau hoi Video Q&A hoac tu khoa OCR/ASR de tim kiem khung hinh bang chung!')
      return
    }
    setQaLoading(true)
    try {
      const excludeIds = getExcludeIds('qa')
      const resp = await answerQA({
        question: qaQuery.trim(),
        ocr_query: qaOcrQuery.trim() || undefined,
        asr_query: qaAsrQuery.trim() || undefined,
        video_id_filter: qaVideoFilter || undefined,
        top_k: Number(topK) || 20,
        model: model,
        exclude_point_ids: excludeIds.length > 0 ? excludeIds : undefined,
      })
      const qaData = resp.data || {}
      if (qaData.ok === false) {
        message.warning(qaData.error || 'Khong tim thay du lieu phu hop de tra loi.')
      } else {
        setQaResult(qaData)
        const excludedMsg = excludeIds.length > 0 ? ` (bỏ qua ${excludeIds.length} frame đã loại)` : ''
        message.success(`Da tim thay ${qaData.candidate_frames?.length || 0} khung hinh bang chung!${excludedMsg}`)
      }
      const raw = qaData.candidate_frames ?? qaData.results ?? []
      const norm = raw.map(normalizeResult).filter(Boolean)
      setQaResults(norm)
    } catch (err) {
      message.error(err.response?.data?.detail || err.message || 'Loi khi goi API QA')
    } finally {
      setQaLoading(false)
    }
  }, [qaQuery, qaOcrQuery, qaAsrQuery, qaVideoFilter, topK, model, qaBlacklist])

  // ── Parse TRAKE Query — nhận diện format BTC: overall + E1/E2/E3/E4 ────────
  const parseTrakeQuery = useCallback((rawText) => {
    if (!rawText || !rawText.trim()) return { overall: '', events: [] }

    const lines = rawText.split('\n').map(l => l.trim()).filter(Boolean)

    // Pattern nhận diện prefix event: E1:, E2:, 1., 1), - sự kiện 1, * event 1
    const EVENT_RE = /^(?:E\d+[:\.\)]\s*|\d+[:\.\)]\s*|-\s*(?:su kien|event)\s*\d+[:\.\)]?\s*|\*\s*)/i

    // Tách dòng là event descriptions
    const eventLines = []
    const overallLines = []
    let seenEvent = false

    for (const line of lines) {
      if (EVENT_RE.test(line)) {
        seenEvent = true
        // Lấy nội dung sau prefix (bỏ "E1:", "1.", ...)
        const content = line.replace(EVENT_RE, '').trim()
        if (content) eventLines.push(content)
      } else if (!seenEvent) {
        // Trước khi gặp E1 → là overall description
        // Bỏ đoạn hướng dẫn như "tìm các sự kiện sau:", "các sự kiện:"
        if (!/^(tim|find|tìm|các|cac)\s*(cac|các)?\s*(su kien|sự kiện|event)/i.test(line)) {
          overallLines.push(line)
        }
      }
    }

    // Nếu không có event nào theo pattern → fallback: split theo #/;/dòng
    if (eventLines.length === 0) {
      const fallback = rawText.split(/[#;]+|\n/).map(s => s.trim()).filter(Boolean)
      return { overall: '', events: fallback }
    }

    return {
      overall: overallLines.join(' ').trim(),
      events: eventLines,
    }
  }, [])

  // ── Do Search for TRAKE ────────────────────────────────────────────────────
  const doTrakeSearch = useCallback(async () => {
    const parsed = parseTrakeQuery(trakeQuery)
    setTrakeParsed(parsed)

    if (parsed.events.length === 0) {
      message.warning('Vui long nhap cac su kien! Dung format: E1: mo ta su kien 1, E2: mo ta su kien 2...')
      return
    }

    setTrakeLoading(true)
    try {
      const resp = await alignTRAKE({
        event_descriptions: parsed.events,
        overall_description: parsed.overall || undefined,
        ocr_query: trakeOcrQuery.trim() || undefined,
        asr_query: trakeAsrQuery.trim() || undefined,
        top_k_videos: 8,
        max_submissions: 100,
        model: model,
      })
      const trakeData = resp.data || {}
      if (trakeData.ok === false) {
        message.warning(trakeData.error || 'Khong tim thay video phu hop cho chuoi su kien.')
        setTrakeResult(null)
      } else {
        setTrakeResult(trakeData)
        const aligned = trakeData.stage2_alignment?.aligned_events || []
        const norm = aligned.map(normalizeResult).filter(Boolean)
        setTrakeResults(norm)
        message.success(`Da can chinh thanh cong ${parsed.events.length} su kien TRAKE!`)
      }
    } catch (err) {
      message.error(err.response?.data?.detail || err.message || 'Loi khi goi API TRAKE')
    } finally {
      setTrakeLoading(false)
    }
  }, [trakeQuery, trakeOcrQuery, trakeAsrQuery, parseTrakeQuery, model])

  // ── Copy to Clipboard + Append to Notepad ─────────────────────────────────
  const copyClipboardByTask = (item) => {
    let text = ''
    if (taskType === 'qa') {
      const ans = qaAnswers[item.point_id] !== undefined ? qaAnswers[item.point_id] : (qaUserAnswer || item.answer || '')
      text = `${item.video_id}, ${item.frame_id}, "${ans.trim()}"`
    } else if (taskType === 'trake') {
      text = trakeResult?.submission?.submission_code || `${item.video_id}, ${item.frame_id}`
    } else {
      // Default KIS
      text = `${item.video_id}, ${item.frame_id}`
    }
    navigator.clipboard.writeText(text)
    notepadAppend(text)
    message.success(`✅ Đã copy + thêm vào Notepad: ${text}`)
  }

  // ── Current Tab's Active State ─────────────────────────────────────────────
  const activeResults = taskType === 'kis' ? kisResults : taskType === 'qa' ? qaResults : trakeResults
  const activeLoading = taskType === 'kis' ? kisLoading : taskType === 'qa' ? qaLoading : trakeLoading
  const activePage    = taskType === 'kis' ? kisPage : 1
  const pagedResults  = activeResults.slice((activePage - 1) * PAGE_SIZE, activePage * PAGE_SIZE)

  // ── BlacklistPanel Component ───────────────────────────────────────────────
  const BlacklistPanel = taskType !== 'trake' && activeBlacklist.size > 0 ? (
    <div className={styles.blacklistPanel}>
      <div className={styles.blacklistPanelHeader}>
        <div className={styles.blacklistPanelTitle}>
          <span>🚫 Frame đã loại</span>
          <span className={styles.blacklistBadge}>{activeBlacklist.size}</span>
          <span style={{ fontSize: '12px', fontWeight: 400, color: '#8c8c8c', marginLeft: 4 }}>
            — Search lại để backend bỏ qua và tìm frame mới thay thế
          </span>
        </div>
        <div className={styles.blacklistPanelActions}>
          <button
            className={styles.blacklistToggleBtn}
            onClick={() => setBlExpanded(v => !v)}
          >
            {blExpanded ? '▲ Ẩn danh sách' : '▼ Xem danh sách'}
          </button>
          <button
            className={styles.blacklistResetBtn}
            onClick={() => clearBlacklist(activeBlacklist.size)}
            title="Khôi phục tất cả frame và tìm lại trên toàn bộ"
          >
            ↺ Reset toàn bộ
          </button>
        </div>
      </div>

      {blExpanded && (
        <div className={styles.blacklistList}>
          {[...activeBlacklist.entries()].map(([key, info]) => (
            <div key={key} className={styles.blacklistItem}>
              <span className={styles.blacklistItemId}>
                {info.video_id} #{info.frame_id}
              </span>
              <button
                className={styles.blacklistRestoreBtn}
                title="Khôi phục frame này"
                onClick={() => {
                  removeFromBlacklist(key)
                  message.success(`✅ Đã khôi phục: ${info.video_id} #${info.frame_id}`)
                }}
              >
                ↺
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  ) : null

  // ── Render Card Component ──────────────────────────────────────────────────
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

    const copyLabel = taskType === 'qa'
      ? `Copy (${item.video_id}, ${item.frame_id}, "${qaResult?.answer || '...'}")`
      : `Copy (${item.video_id}, ${item.frame_id})`

    const submitBtnLabel = taskType === 'qa' ? 'Nop QA' : taskType === 'trake' ? 'Nop TRAKE' : 'Nop KIS'

    return (
      <div key={item.point_id || `${item.video_id}_${item.frame_id}_${rank}`} className={styles.card}>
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
          {/* Nút Blacklist — hiện khi hover */}
          {taskType !== 'trake' && (
            <button
              className={styles.blacklistBtn}
              title={`Loại frame này khỏi kết quả (Search lại để tìm frame mới)`}
              onClick={e => {
                e.stopPropagation()
                addToBlacklist(item)
              }}
            >
              🚫 Loại
            </button>
          )}
        </div>

        {/* Body */}
        <div className={styles.cardBody}>
          <div className={styles.cardIds} style={{ background: '#f0f5ff', padding: '6px 10px', borderRadius: '6px' }}>
            <span className={styles.videoId} style={{ color: '#1677ff', fontWeight: 'bold' }}>{item.video_id}</span>
            <span className={styles.frameId} style={{ color: '#eb2f96', fontWeight: 'bold', marginLeft: '6px' }}>Frame: {item.frame_id}</span>
            <span className={styles.frameTime} style={{ marginLeft: 'auto' }}>
              {formatTime(item.frame_stamp)} {infor.mstime > 0 ? `(${infor.mstime}ms)` : ''}
            </span>
          </div>

          {/* QA Mode Dedicated Answer Input */}
          {taskType === 'qa' && (
            <div style={{ marginTop: '8px', background: '#f0f5ff', padding: '6px 8px', borderRadius: '6px', border: '1px solid #adc6ff' }}>
              <div style={{ fontSize: '12px', fontWeight: 'bold', color: '#1677ff', marginBottom: '4px' }}>
                Đáp án cho khung hình này:
              </div>
              <input
                style={{ width: '100%', height: '28px', padding: '0 8px', fontSize: '12.5px', borderRadius: '4px', border: '1px solid #d9d9d9', outline: 'none' }}
                placeholder="Nhập câu trả lời (ví dụ: con mèo, 15:00...)"
                value={qaAnswers[item.point_id] !== undefined ? qaAnswers[item.point_id] : qaUserAnswer}
                onChange={e => {
                  const val = e.target.value
                  setQaAnswers(prev => ({ ...prev, [item.point_id]: val }))
                }}
                onKeyDown={e => {
                  if (e.key === 'Enter') copyClipboardByTask(item)
                }}
              />
            </div>
          )}

          {/* Score bar */}
          <div className={styles.scoreBar} style={{ marginTop: '8px' }}>
            <div className={styles.scoreBarFill} style={{ width: `${Math.min(item.score * 100, 100)}%` }} />
          </div>

          {/* Metadata OCR / ASR Tags */}
          <div className={styles.tagRow} style={{ marginTop: '8px' }}>
            {item.ocr_text && (
              <Tag color="blue" className={styles.tagOcr} title={item.ocr_text}>
                OCR: {item.ocr_text.length > 25 ? item.ocr_text.slice(0, 25) + '...' : item.ocr_text}
              </Tag>
            )}
            {item.asr_text && (
              <Tag color="cyan" className={styles.tagAsr} title={item.asr_text}>
                ASR: {item.asr_text.length > 25 ? item.asr_text.slice(0, 25) + '...' : item.asr_text}
              </Tag>
            )}
          </div>

          {/* Actions */}
          <div className={styles.cardActions} style={{ marginTop: '12px', display: 'flex', gap: '6px', alignItems: 'center' }}>
            <button
              className={styles.cardBtn}
              style={{ flex: 1.2, background: '#52c41a', color: '#fff', border: 'none', height: '32px', fontSize: '11.5px', fontWeight: 'bold' }}
              onClick={() => copyClipboardByTask(item)}
              title={copyLabel}
            >
              {copyLabel}
            </button>
            {item.video_url && (
              <button
                className={styles.cardBtn}
                style={{ flex: 0.8, background: '#fff', color: '#1677ff', border: '1px solid #91caff', height: '32px', fontWeight: 'bold' }}
                onClick={() => setYtUrl({
                  url: item.video_url,
                  start: Math.max(0, (item.frame_stamp || 0) - 2),
                  video_id: item.video_id,
                  frame_id: item.frame_id,
                  fps: item.fps,
                  frame_stamp: item.frame_stamp,
                  ocr_text: item.ocr_text,
                  asr_text: item.asr_text,
                  answer: qaAnswers[item.point_id] !== undefined ? qaAnswers[item.point_id] : (qaUserAnswer || item.answer || ''),
                  onCopy: (code) => {
                    navigator.clipboard.writeText(code)
                    notepadAppend(code)
                    message.success(`✅ Đã copy + thêm vào Notepad: ${code}`)
                  }
                })}
              >
                Play
              </button>
            )}
            <button
              className={styles.cardBtn}
              style={{ flex: 1, background: '#1677ff', color: '#fff', border: 'none', height: '32px', fontWeight: 'bold' }}
              onClick={() => {
                const ans = qaAnswers[item.point_id] !== undefined ? qaAnswers[item.point_id] : (qaUserAnswer || item.answer || '')
                setAnsInf({
                  type: taskType,
                  item: item,
                  video_id: item.video_id,
                  frame_id: item.frame_id,
                  fps: item.fps,
                  answer: ans,
                  submission_code: taskType === 'qa'
                    ? `${item.video_id}, ${item.frame_id}, "${ans.trim()}"`
                    : `${item.video_id}, ${item.frame_id}`
                })
                setAnsOpen(true)
              }}
            >
              {submitBtnLabel}
            </button>
          </div>
        </div>
      </div>
    )
  }

  // ── Notepad Panel Component ────────────────────────────────────────────────
  const NotepadPanel = (
    <>
      {/* Floating toggle button (hiện khi panel đóng) */}
      {!notepadOpen && (
        <button
          id="notepad-toggle-btn"
          className={styles.notepadToggle}
          onClick={() => setNotepadOpen(true)}
          title="Mở CSV Notepad"
        >
          📋 CSV
          {notepadLines.length > 0 && (
            <span className={styles.notepadToggleBadge}>{notepadLines.length}</span>
          )}
        </button>
      )}

      {/* Side Panel */}
      <aside
        id="notepad-panel"
        className={`${styles.notepadPanel} ${notepadOpen ? '' : styles.notepadPanelHidden}`}
      >
        {/* Header */}
        <div className={styles.notepadHeader}>
          <span className={styles.notepadTitle}>📋 CSV Notepad ({notepadLines.length}/100)</span>
          <button
            className={styles.notepadCloseBtn}
            onClick={() => setNotepadOpen(false)}
            title="Thu nhỏ panel"
          >
            ×
          </button>
        </div>

        {/* Filename input */}
        <div className={styles.notepadFilenameRow}>
          <span className={styles.notepadFilenameLabel}>Tên file:</span>
          <input
            id="notepad-filename-input"
            className={styles.notepadFilenameInput}
            type="text"
            value={notepadFile}
            onChange={e => setNotepadFile(e.target.value)}
            placeholder="query-1-kis"
            spellCheck={false}
          />
          <span className={styles.notepadFilenameExt}>.csv</span>
        </div>

        {/* Info bar */}
        <div className={styles.notepadInfo}>
          <span>Click nút xanh trên card để thêm dòng</span>
          <span style={{ color: notepadLines.length >= 100 ? '#ff4d4f' : '#8c8c8c' }}>
            {notepadLines.length}/100 dòng
          </span>
        </div>

        {/* Body — danh sách dòng */}
        <div className={styles.notepadBody}>
          {notepadLines.length === 0 ? (
            <div className={styles.notepadEmpty}>
              <span style={{ fontSize: '28px' }}>📄</span>
              <span>Chưa có dòng nào</span>
              <span style={{ fontSize: '11px', color: '#bfbfbf', lineHeight: 1.6 }}>
                Bấm nút xanh lá <strong>"Copy (...)"</strong><br/>
                trên card frame để thêm vào đây
              </span>
            </div>
          ) : (
            notepadLines.map((line, idx) => (
              <div
                key={idx}
                className={[
                  styles.notepadRow,
                  dragOverState === idx ? styles.notepadRowDragOver : ''
                ].join(' ')}
                draggable
                onDragStart={() => { dragIdx.current = idx }}
                onDragOver={e => {
                  e.preventDefault()
                  dragOverIdx.current = idx
                  setDragOverState(idx)
                }}
                onDragLeave={() => {
                  if (dragOverIdx.current === idx) setDragOverState(null)
                }}
                onDrop={e => {
                  e.preventDefault()
                  notepadReorder()
                }}
                onDragEnd={() => {
                  dragIdx.current     = null
                  dragOverIdx.current = null
                  setDragOverState(null)
                }}
              >
                {/* Drag handle */}
                <span className={styles.notepadDragHandle} title="Kéo để sắp xếp">⠿</span>
                <span className={styles.notepadRowNum}>{idx + 1}.</span>
                <textarea
                  className={styles.notepadRowText}
                  value={line}
                  rows={1}
                  onChange={e => {
                    e.target.style.height = 'auto'
                    e.target.style.height = e.target.scrollHeight + 'px'
                    notepadUpdateRow(idx, e.target.value)
                  }}
                  onFocus={e => {
                    e.target.style.height = 'auto'
                    e.target.style.height = e.target.scrollHeight + 'px'
                  }}
                  onMouseDown={e => e.stopPropagation()}
                  spellCheck={false}
                />
                <button
                  className={styles.notepadRowDel}
                  onClick={() => notepadDeleteRow(idx)}
                  title={`Xóa dòng ${idx + 1}`}
                >
                  🗑
                </button>
              </div>
            ))
          )}
        </div>

        {/* Footer */}
        <div className={styles.notepadFooter}>
          <button
            id="notepad-clear-btn"
            className={styles.notepadBtnClear}
            onClick={notepadClearAll}
            disabled={notepadLines.length === 0}
          >
            🗑 Xóa tất cả
          </button>
          <button
            id="notepad-export-btn"
            className={styles.notepadBtnExport}
            onClick={notepadExportCsv}
            disabled={notepadLines.length === 0}
          >
            💾 Export .csv
          </button>
        </div>
      </aside>
    </>
  )

  return (
    <div className={styles.appContainer}>
      {NotepadPanel}
      {/* Top Navbar */}
      <header className={styles.header}>
        <div className={styles.headerLeft}>
          <span className={styles.appTitle}>AIC 2026 MULTIMODAL RETRIEVAL</span>
          <span className={styles.chipModel}>MODEL: {serverModel}</span>
          <span className={apiOk ? styles.chipOnline : styles.chipOffline}>
            {apiOk ? 'API ONLINE' : 'OFFLINE'}
          </span>
        </div>

        <div className={styles.headerCenter}>
          <div className={styles.taskTabs}>
            {TASK_TYPES.map(t => (
              <button
                key={t.key}
                className={taskType === t.key ? styles.taskTabActive : styles.taskTab}
                onClick={() => {
                  setTaskType(t.key)
                  if (t.key === 'trake') {
                    if (notepadFile === 'query-1-kis' || notepadFile === 'query-1-qa') setNotepadFile('query-1-trake')
                  } else if (t.key === 'qa') {
                    if (notepadFile === 'query-1-kis' || notepadFile === 'query-1-trake') setNotepadFile('query-1-qa')
                  } else if (t.key === 'kis') {
                    if (notepadFile === 'query-1-qa' || notepadFile === 'query-1-trake') setNotepadFile('query-1-kis')
                  }
                }}
              >
                {t.label}
              </button>
            ))}
          </div>
        </div>

        <div className={styles.headerRight}>
          <span className={styles.topKLabel}>Top K:</span>
          <Select
            value={topK}
            onChange={setTopK}
            style={{ width: 80 }}
            size="small"
          >
            <Option value={20}>20</Option>
            <Option value={50}>50</Option>
            <Option value={100}>100</Option>
          </Select>
        </div>
      </header>

      {/* Main Container */}
      <main className={`${styles.main} ${notepadOpen ? styles.mainWithNotepad : ''}`}>
        {/* ── TAB 1: KIS SEARCH PANEL ── */}
        {taskType === 'kis' && (
          <div className={styles.searchPanel}>
            <div className={styles.searchInputs}>
              <div className={styles.inputRow}>
                <div className={styles.inputLabel}>
                  Mo ta su kien bang van ban (Textual Event Description - KIS):
                </div>
                <div style={{ display: 'flex', gap: '10px', alignItems: 'center' }}>
                  <input
                    className={styles.searchBar}
                    style={{ flex: 1, height: '44px', padding: '0 16px', fontSize: '14.5px', borderRadius: '8px', border: '1.5px solid #1677ff' }}
                    placeholder="Nhap mo ta su kien tu nhien (vi du: Tim video ve mot chiec xe o to mau do chay tren duong pho)..."
                    value={kisQuery}
                    onChange={e => setKisQuery(e.target.value)}
                    onKeyDown={e => { if (e.key === 'Enter') doKisSearch() }}
                    autoFocus
                  />
                  <button
                    className={styles.btnPrimary}
                    style={{ height: '44px', padding: '0 24px', fontSize: '14px', fontWeight: 'bold', backgroundColor: '#1677ff', minWidth: '130px' }}
                    onClick={doKisSearch}
                    disabled={kisLoading}
                  >
                    {kisLoading ? <Spin size="small" /> : 'Search'}
                  </button>
                  <button
                    className={styles.btnSecondary}
                    style={{ height: '44px', padding: '0 18px' }}
                    onClick={() => { setKisQuery(''); setKisOcrQuery(''); setKisAsrQuery(''); setKisVideoFilter(''); setKisResults([]); }}
                  >
                    Reset
                  </button>
                </div>
              </div>

              {/* Supplementary Filters */}
              <div style={{ marginTop: '8px' }}>
                <button
                  type="button"
                  style={{ background: 'none', border: 'none', color: '#1677ff', cursor: 'pointer', fontSize: '13px', padding: 0 }}
                  onClick={() => setKisAdvanced(!kisAdvanced)}
                >
                  {kisAdvanced ? 'Thu gon thong tin bo tro' : 'Them thong tin bo tro (OCR Text / ASR Speech / Loc Video ID)'}
                </button>

                {kisAdvanced && (
                  <div className={styles.advancedGrid} style={{ marginTop: '12px' }}>
                    <div className={styles.advField}>
                      <span className={styles.advLabel}>Tu khoa OCR (chu tren hinh):</span>
                      <input
                        className={styles.advInput}
                        placeholder="vi du: HOP BAO, VINH PHU..."
                        value={kisOcrQuery}
                        onChange={e => setKisOcrQuery(e.target.value)}
                        onKeyDown={e => { if (e.key === 'Enter') doKisSearch() }}
                      />
                    </div>
                    <div className={styles.advField}>
                      <span className={styles.advLabel}>Tu khoa ASR (loi thoai):</span>
                      <input
                        className={styles.advInput}
                        placeholder="vi du: sut lun, nong nghiep..."
                        value={kisAsrQuery}
                        onChange={e => setKisAsrQuery(e.target.value)}
                        onKeyDown={e => { if (e.key === 'Enter') doKisSearch() }}
                      />
                    </div>
                    <div className={styles.advField}>
                      <span className={styles.advLabel}>Loc theo Video ID:</span>
                      <Select
                        allowClear
                        showSearch
                        placeholder="Tat ca video (hoac chon L21_V001...)"
                        style={{ width: '100%' }}
                        value={kisVideoFilter || undefined}
                        onChange={val => setKisVideoFilter(val ?? '')}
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
        )}

        {/* ── TAB 2: QA SEARCH PANEL ── */}
        {taskType === 'qa' && (
          <div className={styles.searchPanel}>
            <div className={styles.searchInputs}>
              <div className={styles.inputRow}>
                <div className={styles.inputLabel}>
                  Câu hỏi Video Q&A (Video Question Answering — Truy xuất Bằng chứng):
                </div>
                <div style={{ display: 'flex', gap: '10px', alignItems: 'center' }}>
                  <input
                    className={styles.searchBar}
                    style={{ flex: 1, height: '44px', padding: '0 16px', fontSize: '14.5px', borderRadius: '8px', border: '1.5px solid #1677ff' }}
                    placeholder="Nhập câu hỏi Video Q&A để truy xuất Top-K khung hình bằng chứng..."
                    value={qaQuery}
                    onChange={e => setQaQuery(e.target.value)}
                    onKeyDown={e => { if (e.key === 'Enter') doQaSearch() }}
                    autoFocus
                  />
                  <button
                    className={styles.btnPrimary}
                    style={{ height: '44px', padding: '0 24px', fontSize: '14px', fontWeight: 'bold', backgroundColor: '#1677ff', minWidth: '130px' }}
                    onClick={doQaSearch}
                    disabled={qaLoading}
                  >
                    {qaLoading ? <Spin size="small" /> : 'Search QA'}
                  </button>
                  <button
                    className={styles.btnSecondary}
                    style={{ height: '44px', padding: '0 18px' }}
                    onClick={() => { setQaQuery(''); setQaOcrQuery(''); setQaAsrQuery(''); setQaVideoFilter(''); setQaUserAnswer(''); setQaResult(null); setQaResults([]); }}
                  >
                    Reset
                  </button>
                </div>
              </div>

              {/* Supplementary QA Filters (OCR / ASR / Answer / Video ID) */}
              <div style={{ marginTop: '8px' }}>
                <button
                  type="button"
                  style={{ background: 'none', border: 'none', color: '#1677ff', cursor: 'pointer', fontSize: '13px', padding: 0 }}
                  onClick={() => setQaAdvanced(!qaAdvanced)}
                >
                  {qaAdvanced ? 'Thu gọn thông tin bổ trợ' : 'Thêm thông tin bổ trợ (OCR / Lời thoại ASR / Đáp án chung / Lọc Video)'}
                </button>

                {qaAdvanced && (
                  <div className={styles.advancedGrid} style={{ marginTop: '12px' }}>
                    <div className={styles.advField}>
                      <span className={styles.advLabel}>Từ khóa OCR (chữ trên hình):</span>
                      <input
                        className={styles.advInput}
                        placeholder="ví dụ: BIỂN BÁO, TÊN QUÁN..."
                        value={qaOcrQuery}
                        onChange={e => setQaOcrQuery(e.target.value)}
                        onKeyDown={e => { if (e.key === 'Enter') doQaSearch() }}
                      />
                    </div>
                    <div className={styles.advField}>
                      <span className={styles.advLabel}>Từ khóa ASR (lời thoại video):</span>
                      <input
                        className={styles.advInput}
                        placeholder="ví dụ: giới thiệu, nấu canh, số tiền..."
                        value={qaAsrQuery}
                        onChange={e => setQaAsrQuery(e.target.value)}
                        onKeyDown={e => { if (e.key === 'Enter') doQaSearch() }}
                      />
                    </div>
                    <div className={styles.advField}>
                      <span className={styles.advLabel}>Đáp án của bạn (áp dụng khi copy):</span>
                      <input
                        className={styles.advInput}
                        placeholder="ví dụ: con mèo, 15:00, Hà Nội..."
                        value={qaUserAnswer}
                        onChange={e => setQaUserAnswer(e.target.value)}
                      />
                    </div>
                    <div className={styles.advField}>
                      <span className={styles.advLabel}>Lọc theo Video ID:</span>
                      <Select
                        allowClear
                        showSearch
                        placeholder="Tất cả video"
                        style={{ width: '100%' }}
                        value={qaVideoFilter || undefined}
                        onChange={val => setQaVideoFilter(val ?? '')}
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
        )}

        {/* ── TAB 3: TRAKE SEARCH PANEL ── */}
        {taskType === 'trake' && (
          <div className={styles.searchPanel}>
            <div className={styles.searchInputs}>
              <div className={styles.inputRow}>
                <div className={styles.inputLabel}>
                  Chuỗi các sự kiện tuần tự TRAKE (mỗi sự kiện 1 dòng bằng phím Enter hoặc phân cách bởi E1:, E2:...):
                </div>
                <div style={{ display: 'flex', gap: '10px', alignItems: 'flex-start' }}>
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
                    placeholder={
                      'Paste câu query TRAKE từ BTC vào đây (hỗ trợ format:\n' +
                      '"Đoạn video... tìm các sự kiện sau:\nE1: Khoảnh khắc...\nE2: Khoảnh khắc..."\n\n' +
                      'Hoặc nhập mỗi sự kiện 1 dòng / cách nhau bằng dấu #\n' +
                      'Ctrl+Enter để tìm kiếm'
                    }
                    value={trakeQuery}
                    onChange={e => setTrakeQuery(e.target.value)}
                    onKeyDown={e => {
                      if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
                        e.preventDefault()
                        doTrakeSearch()
                      }
                    }}
                    autoFocus
                  />
                  <button
                    className={styles.btnPrimary}
                    style={{ height: '72px', padding: '0 24px', fontSize: '14px', fontWeight: 'bold', backgroundColor: '#1677ff', minWidth: '130px' }}
                    onClick={doTrakeSearch}
                    disabled={trakeLoading}
                  >
                    {trakeLoading ? <Spin size="small" /> : 'Search TRAKE'}
                  </button>
                  <button
                    className={styles.btnSecondary}
                    style={{ height: '72px', padding: '0 18px' }}
                    onClick={() => { setTrakeQuery(''); setTrakeOcrQuery(''); setTrakeAsrQuery(''); setTrakeResult(null); setTrakeResults([]); setTrakeParsed(null); }}
                  >
                    Reset
                  </button>
                </div>
              </div>

              {/* Supplementary TRAKE Filters (OCR / ASR) */}
              <div style={{ marginTop: '8px' }}>
                <button
                  type="button"
                  style={{ background: 'none', border: 'none', color: '#1677ff', cursor: 'pointer', fontSize: '13px', padding: 0 }}
                  onClick={() => setTrakeAdvanced(!trakeAdvanced)}
                >
                  {trakeAdvanced ? 'Thu gọn thông tin bổ trợ' : 'Thêm thông tin bổ trợ (OCR Text / Lời thoại ASR)'}
                </button>

                {trakeAdvanced && (
                  <div className={styles.advancedGrid} style={{ marginTop: '12px' }}>
                    <div className={styles.advField}>
                      <span className={styles.advLabel}>Từ khóa OCR (chữ trên hình):</span>
                      <input
                        className={styles.advInput}
                        placeholder="ví dụ: TIÊU ĐỀ BẢN TIN, ĐỊA DANH..."
                        value={trakeOcrQuery}
                        onChange={e => setTrakeOcrQuery(e.target.value)}
                        onKeyDown={e => { if (e.key === 'Enter') doTrakeSearch() }}
                      />
                    </div>
                    <div className={styles.advField}>
                      <span className={styles.advLabel}>Từ khóa ASR (lời thoại video):</span>
                      <input
                        className={styles.advInput}
                        placeholder="ví dụ: bắt đầu, tiếp theo, kết thúc..."
                        value={trakeAsrQuery}
                        onChange={e => setTrakeAsrQuery(e.target.value)}
                        onKeyDown={e => { if (e.key === 'Enter') doTrakeSearch() }}
                      />
                    </div>
                  </div>
                )}
              </div>

              {/* ── Parse Preview Panel ── */}
              {trakeParsed && trakeParsed.events.length > 0 && (
                <div style={{
                  marginTop: '10px',
                  background: '#f6ffed',
                  border: '1.5px solid #b7eb8f',
                  borderRadius: '8px',
                  padding: '12px 16px',
                  fontSize: '13px'
                }}>
                  <div style={{ fontWeight: 'bold', color: '#389e0d', marginBottom: '8px', display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <span>✓ Đã phân tích thành công: {trakeParsed.events.length} sự kiện</span>
                    {trakeParsed.overall && (
                      <Tag color="green" style={{ fontWeight: 'normal', fontSize: '12px' }}>+ Overall Description</Tag>
                    )}
                  </div>
                  {trakeParsed.overall && (
                    <div style={{ marginBottom: '8px', background: '#fff', padding: '6px 10px', borderRadius: '6px', border: '1px solid #d9f7be', color: '#237804' }}>
                      <strong>Overall:</strong> {trakeParsed.overall}
                    </div>
                  )}
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                    {trakeParsed.events.map((ev, i) => (
                      <div key={i} style={{ display: 'flex', gap: '8px', alignItems: 'flex-start' }}>
                        <span style={{
                          background: '#52c41a', color: '#fff', borderRadius: '4px',
                          padding: '1px 7px', fontSize: '11.5px', fontWeight: 'bold',
                          minWidth: '28px', textAlign: 'center', flexShrink: 0, marginTop: '1px'
                        }}>E{i + 1}</span>
                        <span style={{ color: '#262626', lineHeight: '1.4' }}>{ev}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {/* ── AI QA Answer Banner (Clean Blue/White Theme + Evidence Frame) ── */}
        {taskType === 'qa' && qaResult && qaResult.answer && (
          <div style={{
            background: '#ffffff',
            border: '1.5px solid #91caff',
            borderRadius: '12px',
            padding: '18px 22px',
            marginBottom: '20px',
            boxShadow: '0 4px 16px rgba(22, 119, 255, 0.08)'
          }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '8px', borderBottom: '1px solid #e6f4ff', paddingBottom: '10px' }}>
              <div style={{ fontSize: '16px', fontWeight: 'bold', color: '#1677ff' }}>
                KET QUA DAP AN Q&A (GEMINI VQA REASONING)
              </div>
              <Tag color="blue" style={{ fontSize: '13px', padding: '2px 10px', fontWeight: 'bold' }}>
                Do chinh xac cao
              </Tag>
            </div>

            <div style={{ fontSize: '22px', fontWeight: 'bold', color: '#1f1f1f', margin: '10px 0' }}>
              Result: <span style={{ color: '#1677ff' }}>{qaResult.answer}</span>
            </div>

            {/* Evidence Frame Details */}
            {qaResult.evidence_frame && (
              <div style={{ fontSize: '13.5px', color: '#262626', display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: '14px', marginTop: '8px', background: '#f0f5ff', padding: '10px 14px', borderRadius: '8px', border: '1px solid #adc6ff' }}>
                <span><strong>Khung hinh bang chung:</strong> Video <code>{qaResult.evidence_frame.video_id}</code> | Frame <code>{qaResult.evidence_frame.frame_id}</code> ({qaResult.evidence_frame.frame_stamp}s)</span>
                {qaResult.evidence_frame.ocr_text && <span><em>OCR: "{qaResult.evidence_frame.ocr_text.slice(0, 65)}..."</em></span>}
              </div>
            )}

            {/* Banner Actions */}
            <div style={{ marginTop: '14px', display: 'flex', gap: '10px', alignItems: 'center', flexWrap: 'wrap' }}>
              {qaResult.evidence_frame && qaResult.evidence_frame.video_url && (
                <button
                  className={styles.btnAction}
                  style={{ background: '#1677ff', color: '#fff', border: 'none', padding: '6px 14px', borderRadius: '6px', cursor: 'pointer', fontWeight: 'bold' }}
                  onClick={() => setYtUrl({ url: qaResult.evidence_frame.video_url, start: Math.max(0, (qaResult.evidence_frame.frame_stamp || 0) - 2) })}
                >
                  Play Video Bang Chung
                </button>
              )}
              <button
                className={styles.btnAction}
                style={{ background: '#52c41a', color: '#fff', border: 'none', padding: '6px 14px', borderRadius: '6px', cursor: 'pointer', fontWeight: 'bold' }}
                onClick={() => {
                  navigator.clipboard.writeText(qaResult.submission_code)
                  message.success(`Da copy ma nop QA: ${qaResult.submission_code}`)
                }}
              >
                Copy Ma Nop QA: {qaResult.submission_code}
              </button>
              <button
                className={styles.btnAction}
                style={{ background: '#0958d9', color: '#fff', border: 'none', padding: '6px 14px', borderRadius: '6px', cursor: 'pointer', fontWeight: 'bold' }}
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
                    const code = trakeResult.submission?.submission_code
                    if (code) {
                      navigator.clipboard.writeText(code)
                      notepadAppend(code)
                      message.success(`✅ Đã copy + thêm vào Notepad: ${code}`)
                    }
                  }}
                >
                  Copy Mã Nộp TRAKE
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
                          onClick={() => setYtUrl({
                            url: ev.video_url,
                            start: Math.max(0, (ev.frame_stamp || 0) - 2),
                            video_id: ev.video_id,
                            frame_id: ev.frame_id,
                            fps: ev.fps,
                            frame_stamp: ev.frame_stamp,
                            ocr_text: ev.ocr_text,
                            asr_text: ev.asr_text,
                            onCopy: (code) => {
                              navigator.clipboard.writeText(code)
                              notepadAppend(code)
                              message.success(`✅ Đã copy + thêm vào Notepad: ${code}`)
                            }
                          })}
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

            {/* ── TOÀN DẢI DÒNG THỜI GIAN SỰ KIỆN: [E1 - 15 frames ... EN + 15 frames] (KÈM TOÀN BỘ KEYFRAMES Ở KHOẢNG GIỮA) ── */}
            {trakeResult.span_keyframes && trakeResult.span_keyframes.length > 0 && (
              <div style={{
                marginTop: '20px',
                background: '#fcfcfc',
                border: '1.5px solid #d9e8ff',
                borderRadius: '10px',
                padding: '16px',
                boxShadow: 'inset 0 1px 4px rgba(0,0,0,0.02)'
              }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '12px', flexWrap: 'wrap', gap: '8px' }}>
                  <div style={{ fontSize: '14.5px', fontWeight: 'bold', color: '#0958d9', display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <span>🎞️ Dòng thời gian toàn cảnh: [E1 - 15 frames ... EN + 15 frames]</span>
                    <span style={{ fontSize: '13px', fontWeight: 'normal', color: '#595959' }}>
                      (Tổng cộng <strong>{trakeResult.span_keyframes.length}</strong> keyframes liên tục trong video {trakeResult.submission?.video_id})
                    </span>
                  </div>
                  <Tag color="geekblue" style={{ fontWeight: 'bold' }}>Bao gồm 100% Keyframes ở giữa các Events</Tag>
                </div>

                <div style={{
                  display: 'flex',
                  gap: '12px',
                  overflowX: 'auto',
                  paddingBottom: '12px',
                  paddingTop: '4px'
                }}>
                  {trakeResult.span_keyframes.map((kf, kIdx) => {
                    const kImgUrl = makeImageUrl(kf)
                    const isAnchor = kf.is_event_anchor
                    return (
                      <div
                        key={kIdx}
                        style={{
                          minWidth: '160px',
                          maxWidth: '160px',
                          background: '#ffffff',
                          border: isAnchor ? '2px solid #52c41a' : '1px solid #e8e8e8',
                          borderRadius: '8px',
                          overflow: 'hidden',
                          flexShrink: 0,
                          boxShadow: isAnchor ? '0 0 10px rgba(82, 196, 26, 0.35)' : 'none',
                          transition: 'transform 0.15s'
                        }}
                      >
                        <div style={{ height: '95px', background: '#000000', position: 'relative' }}>
                          {kImgUrl ? (
                            <img
                              src={kImgUrl}
                              alt=""
                              style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                              onError={e => { e.currentTarget.style.display = 'none' }}
                            />
                          ) : (
                            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100%', color: '#fff', fontSize: '11px' }}>
                              Frame #{kf.frame_id}
                            </div>
                          )}
                          <span style={{
                            position: 'absolute',
                            bottom: '3px',
                            right: '3px',
                            background: 'rgba(0,0,0,0.75)',
                            color: '#ffffff',
                            fontSize: '10px',
                            padding: '1px 5px',
                            borderRadius: '3px'
                          }}>
                            {formatTime(kf.frame_stamp)}
                          </span>
                          {isAnchor && (
                            <span style={{
                              position: 'absolute',
                              top: '3px',
                              left: '3px',
                              background: '#52c41a',
                              color: '#ffffff',
                              fontSize: '10px',
                              fontWeight: 'bold',
                              padding: '1px 6px',
                              borderRadius: '3px'
                            }}>
                              EVENT
                            </span>
                          )}
                        </div>

                        <div style={{ padding: '6px 8px', fontSize: '11.5px' }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                            <span style={{ fontWeight: 'bold', color: '#1677ff' }}>#{kf.frame_id}</span>
                            <span style={{ color: '#8c8c8c', fontSize: '10.5px' }}>{kf.frame_stamp}s</span>
                          </div>
                          {kf.ocr_text && (
                            <div style={{ fontSize: '10.5px', color: '#0958d9', marginTop: '3px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={kf.ocr_text}>
                              OCR: {kf.ocr_text}
                            </div>
                          )}

                          <div style={{ display: 'flex', gap: '4px', marginTop: '6px' }}>
                            {kf.video_url && (
                              <button
                                style={{ flex: 1, padding: '3px 0', fontSize: '10.5px', background: '#1677ff', color: '#ffffff', border: 'none', borderRadius: '3px', cursor: 'pointer', fontWeight: 'bold' }}
                                onClick={() => setYtUrl({
                                  url: kf.video_url,
                                  start: Math.max(0, (kf.frame_stamp || 0) - 2),
                                  video_id: kf.video_id,
                                  frame_id: kf.frame_id,
                                  fps: kf.fps,
                                  frame_stamp: kf.frame_stamp,
                                  ocr_text: kf.ocr_text,
                                  onCopy: (code) => {
                                    navigator.clipboard.writeText(code)
                                    notepadAppend(code)
                                    message.success(`✅ Đã copy + thêm vào Notepad: ${code}`)
                                  }
                                })}
                              >
                                Play
                              </button>
                            )}
                            <button
                              style={{ flex: 1, padding: '3px 0', fontSize: '10.5px', background: '#52c41a', color: '#ffffff', border: 'none', borderRadius: '3px', cursor: 'pointer', fontWeight: 'bold' }}
                              onClick={() => {
                                const code = `${kf.video_id}, ${kf.frame_id}`
                                navigator.clipboard.writeText(code)
                                notepadAppend(code)
                                message.success(`✅ Đã copy + thêm vào Notepad: ${code}`)
                              }}
                            >
                              Copy
                            </button>
                          </div>
                        </div>
                      </div>
                    )
                  })}
                </div>
              </div>
            )}

            {/* Collapsible 100 Variations Portfolio Table */}
            {showPortfolio && trakeResult.submission?.all_submissions && (
              <div style={{ marginTop: '20px', borderTop: '1px solid #e6f4ff', paddingTop: '16px' }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '10px', flexWrap: 'wrap', gap: '8px' }}>
                  <div style={{ fontSize: '15px', fontWeight: 'bold', color: '#1f1f1f' }}>
                    DANH SACH 100 BIEN THE NOP BAI (PORTFOLIO VARIATIONS — TOI UU FINAL SCORE R@k):
                  </div>
                  <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
                    <button
                      style={{ background: '#1677ff', color: '#fff', border: 'none', padding: '4px 12px', borderRadius: '4px', fontSize: '12px', cursor: 'pointer', fontWeight: 'bold' }}
                      onClick={() => {
                        const top10 = trakeResult.submission.all_submissions.slice(0, 10)
                        top10.forEach(s => notepadAppend(s.submission_code))
                        message.success(`✅ Đã thêm Top 10 biến thể TRAKE vào bảng Notepad!`)
                      }}
                    >
                      + Thêm Top 10 vào Notepad
                    </button>
                    <button
                      style={{ background: '#722ed1', color: '#fff', border: 'none', padding: '4px 12px', borderRadius: '4px', fontSize: '12px', cursor: 'pointer', fontWeight: 'bold' }}
                      onClick={() => {
                        trakeResult.submission.all_submissions.forEach(s => notepadAppend(s.submission_code))
                        message.success(`✅ Đã thêm tất cả ${trakeResult.submission.all_submissions.length} biến thể vào bảng Notepad!`)
                      }}
                    >
                      + Thêm tất cả vào Notepad
                    </button>
                    <Tag color="blue">{trakeResult.submission.portfolio_strategy}</Tag>
                  </div>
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
                        <tr key={sIdx} style={{ borderBottom: '1px solid #f0f0f0', background: sIdx === 0 ? '#f0f5ff' : '#fff' }}>
                          <td style={{ padding: '8px 12px', fontWeight: sIdx === 0 ? 'bold' : 'normal' }}>#{sIdx + 1}</td>
                          <td style={{ padding: '8px 12px', fontFamily: 'monospace', color: '#1677ff', fontWeight: sIdx === 0 ? 'bold' : 'normal' }}>
                            {sub.submission_code}
                          </td>
                          <td style={{ padding: '8px 12px', color: '#8c8c8c' }}>{sub.confidence_score}</td>
                          <td style={{ padding: '8px 12px', textAlign: 'center' }}>
                            <button
                              style={{ background: '#52c41a', color: '#fff', border: 'none', padding: '3px 8px', borderRadius: '4px', fontSize: '11px', cursor: 'pointer', fontWeight: 'bold' }}
                              onClick={() => {
                                navigator.clipboard.writeText(sub.submission_code)
                                notepadAppend(sub.submission_code)
                                message.success(`✅ Đã copy Rank #${sIdx + 1} + thêm vào bảng: ${sub.submission_code}`)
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

        {/* ── Results Bar & View Toggle ── */}
        {activeResults.length > 0 && taskType !== 'trake' && (
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', margin: '20px 0 14px' }}>
            <div style={{ fontSize: '14px', color: '#595959' }}>
              Ket qua tim kiem: <strong style={{ color: '#262626' }}>{activeResults.length}</strong> khung hinh
              {activeBlacklist.size > 0 && (
                <span style={{ marginLeft: 8, color: '#ff4d4f', fontSize: '12.5px' }}>
                  (bỏ qua <strong>{activeBlacklist.size}</strong> frame đã loại)
                </span>
              )}
            </div>

            <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
              <button
                className={styles.blacklistHideAllBtn}
                title={`Thêm toàn bộ ${activeResults.length} khung hình hiện tại vào danh sách loại trừ và tìm kiếm frame mới`}
                onClick={() => addAllToBlacklist(activeResults)}
              >
                🚫 Ẩn tất cả frame ({activeResults.length})
              </button>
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
          activeLoading ? (
            <div style={{ textAlign: 'center', padding: '60px 0' }}>
              <Spin size="large" />
              <div style={{ marginTop: '16px', color: '#8c8c8c' }}>Dang thuc hien truy van Vector + Sieu du lieu...</div>
            </div>
          ) : viewMode === 'grid' ? (
            <>
              {BlacklistPanel}
              <div className={styles.grid}>
                {pagedResults.map((item, idx) => renderCard(item, (activePage - 1) * PAGE_SIZE + idx + 1))}
              </div>

              {activeResults.length > PAGE_SIZE && (
                <div style={{ display: 'flex', justifyContent: 'center', margin: '28px 0' }}>
                  <Pagination
                    current={activePage}
                    pageSize={PAGE_SIZE}
                    total={activeResults.length}
                    onChange={taskType === 'kis' ? setKisPage : undefined}
                    showSizeChanger={false}
                  />
                </div>
              )}
            </>
          ) : (
            <div style={{ background: '#1f1f1f', padding: '16px', borderRadius: '8px', color: '#52c41a', fontFamily: 'monospace', maxHeight: '500px', overflowY: 'auto' }}>
              <pre>{JSON.stringify(activeResults, null, 2)}</pre>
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
          video_id={typeof ytUrl === 'object' ? ytUrl.video_id : ''}
          frame_id={typeof ytUrl === 'object' ? ytUrl.frame_id : ''}
          fps={typeof ytUrl === 'object' ? ytUrl.fps : 25}
          frame_stamp={typeof ytUrl === 'object' ? ytUrl.frame_stamp : null}
          ocr_text={typeof ytUrl === 'object' ? ytUrl.ocr_text : ''}
          asr_text={typeof ytUrl === 'object' ? ytUrl.asr_text : ''}
          answer={typeof ytUrl === 'object' ? ytUrl.answer : ''}
          onCopy={typeof ytUrl === 'object' ? ytUrl.onCopy : null}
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
