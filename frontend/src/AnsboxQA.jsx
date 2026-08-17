// AnsboxQA.jsx — Nộp đáp án QA (Question Answering)
// format text: "QA-<ANSWER>-<VIDEO_ID>-<TIME(ms)>"
import { useState } from 'react'
import { Input, message } from 'antd'
import { submitAnswer } from './api.js'
import styles from './Modal.module.css'

export default function AnsboxQA({ inf, onClose }) {
  const [videoId, setVideoId]   = useState(inf.video_id)
  const [answer, setAnswer]     = useState('')
  const [timestamp, setTimestamp] = useState(String(inf.mstime ?? ''))
  const [submitting, setSubmitting] = useState(false)
  const [result, setResult]     = useState(null)

  const handleSubmit = async () => {
    setSubmitting(true)
    try {
      const text = `QA-${answer}-${videoId}-${timestamp}`
      const body = { answerSets: [{ answers: [{ text }] }] }
      console.log('[QA] Submitting:', body)
      const resp = await submitAnswer(body)
      setResult({ ok: true, data: resp.data })
      message.success('Nộp QA thành công!')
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
      <div className={styles.modal} style={{ width: 480 }}>
        <div className={styles.modalHeader}>
          <span className={styles.modalTitle}>📤 Nộp đáp án — QA</span>
          <button className={styles.closeBtn} onClick={onClose}>✕</button>
        </div>
        <div className={styles.modalBody}>
          <div className={styles.infoBox}>
            {inf.video_id} · frame {inf.frame_id} · {inf.minute}m{Math.floor(inf.sec)}s
          </div>

          <div className={styles.formRow}>
            <div className={styles.formLabel}>Answer (câu trả lời)</div>
            <Input value={answer} onChange={e => setAnswer(e.target.value)}
              placeholder="Nhập câu trả lời..." />
          </div>

          <div className={styles.formRow}>
            <div className={styles.formLabel}>Video ID</div>
            <Input value={videoId} onChange={e => setVideoId(e.target.value)} />
          </div>

          <div className={styles.formRow}>
            <div className={styles.formLabel}>Timestamp (ms)</div>
            <Input value={timestamp} onChange={e => setTimestamp(e.target.value)} />
          </div>

          <div className={styles.infoBox} style={{ marginTop:8, fontSize:11 }}>
            Preview: <code style={{ color:'var(--cyan)' }}>{`QA-${answer||'<answer>'}-${videoId}-${timestamp}`}</code>
          </div>

          <button className={styles.submitBtn} onClick={handleSubmit} disabled={submitting}>
            {submitting ? 'Đang nộp...' : '🚀 Nộp QA'}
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
