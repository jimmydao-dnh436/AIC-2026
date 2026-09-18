// YoutubePlayer.jsx — Modal phát video YouTube & MP4 với đầy đủ thông số Video ID, Frame ID, FPS, Timestamp, OCR/ASR
// Tích hợp thanh gán trực tiếp sự kiện TRAKE (E1, E2, E3...) theo giây phát hiện tại và tự động tính Frame nộp BTC
import React, { useState, useEffect, useRef } from 'react'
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
  trakeEvents = [],
  onAssignTrakeEvent = null,
  onCopy = null,
  onClose,
}) {
  const ytVideoId = parseYouTubeId(url)
  const initialStartTime = getStartTime(url, start || frame_stamp)
  const [currentTime, setCurrentTime] = useState(initialStartTime)
  const [localEvents, setLocalEvents] = useState(trakeEvents || [])

  const iframeRef = useRef(null)
  const videoRef = useRef(null)

  useEffect(() => {
    setLocalEvents(trakeEvents || [])
  }, [trakeEvents])

  // Lắng nghe postMessage từ YouTube iframe API để cập nhật currentTime thời gian thực
  useEffect(() => {
    const handleMsg = (event) => {
      try {
        const data = typeof event.data === 'string' ? JSON.parse(event.data) : event.data
        if (data?.event === 'infoDelivery' && data?.info?.currentTime != null) {
          setCurrentTime(data.info.currentTime)
        }
      } catch {}
    }
    window.addEventListener('message', handleMsg)

    // Gửi tín hiệu listening tới YouTube iframe định kỳ để kích hoạt infoDelivery
    const interval = setInterval(() => {
      if (iframeRef.current && iframeRef.current.contentWindow) {
        try {
          iframeRef.current.contentWindow.postMessage(JSON.stringify({ event: 'listening' }), '*')
        } catch {}
      }
    }, 500)

    return () => {
      window.removeEventListener('message', handleMsg)
      clearInterval(interval)
    }
  }, [])

  const isDirectVideo = url && (url.endsWith('.mp4') || url.endsWith('.webm') || url.includes('/video/'))
  const embedUrl = ytVideoId
    ? `https://www.youtube.com/embed/${ytVideoId}?start=${initialStartTime}&autoplay=1&controls=1&rel=0&enablejsapi=1`
    : null

  const rawWatchUrl = ytVideoId
    ? `https://www.youtube.com/watch?v=${ytVideoId}${currentTime ? `&t=${Math.floor(currentTime)}s` : ''}`
    : url

  const currentFrame = Math.round(currentTime * (fps || 25))

  const seekTo = (sec) => {
    const clamped = Math.max(0, sec)
    setCurrentTime(clamped)
    if (iframeRef.current && iframeRef.current.contentWindow) {
      try {
        iframeRef.current.contentWindow.postMessage(
          JSON.stringify({ event: 'command', func: 'seekTo', args: [clamped, true] }),
          '*'
        )
      } catch {}
    }
    if (videoRef.current) {
      videoRef.current.currentTime = clamped
    }
  }

  const handleQuickCopy = () => {
    let copyCode = ''
    if (answer && answer.trim()) {
      copyCode = `${video_id || ytVideoId || 'VIDEO'}, ${currentFrame || frame_id || 0}, "${answer.trim()}"`
    } else {
      copyCode = `${video_id || ytVideoId || 'VIDEO'}, ${currentFrame || frame_id || 0}`
    }
    navigator.clipboard.writeText(copyCode)
    if (onCopy) {
      onCopy(copyCode)
    } else {
      message.success(`✅ Đã copy mã nộp: ${copyCode}`)
    }
  }

  // Gán mốc sự kiện TRAKE tại giây hiện tại (chỉ cập nhật mốc, không tự động dán vào Notepad)
  const handleAssignEvent = (eventIndex) => {
    const targetIdx = eventIndex - 1
    const newFrameId = Math.round(currentTime * (fps || 25))
    const updated = localEvents.map((ev, i) => {
      if (i !== targetIdx) return ev
      return {
        ...ev,
        frame_id: newFrameId,
        frame_stamp: Math.round(currentTime * 100) / 100,
        timestamp_ms: Math.round(currentTime * 1000)
      }
    })
    setLocalEvents(updated)

    const subCode = `${video_id || ytVideoId}, ${updated.map(e => e.frame_id).join(', ')}`

    if (onAssignTrakeEvent) {
      onAssignTrakeEvent(eventIndex, newFrameId, currentTime, subCode)
    }
    // Chỉ thông báo cập nhật thành công, KHÔNG gọi onCopy để tránh spam dòng vào Notepad
    message.success(`📍 Đã gán E${eventIndex} = Frame #${newFrameId} (${currentTime.toFixed(2)}s)`)
  }

  // Chuỗi mã nộp TRAKE hiện thời
  const currentTrakeCode = localEvents.length > 0
    ? `${video_id || ytVideoId}, ${localEvents.map(e => e.frame_id).join(', ')}`
    : ''

  return (
    <div className={styles.overlay} onClick={e => { if (e.target === e.currentTarget) onClose() }}>
      <div className={styles.modal} style={{ width: 960, maxHeight: '96vh', display: 'flex', flexDirection: 'column', borderRadius: '12px', overflowY: 'auto' }}>
        {/* Header Thông số kỹ thuật chi tiết */}
        <div style={{ background: '#ffffff', borderBottom: '1px solid #e8e8e8', padding: '12px 18px', flexShrink: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '8px', marginBottom: '8px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
              <span style={{ fontWeight: 'bold', fontSize: '15px', color: '#1677ff' }}>
                Trình Phát Video
              </span>
              {video_id && <Tag color="blue" style={{ fontWeight: 'bold' }}>Video: {video_id}</Tag>}
              <Tag color="purple">Thời gian: {formatTime(currentTime)} ({currentTime.toFixed(2)}s)</Tag>
              <Tag color="geekblue" style={{ fontWeight: 'bold' }}>Frame #{currentFrame}</Tag>
              {fps && <Tag color="cyan">{fps} FPS</Tag>}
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
                title="Copy mã nộp (Video, Frame) tại thời điểm này"
              >
                Copy Mã Nộp ({video_id || 'VID'}, #{currentFrame})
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
        <div style={{ background: '#000000', position: 'relative', display: 'flex', alignItems: 'center', justifyContent: 'center', height: '380px', flexShrink: 0 }}>
          {embedUrl ? (
            <iframe
              ref={iframeRef}
              width="100%"
              height="100%"
              src={embedUrl}
              title="YouTube video player"
              frameBorder="0"
              allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
              allowFullScreen
              style={{ border: 'none', width: '100%', height: '380px' }}
            />
          ) : isDirectVideo ? (
            <video
              ref={videoRef}
              src={url}
              controls
              autoPlay
              onTimeUpdate={e => setCurrentTime(e.target.currentTime)}
              style={{ width: '100%', height: '380px', objectFit: 'contain' }}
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

        {/* Thanh Điều Khiển Thời Gian Nhanh & Tinh Chỉnh Frame */}
        <div style={{ background: '#f5f5f5', borderTop: '1px solid #e8e8e8', padding: '8px 18px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '8px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
            <span style={{ fontSize: '12px', fontWeight: 'bold', color: '#595959' }}>Tua nhanh:</span>
            <button
              style={{ background: '#ffffff', border: '1px solid #d9d9d9', borderRadius: '4px', padding: '2px 8px', fontSize: '11.5px', cursor: 'pointer' }}
              onClick={() => seekTo(currentTime - 10)}
            >
              -10s
            </button>
            <button
              style={{ background: '#ffffff', border: '1px solid #d9d9d9', borderRadius: '4px', padding: '2px 8px', fontSize: '11.5px', cursor: 'pointer' }}
              onClick={() => seekTo(currentTime - 1)}
            >
              -1s
            </button>
            <button
              style={{ background: '#ffffff', border: '1px solid #d9d9d9', borderRadius: '4px', padding: '2px 8px', fontSize: '11.5px', cursor: 'pointer' }}
              onClick={() => seekTo(currentTime + 1)}
            >
              +1s
            </button>
            <button
              style={{ background: '#ffffff', border: '1px solid #d9d9d9', borderRadius: '4px', padding: '2px 8px', fontSize: '11.5px', cursor: 'pointer' }}
              onClick={() => seekTo(currentTime + 10)}
            >
              +10s
            </button>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '12.5px' }}>
            <span style={{ color: '#262626' }}>Đi đến giây:</span>
            <input
              type="number"
              step="0.5"
              style={{ width: '80px', padding: '2px 6px', borderRadius: '4px', border: '1px solid #d9d9d9', fontSize: '12px' }}
              value={Number(currentTime.toFixed(2))}
              onChange={e => seekTo(parseFloat(e.target.value) || 0)}
            />
            <span style={{ color: '#0958d9', fontWeight: 'bold' }}>
              = Frame #{currentFrame}
            </span>
          </div>
        </div>

        {/* ── BẢNG GÁN SỰ KIỆN TRAKE TRỰC TIẾP (E1, E2, E3, ...) ── */}
        {localEvents && localEvents.length > 0 && (
          <div style={{
            background: '#f6ffed',
            borderTop: '1.5px solid #b7eb8f',
            padding: '12px 18px',
            display: 'flex',
            flexDirection: 'column',
            gap: '10px'
          }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '8px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <span style={{ fontWeight: 'bold', color: '#389e0d', fontSize: '13.5px' }}>
                  ⚡ GÁN MỐC SỰ KIỆN TẠI GIÂY HIỆN TẠI ({currentTime.toFixed(2)}s → Frame #{currentFrame}):
                </span>
                <span style={{ fontSize: '12px', color: '#595959' }}>
                  (Bấm nút dưới để gán khoảnh khắc này cho từng sự kiện tương ứng)
                </span>
              </div>

              {currentTrakeCode && (
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <code style={{ fontSize: '13px', background: '#e6f4ff', color: '#0958d9', padding: '3px 8px', borderRadius: '4px', fontWeight: 'bold' }}>
                    {currentTrakeCode}
                  </code>
                  <button
                    type="button"
                    style={{
                      background: '#52c41a',
                      color: '#fff',
                      border: 'none',
                      borderRadius: '4px',
                      padding: '5px 12px',
                      fontSize: '12px',
                      fontWeight: 'bold',
                      cursor: 'pointer'
                    }}
                    onClick={(e) => {
                      e.stopPropagation()
                      navigator.clipboard.writeText(currentTrakeCode)
                      if (onCopy) onCopy(currentTrakeCode)
                      message.success(`✅ Đã copy & dán vào Notepad: ${currentTrakeCode}`)
                    }}
                  >
                    📋 Copy & Dán Vào Notepad
                  </button>
                </div>
              )}
            </div>

            {/* Các nút bấm gán nhanh cho từng Event E1..EN */}
            <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
              {localEvents.map((ev, idx) => {
                const isClosest = Math.abs((ev.frame_stamp || 0) - currentTime) < 2.0
                return (
                  <button
                    key={idx}
                    type="button"
                    style={{
                      flex: '1 1 200px',
                      background: isClosest ? '#1677ff' : '#ffffff',
                      color: isClosest ? '#ffffff' : '#1677ff',
                      border: isClosest ? '2px solid #0958d9' : '1.5px solid #91caff',
                      borderRadius: '6px',
                      padding: '6px 10px',
                      cursor: 'pointer',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      boxShadow: '0 1px 3px rgba(0,0,0,0.05)',
                      transition: 'all 0.15s ease'
                    }}
                    onClick={(e) => {
                      e.stopPropagation()
                      handleAssignEvent(ev.event_index || (idx + 1))
                    }}
                    title={`Bấm để chọn giây hiện tại (${currentTime.toFixed(2)}s, Frame #${currentFrame}) làm mốc cho Sự kiện ${ev.event_index || (idx + 1)}: "${ev.event_description}"`}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                      <span style={{ fontWeight: 'bold', fontSize: '13px' }}>
                        📍 Gán E{ev.event_index || (idx + 1)}
                      </span>
                    </div>
                    <div style={{ textAlign: 'right' }}>
                      <span style={{ fontSize: '11.5px', fontWeight: 'bold' }}>
                        #{ev.frame_id}
                      </span>
                      <span style={{ fontSize: '10.5px', opacity: 0.85, marginLeft: '4px' }}>
                        ({ev.frame_stamp}s)
                      </span>
                    </div>
                  </button>
                )
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
