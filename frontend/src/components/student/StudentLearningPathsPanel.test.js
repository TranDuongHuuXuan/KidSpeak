import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'

vi.mock('../../stores/authStore', () => ({ authStore: { user: { id: 9 } } }))
const routeQuery = { query: {} }
vi.mock('vue-router', () => ({ useRoute: () => routeQuery }))
vi.mock('../../services/studentTopicService', () => ({ getStudentLearningPaths: vi.fn() }))

const { getStudentLearningPaths } = await import('../../services/studentTopicService')
const Panel = (await import('./StudentLearningPathsPanel.vue')).default

const expert = (id, name, extra = {}) => ({
  expert_id: id,
  expert_name: name,
  level_assigned: true,
  current_level: 'BASIC',
  levels: [
    { level: 'BASIC', path_id: 1, status: 'IN_PROGRESS', progress: 50 },
    { level: 'INTERMEDIATE', path_id: 2, status: 'LOCKED', progress: 0 },
    { level: 'ADVANCED', path_id: 3, status: 'LOCKED', progress: 0 },
  ],
  current_path: { path_id: 1, level: 'BASIC', title: 'Lộ trình Cơ bản', has_topics: false, progress: 0, completed_topics: 0, total_topics: 0 },
  personal_paths: [],
  ...extra,
})

function mountPanel() {
  return mount(Panel, { global: { stubs: { RouterLink: RouterLinkStub, LevelUpCelebration: true } } })
}

describe('StudentLearningPathsPanel', () => {
  it('shows continue card, level bar icons and the "preparing content" message', async () => {
    getStudentLearningPaths.mockResolvedValue({
      experts: [expert(3, 'Lan')],
      continue_learning: { path_id: 1, topic_id: 7, lesson_title: 'Gia đình', path_title: 'Lộ trình Cơ bản', completed_words: 1, total_words: 4, progress: 50 },
    })
    const wrapper = mountPanel()
    await flushPromises()
    expect(wrapper.text()).toContain('Học tiếp nào')
    expect(wrapper.text()).toContain('Gia đình')
    expect(wrapper.text()).toContain('▶️')
    expect(wrapper.text()).toContain('🔒')
    expect(wrapper.text()).toContain('Cô đang chuẩn bị nội dung')
  })

  it('switches between experts with tabs', async () => {
    getStudentLearningPaths.mockResolvedValue({
      experts: [expert(3, 'Lan'), expert(4, 'Minh', { personal_paths: [{ path_id: 9, title: 'Riêng của Minh', progress: 0, completed_topics: 0, total_topics: 2 }] })],
      continue_learning: null,
    })
    const wrapper = mountPanel()
    await flushPromises()
    const tabs = wrapper.findAll('[role="tab"]')
    expect(tabs).toHaveLength(2)
    expect(wrapper.text()).not.toContain('Riêng của Minh')
    await tabs[1].trigger('click')
    expect(wrapper.text()).toContain('Riêng của Minh')
  })

  it('preselects the expert tab from ?expert= (Vào học ngay)', async () => {
    getStudentLearningPaths.mockResolvedValue({
      experts: [expert(3, 'Lan'), expert(4, 'Minh', { personal_paths: [{ path_id: 9, title: 'Riêng của Minh', progress: 0, completed_topics: 0, total_topics: 2 }] })],
      continue_learning: null,
    })
    routeQuery.query = { expert: '4' }
    const wrapper = mountPanel()
    await flushPromises()
    expect(wrapper.find('[role="tab"][aria-selected="true"]').text()).toContain('Minh')
    expect(wrapper.text()).toContain('Riêng của Minh')
    routeQuery.query = {}
  })
})
