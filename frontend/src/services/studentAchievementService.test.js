import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../api/axios', () => ({ default: { get: vi.fn() } }))
vi.mock('./studentTopicService', async (importOriginal) => ({
  ...(await importOriginal()),
  getStudentLearningPaths: vi.fn(),
  getStudentLearningPath: vi.fn(),
}))

const apiClient = (await import('../api/axios')).default
const { getStudentLearningPaths, getStudentLearningPath } = await import('./studentTopicService')
const { studentAchievementService, BACKEND_READY } = await import('./studentAchievementService')

describe('studentAchievementService', () => {
  beforeEach(() => vi.clearAllMocks())

  it('computes real lesson progress per category, deduplicated and limited to published lessons', async () => {
    getStudentLearningPaths.mockResolvedValue({
      experts: [{
        levels: [
          { level: 'BASIC', path_id: 1, status: 'IN_PROGRESS' },
          { level: 'INTERMEDIATE', path_id: 2, status: 'LOCKED' },
        ],
        personal_paths: [{ path_id: 3 }],
      }],
    })
    getStudentLearningPath.mockImplementation(async (id) => ({
      1: { path_id: 1, main_topics: [{ lesson_id: 10, status: 'COMPLETED' }, { lesson_id: 11, status: 'IN_PROGRESS' }], extra_topics: [{ lesson_id: 99, status: 'COMPLETED' }] },
      3: { path_id: 3, main_topics: [{ lesson_id: 10, status: 'COMPLETED' }, { lesson_id: 12, status: 'LOCKED' }], extra_topics: [] },
    })[id])
    apiClient.get.mockResolvedValue({
      data: [
        { id: 10, category_id: 1, category_name: 'Động vật' },
        { id: 11, category_id: 1, category_name: 'Động vật' },
        { id: 12, category_id: 2, category_name: 'Màu sắc' },
        // 99 không có ở đây → chưa duyệt / không công khai → không tính
      ],
      pagination: { has_next: false },
    })
    const result = await studentAchievementService.getLearningProgress()
    expect(getStudentLearningPath).not.toHaveBeenCalledWith(2) // cấp khóa không tải
    expect(result.completedLessons).toBe(1) // bài 10 ở 2 lộ trình chỉ tính 1 lần
    expect(result.totalLessons).toBe(3)
    expect(result.categories.map((c) => [c.name, c.completed, c.total])).toEqual([
      ['Động vật', 1, 2],
      ['Màu sắc', 0, 1],
    ])
  })

  it('loads summary and badges from the backend', async () => {
    expect(BACKEND_READY.summary && BACKEND_READY.badges).toBe(true)
    apiClient.get.mockImplementation(async (url) => ({ data: url.endsWith('/summary') ? { streak_days: 3 } : [{ id: 'streak-3', earned: true }] }))
    const [summary, badges] = await Promise.all([studentAchievementService.getSummary(), studentAchievementService.getBadges()])
    expect(apiClient.get).toHaveBeenCalledWith('/student/achievements/summary')
    expect(apiClient.get).toHaveBeenCalledWith('/student/achievements/badges')
    expect(summary).toEqual({ available: true, data: { streak_days: 3 } })
    expect(badges).toEqual({ available: true, data: [{ id: 'streak-3', earned: true }] })
  })

  it('loads weekly goal, recent practices and activity from the backend', async () => {
    apiClient.get.mockResolvedValue({ data: [] })
    await studentAchievementService.getWeeklyGoal()
    await studentAchievementService.getRecentPractices(5)
    await studentAchievementService.getActivity(30)
    expect(apiClient.get).toHaveBeenCalledWith('/student/achievements/weekly-goal')
    expect(apiClient.get).toHaveBeenCalledWith('/student/achievements/recent', { params: { limit: 5 } })
    expect(apiClient.get).toHaveBeenCalledWith('/student/achievements/activity', { params: { days: 30 } })
  })

  it('loads pronunciation progress for the selected range', async () => {
    expect(Object.values(BACKEND_READY).every(Boolean)).toBe(true)
    apiClient.get.mockResolvedValue({ data: { average_score: 82, points: [{ date: '2026-12-08', average_score: 82 }] } })
    const result = await studentAchievementService.getPronunciationProgress(30)
    expect(apiClient.get).toHaveBeenCalledWith('/student/achievements/pronunciation', { params: { days: 30 } })
    expect(result).toEqual({ available: true, data: { average_score: 82, points: [{ date: '2026-12-08', average_score: 82 }] } })
  })
})
