import { toast } from '../composable/useToast'

export function notifyExpert(message, tone = 'success') {
  toast[tone === 'error' ? 'error' : 'success'](message)
}
