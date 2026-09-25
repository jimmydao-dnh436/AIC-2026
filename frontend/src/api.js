import axios from 'axios'

// ── Backend AIC-2026 (FastAPI) ──────────────────────────────────────────────
const API = axios.create({
  baseURL: '/api',   // proxied by Vite dev server → http://localhost:8000
  headers: { 'Content-Type': 'application/json' },
  timeout: 120_000,
})

// ── AIC Evaluation Server ───────────────────────────────────────────────────
// Thay SESSION_TOKEN bằng token nhận được từ ban tổ chức
const SESSION_TOKEN = import.meta.env.VITE_AIC_SESSION ?? 'YOUR_SESSION_TOKEN'
const TEAM_ID       = import.meta.env.VITE_AIC_TEAM_ID ?? 'YOUR_TEAM_ID'

const EVAL = axios.create({
  baseURL: 'https://eventretrieval.oj.io.vn',
  headers: { 'Content-Type': 'application/json' },
  timeout: 15_000,
})

// ── AIC-2026 Backend endpoints ──────────────────────────────────────────────
export const checkHealth  = ()       => API.get('/health')
export const listVideos   = ()       => API.get('/videos')
export const searchFrames = (data)   => API.post('/search', data)
export const answerQA     = (data)   => API.post('/qa/answer', data)
export const alignTRAKE            = (data) => API.post('/trake/align', data)
export const getTrakeSpanKeyframes = (videoId, firstFrame, lastFrame, margin = 15) =>
  API.get('/trake/span-keyframes', {
    params: { video_id: videoId, first_frame: firstFrame, last_frame: lastFrame, margin }
  })
export const indexFrame            = (data) => API.post('/index', data)

// ── Traffic Analytics (N-collection: object detection + semantic segmentation) ────────────
export const searchTraffic      = (data)              => API.post('/traffic/search', data)
export const listTrafficVideos  = ()                   => API.get('/traffic/videos')
export const getTrafficStats    = (videoId)            => API.get('/traffic/stats', { params: { video_id: videoId } })
export const getTrafficDetail   = (videoId, frameId)   => API.get('/traffic/detail', { params: { video_id: videoId, frame_id: frameId } })

// ── AIC Eval Server: nộp đáp án ────────────────────────────────────────────
// format KIS  : { answerSets: [{ answers: [{ mediaItemName, start, end }] }] }
// format QA   : { answerSets: [{ answers: [{ text: "QA-<answer>-<vid>-<ms>" }] }] }
// format TRAKE: { answerSets: [{ answers: [{ text: "TR-<vid>-<f1>,<f2>" }] }] }
export const submitAnswer = (body) =>
  EVAL.post(
    `/api/v2/submit/${TEAM_ID}?session=${SESSION_TOKEN}`,
    body
  )
