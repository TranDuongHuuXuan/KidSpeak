import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'

vi.mock('../../services/adminSettingsService', () => ({ adminSettingsService: { get: vi.fn(), update: vi.fn() } }))
vi.mock('../../services/adminGuestLearningService', async (importOriginal) => {
  const original = await importOriginal()
  return { ...original, adminGuestLearningService: { lessons: vi.fn(), stats: vi.fn() } }
})
vi.mock('../../composable/useToast', () => ({ toast: { success: vi.fn(), error: vi.fn() } }))

const { adminSettingsService } = await import('../../services/adminSettingsService')
const { adminGuestLearningService } = await import('../../services/adminGuestLearningService')
const { toast } = await import('../../composable/useToast')
const AdminGuestLearning = (await import('./AdminGuestLearning.vue')).default

const LESSONS = [
  { id: 1, title: 'Con vật', category_name: 'Tự nhiên', word_count: 10 },
  { id: 2, title: 'Loài chim', category_name: 'Tự nhiên', word_count: 8 },
  { id: 3, title: 'Đồ vật', category_name: 'Xung quanh', word_count: 6 },
  { id: 4, title: 'Trái cây', category_name: 'Xung quanh', word_count: 9 },
]
const STATS = {
  days: 30, scores: 40, guests: 10, converted: 2, imports: 2, conversion_rate: 20, average_score: 78.5,
  daily: [{ date: '2026-12-09', scores: 15, guests: 4, signups: 1 }, { date: '2026-12-10', scores: 25, guests: 6, signups: 1 }],
  top_topics: [{ lesson_id: 1, title: 'Con vật', scores: 30, guests: 8, average_score: 80 }],
}
const settings = (guest = {}) => ({
  guest_learning: { lesson_ids: [], words_per_topic: 5, daily_scores: 15, ...guest },
  features: { 'guest.learning': { state: 'maintenance', message: '' } },
})

const mountPage = () => mount(AdminGuestLearning, { global: { stubs: { RouterLink: RouterLinkStub } } })

beforeEach(() => {
  vi.clearAllMocks()
  adminGuestLearningService.lessons.mockResolvedValue(LESSONS)
  adminGuestLearningService.stats.mockResolvedValue(STATS)
  adminSettingsService.get.mockResolvedValue(settings())
})

describe('AdminGuestLearning', () => {
  it('hiển thị thống kê, tỉ lệ chuyển đổi và trạng thái chức năng', async () => {
    const wrapper = mountPage()
    await flushPromises()
    expect(wrapper.text()).toContain('20%')
    expect(wrapper.text()).toContain('78.5')
    expect(wrapper.text()).toContain('Đang bảo trì')
    // Biểu đồ: mỗi ngày một cột, có nhãn đọc được cho trình đọc màn hình
    expect(wrapper.find('[aria-label^="9/12: 15 lượt chấm"]').exists()).toBe(true)
    expect(wrapper.find('[aria-label^="10/12: 25 lượt chấm"]').exists()).toBe(true)
    // Chưa chọn chủ đề → báo mặc định 3 chủ đề đầu
    expect(wrapper.text()).toContain('Con vật, Loài chim, Đồ vật')

    await wrapper.findAll('button').find((b) => b.text() === '7 ngày').trigger('click')
    expect(adminGuestLearningService.stats).toHaveBeenLastCalledWith(7)
  })

  it('chọn, sắp xếp chủ đề rồi lưu cấu hình học thử', async () => {
    adminSettingsService.update.mockResolvedValue(settings({ lesson_ids: [4, 2], words_per_topic: 3, daily_scores: 20 }))
    const wrapper = mountPage()
    await flushPromises()
    await wrapper.find('[aria-label="Thêm Loài chim vào học thử"]').trigger('click')
    await wrapper.find('[aria-label="Thêm Trái cây vào học thử"]').trigger('click')
    await wrapper.find('[aria-label="Đưa Trái cây lên"]').trigger('click')
    const [words, daily] = wrapper.findAll('input[type="number"]')
    await words.setValue(3)
    await daily.setValue(20)
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(adminSettingsService.update).toHaveBeenCalledWith({
      guest_learning: { lesson_ids: [4, 2], words_per_topic: 3, daily_scores: 20 },
    })
    expect(toast.success).toHaveBeenCalled()
    expect(wrapper.find('[data-test="selected-topics"]').text()).toMatch(/Trái cây[\s\S]*Loài chim/)
  })

  it('chặn lưu khi số lượt chấm vượt giới hạn', async () => {
    const wrapper = mountPage()
    await flushPromises()
    await wrapper.findAll('input[type="number"]')[1].setValue(500)
    expect(wrapper.text()).toContain('Số lượt chấm mỗi ngày phải từ 1 đến 200.')
    await wrapper.find('form').trigger('submit')
    expect(adminSettingsService.update).not.toHaveBeenCalled()
  })
})
