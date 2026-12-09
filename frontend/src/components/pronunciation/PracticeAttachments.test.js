import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'

vi.mock('../../api/axios', () => ({ default: { get: vi.fn() } }))

const apiClient = (await import('../../api/axios')).default
const {
  fetchLessonResources, fileExtension, formatFileSize, resourceKind, topicResources, wordResources,
} = await import('../../services/studentLessonResourceService')
const AttachmentList = (await import('./AttachmentList.vue')).default
const PracticeAttachments = (await import('./PracticeAttachments.vue')).default
const StudentVocabularyCard = (await import('../student/StudentVocabularyCard.vue')).default

const raw = [
  { id: 1, name: 'Hướng dẫn chủ đề', resource_type: 'DOCUMENT', mime_type: 'application/pdf', file_size: 204800, scope: 'CATEGORY', vocabulary_ids: [], url: 'https://m.test/r/guide.pdf?sig=1', download_url: 'https://m.test/r/guide.pdf?dl=1' },
  { id: 2, name: 'Bài hát', resource_type: 'AUDIO', mime_type: 'audio/mpeg', file_size: 3145728, scope: 'LESSON', vocabulary_ids: [], url: 'https://m.test/r/song.mp3?sig=1', download_url: 'https://m.test/r/song.mp3?dl=1' },
  { id: 3, name: 'Phiếu bài tập', resource_type: 'DOCUMENT', mime_type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', file_size: 900, scope: 'LESSON', vocabulary_ids: [], url: 'https://m.test/r/bt.docx?sig=1', download_url: 'https://m.test/r/bt.docx?dl=1' },
  { id: 4, name: 'Video con mèo', resource_type: 'VIDEO', mime_type: 'video/mp4', file_size: 5000, scope: 'VOCABULARY', vocabulary_ids: [10], url: 'https://m.test/r/cat.mp4?sig=1', download_url: 'https://m.test/r/cat.mp4?dl=1' },
  { id: 5, name: 'Ảnh con chó', resource_type: 'IMAGE', mime_type: 'image/png', file_size: 5000, scope: 'VOCABULARY', vocabulary_ids: [10, 11], url: 'https://m.test/r/dog.png?sig=1', download_url: 'https://m.test/r/dog.png?dl=1' },
]

async function load() {
  apiClient.get.mockResolvedValueOnce({ data: raw })
  return fetchLessonResources(7)
}

describe('studentLessonResourceService', () => {
  it('gọi API theo bài, chuẩn hóa và chia tài liệu theo nơi giảng viên đính', async () => {
    const items = await load()
    expect(apiClient.get).toHaveBeenCalledWith('/student/lessons/7/resources')
    expect(items[3]).toMatchObject({ resourceType: 'VIDEO', vocabularyIds: ['10'], downloadUrl: 'https://m.test/r/cat.mp4?dl=1' })
    expect(items.map(resourceKind)).toEqual(['viewable', 'audio', 'download', 'video', 'image'])
    expect([fileExtension(items[0]), fileExtension(items[2])]).toEqual(['PDF', 'DOCX'])
    expect([formatFileSize(900), formatFileSize(204800), formatFileSize(3145728)]).toEqual(['900 B', '200 KB', '3 MB'])

    expect(topicResources(items).map((i) => i.id)).toEqual([1, 2, 3])
    expect(wordResources(items, '10').map((i) => i.id)).toEqual([4, 5])
    expect(wordResources(items, 11).map((i) => i.id)).toEqual([5])
    expect(wordResources(items, '99')).toEqual([])
  })
})

describe('AttachmentList', () => {
  it('mỗi loại tài liệu có cách mở phù hợp', async () => {
    const wrapper = mount(AttachmentList, { props: { items: await load() } })
    expect(wrapper.text()).toContain('PDF · 200 KB')
    // PDF: Xem (tab mới) + Tải về; docx: chỉ Tải về
    const links = wrapper.findAll('a').map((a) => [a.text(), a.attributes('href')])
    expect(links).toContainEqual(['Xem', 'https://m.test/r/guide.pdf?sig=1'])
    expect(links).toContainEqual(['Tải về', 'https://m.test/r/bt.docx?dl=1'])
    expect(links.filter(([, href]) => href.includes('bt.docx'))).toHaveLength(1)
    expect(wrapper.find('img').attributes('src')).toBe('https://m.test/r/dog.png?sig=1')

    // Audio / video phát ngay trên trang, mở cái này thì đóng cái kia
    await wrapper.findAll('button').find((b) => b.text() === 'Nghe').trigger('click')
    expect(wrapper.find('audio').attributes('src')).toBe('https://m.test/r/song.mp3?sig=1')
    await wrapper.findAll('button').find((b) => b.text() === 'Xem video').trigger('click')
    expect(wrapper.find('video').attributes('src')).toBe('https://m.test/r/cat.mp4?sig=1')
    expect(wrapper.find('audio').exists()).toBe(false)
  })
})

describe('PracticeAttachments', () => {
  it('hiện tiêu đề, số tài liệu; trống thì báo hoặc ẩn hẳn', async () => {
    const items = topicResources(await load())
    const wrapper = mount(PracticeAttachments, { props: { items, title: 'Tài liệu đính kèm của chủ đề' } })
    expect(wrapper.text()).toContain('Tài liệu đính kèm của chủ đề')
    expect(wrapper.text()).toContain('3 tài liệu')

    const empty = mount(PracticeAttachments, { props: { items: [], emptyText: 'Chưa có tài liệu cho chủ đề này.' } })
    expect(empty.text()).toContain('Chưa có tài liệu cho chủ đề này.')
    const hidden = mount(PracticeAttachments, { props: { items: [], hideWhenEmpty: true } })
    expect(hidden.find('section').exists()).toBe(false)
  })

  it('lỗi tải thì cho thử lại (kể cả khi ẩn lúc trống)', async () => {
    const failed = mount(PracticeAttachments, { props: { error: 'Chưa tải được tài liệu đính kèm.', hideWhenEmpty: true } })
    await failed.get('button').trigger('click')
    expect(failed.emitted('retry')).toHaveLength(1)
  })
})

describe('StudentVocabularyCard', () => {
  const word = { id: '10', word: 'con mèo', images: [], phonetic: '', audioUrl: 'x.wav', attempts: 0, bestScore: null }

  it('từ có tài liệu: bấm «Tài liệu (n)» để mở danh sách của riêng từ đó', async () => {
    const attachments = wordResources(await load(), '10')
    const wrapper = mount(StudentVocabularyCard, { props: { word, number: 1, attachments } })
    const toggle = wrapper.findAll('button').find((b) => b.text().includes('Tài liệu (2)'))
    expect(wrapper.text()).not.toContain('Video con mèo')
    await toggle.trigger('click')
    expect(toggle.attributes('aria-expanded')).toBe('true')
    expect(wrapper.text()).toContain('Tài liệu của từ «con mèo»')
    expect(wrapper.text()).toContain('Video con mèo')
    await toggle.trigger('click')
    expect(wrapper.text()).not.toContain('Video con mèo')
  })

  it('từ không có tài liệu thì không hiện nút', () => {
    const wrapper = mount(StudentVocabularyCard, { props: { word, number: 1 } })
    expect(wrapper.text()).not.toContain('Tài liệu (')
  })
})
