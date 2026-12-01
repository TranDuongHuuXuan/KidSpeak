import { describe, expect, it } from 'vitest'
import {
  attachmentTypeOf,
  canRecall,
  createClientMessageId,
  formatFileSize,
  groupByDay,
  initials,
  previewText,
  validateAttachmentFile,
} from './chatFormat'

describe('chatFormat', () => {
  it('nhận diện loại file theo phần mở rộng được phép', () => {
    expect(attachmentTypeOf('Ảnh.JPG')).toBe('image')
    expect(attachmentTypeOf('ghi-am.webm')).toBe('audio')
    expect(attachmentTypeOf('bai.docx')).toBe('file')
    expect(attachmentTypeOf('virus.exe')).toBeNull()
    expect(attachmentTypeOf('khongduoi')).toBeNull()
  })

  it('kiểm tra sơ bộ file trước khi gửi', () => {
    expect(validateAttachmentFile({ name: 'a.png', size: 10 })).toBe('')
    expect(validateAttachmentFile({ name: 'a.svg', size: 10 })).toMatch('Chỉ gửi được')
    expect(validateAttachmentFile({ name: 'a.png', size: 0 })).toMatch('trống')
    expect(validateAttachmentFile({ name: 'a.png', size: 6 * 1024 * 1024 })).toMatch('5 MB')
    expect(validateAttachmentFile({ name: 'a.pdf', size: 9 * 1024 * 1024 })).toBe('')
  })

  it('chỉ cho thu hồi tin của mình trong vòng 1 giờ', () => {
    const now = Date.parse('2026-12-01T10:00:00Z')
    const message = { id: 5, sender_id: 1, is_recalled: false, created_at: '2026-12-01T09:01:00Z' }
    expect(canRecall(message, 1, now)).toBe(true)
    expect(canRecall(message, 2, now)).toBe(false)
    expect(canRecall({ ...message, created_at: '2026-12-01T08:59:00Z' }, 1, now)).toBe(false)
    expect(canRecall({ ...message, is_recalled: true }, 1, now)).toBe(false)
    expect(canRecall({ ...message, id: null }, 1, now)).toBe(false) // tin đang gửi
  })

  it('tạo nội dung xem trước theo loại tin', () => {
    expect(previewText(null)).toBe('Chưa có tin nhắn')
    expect(previewText({ sender_id: 1, content: 'Chào', message_type: 'text' }, 1)).toBe('Bạn: Chào')
    expect(previewText({ sender_id: 2, content: null, message_type: 'image' }, 1)).toBe('[Hình ảnh]')
    expect(previewText({ sender_id: 2, is_recalled: true }, 1)).toBe('Tin nhắn đã được thu hồi')
  })

  it('nhóm tin theo ngày và các tiện ích hiển thị', () => {
    const groups = groupByDay([
      { id: 1, created_at: '2026-11-30T03:00:00Z' },
      { id: 2, created_at: '2026-11-30T04:00:00Z' },
      { id: 3, created_at: '2026-12-01T03:00:00Z' },
    ])
    expect(groups.map((group) => group.messages.length)).toEqual([2, 1])
    expect(initials('Trần Dương Hữu Xuân')).toBe('HX')
    expect(formatFileSize(1536)).toBe('1.5 KB')
    expect(createClientMessageId()).toMatch(/^[A-Za-z0-9-]{8,36}$/)
  })
})
