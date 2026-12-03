import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'

vi.mock('../../composable/useCurrentAccount', async () => {
  const { ref } = await import('vue')
  return { useCurrentAccount: () => ({ user: ref({ full_name: 'Trần Bảo Ngọc' }) }) }
})
vi.mock('../../services/studentAchievementService', () => {
  const none = () => Promise.resolve({ available: false, data: null })
  return {
    studentAchievementService: {
      getLearningProgress: vi.fn().mockResolvedValue({
        completedLessons: 2,
        totalLessons: 5,
        categories: [{ key: 1, name: 'Thế giới tự nhiên', completed: 2, total: 5, pathId: 7 }],
      }),
      getSummary: none, getBadges: none, getActivity: none, getPronunciationProgress: none,
    },
  }
})

const View = (await import('./StudentAchievements.vue')).default

describe('StudentAchievements', () => {
  it('shows real lesson progress and empty states (no fake numbers) for missing data', async () => {
    const wrapper = mount(View, { global: { stubs: { RouterLink: RouterLinkStub, StudentResultChart: true } } })
    await flushPromises()
    expect(wrapper.text()).toContain('Thành tích của bé')
    expect(wrapper.text()).toContain('Ngọc ơi')
    expect(wrapper.text()).toContain('2 bài') // bài học hoàn thành — dữ liệu thật
    expect(wrapper.text()).toContain('Thế giới tự nhiên')
    expect(wrapper.text()).toContain('2/5 bài')
    expect(wrapper.findAll('li').filter((li) => li.text().includes('Chưa có dữ liệu'))).toHaveLength(3)
    expect(wrapper.text()).toContain('Chưa có lịch sử luyện phát âm')
    expect(wrapper.text()).toContain('Chưa có huy hiệu nào')
    expect(wrapper.text()).toContain('Chưa có lịch sử học tập')
  })
})
