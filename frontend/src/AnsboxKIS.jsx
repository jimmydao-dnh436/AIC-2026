// AnsboxKIS.jsx — Modal Nộp đáp án KIS (Known Item Search)
// Format chuẩn BTC: { answerSets: [{ answers: [{ mediaItemName, start, end }] }] }
import { useState } from 'react'
import { Input, message } from 'antd'
import { submitAnswer } from './api.js'
import styles from './Modal.module.css'

export default function AnsboxKIS({ inf, infor, onClose }) {
  const data = infor || inf || {}
  const defaultVideoName = data.video_id || data.item?.video_id || ''
  const initialMs = data.mstime ?? (data.frame_stamp ? Math.floor(data.frame_stamp * 1000) : (data.item?.frame_stamp ? Math.floor(data.item.frame_stamp * 1000) : ''))

  const [mediaItemName, setMediaItemName] = useState(defaultVideoName)
  const [timestamp, setTimestamp]         = useState(String(initialMs))
  const [submitting, setSubmitting]       = useState(false)
  const [result, setResult]               = useState(null)

  const handleSubmit = async () => {
    if (!mediaItemName.trim()) {
      message.warning('Vui lòng nhập Video ID!')
      return
    }
    setSubmitting(true)
    try {
      const body = {
        answerSets: [{
          answers: [{
            mediaItemName: mediaItemName.trim(),
            start: timestamp.trim() || '0',
            end: timestamp.trim() || '0',
          }]
        }]
      }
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

  const frameId = data.frame_id ?? data.item?.frame_id ?? 0
  const fps = data.fps ?? data.item?.fps ?? 25

  return (
    <div className={styles.overlay} onClick={e => { if (e.target === e.currentTarget) onClose() }}>
      <div className={styles.modal} style={{ width: 480 }}>
        <div className={styles.modalHeader}>
          <span className={styles.modalTitle} style={{ fontWeight: 'bold' }}>Nộp đáp án — KIS</span>
          <button className={styles.closeBtn} onClick={onClose}>✕</button>
        </div>
        <div className={styles.modalBody}>
          <div className={styles.infoBox} style={{ background: '#f0f5ff', border: '1px solid #adc6ff', color: '#0958d9', fontWeight: 'bold' }}>
            Video: {mediaItemName} · Frame: #{frameId} · {fps} FPS {timestamp ? `· ${timestamp}ms` : ''}
          </div>

          <div className={styles.formRow}>
            <div className={styles.formLabel}>Video ID (mediaItemName):</div>
            <Input value={mediaItemName} onChange={e => setMediaItemName(e.target.value)} />
          </div>

          <div className={styles.formRow}>
            <div className={styles.formLabel}>Timestamp (ms):</div>
            <Input
              value={timestamp}
              onChange={e => setTimestamp(e.target.value)}
              placeholder="ví dụ: 60000"
            />
          </div>

          <button
            className={styles.submitBtn}
            style={{ background: '#1677ff', color: '#fff', fontWeight: 'bold', height: '38px', borderRadius: '6px', cursor: 'pointer', marginTop: '12px' }}
            onClick={handleSubmit}
            disabled={submitting}
          >
            {submitting ? 'Đang nộp...' : 'Nộp KIS'}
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
              {result.ok ? `Nộp thành công: ${JSON.stringify(result.data)}` : `Lỗi: ${result.msg}`}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
