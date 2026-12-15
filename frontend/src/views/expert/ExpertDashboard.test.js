import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'
import { ref } from 'vue'

const push = vi.fn()
vi.mock('vue-router', () => ({ useRouter: () => ({ push }) }))
vi.mock('../../stores/chatStore', () => ({ useChatStore: () => ({ unreadTotal: 0 }) }))
vi.mock('../../stores/systemStatusStore', () => ({ systemStatusStore: { load: vi.fn(), feature: () => null } }))
vi.mock('../../composable/useFeatureState', () => ({
  featureStateOf: () => 'active',
  isFeatureActive: () => true,
  featureMessage: () => '',
}))
vi.mock('../../composable/useCurrentAccount', () => ({
  initialsOf: (name) => (name || '').slice(0, 2),
  useCurrentAccount: () => ({ name: ref('Cô Lan') }),
}))
vi.mock('../../services/expertStudentService', () => ({
  expertStudentService: { list: vi.fn().mockResolvedValue({ data: [], pagination: { total: 4 } }) },
}))
vi.mock('../../services/expertLearningPathService', () => ({
  expertLearningPathService: { list: vi.fn().mockResolvedValue([]) },
}))
vi.mock('../../services/expertDashboardService', () => ({ expertDashboardService: { overview: vi.fn() } }))
vi.mock('../../services/notificationService', () => ({ notificationService: { list: vi.fn() } }))

const { expertDashboardService } = await import('../../services/expertDashboardService')
const { notificationService } = await import('../../services/notificationService')
const ExpertDashboard = (await import('./ExpertDashboard.vue')).default

function mountPage() {
  return mount(ExpertDashboard, { global: { stubs: { RouterLink: RouterLinkStub } } })
}

beforeEach(() => vi.clearAllMocks())

describe('ExpertDashboard', () => {
  it('hiển thị số liệu, chủ đề gần đây và thông báo thật', async () => {
    expertDashboardService.overview.mockResolvedValue({
      category_count: 6,
      lesson_count: 14,
      vocabulary_count: 120,
      approved_vocabulary_count: 90,
      recent_categories: [{ id: 3, name: 'Con vật', lesson_count: 2, vocabulary_count: 18, updated_at: new Date().toISOString() }],
    })
    notificationService.list.mockResolvedValue([
      { id: 1, title: 'Bài học đã được duyệt', content: 'Bài “Con mèo” đã duyệt', url: '/expert/lessons', is_read: false, created_at: new Date().toISOString() },
    ])
    const wrapper = mountPage()
    await flushPromises()

    const text = wrapper.text()
    expect(text).toContain('Chào Cô Lan')
    expect(text).toContain('Chủ đề quản lý6')
    expect(text).toContain('14 bài học')
    expect(text).toContain('Từ vựng120')
    expect(text).toContain('90 từ đã duyệt')
    expect(text).toContain('Con vật')
    expect(text).toContain('2 bài học · 18 từ vựng')
    expect(text).toContain('Bài học đã được duyệt')

    const categoryLink = wrapper.findAllComponents(RouterLinkStub).find((link) => link.text().includes('Con vật'))
    expect(categoryLink.props('to')).toEqual({ name: 'ExpertLessons', query: { category_id: 3 } })

    await wrapper.findAll('button').find((button) => button.text().includes('Bài học đã được duyệt')).trigger('click')
    expect(push).toHaveBeenCalledWith('/expert/lessons')
  })

  it('báo trống khi chưa có chủ đề và thông báo', async () => {
    expertDashboardService.overview.mockResolvedValue({ category_count: 0, lesson_count: 0, vocabulary_count: 0, approved_vocabulary_count: 0, recent_categories: [] })
    notificationService.list.mockResolvedValue([])
    const wrapper = mountPage()
    await flushPromises()

    expect(wrapper.text()).toContain('Chưa có chủ đề nào.')
    expect(wrapper.text()).toContain('Chưa có hoạt động nào.')
  })
})
