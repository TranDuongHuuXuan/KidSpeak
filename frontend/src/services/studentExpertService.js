import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'

/**
 * Đăng ký giáo viên học tập (role STUDENT).
 *
 * Hợp đồng giao diện ↔ API (backend: app/controller/student_expert_controller.py).
 * Không có dữ liệu giả: khi API lỗi, các hàm ném lỗi và giao diện hiện trạng thái tương ứng.
 *
 * Quy ước dữ liệu — mọi trường "tuỳ chọn" (?) nếu backend không trả thì giao diện ẨN, không bịa:
 *
 * Expert (danh sách):
 *   { id, full_name, avatar_url?, specialty?, bio?, is_active,
 *     category_count?, lesson_count?, student_count?, rating_average (null = chưa có), rating_count,
 *     enrollment_status: 'NONE' | 'ENROLLED' | 'CANCELLED', can_reenroll? }
 *
 * Expert (chi tiết) = Expert + { categories: Category[] }
 *   Category: { id, name, description?, image?, lesson_count? }
 *
 * Lesson (theo danh mục — chỉ bài đã duyệt & đang hoạt động):
 *   { id, title, description?, image?, level?, vocabulary_count? }
 *
 * Lesson preview = Lesson + { vocabularies: [{ id, word, pronunciation?, image_url? }] }
 *   (chỉ từ vựng đã duyệt; backend trả 403/404 nếu bài riêng tư hoặc chưa duyệt)
 */
const BASE = API_ENDPOINTS.STUDENT_EXPERTS
const data = (response) => response?.data

export const ENROLLMENT = Object.freeze({
  NONE: 'NONE',
  ENROLLED: 'ENROLLED',
  CANCELLED: 'CANCELLED',
})

/** Lỗi do backend chưa có endpoint (404 route / 405) — giao diện hiện "chưa kết nối máy chủ". */
export function isEndpointMissing(error) {
  const status = error?.status
  const detail = String(error?.data?.detail || '')
  return status === 405 || (status === 404 && /^not found$/i.test(detail))
}

export const studentExpertService = {
  /** GET /student/experts?search=&min_rating=&skip=&limit= → { data: Expert[], pagination } */
  async list({ search = '', minRating = null, skip = 0, limit = 12 } = {}) {
    const params = { skip, limit }
    if (search.trim()) params.search = search.trim()
    if (minRating) params.min_rating = minRating
    return apiClient.get(BASE, { params })
  },

  /** GET /student/experts/{expertId} → Expert + categories */
  async get(expertId) {
    return data(await apiClient.get(`${BASE}/${expertId}`))
  },

  /** GET /student/experts/{expertId}/categories/{categoryId}/lessons → Lesson[] */
  async listCategoryLessons(expertId, categoryId) {
    return data(await apiClient.get(`${BASE}/${expertId}/categories/${categoryId}/lessons`))
  },

  /** GET /student/experts/{expertId}/lessons/{lessonId} → Lesson preview (403/404 nếu không được xem) */
  async getLessonPreview(expertId, lessonId) {
    return data(await apiClient.get(`${BASE}/${expertId}/lessons/${lessonId}`, { silentForbidden: true }))
  },

  /**
   * POST /student/experts/{expertId}/enroll → { enrollment_status: 'ENROLLED' }
   * Tham gia ngay: backend tạo liên kết student_teachers (idempotent — gọi lại không tạo trùng).
   */
  async enroll(expertId) {
    return data(await apiClient.post(`${BASE}/${expertId}/enroll`))
  },

  /**
   * GET /student/experts/{expertId}/reviews?skip=&limit=
   * → { summary: { average|null, total, distribution }, can_review, my_review|null, items: Review[], pagination }
   */
  async getReviews(expertId, { skip = 0, limit = 10 } = {}) {
    return data(await apiClient.get(`${BASE}/${expertId}/reviews`, { params: { skip, limit } }))
  },

  /** PUT /student/experts/{expertId}/reviews/me { rating, comment } → { review, created, summary } */
  async saveMyReview(expertId, { rating, comment }) {
    return data(await apiClient.put(`${BASE}/${expertId}/reviews/me`, { rating, comment: comment || null }))
  },

  /** DELETE /student/experts/{expertId}/reviews/me → { summary } */
  async deleteMyReview(expertId) {
    return data(await apiClient.delete(`${BASE}/${expertId}/reviews/me`))
  },
}
