import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'
import { systemStatusStore } from '../stores/systemStatusStore'

/**
 * Admin › Cấu hình hệ thống & Phân quyền chức năng.
 *   GET /admin/settings → { maintenance, features, catalog, updated_at, updated_by }
 *   PUT /admin/settings  — cập nhật từng phần: { maintenance?: {...}, features?: { key: { state, message } } }
 */
export const adminSettingsService = {
  async get() {
    return (await apiClient.get(API_ENDPOINTS.ADMIN_SETTINGS))?.data
  },

  async update(payload) {
    const data = (await apiClient.put(API_ENDPOINTS.ADMIN_SETTINGS, payload))?.data
    void systemStatusStore.load({ force: true })
    return data
  },
}

/** ISO UTC → giá trị cho <input type="datetime-local"> (giờ máy người dùng). */
export function isoToLocalInput(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const pad = (number) => String(number).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

/** Giá trị <input type="datetime-local"> → ISO UTC (null nếu trống). */
export function localInputToIso(value) {
  if (!value) return null
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? null : date.toISOString()
}
