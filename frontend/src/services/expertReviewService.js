import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'

const data = (response) => response?.data

/** Giảng viên xem đánh giá của học viên về mình (chỉ đánh giá đang hiển thị). */
export const expertReviewService = {
  /** GET /expert/reviews?skip=&limit= → { summary, items, pagination } */
  async list({ skip = 0, limit = 20 } = {}) {
    return data(await apiClient.get(API_ENDPOINTS.EXPERT_REVIEWS, { params: { skip, limit } }))
  },
}

/** Admin kiểm duyệt đánh giá giảng viên. */
export const adminExpertReviewService = {
  /** GET /admin/expert-reviews?status=&rating=&search=&skip=&limit= → { items, pagination, totals } */
  async list({ status = 'all', rating = '', search = '', skip = 0, limit = 20 } = {}) {
    const params = { status, skip, limit }
    if (rating) params.rating = rating
    if (search.trim()) params.search = search.trim()
    return data(await apiClient.get(API_ENDPOINTS.ADMIN_EXPERT_REVIEWS, { params }))
  },

  /** PATCH /admin/expert-reviews/{id}/visibility { is_hidden, reason } → review */
  async setHidden(reviewId, hidden, reason = '') {
    return data(await apiClient.patch(`${API_ENDPOINTS.ADMIN_EXPERT_REVIEWS}/${reviewId}/visibility`, {
      is_hidden: hidden,
      reason: reason.trim() || null,
    }))
  },

  /** DELETE /admin/expert-reviews/{id} */
  async remove(reviewId) {
    return apiClient.delete(`${API_ENDPOINTS.ADMIN_EXPERT_REVIEWS}/${reviewId}`)
  },
}
