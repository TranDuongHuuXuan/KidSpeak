import { describe, expect, it, vi } from 'vitest'
import { mount, RouterLinkStub } from '@vue/test-utils'

vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))
vi.mock('../../stores/authStore', () => ({
  authStore: { user: { id: 5, full_name: 'Trần Bảo Ngọc', role_name: 'STUDENT', email: 'ngoc@kidspeak.test' }, logout: vi.fn() },
}))
vi.mock('../../services/mediaStorageService', () => ({ mediaStorageService: { getAvatar: vi.fn().mockResolvedValue(null) } }))

const StudentSidebar = (await import('./StudentSidebar.vue')).default

describe('StudentSidebar', () => {
  it('shows the logged-in account instead of mock data', () => {
    const wrapper = mount(StudentSidebar, { global: { stubs: { RouterLink: RouterLinkStub, ChatUnreadBadge: true }, mocks: { $route: { name: 'StudentDashboard' } } } })
    expect(wrapper.text()).toContain('Trần Bảo Ngọc')
    expect(wrapper.text()).toContain('Học sinh')
    expect(wrapper.text()).toContain('TN') // chữ cái đầu khi chưa có ảnh
    expect(wrapper.text()).not.toContain('Nguyễn Minh Anh')
  })
})
