// AnsboxQA.jsx — Modal Nop dap an QA (Question Answering)
// Format chuan BTC: "<video_id>, <frame_id>, \"<Answer>\""
import { useState } from 'react'
import { Input, message } from 'antd'
import { submitAnswer } from './api.js'
import styles from './Modal.module.css'

export default function AnsboxQA({ inf, infor, suggestedAnswer = '', onClose }) {
  const data = infor || inf || {}
  const [videoId, setVideoId]       = useState(data.video_id || data.item?.video_id || '')
  const [frameId, setFrameId]       = useState(String(data.frame_id || data.item?.frame_id || '0'))
  const [answer, setAnswer]         = useState(suggestedAnswer || data.answer || '')
  const [timestamp, setTimestamp]   = useState(String(data.mstime || data.item?.frame_stamp ? Math.floor((data.item?.frame_stamp || 0) * 1000) : ''))
  const [submitting, setSubmitting] = useState(false)
  const [result, setResult]         = useState(null)

  const handleSubmit = async () => {
    if (!answer.trim()) {
      message.warning('Vui long nhap cau tra loi!')
      return
    }
    setSubmitting(true)
    try {
      const text = `${videoId}, ${frameId}, "${answer.trim()}"`
      const body = { answerSets: [{ answers: [{ text }] }] }
      console.log('[QA] Submitting BTC format:', body)
      const resp = await submitAnswer(body)
      setResult({ ok: true, data: resp.data })
      message.success('Nop QA thanh cong!')
    } catch (err) {
      const msg = err?.response?.data?.message ?? err.message
      setResult({ ok: false, msg })
      message.error('Loi: ' + msg)
    } finally {
      setSubmitting(false)
    }
  }

  const previewCode = `${videoId}, ${frameId}, "${answer || '<answer>'}"`

  return (
    <div className={styles.overlay} onClick={e => { if (e.target === e.currentTarget) onClose() }}>
      <div className={styles.modal} style={{ width: 500 }}>
        <div className={styles.modalHeader}>
          <span className={styles.modalTitle} style={{ fontWeight: 'bold' }}>Nop dap an — Video QA</span>
          <button className={styles.closeBtn} onClick={onClose}>✕</button>
        </div>
        <div className={styles.modalBody}>
          <div className={styles.infoBox} style={{ background: '#f0f5ff', border: '1px solid #adc6ff', color: '#0958d9', fontWeight: 'bold' }}>
            Video: {videoId} · Frame: {frameId} {timestamp ? `· ${timestamp}ms` : ''}
          </div>

          <div className={styles.formRow}>
            <div className={styles.formLabel}>Answer (Cau tra loi ngan):</div>
            <Input
              value={answer}
              onChange={e => setAnswer(e.target.value)}
              placeholder="Nhap cau tra loi ngan gon..."
              autoFocus
            />
          </div>

          <div className={styles.formRow}>
            <div className={styles.formLabel}>Video ID:</div>
            <Input value={videoId} onChange={e => setVideoId(e.target.value)} />
          </div>

          <div className={styles.formRow}>
            <div className={styles.formLabel}>Frame ID:</div>
            <Input value={frameId} onChange={e => setFrameId(e.target.value)} />
          </div>

          <div className={styles.infoBox} style={{ marginTop: 10, fontSize: 12, background: '#fafafa', border: '1px dashed #d9d9d9' }}>
            Format BTC: <code style={{ color: '#1677ff', fontWeight: 'bold' }}>{previewCode}</code>
          </div>

          <button
            className={styles.submitBtn}
            style={{ background: '#1677ff', color: '#fff', fontWeight: 'bold', height: '38px', borderRadius: '6px', cursor: 'pointer', marginTop: '12px' }}
            onClick={handleSubmit}
            disabled={submitting}
          >
            {submitting ? 'Dang nop...' : 'Nop QA'}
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
              {result.ok ? `Nop thanh cong: ${JSON.stringify(result.data)}` : `Loi: ${result.msg}`}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
