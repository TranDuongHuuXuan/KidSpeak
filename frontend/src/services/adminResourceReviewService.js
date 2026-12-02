import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'
import { STATUS_FROM_API, STATUS_TO_API, typeFromApi } from '../components/resources/resourceConfig'

const BASE = API_ENDPOINTS.ADMIN_RESOURCE_REQUESTS

// Yêu cầu đính kèm từ API → dạng giao diện (dùng được với ResourceThumb)
export function mapRequest(item) {
  return {
    ...item,
    status: STATUS_FROM_API[item.status] || 'pending',
    type: typeFromApi(item.resource.resource_type),
    name: item.resource.name,
    url: item.resource.url || '',
  }
}

export const adminResourceReviewService = {
  // → { items, pagination }; yêu cầu chờ duyệt luôn đứng đầu
  async list({ expertName, expertEmail, status, resourceType, skip = 0, limit = 12 } = {}) {
    const params = { skip, limit }
    if (expertName) params.expert_name = expertName
    if (expertEmail) params.expert_email = expertEmail
    if (status) params.status = STATUS_TO_API[status] || status
    if (resourceType) params.resource_type = resourceType
    const response = await apiClient.get(BASE, { params })
    return { items: (response?.data || []).map(mapRequest), pagination: response?.pagination || null }
  },

  async pendingCount() {
    const response = await apiClient.get(`${BASE}/pending-count`)
    return response?.data?.count ?? 0
  },

  async approve(id) {
    const response = await apiClient.post(`${BASE}/${id}/approve`)
    return mapRequest(response.data)
  },

  async reject(id, reason) {
    const response = await apiClient.post(`${BASE}/${id}/reject`, { reason })
    return mapRequest(response.data)
  },
}
