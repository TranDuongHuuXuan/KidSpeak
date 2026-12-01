import apiClient from '../api/axios'

const ROOT = '/chat'
const UPLOAD_TIMEOUT_MS = 120000

function data(response) {
  return response?.data
}

export const chatApiService = {
  async listContacts(params = {}) {
    return data(await apiClient.get(`${ROOT}/contacts`, { params }))
  },

  async listConversations(params = {}) {
    return data(await apiClient.get(`${ROOT}/conversations`, { params }))
  },

  async getConversation(conversationId) {
    return data(await apiClient.get(`${ROOT}/conversations/${conversationId}`))
  },

  /** Lấy hoặc tạo hội thoại 1-1; trả { conversation, message, created }. */
  async openConversation(recipientId, { initialMessage, clientMessageId } = {}) {
    return data(await apiClient.post(`${ROOT}/conversations`, {
      recipient_id: recipientId,
      ...(initialMessage ? { initial_message: initialMessage } : {}),
      ...(clientMessageId ? { client_message_id: clientMessageId } : {}),
    }))
  },

  async setConversationActive(conversationId, isActive) {
    return data(await apiClient.patch(`${ROOT}/conversations/${conversationId}`, { is_active: isActive }))
  },

  /** Phân trang theo cursor: beforeId (tải tin cũ hơn) hoặc afterId (đồng bộ tin bị lỡ). */
  async listMessages(conversationId, { beforeId, afterId, limit = 30 } = {}) {
    const params = { limit }
    if (beforeId) params.before_id = beforeId
    if (afterId !== undefined && afterId !== null) params.after_id = afterId
    return data(await apiClient.get(`${ROOT}/conversations/${conversationId}/messages`, { params }))
  },

  async sendMessage(conversationId, { content, clientMessageId, replyToMessageId }) {
    return data(await apiClient.post(`${ROOT}/conversations/${conversationId}/messages`, {
      content,
      client_message_id: clientMessageId,
      ...(replyToMessageId ? { reply_to_message_id: replyToMessageId } : {}),
    }))
  },

  async sendAttachment(conversationId, { file, fileName, caption, clientMessageId, replyToMessageId, onProgress, signal }) {
    const form = new FormData()
    form.append('file', file, fileName || file.name)
    if (caption) form.append('caption', caption)
    if (clientMessageId) form.append('client_message_id', clientMessageId)
    if (replyToMessageId) form.append('reply_to_message_id', String(replyToMessageId))
    return data(await apiClient.post(`${ROOT}/conversations/${conversationId}/attachments`, form, {
      timeout: UPLOAD_TIMEOUT_MS,
      signal,
      onUploadProgress: (event) => {
        if (onProgress && event.total) onProgress(Math.round((event.loaded / event.total) * 100))
      },
    }))
  },

  async getAttachmentUrl(attachmentId, { download = false } = {}) {
    return data(await apiClient.get(`${ROOT}/attachments/${attachmentId}/url`, { params: { download } }))
  },

  async markRead(conversationId, lastMessageId) {
    return data(await apiClient.post(
      `${ROOT}/conversations/${conversationId}/read`,
      lastMessageId ? { last_message_id: lastMessageId } : {},
    ))
  },

  async recallMessage(messageId) {
    return data(await apiClient.post(`${ROOT}/messages/${messageId}/recall`))
  },

  async hideMessage(messageId) {
    return data(await apiClient.delete(`${ROOT}/messages/${messageId}`))
  },

  async searchMessages(conversationId, query, limit = 20) {
    return data(await apiClient.get(`${ROOT}/conversations/${conversationId}/messages/search`, {
      params: { q: query, limit },
    }))
  },

  async getUnreadCount() {
    return data(await apiClient.get(`${ROOT}/unread-count`))?.unread_count ?? 0
  },
}
