// AnsModal.jsx — Modal nộp bài đa thể thức (Universal Submission Modal) cho AIC 2026
// Cho phép chuyển đổi thể thức nộp giữa KIS, Video Q&A và TRAKE bất kể đang ở luồng tìm kiếm nào
// Hỗ trợ nộp trực tuyến qua DRES, thêm vào CSV Notepad (chọn mode ms / frameID), và copy mã nộp chuẩn BTC.

import { useState, useEffect } from 'react'
import { Input, Tag, message } from 'antd'
import { dresSubmitAnswer } from './api.js'
import styles from './Modal.module.css'

export default function AnsModal({
  open,
  onClose,
  initialType = 'kis',
  infor,
  dresSession,
  notepadUnitMode = 'frame',
  onAppendToNotepad,
}) {
  if (!open) return null

  const data = infor || {}
  const rawItem = data.item || {}
  const fps = Number(data.fps || rawItem.fps || 25)
  const videoIdDefault = data.video_id || rawItem.video_id || ''
  const frameIdDefault = Number(data.frame_id ?? rawItem.frame_id ?? 0)
  const frameStampDefault = Number(data.frame_stamp ?? rawItem.frame_stamp ?? (frameIdDefault / fps))
  const mstimeDefault = Math.floor(frameStampDefault * 1000)

  // ── Format Tab: 'kis' | 'qa' | 'trake' ──
  const [activeFormat, setActiveFormat] = useState(initialType || 'kis')

  // ── Time Unit Mode (ms vs frameID) ──
  const [unitMode, setUnitMode] = useState(notepadUnitMode || 'frame') // 'frame' | 'ms'

  // ── KIS State ──
  const [kisVideoId, setKisVideoId] = useState(videoIdDefault)
  const [kisFrameId, setKisFrameId] = useState(String(frameIdDefault))
  const [kisTimestamp, setKisTimestamp] = useState(String(mstimeDefault))

  // ── QA State ──
  const [qaVideoId, setQaVideoId] = useState(videoIdDefault)
  const [qaFrameId, setQaFrameId] = useState(String(frameIdDefault))
  const [qaTimestamp, setQaTimestamp] = useState(String(mstimeDefault))
  const [qaAnswer, setQaAnswer] = useState(data.answer || data.suggestedAnswer || '')

  // ── TRAKE State ──
  const [trakeVideoId, setTrakeVideoId] = useState(videoIdDefault)
  const initialTrakeFrames = data.trakeEvents && data.trakeEvents.length > 0
    ? data.trakeEvents.map(e => String(e.frame_id || e))
    : data.submission_code
    ? data.submission_code.split(',').slice(1).map(s => s.trim())
    : [String(frameIdDefault)]
  const [trakeFrames, setTrakeFrames] = useState(initialTrakeFrames)

  // ── Submission State ──
  const [submitting, setSubmitting] = useState(false)
  const [result, setResult] = useState(null)
  const [latency, setLatency] = useState(null)

  const sessionOk = Boolean(dresSession?.sessionId && dresSession?.evaluationId)

  // Khi infor hoặc initialType thay đổi
  useEffect(() => {
    if (initialType) setActiveFormat(initialType)
  }, [initialType])

  // Chuyển đổi nhanh Frame -> ms cho KIS
  const handleConvertFrameToMs = (fId) => {
    const n = parseInt(fId, 10)
    if (!isNaN(n)) {
      const ms = Math.round((n / fps) * 1000)
      setKisTimestamp(String(ms))
      setQaTimestamp(String(ms))
      message.info(`Frame #${n} @ ${fps}fps = ${ms} ms`)
    }
  }

  // Chuyển đổi nhanh MM:SS -> ms
  const handleConvertMmSsToMs = (val, setField) => {
    const m = String(val).match(/^(\d{1,2}):(\d{1,2}(?:\.\d+)?)$/)
    if (m) {
      const ms = Math.round((parseFloat(m[1]) * 60 + parseFloat(m[2])) * 1000)
      setField(String(ms))
      message.info(`${val} = ${ms} ms`)
    }
  }

  // ── Sinh chuỗi mã nộp theo thể thức và chế độ unitMode ──
  const getSubmissionStrings = () => {
    let dresPayload = null
    let notepadCode = ''
    let btcCode = ''

    if (activeFormat === 'kis') {
      const vid = kisVideoId.trim()
      const t = kisTimestamp.trim() || '0'
      const f = kisFrameId.trim() || '0'

      dresPayload = {
        answerSets: [{
          answers: [{
            mediaItemName: vid,
            start: t,
            end: t,
          }]
        }]
      }
      btcCode = `${vid},${unitMode === 'ms' ? t : f}`
      notepadCode = `${vid},${unitMode === 'ms' ? t : f}`
    } else if (activeFormat === 'qa') {
      const vid = qaVideoId.trim()
      const ans = qaAnswer.trim()
      const t = qaTimestamp.trim() || '0'
      const f = qaFrameId.trim() || '0'

      // BTC DRES v2 format: QA-<ANSWER>-<VIDEO_ID>-<TIME(ms)>
      const timeVal = unitMode === 'ms' ? t : f
      btcCode = `QA-${ans || '<answer>'}-${vid}-${t}`
      notepadCode = `QA-${ans || '<answer>'}-${vid}-${timeVal}`
      dresPayload = {
        answerSets: [{
          answers: [{
            text: `QA-${ans}-${vid}-${t}`
          }]
        }]
      }
    } else if (activeFormat === 'trake') {
      const vid = trakeVideoId.trim()
      const fList = trakeFrames.filter(f => f && f.trim())
      const framesStr = fList.join(',')

      // BTC DRES v2 format: TR-<VIDEO_ID>-<FRAME_1>,<FRAME_2>,...
      btcCode = `TR-${vid}-${framesStr || '<frame_ids>'}`
      notepadCode = btcCode
      dresPayload = {
        answerSets: [{
          answers: [{
            text: `TR-${vid}-${framesStr}`
          }]
        }]
      }
    }

    return { dresPayload, notepadCode, btcCode }
  }

  const { dresPayload, notepadCode, btcCode } = getSubmissionStrings()

  // ── Nộp trực tuyến lên DRES ──
  const handleSubmitDres = async () => {
    if (!sessionOk) {
      message.error('Chưa đăng nhập DRES! Vui lòng đăng nhập trên bảng DRES Panel trước.')
      return
    }

    if (activeFormat === 'kis' && !kisVideoId.trim()) {
      message.warning('Vui lòng nhập Video ID!')
      return
    }
    if (activeFormat === 'qa') {
      if (!qaAnswer.trim()) {
        message.warning('Vui lòng nhập câu trả lời cho Video Q&A!')
        return
      }
      if (!qaVideoId.trim()) {
        message.warning('Vui lòng nhập Video ID!')
        return
      }
    }
    if (activeFormat === 'trake') {
      if (!trakeVideoId.trim()) {
        message.warning('Vui lòng nhập Video ID!')
        return
      }
      const validFrames = trakeFrames.filter(f => f && f.trim())
      if (validFrames.length === 0) {
        message.warning('Vui lòng nhập ít nhất 1 Frame ID cho TRAKE!')
        return
      }
    }

    setSubmitting(true)
    setResult(null)
    const t0 = performance.now()

    try {
      const resp = await dresSubmitAnswer(
        dresSession.evaluationId,
        dresSession.sessionId,
        dresPayload
      )
      const lat = Math.round(performance.now() - t0)
      setLatency(lat)
      setResult({ ok: true, data: resp.data, status: resp.status })
      message.success(`✅ Nộp ${activeFormat.toUpperCase()} lên DRES thành công (${lat}ms)!`)
    } catch (err) {
      const lat = Math.round(performance.now() - t0)
      setLatency(lat)
      const desc = err?.response?.data?.description || err?.response?.data?.message || err.message
      const st = err?.response?.status || 500
      setResult({ ok: false, msg: desc, status: st })
      message.error(`Lỗi DRES (HTTP ${st}): ${desc}`)
    } finally {
      setSubmitting(false)
    }
  }

  // ── Thêm vào CSV Notepad ──
  const handleAddToNotepad = () => {
    if (!notepadCode || notepadCode.includes('<')) {
      message.warning('Vui lòng điền đủ thông tin trước khi thêm vào Notepad!')
      return
    }
    if (onAppendToNotepad) {
      onAppendToNotepad(notepadCode)
    } else {
      navigator.clipboard.writeText(notepadCode)
      message.success(`📋 Đã copy mã nộp: ${notepadCode}`)
    }
  }

  // ── Copy Mã Nộp ──
  const handleCopyCode = () => {
    const textToCopy = notepadCode || btcCode
    navigator.clipboard.writeText(textToCopy)
    message.success(`✅ Đã copy mã nộp: ${textToCopy}`)
  }

  return (
    <div className={styles.overlay} onClick={e => { if (e.target === e.currentTarget) onClose() }}>
      <div className={styles.modal} style={{ width: 560, maxWidth: '95vw', maxHeight: '90vh' }}>
        {/* Header */}
        <div className={styles.modalHeader} style={{ background: '#f0f5ff', borderBottom: '1.5px solid #adc6ff' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <span style={{ fontSize: '15px', fontWeight: '800', color: '#0958d9' }}>
              🚀 NỘP BÀI THI AIC 2026 (DRES & NOTEPAD)
            </span>
            <Tag color={sessionOk ? 'green' : 'orange'} style={{ fontWeight: 'bold', fontSize: '10.5px', margin: 0 }}>
              {sessionOk ? 'DRES ĐÃ KẾT NỐI' : 'CHƯA ĐĂNG NHẬP DRES'}
            </Tag>
          </div>
          <button className={styles.closeBtn} onClick={onClose} title="Đóng modal">✕</button>
        </div>

        <div className={styles.modalBody} style={{ padding: '16px 20px' }}>
          {/* Format Tabs Selector (KIS / QA / TRAKE) */}
          <div style={{
            display: 'flex',
            background: '#f5f5f5',
            borderRadius: '8px',
            padding: '4px',
            gap: '4px',
            marginBottom: '16px',
            border: '1px solid #e8e8e8'
          }}>
            <button
              type="button"
              onClick={() => setActiveFormat('kis')}
              style={{
                flex: 1,
                padding: '8px 0',
                border: 'none',
                borderRadius: '6px',
                fontSize: '12.5px',
                fontWeight: 'bold',
                cursor: 'pointer',
                transition: 'all 0.2s',
                background: activeFormat === 'kis' ? '#1677ff' : 'transparent',
                color: activeFormat === 'kis' ? '#fff' : '#595959',
                boxShadow: activeFormat === 'kis' ? '0 2px 6px rgba(22, 119, 255, 0.3)' : 'none',
              }}
            >
              🎬 KIS (Textual / Video)
            </button>
            <button
              type="button"
              onClick={() => setActiveFormat('qa')}
              style={{
                flex: 1,
                padding: '8px 0',
                border: 'none',
                borderRadius: '6px',
                fontSize: '12.5px',
                fontWeight: 'bold',
                cursor: 'pointer',
                transition: 'all 0.2s',
                background: activeFormat === 'qa' ? '#722ed1' : 'transparent',
                color: activeFormat === 'qa' ? '#fff' : '#595959',
                boxShadow: activeFormat === 'qa' ? '0 2px 6px rgba(114, 46, 209, 0.3)' : 'none',
              }}
            >
              ❓ Video Q&A (Hỏi & Đáp)
            </button>
            <button
              type="button"
              onClick={() => setActiveFormat('trake')}
              style={{
                flex: 1,
                padding: '8px 0',
                border: 'none',
                borderRadius: '6px',
                fontSize: '12.5px',
                fontWeight: 'bold',
                cursor: 'pointer',
                transition: 'all 0.2s',
                background: activeFormat === 'trake' ? '#fa8c16' : 'transparent',
                color: activeFormat === 'trake' ? '#fff' : '#595959',
                boxShadow: activeFormat === 'trake' ? '0 2px 6px rgba(250, 140, 22, 0.3)' : 'none',
              }}
            >
              ⏱️ TRAKE (Chuỗi Sự Kiện)
            </button>
          </div>

          {/* Frame & Target Info Bar */}
          <div style={{
            background: '#fafafa',
            border: '1px solid #d9d9d9',
            borderRadius: '6px',
            padding: '8px 12px',
            marginBottom: '14px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: '8px',
            fontSize: '12px',
          }}>
            <div>
              <span style={{ color: '#8c8c8c' }}>Khung hình nguồn: </span>
              <strong style={{ color: '#1677ff' }}>{videoIdDefault || 'N/A'}</strong>
              <span style={{ margin: '0 6px', color: '#d9d9d9' }}>|</span>
              <span>Frame: <strong style={{ color: '#eb2f96' }}>#{frameIdDefault}</strong></span>
              <span style={{ margin: '0 6px', color: '#d9d9d9' }}>|</span>
              <span>{frameStampDefault.toFixed(2)}s ({mstimeDefault}ms)</span>
              <span style={{ margin: '0 6px', color: '#d9d9d9' }}>|</span>
              <span>{fps} FPS</span>
            </div>

            {/* Time Unit Mode Toggle (ms vs Frame ID) */}
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <span style={{ fontSize: '11px', fontWeight: 'bold', color: '#595959' }}>Chế độ nộp:</span>
              <div style={{ display: 'flex', border: '1px solid #adc6ff', borderRadius: '4px', overflow: 'hidden' }}>
                <button
                  type="button"
                  onClick={() => setUnitMode('frame')}
                  style={{
                    padding: '2px 8px',
                    fontSize: '11px',
                    fontWeight: 'bold',
                    border: 'none',
                    cursor: 'pointer',
                    background: unitMode === 'frame' ? '#1677ff' : '#fff',
                    color: unitMode === 'frame' ? '#fff' : '#1677ff',
                  }}
                  title="Nộp theo Frame ID (số khung hình)"
                >
                  Frame ID
                </button>
                <button
                  type="button"
                  onClick={() => setUnitMode('ms')}
                  style={{
                    padding: '2px 8px',
                    fontSize: '11px',
                    fontWeight: 'bold',
                    border: 'none',
                    cursor: 'pointer',
                    background: unitMode === 'ms' ? '#52c41a' : '#fff',
                    color: unitMode === 'ms' ? '#fff' : '#389e0d',
                  }}
                  title="Nộp theo mili-giây (ms)"
                >
                  Mili-giây (ms)
                </button>
              </div>
            </div>
          </div>

          {/* DRES Status Notice */}
          {!sessionOk && (
            <div style={{
              background: '#fffbe6',
              border: '1px solid #ffe58f',
              borderRadius: '6px',
              padding: '6px 12px',
              fontSize: '11.5px',
              color: '#d46b08',
              marginBottom: '14px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between'
            }}>
              <span>⚠️ Bạn chưa đăng nhập DRES. Bạn vẫn có thể Copy mã hoặc Thêm vào Notepad!</span>
            </div>
          )}

          {/* ═════════ TAB 1: KIS FORM ═════════ */}
          {activeFormat === 'kis' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              <div className={styles.formRow} style={{ marginBottom: 0 }}>
                <div className={styles.formLabel}>Video ID (mediaItemName):</div>
                <Input
                  value={kisVideoId}
                  onChange={e => setKisVideoId(e.target.value)}
                  placeholder="ví dụ: L01_V001 hoặc video_0042"
                />
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                <div className={styles.formRow} style={{ marginBottom: 0 }}>
                  <div className={styles.formLabel}>Số thứ tự Frame ID:</div>
                  <Input
                    value={kisFrameId}
                    onChange={e => {
                      setKisFrameId(e.target.value)
                      handleConvertFrameToMs(e.target.value)
                    }}
                    placeholder="ví dụ: 462"
                  />
                </div>
                <div className={styles.formRow} style={{ marginBottom: 0 }}>
                  <div className={styles.formLabel}>Mili-giây ms (DRES Timestamp):</div>
                  <Input
                    value={kisTimestamp}
                    onChange={e => {
                      setKisTimestamp(e.target.value)
                      handleConvertMmSsToMs(e.target.value, setKisTimestamp)
                    }}
                    placeholder="ví dụ: 18480 hoặc 00:18.500"
                  />
                </div>
              </div>

              {/* Helper Tools */}
              <div style={{ display: 'flex', gap: '6px', alignItems: 'center', flexWrap: 'wrap' }}>
                <span style={{ fontSize: '11px', color: '#8c8c8c' }}>Công cụ quy đổi nhanh:</span>
                <button
                  type="button"
                  onClick={() => handleConvertFrameToMs(kisFrameId)}
                  style={{ background: '#f0f5ff', border: '1px solid #adc6ff', color: '#1677ff', borderRadius: '4px', padding: '2px 8px', fontSize: '11px', cursor: 'pointer' }}
                >
                  ⚡ Đổi Frame #{kisFrameId} → ms (@{fps}fps)
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const ms = Math.floor(frameStampDefault * 1000)
                    setKisTimestamp(String(ms))
                  }}
                  style={{ background: '#f6ffed', border: '1px solid #b7eb8f', color: '#389e0d', borderRadius: '4px', padding: '2px 8px', fontSize: '11px', cursor: 'pointer' }}
                >
                  ⏮ Lấy mốc gốc ({mstimeDefault}ms)
                </button>
              </div>
            </div>
          )}

          {/* ═════════ TAB 2: QA FORM ═════════ */}
          {activeFormat === 'qa' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              <div className={styles.formRow} style={{ marginBottom: 0 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' }}>
                  <span className={styles.formLabel} style={{ color: '#722ed1' }}>
                    * Câu trả lời (Answer Text - Bắt buộc):
                  </span>
                  {data.answer && (
                    <Tag
                      color="purple"
                      style={{ cursor: 'pointer', fontSize: '11px', margin: 0 }}
                      onClick={() => setQaAnswer(data.answer)}
                      title="Bấm để lấy đáp án AI tìm được"
                    >
                      AI đề xuất: "{data.answer}"
                    </Tag>
                  )}
                </div>
                <Input
                  value={qaAnswer}
                  onChange={e => setQaAnswer(e.target.value)}
                  placeholder="Nhập nội dung câu trả lời (ví dụ: con mèo, 42, 15:30...)"
                  autoFocus
                />
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1.2fr 1fr', gap: '12px' }}>
                <div className={styles.formRow} style={{ marginBottom: 0 }}>
                  <div className={styles.formLabel}>Video ID chứa đáp án:</div>
                  <Input
                    value={qaVideoId}
                    onChange={e => setQaVideoId(e.target.value)}
                    placeholder="ví dụ: L01_V001"
                  />
                </div>
                <div className={styles.formRow} style={{ marginBottom: 0 }}>
                  <div className={styles.formLabel}>
                    {unitMode === 'ms' ? 'Thời gian (ms):' : 'Số thứ tự Frame:'}
                  </div>
                  <Input
                    value={unitMode === 'ms' ? qaTimestamp : qaFrameId}
                    onChange={e => {
                      if (unitMode === 'ms') {
                        setQaTimestamp(e.target.value)
                        handleConvertMmSsToMs(e.target.value, setQaTimestamp)
                      } else {
                        setQaFrameId(e.target.value)
                        handleConvertFrameToMs(e.target.value)
                      }
                    }}
                    placeholder={unitMode === 'ms' ? 'ví dụ: 24300' : 'ví dụ: 607'}
                  />
                </div>
              </div>

              {/* Rule Note */}
              <div style={{ fontSize: '11px', color: '#722ed1', background: '#f9f0ff', padding: '6px 10px', borderRadius: '4px', border: '1px solid #d3adf7' }}>
                📌 Chuỗi nộp chuẩn BTC: <code>QA-&lt;ANSWER&gt;-&lt;VIDEO_ID&gt;-&lt;TIME(ms)&gt;</code>
              </div>
            </div>
          )}

          {/* ═════════ TAB 3: TRAKE FORM ═════════ */}
          {activeFormat === 'trake' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              <div className={styles.formRow} style={{ marginBottom: 0 }}>
                <div className={styles.formLabel}>Video ID duy nhất chứa chuỗi sự kiện:</div>
                <Input
                  value={trakeVideoId}
                  onChange={e => setTrakeVideoId(e.target.value)}
                  placeholder="ví dụ: video_0055"
                />
              </div>

              <div className={styles.formRow} style={{ marginBottom: 0 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' }}>
                  <span className={styles.formLabel}>Danh sách Semantic Frame IDs theo thứ tự thời gian:</span>
                  <button
                    type="button"
                    onClick={() => setTrakeFrames(prev => [...prev, ''])}
                    style={{ background: '#f0f5ff', border: '1px solid #adc6ff', color: '#1677ff', borderRadius: '4px', padding: '1px 8px', fontSize: '11px', cursor: 'pointer', fontWeight: 'bold' }}
                  >
                    + Thêm Frame
                  </button>
                </div>

                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                  {trakeFrames.map((f, i) => (
                    <div key={i} style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                      <span style={{ fontSize: '11px', fontWeight: 'bold', color: '#fa8c16' }}>E{i + 1}:</span>
                      <input
                        style={{
                          width: '80px',
                          height: '28px',
                          border: '1.5px solid #d9d9d9',
                          borderRadius: '4px',
                          padding: '0 6px',
                          fontSize: '12px',
                          textAlign: 'center',
                          outline: 'none'
                        }}
                        value={f}
                        placeholder={`Frame ${i + 1}`}
                        onChange={e => {
                          const next = [...trakeFrames]
                          next[i] = e.target.value
                          setTrakeFrames(next)
                        }}
                      />
                      {trakeFrames.length > 1 && (
                        <button
                          type="button"
                          onClick={() => setTrakeFrames(prev => prev.filter((_, idx) => idx !== i))}
                          style={{ border: 'none', background: 'none', color: '#ff4d4f', cursor: 'pointer', fontSize: '14px', padding: 0 }}
                          title="Xóa frame này"
                        >
                          ✕
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              {/* Rule Note */}
              <div style={{ fontSize: '11px', color: '#d46b08', background: '#fff7e6', padding: '6px 10px', borderRadius: '4px', border: '1px solid #ffd591' }}>
                ⏱️ Chuỗi nộp chuẩn BTC: <code>TR-&lt;VIDEO_ID&gt;-&lt;FRAME_1&gt;,&lt;FRAME_2&gt;,...</code>
              </div>
            </div>
          )}

          {/* ═════════ PREVIEW & STATUS BANNER ═════════ */}
          <div style={{ marginTop: '14px', background: '#f5f5f5', borderRadius: '6px', padding: '8px 12px', border: '1px solid #e8e8e8' }}>
            <div style={{ fontSize: '11px', color: '#8c8c8c', marginBottom: '2px', fontWeight: 'bold' }}>
              MÃ NỘP SINH RA ({activeFormat.toUpperCase()} · Chế độ {unitMode.toUpperCase()}):
            </div>
            <code style={{
              display: 'block',
              fontSize: '12px',
              fontWeight: 'bold',
              color: '#0958d9',
              background: '#fff',
              padding: '6px 10px',
              borderRadius: '4px',
              border: '1px solid #d9d9d9',
              wordBreak: 'break-all',
              fontFamily: 'monospace'
            }}>
              {notepadCode || '(Chưa đủ thông tin)'}
            </code>
          </div>

          {/* Submission Result Banner */}
          {result && (
            <div style={{
              marginTop: '12px',
              padding: '10px 14px',
              borderRadius: '6px',
              border: result.ok ? '1.5px solid #b7eb8f' : '1.5px solid #ffa39e',
              background: result.ok ? '#f6ffed' : '#fff1f0',
              fontSize: '12px'
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' }}>
                <strong style={{ color: result.ok ? '#237804' : '#cf1322' }}>
                  {result.ok ? '🟢 DRES: NỘP THÀNH CÔNG' : '🔴 DRES: LỖI / BỊ TỪ CHỐI'}
                </strong>
                {latency != null && (
                  <span style={{ fontSize: '11px', color: '#8c8c8c' }}>{latency}ms · HTTP {result.status || 200}</span>
                )}
              </div>
              <div style={{ color: '#595959', wordBreak: 'break-all', fontFamily: 'monospace', fontSize: '11px' }}>
                {result.ok ? JSON.stringify(result.data) : result.msg}
              </div>
            </div>
          )}

          {/* ═════════ FOOTER ACTION BUTTONS ═════════ */}
          <div style={{
            display: 'flex',
            gap: '8px',
            marginTop: '18px',
            paddingTop: '12px',
            borderTop: '1px solid #f0f0f0',
            alignItems: 'center',
            flexWrap: 'wrap'
          }}>
            {/* Nộp DRES Button */}
            <button
              type="button"
              onClick={handleSubmitDres}
              disabled={submitting || !sessionOk}
              style={{
                flex: 1.4,
                height: '38px',
                background: !sessionOk ? '#d9d9d9' : submitting ? '#91caff' : '#1677ff',
                color: '#fff',
                border: 'none',
                borderRadius: '6px',
                fontWeight: 'bold',
                fontSize: '13px',
                cursor: !sessionOk || submitting ? 'not-allowed' : 'pointer',
                boxShadow: sessionOk ? '0 2px 6px rgba(22, 119, 255, 0.3)' : 'none',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: '6px'
              }}
              title={sessionOk ? 'Gửi bài nộp trực tiếp lên máy chủ DRES của BTC' : 'Hãy đăng nhập DRES trước'}
            >
              {submitting ? '⏳ Đang nộp...' : '🚀 Nộp Trực Tiếp DRES'}
            </button>

            {/* Thêm vào Notepad */}
            <button
              type="button"
              onClick={handleAddToNotepad}
              style={{
                flex: 1,
                height: '38px',
                background: '#52c41a',
                color: '#fff',
                border: 'none',
                borderRadius: '6px',
                fontWeight: 'bold',
                fontSize: '12.5px',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: '4px',
                boxShadow: '0 2px 6px rgba(82, 196, 26, 0.25)'
              }}
              title={`Thêm vào danh sách CSV Notepad bên phải (chế độ ${unitMode})`}
            >
              📋 Thêm Notepad
            </button>

            {/* Copy Mã Nộp */}
            <button
              type="button"
              onClick={handleCopyCode}
              style={{
                height: '38px',
                padding: '0 14px',
                background: '#fff',
                color: '#1677ff',
                border: '1.5px solid #adc6ff',
                borderRadius: '6px',
                fontWeight: 'bold',
                fontSize: '12.5px',
                cursor: 'pointer'
              }}
              title="Copy mã nộp vào clipboard"
            >
              Copy Mã
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
