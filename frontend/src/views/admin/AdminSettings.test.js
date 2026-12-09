import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'

vi.mock('../../services/adminSettingsService', async (importOriginal) => {
  const original = await importOriginal()
  return { ...original, adminSettingsService: { get: vi.fn(), update: vi.fn() } }
})
vi.mock('../../stores/systemStatusStore', () => ({ systemStatusStore: { load: vi.fn() } }))
vi.mock('../../composable/useToast', () => ({ toast: { success: vi.fn(), error: vi.fn(), confirm: vi.fn() } }))

const { adminSettingsService: api } = await import('../../services/adminSettingsService')
const { toast } = await import('../../composable/useToast')
const AdminSettings = (await import('./AdminSettings.vue')).default

function settings(maintenance = {}, extra = {}) {
  return {
    maintenance: { enabled: false, message: '', until: null, ...maintenance },
    account: { allow_registration: true, allow_teacher_requests: true },
    security: { password_min_length: 8, session_minutes: 60 },
    banner: { enabled: false, message: '', tone: 'info', audience: 'ALL', starts_at: null, ends_at: null, dismissible: true, revision: 0 },
    ...extra,
    features: { 'student.results': { state: 'off', message: '' } },
    catalog: [],
    updated_at: null,
    updated_by: null,
  }
}

const mountPage = () => mount(AdminSettings, { global: { stubs: { RouterLink: RouterLinkStub } } })

beforeEach(() => {
  vi.clearAllMocks()
  api.get.mockResolvedValue(settings())
})

describe('AdminSettings (Bảo trì toàn hệ thống)', () => {
  it('enables global maintenance after confirmation', async () => {
    toast.confirm.mockResolvedValue(true)
    api.update.mockResolvedValue(settings({ enabled: true, message: 'Nâng cấp máy chủ' }))
    const wrapper = mountPage()
    await flushPromises()
    expect(wrapper.find('[data-test="maintenance-status"]').text()).toBe('Đang hoạt động')
    expect(wrapper.text()).toContain('1 chức năng đang tắt')

    await wrapper.find('[data-test="maintenance-toggle"]').setValue(true)
    await wrapper.find('[data-test="maintenance-message"]').setValue('Nâng cấp máy chủ')
    await wrapper.find('[data-test="save-settings"]').trigger('click')
    await flushPromises()

    expect(toast.confirm).toHaveBeenCalled()
    expect(api.update).toHaveBeenCalledWith({ maintenance: { enabled: true, message: 'Nâng cấp máy chủ', until: null } })
    expect(wrapper.find('[data-test="maintenance-status"]').text()).toBe('Đang bảo trì')
  })

  it('converts the expected end time to UTC ISO', async () => {
    api.get.mockResolvedValue(settings({ enabled: true }))
    api.update.mockResolvedValue(settings({ enabled: true }))
    const wrapper = mountPage()
    await flushPromises()
    await wrapper.find('[data-test="maintenance-until"]').setValue('2026-12-10T10:00')
    await wrapper.find('[data-test="save-settings"]').trigger('click')
    await flushPromises()
    expect(toast.confirm).not.toHaveBeenCalled() // đã bật sẵn, không hỏi lại
    expect(api.update.mock.calls[0][0].maintenance.until).toBe(new Date('2026-12-10T10:00').toISOString())
  })

  it('saves only the changed account / security sections', async () => {
    api.update.mockResolvedValue(settings({}, {
      account: { allow_registration: false, allow_teacher_requests: true },
      security: { password_min_length: 10, session_minutes: 1440 },
    }))
    const wrapper = mountPage()
    await flushPromises()
    await wrapper.find('[data-test="allow-registration"]').setValue(false)
    await wrapper.find('[data-test="password-min-length"]').setValue(10)
    await wrapper.find('[data-test="session-minutes"]').setValue(1440)
    await wrapper.find('[data-test="save-settings"]').trigger('click')
    await flushPromises()
    expect(toast.confirm).not.toHaveBeenCalled()
    expect(api.update).toHaveBeenCalledWith({
      account: { allow_registration: false, allow_teacher_requests: true },
      security: { password_min_length: 10, session_minutes: 1440 },
    })
  })

  it('blocks an out-of-range password length', async () => {
    const wrapper = mountPage()
    await flushPromises()
    await wrapper.find('[data-test="password-min-length"]').setValue(4)
    await wrapper.find('[data-test="save-settings"]').trigger('click')
    await flushPromises()
    expect(api.update).not.toHaveBeenCalled()
    expect(toast.error).toHaveBeenCalled()
  })

  it('saves the banner with a live preview and UTC times', async () => {
    api.update.mockResolvedValue(settings({}, {
      banner: { enabled: true, message: 'Thử thách mới', tone: 'success', audience: 'STUDENT', starts_at: null, ends_at: null, dismissible: false, revision: 1 },
    }))
    const wrapper = mountPage()
    await flushPromises()
    await wrapper.find('[data-test="banner-enabled"]').setValue(true)
    await wrapper.find('[data-test="banner-message"]').setValue(' Thử thách mới ')
    await wrapper.find('[data-test="banner-tone-success"]').setValue(true)
    await wrapper.find('[data-test="banner-audience"]').setValue('STUDENT')
    await wrapper.find('[data-test="banner-dismissible"]').setValue(false)
    await wrapper.find('[data-test="banner-ends"]').setValue('2026-12-20T08:00')
    expect(wrapper.find('[data-test="system-banner-message"]').text()).toBe('Thử thách mới')

    await wrapper.find('[data-test="save-settings"]').trigger('click')
    await flushPromises()
    expect(api.update).toHaveBeenCalledWith({
      banner: {
        enabled: true, message: 'Thử thách mới', tone: 'success', audience: 'STUDENT', dismissible: false,
        starts_at: null, ends_at: new Date('2026-12-20T08:00').toISOString(),
      },
    })
    expect(wrapper.find('[data-test="banner-status"]').text()).toBe('Đang hiển thị')
  })

  it('refuses to enable an empty banner', async () => {
    const wrapper = mountPage()
    await flushPromises()
    await wrapper.find('[data-test="banner-enabled"]').setValue(true)
    expect(wrapper.find('[data-test="banner-error"]').exists()).toBe(true)
    await wrapper.find('[data-test="save-settings"]').trigger('click')
    await flushPromises()
    expect(api.update).not.toHaveBeenCalled()
  })
})
