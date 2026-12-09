import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'
import { ref } from 'vue'

vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))
vi.mock('../../composable/useCurrentAccount', () => ({
  useCurrentAccount: () => ({
    name: ref('Trần Hữu Xuân'), email: ref('quantri@kidspeak.test'), initials: ref('TX'),
    avatarUrl: ref(''), loadAvatar: vi.fn(),
  }),
}))
vi.mock('../../stores/adminLessonStore', () => ({
  adminLessonStore: { refreshPendingCount: vi.fn(), pendingCount: 0, pendingVocabularyLessonCount: 0 },
}))
vi.mock('../../stores/adminResourceStore', () => ({
  adminResourceStore: { refreshPendingCount: vi.fn(), pendingCount: 0 },
}))
vi.mock('../chat/ChatUnreadBadge.vue', () => ({ default: { template: '<span />' } }))

const AdminSidebar = (await import('./AdminSidebar.vue')).default

describe('AdminSidebar', () => {
  it('chân sidebar hiện tên, email và chữ viết tắt của tài khoản đang đăng nhập', async () => {
    const wrapper = mount(AdminSidebar, {
      global: { stubs: { RouterLink: RouterLinkStub }, mocks: { $route: { name: 'AdminDashboard' } } },
    })
    await flushPromises()
    const text = wrapper.text()
    expect(text).toContain('Trần Hữu Xuân')
    expect(text).toContain('quantri@kidspeak.test')
    expect(text).toContain('TX')
    expect(text).not.toContain('admin@kidspeak.vn')
  })
})
