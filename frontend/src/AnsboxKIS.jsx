// AnsboxKIS.jsx — Modal Nộp đáp án KIS (Known Item Search) qua DRES
// Format chuẩn BTC: { answerSets: [{ answers: [{ mediaItemName, start, end }] }] }
import { useState } from 'react'
import { Input, message } from 'antd'
import { dresSubmitAnswer } from './api.js'
import styles from './Modal.module.css'

export default function AnsboxKIS({ inf, infor, onClose, dresSession }) {
  const data = infor || inf || {}
  const defaultVideoName = data.video_id || data.item?.video_id || ''
  const initialMs = data.mstime ?? (data.frame_stamp ? Math.floor(data.frame_stamp * 1000) : (data.item?.frame_stamp ? Math.floor(data.item.frame_stamp * 1000) : ''))

  const [mediaItemName, setMediaItemName] = useState(defaultVideoName)
  const [timestamp, setTimestamp]         = useState(String(initialMs))
  const [submitting, setSubmitting]       = useState(false)
  const [result, setResult]               = useState(null)

  const sessionOk = dresSession?.sessionId && dresSession?.evaluationId

  const handleSubmit = async () => {
    if (!mediaItemName.trim()) {
      message.warning('Vui lòng nhập Video ID!')
      return
    }
    if (!sessionOk) {
      message.error('Chưa đăng nhập DRES! Vui lòng đăng nhập ở bảng DRES Panel trước.')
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
      const resp = await dresSubmitAnswer(
        dresSession.evaluationId,
        dresSession.sessionId,
        body
      )
      setResult({ ok: true, data: resp.data })
      message.success('✅ Nộp KIS lên DRES thành công!')
    } catch (err) {
      const msg = err?.response?.data?.description ?? err?.response?.data?.message ?? err.message
      setResult({ ok: false, msg })
      message.error('Lỗi DRES: ' + msg)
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
          <span className={styles.modalTitle} style={{ fontWeight: 'bold' }}>🚀 Nộp đáp án DRES — KIS</span>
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

          {/* Preview format */}
          <div className={styles.infoBox} style={{ marginTop: 10, fontSize: 12, background: '#fafafa', border: '1px dashed #d9d9d9' }}>
            DRES Format: <code style={{ color: '#1677ff', fontWeight: 'bold' }}>
              {`{ mediaItemName: "${mediaItemName}", start: ${timestamp || 0}, end: ${timestamp || 0} }`}
            </code>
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
            {submitting ? 'Đang nộp lên DRES...' : '🚀 Nộp KIS lên DRES'}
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
