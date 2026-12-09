import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

vi.mock('../../services/adminAnnouncementService', async (importOriginal) => {
  const original = await importOriginal()
  return {
    ...original,
    adminAnnouncementService: {
      list: vi.fn(), audienceCount: vi.fn(), create: vi.fn(), update: vi.fn(),
      remove: vi.fn(), send: vi.fn(), recall: vi.fn(),
    },
  }
})
vi.mock('../../composable/useToast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), confirm: vi.fn() },
}))

const { adminAnnouncementService: api } = await import('../../services/adminAnnouncementService')
const { toast } = await import('../../composable/useToast')
const AdminNotifications = (await import('./AdminNotifications.vue')).default

const draft = {
  id: 2, title: 'Thử thách tuần này', content: 'Luyện 5 từ mới', audience: 'STUDENT', type: 'event',
  status: 'draft', recipient_count: 0, read_count: 0, created_by_name: 'Quản trị viên',
  sent_at: null, created_at: '2026-12-09T02:40:00Z', updated_at: '2026-12-09T02:40:00Z',
}
const sent = {
  ...draft, id: 1, title: 'Bảo trì hệ thống', content: 'Tạm ngưng 22h', audience: 'ALL', type: 'system',
  status: 'sent', recipient_count: 120, read_count: 45, sent_at: '2026-12-09T03:05:00Z',
}

function page(items = [draft, sent]) {
  return { items, pagination: { skip: 0, limit: 10, total: items.length } }
}

function mountPage() {
  return mount(AdminNotifications, { global: { stubs: { teleport: true } } })
}

function button(wrapper, text) {
  return wrapper.findAll('button').find((b) => b.text().includes(text))
}

beforeEach(() => {
  vi.clearAllMocks()
  api.list.mockResolvedValue(page())
})
afterEach(() => vi.useRealTimers())

describe('AdminNotifications', () => {
  it('hiển thị bản nháp và bản đã gửi với số người đã đọc', async () => {
    const wrapper = mountPage()
    await flushPromises()
    const cards = wrapper.findAll('article')
    expect(cards[0].text()).toContain('Bản nháp')
    expect(cards[0].text()).toContain('Gửi ngay')
    expect(cards[0].find('[aria-label="Chỉnh sửa"]').exists()).toBe(true)
    expect(cards[1].text()).toContain('Đã gửi')
    expect(cards[1].text()).toContain('45/120 người đã đọc (38%)')
    expect(cards[1].text()).toContain('Thu hồi')
    expect(cards[1].find('[aria-label="Chỉnh sửa"]').exists()).toBe(false)  // đã gửi: không sửa
  })

  it('gửi ngay: hỏi xác nhận kèm số người nhận rồi gọi API', async () => {
    api.audienceCount.mockResolvedValue(95)
    toast.confirm.mockResolvedValue(true)
    api.send.mockResolvedValue({ ...draft, status: 'sent', recipient_count: 95 })
    const wrapper = mountPage()
    await flushPromises()
    await button(wrapper, 'Gửi ngay').trigger('click')
    await flushPromises()

    expect(api.audienceCount).toHaveBeenCalledWith('STUDENT')
    expect(toast.confirm.mock.calls[0][0]).toContain('tới 95 học viên')
    expect(api.send).toHaveBeenCalledWith(2)
    expect(toast.success).toHaveBeenCalledWith('Đã gửi thông báo', 'Đã gửi tới 95 người.')
    expect(api.list).toHaveBeenCalledTimes(2)  // tải lại sau khi gửi
  })

  it('hủy xác nhận thì không gửi', async () => {
    api.audienceCount.mockResolvedValue(95)
    toast.confirm.mockResolvedValue(false)
    const wrapper = mountPage()
    await flushPromises()
    await button(wrapper, 'Gửi ngay').trigger('click')
    await flushPromises()
    expect(api.send).not.toHaveBeenCalled()
  })

  it('thu hồi bản đã gửi', async () => {
    toast.confirm.mockResolvedValue(true)
    api.recall.mockResolvedValue({ ...sent, status: 'draft' })
    const wrapper = mountPage()
    await flushPromises()
    await button(wrapper, 'Thu hồi').trigger('click')
    await flushPromises()
    expect(toast.confirm.mock.calls[0][0]).toContain('120 người')
    expect(api.recall).toHaveBeenCalledWith(1)
  })

  it('tạo bản nháp và hiển thị lỗi từ máy chủ trong hộp soạn', async () => {
    api.list.mockResolvedValue(page([]))
    api.create.mockRejectedValueOnce(new Error('Tiêu đề tối đa 150 ký tự.')).mockResolvedValueOnce(draft)
    const wrapper = mountPage()
    await flushPromises()
    expect(wrapper.text()).toContain('Chưa có thông báo nào')

    await button(wrapper, 'Tạo thông báo').trigger('click')
    await wrapper.find('input[placeholder^="Ví dụ"]').setValue('Bảo trì')
    await wrapper.find('textarea').setValue('Tạm ngưng 22h')
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(wrapper.find('[role="alert"]').text()).toBe('Tiêu đề tối đa 150 ký tự.')

    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(api.create).toHaveBeenLastCalledWith({ title: 'Bảo trì', content: 'Tạm ngưng 22h', audience: 'ALL', type: 'system' })
    expect(toast.success).toHaveBeenCalledWith('Đã lưu bản nháp', expect.any(String))
  })

  it('lọc theo trạng thái gọi lại API từ trang đầu', async () => {
    const wrapper = mountPage()
    await flushPromises()
    await wrapper.find('select[aria-label="Lọc theo trạng thái"]').setValue('sent')
    await flushPromises()
    expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ status: 'sent', skip: 0 }))
  })
})
