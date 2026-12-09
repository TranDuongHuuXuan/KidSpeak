import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'

/**
 * Admin › Học thử.
 *   GET /admin/guest-learning/lessons      → bài học chọn được làm chủ đề học thử
 *   GET /admin/guest-learning/stats?days=  → { scores, guests, converted, conversion_rate, average_score, daily[], top_topics[] }
 * Cấu hình (chủ đề, số từ, lượt chấm / ngày) lưu qua PUT /admin/settings { guest_learning } (adminSettingsService).
 */
const BASE = API_ENDPOINTS.ADMIN_GUEST_LEARNING

export const GUEST_STATS_PERIODS = Object.freeze([
  { days: 7, label: '7 ngày' },
  { days: 30, label: '30 ngày' },
  { days: 90, label: '90 ngày' },
])

export const adminGuestLearningService = {
  async lessons() {
    return (await apiClient.get(`${BASE}/lessons`))?.data || []
  },

  async stats(days = 30) {
    return (await apiClient.get(`${BASE}/stats`, { params: { days } }))?.data || null
  },
}
