import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'
import { typeFromApi } from '../data/learningResourceMock'

const STATUS_FROM_API = { UNUSED: 'unused', IN_USE: 'in_use', REJECTED: 'rejected' }
export const STATUS_TO_API = { unused: 'UNUSED', in_use: 'IN_USE', rejected: 'REJECTED' }

// Chuyển học liệu từ API sang dạng giao diện đang dùng (ResourceCard / ResourceThumb)
export function mapResource(item) {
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
    usages: item.usages || [],
    target: null,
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
    const response = await apiClient.get(API_ENDPOINTS.EXPERT_LEARNING_RESOURCES, { params })
    return { items: (response?.data || []).map(mapResource), pagination: response?.pagination || null }
  },

  // → { DOCUMENT: n, SPREADSHEET: n, ... }
  async summary() {
    const response = await apiClient.get(`${API_ENDPOINTS.EXPERT_LEARNING_RESOURCES}/summary`)
    return Object.fromEntries((response?.data || []).map((row) => [row.resource_type, row.count]))
  },

  async create({ name, resourceType, file }) {
    const formData = new FormData()
    formData.append('name', name)
    formData.append('resource_type', resourceType)
    formData.append('file', file)
    const response = await apiClient.post(API_ENDPOINTS.EXPERT_LEARNING_RESOURCES, formData)
    return mapResource(response.data)
  },
}
