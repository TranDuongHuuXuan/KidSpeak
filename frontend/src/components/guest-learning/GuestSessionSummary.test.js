import { beforeEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import GuestSessionSummary from './GuestSessionSummary.vue'
import { badgeFor, buildSessionSummary } from '../../services/guestSessionSummary'
import { getGuestWordProgress, recordGuestResult } from '../../services/guestProgress'

const router = createRouter({
  history: createMemoryHistory(),
  routes: [
    { path: '/', name: 'Home', component: { template: '<div />' } },
    { path: '/register', name: 'Register', component: { template: '<div />' } },
    { path: '/login', name: 'Login', component: { template: '<div />' } },
  ],
})

const words = [
  { id: '1', vocabularyId: 1, word: 'con mèo' },
  { id: '2', vocabularyId: 2, word: 'quả na' },
  { id: '3', vocabularyId: 3, word: 'cái lá' },
]
const components = (initial, final, tone) => [
  { key: 'initial', score: initial }, { key: 'final', score: final }, { key: 'tone', score: tone },
]

beforeEach(() => localStorage.clear())

describe('guestProgress lưu điểm từng phần của lượt tốt nhất', () => {
  it('giữ điểm âm đầu / vần / thanh theo lượt có điểm cao nhất', () => {
    recordGuestResult({ lessonId: 1, vocabularyId: 1, word: 'con mèo', overall: 60, receipt: 'r1', components: components(50, 70, 60) })
    recordGuestResult({ lessonId: 1, vocabularyId: 1, word: 'con mèo', overall: 40, receipt: 'r2', components: components(10, 10, 10) })
    expect(getGuestWordProgress(1)).toMatchObject({ best: 60, attempts: 2, receipt: 'r1', parts: { initial: 50, final: 70, tone: 60 } })
  })
})

describe('buildSessionSummary', () => {
  it('tính điểm trung bình, chia từ tốt / cần luyện và tìm phần còn yếu', () => {
    const progress = {
      1: { best: 95, attempts: 1, parts: { initial: 95, final: 95, tone: 95 } },
      2: { best: 55, attempts: 3, parts: { initial: 80, final: 70, tone: 20 } },
      3: { best: 40, attempts: 2, parts: { initial: 30, final: 60, tone: 30 } },
    }
    const summary = buildSessionSummary(words, (w) => progress[w.vocabularyId])
    expect(summary).toMatchObject({ count: 3, attempts: 6, average: 63 })
    expect(summary.badge.title).toBe('Bé chăm chỉ')
    expect(summary.good.map((i) => i.word)).toEqual(['con mèo'])
    expect(summary.needsPractice.map((i) => [i.word, i.index])).toEqual([['cái lá', 2], ['quả na', 1]])
    expect(summary.weakPart).toMatchObject({ key: 'tone', label: 'Thanh điệu', score: 48 })
  })

  it('không có phần yếu khi mọi phần ≥ 70, không có dữ liệu thì trả null', () => {
    const summary = buildSessionSummary(words.slice(0, 1), () => ({ best: 92, attempts: 1, parts: { initial: 90, final: 95, tone: 88 } }))
    expect(summary.weakPart).toBeNull()
    expect(summary.badge.title).toBe('Siêu sao phát âm')
    expect(buildSessionSummary(words, () => null)).toBeNull()
    // Tiến độ cũ chưa có điểm từng phần vẫn tổng kết được
    expect(buildSessionSummary(words.slice(0, 1), () => ({ best: 30 })).weakPart).toBeNull()
    expect([badgeFor(70).title, badgeFor(0).title]).toEqual(['Bé nói giỏi', 'Mầm non dũng cảm'])
  })
})

describe('GuestSessionSummary', () => {
  it('hiển thị phiếu và chuyển tới từ cần luyện', async () => {
    const summary = buildSessionSummary(words, (w) => ({
      1: { best: 88, attempts: 1, parts: { initial: 90, final: 90, tone: 85 } },
      2: { best: 52, attempts: 2, parts: { initial: 40, final: 80, tone: 75 } },
      3: { best: 75, attempts: 1, parts: { initial: 70, final: 80, tone: 75 } },
    })[w.vocabularyId])
    const wrapper = mount(GuestSessionSummary, {
      props: { summary, topicTitle: 'Con vật', lockedWordCount: 4 },
      global: { plugins: [router] },
    })
    const text = wrapper.text()
    expect(text).toContain('PHIẾU TỔNG KẾT · CON VẬT')
    expect(text).toContain('72')
    expect(text).toContain('Huy hiệu «Bé nói giỏi»')
    expect(text).toContain('con mèo88 điểm')
    expect(text).toContain('Âm đầu là phần bé cần chú ý nhất (67 điểm)')
    expect(text).toContain('luyện thêm 4 từ còn lại')
    await wrapper.get('button[aria-label="Luyện lại từ quả na"]').trigger('click')
    expect(wrapper.emitted('practice')).toEqual([[1]])
  })
})
