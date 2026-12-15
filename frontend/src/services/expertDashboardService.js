import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'

export const expertDashboardService = {
  /** GET /expert/dashboard → { category_count, lesson_count, vocabulary_count, approved_vocabulary_count, recent_categories } */
  async overview() {
    const response = await apiClient.get(API_ENDPOINTS.EXPERT_DASHBOARD)
    return response?.data
  },
}
