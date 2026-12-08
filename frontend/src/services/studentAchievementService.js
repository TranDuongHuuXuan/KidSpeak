import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'
import { fetchPublishedLessons, getStudentLearningPath, getStudentLearningPaths } from './studentTopicService'

export { fetchPublishedLessons }

/**
 * Trang "Thành tích" của học viên.
 *
 * Dữ liệu THẬT đang có (tính từ API sẵn có):
 *   - Bài học hoàn thành, tiến độ theo chủ đề ← /student/learning-paths (+ chi tiết) và /student/lessons.
 *
 * Đã có API (BACKEND_READY = true):
 *   GET /student/achievements/summary
 *     → { practiced_words, streak_days, longest_streak, studied_today, last_practice_date, badges_earned, badges_total }
 *   GET /student/achievements/badges
 *     → [{ id, icon, name, description, earned, earned_at, current, target, progress: 0..1 }]
 *   GET /student/achievements/activity?days=84
 *     → [{ date: 'YYYY-MM-DD', practice_count, lessons_completed }]
 *   GET /student/achievements/weekly-goal
 *     → { week_start, week_end, unit: 'words', target, completed, remaining, progress, achieved, practice_count, lessons_completed, days: [{ date, studied }] }
 *   GET /student/achievements/recent?limit=10
 *     → [{ id, vocabulary_id, word, lesson_id, lesson_title, score, passed, practiced_at }]
 *   GET /student/achievements/pronunciation?days=7|30|90
 *     → { average_score, practiced_words, good_words, needs_practice_words, attempts,
 *         component_scores: { initial, final, tone }, points: [{ date: 'YYYY-MM-DD', average_score, attempts }] }
 *
 * Tắt một cờ trong BACKEND_READY → service KHÔNG gọi mạng và giao diện hiện trạng thái trống.
 */
export const BACKEND_READY = Object.freeze({
  summary: true,
  pronunciation: true,
  badges: true,
  activity: true,
  weeklyGoal: true,
  recent: true,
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
  getWeeklyGoal() {
    return fetchIfReady('weeklyGoal', () => apiClient.get(`${BASE}/weekly-goal`))
  },
  getRecentPractices(limit = 10) {
    return fetchIfReady('recent', () => apiClient.get(`${BASE}/recent`, { params: { limit } }))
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
