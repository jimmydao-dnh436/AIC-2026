// TrafficDetectionModal.jsx — Modal xem chi tiet 1 frame traffic: anh frame + bounding box cac
// object detect duoc (neu toa do la dang chuan hoa 0-1) + thanh ti le semantic segmentation.
// Tai su dung Modal.module.css giong het Infor.jsx (overlay/modal/modalHeader/closeBtn/modalBody).
//
// LUU Y (xem /root/.claude/plans/dreamy-cuddling-newt.md, muc "Open item"): dinh dang toa do
// bbox trong detections_json (chuan hoa 0-1 hay pixel xyxy?) CHUA duoc xac nhan tren du lieu that
// vi chua co quyen truy cap Qdrant/Mongo that trong phien lam viec nay. Component nay CHU DONG
// kiem tra: neu moi toa do <= ~1.05 thi coi la da chuan hoa (0-1) va ve overlay theo %; neu khong,
// KHONG doan bua toa do pixel (vi khong co width/height frame de quy doi dung) - thay vao do hien
// danh sach object dang text (class + confidence) de nguoi dung van thay duoc thong tin.
import React, { useState, useEffect } from 'react'
import { Tag, Spin, Empty } from 'antd'
import styles from './Modal.module.css'
import { getTrafficDetail } from './api'

function makeImageUrl(frame) {
  if (!frame) return null
  if (frame.path && String(frame.path).startsWith('http')) return frame.path
  if (frame.video_url) {
    const m = String(frame.video_url).match(/(?:v=|\/embed\/|\.be\/)([\w-]{11})/)
    if (m) return `https://img.youtube.com/vi/${m[1]}/maxresdefault.jpg`
  }
  if (frame.path) return `http://localhost:8080/${String(frame.path).replace(/^\/+/, '')}`
  return null
}

function extractBBox(det) {
  const b = det.bbox || det.box || det.bounding_box
  if (Array.isArray(b) && b.length === 4) {
    const [a, c, d, e] = b.map(Number)
    // Doan giua 2 dang pho bien: [x1,y1,x2,y2] (xyxy) hoac [x,y,w,h] - neu d/e < a/c thi khong
    // hop le nhu xyxy, coi la xywh.
    if (d >= a && e >= c) return { x1: a, y1: c, x2: d, y2: e }
    return { x1: a, y1: c, x2: a + d, y2: c + e }
  }
  if (b && typeof b === 'object') {
    if ('x1' in b && 'y1' in b && 'x2' in b && 'y2' in b) {
      return { x1: Number(b.x1), y1: Number(b.y1), x2: Number(b.x2), y2: Number(b.y2) }
    }
    if ('x' in b && 'y' in b && ('w' in b || 'width' in b)) {
      const x = Number(b.x), y = Number(b.y)
      const w = Number(b.w ?? b.width), h = Number(b.h ?? b.height)
      return { x1: x, y1: y, x2: x + w, y2: y + h }
    }
  }
  return null
}

function isNormalized(boxes) {
  if (boxes.length === 0) return false
  return boxes.every(b => [b.x1, b.y1, b.x2, b.y2].every(v => Number.isFinite(v) && v >= -0.05 && v <= 1.05))
}

export default function TrafficDetectionModal({ frame, onClose }) {
  const [detail, setDetail] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!frame?.video_id || frame?.frame_id == null) return
    setLoading(true)
    getTrafficDetail(frame.video_id, frame.frame_id)
      .then(resp => setDetail(resp.data?.data ?? null))
      .catch(() => setDetail(null))
      .finally(() => setLoading(false))
  }, [frame?.video_id, frame?.frame_id])

  if (!frame) return null
  const imgUrl = makeImageUrl(frame)
  const detections = detail?.detections || []
  const boxes = detections.map(extractBBox).filter(Boolean)
  const canOverlay = isNormalized(boxes)

  const segEntries = detail
    ? Object.entries(detail).filter(([k, v]) => k.startsWith('seg_') && typeof v === 'number')
    : []
  segEntries.sort((a, b) => b[1] - a[1])

  return (
    <div className={styles.overlay} onClick={e => { if (e.target === e.currentTarget) onClose() }}>
      <div className={styles.modal} style={{ width: 860, maxHeight: '92vh', overflowY: 'auto' }}>
        <div className={styles.modalHeader}>
          <span className={styles.modalTitle}>
            🚦 Chi tiet Traffic — {frame.video_id} #{frame.frame_id}
          </span>
          <button className={styles.closeBtn} onClick={onClose}>✕</button>
        </div>

        <div className={styles.modalBody}>
          <div style={{ position: 'relative', background: '#000', minHeight: 320, display: 'flex', alignItems: 'center', justifyContent: 'center', borderRadius: 8, overflow: 'hidden' }}>
            {imgUrl ? (
              <img src={imgUrl} alt={frame.video_id} style={{ width: '100%', display: 'block' }} />
            ) : (
              <span style={{ color: '#aaa' }}>Khong co anh xem truoc cho frame nay</span>
            )}
            {canOverlay && boxes.map((b, i) => (
              <div
                key={i}
                style={{
                  position: 'absolute',
                  left: `${b.x1 * 100}%`, top: `${b.y1 * 100}%`,
                  width: `${(b.x2 - b.x1) * 100}%`, height: `${(b.y2 - b.y1) * 100}%`,
                  border: '2px solid #52c41a', boxShadow: '0 0 4px rgba(0,0,0,0.5)',
                  pointerEvents: 'none',
                }}
              />
            ))}
          </div>

          {loading ? (
            <div style={{ marginTop: 16, textAlign: 'center' }}><Spin /></div>
          ) : !detail ? (
            <div style={{ marginTop: 16 }}>
              <Empty description="Chua co du lieu traffic chi tiet cho frame nay (co the chua nap script ingest_traffic_detections.py)" />
            </div>
          ) : (
            <>
              <div className={styles.infoBox} style={{ marginTop: 16 }}>
                🚗 Tong phuong tien: <b>{detail.vehicle_count ?? '-'}</b> &nbsp;|&nbsp;
                🛣️ Ti le vung duong: <b>{detail.seg_road != null ? detail.seg_road.toFixed(3) : '-'}</b> &nbsp;|&nbsp;
                Mat do giao thong: <b>{detail.traffic_density_proxy != null ? detail.traffic_density_proxy.toFixed(3) : '-'}</b>
              </div>

              {!canOverlay && detections.length > 0 && (
                <div style={{ marginTop: 10, fontSize: 12.5, color: 'var(--text-secondary)' }}>
                  ⚠️ Toa do bounding box cua frame nay khong o dang chuan hoa (0-1) nen khong the ve
                  overlay chinh xac (thieu thong tin kich thuoc frame goc) - danh sach object ben duoi:
                </div>
              )}

              {detections.length > 0 && (
                <div style={{ marginTop: 10, display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                  {detections.map((det, i) => (
                    <Tag key={i} color="blue">
                      {(det.class || det.label || 'object')}
                      {det.confidence != null ? ` (${Number(det.confidence).toFixed(2)})` : ''}
                    </Tag>
                  ))}
                </div>
              )}

              {segEntries.length > 0 && (
                <div style={{ marginTop: 16 }}>
                  <div className={styles.formLabel} style={{ marginBottom: 8 }}>Ti le phan vung (segmentation):</div>
                  {segEntries.slice(0, 8).map(([k, v]) => (
                    <div key={k} style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 4 }}>
                      <span style={{ width: 130, fontSize: 12 }}>{k.replace('seg_', '')}</span>
                      <div style={{ flex: 1, height: 8, background: '#f0f0f0', borderRadius: 4, overflow: 'hidden' }}>
                        <div style={{ width: `${Math.min(100, v * 100)}%`, height: '100%', background: 'linear-gradient(90deg, #1677ff, #52c41a)' }} />
                      </div>
                      <span style={{ fontSize: 12, minWidth: 42, textAlign: 'right' }}>{v.toFixed(3)}</span>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  )
}
