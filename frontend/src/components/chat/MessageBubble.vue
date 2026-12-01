<script setup>
import { computed, inject, onBeforeUnmount, ref } from 'vue'
import AdminIcon from '../admin/AdminIcon.vue'
import MessageAttachment from './MessageAttachment.vue'
import { CHAT_THEMES, CHAT_THEME_KEY } from './chatTheme'
import { canRecall, formatClock, previewText } from '../../utils/chatFormat'

const props = defineProps({
  message: { type: Object, required: true },
  mine: { type: Boolean, default: false },
  read: { type: Boolean, default: false },
  delivered: { type: Boolean, default: false },
  myId: { type: Number, default: null },
  peerName: { type: String, default: '' },
  highlighted: { type: Boolean, default: false },
})
const emit = defineEmits(['reply', 'recall', 'hide', 'retry', 'discard', 'open-image'])

const theme = inject(CHAT_THEME_KEY, CHAT_THEMES.admin)
const menuOpen = ref(false)
const menuRoot = ref(null)

const isPending = computed(() => Boolean(props.message.pending))
const failed = computed(() => props.message.status === 'failed')
const recalled = computed(() => props.message.is_recalled)
const recallable = computed(() => !isPending.value && canRecall(props.message, props.myId))
const hasActions = computed(() => !isPending.value)
const statusLabel = computed(() => {
  if (!props.mine) return ''
  if (failed.value) return 'Gửi lỗi'
  if (isPending.value) return props.message.upload ? `Đang tải lên ${props.message.progress || 0}%` : 'Đang gửi…'
  if (props.read) return 'Đã xem'
  return props.delivered ? 'Đã nhận' : 'Đã gửi'
})

function closeOnOutside(event) {
  if (menuRoot.value && !menuRoot.value.contains(event.target)) menuOpen.value = false
}

function toggleMenu() {
  menuOpen.value = !menuOpen.value
  if (menuOpen.value) document.addEventListener('pointerdown', closeOnOutside)
  else document.removeEventListener('pointerdown', closeOnOutside)
}

function act(event) {
  menuOpen.value = false
  document.removeEventListener('pointerdown', closeOnOutside)
  emit(event, props.message)
}

onBeforeUnmount(() => document.removeEventListener('pointerdown', closeOnOutside))
</script>

<template>
  <div class="group flex" :class="mine ? 'justify-end' : 'justify-start'" :data-message-id="message.id || undefined">
    <div class="flex max-w-[88%] items-end gap-1 sm:max-w-[72%]" :class="mine ? 'flex-row-reverse' : ''">
      <div class="min-w-0">
        <div
          class="rounded-2xl px-3.5 py-2.5 text-[13px] leading-5 transition"
          :class="[
            recalled ? 'border border-dashed border-slate-300 bg-transparent italic text-slate-400' : mine ? theme.mine : theme.theirs,
            highlighted ? 'ring-2 ring-amber-400 ring-offset-2' : '',
            failed ? 'opacity-70' : '',
          ]"
        >
          <template v-if="recalled">Tin nhắn đã được thu hồi</template>
          <template v-else>
            <div
              v-if="message.reply_to"
              class="mb-2 border-l-2 pl-2 text-[11px]"
              :class="mine ? 'border-white/60 text-white/80' : 'border-slate-300 text-slate-500'"
            >
              <span class="font-semibold">{{ message.reply_to.sender_id === myId ? 'Bạn' : peerName }}</span>
              <span class="line-clamp-2">{{ previewText(message.reply_to, null) }}</span>
            </div>
            <div v-if="message.attachments?.length" class="space-y-2" :class="message.content ? 'mb-2' : ''">
              <MessageAttachment
                v-for="(attachment, index) in message.attachments"
                :key="attachment.id || index"
                :attachment="attachment"
                :mine="mine"
                :pending="isPending"
                @open-image="emit('open-image', $event)"
              />
            </div>
            <p v-if="message.content" class="whitespace-pre-wrap break-words">{{ message.content }}</p>
            <div v-if="isPending && message.upload && !failed" class="mt-2 h-1 overflow-hidden rounded-full bg-white/30" role="progressbar" :aria-valuenow="message.progress || 0" aria-valuemin="0" aria-valuemax="100">
              <div class="h-full bg-white transition-all" :style="{ width: `${message.progress || 0}%` }"></div>
            </div>
          </template>
        </div>
        <p class="mt-1 flex items-center gap-1 px-1 text-[10px] text-slate-400" :class="mine ? 'justify-end' : ''">
          <span>{{ formatClock(message.created_at) }}</span>
          <template v-if="statusLabel">
            <span aria-hidden="true">·</span>
            <span :class="failed ? 'font-semibold text-rose-500' : read ? theme.accentText : ''">
              <AdminIcon v-if="read && !isPending" name="circleCheck" :size="11" class="mr-0.5 inline" />
              <AdminIcon v-else-if="delivered && !isPending" name="check" :size="11" class="mr-0.5 inline" />{{ statusLabel }}
            </span>
          </template>
        </p>
        <div v-if="failed" class="mt-1 flex items-center justify-end gap-2 px-1 text-[11px]" role="alert">
          <span class="max-w-[220px] truncate text-rose-500" :title="message.error">{{ message.error }}</span>
          <button type="button" class="font-bold text-blue-600 hover:underline" @click="emit('retry', message)">Gửi lại</button>
          <button type="button" class="text-slate-500 hover:underline" @click="emit('discard', message)">Bỏ</button>
        </div>
      </div>

      <div v-if="hasActions" ref="menuRoot" class="relative self-center">
        <button
          type="button"
          class="rounded-lg p-1.5 text-slate-400 opacity-100 transition hover:bg-slate-100 hover:text-slate-600 focus:opacity-100 sm:opacity-0 sm:group-hover:opacity-100"
          :class="menuOpen ? 'sm:opacity-100' : ''"
          aria-label="Thao tác với tin nhắn"
          :aria-expanded="menuOpen"
          @click="toggleMenu"
        ><AdminIcon name="menu" :size="15" /></button>
        <div
          v-if="menuOpen"
          class="absolute bottom-full z-20 mb-1 w-40 overflow-hidden rounded-xl border border-slate-200 bg-white py-1 text-xs text-slate-700 shadow-lg"
          :class="mine ? 'right-0' : 'left-0'"
          role="menu"
        >
          <button v-if="!recalled" type="button" role="menuitem" class="block w-full px-3 py-2 text-left hover:bg-slate-50" @click="act('reply')">Trả lời</button>
          <button v-if="recallable" type="button" role="menuitem" class="block w-full px-3 py-2 text-left hover:bg-slate-50" @click="act('recall')">Thu hồi</button>
          <button type="button" role="menuitem" class="block w-full px-3 py-2 text-left text-rose-600 hover:bg-rose-50" @click="act('hide')">Xóa ở phía tôi</button>
        </div>
      </div>
    </div>
  </div>
</template>
