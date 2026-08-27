// YoutubePlayer.jsx — Modal phát video YouTube & MP4 với đầy đủ thông số Video ID, Frame ID, FPS, Timestamp, OCR/ASR
import React from 'react'
import { Tag, message } from 'antd'
import styles from './Modal.module.css'

function parseYouTubeId(url) {
  if (!url) return null
  try {
    const str = String(url)
    const regExp = /^.*(youtu.be\/|v\/|u\/\w\/|embed\/|watch\?v=|&v=)([^#&?]*).*/
    const match = str.match(regExp)
    if (match && match[2].length === 11) {
      return match[2]
    }
  } catch {}
  return null
}

function getStartTime(url, startProp = 0) {
  let startTime = Math.floor(startProp || 0)
  if (startTime > 0) return startTime

  if (!url) return 0
  try {
    const urlObj = new URL(url)
    const t = urlObj.searchParams.get('t')
    if (t) return parseInt(t.replace('s', ''), 10) || 0
    const start = urlObj.searchParams.get('start')
    if (start) return parseInt(start, 10) || 0
  } catch {}
  return 0
}

function formatTime(sec) {
  if (sec == null || isNaN(sec)) return '--:--'
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  const ms = Math.floor((sec % 1) * 100)
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}.${String(ms).padStart(2, '0')}`
}

export default function YoutubePlayer({
  url,
  start = 0,
  video_id = '',
  frame_id = '',
  fps = 25,
  frame_stamp = null,
  ocr_text = '',
  asr_text = '',
  answer = '',
  onCopy = null,
  onClose,
}) {
  const ytVideoId = parseYouTubeId(url)
  const startTime = getStartTime(url, start || frame_stamp)

  const isDirectVideo = url && (url.endsWith('.mp4') || url.endsWith('.webm') || url.includes('/video/'))
  const embedUrl = ytVideoId
    ? `https://www.youtube.com/embed/${ytVideoId}?start=${startTime}&autoplay=1&controls=1&rel=0&enablejsapi=1`
    : null

  const rawWatchUrl = ytVideoId
    ? `https://www.youtube.com/watch?v=${ytVideoId}${startTime ? `&t=${startTime}s` : ''}`
    : url

  const handleQuickCopy = () => {
    let copyCode = ''
    if (answer && answer.trim()) {
      copyCode = `${video_id || ytVideoId || 'VIDEO'}, ${frame_id || 0}, "${answer.trim()}"`
    } else {
      copyCode = `${video_id || ytVideoId || 'VIDEO'}, ${frame_id || 0}`
    }
    navigator.clipboard.writeText(copyCode)
    if (onCopy) {
      onCopy(copyCode)
    } else {
      message.success(`✅ Đã copy mã nộp: ${copyCode}`)
    }
  }

  return (
    <div className={styles.overlay} onClick={e => { if (e.target === e.currentTarget) onClose() }}>
      <div className={styles.modal} style={{ width: 920, maxHeight: '92vh', display: 'flex', flexDirection: 'column', borderRadius: '12px', overflow: 'hidden' }}>
        {/* Header Thông số kỹ thuật chi tiết */}
        <div style={{ background: '#ffffff', borderBottom: '1px solid #e8e8e8', padding: '12px 18px' }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '8px', marginBottom: '8px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
              <span style={{ fontWeight: 'bold', fontSize: '15px', color: '#1677ff' }}>
                Trình Phát Video
              </span>
              {video_id && <Tag color="blue" style={{ fontWeight: 'bold' }}>Video: {video_id}</Tag>}
              {frame_id !== '' && <Tag color="geekblue" style={{ fontWeight: 'bold' }}>Frame #{frame_id}</Tag>}
              {fps && <Tag color="cyan">{fps} FPS</Tag>}
              <Tag color="purple">Thời gian: {formatTime(startTime)} ({startTime}s)</Tag>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <button
                style={{
                  background: '#52c41a',
                  color: '#ffffff',
                  border: 'none',
                  borderRadius: '4px',
                  padding: '5px 12px',
                  fontSize: '12px',
                  fontWeight: 'bold',
                  cursor: 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '4px'
                }}
                onClick={handleQuickCopy}
                title="Copy mã nộp bài vào Clipboard"
              >
                Copy Mã Nộp ({video_id || 'VID'}, {frame_id || 0})
              </button>

              {rawWatchUrl && (
                <a
                  href={rawWatchUrl}
                  target="_blank"
                  rel="noreferrer"
                  style={{
                    fontSize: '12px',
                    fontWeight: '600',
                    color: '#1677ff',
                    background: '#f0f5ff',
                    border: '1px solid #91caff',
                    padding: '4px 10px',
                    borderRadius: '4px',
                    textDecoration: 'none',
                  }}
                >
                  Mở trên YouTube
                </a>
              )}
              <button
                className={styles.closeBtn}
                onClick={onClose}
                style={{
                  background: '#f5f5f5',
                  border: '1px solid #d9d9d9',
                  borderRadius: '4px',
                  padding: '4px 10px',
                  cursor: 'pointer',
                  fontWeight: 'bold',
                  fontSize: '13px'
                }}
              >
                ✕
              </button>
            </div>
          </div>

          {/* Dòng hiển thị nhanh OCR & ASR nếu có */}
          {(ocr_text || asr_text) && (
            <div style={{ background: '#fafafa', borderRadius: '6px', padding: '6px 10px', fontSize: '12px', display: 'flex', flexDirection: 'column', gap: '4px', border: '1px solid #f0f0f0' }}>
              {ocr_text && (
                <div style={{ color: '#0958d9', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={ocr_text}>
                  <strong>Chữ OCR:</strong> {ocr_text}
                </div>
              )}
              {asr_text && (
                <div style={{ color: '#389e0d', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={asr_text}>
                  <strong>Lời thoại ASR:</strong> {asr_text}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Video Player Body */}
        <div style={{ flex: 1, minHeight: '440px', background: '#000000', position: 'relative', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          {embedUrl ? (
            <iframe
              width="100%"
              height="100%"
              src={embedUrl}
              title="YouTube video player"
              frameBorder="0"
              allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
              allowFullScreen
              style={{ border: 'none', width: '100%', height: '440px' }}
            />
          ) : isDirectVideo ? (
            <video
              src={url}
              controls
              autoPlay
              style={{ width: '100%', height: '440px', objectFit: 'contain' }}
            />
          ) : (
            <div style={{ textAlign: 'center', padding: '30px', color: '#ffffff' }}>
              <div style={{ fontSize: '15px', fontWeight: 'bold', marginBottom: '8px' }}>
                Không thể nhúng trực tiếp video này
              </div>
              <div style={{ fontSize: '13px', color: '#bfbfbf', marginBottom: '16px' }}>
                (Video có thể bị giới hạn nhúng bởi YouTube hoặc đường dẫn là file cục bộ)
              </div>
              {rawWatchUrl && (
                <a
                  href={rawWatchUrl}
                  target="_blank"
                  rel="noreferrer"
                  style={{
                    display: 'inline-block',
                    background: '#1677ff',
                    color: '#ffffff',
                    padding: '8px 18px',
                    borderRadius: '6px',
                    textDecoration: 'none',
                    fontWeight: 'bold',
                    fontSize: '13px'
                  }}
                >
                  Xem trực tiếp trên YouTube
                </a>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
