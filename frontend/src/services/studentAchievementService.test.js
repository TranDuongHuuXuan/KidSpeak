import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../api/axios', () => ({ default: { get: vi.fn() } }))
vi.mock('./studentTopicService', () => ({ getStudentLearningPaths: vi.fn(), getStudentLearningPath: vi.fn() }))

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

  it('does not call missing backend endpoints and reports them unavailable', async () => {
    expect(Object.values(BACKEND_READY).every((ready) => ready === false)).toBe(true)
    const results = await Promise.all([
      studentAchievementService.getSummary(),
      studentAchievementService.getBadges(),
      studentAchievementService.getActivity(),
      studentAchievementService.getPronunciationProgress(7),
    ])
    expect(results.every((r) => r.available === false && r.data === null)).toBe(true)
    expect(apiClient.get).not.toHaveBeenCalled()
  })
})
