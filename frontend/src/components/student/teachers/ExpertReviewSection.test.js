import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

vi.mock('../../../services/studentExpertService', async (importOriginal) => {
  const actual = await importOriginal()
  return { ...actual, studentExpertService: { getReviews: vi.fn(), saveMyReview: vi.fn(), deleteMyReview: vi.fn() } }
})
vi.mock('../../../composable/useToast', () => ({ toast: { success: vi.fn(), error: vi.fn() } }))

const { studentExpertService } = await import('../../../services/studentExpertService')
const ExpertReviewSection = (await import('./ExpertReviewSection.vue')).default

const summary = (average, total, distribution = {}) => ({ average, total, distribution })
const other = { id: 2, rating: 4, comment: 'Cô vui tính', author_name: 'Bình', created_at: '2026-12-01T00:00:00Z' }
const view = (patch = {}) => ({
  summary: summary(4, 1, { 4: 1 }), can_review: true, my_review: null, items: [other],
  pagination: { has_next: false, total: 1 }, ...patch,
})

const mountSection = (props = {}) => mount(ExpertReviewSection, { props: { expertId: 7, enrolled: true, ...props } })

describe('ExpertReviewSection', () => {
  beforeEach(() => vi.clearAllMocks())

  it('shows the real summary, star distribution and other students\' comments', async () => {
    studentExpertService.getReviews.mockResolvedValue(view())
    const wrapper = mountSection()
    await flushPromises()
    expect(wrapper.find('[data-test="review-average"]').text()).toBe('4.0')
    expect(wrapper.text()).toContain('1 lượt đánh giá')
    expect(wrapper.text()).toContain('Cô vui tính')
  })

  it('locks the form until the student joins the class', async () => {
    studentExpertService.getReviews.mockResolvedValue(view({ can_review: false }))
    const wrapper = mountSection({ enrolled: false })
    await flushPromises()
    expect(wrapper.find('[data-test="review-locked"]').exists()).toBe(true)
    expect(wrapper.find('form').exists()).toBe(false)
  })

  it('submits a new review and reports the new summary upward', async () => {
    studentExpertService.getReviews.mockResolvedValue(view())
    studentExpertService.saveMyReview.mockResolvedValue({
      created: true,
      review: { id: 9, rating: 5, comment: 'Hay quá', author_name: 'An', created_at: '2026-12-02T00:00:00Z', is_hidden: false },
      summary: summary(4.5, 2, { 4: 1, 5: 1 }),
    })
    const wrapper = mountSection()
    await flushPromises()
    const submit = wrapper.find('button[type="submit"]')
    expect(submit.attributes('disabled')).toBeDefined() // chưa chọn sao thì chưa gửi được

    await wrapper.find('input[aria-label="5 sao – Tuyệt vời"]').setValue(true)
    await wrapper.find('textarea').setValue('Hay quá')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(studentExpertService.saveMyReview).toHaveBeenCalledWith(7, { rating: 5, comment: 'Hay quá' })
    expect(wrapper.emitted('summary-change')[0][0]).toMatchObject({ average: 4.5, total: 2 })
    expect(wrapper.find('[data-test="my-review"]').text()).toContain('Hay quá')
  })

  it('shows a hidden note on the student\'s own hidden review and deletes after confirming', async () => {
    const mine = { id: 9, rating: 1, comment: 'Chán', author_name: 'An', created_at: '2026-12-02T00:00:00Z', is_hidden: true }
    studentExpertService.getReviews.mockResolvedValue(view({ my_review: mine }))
    studentExpertService.deleteMyReview.mockResolvedValue({ summary: summary(4, 1, { 4: 1 }) })
    const wrapper = mountSection()
    await flushPromises()
    expect(wrapper.find('[data-test="my-review"]').text()).toContain('đang bị quản trị viên ẩn')

    const remove = () => wrapper.findAll('button').find((b) => /Xóa|xóa/.test(b.text()))
    await remove().trigger('click')
    expect(studentExpertService.deleteMyReview).not.toHaveBeenCalled() // bấm lần đầu chỉ hỏi lại
    await remove().trigger('click')
    await flushPromises()
    expect(studentExpertService.deleteMyReview).toHaveBeenCalledWith(7)
    expect(wrapper.find('[data-test="my-review"]').exists()).toBe(false)
  })
})
