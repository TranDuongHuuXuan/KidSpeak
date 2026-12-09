import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'

vi.mock('../../services/adminSettingsService', () => ({ adminSettingsService: { get: vi.fn(), update: vi.fn() } }))
vi.mock('../../composable/useToast', () => ({ toast: { success: vi.fn(), error: vi.fn(), confirm: vi.fn() } }))

const { adminSettingsService: api } = await import('../../services/adminSettingsService')
const { toast } = await import('../../composable/useToast')
const AdminRoles = (await import('./AdminRoles.vue')).default

function settings(features = {}) {
  return {
    maintenance: { enabled: false, message: '', until: null },
    features: {
      'student.pronunciation': { state: 'active', message: '' },
      'expert.resources': { state: 'off', message: 'Tạm dừng' },
      ...features,
    },
    catalog: [
      { key: 'student.pronunciation', role: 'STUDENT', label: 'Luyện phát âm', description: 'Chấm điểm AI', backend_enforced: true },
      { key: 'expert.resources', role: 'EXPERT', label: 'Kho học liệu', description: 'Học liệu', backend_enforced: true },
    ],
    updated_at: '2026-12-09T03:00:00Z',
    updated_by: { id: 1, full_name: 'Quản trị viên', email: 'a@x' },
  }
}

const mountPage = () => mount(AdminRoles, { global: { stubs: { RouterLink: RouterLinkStub } } })

beforeEach(() => {
  vi.clearAllMocks()
  api.get.mockResolvedValue(settings())
})

describe('AdminRoles (Phân quyền chức năng)', () => {
  it('renders the feature matrix grouped by role with current states', async () => {
    const wrapper = mountPage()
    await flushPromises()
    expect(wrapper.find('[data-test="group-STUDENT"]').text()).toContain('Luyện phát âm')
    expect(wrapper.find('[data-test="group-EXPERT"]').text()).toContain('Kho học liệu')
    expect(wrapper.find('[data-test="state-expert.resources-off"]').element.checked).toBe(true)
    expect(wrapper.find('[data-test="message-expert.resources"]').element.value).toBe('Tạm dừng')
    expect(wrapper.find('[data-test="count-off"]').text()).toBe('1')
    expect(wrapper.find('[data-test="updated-info"]').text()).toContain('Quản trị viên')
    expect(wrapper.find('[data-test="save-features"]').attributes('disabled')).toBeDefined()
  })

  it('saves only changed features after confirmation', async () => {
    toast.confirm.mockResolvedValue(true)
    api.update.mockResolvedValue(settings({ 'student.pronunciation': { state: 'maintenance', message: 'Nâng cấp AI' } }))
    const wrapper = mountPage()
    await flushPromises()

    await wrapper.find('[data-test="state-student.pronunciation-maintenance"]').setValue(true)
    await wrapper.find('[data-test="message-student.pronunciation"]').setValue('  Nâng cấp AI ')
    await wrapper.find('[data-test="save-features"]').trigger('click')
    await flushPromises()

    expect(toast.confirm).toHaveBeenCalled()
    expect(api.update).toHaveBeenCalledWith({
      features: { 'student.pronunciation': { state: 'maintenance', message: 'Nâng cấp AI' } },
    })
    expect(toast.success).toHaveBeenCalled()
    expect(wrapper.find('[data-test="count-maintenance"]').text()).toBe('1')
  })

  it('does not save when the admin cancels', async () => {
    toast.confirm.mockResolvedValue(false)
    const wrapper = mountPage()
    await flushPromises()
    await wrapper.find('[data-test="state-student.pronunciation-off"]').setValue(true)
    await wrapper.find('[data-test="save-features"]').trigger('click')
    await flushPromises()
    expect(api.update).not.toHaveBeenCalled()
  })
})
