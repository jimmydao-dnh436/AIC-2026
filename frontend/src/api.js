import axios from 'axios'

// ── Backend AIC-2026 (FastAPI) ──────────────────────────────────────────────
const API = axios.create({
  baseURL: '/api',   // proxied by Vite dev server → http://localhost:8000
  headers: { 'Content-Type': 'application/json' },
  timeout: 120_000,
})

// ── DRES Evaluation Server (AIC 2026) ───────────────────────────────────────
// URL mặc định, có thể đổi từ UI → lưu localStorage
const DEFAULT_DRES_URL = import.meta.env.VITE_DRES_URL || 'https://eventretrieval.one'

// Đọc URL từ localStorage (nếu user đã đổi), fallback về mặc định
export const getDresBaseUrl = () => {
  try {
    return localStorage.getItem('aic2026_dres_url') || DEFAULT_DRES_URL
  } catch { return DEFAULT_DRES_URL }
}

// Lưu URL mới vào localStorage
export const setDresBaseUrl = (url) => {
  try {
    if (url && url.trim()) {
      // Bỏ trailing slash
      const clean = url.trim().replace(/\/+$/, '')
      localStorage.setItem('aic2026_dres_url', clean)
    } else {
      localStorage.removeItem('aic2026_dres_url')
    }
  } catch { /* ignore */ }
}

// Helper: tạo axios request tới DRES (dùng URL hiện tại mỗi lần gọi)
const dresRequest = (method, path, options = {}) => {
  const baseURL = getDresBaseUrl()
  return axios({
    method,
    url: `${baseURL}${path}`,
    headers: { 'Content-Type': 'application/json' },
    timeout: 15_000,
    ...options,
  })
}

// ── AIC-2026 Backend endpoints ──────────────────────────────────────────────
export const checkHealth  = ()       => API.get('/health')
export const listVideos   = ()       => API.get('/videos')
export const searchFrames = (data)   => API.post('/search', data)
export const resolveCrossTemporalQuery = (data) => API.post('/search/resolve', data)
export const saveResolutionFile = (data) => API.post('/search/resolutions', data)
export const listResolutionFiles = () => API.get('/search/resolutions')
export const loadResolutionFile = (name) => API.get(`/search/resolutions/${encodeURIComponent(name)}`)
export const answerQA     = (data)   => API.post('/qa/answer', data)
export const alignTRAKE            = (data) => API.post('/trake/align', data)
export const getTrakeSpanKeyframes = (videoId, firstFrame, lastFrame, margin = 15) =>
  API.get('/trake/span-keyframes', {
    params: { video_id: videoId, first_frame: firstFrame, last_frame: lastFrame, margin }
  })
export const indexFrame            = (data) => API.post('/index', data)

// (Ghi chú: KIS vẫn dùng traffic_filter khi gọi searchFrames() ở trên như 1 phần payload của
// /api/search - bộ lọc traffic RIÊNG (tab "Traffic Analytics") đã bị bỏ vì payload Qdrant hiện
// tại không đủ thông tin (vị trí, màu sắc...) để làm 1 tab duyệt/khám phá độc lập có ý nghĩa.)

// ── AIC Eval Server: nộp đáp án ────────────────────────────────────────────
// ── DRES API: Đăng nhập lấy sessionId (Bước 1) ─────────────────────────────
// POST /api/v2/login  →  { sessionId, username, role }
export const dresLogin = (username, password) =>
  dresRequest('post', '/api/v2/login', { data: { username, password } })

// ── DRES API: Lấy danh sách evaluationID (Bước 2) ──────────────────────────
// GET /api/v2/client/evaluation/list?session=<sessionID>
export const dresGetEvaluations = (sessionId) =>
  dresRequest('get', '/api/v2/client/evaluation/list', { params: { session: sessionId } })

// ── DRES API: Submit đáp án (Bước 3) ────────────────────────────────────────
// POST /api/v2/submit/{evaluationID}?session=<sessionID>
// format KIS  : { answerSets: [{ answers: [{ mediaItemName, start, end }] }] }
// format QA   : { answerSets: [{ answers: [{ text: "QA-<answer>-<vid>-<ms>" }] }] }
// format TRAKE: { answerSets: [{ answers: [{ text: "TR-<vid>-<f1>,<f2>,..." }] }] }
export const dresSubmitAnswer = (evaluationId, sessionId, body) =>
  dresRequest('post', `/api/v2/submit/${evaluationId}?session=${sessionId}`, { data: body })

// Legacy alias — giữ lại cho tương thích (sử dụng dresSubmitAnswer thay thế)
export const submitAnswer = (body, evaluationId, sessionId) => {
  if (evaluationId && sessionId) {
    return dresSubmitAnswer(evaluationId, sessionId, body)
  }
  return Promise.reject(new Error('Chưa đăng nhập DRES. Vui lòng đăng nhập trước khi nộp bài!'))
}
