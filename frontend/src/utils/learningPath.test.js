import { describe, expect, it } from 'vitest'
import { detectNewlyOpenedLevels, levelState } from './learningPath'

function memoryStorage() {
  const data = {}
  return { getItem: (k) => data[k] ?? null, setItem: (k, v) => { data[k] = v } }
}
const overview = (levels) => ({
  experts: [{ expert_id: 3, expert_name: 'Lan', levels: levels.map(([level, status]) => ({ level, status })) }],
})

describe('detectNewlyOpenedLevels', () => {
  it('does not celebrate on the first visit (entry level)', () => {
    const storage = memoryStorage()
    expect(detectNewlyOpenedLevels(overview([['BASIC', 'IN_PROGRESS'], ['INTERMEDIATE', 'LOCKED']]), 1, storage)).toEqual([])
  })

  it('celebrates a level that opened since the last visit, only once', () => {
    const storage = memoryStorage()
    detectNewlyOpenedLevels(overview([['BASIC', 'IN_PROGRESS'], ['INTERMEDIATE', 'LOCKED']]), 1, storage)
    const after = overview([['BASIC', 'COMPLETED'], ['INTERMEDIATE', 'NOT_STARTED']])
    expect(detectNewlyOpenedLevels(after, 1, storage)).toEqual([{ expertName: 'Lan', level: 'INTERMEDIATE', label: 'Trung bình' }])
    expect(detectNewlyOpenedLevels(after, 1, storage)).toEqual([])
  })

  it('ignores skipped levels and survives blocked storage', () => {
    const storage = memoryStorage()
    detectNewlyOpenedLevels(overview([['BASIC', 'SKIPPED'], ['INTERMEDIATE', 'IN_PROGRESS']]), 1, storage)
    expect(detectNewlyOpenedLevels(overview([['BASIC', 'SKIPPED'], ['INTERMEDIATE', 'IN_PROGRESS']]), 1, storage)).toEqual([])
    const broken = { getItem: () => { throw new Error('blocked') }, setItem: () => { throw new Error('blocked') } }
    expect(detectNewlyOpenedLevels(overview([['BASIC', 'IN_PROGRESS']]), 1, broken)).toEqual([])
  })

  it('maps level status to icons', () => {
    expect(['COMPLETED', 'IN_PROGRESS', 'LOCKED', 'SKIPPED'].map((s) => levelState(s).icon)).toEqual(['✅', '▶️', '🔒', '⏭️'])
  })
})
