import { getAccessToken } from '../api/authToken'
import { resolveChatSocketUrl } from '../config/apiUrl'
import { ChatSocket } from './chatSocket'

/** Kết nối WebSocket chat dùng chung cho toàn ứng dụng (một kết nối mỗi tab). */
export const chatSocket = new ChatSocket({
  url: resolveChatSocketUrl(),
  getToken: getAccessToken,
})
