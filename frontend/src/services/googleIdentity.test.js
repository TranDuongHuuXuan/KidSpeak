import { afterEach, describe, expect, it, vi } from 'vitest'

describe('googleIdentity', () => {
  afterEach(() => {
    delete window.google
    vi.unstubAllEnvs()
    vi.resetModules()
  })

  it('initializes Google with the client id and renders a Vietnamese pill button', async () => {
    vi.stubEnv('VITE_GOOGLE_CLIENT_ID', 'abc.apps.googleusercontent.com')
    const identity = { initialize: vi.fn(), renderButton: vi.fn() }
    window.google = { accounts: { id: identity } }
    const { renderGoogleButton, isGoogleLoginConfigured } = await import('./googleIdentity')
    expect(isGoogleLoginConfigured()).toBe(true)

    const onCredential = vi.fn()
    const element = document.createElement('div')
    await renderGoogleButton(element, { text: 'signin_with', width: 150, onCredential })

    const config = identity.initialize.mock.calls[0][0]
    expect(config.client_id).toBe('abc.apps.googleusercontent.com')
    expect(config.ux_mode).toBe('popup')
    config.callback({ credential: 'tok' })
    expect(onCredential).toHaveBeenCalledWith('tok')

    const [target, options] = identity.renderButton.mock.calls[0]
    expect(target).toBe(element)
    expect(options).toMatchObject({ text: 'signin_with', locale: 'vi', shape: 'pill', width: 200 })
  })

  it('is not configured without VITE_GOOGLE_CLIENT_ID', async () => {
    vi.stubEnv('VITE_GOOGLE_CLIENT_ID', '')
    const { isGoogleLoginConfigured } = await import('./googleIdentity')
    expect(isGoogleLoginConfigured()).toBe(false)
  })
})
