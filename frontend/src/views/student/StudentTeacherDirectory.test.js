import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

const push = vi.fn()
const replace = vi.fn()
vi.mock('vue-router', () => ({ useRoute: () => ({ query: {} }), useRouter: () => ({ push, replace }) }))
vi.mock('../../services/studentExpertService', async (importOriginal) => ({
  ...(await importOriginal()),
  studentExpertService: { list: vi.fn(), get: vi.fn() },
}))

const { studentExpertService } = await import('../../services/studentExpertService')
const View = (await import('./StudentTeacherDirectory.vue')).default

const experts = [
  { id: 1, full_name: 'Cô Lan', email: 'lan@x.vn', is_active: true, enrollment_status: 'ENROLLED' },
  { id: 2, full_name: 'Thầy Minh', email: 'minh@x.vn', is_active: true, enrollment_status: 'NONE' },
]

function mountView() {
  return mount(View, { global: { stubs: { teleport: true, ExpertDetailDrawer: { props: ['open', 'expert'], template: '<div v-if="open" data-drawer>{{ expert.full_name }}</div>' } } } })
}

describe('StudentTeacherDirectory', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    studentExpertService.list.mockResolvedValue({ data: experts, pagination: { total: 2 } })
  })

  it('asks enrolled students whether to start learning now', async () => {
    const wrapper = mountView()
    await flushPromises()
    await wrapper.find('[aria-label="Xem chi tiết giảng viên Cô Lan"]').trigger('click')
    expect(wrapper.text()).toContain('Con đã vào lớp rồi!')
    expect(wrapper.find('[data-drawer]').exists()).toBe(false)
    await wrapper.findAll('button').find((b) => b.text().includes('Vào học ngay')).trigger('click')
    expect(push).toHaveBeenCalledWith({ name: 'StudentTopics', query: { expert: '1' } })
  })

  it('"Xem chi tiết lớp" opens the drawer; not-enrolled experts open it directly', async () => {
    const wrapper = mountView()
    await flushPromises()
    await wrapper.find('[aria-label="Xem chi tiết giảng viên Cô Lan"]').trigger('click')
    await wrapper.findAll('button').find((b) => b.text().includes('Xem chi tiết lớp')).trigger('click')
    expect(wrapper.find('[data-drawer]').text()).toBe('Cô Lan')
    await wrapper.find('[aria-label="Xem chi tiết giảng viên Thầy Minh"]').trigger('click')
    expect(wrapper.text()).not.toContain('Con đã vào lớp rồi!')
    expect(wrapper.find('[data-drawer]').text()).toBe('Thầy Minh')
  })
})
