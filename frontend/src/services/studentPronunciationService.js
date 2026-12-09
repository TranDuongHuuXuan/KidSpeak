import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'
import { toUtcIso } from './studentTopicService'

const BASE = API_ENDPOINTS.STUDENT_PRONUNCIATION
// Chấm bằng wav2vec2 trên CPU: lượt đầu sau khi bật AI service có thể mất vài chục giây.
const SCORING_TIMEOUT_MS = 120000

export const EMPTY_PRACTICE_STATS = Object.freeze({
  attempts: 0, bestScore: null, latestScore: null, completed: false, history: [],
})

function mapStats(stats) {
  if (!stats) return { ...EMPTY_PRACTICE_STATS, history: [] }
  return {
    attempts: stats.attempts || 0,
    bestScore: stats.best_score ?? null,
    latestScore: stats.latest_score ?? null,
    completed: Boolean(stats.completed),
    history: (stats.history || []).map((item) => ({
      score: item.score,
      label: item.label,
      practicedAt: toUtcIso(item.practiced_at),
    })),
  }
}

function recordingFileName(blob) {
  const type = blob?.type || ''
  if (type.includes('ogg')) return 'recording.ogg'
  if (type.includes('mp4') || type.includes('m4a') || type.includes('aac')) return 'recording.m4a'
  if (type.includes('wav')) return 'recording.wav'
  return 'recording.webm'
}

/**
 * Gửi bản ghi âm để AI chấm (âm đầu, vần, thanh điệu). Backend lưu lượt luyện và cập nhật
 * tiến độ chủ đề / lộ trình. Bản ghi không được lưu lại sau khi chấm.
 */
export async function scorePronunciation(vocabularyId, blob) {
  if (!blob?.size) throw new Error('Con hãy ghi âm trước khi chấm điểm nhé.')
  const form = new FormData()
  form.append('file', blob, recordingFileName(blob))
  const response = await apiClient.post(`${BASE}/${vocabularyId}/score`, form, { timeout: SCORING_TIMEOUT_MS })
  const data = response.data
  return { ...data, retryGuide: data.retry_guide, stats: mapStats(data.stats) }
}

/** Thống kê các lượt luyện của học sinh trên một từ (lấy từ hệ thống, không còn lưu trình duyệt). */
export async function getPracticeStatistics(vocabularyId) {
  const response = await apiClient.get(`${BASE}/${vocabularyId}/stats`)
  return mapStats(response.data)
}
