import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, shallowMount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

vi.mock('../../stores/authStore', () => ({ authStore: { user: { id: 1 } } }))
vi.mock('../../services/chatApiService', () => ({
  chatApiService: { listContacts: vi.fn(), getAttachmentUrl: vi.fn() },
}))

const { chatApiService } = await import('../../services/chatApiService')
const MessageBubble = (await import('./MessageBubble.vue')).default
const MessageComposer = (await import('./MessageComposer.vue')).default
const NewConversationModal = (await import('./NewConversationModal.vue')).default
const StudentMessages = (await import('../../views/student/StudentMessages.vue')).default
const AdminChat = (await import('../../views/admin/AdminChat.vue')).default
const ExpertChat = (await import('../../views/expert/ExpertChat.vue')).default

function message(overrides = {}) {
  return {
    id: 7,
    conversation_id: 10,
    sender_id: 1,
    message_type: 'text',
    content: '<img src=x onerror=alert(1)> Xin chào',
    attachments: [],
    is_recalled: false,
    created_at: new Date().toISOString(),
    ...overrides,
  }
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
})

describe('MessageBubble', () => {
  async function openMenu(wrapper) {
    await wrapper.find('[aria-label="Thao tác với tin nhắn"]').trigger('click')
    return wrapper.findAll('[role="menuitem"]').map((item) => item.text())
  }

  it('hiển thị nội dung dạng text thuần (chống XSS)', () => {
    const wrapper = mount(MessageBubble, { props: { message: message(), mine: true, myId: 1 } })
    expect(wrapper.find('img').exists()).toBe(false)
    expect(wrapper.text()).toContain('<img src=x onerror=alert(1)> Xin chào')
  })

  it('tin của mình còn hạn: trả lời / thu hồi / xóa; trạng thái Đã xem', async () => {
    const wrapper = mount(MessageBubble, { props: { message: message(), mine: true, read: true, myId: 1 } })
    expect(wrapper.text()).toContain('Đã xem')
    expect(await openMenu(wrapper)).toEqual(['Trả lời', 'Thu hồi', 'Xóa ở phía tôi'])
    await wrapper.findAll('[role="menuitem"]')[1].trigger('click')
    expect(wrapper.emitted('recall')[0][0].id).toBe(7)
  })

  it('trạng thái tin của mình: Đã gửi → Đã nhận → Đã xem', () => {
    const status = (props) => mount(MessageBubble, { props: { message: message(), mine: true, myId: 1, ...props } }).text()
    expect(status({})).toContain('Đã gửi')
    expect(status({ delivered: true })).toContain('Đã nhận')
    expect(status({ delivered: true, read: true })).toContain('Đã xem')
    const theirs = mount(MessageBubble, { props: { message: message({ sender_id: 2 }), mine: false, delivered: true, myId: 1 } })
    expect(theirs.text()).not.toMatch(/Đã (gửi|nhận|xem)/) // tin người khác không hiện trạng thái
  })

  it('tin của người khác hoặc quá 1 giờ: không có nút thu hồi', async () => {
    const theirs = mount(MessageBubble, { props: { message: message({ sender_id: 2 }), mine: false, myId: 1 } })
    expect(await openMenu(theirs)).toEqual(['Trả lời', 'Xóa ở phía tôi'])
    const old = mount(MessageBubble, {
      props: { message: message({ created_at: new Date(Date.now() - 2 * 3600 * 1000).toISOString() }), mine: true, myId: 1 },
    })
    expect(await openMenu(old)).not.toContain('Thu hồi')
  })

  it('tin đã thu hồi và tin gửi lỗi', async () => {
    const recalled = mount(MessageBubble, { props: { message: message({ is_recalled: true, content: null }), mine: false, myId: 1 } })
    expect(recalled.text()).toContain('Tin nhắn đã được thu hồi')
    const failed = mount(MessageBubble, {
      props: { message: message({ id: null, pending: true, status: 'failed', error: 'Mất mạng', localId: 'l1' }), mine: true, myId: 1 },
    })
    expect(failed.find('[aria-label="Thao tác với tin nhắn"]').exists()).toBe(false)
    expect(failed.text()).toContain('Mất mạng')
    await failed.findAll('button').find((button) => button.text() === 'Gửi lại').trigger('click')
    expect(failed.emitted('retry')).toBeTruthy()
  })
})

describe('MessageComposer', () => {
  it('Enter gửi tin, Shift+Enter không gửi', async () => {
    const wrapper = mount(MessageComposer, { props: { conversationId: 10 } })
    const textarea = wrapper.find('textarea')
    await textarea.setValue('  Chào cô  ')
    await textarea.trigger('keydown', { key: 'Enter', shiftKey: true })
    expect(wrapper.emitted('send-text')).toBeFalsy()
    await textarea.trigger('keydown', { key: 'Enter' })
    expect(wrapper.emitted('send-text')[0]).toEqual(['Chào cô'])
    expect(textarea.element.value).toBe('')
  })

  it('phát tín hiệu đang gõ rồi dừng khi gửi', async () => {
    const wrapper = mount(MessageComposer, { props: { conversationId: 10 } })
    await wrapper.find('textarea').setValue('a')
    await wrapper.find('textarea').trigger('input')
    await wrapper.find('textarea').trigger('keydown', { key: 'Enter' })
    expect(wrapper.emitted('typing').map((args) => args[0])).toEqual([true, false])
  })

  it('không có quyền gửi → hiện lý do, ẩn ô nhập', () => {
    const wrapper = mount(MessageComposer, {
      props: { conversationId: 10, disabled: true, disabledReason: 'Cuộc trò chuyện đã được Quản trị viên đóng.' },
    })
    expect(wrapper.find('textarea').exists()).toBe(false)
    expect(wrapper.text()).toContain('Cuộc trò chuyện đã được Quản trị viên đóng.')
  })

  it('từ chối file không hỗ trợ ngay trên giao diện', async () => {
    globalThis.URL.createObjectURL = vi.fn(() => 'blob:x')
    const wrapper = mount(MessageComposer, { props: { conversationId: 10 } })
    const input = wrapper.findAll('input[type="file"]')[2]
    Object.defineProperty(input.element, 'files', { value: [new File(['x'], 'virus.exe')], configurable: true })
    await input.trigger('change')
    expect(wrapper.text()).toContain('virus.exe')
    expect(wrapper.find('[aria-label="File sẽ gửi"]').exists()).toBe(false)
  })
})

describe('NewConversationModal', () => {
  it('chỉ hiển thị nhóm người được phép nhắn', async () => {
    chatApiService.listContacts.mockResolvedValue({ items: [{ id: 3, full_name: 'Cô Lan', role: 'EXPERT', conversation_id: null }] })
    const wrapper = mount(NewConversationModal, { props: { open: false, roles: ['EXPERT'] }, attachTo: document.body })
    await wrapper.setProps({ open: true })
    await flushPromises()
    expect(document.body.querySelectorAll('[role="tab"]').length).toBe(0) // chỉ 1 nhóm → không có tab
    expect(chatApiService.listContacts).toHaveBeenCalledWith(expect.objectContaining({ role: 'EXPERT' }))
    expect(document.body.textContent).toContain('Cô Lan')
    wrapper.unmount()
  })

  it('Admin có hai nhóm Chuyên gia và Học sinh', async () => {
    chatApiService.listContacts.mockResolvedValue({ items: [] })
    const wrapper = mount(NewConversationModal, { props: { open: false, roles: ['EXPERT', 'STUDENT'] }, attachTo: document.body })
    await wrapper.setProps({ open: true })
    await flushPromises()
    const tabs = [...document.body.querySelectorAll('[role="tab"]')].map((tab) => tab.textContent.trim())
    expect(tabs).toEqual(['Chuyên gia', 'Học sinh'])
    wrapper.unmount()
  })
})

describe('Trang tin nhắn theo role', () => {
  const props = (component) => shallowMount(component).findComponent({ name: 'ChatShell' }).props()

  it('Học sinh chỉ chủ động nhắn Chuyên gia, không có quyền quản lý', () => {
    expect(props(StudentMessages)).toMatchObject({ contactRoles: ['EXPERT'], canManage: false, variant: 'kids' })
  })

  it('Chuyên gia nhắn Admin và học sinh của mình', () => {
    expect(props(ExpertChat)).toMatchObject({ contactRoles: ['ADMIN', 'STUDENT'], studentsRestricted: true, canManage: false })
  })

  it('Admin nhắn Chuyên gia, Học sinh và quản lý hội thoại', () => {
    expect(props(AdminChat)).toMatchObject({ contactRoles: ['EXPERT', 'STUDENT'], canManage: true })
  })
})
