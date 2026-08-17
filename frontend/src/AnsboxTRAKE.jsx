// AnsboxTRAKE.jsx — Nộp đáp án TRAKE (Temporal)
// format text: "TR-<VIDEO_ID>-<FRAME_ID1>,<FRAME_ID2>,..."
import { useState } from 'react'
import { Input, message } from 'antd'
import { submitAnswer } from './api.js'
import styles from './Modal.module.css'

// Chuyển "mm:ss" → frame number
function timestampToFrame(ts, fps) {
  const m = ts.match(/^(\d{1,2}):(\d{1,2})$/)
  if (m) return Math.round((parseInt(m[1])*60 + parseInt(m[2])) * (fps || 25))
  const n = parseInt(ts)
  return isNaN(n) ? null : n
}

export default function AnsboxTRAKE({ inf, onClose }) {
  const [videoId, setVideoId]   = useState(inf.video_id)
  const [frameIds, setFrameIds] = useState([String(inf.frame_id ?? '')])
  const [submitting, setSubmitting] = useState(false)
  const [result, setResult]     = useState(null)

  const updateFrame = (i, val) => {
    const next = [...frameIds]; next[i] = val; setFrameIds(next)
  }
  // Blur: auto-convert mm:ss → frame number
  const convertFrame = (i) => {
    const val = frameIds[i]
    if (/^\d{1,2}:\d{1,2}$/.test(val)) {
      const n = timestampToFrame(val, inf.fps)
      if (n !== null) {
        const next = [...frameIds]; next[i] = String(n); setFrameIds(next)
      }
    }
  }

  const addFrame   = () => setFrameIds(prev => [...prev, ''])
  const removeFrame = i => { if (frameIds.length > 1) setFrameIds(prev => prev.filter((_,idx) => idx !== i)) }

  const frameIdStr = frameIds.filter(f => f.trim()).join(',')
  const preview    = `TR-${videoId}-${frameIdStr || '<frame_ids>'}`

  const handleSubmit = async () => {
    setSubmitting(true)
    try {
      const body = { answerSets: [{ answers: [{ text: preview }] }] }
      console.log('[TRAKE] Submitting:', body)
      const resp = await submitAnswer(body)
      setResult({ ok: true, data: resp.data })
      message.success('Nộp TRAKE thành công!')
    } catch (err) {
      const msg = err?.response?.data?.message ?? err.message
      setResult({ ok: false, msg })
      message.error('Lỗi: ' + msg)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className={styles.overlay} onClick={e => { if(e.target===e.currentTarget) onClose() }}>
      <div className={styles.modal} style={{ width: 520 }}>
        <div className={styles.modalHeader}>
          <span className={styles.modalTitle}>📤 Nộp đáp án — TRAKE</span>
          <button className={styles.closeBtn} onClick={onClose}>✕</button>
        </div>
        <div className={styles.modalBody}>
          <div className={styles.infoBox}>
            {inf.video_id} · frame {inf.frame_id} · {inf.minute}m{Math.floor(inf.sec)}s · {inf.fps} fps
          </div>

          <div className={styles.formRow}>
            <div className={styles.formLabel}>Video ID</div>
            <Input value={videoId} onChange={e => setVideoId(e.target.value)} />
          </div>

          <div className={styles.formRow}>
            <div className={styles.formLabel}>
              Frame IDs
              <span style={{ color:'var(--text-muted)', fontWeight:400, marginLeft:8 }}>
                (số frame hoặc mm:ss — Enter để convert)
              </span>
            </div>
            <div className={styles.frameIdsWrap}>
              {frameIds.map((fid, i) => (
                <div key={i} className={styles.frameIdRow}>
                  <Input
                    value={fid}
                    placeholder={`Frame ${i+1} (số hoặc mm:ss)`}
                    onChange={e => updateFrame(i, e.target.value)}
                    onBlur={() => convertFrame(i)}
                    onKeyDown={e => { if(e.key==='Enter') convertFrame(i) }}
                    style={{ flex:1 }}
                  />
                  <button className={styles.removeBtn}
                    onClick={() => removeFrame(i)} disabled={frameIds.length===1}>
                    ×
                  </button>
                </div>
              ))}
              <button className={styles.addBtn} onClick={addFrame}>
                + Thêm Frame
              </button>
            </div>
          </div>

          <div className={styles.infoBox} style={{ marginTop:8, fontSize:11 }}>
            Preview: <code style={{ color:'var(--cyan)' }}>{preview}</code>
          </div>

          <button className={styles.submitBtn} onClick={handleSubmit} disabled={submitting}>
            {submitting ? 'Đang nộp...' : '🚀 Nộp TRAKE'}
          </button>

          {result && (
            <div className={styles.successMsg}
              style={!result.ok ? { borderColor:'var(--danger)', color:'var(--danger)', background:'hsl(0,40%,15%)' } : {}}>
              {result.ok ? `✅ ${JSON.stringify(result.data)}` : `❌ ${result.msg}`}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
