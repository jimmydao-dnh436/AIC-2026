// YoutubePlayer.jsx — modal embed YouTube (kế thừa AIC-2025)
import styles from './Modal.module.css'

function getYouTubeEmbedUrl(url) {
  try {
    const regExp = /^.*(youtu.be\/|v\/|u\/\w\/|embed\/|watch\?v=|&v=)([^#&?]*).*/
    const match = url.match(regExp)
    if (match && match[2].length === 11) {
      const videoId = match[2]
      const urlObj = new URL(url)
      let startTime = 0
      const t = urlObj.searchParams.get('t')
      if (t) startTime = parseInt(t.replace('s', ''), 10)
      const start = urlObj.searchParams.get('start')
      if (start) startTime = parseInt(start, 10)
      return `https://www.youtube.com/embed/${videoId}${startTime ? `?start=${startTime}` : ''}`
    }
  } catch {}
  return null
}

export default function YoutubePlayer({ url, onClose }) {
  const embedUrl = getYouTubeEmbedUrl(url)

  return (
    <div className={styles.overlay} onClick={e => { if(e.target===e.currentTarget) onClose() }}>
      <div className={styles.modal} style={{ width: 860, height: 540 }}>
        <div className={styles.modalHeader}>
          <span className={styles.modalTitle}>▶ Video Player</span>
          <button className={styles.closeBtn} onClick={onClose}>✕</button>
        </div>
        <div style={{ flex:1, background:'#000', borderRadius:'0 0 16px 16px', overflow:'hidden' }}>
          {embedUrl
            ? <iframe
                width="100%" height="100%"
                src={`${embedUrl}&autoplay=1&controls=1`}
                title="YouTube video player"
                frameBorder="0"
                allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                allowFullScreen
              />
            : <div style={{ display:'flex', alignItems:'center', justifyContent:'center', height:'100%', color:'#666', fontSize:16 }}>
                ⚠️ Không thể phát video với URL này
              </div>
          }
        </div>
      </div>
    </div>
  )
}
