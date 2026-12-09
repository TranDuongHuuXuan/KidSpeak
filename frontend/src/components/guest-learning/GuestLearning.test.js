import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'

vi.mock('../../services/guestLearningService', () => ({
  fetchGuestTopics: vi.fn(),
  scoreGuestWord: vi.fn(),
}))
vi.mock('../../composable/useAudioRecorder', async () => {
  const { ref } = await import('vue')
  return {
    useAudioRecorder: () => ({
      isRequesting: ref(false), isRecording: ref(false), isPlaying: ref(false), duration: ref(2),
      audioBlob: ref(new Blob(['x'], { type: 'audio/webm' })), hasRecording: ref(true), errorMessage: ref(''),
      startRecording: vi.fn(), stopRecording: vi.fn(), playRecording: vi.fn(), reset: vi.fn(),
    }),
  }
})

const { fetchGuestTopics, scoreGuestWord } = await import('../../services/guestLearningService')
const { getGuestWordProgress } = await import('../../services/guestProgress')
const TopicSelection = (await import('./TopicSelection.vue')).default
const PronunciationPractice = (await import('./PronunciationPractice.vue')).default

const router = createRouter({
  history: createMemoryHistory(),
  routes: [
    { path: '/', name: 'Home', component: { template: '<div />' } },
    { path: '/guest-learning/:topicSlug?', name: 'GuestLearningTopic', component: { template: '<div />' } },
    { path: '/guest', name: 'GuestLearning', component: { template: '<div />' } },
    { path: '/guest-game', name: 'GuestListenChoose', component: { template: '<div />' } },
    { path: '/register', name: 'Register', component: { template: '<div />' } },
    { path: '/login', name: 'Login', component: { template: '<div />' } },
  ],
})

const word = (id, text) => ({
  id: String(id), vocabularyId: id, word: text, images: [], phonetic: '', audioUrl: null, spellingAudioUrl: null,
  syllables: [{ text, valid: true, initial: 'm', initialName: 'mờ', rhyme: 'eo', tone: 'huyen', toneName: 'huyền', spelling: ['mờ', 'eo', 'meo', 'huyền', text] }],
})

beforeEach(() => {
  localStorage.clear()
  vi.clearAllMocks()
})

describe('Học thử cho khách', () => {
  it('hiển thị chủ đề mở và chủ đề khóa kèm lượt chấm còn lại', async () => {
    fetchGuestTopics.mockResolvedValue({
      topics: [
        { id: 1, slug: '1', title: 'Con vật', free: true, wordCount: 10, freeWordCount: 5, image: '', description: '', categoryName: '' },
        { id: 2, slug: '2', title: 'Đồ vật', free: false, wordCount: 8, freeWordCount: 0, image: '', description: '', categoryName: '' },
      ],
      quota: { limit: 15, remaining: 12 },
    })
    const wrapper = mount(TopicSelection, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('Còn 12/15 lượt chấm hôm nay')
    expect(wrapper.text()).toContain('5/10 từ học thử')
    expect(wrapper.text()).toContain('Dành cho học sinh')
    expect(wrapper.text()).toContain('Còn 1 chủ đề đang chờ bé khám phá')
  })

  it('chấm điểm bằng AI, lưu điểm trên trình duyệt và trừ lượt', async () => {
    scoreGuestWord.mockResolvedValue({
      overall: 86, label: 'Chấm bằng AI', classification: 'good', components: [], transcription: 'mèo', syllables: [],
      strengths: 'Tốt', improvement: '', retryGuide: '', suggestion: '', receipt: 'bien-nhan', quota: { limit: 15, remaining: 14 },
    })
    const topic = { id: 1, slug: '1', title: 'Con vật', words: [word(10, 'mèo'), word(11, 'mè')], lockedWordCount: 3, quota: { limit: 15, remaining: 15 } }
    const wrapper = mount(PronunciationPractice, { props: { topic }, global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('mờ – eo – meo – huyền – mèo')
    expect(wrapper.text()).toContain('+3 từ')

    const confirm = wrapper.findAll('button').find((b) => b.text().includes('Chấm điểm') || b.text().includes('chấm'))
    await confirm.trigger('click')
    await flushPromises()
    expect(scoreGuestWord).toHaveBeenCalledWith(10, expect.any(Blob))
    expect(getGuestWordProgress(10)).toMatchObject({ best: 86, receipt: 'bien-nhan' })
    expect(wrapper.text()).toContain('14/15')
  })

  it('luyện xong mọi từ thì hiện phiếu tổng kết, bấm Luyện lại về đúng từ', async () => {
    scoreGuestWord.mockResolvedValue({
      overall: 45, label: 'Chấm bằng AI', classification: 'retry', transcription: 'mè', syllables: [],
      components: [{ key: 'initial', score: 90 }, { key: 'final', score: 80 }, { key: 'tone', score: 20 }],
      strengths: '', improvement: '', retryGuide: '', suggestion: '', receipt: 'bn', quota: { limit: 15, remaining: 14 },
    })
    const topic = { id: 1, slug: '1', title: 'Con vật', words: [word(10, 'mèo')], lockedWordCount: 0, quota: { limit: 15, remaining: 15 } }
    const wrapper = mount(PronunciationPractice, { props: { topic }, global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).not.toContain('PHIẾU TỔNG KẾT')
    await wrapper.findAll('button').find((b) => b.text().includes('Chấm điểm') || b.text().includes('chấm')).trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('PHIẾU TỔNG KẾT')
    expect(wrapper.text()).toContain('Huy hiệu «Mầm non dũng cảm»')
    expect(wrapper.text()).toContain('Luyện lại từ này')
    expect(wrapper.text()).toContain('Thanh điệu là phần bé cần chú ý nhất')
    await wrapper.get('button[aria-label="Luyện lại từ mèo"]').trigger('click')
    await flushPromises()
    // Về lại khung ghi âm của từ đó, kết quả cũ được ẩn đi
    expect(wrapper.text()).not.toContain('Luyện lại từ này')
  })

  it('hết lượt chấm thì mời đăng ký thay cho khung ghi âm', async () => {
    const topic = { id: 1, slug: '1', title: 'Con vật', words: [word(10, 'mèo')], lockedWordCount: 0, quota: { limit: 15, remaining: 0 } }
    const wrapper = mount(PronunciationPractice, { props: { topic }, global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('Bé đã dùng hết lượt chấm thử hôm nay')
    expect(wrapper.text()).toContain('Đăng ký miễn phí')
  })
})
