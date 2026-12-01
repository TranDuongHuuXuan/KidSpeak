<script setup>
import { computed, inject, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import AdminIcon from '../admin/AdminIcon.vue'
import ChatAvatar from './ChatAvatar.vue'
import { CHAT_THEMES, CHAT_THEME_KEY } from './chatTheme'
import { chatApiService } from '../../services/chatApiService'
import { roleLabel } from '../../utils/chatFormat'

const props = defineProps({
  open: { type: Boolean, default: false },
  // Nhóm người dùng được phép chủ động nhắn (Backend vẫn kiểm tra lại).
  roles: { type: Array, required: true },
  busyUserId: { type: Number, default: null },
  // Expert chỉ thấy học sinh thuộc lớp/khóa học của mình → gợi ý riêng khi danh sách trống.
  studentsRestricted: { type: Boolean, default: false },
})
const emit = defineEmits(['close', 'select'])

const theme = inject(CHAT_THEME_KEY, CHAT_THEMES.admin)
const role = ref(props.roles[0])
const search = ref('')
const items = ref([])
const loading = ref(false)
const error = ref('')
const searchInput = ref(null)
const tabLabels = computed(() => props.roles.map((item) => ({ id: item, label: roleLabel(item) })))

let timer
let requestId = 0

async function load() {
  const current = ++requestId
  loading.value = true
  error.value = ''
  try {
    const result = await chatApiService.listContacts({ role: role.value, search: search.value.trim() || undefined, page_size: 50 })
    if (current === requestId) items.value = result.items
  } catch (err) {
    if (current === requestId) error.value = err.message || 'Không thể tải danh sách người dùng.'
  } finally {
    if (current === requestId) loading.value = false
  }
}

watch(() => props.open, async (open) => {
  if (!open) return
  role.value = props.roles[0]
  search.value = ''
  void load()
  await nextTick()
  searchInput.value?.focus()
})
watch(role, () => void load())
watch(search, () => {
  clearTimeout(timer)
  timer = setTimeout(load, 300)
})
onBeforeUnmount(() => clearTimeout(timer))

function onKeydown(event) {
  if (event.key === 'Escape') emit('close')
}
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="fixed inset-0 z-50 flex items-end justify-center bg-slate-900/40 p-0 sm:items-center sm:p-4" @click.self="emit('close')" @keydown="onKeydown">
      <section class="flex max-h-[85dvh] w-full max-w-md flex-col overflow-hidden rounded-t-3xl bg-white shadow-xl sm:rounded-3xl" role="dialog" aria-modal="true" aria-labelledby="new-chat-title">
        <header class="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <h2 id="new-chat-title" class="text-base font-extrabold text-slate-800">Cuộc trò chuyện mới</h2>
          <button type="button" class="rounded-lg p-2 text-slate-400 hover:bg-slate-100" aria-label="Đóng" @click="emit('close')"><AdminIcon name="close" :size="18" /></button>
        </header>
        <div class="space-y-3 p-4">
          <div v-if="tabLabels.length > 1" class="grid gap-1 rounded-xl bg-slate-100 p-1" :style="{ gridTemplateColumns: `repeat(${tabLabels.length}, minmax(0, 1fr))` }" role="tablist">
            <button
              v-for="tab in tabLabels"
              :key="tab.id"
              type="button"
              role="tab"
              class="rounded-lg px-2 py-2 text-xs font-bold transition"
              :class="role === tab.id ? 'bg-white text-slate-800 shadow-sm' : 'text-slate-500'"
              :aria-selected="role === tab.id"
              @click="role = tab.id"
            >{{ tab.label }}</button>
          </div>
          <label class="flex h-10 items-center gap-2 rounded-xl border border-slate-200 px-3 text-slate-400" :class="theme.focus">
            <AdminIcon name="search" :size="16" />
            <input ref="searchInput" v-model="search" type="search" class="min-w-0 flex-1 text-sm text-slate-700 outline-none" :placeholder="`Tìm ${roleLabel(role).toLocaleLowerCase('vi')}...`" aria-label="Tìm người dùng" />
          </label>
        </div>
        <div class="min-h-[200px] flex-1 overflow-y-auto px-2 pb-3">
          <div v-if="loading && !items.length" class="space-y-2 px-2" role="status">
            <div v-for="item in 4" :key="item" class="h-14 animate-pulse rounded-xl bg-slate-100"></div>
          </div>
          <p v-else-if="error" class="px-4 py-6 text-center text-xs text-rose-600" role="alert">{{ error }}</p>
          <p v-else-if="!items.length" class="px-4 py-8 text-center text-xs text-slate-500">
            {{ role === 'STUDENT' && studentsRestricted && !search.trim() ? 'Chưa có học sinh nào thuộc lớp/khóa học của bạn.' : 'Không tìm thấy người dùng phù hợp.' }}
          </p>
          <ul v-else>
            <li v-for="user in items" :key="user.id">
              <button
                type="button"
                class="flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left transition hover:bg-slate-50 disabled:opacity-60"
                :disabled="busyUserId !== null"
                @click="emit('select', user)"
              >
                <ChatAvatar :user="user" size="sm" />
                <span class="min-w-0 flex-1">
                  <strong class="block truncate text-sm text-slate-800">{{ user.full_name }}</strong>
                  <small class="text-[11px] text-slate-400">{{ roleLabel(user.role) }}{{ user.conversation_id ? ' · Đã có cuộc trò chuyện' : '' }}</small>
                </span>
                <span v-if="busyUserId === user.id" class="text-[11px] text-slate-400">Đang mở…</span>
                <AdminIcon v-else name="arrow" :size="16" class="text-slate-300" />
              </button>
            </li>
          </ul>
        </div>
      </section>
    </div>
  </Teleport>
</template>
