// YoutubePlayer.jsx — Modal phát video YouTube & MP4 với tính năng theo dõi thời gian thực,
// tính frame động theo thời gian phát và gán mốc sự kiện TRAKE (E1, E2, E3...) đổi màu trạng thái trực quan.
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
  } catch { }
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
  } catch { }
  return 0
}

function formatTime(sec) {
  if (sec == null || isNaN(sec)) return '--:--'
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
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
  ocr_evidence = null,
  asr_evidence = null,
  answer = '',
  originalSubmissionCode = '',
  trakeEvents = [],
  onAssignTrakeEvent = null,
  onCopy = null,
  notepadUnitMode = 'frame',
  onAppendToNotepad = null,
  onOpenSubmit = null,
  onClose,
}) {
  const ytVideoId = parseYouTubeId(url)
  const initialStartTime = getStartTime(url, start || frame_stamp)
  const [currentTime, setCurrentTime] = useState(initialStartTime)
  const [localEvents, setLocalEvents] = useState(trakeEvents || [])
  const [assignedEvents, setAssignedEvents] = useState(new Set())
  const [flashingIdx, setFlashingIdx] = useState(null)
  const flashTimeoutRef = useRef(null)
  const [playerUnitMode, setPlayerUnitMode] = useState(notepadUnitMode || 'frame')

  const effectiveFps = Number(fps) > 0 ? Number(fps) : 25
  const currentFrame = Math.round(currentTime * effectiveFps)
  const initialFrame = frame_id != null && frame_id !== ''
    ? Number(frame_id)
    : Math.round(initialStartTime * effectiveFps)

  const currentMs = Math.round(currentTime * 1000)
  const initialMs = Math.round(initialStartTime * 1000)
  const timeVal = playerUnitMode === 'ms' ? currentMs : currentFrame
  const initialTimeVal = playerUnitMode === 'ms' ? initialMs : initialFrame

  // Mã nộp gốc AI ban đầu cho KIS / QA
  const originalSingleCode = originalSubmissionCode || (
    answer && answer.trim()
      ? `QA-${answer.trim()}-${video_id || ytVideoId || 'VIDEO'}-${initialTimeVal}`
      : `${video_id || ytVideoId || 'VIDEO'}, ${initialTimeVal}`
  )

  // Mã nộp động theo thời gian/frame đang xem cho KIS / QA
  const currentSingleCode = answer && answer.trim()
    ? `QA-${answer.trim()}-${video_id || ytVideoId || 'VIDEO'}-${timeVal}`
    : `${video_id || ytVideoId || 'VIDEO'}, ${timeVal}`

  // Lưu mã nộp gốc ban đầu do AI tìm được
  const initialGenCode = originalSubmissionCode || (
    trakeEvents && trakeEvents.length > 0
      ? `${video_id || ytVideoId || ''}, ${trakeEvents.map(e => e.frame_id).join(', ')}`
      : originalSingleCode
  )
  const [originalCode, setOriginalCode] = useState(initialGenCode)

  useEffect(() => {
    if (!originalCode) {
      const code = originalSubmissionCode || (
        trakeEvents && trakeEvents.length > 0
          ? `${video_id || ytVideoId || ''}, ${trakeEvents.map(e => e.frame_id).join(', ')}`
          : originalSingleCode
      )
      if (code) setOriginalCode(code)
    }
  }, [originalSubmissionCode, trakeEvents, video_id, ytVideoId, originalCode, originalSingleCode])

  useEffect(() => {
    return () => {
      if (flashTimeoutRef.current) clearTimeout(flashTimeoutRef.current)
    }
  }, [])

  const videoRef = useRef(null)
  const iframeRef = useRef(null)

  useEffect(() => {
    if (trakeEvents && trakeEvents.length > 0) {
      setLocalEvents(trakeEvents)
    }
  }, [trakeEvents])

  // Lắng nghe postMessage từ YouTube iframe API để cập nhật currentTime thời gian thực
  useEffect(() => {
    if (!ytVideoId) return

    const handleMsg = (event) => {
      try {
        const data = typeof event.data === 'string' ? JSON.parse(event.data) : event.data
        if (data?.event === 'infoDelivery' && data?.info?.currentTime != null) {
          const t = Number(data.info.currentTime)
          if (!isNaN(t)) {
            setCurrentTime(t)
          }
        }
      } catch { }
    }
    window.addEventListener('message', handleMsg)

    // Gửi tín hiệu 'listening' định kỳ để kích hoạt infoDelivery
    const interval = setInterval(() => {
      if (iframeRef.current?.contentWindow) {
        try {
          iframeRef.current.contentWindow.postMessage(JSON.stringify({ event: 'listening' }), '*')
        } catch { }
      }
    }, 400)

    return () => {
      window.removeEventListener('message', handleMsg)
      clearInterval(interval)
    }
  }, [ytVideoId])

  const isDirectVideo = url && (url.endsWith('.mp4') || url.endsWith('.webm') || url.includes('/video/'))

  // Nhúng YouTube với enablejsapi=1 để đồng bộ thời gian phát
  const embedUrl = ytVideoId
    ? `https://www.youtube.com/embed/${ytVideoId}?start=${Math.floor(initialStartTime)}&autoplay=1&controls=1&rel=0&enablejsapi=1`
    : null

  const rawWatchUrl = ytVideoId
    ? `https://www.youtube.com/watch?v=${ytVideoId}&t=${Math.floor(initialStartTime)}s`
    : url

  // Điều hướng thời gian phát video
  const seekTo = (sec) => {
    const clamped = Math.max(0, Number(sec))
    setCurrentTime(clamped)

    if (videoRef.current) {
      videoRef.current.currentTime = clamped
    }
    if (iframeRef.current?.contentWindow) {
      try {
        iframeRef.current.contentWindow.postMessage(
          JSON.stringify({ event: 'command', func: 'seekTo', args: [clamped, true] }),
          '*'
        )
      } catch { }
    }
  }

  const handleQuickCopy = () => {
    navigator.clipboard.writeText(currentSingleCode)
    if (onAppendToNotepad) {
      onAppendToNotepad(currentSingleCode)
    }
    if (onCopy) {
      onCopy(currentSingleCode)
    } else {
      message.success(`✅ Đã copy & thêm vào Notepad [${playerUnitMode === 'ms' ? 'ms' : 'Frame ID'}]: ${currentSingleCode}`)
    }
  }

  const handleCopyOriginalSingle = (e) => {
    if (e) e.stopPropagation()
    navigator.clipboard.writeText(originalSingleCode)
    if (onAppendToNotepad) {
      onAppendToNotepad(originalSingleCode)
    }
    if (onCopy) {
      onCopy(originalSingleCode)
    } else {
      message.success(`📋 Đã copy Mã Nộp Gốc: ${originalSingleCode}`)
    }
  }

  // Gán mốc sự kiện TRAKE cho thời điểm và frame hiện tại đang xem
  const handleAssignEvent = (eventIndex) => {
    const newFrameId = Math.round(currentTime * effectiveFps)
    const newStamp = Number(currentTime.toFixed(2))

    // Hiệu ứng Flash: nhấp nháy sáng bừng khi bấm rồi mờ dần về trạng thái đã gán
    setFlashingIdx(eventIndex)
    if (flashTimeoutRef.current) {
      clearTimeout(flashTimeoutRef.current)
    }
    flashTimeoutRef.current = setTimeout(() => {
      setFlashingIdx(null)
    }, 550)

    setLocalEvents(prev => {
      const updated = prev.map((ev, i) => {
        const evIdx = ev.event_index != null ? ev.event_index : (i + 1)
        if (evIdx !== eventIndex) return ev
        return {
          ...ev,
          frame_id: newFrameId,
          frame_stamp: newStamp,
          timestamp_ms: Math.round(newStamp * 1000),
        }
      })

      const subCode = `${video_id || ytVideoId}, ${updated.map(e => e.frame_id).join(', ')}`
      if (onAssignTrakeEvent) {
        onAssignTrakeEvent(eventIndex, newFrameId, newStamp, subCode)
      }
      return updated
    })

    setAssignedEvents(prev => {
      const next = new Set(prev)
      next.add(eventIndex)
      return next
    })

    message.success(`📍 Đã gán E${eventIndex} = Frame #${newFrameId} (~${newStamp}s)`)
  }

  // Chuỗi mã nộp TRAKE hiện thời
  const currentTrakeCode = localEvents.length > 0
    ? `${video_id || ytVideoId}, ${localEvents.map(e => e.frame_id).join(', ')}`
    : ''

  const seekBtnStyle = {
    background: '#ffffff',
    border: '1px solid #d9d9d9',
    borderRadius: '4px',
    padding: '3px 8px',
    fontSize: '11.5px',
    cursor: 'pointer',
    fontWeight: '500',
    color: '#262626',
    transition: 'all 0.15s ease',
  }

  return (
    <div className={styles.overlay} onClick={e => { if (e.target === e.currentTarget) onClose() }}>
      <div className={styles.modal} style={{ width: 980, maxHeight: '96vh', display: 'flex', flexDirection: 'column', borderRadius: '12px', overflowY: 'auto' }}>
        {/* Header Thông số kỹ thuật chi tiết */}
        <div style={{ background: '#ffffff', borderBottom: '1px solid #e8e8e8', padding: '12px 18px', flexShrink: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '8px', marginBottom: '8px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
              <span style={{ fontWeight: 'bold', fontSize: '15px', color: '#1677ff' }}>
                Trình Phát Video
              </span>
              {video_id && <Tag color="blue" style={{ fontWeight: 'bold' }}>Video: {video_id}</Tag>}
              <Tag color="geekblue" style={{ fontWeight: 'bold', fontSize: '12.5px' }}>
                Frame #{currentFrame}
              </Tag>
              <Tag color="purple">
                Thời điểm: {formatTime(currentTime)} ({currentTime.toFixed(2)}s)
              </Tag>
              <Tag color="cyan">{effectiveFps} FPS</Tag>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              {rawWatchUrl && (
                <a
                  href={rawWatchUrl}
                  target="_blank"
                  rel="noreferrer"
                  style={{
                    fontSize: '12px',
                    fontWeight: 'bold',
                    color: '#ffffff',
                    background: '#ff4d4f',
                    border: '1px solid #ff4d4f',
                    padding: '4px 12px',
                    borderRadius: '4px',
                    textDecoration: 'none',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '4px'
                  }}
                  title="Nếu video nhúng tải lâu, bấm mở trực tiếp trên tab YouTube mới để xem ngay lập tức"
                >
                  ▶ Mở trên YouTube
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

          {/* Hiển thị định danh lịch sử / tên tỉnh thành cũ nếu có */}
          {(ocr_evidence || asr_evidence) && (
            <div style={{ background: '#fffbe6', borderRadius: '6px', padding: '6px 12px', fontSize: '12px', border: '1.5px solid #ffe58f', color: '#ad6800', display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
              <span style={{ fontWeight: 'bold' }}>🏛️ Khớp định danh lịch sử / di tích đổi tên:</span>
              <span style={{ background: '#faad14', color: '#fff', padding: '2px 8px', borderRadius: '4px', fontWeight: 'bold', fontSize: '12px' }}>
                {ocr_evidence?.designation || asr_evidence?.designation}
              </span>
              {ocr_evidence && (
                <span style={{ fontSize: '11.5px', color: '#595959' }}>
                  [OCR match: {((ocr_evidence.match_score || ocr_evidence.confidence || 1) * 100).toFixed(0)}%]
                </span>
              )}
              {asr_evidence && (
                <span style={{ fontSize: '11.5px', color: '#595959' }}>
                  [ASR match: {((asr_evidence.match_score || asr_evidence.confidence || 1) * 100).toFixed(0)}%]
                </span>
              )}
            </div>
          )}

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
        <div style={{ background: '#000000', position: 'relative', display: 'flex', alignItems: 'center', justifyContent: 'center', height: '420px', flexShrink: 0 }}>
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
              style={{ border: 'none', width: '100%', height: '420px' }}
            />
          ) : isDirectVideo ? (
            <video
              ref={videoRef}
              src={url}
              controls
              autoPlay
              preload="metadata"
              onTimeUpdate={e => setCurrentTime(e.target.currentTime)}
              style={{ width: '100%', height: '420px', objectFit: 'contain' }}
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
                  ▶ Xem trực tiếp trên YouTube
                </a>
              )}
            </div>
          )}
        </div>

        {/* Thanh Tua Nhanh & Điều Khiển Giây / Frame Chính Xác */}
        <div style={{ background: '#f8f9fa', borderTop: '1px solid #e8e8e8', borderBottom: '1px solid #e8e8e8', padding: '8px 18px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '8px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
            <span style={{ fontSize: '12px', fontWeight: 'bold', color: '#595959', marginRight: '2px' }}>Tua video:</span>
            <button type="button" onClick={() => seekTo(currentTime - 10)} style={seekBtnStyle}>-10s</button>
            <button type="button" onClick={() => seekTo(currentTime - 1)} style={seekBtnStyle}>-1s</button>
            <button type="button" onClick={() => seekTo(currentTime - (1 / effectiveFps))} style={seekBtnStyle} title="Lùi đúng 1 frame">-1 frame</button>
            <button type="button" onClick={() => seekTo(currentTime + (1 / effectiveFps))} style={seekBtnStyle} title="Tiến đúng 1 frame">+1 frame</button>
            <button type="button" onClick={() => seekTo(currentTime + 1)} style={seekBtnStyle}>+1s</button>
            <button type="button" onClick={() => seekTo(currentTime + 10)} style={seekBtnStyle}>+10s</button>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '12.5px' }}>
            <span style={{ color: '#262626', fontWeight: '500' }}>Giây đang xem:</span>
            <input
              type="number"
              step="0.1"
              style={{ width: '80px', padding: '2px 6px', borderRadius: '4px', border: '1.5px solid #1677ff', fontSize: '12.5px', fontWeight: 'bold', color: '#0958d9', textAlign: 'center' }}
              value={Number(currentTime.toFixed(2))}
              onChange={e => {
                const v = parseFloat(e.target.value)
                if (!isNaN(v)) seekTo(v)
              }}
            />
            <span style={{ color: '#8c8c8c' }}>→</span>
            <span style={{ color: '#262626', fontWeight: '500' }}>Frame:</span>
            <input
              type="number"
              step="1"
              style={{ width: '80px', padding: '2px 6px', borderRadius: '4px', border: '1.5px solid #52c41a', fontSize: '12.5px', fontWeight: 'bold', color: '#389e0d', textAlign: 'center' }}
              value={currentFrame}
              onChange={e => {
                const f = parseInt(e.target.value, 10)
                if (!isNaN(f) && effectiveFps > 0) {
                  seekTo(f / effectiveFps)
                }
              }}
            />
          </div>
        </div>

        {/* ── BẢNG GÁN SỰ KIỆN TRAKE TRỰC TIẾP (E1, E2, E3, ...) NẾU Ở TAB TRAKE ── */}
        {localEvents && localEvents.length > 0 ? (
          <div style={{
            background: '#f6ffed',
            borderTop: '2px solid #b7eb8f',
            padding: '12px 18px',
            display: 'flex',
            flexDirection: 'column',
            gap: '12px'
          }}>
            {/* Thanh tiêu đề hiển thị frame hiện tại đang phát */}
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '8px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                <span style={{ fontWeight: 'bold', color: '#237804', fontSize: '13.5px' }}>
                  ⚡ GÁN MỐC SỰ KIỆN TẠI GIÂY HIỆN TẠI:
                </span>
                <Tag color="green" style={{ fontWeight: 'bold', fontSize: '12.5px', padding: '2px 8px' }}>
                  {currentTime.toFixed(2)}s → Frame #{currentFrame}
                </Tag>
                <span style={{ fontSize: '12px', color: '#595959' }}>
                  (Bấm trực tiếp vào các nút sự kiện bên dưới để gán)
                </span>
              </div>
            </div>

            {/* Các nút bấm gán nhanh cho từng Event E1..EN — Tự động co giãn theo số lượng sự kiện */}
            <div style={{
              display: 'grid',
              gridTemplateColumns: localEvents.length > 6
                ? 'repeat(auto-fit, minmax(140px, 1fr))'
                : `repeat(${localEvents.length}, minmax(0, 1fr))`,
              gap: '8px',
              width: '100%'
            }}>
              {localEvents.map((ev, idx) => {
                const evIdx = ev.event_index != null ? ev.event_index : (idx + 1)
                const isAssigned = assignedEvents.has(evIdx)
                const isFlashing = flashingIdx === evIdx

                // Trạng thái giao diện: Flashing (vừa bấm) > Assigned (đã gán) > Unassigned (mặc định)
                let btnBg = '#ffffff'
                let btnBorder = '1.5px solid #d9d9d9'
                let btnShadow = '0 1px 3px rgba(0,0,0,0.05)'
                let tagColor = 'blue'
                let tagText = `📍 Gán E${evIdx}`
                let numColor = '#1677ff'
                let textColor = '#595959'
                let btnScale = 'scale(1)'

                if (isFlashing) {
                  // Hiệu ứng phát sáng bừng lên khi click chuột
                  btnBg = 'linear-gradient(135deg, #52c41a, #73d13d)'
                  btnBorder = '2px solid #237804'
                  btnShadow = '0 0 16px rgba(82, 196, 26, 0.9), 0 0 6px #52c41a'
                  tagColor = 'default'
                  tagText = `⚡ ĐÃ GÁN E${evIdx}!`
                  numColor = '#ffffff'
                  textColor = '#ffffff'
                  btnScale = 'scale(1.03)'
                } else if (isAssigned) {
                  // Trạng thái đã gán bình thường
                  btnBg = '#f6ffed'
                  btnBorder = '2px solid #52c41a'
                  btnShadow = '0 2px 6px rgba(82, 196, 26, 0.25)'
                  tagColor = 'success'
                  tagText = `✓ E${evIdx} Đã Gán`
                  numColor = '#237804'
                  textColor = '#237804'
                }

                return (
                  <button
                    key={idx}
                    type="button"
                    style={{
                      background: btnBg,
                      border: btnBorder,
                      borderRadius: '8px',
                      padding: '8px 10px',
                      cursor: 'pointer',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '5px',
                      boxShadow: btnShadow,
                      transform: btnScale,
                      transition: 'all 0.18s ease-in-out',
                      textAlign: 'left',
                      minWidth: 0,
                      width: '100%',
                      overflow: 'hidden',
                      boxSizing: 'border-box'
                    }}
                    onClick={(e) => {
                      e.stopPropagation()
                      handleAssignEvent(evIdx)
                    }}
                    title={`Bấm để gán Giây ${currentTime.toFixed(2)}s (Frame #${currentFrame}) cho E${evIdx}: "${ev.event_description}"`}
                  >
                    <div style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: '4px',
                      width: '100%',
                      minWidth: 0
                    }}>
                      <Tag
                        color={isFlashing ? undefined : tagColor}
                        style={{
                          fontWeight: 'bold',
                          fontSize: '11px',
                          margin: 0,
                          padding: '1px 5px',
                          flexShrink: 0,
                          background: isFlashing ? '#ffffff' : undefined,
                          color: isFlashing ? '#237804' : undefined,
                          border: isFlashing ? 'none' : undefined,
                        }}
                      >
                        {tagText}
                      </Tag>
                      <div style={{ textAlign: 'right', flexShrink: 0, whiteSpace: 'nowrap' }}>
                        <span style={{ fontSize: '11.5px', fontWeight: 'bold', color: numColor }}>
                          #{ev.frame_id}
                        </span>
                        <span style={{
                          fontSize: '10.5px',
                          color: isFlashing ? '#f6ffed' : (isAssigned ? '#389e0d' : '#8c8c8c'),
                          marginLeft: '3px'
                        }}>
                          ({ev.frame_stamp}s)
                        </span>
                      </div>
                    </div>

                    <div style={{
                      fontSize: '11px',
                      color: textColor,
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      whiteSpace: 'nowrap',
                      width: '100%',
                      fontWeight: isAssigned || isFlashing ? '600' : 'normal'
                    }} title={ev.event_description}>
                      {ev.event_description || `Sự kiện ${evIdx}`}
                    </div>
                  </button>
                )
              })}
            </div>

            {/* Hàng 2 Ô Mã Nộp: Ô Mã Gốc (AI) và Ô Mã Sau Khi Tự Gán Thủ Công */}
            <div style={{
              display: 'grid',
              gridTemplateColumns: '1fr 1fr',
              gap: '12px',
              background: '#ffffff',
              padding: '10px 14px',
              borderRadius: '8px',
              border: '1px solid #d9d9d9',
            }}>
              {/* Ô 1: Mã nộp gốc tìm được */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: '5px', minWidth: 0 }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '4px' }}>
                  <span style={{ fontSize: '12px', fontWeight: 'bold', color: '#0958d9', display: 'flex', alignItems: 'center', gap: '4px' }}>
                    🤖 Mã Nộp Gốc (AI tìm được):
                  </span>
                  {originalCode && (
                    <div style={{ display: 'flex', gap: '4px' }}>
                      <button
                        type="button"
                        style={{
                          background: '#1677ff',
                          color: '#ffffff',
                          border: 'none',
                          borderRadius: '4px',
                          padding: '2px 8px',
                          fontSize: '11px',
                          cursor: 'pointer',
                          fontWeight: 'bold',
                          boxShadow: '0 2px 4px rgba(22,119,255,0.25)',
                        }}
                        onClick={(e) => {
                          e.stopPropagation()
                          if (onOpenSubmit) {
                            onOpenSubmit({
                              type: 'trake',
                              video_id: video_id || ytVideoId,
                              trakeEvents: trakeEvents || [],
                              submission_code: originalCode,
                              frames: (trakeEvents || []).map(e => e.frame_id),
                              fps: effectiveFps,
                              frame_stamp: currentTime,
                              frame_id: currentFrame,
                            })
                          }
                        }}
                        title="Mở Form Nộp bài DRES với mã nộp gốc của AI"
                      >
                        🚀 Nộp Gốc
                      </button>
                      <button
                        type="button"
                        style={{
                          background: '#f0f5ff',
                          border: '1px solid #adc6ff',
                          color: '#1677ff',
                          borderRadius: '4px',
                          padding: '2px 8px',
                          fontSize: '11px',
                          cursor: 'pointer',
                          fontWeight: '600',
                        }}
                        onClick={(e) => {
                          e.stopPropagation()
                          navigator.clipboard.writeText(originalCode)
                          if (onCopy) onCopy(originalCode)
                          else message.success(`📋 Đã copy Mã Nộp Gốc: ${originalCode}`)
                        }}
                        title="Copy mã nộp gốc do AI tìm được"
                      >
                        Copy Mã Gốc
                      </button>
                    </div>
                  )}
                </div>
                <code style={{
                  fontSize: '12px',
                  background: '#f5f5f5',
                  color: '#262626',
                  padding: '6px 10px',
                  borderRadius: '4px',
                  fontWeight: 'bold',
                  border: '1px solid #d9d9d9',
                  whiteSpace: 'nowrap',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  display: 'block',
                }} title={originalCode}>
                  {originalCode || '(Chưa có)'}
                </code>
              </div>

              {/* Ô 2: Mã nộp sau khi tự gán thủ công */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: '5px', minWidth: 0 }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '4px' }}>
                  <span style={{ fontSize: '12px', fontWeight: 'bold', color: '#237804', display: 'flex', alignItems: 'center', gap: '4px' }}>
                    ✏️ Mã Nộp Sau Khi Gán Thủ Công:
                    {assignedEvents.size > 0 && (
                      <Tag color="success" style={{ margin: 0, padding: '0 4px', fontSize: '10px' }}>
                        Đã sửa ({assignedEvents.size})
                      </Tag>
                    )}
                  </span>
                  <div style={{ display: 'flex', gap: '4px' }}>
                    <button
                      type="button"
                      style={{
                        background: '#1677ff',
                        color: '#ffffff',
                        border: 'none',
                        borderRadius: '4px',
                        padding: '3px 8px',
                        fontSize: '11px',
                        fontWeight: 'bold',
                        cursor: 'pointer',
                        boxShadow: '0 2px 4px rgba(22,119,255,0.25)',
                      }}
                      onClick={() => {
                        if (onOpenSubmit) {
                          onOpenSubmit({
                            type: 'trake',
                            video_id: video_id || ytVideoId,
                            trakeEvents: localEvents,
                            submission_code: currentTrakeCode,
                            frames: localEvents.map(e => e.frame_id),
                            fps: effectiveFps,
                            frame_stamp: currentTime,
                            frame_id: currentFrame,
                          })
                        }
                      }}
                      title="Mở Form Nộp bài (DRES / Notepad) với các mốc sự kiện TRAKE hiện tại"
                    >
                      🚀 Nộp Bài
                    </button>
                    {currentTrakeCode && (
                      <button
                        type="button"
                        style={{
                          background: '#52c41a',
                          color: '#ffffff',
                          border: 'none',
                          borderRadius: '4px',
                          padding: '3px 8px',
                          fontSize: '11px',
                          fontWeight: 'bold',
                          cursor: 'pointer',
                          boxShadow: '0 2px 4px rgba(82,196,26,0.3)',
                        }}
                        onClick={(e) => {
                          e.stopPropagation()
                          navigator.clipboard.writeText(currentTrakeCode)
                          if (onAppendToNotepad) onAppendToNotepad(currentTrakeCode)
                          if (onCopy) onCopy(currentTrakeCode)
                          else message.success(`✅ Đã copy & thêm vào Notepad mã TRAKE: ${currentTrakeCode}`)
                        }}
                        title="Copy mã nộp và thêm vào Notepad"
                      >
                        📋 Copy & Thêm
                      </button>
                    )}
                  </div>
                </div>
                <code style={{
                  fontSize: '12px',
                  background: '#f6ffed',
                  color: '#237804',
                  padding: '6px 10px',
                  borderRadius: '4px',
                  fontWeight: 'bold',
                  border: '1px solid #b7eb8f',
                  whiteSpace: 'nowrap',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  display: 'block',
                }} title={currentTrakeCode}>
                  {currentTrakeCode || '(Chưa có)'}
                </code>
              </div>
            </div>
          </div>
        ) : (
          /* ── BẢNG ĐIỀU KHIỂN & MÃ NỘP CHO KIS / QA (FRAME_ID THAY ĐỔI THEO GIÂY ĐANG XEM) ── */
          <div style={{
            background: '#f6ffed',
            borderTop: '2px solid #b7eb8f',
            padding: '12px 18px',
            display: 'flex',
            flexDirection: 'column',
            gap: '12px'
          }}>
            {/* Thanh tiêu đề hiển thị frame hiện tại đang phát */}
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '8px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                <span style={{ fontWeight: 'bold', color: '#237804', fontSize: '13.5px' }}>
                  ⚡ THỜI ĐIỂM ĐANG XEM:
                </span>
                <Tag color="green" style={{ fontWeight: 'bold', fontSize: '12.5px', padding: '2px 8px' }}>
                  {currentTime.toFixed(2)}s → Frame #{currentFrame}
                </Tag>
                {currentFrame !== initialFrame ? (
                  <Tag color={currentFrame > initialFrame ? 'orange' : 'purple'} style={{ fontWeight: 'bold', fontSize: '11.5px' }}>
                    {currentFrame > initialFrame ? `+${currentFrame - initialFrame}` : `${currentFrame - initialFrame}`} frame so với gốc (#{initialFrame})
                  </Tag>
                ) : (
                  <Tag color="blue" style={{ fontWeight: 'bold', fontSize: '11.5px' }}>
                    Khung hình gốc AI
                  </Tag>
                )}
                <span style={{ fontSize: '12px', color: '#595959' }}>
                  (Mã nộp tự động nhảy số theo từng frame video bạn tua hoặc xem)
                </span>
              </div>

              {currentFrame !== initialFrame && (
                <button
                  type="button"
                  style={{
                    background: '#ffffff',
                    border: '1px solid #d9d9d9',
                    borderRadius: '4px',
                    padding: '3px 10px',
                    fontSize: '11.5px',
                    cursor: 'pointer',
                    fontWeight: '600',
                    color: '#595959',
                    transition: 'all 0.15s ease'
                  }}
                  onClick={() => seekTo(initialStartTime || (initialFrame / effectiveFps))}
                  title="Nhảy về frame gốc ban đầu của video này"
                >
                  ⏮ Về Frame Gốc (#{initialFrame})
                </button>
              )}
            </div>

            {/* Hàng 2 Ô Mã Nộp: Ô Mã Gốc (AI) và Ô Mã Theo Frame Đang Xem (Động) */}
            <div style={{
              display: 'grid',
              gridTemplateColumns: '1fr 1fr',
              gap: '12px',
              background: '#ffffff',
              padding: '10px 14px',
              borderRadius: '8px',
              border: '1px solid #d9d9d9',
            }}>
              {/* Ô 1: Mã nộp gốc tìm được */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: '5px', minWidth: 0 }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <span style={{ fontSize: '12px', fontWeight: 'bold', color: '#0958d9', display: 'flex', alignItems: 'center', gap: '4px' }}>
                    🤖 Mã Nộp Gốc (AI tìm được):
                    <Tag color="blue" style={{ margin: 0, padding: '0 4px', fontSize: '10px' }}>
                      Frame #{initialFrame}
                    </Tag>
                  </span>
                  <button
                    type="button"
                    style={{
                      background: '#f0f5ff',
                      border: '1px solid #adc6ff',
                      color: '#1677ff',
                      borderRadius: '4px',
                      padding: '2px 8px',
                      fontSize: '11px',
                      cursor: 'pointer',
                      fontWeight: '600',
                    }}
                    onClick={handleCopyOriginalSingle}
                    title="Copy mã nộp gốc ban đầu tìm được"
                  >
                    Copy Mã Gốc
                  </button>
                </div>
                <code style={{
                  fontSize: '12px',
                  background: '#f5f5f5',
                  color: '#262626',
                  padding: '6px 10px',
                  borderRadius: '4px',
                  fontWeight: 'bold',
                  border: '1px solid #d9d9d9',
                  whiteSpace: 'nowrap',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  display: 'block',
                }} title={originalSingleCode}>
                  {originalSingleCode}
                </code>
              </div>

              {/* Ô 2: Mã nộp theo frame đang xem (tự động nhảy số) */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: '5px', minWidth: 0 }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '4px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                    <span style={{ fontSize: '12px', fontWeight: 'bold', color: '#237804', display: 'flex', alignItems: 'center', gap: '4px' }}>
                      🎯 Mã Nộp:
                      {currentFrame !== initialFrame ? (
                        <Tag color="success" style={{ margin: 0, padding: '0 4px', fontSize: '10px' }}>
                          #{currentFrame} ({currentMs}ms)
                        </Tag>
                      ) : (
                        <Tag color="default" style={{ margin: 0, padding: '0 4px', fontSize: '10px' }}>
                          Gốc
                        </Tag>
                      )}
                    </span>
                    {/* Unit toggle */}
                    <div style={{ display: 'inline-flex', border: '1px solid #b7eb8f', borderRadius: '3px', overflow: 'hidden' }}>
                      <button
                        type="button"
                        onClick={() => setPlayerUnitMode('frame')}
                        style={{
                          padding: '1px 5px', fontSize: '10px', fontWeight: 'bold', border: 'none', cursor: 'pointer',
                          background: playerUnitMode === 'frame' ? '#52c41a' : '#fff',
                          color: playerUnitMode === 'frame' ? '#fff' : '#52c41a'
                        }}
                      >
                        Frame
                      </button>
                      <button
                        type="button"
                        onClick={() => setPlayerUnitMode('ms')}
                        style={{
                          padding: '1px 5px', fontSize: '10px', fontWeight: 'bold', border: 'none', cursor: 'pointer',
                          background: playerUnitMode === 'ms' ? '#52c41a' : '#fff',
                          color: playerUnitMode === 'ms' ? '#fff' : '#52c41a'
                        }}
                      >
                        ms
                      </button>
                    </div>
                  </div>

                  <div style={{ display: 'flex', gap: '4px' }}>
                    <button
                      type="button"
                      style={{
                        background: '#1677ff',
                        color: '#ffffff',
                        border: 'none',
                        borderRadius: '4px',
                        padding: '3px 8px',
                        fontSize: '11px',
                        fontWeight: 'bold',
                        cursor: 'pointer',
                        boxShadow: '0 2px 4px rgba(22,119,255,0.25)',
                      }}
                      onClick={() => {
                        if (onOpenSubmit) {
                          onOpenSubmit({
                            video_id: video_id || ytVideoId,
                            frame_id: currentFrame,
                            fps: effectiveFps,
                            frame_stamp: currentTime,
                            mstime: currentMs,
                            answer,
                            ocr_text,
                            asr_text,
                          })
                        }
                      }}
                      title="Mở Form Nộp bài (DRES / Notepad) với khung hình đang xem này"
                    >
                      🚀 Nộp Bài
                    </button>
                    <button
                      type="button"
                      style={{
                        background: '#52c41a',
                        color: '#ffffff',
                        border: 'none',
                        borderRadius: '4px',
                        padding: '3px 8px',
                        fontSize: '11px',
                        fontWeight: 'bold',
                        cursor: 'pointer',
                        boxShadow: '0 2px 4px rgba(82,196,26,0.3)',
                      }}
                      onClick={handleQuickCopy}
                      title="Copy mã nộp và thêm vào Notepad"
                    >
                      📋 Copy & Thêm
                    </button>
                  </div>
                </div>
                <code style={{
                  fontSize: '12px',
                  background: '#f6ffed',
                  color: '#237804',
                  padding: '6px 10px',
                  borderRadius: '4px',
                  fontWeight: 'bold',
                  border: '1px solid #b7eb8f',
                  whiteSpace: 'nowrap',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  display: 'block',
                }} title={currentSingleCode}>
                  {currentSingleCode}
                </code>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
