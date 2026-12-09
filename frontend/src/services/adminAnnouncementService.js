import apiClient from '../api/axios'

const BASE = '/admin/announcements'

/**
 * Admin › Thông báo (bản tin gửi tới học viên / giáo viên).
 * Item: { id, title, content, audience: ALL|EXPERT|STUDENT, type: system|update|event,
 *         status: draft|sent, recipient_count, read_count, created_by_name, sent_at, created_at, updated_at }
 */
export const adminAnnouncementService = {
  async list({ q = '', status = '', audience = '', skip = 0, limit = 10 } = {}) {
    const params = { skip, limit }
    if (q.trim()) params.q = q.trim()
    if (status) params.status = status
    if (audience) params.audience = audience
    const response = await apiClient.get(BASE, { params })
    return { items: response.data || [], pagination: response.pagination || { skip, limit, total: 0 } }
  },
  async audienceCount(audience) {
    const response = await apiClient.get(`${BASE}/audience-count`, { params: { audience } })
    return response.data?.count ?? 0
  },
  async create(payload) {
    return (await apiClient.post(BASE, payload)).data
  },
  async update(id, payload) {
    return (await apiClient.patch(`${BASE}/${id}`, payload)).data
  },
  async remove(id) {
    await apiClient.delete(`${BASE}/${id}`)
  },
  async send(id) {
    return (await apiClient.post(`${BASE}/${id}/send`)).data
  },
  async recall(id) {
    return (await apiClient.post(`${BASE}/${id}/recall`)).data
  },
}

export const AUDIENCE_OPTIONS = [
  { value: 'ALL', label: 'Tất cả người dùng', short: 'Tất cả', unit: 'người' },
  { value: 'STUDENT', label: 'Học viên', short: 'Học viên', unit: 'học viên' },
  { value: 'EXPERT', label: 'Giáo viên', short: 'Giáo viên', unit: 'giáo viên' },
]

export const TYPE_OPTIONS = [
  { value: 'system', label: 'Hệ thống' },
  { value: 'update', label: 'Cập nhật' },
  { value: 'event', label: 'Sự kiện' },
]
