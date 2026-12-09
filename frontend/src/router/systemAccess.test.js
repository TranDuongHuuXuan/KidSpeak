import { beforeEach, describe, expect, it, vi } from 'vitest'

const auth = { role: 'STUDENT', dashboardName: 'StudentDashboard' }
vi.mock('../stores/authStore', () => ({ authStore: auth }))
vi.mock('../api/axios', () => ({ default: { get: vi.fn() } }))
vi.mock('../composable/useToast', () => ({ toast: { info: vi.fn() } }))

const apiClient = (await import('../api/axios')).default
const { toast } = await import('../composable/useToast')
const { systemStatusStore } = await import('../stores/systemStatusStore')
const { systemAccessRedirect } = await import('./systemAccess')

function status({ maintenance = false, features = {} } = {}) {
  const all = {
    'student.pronunciation': { role: 'STUDENT', label: 'Luyện phát âm', state: 'active', message: '' },
    'student.teachers': { role: 'STUDENT', label: 'Đăng ký giáo viên', state: 'active', message: '' },
    'expert.resources': { role: 'EXPERT', label: 'Kho học liệu', state: 'active', message: '' },
    chat: { role: 'ALL', label: 'Tin nhắn', state: 'active', message: '' },
  }
  for (const [key, state] of Object.entries(features)) all[key] = { ...all[key], state }
  apiClient.get.mockResolvedValue({
    data: { maintenance: { enabled: maintenance, message: 'Đang nâng cấp', until: null }, features: all },
  })
}

const route = (name, extra = {}) => ({ name, fullPath: `/x/${name}`, query: {}, ...extra })

beforeEach(() => {
  vi.clearAllMocks()
  systemStatusStore.reset()
  Object.assign(auth, { role: 'STUDENT', dashboardName: 'StudentDashboard' })
})

describe('systemAccessRedirect', () => {
  it('allows everything when nothing is blocked', async () => {
    status()
    expect(await systemAccessRedirect(route('StudentPronunciation'))).toBeNull()
    expect(apiClient.get).toHaveBeenCalledWith('/system/status', { skipAuth: true })
  })

  it('keeps the page of a feature under maintenance (the layout shows the maintenance panel)', async () => {
    status({ features: { 'student.pronunciation': 'maintenance' } })
    expect(await systemAccessRedirect(route('StudentPronunciationPractice'))).toBeNull()
  })

  it('old full-screen feature maintenance links go back to the page itself', async () => {
    status({ features: { 'student.pronunciation': 'maintenance' } })
    const old = route('Maintenance', { query: { feature: 'student.pronunciation', redirect: '/student/pronunciation' } })
    expect(await systemAccessRedirect(old)).toBe('/student/pronunciation')
  })

  it('sends a disabled feature back to the dashboard with a toast', async () => {
    status({ features: { 'student.teachers': 'off' } })
    expect(await systemAccessRedirect(route('StudentTeacherDirectory'))).toEqual({ name: 'StudentDashboard' })
    expect(toast.info).toHaveBeenCalled()
  })

  it('ignores features of another role', async () => {
    status({ features: { 'expert.resources': 'off' } })
    expect(await systemAccessRedirect(route('StudentDashboard'))).toBeNull()
  })

  it('global maintenance blocks every page except the maintenance screen', async () => {
    status({ maintenance: true })
    expect(await systemAccessRedirect(route('StudentDashboard'))).toEqual({
      name: 'Maintenance', query: { redirect: '/x/StudentDashboard' },
    })
    expect(await systemAccessRedirect(route('Maintenance'))).toBeNull()
  })

  it('leaves the maintenance screen once maintenance is over', async () => {
    status()
    expect(await systemAccessRedirect(route('Maintenance', { query: { redirect: '/student/results' } }))).toBe('/student/results')
    expect(await systemAccessRedirect(route('Maintenance', { query: { redirect: '//evil.example' } }))).toEqual({ name: 'StudentDashboard' })
  })

  it('admin is never blocked and never loads the status', async () => {
    Object.assign(auth, { role: 'ADMIN', dashboardName: 'AdminDashboard' })
    status({ maintenance: true })
    expect(await systemAccessRedirect(route('AdminUsers'))).toBeNull()
    expect(await systemAccessRedirect(route('Maintenance'))).toEqual({ name: 'AdminDashboard' })
    expect(apiClient.get).not.toHaveBeenCalled()
  })

  it('keeps everything open when the status request fails', async () => {
    apiClient.get.mockRejectedValue(new Error('offline'))
    expect(await systemAccessRedirect(route('StudentPronunciation'))).toBeNull()
  })

  it('shared chat feature (role ALL) applies to students and experts', async () => {
    status({ features: { chat: 'off' } })
    expect(await systemAccessRedirect(route('StudentMessages'))).toEqual({ name: 'StudentDashboard' })
    Object.assign(auth, { role: 'EXPERT', dashboardName: 'ExpertDashboard' })
    expect(await systemAccessRedirect(route('ExpertMessages'))).toEqual({ name: 'ExpertDashboard' })
  })
})
