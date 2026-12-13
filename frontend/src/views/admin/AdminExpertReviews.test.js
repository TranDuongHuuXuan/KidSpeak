import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

vi.mock('../../services/expertReviewService', () => ({
  adminExpertReviewService: { list: vi.fn(), setHidden: vi.fn(), remove: vi.fn() },
  expertReviewService: { list: vi.fn() },
}))
vi.mock('../../composable/useToast', () => ({ toast: { success: vi.fn(), error: vi.fn() } }))

const { adminExpertReviewService, expertReviewService } = await import('../../services/expertReviewService')
const AdminExpertReviews = (await import('./AdminExpertReviews.vue')).default
const ExpertReviews = (await import('../expert/ExpertReviews.vue')).default

const review = {
  id: 3, rating: 1, comment: 'Nói bậy', author_name: 'An', author_email: 'an@x.test', expert_name: 'Cô Lan',
  created_at: '2026-12-01T00:00:00Z', is_hidden: false,
}
const listResult = (items = [review]) => ({
  items, pagination: { total: items.length }, totals: { all: items.length, visible: items.length, hidden: 0 },
})

describe('AdminExpertReviews', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    adminExpertReviewService.list.mockResolvedValue(listResult())
  })

  it('lists reviews with status counts and filters by tab', async () => {
    const wrapper = mount(AdminExpertReviews)
    await flushPromises()
    expect(wrapper.findAll('[data-test="admin-review-row"]')).toHaveLength(1)
    expect(wrapper.text()).toContain('Tất cả (1)')
    await wrapper.findAll('button').find((b) => b.text().startsWith('Đã ẩn')).trigger('click')
    await flushPromises()
    expect(adminExpertReviewService.list).toHaveBeenLastCalledWith(expect.objectContaining({ status: 'hidden', skip: 0 }))
  })

  it('hides a review with a reason', async () => {
    adminExpertReviewService.setHidden.mockResolvedValue({ ...review, is_hidden: true })
    const wrapper = mount(AdminExpertReviews)
    await flushPromises()
    await wrapper.findAll('button').find((b) => b.text() === 'Ẩn').trigger('click')
    await wrapper.find('input[aria-label="Lý do ẩn"]').setValue('Ngôn từ không phù hợp')
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(adminExpertReviewService.setHidden).toHaveBeenCalledWith(3, true, 'Ngôn từ không phù hợp')
  })

  it('deletes only after confirming', async () => {
    adminExpertReviewService.remove.mockResolvedValue({})
    const wrapper = mount(AdminExpertReviews)
    await flushPromises()
    await wrapper.findAll('button').find((b) => b.text() === 'Xóa').trigger('click')
    expect(adminExpertReviewService.remove).not.toHaveBeenCalled()
    await wrapper.findAll('button').find((b) => b.text() === 'Xóa đánh giá').trigger('click')
    await flushPromises()
    expect(adminExpertReviewService.remove).toHaveBeenCalledWith(3)
  })
})

describe('ExpertReviews', () => {
  it('shows the expert\'s own average and reviews', async () => {
    expertReviewService.list.mockResolvedValue({
      summary: { average: 4.5, total: 2, distribution: { 4: 1, 5: 1 } },
      items: [{ id: 1, rating: 5, comment: 'Cô dạy hay', author_name: 'An', created_at: '2026-12-01T00:00:00Z' }],
      pagination: { total: 2 },
    })
    const wrapper = mount(ExpertReviews)
    await flushPromises()
    expect(wrapper.find('[data-test="expert-average"]').text()).toBe('4.5')
    expect(wrapper.findAll('[data-test="expert-review-item"]')).toHaveLength(1)
    expect(wrapper.text()).toContain('Cô dạy hay')
  })
})
