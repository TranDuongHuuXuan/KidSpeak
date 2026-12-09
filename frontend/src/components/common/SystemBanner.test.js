import { beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'

const auth = { role: 'STUDENT' }
vi.mock('../../stores/authStore', () => ({ authStore: auth }))
vi.mock('../../stores/systemStatusStore', async () => {
  const { reactive } = await import('vue')
  const state = reactive({ banner: null })
  return { systemStatusStore: { state, load: vi.fn(), startPolling: vi.fn() } }
})

const { systemStatusStore } = await import('../../stores/systemStatusStore')
const SystemBanner = (await import('./SystemBanner.vue')).default

const banner = (extra = {}) => ({
  id: 4, message: 'Tối nay 22h bảo trì', tone: 'warning', audience: 'ALL', dismissible: true, ends_at: null, ...extra,
})

beforeEach(() => {
  window.localStorage.clear()
  auth.role = 'STUDENT'
  systemStatusStore.state.banner = null
  vi.clearAllMocks()
})

describe('SystemBanner', () => {
  it('shows the active banner and starts polling the status', () => {
    systemStatusStore.state.banner = banner()
    const wrapper = mount(SystemBanner)
    expect(wrapper.find('[data-test="system-banner-message"]').text()).toBe('Tối nay 22h bảo trì')
    expect(systemStatusStore.load).toHaveBeenCalled()
    expect(systemStatusStore.startPolling).toHaveBeenCalled()
  })

  it('filters by audience and never shows to admin', () => {
    systemStatusStore.state.banner = banner({ audience: 'EXPERT' })
    expect(mount(SystemBanner).find('[data-test="system-banner"]').exists()).toBe(false)
    auth.role = 'EXPERT'
    expect(mount(SystemBanner).find('[data-test="system-banner"]').exists()).toBe(true)
    auth.role = 'ADMIN'
    systemStatusStore.state.banner = banner()
    expect(mount(SystemBanner).find('[data-test="system-banner"]').exists()).toBe(false)
  })

  it('hides an expired banner', () => {
    systemStatusStore.state.banner = banner({ ends_at: '2000-01-01T00:00:00Z' })
    expect(mount(SystemBanner).find('[data-test="system-banner"]').exists()).toBe(false)
  })

  it('dismiss remembers the banner id; a new revision shows again', async () => {
    systemStatusStore.state.banner = banner()
    const wrapper = mount(SystemBanner)
    await wrapper.find('[data-test="system-banner-dismiss"]').trigger('click')
    expect(wrapper.find('[data-test="system-banner"]').exists()).toBe(false)
    expect(mount(SystemBanner).find('[data-test="system-banner"]').exists()).toBe(false)

    systemStatusStore.state.banner = banner({ id: 5 })
    await nextTick()
    expect(wrapper.find('[data-test="system-banner"]').exists()).toBe(true)
  })

  it('non-dismissible banner has no close button', () => {
    systemStatusStore.state.banner = banner({ dismissible: false })
    expect(mount(SystemBanner).find('[data-test="system-banner-dismiss"]').exists()).toBe(false)
  })

  it('preview mode renders the given banner without touching the store', () => {
    auth.role = 'ADMIN'
    const wrapper = mount(SystemBanner, { props: { preview: banner({ message: 'Xem trước' }) } })
    expect(wrapper.text()).toContain('Xem trước')
    expect(wrapper.find('[data-test="system-banner-dismiss"]').exists()).toBe(false)
    expect(systemStatusStore.load).not.toHaveBeenCalled()
  })
})
