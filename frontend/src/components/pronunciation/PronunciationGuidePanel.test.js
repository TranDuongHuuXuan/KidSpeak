import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import PronunciationGuidePanel from './PronunciationGuidePanel.vue'
import { rhymeSpeech } from './toneGuide'

const meo = { text: 'mèo', valid: true, initial: 'm', initialName: 'mờ', rhyme: 'eo', rhymeToned: 'èo', base: 'meo', tone: 'huyen', toneName: 'huyền', spelling: ['mờ', 'eo', 'meo', 'huyền', 'mèo'] }
const an = { text: 'ăn', valid: true, initial: '', initialName: null, rhyme: 'ăn', rhymeToned: 'ăn', base: 'ăn', tone: 'ngang', toneName: 'ngang', spelling: ['ă', 'nờ', 'ăn'] }

const emptyGuide = { initial: null, final: null, tone: null, mouthShape: null, commonMistakes: [] }
const makeWord = (syllables, guide = emptyGuide) => ({ id: '1', word: syllables.map((s) => s.text).join(' '), syllables, pronunciationGuide: guide })

let spoken
beforeEach(() => {
  spoken = []
  window.speechSynthesis = { speak: vi.fn((request) => spoken.push(request.text)), cancel: vi.fn() }
  window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text } }
})
afterEach(() => {
  delete window.speechSynthesis
  delete window.SpeechSynthesisUtterance
})

describe('PronunciationGuidePanel', () => {
  it('hiện khối âm đầu + vần + thanh + cả tiếng, kèm lời gợi ý thanh điệu', () => {
    const wrapper = mount(PronunciationGuidePanel, { props: { word: makeWord([meo]) } })
    expect(wrapper.find('[data-test="tile-initial"]').text()).toContain('m')
    expect(wrapper.find('[data-test="tile-initial"]').text()).toContain('mờ')
    expect(wrapper.find('[data-test="tile-rhyme"]').text()).toContain('eo')
    expect(wrapper.find('[data-test="tile-tone"]').text()).toContain('huyền')
    expect(wrapper.find('[data-test="tile-tone"] path').attributes('d')).toBe('M6 10 L42 22')
    expect(wrapper.find('[data-test="tone-hint"]').text()).toBe('Giọng đi xuống nhẹ nhàng.')
    expect(wrapper.text()).toContain('mờ – eo – meo – huyền – mèo')
  })

  it('bấm từng khối thì đọc đúng phần đó bằng giọng tiếng Việt', async () => {
    const wrapper = mount(PronunciationGuidePanel, { props: { word: makeWord([meo]) } })
    await wrapper.find('[data-test="tile-initial"]').trigger('click')
    await wrapper.find('[data-test="tile-rhyme"]').trigger('click')
    await wrapper.find('[data-test="tile-tone"]').trigger('click')
    await wrapper.find('[data-test="tile-whole"]').trigger('click')
    expect(spoken).toEqual(['mờ', 'eo', 'thanh huyền', 'mèo'])
  })

  it('tiếng không có âm đầu hiện ô trống, mỗi tiếng của từ nhiều tiếng một hàng', () => {
    const wrapper = mount(PronunciationGuidePanel, { props: { word: makeWord([meo, an]) } })
    expect(wrapper.findAll('[data-test="syllable-row"]')).toHaveLength(2)
    expect(wrapper.find('[data-test="tile-initial-empty"]').exists()).toBe(true)
  })

  it('không còn chữ "đang cập nhật"; ô chuyên gia chỉ hiện khi có dữ liệu', () => {
    const empty = mount(PronunciationGuidePanel, { props: { word: makeWord([meo]) } })
    expect(empty.text()).not.toContain('đang được cập nhật')
    expect(empty.text()).not.toContain('không tự suy đoán')
    expect(empty.find('[data-test="expert-notes"]').exists()).toBe(false)

    const withNotes = mount(PronunciationGuidePanel, {
      props: { word: makeWord([meo], { ...emptyGuide, mouthShape: 'Mở miệng vừa.', commonMistakes: ['Đọc thành "mèo" ngang'] }) },
    })
    const notes = withNotes.find('[data-test="expert-notes"]')
    expect(notes.text()).toContain('Mở miệng vừa.')
    expect(notes.text()).toContain('Coi chừng nhầm nhé')
    expect(notes.text()).not.toContain('Âm đầu')
  })

  it('chưa có dữ liệu tách tiếng thì nhắc bé nghe đọc mẫu', () => {
    const wrapper = mount(PronunciationGuidePanel, { props: { word: makeWord([]) } })
    expect(wrapper.find('[data-test="guide-fallback"]').exists()).toBe(true)
  })
})

describe('rhymeSpeech', () => {
  it('vần có âm cuối c/ch/p/t đọc kèm thanh, vần khác đọc không dấu', () => {
    expect(rhymeSpeech({ rhyme: 'oc', rhymeToned: 'ọc' })).toBe('ọc')
    expect(rhymeSpeech({ rhyme: 'ach', rhymeToned: 'ách' })).toBe('ách')
    expect(rhymeSpeech({ rhyme: 'eo', rhymeToned: 'èo' })).toBe('eo')
  })
})
