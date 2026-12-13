import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'

vi.mock('../../../services/studentExpertService', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    studentExpertService: {
      list: vi.fn(), get: vi.fn(), listCategoryLessons: vi.fn(), getLessonPreview: vi.fn(), enroll: vi.fn(),
      getReviews: vi.fn(), saveMyReview: vi.fn(), deleteMyReview: vi.fn(),
    },
  }
})
vi.mock('../../../composable/useToast', () => ({ toast: { success: vi.fn(), error: vi.fn() } }))

const { studentExpertService } = await import('../../../services/studentExpertService')
const { toast } = await import('../../../composable/useToast')
const ExpertDetailDrawer = (await import('./ExpertDetailDrawer.vue')).default
const ExpertCard = (await import('./ExpertCard.vue')).default

const summary = { id: 7, full_name: 'Cô Lan', is_active: true, enrollment_status: 'NONE' }
const notFound = Object.assign(new Error('Not Found'), { status: 404, data: { detail: 'Not Found' } })

function mountDrawer(expert = summary) {
  return mount(ExpertDetailDrawer, {
    props: { open: true, expert },
    global: { stubs: { teleport: true, RouterLink: RouterLinkStub } },
    attachTo: document.body,
  })
}
const button = (wrapper, text) => wrapper.findAll('button').find((b) => b.text().includes(text))

describe('ExpertCard', () => {
  it('only shows numbers the backend actually returned', () => {
    const wrapper = mount(ExpertCard, { props: { expert: { ...summary, lesson_count: 5 } } })
    expect(wrapper.text()).toContain('5 bài học')
    expect(wrapper.text()).not.toContain('học viên')
    expect(wrapper.text()).not.toContain('danh mục')
  })
})

describe('ExpertCard layout', () => {
  it('shows email, a full-width image and the real average rating', () => {
    const wrapper = mount(ExpertCard, { props: { expert: { ...summary, email: 'lan@kidspeak.test', avatar_url: 'https://x/a.png', rating_average: 4.5, rating_count: 12 } } })
    expect(wrapper.text()).toContain('lan@kidspeak.test')
    expect(wrapper.find('[aria-label="Đánh giá 4.5 trên 5 sao, 12 lượt"]').exists()).toBe(true)
    expect(wrapper.find('img').classes()).toContain('w-full')
  })

  it('says "Chưa có đánh giá" instead of inventing stars', () => {
    const wrapper = mount(ExpertCard, { props: { expert: { ...summary, rating_average: null, rating_count: 0 } } })
    expect(wrapper.text()).toContain('Chưa có đánh giá')
  })
})

const EMPTY_REVIEWS = {
  summary: { average: null, total: 0, distribution: {} }, can_review: false, my_review: null, items: [],
  pagination: { has_next: false, total: 0 },
}

describe('ExpertDetailDrawer', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    studentExpertService.getReviews.mockResolvedValue(EMPTY_REVIEWS)
  })

  it('navigates categories → lessons → preview and back', async () => {
    studentExpertService.get.mockResolvedValue({ ...summary, categories: [{ id: 3, name: 'Động vật', lesson_count: 1 }] })
    studentExpertService.listCategoryLessons.mockResolvedValue([{ id: 9, title: 'Thú cưng', level: 'BEGINNER', vocabulary_count: 2 }])
    studentExpertService.getLessonPreview.mockResolvedValue({ id: 9, title: 'Thú cưng', vocabularies: [{ id: 1, word: 'mèo' }] })
    const wrapper = mountDrawer()
    await flushPromises()
    expect(wrapper.text()).toContain('Chưa có nhận xét nào') // chưa ai đánh giá
    expect(studentExpertService.getReviews).toHaveBeenCalledWith(7, { limit: 5 })
    await wrapper.find('[aria-label="Xem bài học trong danh mục Động vật"]').trigger('click')
    await flushPromises()
    expect(studentExpertService.listCategoryLessons).toHaveBeenCalledWith(7, 3)
    expect(wrapper.text()).toContain('2 từ vựng')
    await wrapper.find('[aria-label="Xem trước bài học Thú cưng"]').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('mèo')
    await button(wrapper, 'Động vật').trigger('click') // nút quay lại mang tên danh mục
    expect(wrapper.text()).toContain('Thú cưng')
    wrapper.unmount()
  })

  it('enrolls once even when clicked twice and switches to "Đã tham gia"', async () => {
    studentExpertService.get.mockResolvedValue({ ...summary, categories: [] })
    let resolveEnroll
    studentExpertService.enroll.mockImplementation(() => new Promise((resolve) => { resolveEnroll = resolve }))
    const wrapper = mountDrawer()
    await flushPromises()
    await button(wrapper, 'Đăng ký tham gia').trigger('click')
    const confirm = button(wrapper, 'Xác nhận tham gia')
    await confirm.trigger('click')
    await confirm.trigger('click')
    expect(studentExpertService.enroll).toHaveBeenCalledTimes(1)
    resolveEnroll({ enrollment_status: 'ENROLLED' })
    await flushPromises()
    expect(button(wrapper, 'Đã tham gia').attributes('disabled')).toBeDefined()
    expect(wrapper.emitted('enrolled')[0][0]).toEqual({ expertId: 7, enrollment_status: 'ENROLLED' })
    expect(toast.success).toHaveBeenCalled()
    wrapper.unmount()
  })

  it('never fakes success when the enroll API is missing', async () => {
    studentExpertService.get.mockRejectedValue(notFound)
    studentExpertService.enroll.mockRejectedValue(notFound)
    const wrapper = mountDrawer()
    await flushPromises()
    expect(wrapper.text()).toContain('đang được kết nối máy chủ')
    await button(wrapper, 'Đăng ký tham gia').trigger('click')
    await button(wrapper, 'Xác nhận tham gia').trigger('click')
    await flushPromises()
    expect(toast.error).toHaveBeenCalled()
    expect(toast.success).not.toHaveBeenCalled()
    expect(button(wrapper, 'Đăng ký tham gia')).toBeTruthy()
    expect(wrapper.emitted('enrolled')).toBeUndefined()
    wrapper.unmount()
  })

  it('shows the right call-to-action for each enrollment state', async () => {
    studentExpertService.get.mockImplementation(async () => ({ ...current, categories: [] }))
    let current = { ...summary, enrollment_status: 'CANCELLED' }
    let wrapper = mountDrawer(current)
    await flushPromises()
    expect(button(wrapper, 'Đăng ký lại')).toBeTruthy()
    wrapper.unmount()
    current = { ...summary, is_active: false }
    wrapper = mountDrawer(current)
    await flushPromises()
    expect(button(wrapper, 'Giảng viên tạm ngưng hoạt động').attributes('disabled')).toBeDefined()
    wrapper.unmount()
  })

  it('closes on Escape', async () => {
    studentExpertService.get.mockResolvedValue({ ...summary, categories: [] })
    const wrapper = mountDrawer()
    await flushPromises()
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    expect(wrapper.emitted('close')).toHaveLength(1)
    wrapper.unmount()
  })
})
