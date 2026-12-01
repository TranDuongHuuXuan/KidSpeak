import apiClient from '../api/axios'

const ADMIN_ROOT = '/admin/expert-messages'
const EXPERT_ROOT = '/expert/admin-messages'

export const adminExpertMessagingService = {
  async listExperts(params = {}) {
    const response = await apiClient.get(`${ADMIN_ROOT}/experts`, { params })
    return response?.data
  },
  async getAdminMessages(expertId, params = {}) {
    const response = await apiClient.get(`${ADMIN_ROOT}/experts/${expertId}/messages`, { params })
    return response?.data
  },
  async sendAdminMessage(expertId, content) {
    const response = await apiClient.post(`${ADMIN_ROOT}/experts/${expertId}/messages`, { content })
    return response?.data
  },
  async markAdminRead(expertId) {
    const response = await apiClient.patch(`${ADMIN_ROOT}/experts/${expertId}/read`)
    return response?.data
  },
  async listExpertAdminConversations() {
    const response = await apiClient.get(EXPERT_ROOT)
    return response?.data || []
  },
  async getExpertMessages(adminId, params = {}) {
    const response = await apiClient.get(`${EXPERT_ROOT}/${adminId}/messages`, { params })
    return response?.data
  },
  async sendExpertMessage(adminId, content) {
    const response = await apiClient.post(`${EXPERT_ROOT}/${adminId}/messages`, { content })
    return response?.data
  },
  async markExpertRead(adminId) {
    const response = await apiClient.patch(`${EXPERT_ROOT}/${adminId}/read`)
    return response?.data
  },
}
