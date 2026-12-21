import React, { useState, useEffect, useCallback, useRef } from 'react'
import { message, Pagination, Select, Spin, Tag } from 'antd'
import styles from './Jobs.module.css'
import Infor from './Infor'
import { validateResolution, reusableResolution } from './resolution'
import { saveResolutionFile, listResolutionFiles, loadResolutionFile } from './api'
import YoutubePlayer from './YoutubePlayer'
import AnsModal from './AnsModal'
import AnsboxKIS from './AnsboxKIS'
import AnsboxQA from './AnsboxQA'
import AnsboxTRAKE from './AnsboxTRAKE'
import { searchFrames, resolveCrossTemporalQuery, listVideos, checkHealth, answerQA, alignTRAKE, getTrakeSpanKeyframes, dresLogin, dresGetEvaluations, getDresBaseUrl, setDresBaseUrl } from './api'

const { Option } = Select

// ── Task types (Khong dung icon) ─────────────────────────────────────────────
const TASK_TYPES = [
  { key: 'kis',     label: '1. Textual KIS',     desc: 'Tim kiem 1 khung hinh duy nhat tu mo ta van ban' },
  { key: 'qa',      label: '2. Q&A',             desc: 'Hoi - Dap va trich xuat 1 cau tra loi tu video' },
  { key: 'trake',   label: '3. TRAKE',           desc: 'Can chinh chuoi su kien Event 1..4 theo thoi gian' },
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
    ocr_evidence:    r.ocr_evidence ?? payload.ocr_evidence ?? null,
    asr_evidence:    r.asr_evidence ?? payload.asr_evidence ?? null,
    text_desc:       payload.text_description ?? r.text_description ?? '',
    video_url:       payload.video_url ?? r.video_url ?? null,
    frame_stamp:     payload.frame_stamp ?? r.frame_stamp ?? null,
    fps:             payload.fps ?? r.fps ?? 25,
    path:            payload.path ?? r.path ?? null,
    traffic:         payload.traffic ?? null,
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
    // (2026-09-26) Trước đây trỏ cố định "http://localhost:8080" nhưng server đó
    // chưa từng tồn tại (không có backend nào lắng nghe port này) nên N-collection
    // (video_url rỗng, camera giao thông nội bộ) luôn ra ô trắng. Giờ trỏ qua
    // Cloudflare R2 (đã bỏ MinIO tự host vì Docker Hub/quay.io chặn pull image
    // "minio/minio" kể cả sau khi docker login - xem lịch sử quyết định 2026-09-26).
    // R2 là dịch vụ cloud công khai nên KHÔNG cần máy "host" cố định hay Tailscale/LAN
    // IP gì cả - VITE_MEDIA_BASE_URL chỉ cần là "Public Development URL" của bucket R2
    // (dạng https://pub-xxxx.r2.dev), giống nhau cho mọi máy trong team.
    // Xem scripts/sync_keyframes_to_r2.py để biết cách nạp dữ liệu lên R2.
    const mediaBase = import.meta.env.VITE_MEDIA_BASE_URL || 'https://pub-xxxx.r2.dev'
    return `${mediaBase.replace(/\/+$/, '')}/${String(item.path).replace(/^\/+/, '')}`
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

  // ── Tab 1: KIS Traffic Filter (chi ap dung cho 298 video N-collection - xem TrafficPanel) ──
  const [kisMinCarCount,       setKisMinCarCount]       = useState('')
  const [kisMinPersonCount,    setKisMinPersonCount]    = useState('')
  const [kisMinVehicleCount,   setKisMinVehicleCount]   = useState('')
  const [kisMinRoadRatio,      setKisMinRoadRatio]      = useState('')
  const [kisMinVehicleRatio,   setKisMinVehicleRatio]   = useState('')
  const [kisMinTrafficDensity, setKisMinTrafficDensity] = useState('')


  // ── Tab 2: QA Independent State (Pure Evidence Retrieval + User Answer) ────
  const [qaQuery,        setQaQuery]        = useState('')
  const [qaOcrQuery,     setQaOcrQuery]     = useState('')
  const [qaAsrQuery,     setQaAsrQuery]     = useState('')
  const [qaVideoFilter,  setQaVideoFilter]  = useState('')
  const [qaUserAnswer,   setQaUserAnswer]   = useState('')
  const [qaAnswers,      setQaAnswers]      = useState({})
  const [qaResult,       setQaResult]       = useState(null)
  const [qaResults,      setQaResults]      = useState([])
  const [qaPage,         setQaPage]         = useState(1)
  const [qaLoading,      setQaLoading]      = useState(false)
  const [qaAdvanced,     setQaAdvanced]     = useState(true)

  // ── Tab 3: TRAKE Independent State (Alignment + Full Span Keyframes) ───────
  const [trakeQuery,     setTrakeQuery]     = useState('')
  const [trakeOcrQuery,  setTrakeOcrQuery]  = useState('')
  const [trakeAsrQuery,  setTrakeAsrQuery]  = useState('')
  const [trakeResult,          setTrakeResult]          = useState(null)
  const [trakeResults,         setTrakeResults]         = useState([])
  const [trakeLoading,         setTrakeLoading]         = useState(false)
  const [trakeAdvanced,        setTrakeAdvanced]        = useState(false)
  const [showPortfolio,        setShowPortfolio]        = useState(false)
  const [trakeParsed,          setTrakeParsed]          = useState(null)  // { overall, events[] }
  const [selectedTrakeIdx,     setSelectedTrakeIdx]     = useState(0)
  const [trakeSpanCache,       setTrakeSpanCache]       = useState({})
  const [trakeCandidateFilter, setTrakeCandidateFilter] = useState('')
  const [trakeCardHover,       setTrakeCardHover]       = useState({}) // { [video_id]: eventIndex }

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

  // ── Frame / Video Blacklist ────────────────────────────────────────────────
  // Map: key = point_id or video_id, value = { point_id, video_id, frame_id }
  const _loadBL = (tab) => {
    try { return new Map(JSON.parse(localStorage.getItem(`aic_bl_${tab}`) || '[]')) }
    catch { return new Map() }
  }
  const _saveBL = (tab, m) => {
    try { localStorage.setItem(`aic_bl_${tab}`, JSON.stringify([...m.entries()])) } catch {}
  }

  const [kisBlacklist,   setKisBlacklist]   = useState(() => _loadBL('kis'))
  const [qaBlacklist,    setQaBlacklist]    = useState(() => _loadBL('qa'))
  const [trakeBlacklist, setTrakeBlacklist] = useState(() => _loadBL('trake'))
  const [blExpanded,     setBlExpanded]     = useState(false)

  const activeBlacklist = taskType === 'qa' ? qaBlacklist : taskType === 'trake' ? trakeBlacklist : kisBlacklist

  const makeBlKey = (item) => String(item.point_id || `${item.video_id}_${item.frame_id}`)

  const addToBlacklist = useCallback((item) => {
    if (taskType === 'trake') {
      const vid = String(item.video_id || item).trim()
      if (!vid) return
      setTrakeBlacklist(prev => {
        const next = new Map(prev)
        next.set(vid, { video_id: vid, hidden_at: Date.now() })
        _saveBL('trake', next)
        return next
      })
      message.warning(` Đã ẩn video ${vid} khỏi đề xuất TRAKE! Bấm "Search TRAKE" để tìm video thay thế.`, 3)
      return
    }
    const key = makeBlKey(item)
    const tab = taskType === 'qa' ? 'qa' : 'kis'
    const setter = taskType === 'qa' ? setQaBlacklist : setKisBlacklist
    setter(prev => {
      const next = new Map(prev)
      next.set(key, { point_id: key, video_id: item.video_id, frame_id: item.frame_id })
      _saveBL(tab, next)
      return next
    })
    message.warning(` Đã loại ${item.video_id} #${item.frame_id} — Search lại để tìm frame mới!`, 3)
  }, [taskType])

  // Thêm toàn bộ danh sách frame hiện tại vào blacklist (cho KIS / QA)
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
    message.warning(` Đã thêm toàn bộ ${items.length} frame hiện tại vào blacklist! Bấm "Search tìm frame mới" để model tìm tiếp.`, 4)
  }, [taskType])

  const removeFromBlacklist = useCallback((key) => {
    if (taskType === 'trake') {
      setTrakeBlacklist(prev => {
        const next = new Map(prev)
        next.delete(key)
        _saveBL('trake', next)
        return next
      })
      return
    }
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
    if (taskType === 'trake') {
      setTrakeBlacklist(new Map())
      _saveBL('trake', new Map())
      setBlExpanded(false)
      message.success(` Đã khôi phục toàn bộ ${blSize} video TRAKE!`)
      return
    }
    const tab = taskType === 'qa' ? 'qa' : 'kis'
    const setter = taskType === 'qa' ? setQaBlacklist : setKisBlacklist
    setter(new Map())
    _saveBL(tab, new Map())
    setBlExpanded(false)
    message.success(` Đã khôi phục toàn bộ ${blSize} frames — kết quả tiếp theo sẽ tìm trần đầy đủ!`)
  }, [taskType])

  const getExcludeIds = (tab) => {
    const bl = tab === 'qa' ? qaBlacklist : tab === 'trake' ? trakeBlacklist : kisBlacklist
    return [...bl.keys()]
  }

  // Chuyển đổi video đang xem trong 50 candidate videos của TRAKE
  const selectTrakeCandidate = useCallback(async (candidate, index) => {
    if (!candidate) return
    setSelectedTrakeIdx(index)
    const vid = candidate.video_id
    if (!trakeSpanCache[vid] && candidate.aligned_events && candidate.aligned_events.length >= 2) {
      const fFirst = candidate.aligned_events[0].frame_id
      const fLast  = candidate.aligned_events[candidate.aligned_events.length - 1].frame_id
      try {
        const resp = await getTrakeSpanKeyframes(vid, fFirst, fLast, 15)
        if (resp.data?.ok && resp.data?.span_keyframes) {
          setTrakeSpanCache(prev => ({ ...prev, [vid]: resp.data.span_keyframes }))
        }
      } catch (err) {
        console.warn('Cannot fetch span keyframes for video:', vid, err)
      }
    }
  }, [trakeSpanCache])


  // ── Right Side Panel (DRES Nộp Online & CSV Notepad) ────────────────────────
  const [dresOpen,        setDresOpen]        = useState(true)
  const [sidePanelTab,    setSidePanelTab]    = useState('dres') // 'dres' | 'notepad'
  const [notepadUnitMode, setNotepadUnitMode] = useState(() => {
    try { return localStorage.getItem('aic2026_notepad_unit_mode') || 'frame' } catch { return 'frame' }
  })
  const [notepadLines,    setNotepadLines]    = useState(() => {
    try {
      const saved = localStorage.getItem('aic2026_notepad_lines')
      return saved ? JSON.parse(saved) : []
    } catch { return [] }
  })
  const [notepadFile,     setNotepadFile]     = useState('query-1')

  // Drag & drop reorder refs
  const dragIdx     = useRef(null)
  const dragOverIdx = useRef(null)
  const [dragOverState, setDragOverState] = useState(null)

  const [dresSession,  setDresSession]  = useState(() => {
    try {
      const saved = localStorage.getItem('aic2026_dres_session')
      return saved ? JSON.parse(saved) : null
    } catch { return null }
  })
  const [dresLogging,  setDresLogging]  = useState(false)
  const [dresEvals,    setDresEvals]    = useState([])
  const [dresHistory,  setDresHistory]  = useState(() => {
    try {
      const saved = localStorage.getItem('aic2026_dres_history')
      return saved ? JSON.parse(saved) : []
    } catch { return [] }
  })

  // Lưu session vào localStorage khi thay đổi
  useEffect(() => {
    if (dresSession) {
      localStorage.setItem('aic2026_dres_session', JSON.stringify(dresSession))
    } else {
      localStorage.removeItem('aic2026_dres_session')
    }
  }, [dresSession])

  // Lưu lịch sử nộp bài
  useEffect(() => {
    localStorage.setItem('aic2026_dres_history', JSON.stringify(dresHistory.slice(-50)))
  }, [dresHistory])

  // Lưu Notepad lines & unit mode
  useEffect(() => {
    try { localStorage.setItem('aic2026_notepad_lines', JSON.stringify(notepadLines)) } catch {}
  }, [notepadLines])

  useEffect(() => {
    try { localStorage.setItem('aic2026_notepad_unit_mode', notepadUnitMode) } catch {}
  }, [notepadUnitMode])

  const addDresHistory = (entry) => {
    setDresHistory(prev => [...prev, { ...entry, time: new Date().toLocaleTimeString('vi-VN') }].slice(-50))
  }

  // ── Notepad Handlers ──
  const notepadAppend = (line) => {
    if (!line) return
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
    const filename = (notepadFile.trim() || 'submission') + '.csv'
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
    message.success(` Đã xuất file ${filename}!`)
  }

  // Chuyển đổi toàn bộ Notepad giữa chế độ ms và frameID
  const notepadConvertAll = (targetUnit) => {
    setNotepadLines(prev => {
      return prev.map(line => {
        // Định dạng 1: KIS / Simple CSV: video_id, number
        const m1 = line.match(/^([^,]+),\s*(\d+)$/)
        if (m1) {
          const vid = m1[1]
          const num = parseInt(m1[2], 10)
          if (targetUnit === 'ms') {
            const ms = num < 150000 ? Math.round((num / 25) * 1000) : num
            return `${vid},${ms}`
          } else {
            const frame = Math.round((num / 1000) * 25)
            return `${vid},${frame}`
          }
        }

        // Định dạng 2: QA: QA-answer-videoId-number
        const m2 = line.match(/^QA-(.*)-([^-]+)-(\d+)$/)
        if (m2) {
          const ans = m2[1]
          const vid = m2[2]
          const num = parseInt(m2[3], 10)
          if (targetUnit === 'ms') {
            const ms = num < 150000 ? Math.round((num / 25) * 1000) : num
            return `QA-${ans}-${vid}-${ms}`
          } else {
            const frame = Math.round((num / 1000) * 25)
            return `QA-${ans}-${vid}-${frame}`
          }
        }

        return line
      })
    })
    setNotepadUnitMode(targetUnit)
    message.success(` Đã quy đổi toàn bộ danh sách sang chế độ ${targetUnit === 'ms' ? 'Miligiây (ms)' : 'Frame ID'}!`)
  }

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

  // Cập nhật mốc sự kiện TRAKE khi người dùng bấm gán trực tiếp từ Trình phát Video
  const handleUpdateTrakeEvent = useCallback((videoId, eventIndex, newFrameId, newTimestamp, newSubmissionCode) => {
    setTrakeResult(prev => {
      if (!prev) return prev
      const updatedCandidates = (prev.candidate_videos || []).map(cand => {
        if (cand.video_id !== videoId) return cand
        const updatedEvents = (cand.aligned_events || []).map((ev, evIdx) => {
          const currentEvIdx = ev.event_index != null ? ev.event_index : (evIdx + 1)
          if (currentEvIdx !== eventIndex) return ev
          return {
            ...ev,
            frame_id: newFrameId,
            frame_stamp: Math.round(newTimestamp * 100) / 100,
            timestamp_ms: Math.round(newTimestamp * 1000),
          }
        })
        const subCode = newSubmissionCode || `${videoId}, ${updatedEvents.map(e => e.frame_id).join(', ')}`
        return {
          ...cand,
          aligned_events: updatedEvents,
          submission_code: subCode
        }
      })
      const isTop1 = prev.selected_video_id === videoId
      return {
        ...prev,
        primary_submission_code: isTop1 ? (newSubmissionCode || prev.primary_submission_code) : prev.primary_submission_code,
        candidate_videos: updatedCandidates,
        stage2_alignment: isTop1 ? {
          ...prev.stage2_alignment,
          aligned_events: updatedCandidates.find(c => c.video_id === videoId)?.aligned_events || prev.stage2_alignment?.aligned_events
        } : prev.stage2_alignment
      }
    })

    // Đồng bộ vào trakeResults để card hiển thị cập nhật ngay lập tức
    setTrakeResults(prev => {
      if (!prev || prev.length === 0) return prev
      return prev.map((item, i) => {
        const itemEvIdx = item.event_index != null ? item.event_index : (i + 1)
        if (itemEvIdx !== eventIndex) return item
        return {
          ...item,
          frame_id: newFrameId,
          frame_stamp: Math.round(newTimestamp * 100) / 100,
          timestamp_ms: Math.round(newTimestamp * 1000),
        }
      })
    })

    // Đồng bộ vào modal ytUrl nếu đang mở
    setYtUrl(curr => {
      if (!curr || typeof curr !== 'object') return curr
      return {
        ...curr,
        frame_id: newFrameId,
        frame_stamp: newTimestamp,
        trakeEvents: (curr.trakeEvents || []).map((ev, evIdx) => {
          const currentEvIdx = ev.event_index != null ? ev.event_index : (evIdx + 1)
          if (currentEvIdx !== eventIndex) return ev
          return {
            ...ev,
            frame_id: newFrameId,
            frame_stamp: Math.round(newTimestamp * 100) / 100,
            timestamp_ms: Math.round(newTimestamp * 1000),
          }
        })
      }
    })
  }, [])

  // Chọn candidate và MỞ VIDEO XEM NGAY LẬP TỨC
  const selectAndPlayCandidate = useCallback((candidate, index, targetEventIndex = 0) => {
    selectTrakeCandidate(candidate, index)
    const targetEv = candidate.aligned_events?.[targetEventIndex] || candidate.aligned_events?.[0]
    const vUrl = targetEv?.video_url || `https://youtube.com/watch?v=${candidate.video_id}`
    const startSec = Math.max(0, (targetEv?.frame_stamp || 0) - 2)
    setYtUrl({
      url: vUrl,
      start: startSec,
      video_id: candidate.video_id,
      frame_id: targetEv?.frame_id,
      fps: targetEv?.fps || 25,
      frame_stamp: targetEv?.frame_stamp,
      ocr_text: targetEv?.ocr_text,
      asr_text: targetEv?.asr_text,
      original_submission_code: candidate.submission_code,
      submission_code: candidate.submission_code,
      trakeEvents: candidate.aligned_events || [],
      onAssignTrakeEvent: (evIdx, fId, stamp, code) => {
        handleUpdateTrakeEvent(candidate.video_id, evIdx, fId, stamp, code)
      },
      onCopy: (code) => {
        navigator.clipboard.writeText(code)
        message.success(` Đã copy mã nộp: ${code}`)
      }
    })
  }, [selectTrakeCandidate, handleUpdateTrakeEvent])

  // DRES đăng nhập
  const handleDresLogin = async (username, password) => {
    setDresLogging(true)
    try {
      const resp = await dresLogin(username, password)
      const { sessionId, id, role } = resp.data
      if (!sessionId) throw new Error('Không nhận được sessionId từ DRES')

      // Lấy evaluationID
      const evalResp = await dresGetEvaluations(sessionId)
      const evals = Array.isArray(evalResp.data) ? evalResp.data : []
      setDresEvals(evals)

      // Chọn evaluation active đầu tiên
      const activeEval = evals.find(e => e.status === 'ACTIVE') || evals[0]
      const session = {
        sessionId,
        username,
        role: role || 'PARTICIPANT',
        userId: id,
        evaluationId: activeEval?.id || '',
        evaluationName: activeEval?.name || '',
        evaluationStatus: activeEval?.status || 'N/A',
      }
      setDresSession(session)
      message.success(` Đăng nhập DRES thành công! Session: ${sessionId.slice(0, 12)}...`)
    } catch (err) {
      const msg = err?.response?.data?.description ?? err?.response?.data?.message ?? err.message
      message.error('Lỗi đăng nhập DRES: ' + msg)
    } finally {
      setDresLogging(false)
    }
  }

  const handleDresLogout = () => {
    setDresSession(null)
    setDresEvals([])
    localStorage.removeItem('aic2026_dres_session')
    message.info('Đã đăng xuất DRES')
  }

  // Chọn evaluation khác
  const handleSelectEvaluation = (evalId) => {
    const ev = dresEvals.find(e => e.id === evalId)
    if (ev && dresSession) {
      setDresSession(prev => ({
        ...prev,
        evaluationId: ev.id,
        evaluationName: ev.name,
        evaluationStatus: ev.status,
      }))
      message.success(`Đã chọn Evaluation: ${ev.name}`)
    }
  }

  // ── API Health Check ───────────────────────────────────────────────────────
  const [apiOk, setApiOk] = useState(null)
  const [serverModel, setServerModel] = useState('JINA')

  // ── Cross-Temporal Entity Disambiguation State ─────────────────────────────
  const [crossTemporalEnabled, setCrossTemporalEnabled] = useState(true)
  const [crossTemporalMode, setCrossTemporalMode] = useState('province_expansion')
  const [crossTemporalPlan, setCrossTemporalPlan] = useState(null)
  const [planKey, setPlanKey] = useState('')
  const currentPlanKey = JSON.stringify([taskType, (taskType === 'qa' ? qaQuery : kisQuery).trim()])
  const activePlanKey = useRef(currentPlanKey)
  const pendingSavedPlan = useRef(null)
  activePlanKey.current = currentPlanKey
  useEffect(() => {
    if (pendingSavedPlan.current?.key === currentPlanKey) {
      setCrossTemporalPlan(pendingSavedPlan.current.plan)
      setCrossTemporalCustomJson(true)
      setPlanKey(currentPlanKey)
      pendingSavedPlan.current = null
      return
    }
    setCrossTemporalPlan(null)
    setCrossTemporalCustomJson(false)
    setPlanKey('')
  }, [currentPlanKey])
  const [crossTemporalLoading, setCrossTemporalLoading] = useState(false)
  const [crossTemporalCustomJson, setCrossTemporalCustomJson] = useState(false)
  const [showJsonModal, setShowJsonModal] = useState(false)
  const [jsonInputText, setJsonInputText] = useState('')
  const [showLlmConfig, setShowLlmConfig] = useState(false)
  const [savedFiles, setSavedFiles] = useState([])
  const [selectedFile, setSelectedFile] = useState('')
  const [saveName, setSaveName] = useState('')
  const [fileStatus, setFileStatus] = useState('')
  const [fileBusy, setFileBusy] = useState(false)
  const refreshSavedFiles = useCallback(async () => {
    try {
      const response = await listResolutionFiles()
      setSavedFiles(response.data.files)
    } catch (error) {
      setFileStatus(error.response?.data?.detail || 'Không tải được danh sách file. Hãy thử làm mới.')
    }
  }, [])
  useEffect(() => { refreshSavedFiles() }, [refreshSavedFiles])

  // Save each valid plan after resolving, searching, importing or editing it.
  // A content-derived default filename makes repeated saves idempotent.
  useEffect(() => {
    if (!crossTemporalPlan || planKey !== currentPlanKey || !['kis', 'qa'].includes(taskType)) return
    let cancelled = false
    const timer = setTimeout(async () => {
      try {
        const resolution = validateResolution(crossTemporalPlan)
        setFileStatus('Đang tự lưu JSON…')
        const response = await saveResolutionFile({ resolution, query_text: JSON.parse(currentPlanKey)[1], task_type: taskType })
        if (!cancelled) {
          setFileStatus(`Đã tự lưu: ${response.data.filename}`)
          refreshSavedFiles()
        }
      } catch (error) {
        if (!cancelled) setFileStatus(`Chưa lưu được JSON: ${typeof error.response?.data?.detail === 'string' ? error.response.data.detail : error.message}`)
      }
    }, 500)
    return () => { cancelled = true; clearTimeout(timer) }
  }, [crossTemporalPlan, planKey, currentPlanKey, taskType, refreshSavedFiles])

  const handleSaveNamedFile = async () => {
    setFileBusy(true)
    try {
      const response = await saveResolutionFile({
        resolution: validateResolution(crossTemporalPlan), filename: saveName,
        query_text: JSON.parse(currentPlanKey)[1], task_type: taskType,
      })
      setFileStatus(`Đã lưu: ${response.data.filename}`)
      setSelectedFile(response.data.filename)
      await refreshSavedFiles()
    } catch (error) {
      message.error(typeof error.response?.data?.detail === 'string' ? error.response.data.detail : 'Không lưu được file. Kiểm tra tên và nội dung JSON.')
    } finally { setFileBusy(false) }
  }

  const handleLoadSavedFile = async () => {
    const requestKey = currentPlanKey
    setFileBusy(true)
    try {
      const { data } = await loadResolutionFile(selectedFile)
      if (activePlanKey.current !== requestKey) return
      const plan = validateResolution(data.resolution)
      const nextTask = data.task_type === 'qa' ? 'qa' : 'kis'
      const nextKey = JSON.stringify([nextTask, data.query_text.trim()])
      if (nextKey !== currentPlanKey) pendingSavedPlan.current = { key: nextKey, plan }
      setTaskType(nextTask)
      if (nextTask === 'qa') setQaQuery(data.query_text)
      else setKisQuery(data.query_text)
      setPlanKey(nextKey)
      setCrossTemporalPlan(plan)
      setCrossTemporalCustomJson(true)
      setCrossTemporalEnabled(true)
      message.success('Đã nạp câu tìm kiếm và JSON. Lần tìm tiếp theo sẽ dùng lại kết quả này.')
    } catch (error) {
      message.error(typeof error.response?.data?.detail === 'string' ? error.response.data.detail : 'Không thể nạp file JSON.')
    } finally { setFileBusy(false) }
  }

  const [llmProvider, setLlmProvider] = useState(() => {
    try { return localStorage.getItem('aic_llm_provider') || 'gemini' } catch { return 'gemini' }
  })
  const [llmModel, setLlmModel] = useState(() => {
    try { return localStorage.getItem('aic_llm_model') || 'gemini-2.5-flash' } catch { return 'gemini-2.5-flash' }
  })
  const [llmApiKey, setLlmApiKey] = useState(() => {
    try { return localStorage.getItem('aic_llm_api_key') || '' } catch { return '' }
  })
  const [llmBaseUrl, setLlmBaseUrl] = useState(() => {
    try { return localStorage.getItem('aic_llm_base_url') || '' } catch { return '' }
  })

  const updateLlmSetting = (key, value) => {
    try {
      if (value) localStorage.setItem(`aic_llm_${key}`, value)
      else localStorage.removeItem(`aic_llm_${key}`)
    } catch {}
  }

  const handleResolveQuery = useCallback(async () => {
    const q = (taskType === 'qa' ? qaQuery : kisQuery).trim()
    if (!q) {
      message.warning('Vui lòng nhập nội dung mô tả sự kiện trước khi phân giải!')
      return
    }
    setCrossTemporalLoading(true)
    try {
      const resp = await resolveCrossTemporalQuery({
        query_text: q,
        cross_temporal_mode: crossTemporalMode,
        skip_llm: llmProvider === 'offline',
        llm_provider: llmProvider,
        llm_model: llmModel || undefined,
        llm_api_key: llmApiKey || undefined,
        llm_base_url: llmBaseUrl || undefined,
      })
      if (activePlanKey.current !== currentPlanKey) return
      const plan = validateResolution(resp.data || resp)
      setPlanKey(currentPlanKey)
      setCrossTemporalPlan(plan)
      setCrossTemporalCustomJson(false)
      const count = plan.historical_entities?.length || 0
      if (count > 0) {
        message.success(`Đã phân giải ${count} định danh lịch sử liên quan!`)
      } else {
        message.info('Không phát hiện thực thể lịch sử / sáp nhập đặc biệt nào cho truy vấn này.')
      }
    } catch (err) {
      message.error(err.response?.data?.detail || err.message || 'Lỗi khi phân giải thực thể')
    } finally {
      setCrossTemporalLoading(false)
    }
  }, [taskType, kisQuery, qaQuery, llmProvider, llmModel, llmApiKey, llmBaseUrl, currentPlanKey, planKey])

  const handleCopyJson = useCallback(() => {
    if (!crossTemporalPlan) {
      message.warning('Chưa có kết quả phân giải để copy!')
      return
    }
    const jsonStr = JSON.stringify(crossTemporalPlan, null, 2)
    Promise.resolve().then(() => navigator.clipboard.writeText(jsonStr))
      .then(() => message.success(' Đã copy kết quả phân giải dạng JSON vào clipboard!'))
      .catch(() => message.error('Không thể copy vào clipboard'))
  }, [crossTemporalPlan])

  const handleOpenJsonModal = useCallback(() => {
    setJsonInputText(crossTemporalPlan ? JSON.stringify(crossTemporalPlan, null, 2) : '')
    setShowJsonModal(true)
  }, [crossTemporalPlan])

  const handleApplyJson = useCallback(() => {
    try {
      const parsed = validateResolution(JSON.parse(jsonInputText))
      setPlanKey(currentPlanKey)
      setCrossTemporalPlan(parsed)
      setCrossTemporalCustomJson(true)
      setShowJsonModal(false)
      message.success(` Đã nạp JSON thành công! (${parsed.historical_entities.length} định danh lịch sử) - Sẽ không gọi API LLM khi search.`)
    } catch (err) {
      message.error(`JSON không hợp lệ: ${err.message}`)
    }
  }, [jsonInputText, currentPlanKey])

  const handleClearCustomJson = useCallback(() => {
    setCrossTemporalPlan(null)
    setCrossTemporalCustomJson(false)
    message.info('Đã xóa JSON nạp sẵn. Hệ thống sẽ tự động phân giải ở lần tìm kiếm tiếp theo.')
  }, [])

  const [newEntityName, setNewEntityName] = useState('')
  const [addingEntity, setAddingEntity] = useState(false)

  const handleAddManualEntity = () => {
    if (!newEntityName.trim()) {
      setAddingEntity(false)
      return
    }
    const currentQuery = (taskType === 'qa' ? qaQuery : kisQuery).trim()
    const nextPlan = crossTemporalPlan ? { ...crossTemporalPlan } : { visual_context: currentQuery, historical_entities: [] }
    nextPlan.historical_entities = [
      ...(nextPlan.historical_entities || []),
      {
        designation: newEntityName.trim(),
        confidence: 0.9,
        source_entity: '',
        relation_type: 'historical-alias'
      }
    ]
    setPlanKey(currentPlanKey)
    setCrossTemporalPlan(nextPlan)
    setCrossTemporalCustomJson(true)
    setNewEntityName('')
    setAddingEntity(false)
    message.success(`Đã thêm địa danh lịch sử "${newEntityName.trim()}"!`)
  }

  const renderCrossTemporalPanel = () => (
    <section className={styles.resolutionPanel} aria-label="Phân giải thực thể">
      <div className={styles.resolutionHeader}>
        <label className={styles.resolutionToggle}>
          <input type="checkbox" checked={crossTemporalEnabled} onChange={e => setCrossTemporalEnabled(e.target.checked)} />
          Tìm cả tên tỉnh cũ
        </label>
        <span className={styles.resolutionBadge}>{llmProvider === 'offline' ? 'Quy tắc ngoại tuyến' : `${llmProvider} / ${llmModel || 'Mặc định'}`}</span>
      </div>
      {crossTemporalEnabled && <>
        <p className={styles.resolutionHint}>Tìm bằng tỉnh mới, mở rộng sang các tỉnh cũ và giữ nội dung cảnh. JSON hợp lệ được tự lưu để dùng lại.</p>
        <div className={styles.resolutionActions}>
          <button type="button" className={styles.btnPrimary} onClick={handleResolveQuery} disabled={crossTemporalLoading || kisLoading || qaLoading}>
            {crossTemporalLoading ? 'Đang phân giải…' : 'Phân giải trước'}
          </button>
          <button type="button" onClick={handleCopyJson} disabled={!crossTemporalPlan}>Sao chép JSON</button>
          <button type="button" onClick={handleOpenJsonModal}>Nạp JSON</button>
          <button type="button" onClick={() => setShowLlmConfig(!showLlmConfig)} aria-expanded={showLlmConfig}>Cấu hình API</button>
          {crossTemporalPlan && <button type="button" onClick={handleClearCustomJson}>Xóa kết quả phân giải</button>}
        </div>
        <div className={styles.fileLibrary}>
          <h4>JSON đã lưu</h4>
          <p className={styles.resolutionHint}>Thư mục: experiments/crossmodal/output. Để trống tên để dùng tên tự động.</p>
          <div className={styles.resolutionActions}>
            <input aria-label="Tên file JSON" placeholder="Ví dụ: can-tho-vuon-trau" maxLength={105} value={saveName} onChange={e => setSaveName(e.target.value)} />
            <button type="button" onClick={handleSaveNamedFile} disabled={fileBusy || !crossTemporalPlan || planKey !== currentPlanKey}>Lưu JSON</button>
          </div>
          <div className={styles.resolutionActions}>
            <Select aria-label="Chọn JSON đã lưu" placeholder="Chọn file để dùng lại" value={selectedFile || undefined} onChange={setSelectedFile} showSearch optionFilterProp="label" style={{ flex: 1, minWidth: 200 }} options={savedFiles.map(file => ({ value: file.filename, label: `${file.filename} — ${file.query_text}` }))} />
            <button type="button" onClick={handleLoadSavedFile} disabled={!selectedFile || fileBusy || crossTemporalLoading || kisLoading || qaLoading}>Nạp file</button>
            <button type="button" onClick={refreshSavedFiles} disabled={fileBusy}>Làm mới</button>
          </div>
          <p className={styles.fileStatus} role="status">{fileStatus || 'Chưa có kết quả mới để lưu.'}</p>
        </div>
        {showLlmConfig && <div className={styles.resolutionConfig}>
          <label>Nhà cung cấp
            <Select value={llmProvider} onChange={val => {
              setLlmProvider(val)
              updateLlmSetting('provider', val)
              const defaults = { gemini: 'gemini-2.5-flash', openai: 'gpt-4o-mini', deepseek: 'deepseek-chat', openrouter: '', custom: '', offline: '' }
              setLlmModel(defaults[val])
              updateLlmSetting('model', defaults[val])
              setLlmBaseUrl('')
              updateLlmSetting('base_url', '')
              setLlmApiKey('')
              updateLlmSetting('api_key', '')
            }}>
              <Option value="gemini">Google Gemini</Option>
              <Option value="openai">OpenAI</Option>
              <Option value="deepseek">DeepSeek</Option>
              <Option value="openrouter">OpenRouter</Option>
              <Option value="custom">API tùy chỉnh / Ollama</Option>
              <Option value="offline">Quy tắc ngoại tuyến</Option>
            </Select>
          </label>
          {llmProvider !== 'offline' && <>
            <label>Tên model<input value={llmModel} onChange={e => { setLlmModel(e.target.value); updateLlmSetting('model', e.target.value) }} placeholder="Nhập tên model" /></label>
            <label>API key<input type="password" value={llmApiKey} onChange={e => { setLlmApiKey(e.target.value); updateLlmSetting('api_key', e.target.value) }} placeholder="Để trống để dùng cấu hình máy chủ" autoComplete="off" /></label>
          </>}
          {['custom', 'openrouter'].includes(llmProvider) && <label>Địa chỉ API<input value={llmBaseUrl} onChange={e => { setLlmBaseUrl(e.target.value); updateLlmSetting('base_url', e.target.value) }} placeholder={llmProvider === 'custom' ? 'http://localhost:11434/v1' : 'https://openrouter.ai/api/v1'} /></label>}
        </div>}
        {crossTemporalPlan && <div className={styles.resolutionOutput}>
          <p className={styles.resolutionStatus}>{crossTemporalCustomJson ? 'Đang dùng JSON đã nạp hoặc chỉnh sửa.' : crossTemporalPlan.resolver_source === 'province_catalog' ? 'Tra bảng tỉnh mới / tỉnh cũ, không gọi LLM.' : 'Đã có kết quả phân giải.'} Tìm lại cùng truy vấn sẽ dùng lại kết quả này.</p>
          <h4>Ngữ cảnh hình ảnh</h4>
          <p className={styles.visualContext}>{crossTemporalPlan.visual_context}</p>
          <div className={styles.resolutionHeader}>
            <h4>Tên cũ dùng để tìm kiếm <span className={styles.resolutionBadge}>{crossTemporalPlan.historical_entities.length}</span></h4>
            <button type="button" onClick={() => setAddingEntity(!addingEntity)}>Thêm tên</button>
          </div>
          {addingEntity && <div className={styles.resolutionActions}>
            <input aria-label="Tên lịch sử" value={newEntityName} maxLength={160} onChange={e => setNewEntityName(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') handleAddManualEntity() }} placeholder="Ví dụ: Hậu Giang" />
            <button type="button" onClick={handleAddManualEntity} disabled={crossTemporalPlan.historical_entities.length >= 16}>Thêm</button>
            <button type="button" onClick={() => { setAddingEntity(false); setNewEntityName('') }}>Hủy</button>
          </div>}
          {crossTemporalPlan.historical_entities.length === 0 ? <p className={styles.resolutionHint}>Không có tên lịch sử cần bổ sung. Hệ thống giữ nguyên truy vấn và vẫn tái sử dụng JSON này.</p> :
            <div className={styles.entityList}>{crossTemporalPlan.historical_entities.map((item, idx) => (
              <div className={styles.entityRow} key={`${item.designation}-${idx}`}>
                <div><strong>{item.designation}</strong><p>{item.source_entity || 'Thêm thủ công'} · {item.relation_type || 'Liên quan lịch sử'}</p></div>
                <span className={styles.entityConfidence}>Tin cậy {(item.confidence * 100).toFixed(0)}%</span>
                <button type="button" aria-label={`Xóa ${item.designation}`} onClick={() => {
                  setCrossTemporalPlan({ ...crossTemporalPlan, historical_entities: crossTemporalPlan.historical_entities.filter((_, i) => i !== idx) })
                  setCrossTemporalCustomJson(true)
                }}>Xóa</button>
              </div>
            ))}</div>}
        </div>}
      </>}
    </section>
  )

  const renderJsonModal = () => {
    if (!showJsonModal) return null
    return (
      <div style={{
        position: 'fixed',
        top: 0, left: 0, right: 0, bottom: 0,
        background: 'rgba(0,0,0,0.55)',
        zIndex: 9999,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '20px'
      }}>
        <div style={{
          background: '#fff',
          borderRadius: '8px',
          width: '640px',
          maxWidth: '95vw',
          maxHeight: '90vh',
          display: 'flex',
          flexDirection: 'column',
          boxShadow: '0 8px 24px rgba(0,0,0,0.25)',
          padding: '20px'
        }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' }}>
            <h3 style={{ margin: 0, fontSize: '16px', color: '#531dab', display: 'flex', alignItems: 'center', gap: '8px' }}>
               Nạp JSON Phân Giải Thực Thể (Tiết kiệm gọi API)
            </h3>
            <button
              onClick={() => setShowJsonModal(false)}
              style={{ background: 'none', border: 'none', fontSize: '20px', cursor: 'pointer', color: '#8c8c8c' }}
            >
              Đóng
            </button>
          </div>

          <p style={{ fontSize: '12.5px', color: '#595959', margin: '0 0 10px 0', lineHeight: '1.4' }}>
            Dán kết quả JSON đã lưu từ lần tìm kiếm trước (hoặc tự nhập theo schema) vào đây. Khi tìm kiếm, hệ thống sẽ nạp trực tiếp danh sách thực thể lịch sử này để khớp OCR/ASR mà <strong>KHÔNG cần gọi API LLM</strong>.
          </p>

          <textarea
            value={jsonInputText}
            onChange={e => setJsonInputText(e.target.value)}
            placeholder={`{\n  "visual_context": "vườn trầu lá xanh mướt",\n  "historical_entities": [\n    {\n      "designation": "Hậu Giang",\n      "confidence": 0.85,\n      "source_entity": "Cần Thơ",\n      "relation_type": "merged-into"\n    }\n  ]\n}`}
            style={{
              flex: 1,
              minHeight: '240px',
              fontFamily: 'monospace',
              fontSize: '12.5px',
              padding: '10px',
              borderRadius: '6px',
              border: '1.5px solid #d9d9d9',
              outline: 'none',
              resize: 'vertical',
              background: '#fafafa'
            }}
            spellCheck={false}
          />

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '16px' }}>
            <button
              className={styles.btnSecondary}
              onClick={() => setShowJsonModal(false)}
              style={{ padding: '6px 16px' }}
            >
              Hủy
            </button>
            <button
              className={styles.btnPrimary}
              onClick={handleApplyJson}
              style={{ padding: '6px 20px', background: '#52c41a' }}
            >
               Áp dụng JSON
            </button>
          </div>
        </div>
      </div>
    )
  }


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
  // Gom cac nguong traffic filter KIS thanh 1 dict {min_car_count: 3, ...} - chi gui field nao
  // nguoi dung thuc su nhap (rong = khong loc theo field do). Chi ap dung cho 298 video
  // N-collection co du lieu traffic (xem scripts/ingest_traffic_detections.py).
  const buildKisTrafficFilter = useCallback(() => {
    const raw = {
      min_car_count: kisMinCarCount,
      min_person_count: kisMinPersonCount,
      min_vehicle_count: kisMinVehicleCount,
      min_road_ratio: kisMinRoadRatio,
      min_vehicle_ratio: kisMinVehicleRatio,
      min_traffic_density: kisMinTrafficDensity,
    }
    const filter = {}
    for (const [k, v] of Object.entries(raw)) {
      if (v !== '' && v !== null && v !== undefined && !isNaN(Number(v))) filter[k] = Number(v)
    }
    return Object.keys(filter).length > 0 ? filter : undefined
  }, [kisMinCarCount, kisMinPersonCount, kisMinVehicleCount, kisMinRoadRatio, kisMinVehicleRatio, kisMinTrafficDensity])

  const doKisSearch = useCallback(async () => {
    const trafficFilter = buildKisTrafficFilter()
    if (!kisQuery.trim() && !kisOcrQuery.trim() && !kisAsrQuery.trim() && !trafficFilter) {
      message.warning('Vui long nhap noi dung mo ta, tu khoa OCR/ASR, hoac it nhat 1 nguong traffic de tim kiem!')
      return
    }
    setKisLoading(true)
    setKisPage(1)
    try {
      let mode = 'text'
      const hasText = Boolean(kisQuery.trim())
      const hasOcr = Boolean(kisOcrQuery.trim())
      const hasAsr = Boolean(kisAsrQuery.trim())

      if (!hasText && hasOcr && !hasAsr) {
        mode = 'ocr'
      } else if (!hasText && !hasOcr && hasAsr) {
        mode = 'asr'
      } else if (hasOcr || hasAsr) {
        mode = 'hybrid'
      } else {
        mode = 'text'
      }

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
        traffic_filter: trafficFilter,
        exclude_point_ids: excludeIds.length > 0 ? excludeIds : undefined,
        cross_temporal_mode: crossTemporalEnabled ? crossTemporalMode : 'original',
        skip_llm: !crossTemporalEnabled || llmProvider === 'offline' || Boolean(reusableResolution(crossTemporalEnabled, crossTemporalPlan, planKey, currentPlanKey)),
        custom_resolution: reusableResolution(crossTemporalEnabled, crossTemporalPlan, planKey, currentPlanKey),
        llm_provider: llmProvider,
        llm_model: llmModel || undefined,
        llm_api_key: llmApiKey || undefined,
        llm_base_url: llmBaseUrl || undefined,
      }
      const resp = await searchFrames(payload)
      if (resp.data?.cross_temporal_resolution && activePlanKey.current === currentPlanKey) {
        setPlanKey(currentPlanKey)
        setCrossTemporalPlan(resp.data.cross_temporal_resolution)
      }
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
  }, [kisQuery, kisOcrQuery, kisAsrQuery, kisVideoFilter, topK, model, kisBlacklist, buildKisTrafficFilter, crossTemporalEnabled, crossTemporalMode, crossTemporalPlan, crossTemporalCustomJson, llmProvider, llmModel, llmApiKey, llmBaseUrl, currentPlanKey, planKey])

  // ── Do Search for QA ───────────────────────────────────────────────────────
  const doQaSearch = useCallback(async () => {
    if (!qaQuery.trim() && !qaOcrQuery.trim() && !qaAsrQuery.trim()) {
      message.warning('Vui long nhap cau hoi Video Q&A hoac tu khoa OCR/ASR de tim kiem khung hinh bang chung!')
      return
    }
    setQaPage(1)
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
        cross_temporal_mode: crossTemporalEnabled ? crossTemporalMode : 'original',
        skip_llm: !crossTemporalEnabled || llmProvider === 'offline' || Boolean(reusableResolution(crossTemporalEnabled, crossTemporalPlan, planKey, currentPlanKey)),
        custom_resolution: reusableResolution(crossTemporalEnabled, crossTemporalPlan, planKey, currentPlanKey),
        llm_provider: llmProvider,
        llm_model: llmModel || undefined,
        llm_api_key: llmApiKey || undefined,
        llm_base_url: llmBaseUrl || undefined,
      })
      const qaData = resp.data || {}
      if (qaData.cross_temporal_resolution && activePlanKey.current === currentPlanKey) {
        setPlanKey(currentPlanKey)
        setCrossTemporalPlan(qaData.cross_temporal_resolution)
      }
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
  }, [qaQuery, qaOcrQuery, qaAsrQuery, qaVideoFilter, topK, model, qaBlacklist, crossTemporalEnabled, crossTemporalMode, crossTemporalPlan, crossTemporalCustomJson, llmProvider, llmModel, llmApiKey, llmBaseUrl, currentPlanKey, planKey])

  // ── Parse TRAKE Query — nhận diện format BTC: overall + E1/E2/E3/E4 ────────
  const parseTrakeQuery = useCallback((rawText) => {
    if (!rawText || !rawText.trim()) return { overall: '', events: [] }

    const lines = rawText.split('\n').map(l => l.trim()).filter(Boolean)

    // Pattern nhận diện prefix event linh hoạt: E1, E1:, Event 1, Sự kiện 1, 1., 1), v.v.
    const EVENT_RE = /^(?:(?:E|Event|Sự kiện|Su kien)\s*\d+[:\.\-\)\s]\s*|\d+[:\.\)]\s*|-\s*(?:su kien|sự kiện|event)\s*\d*[:\.\)]?\s*|\*\s*)/i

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
      message.warning('Vui lòng nhập các sự kiện! Dùng format: E1: mô tả sự kiện 1, E2: mô tả sự kiện 2...')
      return
    }

    setTrakeLoading(true)
    try {
      const excludeVids = getExcludeIds('trake')
      const resp = await alignTRAKE({
        event_descriptions: parsed.events,
        overall_description: parsed.overall || undefined,
        ocr_query: trakeOcrQuery.trim() || undefined,
        asr_query: trakeAsrQuery.trim() || undefined,
        top_k_videos: 25,
        max_submissions: 100,
        model: model,
        exclude_video_ids: excludeVids.length > 0 ? excludeVids : undefined,
      })
      const trakeData = resp.data || {}
      if (trakeData.ok === false) {
        message.warning(trakeData.error || 'Không tìm thấy video phù hợp cho chuỗi sự kiện.')
        setTrakeResult(null)
      } else {
        setTrakeResult(trakeData)
        setSelectedTrakeIdx(0)
        if (trakeData.span_keyframes && trakeData.selected_video_id) {
          setTrakeSpanCache(prev => ({ ...prev, [trakeData.selected_video_id]: trakeData.span_keyframes }))
        }
        const aligned = trakeData.stage2_alignment?.aligned_events || []
        const norm = aligned.map(normalizeResult).filter(Boolean)
        setTrakeResults(norm)
        const totalCandidates = trakeData.candidate_videos?.length || (aligned.length > 0 ? 1 : 0)
        const excludedNotice = excludeVids.length > 0 ? ` (đã bỏ qua ${excludeVids.length} video bị ẩn)` : ''
        message.success(`Đã căn chỉnh xong! Gợi ý ${totalCandidates} candidate videos${excludedNotice}!`)
      }
    } catch (err) {
      message.error(err.response?.data?.detail || err.message || 'Lỗi khi gọi API TRAKE')
    } finally {
      setTrakeLoading(false)
    }
  }, [trakeQuery, trakeOcrQuery, trakeAsrQuery, parseTrakeQuery, model, trakeBlacklist])

  // ── Copy to Clipboard & Notepad ───────────────────────────────────────────
  const copyClipboardByTask = (item) => {
    let text = ''
    const fps = item.fps || 25
    const ms = item.frame_stamp ? Math.floor(item.frame_stamp * 1000) : Math.round((item.frame_id / fps) * 1000)
    const timeVal = notepadUnitMode === 'ms' ? ms : item.frame_id

    if (taskType === 'qa') {
      const ans = qaAnswers[item.point_id] !== undefined ? qaAnswers[item.point_id] : (qaUserAnswer || item.answer || '')
      text = `QA-${ans.trim() || '<ans>'}-${item.video_id}-${timeVal}`
    } else if (taskType === 'trake') {
      const candidateList = (trakeResult?.candidate_videos || []).filter(c => !trakeBlacklist.has(c.video_id))
      const activeCand = candidateList[selectedTrakeIdx] || candidateList[0]
      text = activeCand?.submission_code || trakeResult?.submission?.submission_code || `TR-${item.video_id}-${timeVal}`
    } else {
      // Default KIS
      text = `${item.video_id},${timeVal}`
    }

    navigator.clipboard.writeText(text)
    notepadAppend(text)
    message.success(` Đã copy & thêm Notepad [${notepadUnitMode === 'ms' ? 'ms' : 'Frame ID'}]: ${text}`)
  }

  // ── Current Tab's Active State ─────────────────────────────────────────────
  const activeResults = taskType === 'kis' ? kisResults : taskType === 'qa' ? qaResults : trakeResults
  const activeLoading = taskType === 'kis' ? kisLoading : taskType === 'qa' ? qaLoading : trakeLoading
  const activePage    = taskType === 'kis' ? kisPage : taskType === 'qa' ? qaPage : 1
  const pagedResults  = activeResults.slice((activePage - 1) * PAGE_SIZE, activePage * PAGE_SIZE)

  // ── BlacklistPanel Component ───────────────────────────────────────────────
  const BlacklistPanel = activeBlacklist.size > 0 ? (
    <div className={styles.blacklistPanel}>
      <div className={styles.blacklistPanelHeader}>
        <div className={styles.blacklistPanelTitle}>
          <span>{taskType === 'trake' ? ' Video TRAKE đã ẩn' : ' Frame đã loại'}</span>
          <span className={styles.blacklistBadge}>{activeBlacklist.size}</span>
          <span style={{ fontSize: '12px', fontWeight: 400, color: '#8c8c8c', marginLeft: 4 }}>
            {taskType === 'trake'
              ? '— Các video này bị loại hoàn toàn khỏi đề xuất TRAKE'
              : '— Search lại để backend bỏ qua và tìm frame mới thay thế'}
          </span>
        </div>
        <div className={styles.blacklistPanelActions}>
          {taskType === 'trake' && (
            <button
              className={styles.blacklistHideAllBtn}
              style={{ padding: '3px 10px', fontSize: '12px', background: '#e6f4ff', borderColor: '#91caff', color: '#0958d9' }}
              onClick={doTrakeSearch}
              disabled={trakeLoading}
              title="Tìm kiếm lại với danh sách video loại trừ hiện tại"
            >
               Tìm lại không có video này
            </button>
          )}
          <button
            className={styles.blacklistToggleBtn}
            onClick={() => setBlExpanded(v => !v)}
          >
            {blExpanded ? '▲ Ẩn danh sách' : `▼ Xem danh sách (${activeBlacklist.size})`}
          </button>
          <button
            className={styles.blacklistResetBtn}
            onClick={() => clearBlacklist(activeBlacklist.size)}
            title="Khôi phục tất cả và tìm lại trên toàn bộ"
          >
            ↺ Khôi phục tất cả
          </button>
        </div>
      </div>

      {blExpanded && (
        <div className={styles.blacklistList}>
          {[...activeBlacklist.entries()].map(([key, info]) => (
            <div key={key} className={styles.blacklistItem}>
              <span className={styles.blacklistItemId}>
                {taskType === 'trake' ? `Video: ${info.video_id || key}` : `${info.video_id} #${info.frame_id}`}
              </span>
              <button
                className={styles.blacklistRestoreBtn}
                title={taskType === 'trake' ? 'Bỏ ẩn video này' : 'Khôi phục frame này'}
                onClick={() => {
                  removeFromBlacklist(key)
                  message.success(` Đã khôi phục: ${info.video_id || key}`)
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

    const timeVal = notepadUnitMode === 'ms' ? infor.mstime : item.frame_id
    const copyLabel = ` Copy & Notepad (${item.video_id}, ${timeVal})`
    const submitBtnLabel = ' Nộp Bài'

    return (
      <div key={item.point_id || `${item.video_id}_${item.frame_id}_${rank}`} className={styles.card}>
        {/* Thumbnail */}
        <div className={styles.cardThumb}>
          {imgUrl ? (
            <img
              src={imgUrl}
              alt=""
              loading="lazy"
              decoding="async"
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
               Loại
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
          <div className={styles.tagRow} style={{ marginTop: '8px', display: 'flex', flexDirection: 'column', gap: '4px' }}>
            {(item.ocr_evidence || item.asr_evidence) && (
              <Tag color="gold" style={{ fontWeight: 'bold', fontSize: '11px', border: '1px solid #d48806', background: '#fffbe6', color: '#d48806', margin: 0 }} title="Định danh lịch sử / địa danh cũ khớp trong dữ liệu video">
                 Tên cũ / Di tích: {item.ocr_evidence?.designation || item.asr_evidence?.designation}
                {item.ocr_evidence ? ' (OCR tại cảnh)' : item.asr_evidence?.scope === 'nearby' ? ` (Lời thoại cách ${item.asr_evidence.distance_seconds}s)` : ' (Lời thoại tại cảnh)'}
              </Tag>
            )}
            <div style={{ display: 'flex', gap: '4px', flexWrap: 'wrap' }}>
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
                  ocr_evidence: item.ocr_evidence,
                  asr_evidence: item.asr_evidence,
                  answer: qaAnswers[item.point_id] !== undefined ? qaAnswers[item.point_id] : (qaUserAnswer || item.answer || ''),
                  onCopy: (code) => {
                    navigator.clipboard.writeText(code)
                    message.success(` Đã copy mã nộp: ${code}`)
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
                  fps: item.fps || 25,
                  frame_stamp: item.frame_stamp,
                  mstime: item.frame_stamp ? Math.floor(item.frame_stamp * 1000) : Math.round((item.frame_id / (item.fps || 25)) * 1000),
                  answer: ans,
                  ocr_text: item.ocr_text,
                  asr_text: item.asr_text,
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

  // ── DRES Panel Component ───────────────────────────────────────────────────
  const [dresUser, setDresUser] = useState('')
  const [dresPass, setDresPass] = useState('')
  const [dresUrl,  setDresUrl]  = useState(() => getDresBaseUrl())

  const SidePanel = (
    <>
      {/* Floating toggle buttons (hiện khi panel đóng) */}
      {!dresOpen && (
        <div
          id="sidepanel-toggle-container"
          style={{
            position: 'fixed',
            right: 0,
            top: '50%',
            transform: 'translateY(-50%)',
            zIndex: 200,
            display: 'flex',
            flexDirection: 'column',
            gap: '2px',
          }}
        >
          <button
            id="dres-toggle-btn"
            className={styles.notepadToggle}
            onClick={() => { setSidePanelTab('dres'); setDresOpen(true) }}
            title="Mở DRES Nộp Trực Tuyến"
            style={{
              background: dresSession?.sessionId ? '#1677ff' : '#ff4d4f',
              color: '#fff',
              position: 'static',
              transform: 'none',
              borderRadius: '8px 0 0 0',
              padding: '12px 7px',
            }}
          >
             DRES
              {dresSession?.sessionId && (
                <span className={styles.notepadToggleBadge}>Đã đăng nhập</span>
              )}
          </button>
          <button
            id="notepad-toggle-btn"
            className={styles.notepadToggle}
            onClick={() => { setSidePanelTab('notepad'); setDresOpen(true) }}
            title="Mở CSV Notepad"
            style={{
              background: '#52c41a',
              color: '#fff',
              position: 'static',
              transform: 'none',
              borderRadius: '0 0 0 8px',
              padding: '12px 7px',
            }}
          >
             CSV
            {notepadLines.length > 0 && (
              <span className={styles.notepadToggleBadge}>{notepadLines.length}</span>
            )}
          </button>
        </div>
      )}

      {/* Side Panel */}
      <aside
        id="dres-panel"
        className={`${styles.notepadPanel} ${dresOpen ? '' : styles.notepadPanelHidden}`}
      >
        {/* Header Tabs: DRES vs Notepad */}
        <div style={{
          display: 'flex',
          background: '#0958d9',
          color: '#fff',
          alignItems: 'center',
          justifyContent: 'space-between',
          borderBottom: '1px solid rgba(255,255,255,0.15)',
          padding: '2px 4px 0 4px',
          flexShrink: 0
        }}>
          <div style={{ display: 'flex', gap: '4px', flex: 1 }}>
            <button
              onClick={() => setSidePanelTab('dres')}
              style={{
                flex: 1,
                padding: '9px 4px',
                border: 'none',
                background: sidePanelTab === 'dres' ? '#fff' : 'transparent',
                color: sidePanelTab === 'dres' ? '#0958d9' : '#e6f4ff',
                borderRadius: '6px 6px 0 0',
                fontWeight: 'bold',
                fontSize: '12px',
                cursor: 'pointer',
                transition: 'all 0.15s',
              }}
            >
               DRES {dresSession?.sessionId ? '(Đã đăng nhập)' : ''}
            </button>
            <button
              onClick={() => setSidePanelTab('notepad')}
              style={{
                flex: 1,
                padding: '9px 4px',
                border: 'none',
                background: sidePanelTab === 'notepad' ? '#fff' : 'transparent',
                color: sidePanelTab === 'notepad' ? '#237804' : '#e6f4ff',
                borderRadius: '6px 6px 0 0',
                fontWeight: 'bold',
                fontSize: '12px',
                cursor: 'pointer',
                transition: 'all 0.15s',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: '4px'
              }}
            >
               CSV Notepad
              {notepadLines.length > 0 && (
                <span style={{
                  background: sidePanelTab === 'notepad' ? '#52c41a' : '#fff',
                  color: sidePanelTab === 'notepad' ? '#fff' : '#0958d9',
                  borderRadius: '999px',
                  fontSize: '10px',
                  fontWeight: '800',
                  padding: '1px 5px'
                }}>
                  {notepadLines.length}
                </span>
              )}
            </button>
          </div>
          <button
            className={styles.notepadCloseBtn}
            onClick={() => setDresOpen(false)}
            title="Thu nhỏ panel"
            style={{ margin: '0 6px', width: '24px', height: '24px', fontSize: '14px' }}
          >
            ×
          </button>
        </div>

        {/* ────── TAB 1: DRES TAB CONTENT ────── */}
        {sidePanelTab === 'dres' && (
          <div style={{ padding: '10px 12px', display: 'flex', flexDirection: 'column', gap: '10px', flex: 1, overflowY: 'auto' }}>
            {/* Server URL */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
              <div style={{ fontSize: '11px', color: '#595959', fontWeight: 'bold' }}> DRES Server URL:</div>
              <div style={{ display: 'flex', gap: '4px', alignItems: 'center' }}>
                <input
                  type="text"
                  value={dresUrl}
                  onChange={e => setDresUrl(e.target.value)}
                  onBlur={() => { setDresBaseUrl(dresUrl); }}
                  onKeyDown={e => { if (e.key === 'Enter') { setDresBaseUrl(dresUrl); e.target.blur(); message.success('Đã lưu URL DRES: ' + getDresBaseUrl()) } }}
                  placeholder="https://eventretrieval.one"
                  style={{
                    flex: 1,
                    padding: '5px 8px',
                    borderRadius: '4px',
                    border: '1.5px solid #d9d9d9',
                    fontSize: '11.5px',
                    outline: 'none',
                    fontFamily: 'monospace',
                    color: '#1677ff'
                  }}
                  spellCheck={false}
                />
                <button
                  onClick={() => { setDresBaseUrl(dresUrl); message.success('Đã lưu URL: ' + getDresBaseUrl()) }}
                  style={{ padding: '4px 8px', borderRadius: '4px', border: '1px solid #d9d9d9', background: '#fafafa', cursor: 'pointer', fontSize: '11px', fontWeight: 'bold', color: '#595959' }}
                  title="Lưu URL"
                >
                  Lưu
                </button>
              </div>
              <div style={{ fontSize: '10px', color: '#bfbfbf' }}>Nhập URL server DRES do BTC cung cấp, Enter để lưu</div>
            </div>

            {!dresSession?.sessionId ? (
              /* Login Form */
              <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                <div style={{ fontSize: '12px', fontWeight: 'bold', color: '#262626' }}>Đăng nhập DRES</div>
                <input
                  type="text"
                  placeholder="Username"
                  value={dresUser}
                  onChange={e => setDresUser(e.target.value)}
                  style={{ padding: '6px 10px', borderRadius: '4px', border: '1.5px solid #d9d9d9', fontSize: '12.5px', outline: 'none' }}
                  onKeyDown={e => { if (e.key === 'Enter') handleDresLogin(dresUser, dresPass) }}
                />
                <input
                  type="password"
                  placeholder="Password"
                  value={dresPass}
                  onChange={e => setDresPass(e.target.value)}
                  style={{ padding: '6px 10px', borderRadius: '4px', border: '1.5px solid #d9d9d9', fontSize: '12.5px', outline: 'none' }}
                  onKeyDown={e => { if (e.key === 'Enter') handleDresLogin(dresUser, dresPass) }}
                />
                <button
                  onClick={() => handleDresLogin(dresUser, dresPass)}
                  disabled={dresLogging || !dresUser.trim() || !dresPass.trim()}
                  style={{
                    background: dresLogging ? '#d9d9d9' : '#1677ff',
                    color: '#fff',
                    border: 'none',
                    borderRadius: '6px',
                    padding: '8px 0',
                    fontWeight: 'bold',
                    fontSize: '13px',
                    cursor: dresLogging ? 'wait' : 'pointer',
                  }}
                >
                  {dresLogging ? 'Đang đăng nhập...' : ' Đăng nhập DRES'}
                </button>
              </div>
            ) : (
              /* Session Info */
              <>
                <div style={{
                  background: '#f6ffed',
                  border: '1.5px solid #b7eb8f',
                  borderRadius: '6px',
                  padding: '8px 10px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '4px',
                  fontSize: '11.5px'
                }}>
                  <div style={{ fontWeight: 'bold', color: '#237804' }}>
                     {dresSession.username} ({dresSession.role})
                  </div>
                  <div style={{ color: '#595959', wordBreak: 'break-all' }}>
                    Session: <code style={{ fontSize: '10px', color: '#1677ff' }}>{dresSession.sessionId}</code>
                  </div>
                  <div style={{ color: '#595959' }}>
                    Evaluation: <strong style={{ color: '#0958d9' }}>{dresSession.evaluationName || dresSession.evaluationId?.slice(0,16) || 'N/A'}</strong>
                    {dresSession.evaluationStatus && (
                      <Tag
                        color={dresSession.evaluationStatus === 'ACTIVE' ? 'green' : 'default'}
                        style={{ marginLeft: '6px', fontSize: '10px', padding: '0 4px' }}
                      >
                        {dresSession.evaluationStatus}
                      </Tag>
                    )}
                  </div>
                </div>

                {/* Chọn Evaluation */}
                {dresEvals.length > 1 && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                    <span style={{ fontSize: '11px', fontWeight: 'bold', color: '#595959' }}>Chọn Evaluation:</span>
                    <Select
                      value={dresSession.evaluationId}
                      onChange={handleSelectEvaluation}
                      size="small"
                      style={{ width: '100%' }}
                    >
                      {dresEvals.map(ev => (
                        <Option key={ev.id} value={ev.id}>
                          {ev.name} ({ev.status})
                        </Option>
                      ))}
                    </Select>
                  </div>
                )}

                {/* Lịch sử nộp gần nhất */}
                <div style={{ fontSize: '11.5px', fontWeight: 'bold', color: '#595959', marginTop: '4px' }}>
                   Lịch sử nộp ({dresHistory.length})
                </div>
                <div style={{ flex: 1, overflowY: 'auto', maxHeight: '280px', display: 'flex', flexDirection: 'column', gap: '4px' }}>
                  {dresHistory.length === 0 ? (
                    <div style={{ textAlign: 'center', padding: '20px 0', color: '#bfbfbf', fontSize: '12px' }}>
                      Chưa có lần nộp nào
                    </div>
                  ) : (
                    [...dresHistory].reverse().map((h, i) => (
                      <div key={i} style={{
                        background: h.ok ? '#f6ffed' : '#fff1f0',
                        border: `1px solid ${h.ok ? '#b7eb8f' : '#ffa39e'}`,
                        borderRadius: '4px',
                        padding: '4px 8px',
                        fontSize: '10.5px',
                        display: 'flex',
                        flexDirection: 'column',
                        gap: '2px'
                      }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                          <span style={{ fontWeight: 'bold', color: h.ok ? '#237804' : '#ff4d4f' }}>
                            {h.ok ? 'Thành công' : 'Thất bại'} · {h.type}
                          </span>
                          <span style={{ color: '#8c8c8c' }}>{h.time}</span>
                        </div>
                        <div style={{ color: '#595959', wordBreak: 'break-all' }}>{h.code}</div>
                      </div>
                    ))
                  )}
                </div>

                {/* Đăng xuất */}
                <button
                  onClick={handleDresLogout}
                  style={{
                    background: '#fff1f0',
                    border: '1px solid #ffa39e',
                    color: '#ff4d4f',
                    borderRadius: '4px',
                    padding: '6px 0',
                    fontWeight: 'bold',
                    fontSize: '11.5px',
                    cursor: 'pointer',
                    marginTop: '4px'
                  }}
                >
                   Đăng xuất DRES
                </button>
              </>
            )}
          </div>
        )}

        {/* ────── TAB 2: NOTEPAD TAB CONTENT ────── */}
        {sidePanelTab === 'notepad' && (
          <div style={{ display: 'flex', flexDirection: 'column', flex: 1, overflow: 'hidden' }}>
            {/* Unit Mode Selector (Frame ID vs ms) */}
            <div style={{ padding: '8px 12px', background: '#f0f5ff', borderBottom: '1px solid #adc6ff', display: 'flex', flexDirection: 'column', gap: '6px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontSize: '11.5px', fontWeight: 'bold', color: '#0958d9' }}>
                   Chế độ nộp:
                </span>
                <div style={{ display: 'flex', background: '#fff', border: '1.5px solid #1677ff', borderRadius: '4px', overflow: 'hidden' }}>
                  <button
                    onClick={() => { setNotepadUnitMode('frame'); message.info('Notepad: Đã chọn chế độ Frame ID') }}
                    style={{
                      padding: '3px 8px', fontSize: '11px', fontWeight: 'bold', border: 'none', cursor: 'pointer',
                      background: notepadUnitMode === 'frame' ? '#1677ff' : '#fff',
                      color: notepadUnitMode === 'frame' ? '#fff' : '#1677ff',
                    }}
                  >
                    Frame ID
                  </button>
                  <button
                    onClick={() => { setNotepadUnitMode('ms'); message.info('Notepad: Đã chọn chế độ Miligiây (ms)') }}
                    style={{
                      padding: '3px 8px', fontSize: '11px', fontWeight: 'bold', border: 'none', cursor: 'pointer',
                      background: notepadUnitMode === 'ms' ? '#52c41a' : '#fff',
                      color: notepadUnitMode === 'ms' ? '#fff' : '#389e0d',
                    }}
                  >
                    Miligiây (ms)
                  </button>
                </div>
              </div>
              <div style={{ fontSize: '10.5px', color: '#595959', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span>
                  {notepadUnitMode === 'frame' ? 'Định dạng: video_id,frame_id' : 'Định dạng: video_id,mstime'}
                </span>
                {notepadLines.length > 0 && (
                  <button
                    onClick={() => notepadConvertAll(notepadUnitMode === 'frame' ? 'ms' : 'frame')}
                    style={{ background: 'none', border: 'none', color: '#1677ff', cursor: 'pointer', fontSize: '10.5px', textDecoration: 'underline', padding: 0 }}
                    title="Quy đổi tất cả các dòng hiện có"
                  >
                     Đổi tất cả sang {notepadUnitMode === 'frame' ? 'ms' : 'frame'}
                  </button>
                )}
              </div>
            </div>

            {/* Filename Row */}
            <div className={styles.notepadFilenameRow}>
              <span className={styles.notepadFilenameLabel}>Tên file:</span>
              <input
                id="notepad-filename-input"
                className={styles.notepadFilenameInput}
                type="text"
                value={notepadFile}
                onChange={e => setNotepadFile(e.target.value)}
                placeholder="query-1"
                spellCheck={false}
              />
              <span className={styles.notepadFilenameExt}>.csv</span>
            </div>

            {/* Info bar */}
            <div className={styles.notepadInfo}>
              <span> {notepadLines.length}/100 dòng</span>
              {notepadLines.length > 0 && (
                <button
                  style={{ background: 'none', border: 'none', color: '#ff4d4f', cursor: 'pointer', fontSize: '11px', fontWeight: 'bold', padding: 0 }}
                  onClick={notepadClearAll}
                >
                  Xóa tất cả
                </button>
              )}
            </div>

            {/* Notepad Rows Body */}
            <div className={styles.notepadBody}>
              {notepadLines.length === 0 ? (
                <div className={styles.notepadEmpty}>

                  <div style={{ fontWeight: 'bold', color: '#595959' }}>Notepad trống</div>
                  <div style={{ fontSize: '11.5px', color: '#8c8c8c', lineHeight: '1.4' }}>
                    Bấm <strong>Copy</strong> tại kết quả tìm kiếm hoặc <strong>Thêm Notepad</strong> trong Form nộp để lưu đáp án vào đây!
                  </div>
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
                    onDrop={() => { notepadReorder() }}
                    onDragEnd={() => {
                      dragIdx.current = null
                      dragOverIdx.current = null
                      setDragOverState(null)
                    }}
                  >
                    <span className={styles.notepadDragHandle} title="Kéo để đổi thứ tự">⠿</span>
                    <span className={styles.notepadRowNum}>#{idx + 1}</span>
                    <input
                      className={styles.notepadRowText}
                      value={line}
                      onChange={e => notepadUpdateRow(idx, e.target.value)}
                      spellCheck={false}
                    />
                    <button
                      className={styles.notepadRowDel}
                      onClick={() => notepadDeleteRow(idx)}
                      title="Xóa dòng này"
                    >
                      Xóa
                    </button>
                  </div>
                ))
              )}
            </div>

            {/* Notepad Footer */}
            <div className={styles.notepadFooter}>
              <button
                className={styles.notepadBtnClear}
                onClick={notepadClearAll}
                disabled={notepadLines.length === 0}
                style={{ flex: 1, padding: '7px 0', fontSize: '11.5px' }}
              >
                Xóa hết
              </button>
              <button
                className={styles.notepadBtnCopy}
                onClick={() => {
                  if (notepadLines.length === 0) return
                  navigator.clipboard.writeText(notepadLines.join('\n'))
                  message.success(` Đã copy toàn bộ ${notepadLines.length} dòng!`)
                }}
                disabled={notepadLines.length === 0}
                style={{ flex: 1.2, padding: '7px 0', fontSize: '11.5px' }}
              >
                Copy tất cả
              </button>
              <button
                id="notepad-export-btn"
                className={styles.notepadBtnExport}
                onClick={notepadExportCsv}
                disabled={notepadLines.length === 0}
                style={{ flex: 1.4, padding: '7px 0', fontSize: '11.5px' }}
              >
                 Tải .csv
              </button>
            </div>
          </div>
        )}
      </aside>
    </>
  )

  return (
    <div className={styles.appContainer}>
      {SidePanel}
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
      <main className={`${styles.main} ${dresOpen ? styles.mainWithNotepad : ''}`}>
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
                    onClick={() => {
                      setKisQuery(''); setKisOcrQuery(''); setKisAsrQuery(''); setKisVideoFilter(''); setKisResults([])
                      setKisMinCarCount(''); setKisMinPersonCount(''); setKisMinVehicleCount('')
                      setKisMinRoadRatio(''); setKisMinVehicleRatio(''); setKisMinTrafficDensity('')
                    }}
                  >
                    Reset
                  </button>
                </div>
              </div>

              {/* Cross-Temporal Entity Disambiguation Panel */}
              {renderCrossTemporalPanel()}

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

                    {/* Traffic filter - chi ap dung cho 298 video N-collection (camera giao thong) */}
                    <div className={styles.advField}>
                      <span className={styles.advLabel}>So xe hoi toi thieu (car) [N-collection]:</span>
                      <input
                        className={styles.advInput}
                        type="number"
                        placeholder="vd: 3"
                        value={kisMinCarCount}
                        onChange={e => setKisMinCarCount(e.target.value)}
                        onKeyDown={e => { if (e.key === 'Enter') doKisSearch() }}
                      />
                    </div>
                    <div className={styles.advField}>
                      <span className={styles.advLabel}>So nguoi toi thieu (person) [N-collection]:</span>
                      <input
                        className={styles.advInput}
                        type="number"
                        placeholder="vd: 5"
                        value={kisMinPersonCount}
                        onChange={e => setKisMinPersonCount(e.target.value)}
                        onKeyDown={e => { if (e.key === 'Enter') doKisSearch() }}
                      />
                    </div>
                    <div className={styles.advField}>
                      <span className={styles.advLabel}>Tong so phuong tien toi thieu [N-collection]:</span>
                      <input
                        className={styles.advInput}
                        type="number"
                        placeholder="vd: 8"
                        value={kisMinVehicleCount}
                        onChange={e => setKisMinVehicleCount(e.target.value)}
                        onKeyDown={e => { if (e.key === 'Enter') doKisSearch() }}
                      />
                    </div>
                    <div className={styles.advField}>
                      <span className={styles.advLabel}>Ti le vung duong toi thieu (0-1) [N-collection]:</span>
                      <input
                        className={styles.advInput}
                        type="number"
                        step="any"
                        placeholder="vd: 0.4"
                        value={kisMinRoadRatio}
                        onChange={e => setKisMinRoadRatio(e.target.value)}
                        onKeyDown={e => { if (e.key === 'Enter') doKisSearch() }}
                      />
                    </div>
                    <div className={styles.advField}>
                      <span className={styles.advLabel}>Ti le vung phuong tien toi thieu (0-1) [N-collection]:</span>
                      <input
                        className={styles.advInput}
                        type="number"
                        step="any"
                        placeholder="vd: 0.15"
                        value={kisMinVehicleRatio}
                        onChange={e => setKisMinVehicleRatio(e.target.value)}
                        onKeyDown={e => { if (e.key === 'Enter') doKisSearch() }}
                      />
                    </div>
                    <div className={styles.advField}>
                      <span className={styles.advLabel}>Mat do giao thong toi thieu [N-collection]:</span>
                      <input
                        className={styles.advInput}
                        type="number"
                        step="any"
                        placeholder="vd: 0.3"
                        value={kisMinTrafficDensity}
                        onChange={e => setKisMinTrafficDensity(e.target.value)}
                        onKeyDown={e => { if (e.key === 'Enter') doKisSearch() }}
                      />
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
                    onClick={() => { setQaQuery(''); setQaOcrQuery(''); setQaAsrQuery(''); setQaVideoFilter(''); setQaUserAnswer(''); setQaResult(null); setQaResults([]); setQaPage(1); }}
                  >
                    Reset
                  </button>
                </div>
              </div>

              {/* Cross-Temporal Entity Disambiguation Panel */}
              {renderCrossTemporalPanel()}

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
                    <span> Đã phân tích thành công: {trakeParsed.events.length} sự kiện</span>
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
                  onClick={() => setYtUrl({
                    url: qaResult.evidence_frame.video_url,
                    start: Math.max(0, (qaResult.evidence_frame.frame_stamp || 0) - 2),
                    video_id: qaResult.evidence_frame.video_id,
                    frame_id: qaResult.evidence_frame.frame_id,
                    fps: qaResult.evidence_frame.fps || 25,
                    frame_stamp: qaResult.evidence_frame.frame_stamp,
                    ocr_text: qaResult.evidence_frame.ocr_text,
                    asr_text: qaResult.evidence_frame.asr_text,
                    answer: qaResult.final_answer || '',
                    original_submission_code: qaResult.submission_code,
                    onCopy: (code) => {
                      navigator.clipboard.writeText(code)
                      message.success(` Đã copy mã nộp: ${code}`)
                    }
                  })}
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

        {/* ── TRAKE Blacklist Panel ── */}
        {taskType === 'trake' && BlacklistPanel}

        {/* ── TRAKE Loading Spinner ── */}
        {taskType === 'trake' && trakeLoading && (
          <div style={{ textAlign: 'center', padding: '60px 0' }}>
            <Spin size="large" />
            <div style={{ marginTop: '16px', color: '#1677ff', fontWeight: 'bold' }}>
              Đang phân tích ngữ cảnh, căn chỉnh chuỗi sự kiện tuần tự & tìm kiếm candidate videos tối ưu...
            </div>
          </div>
        )}

        {/* ── TRAKE DEDICATED SEQUENTIAL EVENT TIMELINE DASHBOARD ── */}
        {taskType === 'trake' && trakeResult && trakeResult.ok && (() => {
          const candidateVideos = (trakeResult.candidate_videos || []).filter(c => !trakeBlacklist.has(c.video_id))
          const activeCandidate = candidateVideos[selectedTrakeIdx] || candidateVideos[0] || (
            trakeResult ? {
              rank: 1,
              video_id: trakeResult.selected_video_id || trakeResult.submission?.video_id,
              score: 1.0,
              span_seconds: trakeResult.stage2_alignment?.span_seconds || 0,
              submission_code: trakeResult.submission?.submission_code,
              aligned_events: trakeResult.stage2_alignment?.aligned_events || [],
            } : null
          )
          const filteredCandidates = candidateVideos.filter(c =>
            !trakeCandidateFilter.trim() || c.video_id.toLowerCase().includes(trakeCandidateFilter.trim().toLowerCase())
          )

          if (!activeCandidate) {
            return (
              <div style={{
                background: '#fff',
                border: '1.5px solid #ffa39e',
                borderRadius: '12px',
                padding: '24px',
                textAlign: 'center',
                color: '#cf1322',
                margin: '20px 0'
              }}>
                <div style={{ fontSize: '16px', fontWeight: 'bold', marginBottom: '8px' }}>
                   Tất cả các candidate videos đều đã bị ẩn trong Blacklist!
                </div>
                <div style={{ fontSize: '13px', color: '#595959', marginBottom: '14px' }}>
                  Bạn có thể bấm "Khôi phục tất cả" ở bảng phía trên để xem lại các video này, hoặc nhập thêm từ khóa OCR/ASR và tìm kiếm lại.
                </div>
                <button
                  style={{ background: '#1677ff', color: '#fff', border: 'none', padding: '6px 18px', borderRadius: '6px', cursor: 'pointer', fontWeight: 'bold' }}
                  onClick={() => clearBlacklist(trakeBlacklist.size)}
                >
                  ↺ Khôi phục toàn bộ {trakeBlacklist.size} video đã ẩn
                </button>
              </div>
            )
          }

          const currentSpanKeyframes = trakeSpanCache[activeCandidate.video_id] || (activeCandidate.video_id === trakeResult.selected_video_id ? trakeResult.span_keyframes : [])

          return (
            <div>
              {/* ── 1. CANDIDATE VIDEOS SELECTOR GRID (GỢI Ý TỐI ĐA 50 VIDEOS) ── */}
              {candidateVideos.length > 0 && (
                <div style={{
                  background: '#ffffff',
                  border: '1.5px solid #d9e8ff',
                  borderRadius: '12px',
                  padding: '16px 20px',
                  marginBottom: '20px',
                  boxShadow: '0 2px 10px rgba(0, 0, 0, 0.04)'
                }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '10px', marginBottom: '14px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                      <span style={{ fontSize: '15.5px', fontWeight: 'bold', color: '#0958d9' }}>
                         Danh Sách {candidateVideos.length} Candidate Videos Đề Xuất
                      </span>
                      <Tag color="blue" style={{ fontWeight: 'bold' }}>
                        Top {candidateVideos.length}
                      </Tag>
                      {trakeBlacklist.size > 0 && (
                        <Tag color="red" style={{ fontWeight: 'bold' }}>
                          {trakeBlacklist.size} video đã ẩn
                        </Tag>
                      )}
                      <span style={{ fontSize: '12px', color: '#8c8c8c', marginLeft: '4px' }}>
                         Rê chuột qua các ô E1..E4 để đổi ảnh to xem chi tiết
                      </span>
                    </div>

                    <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                      <input
                        style={{
                          height: '32px',
                          padding: '0 10px',
                          fontSize: '12.5px',
                          border: '1px solid #d9d9d9',
                          borderRadius: '6px',
                          outline: 'none',
                          minWidth: '200px'
                        }}
                        placeholder="Lọc Video ID (VD: L26_V...)"
                        value={trakeCandidateFilter}
                        onChange={e => setTrakeCandidateFilter(e.target.value)}
                      />
                      {trakeCandidateFilter && (
                        <button
                          style={{ background: 'none', border: 'none', color: '#8c8c8c', cursor: 'pointer', fontSize: '12px' }}
                          onClick={() => setTrakeCandidateFilter('')}
                        >
                           Xóa lọc
                        </button>
                      )}
                    </div>
                  </div>

                  <div style={{
                    display: 'grid',
                    gridTemplateColumns: 'repeat(auto-fill, minmax(280px, 1fr))',
                    gap: '16px',
                    maxHeight: '560px',
                    overflowY: 'auto',
                    padding: '4px 6px 4px 2px'
                  }}>
                    {filteredCandidates.map((cand, idx) => {
                      const isSelected = activeCandidate?.video_id === cand.video_id
                      const activeHoverIdx = trakeCardHover[cand.video_id] ?? 0
                      const activeEv = (cand.aligned_events && cand.aligned_events[activeHoverIdx]) || cand.aligned_events?.[0]
                      const mainImgUrl = makeImageUrl(activeEv)

                      return (
                        <div
                          key={cand.video_id}
                          style={{
                            background: isSelected ? '#f0f7ff' : '#ffffff',
                            border: isSelected ? '2px solid #1677ff' : '1px solid #d9d9d9',
                            borderRadius: '10px',
                            overflow: 'hidden',
                            cursor: 'pointer',
                            transition: 'all 0.2s ease',
                            boxShadow: isSelected ? '0 4px 16px rgba(22, 119, 255, 0.22)' : '0 2px 8px rgba(0, 0, 0, 0.04)',
                            display: 'flex',
                            flexDirection: 'column'
                          }}
                          onClick={() => selectAndPlayCandidate(cand, idx, activeHoverIdx)}
                        >
                          {/* ── Main Big Thumbnail (Height: 155px matching KIS/QA .cardThumb) ── */}
                          <div
                            style={{
                              height: '155px',
                              background: '#141414',
                              position: 'relative',
                              overflow: 'hidden',
                              display: 'flex',
                              alignItems: 'center',
                              justifyContent: 'center'
                            }}
                            title={`Click để mở video ${cand.video_id} tại Event ${activeEv?.event_index || 1}`}
                          >
                            {mainImgUrl ? (
                              <img
                                src={mainImgUrl}
                                alt=""
                                loading="lazy"
                                decoding="async"
                                style={{
                                  width: '100%',
                                  height: '100%',
                                  objectFit: 'cover',
                                  display: 'block',
                                  transition: 'transform 0.25s ease'
                                }}
                                onError={e => { e.currentTarget.style.display = 'none' }}
                              />
                            ) : (
                              <div style={{ color: '#8c8c8c', fontSize: '13px', fontWeight: 'bold' }}>
                                {cand.video_id}
                              </div>
                            )}

                            {/* Rank Badge */}
                            <span style={{
                              position: 'absolute',
                              top: '8px',
                              left: '8px',
                              background: 'rgba(0, 0, 0, 0.75)',
                              color: '#ffffff',
                              fontSize: '11.5px',
                              fontWeight: 'bold',
                              padding: '2px 8px',
                              borderRadius: '4px',
                              backdropFilter: 'blur(4px)',
                              boxShadow: '0 2px 4px rgba(0,0,0,0.3)'
                            }}>
                              #{cand.rank || (idx + 1)}
                            </span>

                            {/* Match Tags (OCR / ASR) */}
                            <div style={{ position: 'absolute', top: '8px', left: '48px', display: 'flex', gap: '4px' }}>
                              {cand.has_ocr_match && (
                                <Tag color="cyan" style={{ fontSize: '10px', margin: 0, padding: '0 4px', fontWeight: 'bold', border: 'none', background: 'rgba(19, 194, 194, 0.9)', color: '#fff' }}>
                                   OCR
                                </Tag>
                              )}
                              {cand.has_asr_match && (
                                <Tag color="green" style={{ fontSize: '10px', margin: 0, padding: '0 4px', fontWeight: 'bold', border: 'none', background: 'rgba(82, 196, 26, 0.9)', color: '#fff' }}>
                                   ASR
                                </Tag>
                              )}
                            </div>

                            {/* Score Chip */}
                            <span style={{
                              position: 'absolute',
                              top: '8px',
                              right: '8px',
                              background: '#1677ff',
                              color: '#ffffff',
                              fontSize: '11.5px',
                              fontWeight: 'bold',
                              padding: '2px 8px',
                              borderRadius: '4px',
                              boxShadow: '0 2px 4px rgba(0,0,0,0.3)'
                            }}>
                              {(cand.score * 100).toFixed(0)}%
                            </span>

                            {/* Event Indicator Banner */}
                            {activeEv && (
                              <div style={{
                                position: 'absolute',
                                bottom: '6px',
                                left: '8px',
                                background: 'rgba(0, 0, 0, 0.75)',
                                color: '#ffffff',
                                fontSize: '11px',
                                padding: '2px 7px',
                                borderRadius: '4px',
                                backdropFilter: 'blur(3px)',
                                display: 'flex',
                                alignItems: 'center',
                                gap: '5px'
                              }}>
                                <span style={{ color: '#69b1ff', fontWeight: 'bold' }}>E{activeEv.event_index}</span>
                                <span>• Frame #{activeEv.frame_id}</span>
                                <span style={{ color: '#d9d9d9' }}>({activeEv.frame_stamp}s)</span>
                              </div>
                            )}

                            {/* Quick Play Hover Indicator */}
                            <div style={{
                              position: 'absolute',
                              bottom: '6px',
                              right: '8px',
                              background: 'rgba(22, 119, 255, 0.85)',
                              color: '#fff',
                              fontSize: '10.5px',
                              padding: '2px 7px',
                              borderRadius: '4px',
                              fontWeight: 'bold',
                              boxShadow: '0 1px 3px rgba(0,0,0,0.3)'
                            }}>
                              ▶ Xem
                            </div>
                          </div>

                          {/* ── Mini Event Thumbnails Strip (Hover to switch Big Thumbnail) ── */}
                          {cand.aligned_events && cand.aligned_events.length > 0 && (
                            <div
                              style={{
                                display: 'flex',
                                gap: '4px',
                                padding: '6px 8px',
                                background: isSelected ? '#e6f4ff' : '#f5f7fa',
                                borderBottom: '1px solid #e8e8e8'
                              }}
                              onClick={e => e.stopPropagation()}
                            >
                              {cand.aligned_events.map((ev, eIdx) => {
                                const evImg = makeImageUrl(ev)
                                const isActiveThumb = activeHoverIdx === eIdx
                                return (
                                  <div
                                    key={eIdx}
                                    style={{
                                      flex: 1,
                                      height: '46px',
                                      background: '#e0e0e0',
                                      borderRadius: '4px',
                                      overflow: 'hidden',
                                      position: 'relative',
                                      cursor: 'pointer',
                                      border: isActiveThumb ? '2px solid #1677ff' : '1px solid #d9d9d9',
                                      boxShadow: isActiveThumb ? '0 0 6px rgba(22, 119, 255, 0.45)' : 'none',
                                      transition: 'all 0.15s ease',
                                      transform: isActiveThumb ? 'scale(1.04)' : 'none'
                                    }}
                                    onMouseEnter={() => setTrakeCardHover(prev => ({ ...prev, [cand.video_id]: eIdx }))}
                                    onClick={() => {
                                      setTrakeCardHover(prev => ({ ...prev, [cand.video_id]: eIdx }))
                                      selectAndPlayCandidate(cand, idx, eIdx)
                                    }}
                                    title={`E${ev.event_index}: Frame #${ev.frame_id} (${ev.frame_stamp}s) - Rê chuột để phóng to, bấm để xem`}
                                  >
                                    {evImg ? (
                                      <img
                                        src={evImg}
                                        alt=""
                                        loading="lazy"
                                        decoding="async"
                                        style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                                        onError={e => { e.currentTarget.style.display = 'none' }}
                                      />
                                    ) : null}
                                    <span style={{
                                      position: 'absolute',
                                      top: '1px',
                                      left: '2px',
                                      background: isActiveThumb ? '#1677ff' : 'rgba(0,0,0,0.65)',
                                      color: '#fff',
                                      fontSize: '9px',
                                      fontWeight: 'bold',
                                      padding: '0 3px',
                                      borderRadius: '2px'
                                    }}>
                                      E{ev.event_index}
                                    </span>
                                  </div>
                                )
                              })}
                            </div>
                          )}

                          {/* ── Card Body: Info & Actions ── */}
                          <div style={{ padding: '8px 10px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
                            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                              <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                                <span style={{ fontWeight: 'bold', fontSize: '13.5px', color: isSelected ? '#1677ff' : '#1f1f1f' }}>
                                  {cand.video_id}
                                </span>
                                {isSelected && (
                                  <Tag color="blue" style={{ fontSize: '10px', margin: 0, padding: '0 4px', fontWeight: 'bold' }}>Đang chọn</Tag>
                                )}
                              </div>
                              <div style={{ fontSize: '11px', color: '#595959' }}>
                                ⏱ <span style={{ color: '#0958d9', fontWeight: 'bold' }}>{cand.span_seconds}s</span> span
                              </div>
                            </div>

                            {/* Actions: Mở Video, Copy, Ẩn */}
                            <div style={{ display: 'flex', gap: '6px', alignItems: 'center', marginTop: '2px' }} onClick={e => e.stopPropagation()}>
                              <button
                                style={{
                                  flex: 1,
                                  padding: '5px 0',
                                  fontSize: '11.5px',
                                  fontWeight: 'bold',
                                  background: isSelected ? '#0958d9' : '#1677ff',
                                  color: '#fff',
                                  border: 'none',
                                  borderRadius: '5px',
                                  cursor: 'pointer',
                                  display: 'flex',
                                  alignItems: 'center',
                                  justifyContent: 'center',
                                  gap: '4px',
                                  boxShadow: '0 2px 5px rgba(22, 119, 255, 0.25)'
                                }}
                                onClick={() => selectAndPlayCandidate(cand, idx, activeHoverIdx)}
                                title="Mở trình phát video lên màn hình"
                              >
                                ▶ {isSelected ? 'Đang xem · Mở Video' : 'Chọn & Xem Video'}
                              </button>
                              <button
                                style={{
                                  padding: '4px 8px',
                                  fontSize: '11px',
                                  background: '#f6ffed',
                                  color: '#389e0d',
                                  border: '1px solid #b7eb8f',
                                  borderRadius: '5px',
                                  cursor: 'pointer',
                                  fontWeight: 'bold'
                                }}
                                title="Copy mã nộp BTC"
                                onClick={() => {
                                  navigator.clipboard.writeText(cand.submission_code)
                                  message.success(` Đã copy mã nộp: ${cand.submission_code}`)
                                }}
                              >
                                 Copy
                              </button>
                              <button
                                style={{
                                  padding: '4px 8px',
                                  fontSize: '11px',
                                  background: '#fff1f0',
                                  color: '#cf1322',
                                  border: '1px solid #ffa39e',
                                  borderRadius: '5px',
                                  cursor: 'pointer',
                                  fontWeight: 'bold'
                                }}
                                title={`Ẩn video ${cand.video_id} khỏi đề xuất TRAKE`}
                                onClick={() => {
                                  addToBlacklist({ video_id: cand.video_id })
                                  const remaining = candidateVideos.filter(c => c.video_id !== cand.video_id)
                                  if (remaining.length > 0) {
                                    selectTrakeCandidate(remaining[0], 0)
                                  }
                                }}
                              >
                                 Ẩn
                              </button>
                            </div>
                          </div>
                        </div>
                      )
                    })}
                  </div>
                </div>
              )}

              {/* ── 2. ACTIVE VIDEO FOCUS TIMELINE DASHBOARD ── */}
              <div style={{
                background: '#ffffff',
                border: '1.5px solid #91caff',
                borderRadius: '12px',
                padding: '20px',
                marginBottom: '24px',
                boxShadow: '0 4px 16px rgba(22, 119, 255, 0.08)'
              }}>
                {/* Active Video Header */}
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '10px', borderBottom: '1px solid #e6f4ff', paddingBottom: '12px', marginBottom: '16px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                    <div style={{ fontSize: '17px', fontWeight: 'bold', color: '#1677ff' }}>
                      CHI TIẾT CHUỖI SỰ KIỆN TRAKE
                    </div>
                    <Tag color="blue" style={{ fontSize: '13.5px', padding: '3px 12px', fontWeight: 'bold' }}>
                      Target Video: {activeCandidate.video_id} (Rank #{activeCandidate.rank || (selectedTrakeIdx + 1)})
                    </Tag>
                    <Tag color="cyan" style={{ fontSize: '12.5px', padding: '2px 8px', fontWeight: 'bold' }}>
                      Khoảng cách E1→EN: {activeCandidate.span_seconds}s
                    </Tag>
                  </div>

                  <button
                    style={{
                      background: '#fff1f0',
                      color: '#cf1322',
                      border: '1.5px solid #ffa39e',
                      borderRadius: '6px',
                      padding: '5px 14px',
                      fontSize: '12px',
                      fontWeight: 'bold',
                      cursor: 'pointer'
                    }}
                    onClick={() => {
                      addToBlacklist({ video_id: activeCandidate.video_id })
                      const remaining = candidateVideos.filter(c => c.video_id !== activeCandidate.video_id)
                      if (remaining.length > 0) {
                        selectTrakeCandidate(remaining[0], 0)
                      }
                    }}
                  >
                     Ẩn video {activeCandidate.video_id} này
                  </button>
                </div>

                {/* Official BTC Submission Code Banner */}
                <div style={{ background: '#f0f5ff', border: '1.5px dashed #adc6ff', padding: '12px 16px', borderRadius: '8px', marginBottom: '18px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '10px' }}>
                  <div>
                    <span style={{ fontSize: '13px', color: '#0958d9', fontWeight: 'bold', marginRight: '8px' }}>BTC SUBMISSION CODE:</span>
                    <code style={{ fontSize: '16px', color: '#1677ff', fontWeight: 'bold', fontFamily: 'monospace' }}>
                      {activeCandidate.submission_code}
                    </code>
                  </div>
                  <div style={{ display: 'flex', gap: '8px' }}>
                    <button
                      className={styles.btnAction}
                      style={{ background: '#52c41a', color: '#fff', border: 'none', padding: '6px 14px', borderRadius: '6px', cursor: 'pointer', fontWeight: 'bold' }}
                      onClick={() => {
                        const code = activeCandidate.submission_code
                        if (code) {
                          navigator.clipboard.writeText(code)
                          message.success(` Đã copy mã nộp: ${code}`)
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
                          video_id: activeCandidate.video_id,
                          submission_code: activeCandidate.submission_code,
                          frames: activeCandidate.aligned_events?.map(e => e.frame_id) || []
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
                  gridTemplateColumns: `repeat(${activeCandidate.aligned_events?.length || 4}, 1fr)`,
                  gap: '14px',
                  overflowX: 'auto',
                  paddingBottom: '10px'
                }}>
                  {activeCandidate.aligned_events?.map((ev, idx) => {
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
                              loading="lazy"
                              decoding="async"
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
                                original_submission_code: activeCandidate?.submission_code,
                                submission_code: activeCandidate?.submission_code,
                                trakeEvents: activeCandidate?.aligned_events || [],
                                onAssignTrakeEvent: (evIdx, fId, stamp, code) => {
                                  handleUpdateTrakeEvent(activeCandidate?.video_id || ev.video_id, evIdx, fId, stamp, code)
                                },
                                onCopy: (code) => {
                                  navigator.clipboard.writeText(code)
                                  message.success(` Đã copy mã nộp: ${code}`)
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



                {/* Collapsible 100 Variations Portfolio Table */}
                {showPortfolio && trakeResult.submission?.all_submissions && (
                  <div style={{ marginTop: '20px', borderTop: '1px solid #e6f4ff', paddingTop: '16px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '10px', flexWrap: 'wrap', gap: '8px' }}>
                      <div style={{ fontSize: '15px', fontWeight: 'bold', color: '#1f1f1f' }}>
                        DANH SÁCH 100 BIẾN THỂ NỘP BÀI (PORTFOLIO VARIATIONS — TỐI ƯU FINAL SCORE R@k):
                      </div>
                      <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
                        <button
                          style={{ background: '#1677ff', color: '#fff', border: 'none', padding: '4px 12px', borderRadius: '4px', fontSize: '12px', cursor: 'pointer', fontWeight: 'bold' }}
                          onClick={() => {
                            const top10 = trakeResult.submission.all_submissions.slice(0, 10)
                            const codes = top10.map(s => s.submission_code).join('\n')
                            navigator.clipboard.writeText(codes)
                            message.success(` Đã copy Top 10 biến thể TRAKE!`)
                          }}
                        >
                           Copy Top 10
                        </button>
                        <button
                          style={{ background: '#722ed1', color: '#fff', border: 'none', padding: '4px 12px', borderRadius: '4px', fontSize: '12px', cursor: 'pointer', fontWeight: 'bold' }}
                          onClick={() => {
                            const codes = trakeResult.submission.all_submissions.map(s => s.submission_code).join('\n')
                            navigator.clipboard.writeText(codes)
                            message.success(` Đã copy tất cả ${trakeResult.submission.all_submissions.length} biến thể!`)
                          }}
                        >
                           Copy tất cả
                        </button>
                        <Tag color="blue">{trakeResult.submission.portfolio_strategy}</Tag>
                      </div>
                    </div>
                    <div style={{ maxHeight: '280px', overflowY: 'auto', border: '1px solid #d9d9d9', borderRadius: '6px' }}>
                      <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px', textAlign: 'left' }}>
                        <thead style={{ background: '#fafafa', borderBottom: '1px solid #d9d9d9', position: 'sticky', top: 0 }}>
                          <tr>
                            <th style={{ padding: '8px 12px', width: '60px' }}>Rank</th>
                            <th style={{ padding: '8px 12px' }}>Mã Nộp Chuẩn BTC (&lt;video_id&gt;, &lt;f1&gt;, &lt;f2&gt;, ...)</th>
                            <th style={{ padding: '8px 12px', width: '140px' }}>Confidence Score</th>
                            <th style={{ padding: '8px 12px', width: '100px', textAlign: 'center' }}>Thao tác</th>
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
                                    message.success(` Đã copy Rank #${sIdx + 1}: ${sub.submission_code}`)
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
            </div>
          )
        })()}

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
                 Ẩn tất cả frame ({activeResults.length})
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
                    onChange={taskType === 'kis' ? setKisPage : taskType === 'qa' ? setQaPage : undefined}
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
          ocr_evidence={typeof ytUrl === 'object' ? ytUrl.ocr_evidence : null}
          asr_evidence={typeof ytUrl === 'object' ? ytUrl.asr_evidence : null}
          answer={typeof ytUrl === 'object' ? ytUrl.answer : ''}
          originalSubmissionCode={
            typeof ytUrl === 'object' && ytUrl.original_submission_code
              ? ytUrl.original_submission_code
              : (typeof ytUrl === 'object' && ytUrl.submission_code
                  ? ytUrl.submission_code
                  : (taskType === 'trake' ? activeCandidate?.submission_code : ''))
          }
          trakeEvents={
            typeof ytUrl === 'object' && ytUrl.trakeEvents
              ? ytUrl.trakeEvents
              : (taskType === 'trake' ? (activeCandidate?.aligned_events || []) : [])
          }
          onAssignTrakeEvent={
            typeof ytUrl === 'object' && ytUrl.onAssignTrakeEvent
              ? ytUrl.onAssignTrakeEvent
              : (taskType === 'trake' ? (evIdx, fId, stamp, code) => {
                  handleUpdateTrakeEvent(
                    typeof ytUrl === 'object' ? (ytUrl.video_id || activeCandidate?.video_id) : activeCandidate?.video_id,
                    evIdx, fId, stamp, code
                  )
                } : null)
          }
          onCopy={typeof ytUrl === 'object' ? ytUrl.onCopy : null}
          notepadUnitMode={notepadUnitMode}
          onAppendToNotepad={notepadAppend}
          onOpenSubmit={(info) => {
            setAnsInf({
              type: taskType,
              ...info
            })
            setAnsOpen(true)
          }}
          onClose={() => setYtUrl(null)}
        />
      )}

      {ansOpen && ansInf && (
        <AnsModal
          open={ansOpen}
          onClose={() => setAnsOpen(false)}
          initialType={ansInf.type || taskType}
          infor={ansInf}
          dresSession={dresSession}
          notepadUnitMode={notepadUnitMode}
          onAppendToNotepad={notepadAppend}
        />
      )}

      {/* Cross-Temporal Custom JSON Import / Export Modal */}
      {renderJsonModal()}
    </div>
  )
}
