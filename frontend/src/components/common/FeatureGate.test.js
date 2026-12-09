import { beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'

const auth = { role: 'STUDENT' }
vi.mock('../../stores/authStore', () => ({ authStore: auth }))
vi.mock('../../api/axios', () => ({ default: { get: vi.fn() } }))

const { systemStatusStore } = await import('../../stores/systemStatusStore')
const FeatureGate = (await import('./FeatureGate.vue')).default

function setState(state, message = '') {
  systemStatusStore.state.features = {
    'student.achievements': { role: 'STUDENT', label: 'Thành tích', state, message },
  }
}

const mountGate = () => mount(FeatureGate, {
  props: { feature: 'student.achievements', title: 'Huy hiệu' },
  slots: { default: '<div data-test="content">Huy hiệu của con</div>' },
})

beforeEach(() => {
  systemStatusStore.reset()
  auth.role = 'STUDENT'
})

describe('FeatureGate', () => {
  it('renders the content when the feature is active', () => {
    setState('active')
    expect(mountGate().find('[data-test="content"]').exists()).toBe(true)
  })

  it('shows a maintenance placeholder with the admin message', () => {
    setState('maintenance', 'Đang nâng cấp huy hiệu mới')
    const wrapper = mountGate()
    expect(wrapper.find('[data-test="content"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('Huy hiệu đang bảo trì')
    expect(wrapper.text()).toContain('Đang nâng cấp huy hiệu mới')
  })

  it('renders nothing when the feature is off', () => {
    setState('off')
    expect(mountGate().html()).not.toContain('Huy hiệu')
  })

  it('reacts when the status refreshes', async () => {
    setState('active')
    const wrapper = mountGate()
    setState('maintenance')
    await nextTick()
    expect(wrapper.find('[data-test="feature-maintenance-student.achievements"]').exists()).toBe(true)
  })

  it('admin always sees the content', () => {
    auth.role = 'ADMIN'
    setState('off')
    expect(mountGate().find('[data-test="content"]').exists()).toBe(true)
  })
})
