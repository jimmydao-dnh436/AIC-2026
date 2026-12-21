// TrafficPanel.jsx — Tab "4. Traffic Analytics": duyet/loc khung hinh theo thuoc tinh
// object detection (so luong xe/nguoi...) va semantic segmentation (ti le pixel duong/xe...)
// cho 298 video N-collection (camera giao thong/dashcam). Component TU THAN, KHONG chia se
// state voi KIS/QA/TRAKE - xem /root/.claude/plans/dreamy-cuddling-newt.md de biet boi canh.
import React, { useState, useEffect, useCallback } from 'react'
import { Select, Spin, message, Table, Empty } from 'antd'
import styles from './Jobs.module.css'
import { searchTraffic, listTrafficVideos, getTrafficStats } from './api'

const { Option } = Select

const THRESHOLD_FIELDS = [
  { key: 'min_car_count',       label: 'So xe hoi toi thieu (car)' },
  { key: 'min_person_count',    label: 'So nguoi toi thieu (person)' },
  { key: 'min_vehicle_count',   label: 'Tong so phuong tien toi thieu' },
  { key: 'min_road_ratio',      label: 'Ti le vung duong toi thieu (0-1)' },
  { key: 'min_vehicle_ratio',   label: 'Ti le vung phuong tien toi thieu (0-1)' },
  { key: 'min_traffic_density', label: 'Mat do giao thong toi thieu' },
]

function makeThumbUrl(payload) {
  if (!payload) return null
  if (payload.path && String(payload.path).startsWith('http')) return payload.path
  if (payload.video_url) {
    const m = String(payload.video_url).match(/(?:v=|\/embed\/|\.be\/)([\w-]{11})/)
    if (m) return `https://img.youtube.com/vi/${m[1]}/hqdefault.jpg`
  }
  if (payload.path) return `http://localhost:8080/${String(payload.path).replace(/^\/+/, '')}`
  return null
}

export default function TrafficPanel({ onOpenDetail }) {
  const [videoIds, setVideoIds] = useState([])
  const [selectedVideo, setSelectedVideo] = useState('')
  const [thresholds, setThresholds] = useState({})
  const [results, setResults] = useState([])
  const [loading, setLoading] = useState(false)
  const [stats, setStats] = useState([])
  const [statsLoading, setStatsLoading] = useState(false)

  useEffect(() => {
    listTrafficVideos()
      .then(resp => setVideoIds(resp.data?.video_ids ?? []))
      .catch(() => message.warning('Khong tai duoc danh sach video co du lieu traffic (co the chua nap du lieu).'))
  }, [])

  useEffect(() => {
    if (!selectedVideo) { setStats([]); return }
    setStatsLoading(true)
    getTrafficStats(selectedVideo)
      .then(resp => setStats(resp.data?.stats ?? []))
      .catch(() => message.error('Loi khi tai time-series cho video nay.'))
      .finally(() => setStatsLoading(false))
  }, [selectedVideo])

  const setThreshold = (key, val) => {
    setThresholds(prev => {
      const next = { ...prev }
      if (val === '' || val === null || val === undefined) delete next[key]
      else next[key] = val
      return next
    })
  }

  const doSearch = useCallback(async () => {
    if (Object.keys(thresholds).length === 0) {
      message.warning('Vui long nhap it nhat 1 nguong loc (vd: so xe toi thieu) de tim kiem!')
      return
    }
    setLoading(true)
    try {
      const resp = await searchTraffic({
        filters: thresholds,
        video_id: selectedVideo || undefined,
        top_k: 100,
      })
      const data = resp.data || {}
      if (data.ok === false) {
        message.warning(data.error || 'Khong tim thay khung hinh phu hop.')
        setResults([])
      } else {
        setResults(data.results ?? [])
        message.success(`Tim thay ${data.count ?? 0} khung hinh khop dieu kien traffic!`)
      }
    } catch (err) {
      message.error(err.response?.data?.detail || err.message || 'Loi khi goi API Traffic Search')
    } finally {
      setLoading(false)
    }
  }, [thresholds, selectedVideo])

  const maxDensity = Math.max(1e-6, ...stats.map(s => s.traffic_density_proxy || 0))

  const statsColumns = [
    { title: 'Frame', dataIndex: 'frame_id', key: 'frame_id', width: 90 },
    { title: 'Thoi diem (s)', dataIndex: 'timestamp_s', key: 'timestamp_s', width: 110,
      render: v => (v != null ? Number(v).toFixed(1) : '-') },
    { title: 'So xe', dataIndex: 'vehicle_count', key: 'vehicle_count', width: 80 },
    { title: 'Ti le vung duong', dataIndex: 'seg_road', key: 'seg_road', width: 120,
      render: v => (v != null ? Number(v).toFixed(3) : '-') },
    {
      title: 'Mat do giao thong (traffic_density_proxy)',
      dataIndex: 'traffic_density_proxy',
      key: 'traffic_density_proxy',
      render: v => {
        const val = Number(v) || 0
        const pct = Math.max(2, Math.min(100, (val / maxDensity) * 100))
        return (
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <div style={{ flex: 1, height: 10, background: '#f0f0f0', borderRadius: 4, overflow: 'hidden' }}>
              <div className={styles.scoreBarFill} style={{ width: `${pct}%` }} />
            </div>
            <span style={{ fontSize: 12, minWidth: 46, textAlign: 'right' }}>{val.toFixed(3)}</span>
          </div>
        )
      },
    },
  ]

  return (
    <div className={styles.searchPanel}>
      <div className={styles.inputLabel} style={{ marginBottom: 10 }}>
        Traffic Analytics — Loc/duyet khung hinh theo thuoc tinh detection &amp; segmentation
        (chi ap dung cho 298 video N-collection co du lieu camera giao thong).
      </div>

      <div style={{ display: 'flex', gap: 10, alignItems: 'center', marginBottom: 12, flexWrap: 'wrap' }}>
        <span className={styles.advLabel}>Chon video (tuy chon):</span>
        <Select
          allowClear
          showSearch
          placeholder="Tat ca video N-collection"
          style={{ width: 240 }}
          value={selectedVideo || undefined}
          onChange={val => setSelectedVideo(val ?? '')}
        >
          {videoIds.map(v => <Option key={v} value={v}>{v}</Option>)}
        </Select>
        <button className={styles.btnPrimary} style={{ height: 36, padding: '0 20px' }} onClick={doSearch} disabled={loading}>
          {loading ? <Spin size="small" /> : 'Tim kiem theo nguong'}
        </button>
        <button
          className={styles.btnSecondary}
          style={{ height: 36 }}
          onClick={() => { setThresholds({}); setResults([]) }}
        >
          Reset bo loc
        </button>
      </div>

      <div className={styles.advancedGrid}>
        {THRESHOLD_FIELDS.map(f => (
          <div className={styles.advField} key={f.key}>
            <span className={styles.advLabel}>{f.label}:</span>
            <input
              className={styles.advInput}
              type="number"
              step="any"
              placeholder="vd: 3"
              value={thresholds[f.key] ?? ''}
              onChange={e => setThreshold(f.key, e.target.value === '' ? '' : Number(e.target.value))}
              onKeyDown={e => { if (e.key === 'Enter') doSearch() }}
            />
          </div>
        ))}
      </div>

      {/* ── Ket qua khung hinh khop dieu kien ── */}
      <div style={{ marginTop: 20 }}>
        <div className={styles.inputLabel} style={{ marginBottom: 8 }}>
          Ket qua ({results.length} khung hinh):
        </div>
        {results.length === 0 ? (
          <Empty description="Chua co ket qua - nhap nguong loc va bam Tim kiem" />
        ) : (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(200px, 1fr))', gap: 14 }}>
            {results.map(item => {
              const p = item.payload || {}
              const thumb = makeThumbUrl(p)
              const t = p.traffic || {}
              return (
                <div
                  key={item.point_id}
                  style={{
                    border: '1px solid var(--border)', borderRadius: 8, overflow: 'hidden',
                    cursor: 'pointer', background: '#fff',
                  }}
                  onClick={() => onOpenDetail && onOpenDetail(p)}
                  title="Bam de xem chi tiet bounding box"
                >
                  <div style={{ height: 120, background: '#000', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                    {thumb ? (
                      <img src={thumb} alt={p.video_id} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
                    ) : (
                      <span style={{ color: '#888', fontSize: 12 }}>Khong co anh</span>
                    )}
                  </div>
                  <div style={{ padding: '8px 10px', fontSize: 12.5 }}>
                    <div style={{ fontWeight: 700 }}>{p.video_id} #{p.frame_id}</div>
                    <div style={{ color: '#595959', marginTop: 4 }}>
                      🚗 {t.vehicle_count ?? '-'} &nbsp;|&nbsp; 🛣️ {t.seg_road != null ? t.seg_road.toFixed(2) : '-'}
                      &nbsp;|&nbsp; density {t.traffic_density_proxy != null ? t.traffic_density_proxy.toFixed(2) : '-'}
                    </div>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>

      {/* ── Time-series mat do giao thong theo video (khi da chon 1 video) ── */}
      {selectedVideo && (
        <div style={{ marginTop: 24 }}>
          <div className={styles.inputLabel} style={{ marginBottom: 8 }}>
            Mat do giao thong theo thoi gian — {selectedVideo}:
          </div>
          {statsLoading ? (
            <Spin />
          ) : stats.length === 0 ? (
            <Empty description="Video nay chua co du lieu traffic (hoac chua nap)" />
          ) : (
            <Table
              size="small"
              rowKey="frame_id"
              dataSource={stats}
              columns={statsColumns}
              pagination={{ pageSize: 10 }}
            />
          )}
        </div>
      )}
    </div>
  )
}
