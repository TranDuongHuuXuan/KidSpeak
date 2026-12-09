import apiClient from '../api/axios'

const ADMIN_SUMMARY_ENDPOINT = '/admin/summary'

/**
 * Dữ liệu trang "Tổng hợp" của Admin (GET /admin/summary).
 * Trả về: { stats, moderation, attention: { items, total }, activities, generated_at }
 * Thời gian từ Backend là UTC (ISO, hậu tố "Z") — dùng formatVietnamTime để hiển thị.
 */
export async function fetchAdminDashboard({ attentionLimit = 20, activityLimit = 15 } = {}) {
  const response = await apiClient.get(ADMIN_SUMMARY_ENDPOINT, {
    params: { attention_limit: attentionLimit, activity_limit: activityLimit },
  })
  return response.data
}

const vietnamTimeFormatter = new Intl.DateTimeFormat('vi-VN', {
  timeZone: 'Asia/Ho_Chi_Minh',
  hour: '2-digit',
  minute: '2-digit',
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
})

/** Đổi chuỗi thời gian UTC sang giờ Việt Nam (UTC+7). Chuỗi không có múi giờ được coi là UTC. */
export function formatVietnamTime(value) {
  if (!value) return ''
  const hasZone = /([zZ]|[+-]\d{2}:?\d{2})$/.test(value)
  const date = new Date(hasZone ? value : `${value}Z`)
  return Number.isNaN(date.getTime()) ? '' : vietnamTimeFormatter.format(date)
}

/**
 * Số việc đang chờ Admin xử lý (chuông trên header) — GET /admin/summary/pending.
 * Trả về: { pending_lessons, lessons_with_pending_vocabularies, pending_resource_requests,
 *           pending_upgrade_requests, failed_audio_vocabularies, total }
 */
export async function fetchAdminPendingCounts() {
  const response = await apiClient.get(`${ADMIN_SUMMARY_ENDPOINT}/pending`)
  return response.data
}
