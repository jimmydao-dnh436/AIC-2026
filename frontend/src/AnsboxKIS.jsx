// AnsboxKIS.jsx — Nộp đáp án KIS (Known Item Search)
// format: { answerSets: [{ answers: [{ mediaItemName, start, end }] }] }
import { useState } from 'react'
import { Input, message } from 'antd'
import { submitAnswer } from './api.js'
import styles from './Modal.module.css'

export default function AnsboxKIS({ inf, onClose }) {
  // inf: { video_id, frame_id, mstime, minute, sec, fps }
  const defaultVideoName = inf.video_id  // vd: L01_V001
  const [mediaItemName, setMediaItemName] = useState(defaultVideoName)
  const [timestamp, setTimestamp] = useState(String(inf.mstime ?? ''))
  const [submitting, setSubmitting] = useState(false)
  const [result, setResult] = useState(null)

  const handleSubmit = async () => {
    setSubmitting(true)
    try {
      const body = {
        answerSets: [{
          answers: [{
            mediaItemName,
            start: timestamp,
            end: timestamp,
          }]
        }]
      }
      console.log('[KIS] Submitting:', body)
      const resp = await submitAnswer(body)
      setResult({ ok: true, data: resp.data })
      message.success('Nộp KIS thành công!')
    } catch (err) {
      const msg = err?.response?.data?.message ?? err.message
      setResult({ ok: false, msg })
      message.error('Lỗi: ' + msg)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className={styles.overlay} onClick={e => { if (e.target === e.currentTarget) onClose() }}>
      <div className={styles.modal} style={{ width: 480 }}>
        <div className={styles.modalHeader}>
          <span className={styles.modalTitle}>Nộp đáp án — KIS</span>
          <button className={styles.closeBtn} onClick={onClose}>✕</button>
        </div>
        <div className={styles.modalBody}>
          <div className={styles.infoBox}>
            {inf.video_id} · frame {inf.frame_id} · {inf.minute}m{Math.floor(inf.sec)}s · {inf.fps} fps
          </div>

          <div className={styles.formRow}>
            <div className={styles.formLabel}>Video ID (mediaItemName)</div>
            <Input value={mediaItemName} onChange={e => setMediaItemName(e.target.value)} />
          </div>

          <div className={styles.formRow}>
            <div className={styles.formLabel}>Timestamp (ms)</div>
            <Input value={timestamp} onChange={e => setTimestamp(e.target.value)}
              placeholder="vd: 60000" />
          </div>

          <button className={styles.submitBtn} onClick={handleSubmit} disabled={submitting}>
            {submitting ? 'Đang nộp...' : 'Nộp KIS'}
          </button>

          {result && (
            <div className={`${styles.successMsg} ${!result.ok ? styles.errorMsg : ''}`}
              style={!result.ok ? { borderColor: 'var(--danger)', color: 'var(--danger)', background: 'hsl(0,40%,15%)' } : {}}>
              {result.ok ? `${JSON.stringify(result.data)}` : ` ${result.msg}`}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
