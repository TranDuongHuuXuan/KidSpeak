import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'
import { STATUS_FROM_API, STATUS_TO_API, typeFromApi } from '../components/resources/resourceConfig'

const BASE = API_ENDPOINTS.EXPERT_LEARNING_RESOURCES

// Chuyển học liệu từ API sang dạng giao diện (ResourceCard / ResourceThumb)
export function mapResource(item) {
  const usages = item.usages || []
  return {
    id: item.id,
    name: item.name,
    type: typeFromApi(item.resource_type),
    apiType: item.resource_type,
    mimeType: item.mime_type,
    size: item.file_size,
    createdAt: item.created_at,
    status: STATUS_FROM_API[item.status] || 'unused',
    rejectReason: item.reject_reason || '',
    url: item.url || '',
    usages,
    latestUsage: usages[0] || null, // backend sắp xếp: mới gửi duyệt trước
  }
}

export const learningResourceService = {
  // → { items, pagination }
  async list({ resourceType, status, categoryId, lessonId, search, skip = 0, limit = 12 } = {}) {
    const params = { skip, limit }
    if (resourceType) params.resource_type = resourceType
    if (status) params.status = STATUS_TO_API[status] || status
    if (categoryId) params.category_id = categoryId
    if (lessonId) params.lesson_id = lessonId
    if (search) params.search = search
    const response = await apiClient.get(BASE, { params })
    return { items: (response?.data || []).map(mapResource), pagination: response?.pagination || null }
  },

  // → { DOCUMENT: n, SPREADSHEET: n, ... }
  async summary() {
    const response = await apiClient.get(`${BASE}/summary`)
    return Object.fromEntries((response?.data || []).map((row) => [row.resource_type, row.count]))
  },

  async create({ name, resourceType, file }) {
    const formData = new FormData()
    formData.append('name', name)
    formData.append('resource_type', resourceType)
    formData.append('file', file)
    const response = await apiClient.post(BASE, formData)
    return mapResource(response.data)
  },

  // Đổi tên và/hoặc thay file → { item, message } (message báo nếu phải duyệt lại)
  async update(resourceId, { name, file } = {}) {
    const formData = new FormData()
    if (name !== undefined && name !== null) formData.append('name', name)
    if (file) formData.append('file', file)
    const response = await apiClient.patch(`${BASE}/${resourceId}`, formData)
    return { item: mapResource(response.data), message: response.message || '' }
  },

  // Xóa học liệu (kèm các lần đính kèm) và file trên MinIO
  async remove(resourceId) {
    await apiClient.delete(`${BASE}/${resourceId}`)
  },

  // Từ vựng trong chủ đề (lessonId: chỉ một bài học) → [{ id, word, pronunciation, lesson_id, lesson_title }]
  async vocabularyOptions(categoryId, search = '', lessonId = null) {
    const params = {}
    if (search) params.search = search
    if (lessonId) params.lesson_id = lessonId
    const response = await apiClient.get(`${BASE}/categories/${categoryId}/vocabularies`, { params })
    return response?.data || []
  },

  // Đính kèm vào chủ đề (CATEGORY), bài học (LESSON) hoặc từ vựng (VOCABULARY) → tạo yêu cầu duyệt
  async attach(resourceId, { targetType, targetId }) {
    const response = await apiClient.post(`${BASE}/${resourceId}/attachments`, {
      target_type: targetType,
      target_id: targetId,
    })
    return mapResource(response.data)
  },

  async resubmit(usageId) {
    const response = await apiClient.post(`${BASE}/attachments/${usageId}/resubmit`)
    return mapResource(response.data)
  },
}
