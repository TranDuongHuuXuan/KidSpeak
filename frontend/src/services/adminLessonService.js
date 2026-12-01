import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'

export const adminLessonService = {
  async listPending({ skip = 0, limit = 20, status = 'pending', email = '' } = {}) {
    const params = { skip, limit, status }
    if (email && email.trim()) params.email = email.trim()
    return apiClient.get(API_ENDPOINTS.ADMIN_LESSONS, { params })
  },

  async pendingCount() {
    return apiClient.get(`${API_ENDPOINTS.ADMIN_LESSONS}/pending-count`)
  },

  async getDetail(lessonId) {
    return apiClient.get(`${API_ENDPOINTS.ADMIN_LESSONS}/${lessonId}`)
  },

  async approveLesson(lessonId) {
    return apiClient.post(`${API_ENDPOINTS.ADMIN_LESSONS}/${lessonId}/approve`)
  },

  async rejectLesson(lessonId, reason) {
    return apiClient.post(`${API_ENDPOINTS.ADMIN_LESSONS}/${lessonId}/reject`, { reason })
  },

  async retryAudio(lessonId) {
    return apiClient.post(`${API_ENDPOINTS.ADMIN_LESSONS}/${lessonId}/retry-audio`)
  },

  // audioType: 'spelling' | 'normal' | undefined (mọi audio chưa sẵn sàng)
  async retryVocabularyAudio(lessonId, vocabId, audioType) {
    const params = audioType ? { audio_type: audioType } : undefined
    return apiClient.post(`${API_ENDPOINTS.ADMIN_LESSONS}/${lessonId}/vocabularies/${vocabId}/retry-audio`, null, { params })
  },

  // ── Vocabulary approval ────────────────────────────────────────────────────

  async approveVocabulary(lessonId, vocabId) {
    return apiClient.post(`${API_ENDPOINTS.ADMIN_LESSONS}/${lessonId}/vocabularies/${vocabId}/approve`)
  },

  async rejectVocabulary(lessonId, vocabId, reason) {
    return apiClient.post(`${API_ENDPOINTS.ADMIN_LESSONS}/${lessonId}/vocabularies/${vocabId}/reject`, { reason })
  },
}
