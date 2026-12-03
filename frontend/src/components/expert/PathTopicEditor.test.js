import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

vi.mock('../../services/expertLearningPathService', () => ({
  expertLearningPathService: { replaceTopics: vi.fn(), selectableLessons: vi.fn() },
}))
vi.mock('../../services/expertService', () => ({ notifyExpert: vi.fn() }))

const { expertLearningPathService } = await import('../../services/expertLearningPathService')
const PathTopicEditor = (await import('./PathTopicEditor.vue')).default

const path = {
  id: 5,
  topics: [
    { lesson_id: 1, lesson_title: 'Chào hỏi', is_optional: false },
    { lesson_id: 2, lesson_title: 'Gia đình', is_optional: false },
    { lesson_id: 3, lesson_title: 'Bài hát', is_optional: true },
  ],
}

function titles(wrapper) {
  return wrapper.findAll('li p.truncate').map((node) => node.text())
}

describe('PathTopicEditor', () => {
  beforeEach(() => vi.clearAllMocks())

  it('numbers only main topics and disables save until something changes', () => {
    const wrapper = mount(PathTopicEditor, { props: { path } })
    expect(titles(wrapper)).toEqual(['Chào hỏi', 'Gia đình', 'Bài hát'])
    const save = wrapper.findAll('button').find((b) => b.text() === 'Lưu thay đổi')
    expect(save.attributes('disabled')).toBeDefined()
  })

  it('reorders by drag and drop, toggles extra topic, and saves the new order', async () => {
    expertLearningPathService.replaceTopics.mockResolvedValue({ ...path, recalculated_students: 2 })
    const wrapper = mount(PathTopicEditor, { props: { path } })
    const rows = wrapper.findAll('li')
    const transfer = { setData: vi.fn(), effectAllowed: '' }
    await rows[1].trigger('dragstart', { dataTransfer: transfer })
    await rows[0].trigger('dragover')
    await rows[0].trigger('drop')
    expect(titles(wrapper)).toEqual(['Gia đình', 'Chào hỏi', 'Bài hát'])

    await wrapper.findAll('input[type="checkbox"]')[1].setValue(true)
    await wrapper.findAll('button').find((b) => b.text() === 'Lưu thay đổi').trigger('click')
    await flushPromises()

    expect(expertLearningPathService.replaceTopics).toHaveBeenCalledWith(5, [
      { lesson_id: 2, is_optional: false },
      { lesson_id: 1, is_optional: true },
      { lesson_id: 3, is_optional: true },
    ])
    expect(wrapper.emitted('saved')).toHaveLength(1)
  })

  it('shows unavailable lessons greyed out with the reason and does not add them', async () => {
    expertLearningPathService.selectableLessons.mockResolvedValue([
      { id: 10, title: 'Bài sẵn sàng', word_count: 3, selectable: true },
      { id: 11, title: 'Các loại trái cây', word_count: 3, selectable: false, unavailable_reason: 'Lỗi tạo âm thanh — hãy tạo lại âm thanh' },
    ])
    const wrapper = mount(PathTopicEditor, { props: { path } })
    await wrapper.findAll('button').find((b) => b.text().includes('Thêm chủ đề')).trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Lỗi tạo âm thanh — hãy tạo lại âm thanh')
    const blocked = wrapper.find('[aria-label^="Các loại trái cây — chưa thêm được"]')
    expect(blocked.attributes('disabled')).toBeDefined()
    await blocked.trigger('click')
    await wrapper.find('[aria-label="Thêm Bài sẵn sàng"]').trigger('click')
    expect(titles(wrapper)).toEqual(['Chào hỏi', 'Gia đình', 'Bài hát', 'Bài sẵn sàng'])
  })

  it('removes a topic', async () => {
    const wrapper = mount(PathTopicEditor, { props: { path } })
    await wrapper.find('[aria-label="Bỏ Gia đình khỏi lộ trình"]').trigger('click')
    expect(titles(wrapper)).toEqual(['Chào hỏi', 'Bài hát'])
  })
})
