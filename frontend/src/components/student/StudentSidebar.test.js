import { describe, expect, it, vi } from 'vitest'
import { mount, RouterLinkStub } from '@vue/test-utils'

vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))
vi.mock('../../stores/authStore', () => ({
  authStore: { user: { id: 5, full_name: 'Trần Bảo Ngọc', role_name: 'STUDENT', email: 'ngoc@kidspeak.test' }, logout: vi.fn() },
}))
vi.mock('../../stores/systemStatusStore', async () => {
  const { reactive } = await import('vue')
  const states = reactive({})
  return { states, systemStatusStore: { routeState: (name) => states[name] || 'active' } }
})
vi.mock('../../services/mediaStorageService', () => ({ mediaStorageService: { getAvatar: vi.fn().mockResolvedValue(null) } }))

const StudentSidebar = (await import('./StudentSidebar.vue')).default
const { states } = await import('../../stores/systemStatusStore')

describe('StudentSidebar', () => {
  it('shows the logged-in account instead of mock data', () => {
    const wrapper = mount(StudentSidebar, { global: { stubs: { RouterLink: RouterLinkStub, ChatUnreadBadge: true }, mocks: { $route: { name: 'StudentDashboard' } } } })
    expect(wrapper.text()).toContain('Trần Bảo Ngọc')
    expect(wrapper.text()).toContain('Học sinh')
    expect(wrapper.text()).toContain('TN') // chữ cái đầu khi chưa có ảnh
    expect(wrapper.text()).not.toContain('Nguyễn Minh Anh')
  })

  it('hides disabled features and labels features under maintenance', async () => {
    states.StudentTeacherDirectory = 'off'
    states.StudentPronunciation = 'maintenance'
    const wrapper = mount(StudentSidebar, { global: { stubs: { RouterLink: RouterLinkStub, ChatUnreadBadge: true }, mocks: { $route: { name: 'StudentDashboard' } } } })
    expect(wrapper.text()).not.toContain('Đăng ký giáo viên học tập')
    const badges = wrapper.findAll('[data-test="maintenance-badge"]')
    expect(badges).toHaveLength(1)
    expect(badges[0].element.closest('a, div').textContent).toContain('Luyện phát âm')
  })
})
