// AnsboxTRAKE.jsx — Nop dap an TRAKE (Temporal Alignment)
// Dinh dang chuan BTC: "<VIDEO_ID>, <FRAME_ID1>, <FRAME_ID2>, ..."
import { useState } from 'react'
import { Input, message } from 'antd'
import { submitAnswer } from './api.js'
import styles from './Modal.module.css'

function timestampToFrame(ts, fps) {
  const m = ts.match(/^(\d{1,2}):(\d{1,2})$/)
  if (m) return Math.round((parseInt(m[1]) * 60 + parseInt(m[2])) * (fps || 25))
  const n = parseInt(ts)
  return isNaN(n) ? null : n
}

export default function AnsboxTRAKE({ inf, onClose }) {
  const [videoId, setVideoId] = useState(inf.video_id || '')
  const initialFrames = inf.frames
    ? inf.frames.map(String)
    : inf.submission_code
    ? inf.submission_code.split(',').slice(1).map(s => s.trim())
    : [String(inf.frame_id ?? '')]

  const [frameIds, setFrameIds] = useState(initialFrames)
  const [submitting, setSubmitting] = useState(false)
  const [result, setResult] = useState(null)

  const updateFrame = (i, val) => {
    const next = [...frameIds]
    next[i] = val
    setFrameIds(next)
  }

  const convertFrame = (i) => {
    const val = frameIds[i]
    if (/^\d{1,2}:\d{1,2}$/.test(val)) {
      const n = timestampToFrame(val, inf.fps)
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

  const frameIdStr = frameIds.filter(f => f.trim()).join(', ')
  const preview = `${videoId}, ${frameIdStr || '<frame_ids>'}`

  const handleSubmit = async () => {
    setSubmitting(true)
    try {
      const body = { answerSets: [{ answers: [{ text: preview }] }] }
      console.log('[TRAKE] Submitting:', body)
      const resp = await submitAnswer(body)
      setResult({ ok: true, data: resp.data })
      message.success('Nop TRAKE thanh cong!')
    } catch (err) {
      const msg = err?.response?.data?.message ?? err.message
      setResult({ ok: false, msg })
      message.error('Loi: ' + msg)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className={styles.overlay} onClick={e => { if (e.target === e.currentTarget) onClose() }}>
      <div className={styles.modal} style={{ width: 520 }}>
        <div className={styles.modalHeader}>
          <span className={styles.modalTitle}>Nop dap an — TRAKE (Quy che BTC AIC 2026)</span>
          <button className={styles.closeBtn} onClick={onClose}>✕</button>
        </div>
        <div className={styles.modalBody}>
          <div className={styles.infoBox}>
            Video: <strong>{videoId}</strong> · Tong cong {frameIds.length} khoanh khac
          </div>

          <div className={styles.formRow}>
            <div className={styles.formLabel}>Video ID</div>
            <Input value={videoId} onChange={e => setVideoId(e.target.value)} />
          </div>

          <div className={styles.formRow}>
            <div className={styles.formLabel}>
              Danh sach Frame IDs tuan tu
              <span style={{ color: 'var(--text-muted)', fontWeight: 400, marginLeft: 8 }}>
                (Nhap so frame hoac mm:ss — Enter de convert)
              </span>
            </div>
            <div className={styles.frameIdsWrap}>
              {frameIds.map((fid, i) => (
                <div key={i} className={styles.frameIdRow}>
                  <Input
                    value={fid}
                    placeholder={`Event ${i + 1} Frame (so hoac mm:ss)`}
                    onChange={e => updateFrame(i, e.target.value)}
                    onBlur={() => convertFrame(i)}
                    onKeyDown={e => { if (e.key === 'Enter') convertFrame(i) }}
                    style={{ flex: 1 }}
                  />
                  <button
                    className={styles.removeBtn}
                    onClick={() => removeFrame(i)}
                    disabled={frameIds.length === 1}
                  >
                    ×
                  </button>
                </div>
              ))}
              <button className={styles.addBtn} onClick={addFrame}>
                + Them Khoanh khac Event
              </button>
            </div>
          </div>

          <div className={styles.infoBox} style={{ marginTop: 8, fontSize: 13, background: '#fff7e6', border: '1px solid #ffd591' }}>
            Ma nop chuan BTC: <code style={{ color: '#d46b08', fontWeight: 'bold' }}>{preview}</code>
          </div>

          <button className={styles.submitBtn} onClick={handleSubmit} disabled={submitting}>
            {submitting ? 'Dang nop...' : 'NOP TRAKE LEN SERVER BTC'}
          </button>

          {result && (
            <div
              className={styles.successMsg}
              style={!result.ok ? { borderColor: 'var(--danger)', color: 'var(--danger)', background: 'hsl(0,40%,15%)' } : {}}
            >
              {result.ok ? `Thanh cong: ${JSON.stringify(result.data)}` : `That bai: ${result.msg}`}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
