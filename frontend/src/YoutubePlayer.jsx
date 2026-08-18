// YoutubePlayer.jsx — Modal phát video YouTube & MP4 (Clean Modern - Không dùng icon)
import React from 'react'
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

export default function YoutubePlayer({ url, start = 0, onClose }) {
  const videoId = parseYouTubeId(url)
  const startTime = getStartTime(url, start)
  
  const isDirectVideo = url && (url.endsWith('.mp4') || url.endsWith('.webm') || url.includes('/video/'))
  const embedUrl = videoId
    ? `https://www.youtube.com/embed/${videoId}?start=${startTime}&autoplay=1&controls=1&rel=0&enablejsapi=1`
    : null

  const rawWatchUrl = videoId
    ? `https://www.youtube.com/watch?v=${videoId}${startTime ? `&t=${startTime}s` : ''}`
    : url

  return (
    <div className={styles.overlay} onClick={e => { if (e.target === e.currentTarget) onClose() }}>
      <div className={styles.modal} style={{ width: 880, height: 560, display: 'flex', flexDirection: 'column' }}>
        {/* Header */}
        <div className={styles.modalHeader} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '12px 18px', borderBottom: '1px solid #e8e8e8' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <span className={styles.modalTitle} style={{ fontWeight: 'bold', fontSize: '15px' }}>
              Phat Video (Bat dau tu: {startTime}s)
            </span>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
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
                  display: 'inline-block'
                }}
              >
                Mo tren YouTube (Tab moi)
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
              Dong
            </button>
          </div>
        </div>

        {/* Video Player Body */}
        <div style={{ flex: 1, background: '#000000', overflow: 'hidden', position: 'relative', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          {embedUrl ? (
            <iframe
              width="100%"
              height="100%"
              src={embedUrl}
              title="YouTube video player"
              frameBorder="0"
              allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
              allowFullScreen
              style={{ border: 'none', width: '100%', height: '100%' }}
            />
          ) : isDirectVideo ? (
            <video
              src={url}
              controls
              autoPlay
              style={{ width: '100%', height: '100%', objectFit: 'contain' }}
            />
          ) : (
            <div style={{ textAlign: 'center', padding: '30px', color: '#ffffff' }}>
              <div style={{ fontSize: '15px', fontWeight: 'bold', marginBottom: '8px' }}>
                Khong the nhung truc tiep video nay
              </div>
              <div style={{ fontSize: '13px', color: '#bfbfbf', marginBottom: '16px' }}>
                (Video co the bi gioi han nhung boi chu so huu hoac duong dan khong hop le)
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
                  Xem truc tiep tren YouTube
                </a>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
