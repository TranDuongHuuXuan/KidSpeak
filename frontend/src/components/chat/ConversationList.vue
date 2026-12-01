<script setup>
import { computed, inject, ref } from 'vue'
import AdminIcon from '../admin/AdminIcon.vue'
import ConversationItem from './ConversationItem.vue'
import { CHAT_THEMES, CHAT_THEME_KEY } from './chatTheme'

const props = defineProps({
  conversations: { type: Array, required: true },
  activeId: { type: Number, default: null },
  myId: { type: Number, default: null },
  loading: { type: Boolean, default: false },
  error: { type: String, default: '' },
  canCreate: { type: Boolean, default: true },
  isOnline: { type: Function, default: () => false },
  typingIn: { type: Function, default: () => false },
})
defineEmits(['select', 'create', 'retry'])

const theme = inject(CHAT_THEME_KEY, CHAT_THEMES.admin)
const query = ref('')
const filter = ref('all')

const filtered = computed(() => {
  const term = query.value.trim().toLocaleLowerCase('vi')
  return props.conversations.filter((conversation) => {
    if (filter.value === 'unread' && !conversation.unread_count) return false
    if (!term) return true
    return conversation.peer.full_name.toLocaleLowerCase('vi').includes(term)
      || (conversation.last_message?.content || '').toLocaleLowerCase('vi').includes(term)
  })
})
</script>

<template>
  <div class="flex min-h-0 flex-1 flex-col">
    <div class="space-y-3 p-3 sm:p-4">
      <div class="flex items-center gap-2">
        <label class="flex h-10 min-w-0 flex-1 items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 text-slate-400" :class="theme.focus">
          <AdminIcon name="search" :size="16" />
          <input v-model="query" type="search" class="min-w-0 flex-1 bg-transparent text-xs text-slate-700 outline-none" placeholder="Tìm theo tên hoặc nội dung" aria-label="Tìm hội thoại" />
        </label>
        <button
          v-if="canCreate"
          type="button"
          class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl transition"
          :class="theme.accent"
          title="Cuộc trò chuyện mới"
          aria-label="Bắt đầu cuộc trò chuyện mới"
          @click="$emit('create')"
        ><AdminIcon name="plus" :size="18" /></button>
      </div>
      <div class="grid grid-cols-2 gap-1 rounded-xl bg-slate-100 p-1" role="group" aria-label="Lọc hội thoại">
        <button
          v-for="option in [{ id: 'all', label: 'Tất cả' }, { id: 'unread', label: 'Chưa đọc' }]"
          :key="option.id"
          type="button"
          class="rounded-lg px-2 py-1.5 text-[11px] font-bold transition"
          :class="filter === option.id ? 'bg-white text-slate-800 shadow-sm' : 'text-slate-500 hover:text-slate-700'"
          :aria-pressed="filter === option.id"
          @click="filter = option.id"
        >{{ option.label }}</button>
      </div>
    </div>

    <div class="min-h-0 flex-1 divide-y divide-slate-100 overflow-y-auto">
      <div v-if="loading && !conversations.length" class="space-y-2 p-4" role="status">
        <div v-for="item in 4" :key="item" class="h-16 animate-pulse rounded-xl bg-slate-100"></div>
        <span class="sr-only">Đang tải hội thoại</span>
      </div>
      <div v-else-if="error && !conversations.length" class="p-5 text-center" role="alert">
        <p class="text-xs text-rose-600">{{ error }}</p>
        <button type="button" class="mt-3 rounded-lg px-3 py-1.5 text-xs font-bold" :class="theme.accentSoft" @click="$emit('retry')">Thử lại</button>
      </div>
      <template v-else>
        <ConversationItem
          v-for="conversation in filtered"
          :key="conversation.id"
          :conversation="conversation"
          :active="conversation.id === activeId"
          :online="isOnline(conversation.peer.id)"
          :typing="typingIn(conversation.id)"
          :my-id="myId"
          @select="$emit('select', $event)"
        />
        <div v-if="!filtered.length" class="px-5 py-10 text-center">
          <span class="mx-auto flex h-11 w-11 items-center justify-center rounded-2xl bg-slate-100 text-slate-400"><AdminIcon name="message" /></span>
          <p class="mt-3 text-xs font-bold text-slate-600">{{ conversations.length ? 'Không tìm thấy hội thoại' : 'Chưa có cuộc trò chuyện nào' }}</p>
          <p class="mt-1 text-[11px] text-slate-400">
            {{ conversations.length ? 'Thử từ khóa hoặc bộ lọc khác.' : canCreate ? 'Nhấn nút + để bắt đầu trò chuyện.' : 'Tin nhắn mới sẽ xuất hiện tại đây.' }}
          </p>
        </div>
      </template>
    </div>
  </div>
</template>
