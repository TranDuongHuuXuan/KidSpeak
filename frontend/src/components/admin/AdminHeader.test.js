import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount, RouterLinkStub } from '@vue/test-utils'
import { reactive, ref } from 'vue'

const push = vi.fn()
const route = reactive({ fullPath: '/admin/dashboard', meta: { title: 'Tổng quan' } })
vi.mock('vue-router', () => ({ useRoute: () => route, useRouter: () => ({ push }) }))
vi.mock('../../composable/useCurrentAccount', () => ({
  useCurrentAccount: () => ({
    name: ref('Trần Admin'), initials: ref('TA'), roleLabel: ref('Quản trị viên'),
    avatarUrl: ref(''), loadAvatar: vi.fn(),
  }),
}))
vi.mock('../../services/adminSummaryService', () => ({ fetchAdminPendingCounts: vi.fn() }))
vi.mock('../../stores/authStore', () => ({ authStore: { logout: vi.fn() } }))

const { fetchAdminPendingCounts } = await import('../../services/adminSummaryService')
const { authStore } = await import('../../stores/authStore')
const AdminHeader = (await import('./AdminHeader.vue')).default

enableAutoUnmount(afterEach)

const counts = {
  pending_lessons: 3,
  lessons_with_pending_vocabularies: 0,
  pending_resource_requests: 2,
  pending_upgrade_requests: 1,
  failed_audio_vocabularies: 0,
  total: 6,
}

function mountHeader() {
  return mount(AdminHeader, { props: { title: 'Tổng quan' }, global: { stubs: { RouterLink: RouterLinkStub } } })
}

beforeEach(() => {
  vi.clearAllMocks()
  route.fullPath = '/admin/dashboard'
})

describe('AdminHeader', () => {
  it('chuông hiện tổng số việc chờ và chỉ liệt kê mục có số > 0', async () => {
    fetchAdminPendingCounts.mockResolvedValue(counts)
    const wrapper = mountHeader()
    await flushPromises()
    expect(wrapper.text()).toContain('Trần Admin')
    const bell = wrapper.find('[aria-label="Việc cần xử lý: 6"]')
    expect(bell.text()).toBe('6')

    await bell.trigger('click')
    await flushPromises()
    const rows = wrapper.findAll('button').filter((b) => /chờ/.test(b.text())).map((b) => b.text())
    expect(rows).toEqual([
      '1 yêu cầu làm giáo viên chờ xét duyệt',
      '3 bài học chờ duyệt',
      '2 học liệu chờ duyệt',
    ])

    await wrapper.findAll('button').find((b) => b.text().includes('bài học chờ duyệt')).trigger('click')
    expect(push).toHaveBeenCalledWith({ name: 'AdminLessons' })
  })

  it('không còn việc thì báo đã xử lý hết', async () => {
    fetchAdminPendingCounts.mockResolvedValue({ ...counts, pending_lessons: 0, pending_resource_requests: 0, pending_upgrade_requests: 0, total: 0 })
    const wrapper = mountHeader()
    await flushPromises()
    await wrapper.find('[aria-label="Việc cần xử lý"]').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Không có việc nào đang chờ')
  })

  it('chuyển trang thì tải lại số liệu', async () => {
    fetchAdminPendingCounts.mockResolvedValue(counts)
    mountHeader()
    await flushPromises()
    route.fullPath = '/admin/lessons'
    await flushPromises()
    expect(fetchAdminPendingCounts).toHaveBeenCalledTimes(2)
  })

  it('nút Đăng xuất hỏi xác nhận rồi về trang chủ', async () => {
    fetchAdminPendingCounts.mockResolvedValue(counts)
    const wrapper = mountHeader()
    await flushPromises()
    authStore.logout.mockResolvedValueOnce(false)
    await wrapper.get('button[aria-label="Đăng xuất"]').trigger('click')
    await flushPromises()
    expect(push).not.toHaveBeenCalled()
    authStore.logout.mockResolvedValueOnce(true)
    await wrapper.get('button[aria-label="Đăng xuất"]').trigger('click')
    await flushPromises()
    expect(push).toHaveBeenCalledWith({ name: 'Home' })
  })
})
