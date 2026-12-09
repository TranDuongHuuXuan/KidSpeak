import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

const google = { configured: true, render: vi.fn() }
vi.mock('../../services/googleIdentity', () => ({
  isGoogleLoginConfigured: () => google.configured,
  renderGoogleButton: (...args) => google.render(...args),
}))

const GoogleSignInButton = (await import('./GoogleSignInButton.vue')).default

beforeEach(() => {
  google.configured = true
  google.render = vi.fn().mockResolvedValue(undefined)
})

describe('GoogleSignInButton', () => {
  it('renders the official button and emits the credential', async () => {
    const wrapper = mount(GoogleSignInButton, { props: { text: 'signup_with' } })
    await flushPromises()
    const [element, options] = google.render.mock.calls[0]
    expect(element).toBe(wrapper.find('[data-test="google-button"]').element)
    expect(options.text).toBe('signup_with')
    expect(wrapper.find('[data-test="google-fallback"]').exists()).toBe(false)

    options.onCredential('id-token-123')
    expect(wrapper.emitted('credential')).toEqual([['id-token-123']])
  })

  it('shows a fallback that explains the missing client id', async () => {
    google.configured = false
    const wrapper = mount(GoogleSignInButton)
    await flushPromises()
    expect(google.render).not.toHaveBeenCalled()
    await wrapper.find('[data-test="google-fallback"]').trigger('click')
    expect(wrapper.emitted('error')[0][0]).toContain('VITE_GOOGLE_CLIENT_ID')
  })

  it('reports script loading errors', async () => {
    google.render = vi.fn().mockRejectedValue(new Error('Không tải được dịch vụ đăng nhập Google.'))
    const wrapper = mount(GoogleSignInButton)
    await flushPromises()
    expect(wrapper.emitted('error')).toEqual([['Không tải được dịch vụ đăng nhập Google.']])
  })
})
