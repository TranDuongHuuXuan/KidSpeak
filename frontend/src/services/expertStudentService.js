import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'

export const expertStudentService = {
  // Học viên đang được phân công cho Expert đăng nhập → { data, pagination }
  async list({ skip = 0, limit = 10 } = {}) {
    return apiClient.get(API_ENDPOINTS.EXPERT_STUDENTS, { params: { skip, limit } })
  },
  // Một học viên đang được phân công → object học viên
  async get(studentId) {
    return (await apiClient.get(`${API_ENDPOINTS.EXPERT_STUDENTS}/${studentId}`))?.data
  },
}
