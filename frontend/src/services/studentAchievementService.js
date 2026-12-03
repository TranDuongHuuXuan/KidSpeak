import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'
import { getStudentLearningPath, getStudentLearningPaths } from './studentTopicService'

/**
 * Trang "Thành tích" của học viên.
 *
 * Dữ liệu THẬT đang có (tính từ API sẵn có):
 *   - Bài học hoàn thành, tiến độ theo chủ đề ← /student/learning-paths (+ chi tiết) và /student/lessons.
 *
 * Dữ liệu CHƯA CÓ API (backend chưa triển khai) — KHÔNG gọi mạng, KHÔNG giả lập; giao diện hiện empty state.
 * Khi backend làm xong, đổi cờ tương ứng trong BACKEND_READY thành true. Hợp đồng dữ liệu dự kiến:
 *
 *   GET /student/achievements/summary
 *     → { practiced_words, streak_days, badges_earned }
 *   GET /student/achievements/pronunciation?days=7|30|90
 *     → { average_score, good_words, needs_practice_words, points: [{ date: 'YYYY-MM-DD', average_score }] }
 *   GET /student/achievements/badges
 *     → [{ id, icon, name, description, earned, earned_at?, progress?: 0..1 }]
 *   GET /student/achievements/activity?days=84
 *     → [{ date: 'YYYY-MM-DD', practice_count, lessons_completed }]
 */
export const BACKEND_READY = Object.freeze({
  summary: false,
  pronunciation: false,
  badges: false,
  activity: false,
})

const BASE = '/student/achievements'
const unavailable = () => ({ available: false, data: null })
const available = (data) => ({ available: true, data })

async function fetchIfReady(flag, request) {
  if (!BACKEND_READY[flag]) return unavailable()
  return available((await request())?.data)
}

export const studentAchievementService = {
  getSummary() {
    return fetchIfReady('summary', () => apiClient.get(`${BASE}/summary`))
  },
  getPronunciationProgress(days) {
    return fetchIfReady('pronunciation', () => apiClient.get(`${BASE}/pronunciation`, { params: { days } }))
  },
  getBadges() {
    return fetchIfReady('badges', () => apiClient.get(`${BASE}/badges`))
  },
  getActivity(days = 84) {
    return fetchIfReady('activity', () => apiClient.get(`${BASE}/activity`, { params: { days } }))
  },

  /**
   * Tiến độ học tập THẬT từ lộ trình của học viên.
   * - Gom mọi bài (chủ đề) trong các lộ trình học viên đang mở (bỏ cấp khóa / bỏ qua).
   * - Một bài nằm ở nhiều lộ trình chỉ tính một lần (tiến độ lưu theo bài).
   * - Chỉ tính bài có trong /student/lessons (đã duyệt & đang hoạt động) — đúng quyền truy cập.
   * → { completedLessons, totalLessons, categories: [{ key, name, completed, total, pathId }] }
   */
  async getLearningProgress() {
    const overview = await getStudentLearningPaths()
    const pathIds = new Set()
    for (const expert of overview?.experts || []) {
      for (const level of expert.levels || []) {
        if (level.path_id && !['LOCKED', 'SKIPPED'].includes(level.status)) pathIds.add(level.path_id)
      }
      for (const path of expert.personal_paths || []) pathIds.add(path.path_id)
    }

    const details = await Promise.all([...pathIds].map((id) => getStudentLearningPath(id).catch(() => null)))
    const lessonsById = new Map() // lesson_id → { status, pathId }
    for (const detail of details.filter(Boolean)) {
      for (const topic of [...(detail.main_topics || []), ...(detail.extra_topics || [])]) {
        const current = lessonsById.get(topic.lesson_id)
        const completed = topic.status === 'COMPLETED' || current?.completed
        lessonsById.set(topic.lesson_id, { completed, pathId: current?.pathId ?? detail.path_id })
      }
    }

    const catalog = await fetchPublishedLessons()
    const categories = new Map()
    let completedLessons = 0
    for (const [lessonId, info] of lessonsById) {
      const lesson = catalog.get(lessonId)
      if (!lesson) continue // bài không còn công khai → không tính
      if (info.completed) completedLessons += 1
      const key = lesson.category_id ?? `none-${lesson.category_name || ''}`
      const row = categories.get(key) || { key, name: lesson.category_name || 'Chủ đề khác', completed: 0, total: 0, pathId: info.pathId }
      row.total += 1
      if (info.completed) row.completed += 1
      categories.set(key, row)
    }
    return {
      completedLessons,
      totalLessons: [...lessonsById.keys()].filter((id) => catalog.has(id)).length,
      categories: [...categories.values()].sort((a, b) => a.name.localeCompare(b.name, 'vi')),
    }
  },
}

/** Mọi bài đã duyệt & đang hoạt động (GET /student/lessons, tối đa 100 / trang). */
async function fetchPublishedLessons() {
  const lessons = new Map()
  let skip = 0
  for (let page = 0; page < 20; page += 1) {
    const response = await apiClient.get(API_ENDPOINTS.STUDENT_LESSONS, { params: { skip, limit: 100 } })
    for (const lesson of response?.data || []) lessons.set(lesson.id, lesson)
    if (!response?.pagination?.has_next) break
    skip += 100
  }
  return lessons
}
