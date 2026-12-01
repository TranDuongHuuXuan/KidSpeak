<script setup>
import { computed, inject } from 'vue'
import ChatAvatar from './ChatAvatar.vue'
import { CHAT_THEMES, CHAT_THEME_KEY } from './chatTheme'
import { formatListTime, previewText, roleLabel } from '../../utils/chatFormat'

const props = defineProps({
  conversation: { type: Object, required: true },
  active: { type: Boolean, default: false },
  online: { type: Boolean, default: false },
  myId: { type: Number, default: null },
  typing: { type: Boolean, default: false },
})
defineEmits(['select'])

const theme = inject(CHAT_THEME_KEY, CHAT_THEMES.admin)
const unread = computed(() => props.conversation.unread_count || 0)
</script>

<template>
  <button
    type="button"
    class="flex w-full items-center gap-3 px-3 py-3 text-left transition"
    :class="active ? theme.activeItem : theme.hoverItem"
    :aria-current="active ? 'true' : undefined"
    @click="$emit('select', conversation.id)"
  >
    <ChatAvatar :user="conversation.peer" :online="online" show-status />
    <span class="min-w-0 flex-1">
      <span class="flex items-center justify-between gap-2">
        <strong class="truncate text-[13px]" :class="theme.heading">{{ conversation.peer.full_name }}</strong>
        <small class="shrink-0 text-[10px] text-slate-400">{{ formatListTime(conversation.last_message_at || conversation.created_at) }}</small>
      </span>
      <span class="mt-0.5 flex items-center justify-between gap-2">
        <span v-if="typing" class="truncate text-[11px] italic" :class="theme.accentText">Đang soạn tin…</span>
        <span v-else class="truncate text-[11px]" :class="unread ? 'font-bold text-slate-700' : 'text-slate-500'">
          {{ previewText(conversation.last_message, myId) }}
        </span>
        <span
          v-if="unread"
          class="flex h-5 min-w-5 shrink-0 items-center justify-center rounded-full px-1.5 text-[10px] font-extrabold"
          :class="theme.badge"
          :aria-label="`${unread} tin chưa đọc`"
        >{{ unread > 99 ? '99+' : unread }}</span>
      </span>
      <span class="mt-0.5 flex items-center gap-1.5 text-[10px] text-slate-400">
        {{ roleLabel(conversation.peer.role) }}
        <span v-if="!conversation.is_active" class="rounded bg-slate-100 px-1.5 text-[9px] font-semibold text-slate-500">Đã đóng</span>
      </span>
    </span>
  </button>
</template>
