import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../api/axios', () => ({ default: { post: vi.fn() } }))

const apiClient = (await import('../api/axios')).default
const {
  clearGuestProgress, getGuestLessonProgress, getGuestPracticedCount, getGuestWordProgress,
  importGuestProgressIfAny, recordGuestResult,
} = await import('./guestProgress')

beforeEach(() => {
  localStorage.clear()
  vi.clearAllMocks()
})

describe('guestProgress', () => {
  it('giữ điểm cao nhất và biên nhận tương ứng cho mỗi từ', () => {
    recordGuestResult({ lessonId: 1, vocabularyId: 10, word: 'mèo', overall: 60, receipt: 'r60' })
    recordGuestResult({ lessonId: 1, vocabularyId: 10, word: 'mèo', overall: 90, receipt: 'r90' })
    recordGuestResult({ lessonId: 1, vocabularyId: 10, word: 'mèo', overall: 70, receipt: 'r70' })
    recordGuestResult({ lessonId: 1, vocabularyId: 11, word: 'chó', overall: 50, receipt: 'r50' })

    expect(getGuestWordProgress(10)).toMatchObject({ best: 90, receipt: 'r90', attempts: 3 })
    expect(getGuestLessonProgress(1)).toEqual({ practiced: 2, average: 70 })
    expect(getGuestLessonProgress(2)).toEqual({ practiced: 0, average: null })
    expect(getGuestPracticedCount()).toBe(2)
  })

  it('bỏ qua dữ liệu hỏng trong localStorage', () => {
    localStorage.setItem('kidspeak:guest-progress:v1', '{hỏng')
    expect(getGuestPracticedCount()).toBe(0)
  })

  it('gửi biên nhận lên tài khoản rồi xóa khỏi trình duyệt', async () => {
    recordGuestResult({ lessonId: 1, vocabularyId: 10, word: 'mèo', overall: 90, receipt: 'r90' })
    apiClient.post.mockResolvedValue({ data: { imported: 1, words: ['mèo'] } })

    await expect(importGuestProgressIfAny()).resolves.toEqual({ imported: 1, words: ['mèo'] })
    expect(apiClient.post).toHaveBeenCalledWith('/student/guest-progress/import', { receipts: ['r90'], guest_id: expect.any(String) })
    expect(getGuestPracticedCount()).toBe(0)
    await expect(importGuestProgressIfAny()).resolves.toBeNull()
  })

  it('lỗi mạng thì giữ lại để lần sau thử tiếp', async () => {
    recordGuestResult({ lessonId: 1, vocabularyId: 10, word: 'mèo', overall: 90, receipt: 'r90' })
    apiClient.post.mockRejectedValue(Object.assign(new Error('offline'), { status: null }))
    await expect(importGuestProgressIfAny()).resolves.toBeNull()
    expect(getGuestPracticedCount()).toBe(1)
    clearGuestProgress()
  })
})
