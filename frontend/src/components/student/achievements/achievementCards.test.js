import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import AchievementBadgesCard from './AchievementBadgesCard.vue'
import LearningHistoryCard from './LearningHistoryCard.vue'

const todayKey = () => {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

describe('achievement cards with backend data', () => {
  it('renders the activity heatmap and describes a day on hover', async () => {
    const wrapper = mount(LearningHistoryCard, { props: { available: true, days: [{ date: todayKey(), practice_count: 4, lessons_completed: 1 }] } })
    const active = wrapper.findAll('[role="gridcell"]').filter((cell) => cell.classes().includes('bg-emerald-400'))
    expect(active).toHaveLength(1)
    await active[0].trigger('mouseenter')
    expect(wrapper.text()).toContain('4 lần luyện, 1 bài hoàn thành')
    expect(wrapper.findAll('[role="gridcell"]').length).toBeLessThanOrEqual(84)
  })

  it('shows earned badges highlighted and unfinished ones muted with progress', () => {
    const wrapper = mount(AchievementBadgesCard, { props: { available: true, badges: [
      { id: 1, icon: '📚', name: 'Bé chăm học', description: 'Học 5 ngày', earned: true },
      { id: 2, icon: '🎤', name: 'Siêu luyện âm', description: 'Luyện 50 từ', earned: false, progress: 0.4 },
    ] } })
    expect(wrapper.text()).toContain('Đã đạt')
    expect(wrapper.find('[role="progressbar"]').attributes('aria-valuenow')).toBe('40')
  })
})
