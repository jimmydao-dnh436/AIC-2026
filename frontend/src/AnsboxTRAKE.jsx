// AnsboxTRAKE.jsx — Nộp đáp án TRAKE (Temporal Alignment) qua DRES
// Định dạng chuẩn BTC: { answerSets: [{ answers: [{ text: "TR-<VIDEO_ID>-<FRAME_ID1>,<FRAME_ID2>,..." }] }] }
import { useState } from 'react'
import { Input, message } from 'antd'
import { dresSubmitAnswer } from './api.js'
import styles from './Modal.module.css'

function timestampToFrame(ts, fps) {
  if (!ts) return null
  const m = String(ts).match(/^(\d{1,2}):(\d{1,2})$/)
  if (m) return Math.round((parseInt(m[1], 10) * 60 + parseInt(m[2], 10)) * (fps || 25))
  const n = parseInt(ts, 10)
  return isNaN(n) ? null : n
}

export default function AnsboxTRAKE({ inf, infor, onClose, dresSession }) {
  const data = infor || inf || {}
  const [videoId, setVideoId] = useState(data.video_id || '')
  const initialFrames = data.frames
    ? data.frames.map(String)
    : data.submission_code
    ? data.submission_code.split(',').slice(1).map(s => s.trim())
    : [String(data.frame_id ?? '')]

  const [frameIds, setFrameIds]     = useState(initialFrames)
  const [submitting, setSubmitting] = useState(false)
  const [result, setResult]         = useState(null)

  const sessionOk = dresSession?.sessionId && dresSession?.evaluationId

  const updateFrame = (i, val) => {
    const next = [...frameIds]
    next[i] = val
    setFrameIds(next)
  }

  const convertFrame = (i) => {
    const val = frameIds[i]
    if (/^\d{1,2}:\d{1,2}$/.test(val)) {
      const n = timestampToFrame(val, data.fps)
      if (n !== null) {
        const next = [...frameIds]
        next[i] = String(n)
        setFrameIds(next)
      }
    }
  }

  const addFrame = () => setFrameIds(prev => [...prev, ''])
  const removeFrame = (i) => {
    if (frameIds.length > 1) setFrameIds(prev => prev.filter((_, idx) => idx !== i))
  }

  const frameIdStr = frameIds.filter(f => f && f.trim()).join(',')
  // Format chuẩn DRES cho TRAKE: "TR-<VIDEO_ID>-<FRAME_ID1>,<FRAME_ID2>,..."
  const dresTrakeText = `TR-${videoId.trim()}-${frameIdStr || '<frame_ids>'}`

  const handleSubmit = async () => {
    if (!videoId.trim()) {
      message.warning('Vui lòng nhập Video ID!')
      return
    }
    if (frameIds.length === 0 || !frameIds[0].trim()) {
      message.warning('Vui lòng nhập ít nhất 1 Frame ID!')
      return
    }
    if (!sessionOk) {
      message.error('Chưa đăng nhập DRES! Vui lòng đăng nhập ở bảng DRES Panel trước.')
      return
    }
    setSubmitting(true)
    try {
      const text = `TR-${videoId.trim()}-${frameIdStr}`
      const body = {
        answerSets: [{
          answers: [{
            text
          }]
        }]
      }
      const resp = await dresSubmitAnswer(
        dresSession.evaluationId,
        dresSession.sessionId,
        body
      )
      setResult({ ok: true, data: resp.data })
      message.success('✅ Nộp TRAKE lên DRES thành công!')
    } catch (err) {
      const msg = err?.response?.data?.description ?? err?.response?.data?.message ?? err.message
      setResult({ ok: false, msg })
      message.error('Lỗi DRES: ' + msg)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className={styles.overlay} onClick={e => { if (e.target === e.currentTarget) onClose() }}>
      <div className={styles.modal} style={{ width: 520 }}>
        <div className={styles.modalHeader}>
          <span className={styles.modalTitle} style={{ fontWeight: 'bold' }}>🚀 Nộp đáp án DRES — TRAKE (Quy chế BTC AIC 2026)</span>
          <button className={styles.closeBtn} onClick={onClose}>✕</button>
        </div>
        <div className={styles.modalBody}>
          {/* DRES Session Status */}
          <div className={styles.infoBox} style={{
            background: sessionOk ? '#f6ffed' : '#fff1f0',
            border: sessionOk ? '1px solid #b7eb8f' : '1px solid #ffa39e',
            color: sessionOk ? '#237804' : '#ff4d4f',
            fontWeight: 'bold',
            fontSize: '12px',
            marginBottom: '8px'
          }}>
            {sessionOk
              ? `✅ DRES: ${dresSession.username} · Eval: ${dresSession.evaluationId?.slice(0,12)}...`
              : '⚠️ Chưa đăng nhập DRES — Hãy đăng nhập ở DRES Panel!'
            }
          </div>

          <div className={styles.infoBox} style={{ background: '#f0f5ff', border: '1px solid #adc6ff', color: '#0958d9', fontWeight: 'bold' }}>
            Video: <strong>{videoId}</strong> · Tổng cộng {frameIds.length} khoảnh khắc sự kiện
          </div>

          <div className={styles.formRow}>
            <div className={styles.formLabel}>Video ID:</div>
            <Input value={videoId} onChange={e => setVideoId(e.target.value)} />
          </div>

          <div className={styles.formRow}>
            <div className={styles.formLabel}>
              Danh sách Frame IDs tuần tự:
              <span style={{ color: '#8c8c8c', fontWeight: 400, marginLeft: 8, fontSize: '11.5px' }}>
                (Nhập số frame hoặc mm:ss — Enter để convert)
              </span>
            </div>
            <div className={styles.frameIdsWrap}>
              {frameIds.map((fid, i) => (
                <div key={i} className={styles.frameIdRow} style={{ display: 'flex', gap: '6px', marginBottom: '6px' }}>
                  <Input
                    value={fid}
                    placeholder={`Event ${i + 1} Frame (số hoặc mm:ss)`}
                    onChange={e => updateFrame(i, e.target.value)}
                    onBlur={() => convertFrame(i)}
                    onKeyDown={e => { if (e.key === 'Enter') convertFrame(i) }}
                  />
                  {frameIds.length > 1 && (
                    <button
                      className={styles.removeBtn}
                      style={{ background: '#fff1f0', border: '1px solid #ffa39e', color: '#ff4d4f', borderRadius: '4px', padding: '0 8px', cursor: 'pointer' }}
                      onClick={() => removeFrame(i)}
                    >
                      ✕
                    </button>
                  )}
                </div>
              ))}
              <button
                className={styles.addFrameBtn}
                style={{ background: '#f0f5ff', border: '1px dashed #91caff', color: '#1677ff', width: '100%', padding: '6px 0', borderRadius: '4px', cursor: 'pointer', fontWeight: 'bold' }}
                onClick={addFrame}
              >
                + Thêm Frame sự kiện tiếp theo
              </button>
            </div>
          </div>

          {/* Preview format DRES */}
          <div className={styles.infoBox} style={{ marginTop: 10, fontSize: 12, background: '#fafafa', border: '1px dashed #d9d9d9' }}>
            DRES Format: <code style={{ color: '#1677ff', fontWeight: 'bold' }}>{dresTrakeText}</code>
          </div>

          <button
            className={styles.submitBtn}
            style={{
              background: sessionOk ? '#1677ff' : '#d9d9d9',
              color: '#fff',
              fontWeight: 'bold',
              height: '38px',
              borderRadius: '6px',
              cursor: sessionOk ? 'pointer' : 'not-allowed',
              marginTop: '12px',
              width: '100%',
              border: 'none',
              fontSize: '14px'
            }}
            onClick={handleSubmit}
            disabled={submitting || !sessionOk}
          >
            {submitting ? 'Đang nộp lên DRES...' : '🚀 Nộp TRAKE lên DRES'}
          </button>

          {result && (
            <div
              className={styles.successMsg}
              style={{
                marginTop: '10px',
                padding: '8px 12px',
                borderRadius: '6px',
                background: result.ok ? '#f6ffed' : '#fff1f0',
                border: result.ok ? '1px solid #b7eb8f' : '1px solid #ffa39e',
                color: result.ok ? '#52c41a' : '#ff4d4f',
                fontWeight: 'bold',
                fontSize: '12.5px'
              }}
            >
              {result.ok ? `✅ Nộp thành công: ${JSON.stringify(result.data)}` : `❌ Lỗi: ${result.msg}`}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
