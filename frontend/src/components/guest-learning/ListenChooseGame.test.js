import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'

vi.mock('../../services/listenChooseService', async (importOriginal) => {
  const actual = await importOriginal()
  return { ...actual, fetchListenChooseGame: vi.fn(), fetchWordAudioUrl: vi.fn() }
})

const service = await import('../../services/listenChooseService')
const { buildRounds, starsFor, getBestScore, saveBestScore, fetchListenChooseGame, fetchWordAudioUrl, ROUNDS_PER_GAME } = service
const ListenChooseGame = (await import('./ListenChooseGame.vue')).default

const w = (key, text) => ({ key, text, emoji: '🙂', meaning: `nghĩa ${text}` })
const GAME = {
  groups: [
    { key: 'n-l', title: 'n hay l', hint: 'Mẹo n/l' },
    { key: 'tr-ch', title: 'tr hay ch', hint: 'Mẹo tr/ch' },
  ],
  pairs: [
    { group: 'n-l', words: [w('lo', 'lo'), w('no', 'no')] },
    { group: 'n-l', words: [w('lon', 'lon'), w('non', 'non')] },
    { group: 'tr-ch', words: [w('tre', 'tre'), w('che', 'che')] },
  ],
}

const router = createRouter({
  history: createMemoryHistory(),
  routes: [
    { path: '/', name: 'GuestLearning', component: { template: '<div />' } },
    { path: '/register', name: 'Register', component: { template: '<div />' } },
    { path: '/login', name: 'Login', component: { template: '<div />' } },
  ],
})

describe('listenChooseService', () => {
  it('buildRounds chỉ lấy nhóm đã chọn, không lặp cặp khi còn cặp mới', () => {
    const rounds = buildRounds(GAME.pairs, ['n-l'], 4)
    expect(rounds).toHaveLength(4)
    expect(rounds.every((r) => r.group === 'n-l')).toBe(true)
    const firstTwo = rounds.slice(0, 2).map((r) => r.options.map((o) => o.key).sort().join())
    expect(new Set(firstTwo).size).toBe(2)
    for (const r of rounds) expect(r.options.map((o) => o.key)).toContain(r.answer.key)
    expect(buildRounds(GAME.pairs, ['s-x'])).toEqual([])
  })

  it('starsFor và kỷ lục lưu trên máy', () => {
    expect([starsFor(8, 8), starsFor(5, 8), starsFor(2, 8), starsFor(0, 0)]).toEqual([3, 2, 1, 0])
    localStorage.clear()
    expect(getBestScore()).toBe(0)
    expect(saveBestScore(5)).toBe(true)
    expect(saveBestScore(4)).toBe(false)
    expect(getBestScore()).toBe(5)
  })
})

describe('ListenChooseGame', () => {
  let played

  beforeEach(() => {
    localStorage.clear()
    played = []
    fetchListenChooseGame.mockResolvedValue(GAME)
    fetchWordAudioUrl.mockImplementation(async (key) => `https://audio.test/${key}.wav`)
    vi.stubGlobal('Audio', class {
      constructor(url) { this.url = url }
      play() { played.push(this.url); return Promise.resolve() }
      pause() {}
    })
  })

  afterEach(() => vi.unstubAllGlobals())

  async function mountGame() {
    const wrapper = mount(ListenChooseGame, { global: { plugins: [router] } })
    await flushPromises()
    return wrapper
  }

  const startButton = (wrapper) => wrapper.findAll('button').find((b) => b.text().includes('Bắt đầu chơi'))

  it('chơi hết một lượt: phát âm từ cần chọn, chấm đúng/sai và hiện kết quả', async () => {
    const wrapper = await mountGame()
    expect(wrapper.text()).toContain('n hay l')
    await startButton(wrapper).trigger('click')
    await flushPromises()
    expect(played).toHaveLength(1)

    let mistakes = 0
    for (let i = 0; i < ROUNDS_PER_GAME; i += 1) {
      const answerKey = played.at(-1).match(/test\/(.+)\.wav/)[1]
      const options = wrapper.findAll('button[aria-label^="Chọn "]')
      expect(options).toHaveLength(2)
      // Câu đầu chọn sai để kiểm tra mẹo phân biệt, các câu sau chọn đúng.
      const wrong = i === 0
      const target = options.find((o) => (o.text().split(/\s+/).includes(answerKey)) !== wrong)
      await target.trigger('click')
      if (wrong) {
        mistakes += 1
        expect(wrapper.text()).toContain('Chưa đúng')
        expect(wrapper.text()).toMatch(/Mẹo (n\/l|tr\/ch)/)
      } else {
        expect(wrapper.text()).toContain('Đúng rồi!')
      }
      await wrapper.findAll('button').find((b) => /Câu tiếp theo|Xem kết quả/.test(b.text())).trigger('click')
      await flushPromises()
    }

    expect(wrapper.text()).toContain(`Bé đúng ${ROUNDS_PER_GAME - mistakes}/${ROUNDS_PER_GAME} câu`)
    expect(wrapper.text()).toContain('Kỷ lục mới!')
    expect(wrapper.text()).toContain('Ôn lại các từ bé chọn nhầm')
    expect(getBestScore()).toBe(ROUNDS_PER_GAME - mistakes)
  })

  it('không chọn nhóm nào thì không bắt đầu được', async () => {
    const wrapper = await mountGame()
    for (const title of ['n hay l', 'tr hay ch']) {
      await wrapper.findAll('button').find((b) => b.text().includes(title)).trigger('click')
    }
    expect(startButton(wrapper).attributes('disabled')).toBeDefined()
    expect(wrapper.text()).toContain('Chọn ít nhất một nhóm âm')
  })

  it('máy chủ chưa có audio thì dùng giọng đọc của thiết bị', async () => {
    fetchWordAudioUrl.mockRejectedValue(new Error('503'))
    const spoken = []
    vi.stubGlobal('SpeechSynthesisUtterance', class { constructor(text) { this.text = text } })
    window.speechSynthesis = { speak: (u) => spoken.push(u), cancel: () => {} }
    const wrapper = await mountGame()
    await startButton(wrapper).trigger('click')
    await flushPromises()
    expect(spoken).toHaveLength(1)
    expect(spoken[0].lang).toBe('vi-VN')
    delete window.speechSynthesis
  })

  it('lỗi tải trò chơi thì cho thử lại', async () => {
    fetchListenChooseGame.mockRejectedValueOnce(new Error('down'))
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const wrapper = await mountGame()
    expect(wrapper.text()).toContain('Chưa tải được trò chơi')
    await wrapper.findAll('button').find((b) => b.text() === 'Thử lại').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Bắt đầu chơi')
  })
})
