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
