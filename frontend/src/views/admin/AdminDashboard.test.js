import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'

vi.mock('../../services/adminSummaryService', async (importOriginal) => ({
  ...(await importOriginal()),
  fetchAdminDashboard: vi.fn(),
}))

const { fetchAdminDashboard } = await import('../../services/adminSummaryService')
const AdminDashboard = (await import('./AdminDashboard.vue')).default

const summary = {
  stats: {
    total_lessons: 12,
    total_vocabularies: 80,
    pending_lessons: 3,
    pending_vocabularies: 7,
    lesson_approval: { approved: 8, pending: 3, rejected: 1 },
    vocabulary_approval: { approved: 70, pending: 7, rejected: 3 },
  },
  users: {
    total: 42,
    active: 40,
    by_role: { STUDENT: 35, EXPERT: 5, ADMIN: 2, OTHER: 0 },
    monthly_signups: [
      { month: '2026-07', count: 2 }, { month: '2026-08', count: 4 }, { month: '2026-09', count: 3 },
      { month: '2026-10', count: 6 }, { month: '2026-11', count: 9 }, { month: '2026-12', count: 5 },
    ],
    pending_upgrade_requests: 2,
    recent_upgrade_requests: [
      { id: 9, user_id: 3, full_name: 'Học sinh An', status: 'pending', submitted_at: '2026-12-08T02:00:00Z' },
    ],
  },
  activities: [
    { id: 'lesson-created-1', type: 'lesson_created', title: 'Tạo bài học “Con vật”', at: '2026-12-07T02:00:00Z' },
  ],
}

function mountPage() {
  return mount(AdminDashboard, { global: { stubs: { RouterLink: RouterLinkStub } } })
}

beforeEach(() => vi.clearAllMocks())

describe('AdminDashboard', () => {
  it('hiển thị số liệu thật từ /admin/summary', async () => {
    fetchAdminDashboard.mockResolvedValue(summary)
    const wrapper = mountPage()
    await flushPromises()

    const text = wrapper.text()
    expect(text).toContain('Tổng người dùng42')
    expect(text).toContain('Giáo viên5')
    expect(text).toContain('Học viên35')
    expect(text).toContain('Bài học12')
    expect(text).toContain('Chờ duyệt3')
    expect(text).toContain('Yêu cầu giáo viên2')
    expect(text).toContain('29 đăng ký')
    expect(text).toContain('Tháng 12')
    // Hoạt động: yêu cầu nâng cấp (mới hơn) đứng trước bài học
    const activities = wrapper.findAll('.divide-y > div').map((row) => row.text())
    expect(activities[0]).toContain('Học sinh An gửi yêu cầu làm giáo viên')
    expect(activities[1]).toContain('Tạo bài học “Con vật”')
  })

  it('báo lỗi và cho tải lại khi API lỗi', async () => {
    fetchAdminDashboard.mockRejectedValueOnce(new Error('Máy chủ gặp lỗi.')).mockResolvedValueOnce(summary)
    const wrapper = mountPage()
    await flushPromises()
    expect(wrapper.find('[role="alert"]').text()).toContain('Máy chủ gặp lỗi.')

    await wrapper.find('[role="alert"] button').trigger('click')
    await flushPromises()
    expect(fetchAdminDashboard).toHaveBeenCalledTimes(2)
    expect(wrapper.text()).toContain('Tổng người dùng42')
  })
})
