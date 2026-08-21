// Infor.jsx — xem các frames xung quanh 1 frame (kế thừa AIC-2025)
import { useEffect, useState } from 'react'
import { Spin } from 'antd'
import { CiLink } from 'react-icons/ci'
import { searchFrames } from './api.js'
import styles from './Modal.module.css'

export default function Infor({ frame, onClose }) {
  const [frames, setFrames] = useState([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    // Tìm các frame trong cùng video, lấy top 20
    setLoading(true)
    searchFrames({
      mode: 'metadata',
      video_id_filter: frame.video_id,
      top_k: 25,
    })
      .then(r => setFrames(r.data?.results ?? []))
      .catch(() => setFrames([]))
      .finally(() => setLoading(false))
  }, [frame.video_id])

  const makeUrl = (p, vid, fid) => {
    if (!p && !vid) return null
    if (p && p.startsWith('http')) return p
    if (vid && fid != null) {
      const fStr = String(fid).padStart(6, '0')
      return `/api/keyframes/${vid}/${fStr}.webp`
    }
    if (p) {
      const clean = p.replace(/^Keyframes\//i, '').replace(/^\/+/, '')
      return `/api/keyframes/${clean}`
    }
    return null
  }

  return (
    <div className={styles.overlay} onClick={e => { if(e.target===e.currentTarget) onClose() }}>
      <div className={styles.modal} style={{ width: 900, maxHeight: '80vh' }}>
        <div className={styles.modalHeader}>
          <span className={styles.modalTitle}>
            📁 Context Frames — <code style={{ color:'var(--accent)', fontSize:13 }}>{frame.video_id}</code>
          </span>
          <button className={styles.closeBtn} onClick={onClose}>✕</button>
        </div>
        <div className={styles.modalBody}>
          {loading
            ? <div style={{ display:'flex', justifyContent:'center', padding:40 }}><Spin /></div>
            : (
              <div style={{ display:'grid', gridTemplateColumns:'repeat(5,1fr)', gap:8 }}>
                {frames.map((f, i) => {
                  const payload = f.payload ?? {}
                  const imgUrl = makeUrl(payload.path, payload.video_id || f.video_id, payload.frame_id || f.frame_id)
                  const isActive = f.frame_id === frame.frame_id
                  const time = payload.frame_stamp
                  return (
                    <div key={f.point_id ?? i} style={{ display:'flex', flexDirection:'column', gap:4 }}>
                      {imgUrl
                        ? <img
                            src={imgUrl}
                            alt={`frame-${f.frame_id}`}
                            style={{
                              width:'100%', aspectRatio:'16/9', objectFit:'cover',
                              borderRadius:8, border: isActive ? '2px solid var(--accent)' : '2px solid transparent'
                            }}
                          />
                        : <div style={{
                            width:'100%', aspectRatio:'16/9', background:'var(--bg-elevated)',
                            borderRadius:8, display:'flex', alignItems:'center', justifyContent:'center',
                            fontSize:24, border: isActive ? '2px solid var(--accent)' : 'none'
                          }}>🎬</div>
                      }
                      <div style={{ display:'flex', alignItems:'center', gap:4, fontSize:10, color:'var(--text-muted)' }}>
                        <code style={{ fontFamily:'var(--font-mono)', color: isActive ? 'var(--accent)' : 'var(--text-secondary)' }}>
                          f{f.frame_id}
                        </code>
                        {time != null && (
                          <span>{Math.floor(time/60)}m{Math.floor(time%60)}s</span>
                        )}
                        {payload.video_url && (
                          <a href={`${payload.video_url}&t=${time??0}s`} target="_blank" rel="noopener noreferrer"
                            style={{ color:'var(--cyan)' }}>
                            <CiLink />
                          </a>
                        )}
                      </div>
                    </div>
                  )
                })}
              </div>
            )
          }
        </div>
      </div>
    </div>
  )
}
