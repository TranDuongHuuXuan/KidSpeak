import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'

vi.mock('../../stores/authStore', () => ({ authStore: { role: 'STUDENT', dashboardName: 'StudentDashboard' } }))
vi.mock('../../stores/systemStatusStore', () => ({
  systemStatusStore: {
    feature: () => ({ label: 'Chủ đề học tập', message: 'Đang thêm chủ đề mới, quay lại lúc 20h nhé!' }),
    load: vi.fn().mockResolvedValue({}),
  },
}))

const { systemStatusStore } = await import('../../stores/systemStatusStore')
const FeatureMaintenancePanel = (await import('./FeatureMaintenancePanel.vue')).default

describe('FeatureMaintenancePanel', () => {
  it('shows the feature name, admin message and lets the user re-check', async () => {
    const wrapper = mount(FeatureMaintenancePanel, {
      props: { feature: 'student.topics' },
      global: { stubs: { RouterLink: RouterLinkStub } },
    })
    expect(wrapper.text()).toContain('Chủ đề học tập đang được bảo trì')
    expect(wrapper.find('[data-test="feature-maintenance-message"]').text()).toBe('Đang thêm chủ đề mới, quay lại lúc 20h nhé!')
    expect(wrapper.findComponent(RouterLinkStub).props('to')).toEqual({ name: 'StudentDashboard' })

    await wrapper.find('button').trigger('click')
    await flushPromises()
    expect(systemStatusStore.load).toHaveBeenCalledWith({ force: true })
  })
})
