import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'

export const studentLessonService = {
  async listActive(params = {}) {
    return apiClient.get(API_ENDPOINTS.STUDENT_LESSONS, { params })
  },
}
