import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'

vi.mock('../../services/expertLessonService', () => ({
  expertLessonService: { listCategories: vi.fn(), listLessons: vi.fn() },
}))
vi.mock('../../services/learningResourceService', () => ({
  learningResourceService: { vocabularyOptions: vi.fn(), attach: vi.fn() },
}))

const { expertLessonService } = await import('../../services/expertLessonService')
const { learningResourceService } = await import('../../services/learningResourceService')
const ResourceAttachModal = (await import('./ResourceAttachModal.vue')).default

enableAutoUnmount(afterEach)

const resource = { id: 9, name: 'Ảnh con mèo', type: 'image', usages: [] }

beforeEach(() => {
  vi.clearAllMocks()
  document.body.innerHTML = ''
  expertLessonService.listCategories.mockResolvedValue({ data: [{ id: 1, name: 'Động vật' }, { id: 2, name: 'Màu sắc' }] })
  expertLessonService.listLessons.mockResolvedValue({ data: [{ id: 11, title: 'Thú cưng' }, { id: 12, title: 'Thú rừng' }] })
  learningResourceService.vocabularyOptions.mockResolvedValue([{ id: 101, word: 'con mèo', lesson_id: 11, lesson_title: 'Thú cưng' }])
  learningResourceService.attach.mockResolvedValue({ ...resource, usages: [{}] })
})

async function open() {
  const wrapper = mount(ResourceAttachModal, { props: { modelValue: false, resource }, attachTo: document.body })
  await wrapper.setProps({ modelValue: true })
  await flushPromises()
  return wrapper
}

const body = () => document.body
const button = (text) => [...body().querySelectorAll('button')].find((b) => b.textContent.trim().startsWith(text))
const submitLabel = () => body().querySelector('button[type="submit"]').textContent.trim()
async function click(el) {
  el.click()
  await flushPromises()
}
async function submit() {
  body().querySelector('form').dispatchEvent(new Event('submit', { cancelable: true }))
  await flushPromises()
}

describe('ResourceAttachModal: Chủ đề → Bài học → Từ vựng', () => {
  it('đi đủ 3 cấp, bước từ vựng chỉ lấy từ của bài học đã chọn', async () => {
    const wrapper = await open()
    expect(button('Chọn bài học →')).toBeUndefined()
    await click(button('Động vật'))
    expect(submitLabel()).toBe('Đính kèm vào chủ đề này')

    await click(button('Chọn bài học →'))
    expect(expertLessonService.listLessons).toHaveBeenCalledWith({ skip: 0, limit: 100, category_id: 1 })
    expect(body().textContent).toContain('Thú rừng')
    expect(body().querySelector('button[type="submit"]').disabled).toBe(true) // chưa chọn bài
    expect(button('Chọn từ vựng →')).toBeUndefined() // phải chọn bài học trước

    await click(button('Thú cưng'))
    expect(submitLabel()).toBe('Đính kèm vào bài học này')
    await click(button('Chọn từ vựng →'))
    expect(learningResourceService.vocabularyOptions).toHaveBeenCalledWith(1, '', 11)
    expect(body().textContent).toContain('Bài học “Thú cưng”')

    const radio = body().querySelector('input[name="attach-vocab"]')
    radio.checked = true
    radio.dispatchEvent(new Event('change'))
    await flushPromises()
    expect(submitLabel()).toBe('Đính kèm vào từ vựng')
    await submit()
    expect(learningResourceService.attach).toHaveBeenCalledWith(9, { targetType: 'VOCABULARY', targetId: 101 })
    expect(wrapper.emitted('update:modelValue')).toEqual([[false]])
  })

  it('đính kèm vào bài học', async () => {
    await open()
    await click(button('Động vật'))
    await click(button('Chọn bài học →'))
    await click(button('Thú rừng'))
    await submit()
    expect(learningResourceService.attach).toHaveBeenCalledWith(9, { targetType: 'LESSON', targetId: 12 })
  })

  it('quay lại cấp trên từ đường dẫn đã chọn', async () => {
    await open()
    await click(button('Động vật'))
    await click(button('Chọn bài học →'))
    await click(button('Thú cưng'))
    await click(button('Chọn từ vựng →'))
    await click(button('Bài học “Thú cưng”'))
    expect(submitLabel()).toBe('Đính kèm vào bài học này')
    await click(button('Chủ đề “Động vật”'))
    expect(submitLabel()).toBe('Đính kèm vào chủ đề này')
    await submit()
    expect(learningResourceService.attach).toHaveBeenCalledWith(9, { targetType: 'CATEGORY', targetId: 1 })
  })

  it('chủ đề chưa có bài học', async () => {
    expertLessonService.listLessons.mockResolvedValueOnce({ data: [] })
    await open()
    await click(button('Màu sắc'))
    await click(button('Chọn bài học →'))
    expect(body().textContent).toContain('Chủ đề này chưa có bài học.')
  })
})
