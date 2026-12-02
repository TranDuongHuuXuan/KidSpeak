<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import AdminPageShell from '../../components/admin/AdminPageShell.vue'
import AppPagination from '../../components/common/AppPagination.vue'
import ResourceStatusBadge from '../../components/resources/ResourceStatusBadge.vue'
import ResourceThumb from '../../components/resources/ResourceThumb.vue'
import ResourceTypeIcon from '../../components/resources/ResourceTypeIcon.vue'
import { RESOURCE_TYPES, SAMPLE_AUDIO, SAMPLE_VIDEO, TOPICS, VOCABULARIES, formatDate, formatSize, placeholderImage, resourceStore, typeOf } from '../../data/learningResourceMock'
import { toast } from '../../composable/useToast'

const MEDIA_TYPES = RESOURCE_TYPES.filter((t) => t.needsApproval)
const STATUSES = [
  { key: 'pending', label: 'Chờ duyệt' },
  { key: 'approved', label: 'Đã duyệt' },
  { key: 'rejected', label: 'Từ chối' },
]

const typeFilter = ref('')
const statusFilter = ref('')
const skip = ref(0)
const limit = ref(8)
const selectedId = ref(null)
const rejecting = ref(false)
const reason = ref('')
const reasonError = ref('')
const reasonInput = ref(null)

// Chỉ hiển thị học liệu đã gửi duyệt (có trạng thái chờ/đã duyệt/từ chối)
const submissions = computed(() => resourceStore.items.filter((r) => ['pending', 'approved', 'rejected'].includes(r.status)))
const filtered = computed(() => submissions.value
  .filter((r) => (!typeFilter.value || r.type === typeFilter.value) && (!statusFilter.value || r.status === statusFilter.value))
  .sort((a, b) => new Date(b.submittedAt) - new Date(a.submittedAt)))
const pageItems = computed(() => filtered.value.slice(skip.value, skip.value + limit.value))
const pendingCount = computed(() => submissions.value.filter((r) => r.status === 'pending').length)
const selected = computed(() => resourceStore.items.find((r) => r.id === selectedId.value) || null)
const panelOpen = computed(() => !!selected.value)
const previewImage = computed(() => (selected.value ? placeholderImage(selected.value.name, typeOf(selected.value.type).tone) : ''))

watch([typeFilter, statusFilter], () => { skip.value = 0 })

function onPage({ skip: nextSkip, limit: nextLimit }) {
  skip.value = nextSkip
  limit.value = nextLimit
}

// "Chủ đề X" hoặc "Từ vựng Y (Chủ đề X)"
function targetText(item, withTopic = false) {
  if (!item.target) return '—'
  if (item.target.kind === 'topic') return `Chủ đề ${item.target.name}`
  if (!withTopic) return `Từ vựng ${item.target.name}`
  const vocab = VOCABULARIES.find((v) => v.id === item.target.id)
  const topic = TOPICS.find((t) => t.id === vocab?.topicId)
  return topic ? `Từ vựng ${item.target.name} (Chủ đề ${topic.name})` : `Từ vựng ${item.target.name}`
}

function resetReject() {
  rejecting.value = false
  reason.value = ''
  reasonError.value = ''
}

function select(item) {
  if (selectedId.value === item.id) return
  selectedId.value = item.id
  resetReject()
}

function closePanel() {
  selectedId.value = null
  resetReject()
}

async function startReject() {
  rejecting.value = true
  await nextTick()
  reasonInput.value?.focus()
}

function approve() {
  const item = selected.value
  resourceStore.approve(item.id)
  toast.success('Đã duyệt học liệu', `“${item.name}” đã được duyệt.`)
}

function confirmReject() {
  if (!reason.value.trim()) {
    reasonError.value = 'Vui lòng nhập lý do từ chối.'
    reasonInput.value?.focus()
    return
  }
  const item = selected.value
  resourceStore.reject(item.id, reason.value.trim())
  resetReject()
  toast.warning('Đã từ chối học liệu', `“${item.name}” bị từ chối.`)
}

function onKeydown(event) {
  if (event.key === 'Escape' && panelOpen.value) closePanel()
}
onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))
</script>

<template>
  <!-- Desktop: nội dung tự co lại nhường chỗ cho panel; mobile/tablet: panel nằm trên lớp overlay -->
  <div class="transition-[padding] duration-[250ms] ease-out" :class="panelOpen && 'lg:pr-[max(420px,40vw)]'">
    <AdminPageShell title="Duyệt kho học liệu" description="Xem xét hình ảnh, âm thanh, video do Expert gửi lên trước khi áp dụng vào chủ đề hoặc từ vựng.">
      <template #actions>
        <span v-if="pendingCount" class="inline-flex h-11 items-center rounded-xl bg-amber-50 px-4 text-sm font-semibold text-amber-700">{{ pendingCount }} học liệu đang chờ duyệt</span>
      </template>

      <div class="flex flex-col gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm" :class="panelOpen ? '2xl:flex-row 2xl:items-center' : 'sm:flex-row sm:items-center'">
        <label class="flex flex-1 items-center gap-2 text-sm font-semibold text-slate-600">
          <span class="w-20 shrink-0 sm:w-auto">Loại file</span>
          <select v-model="typeFilter" class="h-10 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm font-normal outline-none focus:border-blue-400">
            <option value="">Tất cả</option>
            <option v-for="t in MEDIA_TYPES" :key="t.key" :value="t.key">{{ t.label }}</option>
          </select>
        </label>
        <label class="flex flex-1 items-center gap-2 text-sm font-semibold text-slate-600">
          <span class="w-20 shrink-0 sm:w-auto">Trạng thái</span>
          <select v-model="statusFilter" class="h-10 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm font-normal outline-none focus:border-blue-400">
            <option value="">Tất cả</option>
            <option v-for="s in STATUSES" :key="s.key" :value="s.key">{{ s.label }}</option>
          </select>
        </label>
        <button v-if="typeFilter || statusFilter" type="button" class="h-10 rounded-xl border border-slate-200 px-4 text-sm font-semibold text-slate-600 hover:bg-slate-50" @click="typeFilter = ''; statusFilter = ''">Xóa lọc</button>
      </div>

      <div v-if="!filtered.length" class="rounded-2xl border border-dashed border-slate-300 bg-white px-5 py-16 text-center">
        <p class="font-semibold text-slate-600">Không có học liệu nào</p>
        <p class="mt-1 text-sm text-slate-400">Thử thay đổi bộ lọc loại file hoặc trạng thái.</p>
      </div>

      <div v-else class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div class="grid gap-4 p-4" :class="panelOpen ? 'sm:grid-cols-2 2xl:grid-cols-3' : 'sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4'">
          <button
            v-for="item in pageItems"
            :key="item.id"
            type="button"
            class="flex flex-col overflow-hidden rounded-xl border bg-white text-left transition hover:-translate-y-0.5 hover:shadow-md"
            :class="item.id === selectedId ? 'border-blue-500 ring-2 ring-blue-500/30 shadow-md' : 'border-slate-200 hover:border-blue-300'"
            :aria-pressed="item.id === selectedId"
            @click="select(item)"
          >
            <ResourceThumb :resource="item" />
            <span class="flex flex-1 flex-col gap-2 p-3.5">
              <span class="flex items-start justify-between gap-2">
                <span class="line-clamp-2 font-bold leading-snug text-slate-800">{{ item.name }}</span>
                <ResourceStatusBadge :status="item.status" class="shrink-0" />
              </span>
              <span class="flex items-center gap-1.5 text-xs text-slate-500"><ResourceTypeIcon :type="item.type" :size="14" /> {{ typeOf(item.type).label }}</span>
              <span class="rounded-lg bg-blue-50 px-2.5 py-1.5 text-xs font-bold text-blue-700">Áp dụng cho: {{ targetText(item) }}</span>
              <span class="mt-auto text-xs text-slate-500">Người gửi: <b class="text-slate-700">{{ item.submittedBy }}</b><br />Ngày gửi: {{ formatDate(item.submittedAt) }}</span>
            </span>
          </button>
        </div>
        <AppPagination :skip="skip" :limit="limit" :total="filtered.length" :page-size-options="[8, 12, 16]" item-label="học liệu" @change="onPage" />
      </div>
    </AdminPageShell>
  </div>

  <Teleport to="body">
    <!-- Overlay mờ nhẹ (chỉ dưới lg, khi panel che phần lớn màn hình) -->
    <Transition enter-active-class="transition-opacity duration-[250ms]" leave-active-class="transition-opacity duration-200" enter-from-class="opacity-0" leave-to-class="opacity-0">
      <div v-if="panelOpen" class="fixed inset-0 z-40 bg-slate-900/25 lg:hidden" aria-hidden="true" @click="closePanel"></div>
    </Transition>

    <Transition enter-active-class="transition-transform duration-[250ms] ease-out" leave-active-class="transition-transform duration-200 ease-in" enter-from-class="translate-x-full" leave-to-class="translate-x-full">
      <aside
        v-if="selected"
        role="dialog"
        aria-modal="false"
        :aria-label="`Chi tiết học liệu ${selected.name}`"
        class="fixed inset-y-0 right-0 z-50 flex w-full flex-col border-l border-slate-200 bg-white shadow-2xl sm:w-[max(420px,40vw)]"
      >
        <header class="flex items-start gap-3 border-b border-slate-100 px-5 py-4">
          <div class="min-w-0 flex-1">
            <p class="text-xs font-semibold uppercase tracking-wider text-slate-400">Chi tiết học liệu</p>
            <h2 class="mt-1 break-words text-lg font-bold leading-snug text-slate-800">{{ selected.name }}</h2>
            <ResourceStatusBadge :status="selected.status" class="mt-2" />
          </div>
          <button type="button" class="rounded-lg p-2 text-slate-500 hover:bg-slate-100" aria-label="Đóng (Esc)" title="Đóng (Esc)" @click="closePanel">
            <AdminIcon name="close" :size="20" />
          </button>
        </header>

        <div class="min-h-0 flex-1 space-y-5 overflow-y-auto px-5 py-5">
          <div :key="selected.id" class="overflow-hidden rounded-xl border border-slate-200 bg-slate-50">
            <img v-if="selected.type === 'image'" :src="previewImage" :alt="selected.name" class="aspect-[16/10] w-full object-cover" />
            <video v-else-if="selected.type === 'video'" :src="SAMPLE_VIDEO" controls preload="metadata" class="aspect-video w-full bg-black"></video>
            <div v-else class="flex aspect-[16/10] flex-col items-center justify-center gap-4 bg-gradient-to-br from-amber-100 to-amber-50 p-4">
              <span class="flex h-16 w-16 items-center justify-center rounded-2xl bg-white/80 text-amber-600"><ResourceTypeIcon type="audio" :size="32" /></span>
              <audio :src="SAMPLE_AUDIO" controls preload="metadata" class="w-full"></audio>
            </div>
          </div>

          <div class="rounded-xl border border-blue-200 bg-blue-50 px-4 py-3">
            <p class="text-xs font-semibold uppercase tracking-wider text-blue-500">Áp dụng cho</p>
            <p class="mt-1 text-base font-bold text-blue-800">{{ targetText(selected, true) }}</p>
          </div>

          <div v-if="selected.status === 'rejected' && selected.rejectReason" class="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3">
            <p class="text-xs font-semibold uppercase tracking-wider text-rose-500">Lý do từ chối</p>
            <p class="mt-1 text-sm leading-6 text-rose-800">{{ selected.rejectReason }}</p>
          </div>

          <dl class="grid grid-cols-[110px_1fr] gap-x-3 gap-y-3 text-sm">
            <dt class="text-slate-500">Tên học liệu</dt><dd class="break-words font-semibold text-slate-800">{{ selected.name }}</dd>
            <dt class="text-slate-500">Loại file</dt><dd class="flex items-center gap-1.5 font-semibold text-slate-800"><ResourceTypeIcon :type="selected.type" :size="16" /> {{ typeOf(selected.type).label }} (.{{ selected.ext }})</dd>
            <dt class="text-slate-500">Kích thước</dt><dd class="font-semibold text-slate-800">{{ formatSize(selected.size) }}</dd>
            <dt class="text-slate-500">Ngày gửi</dt><dd class="font-semibold text-slate-800">{{ formatDate(selected.submittedAt) }}</dd>
            <dt class="text-slate-500">Người gửi</dt><dd class="font-semibold text-slate-800">{{ selected.submittedBy }}</dd>
          </dl>
        </div>

        <footer v-if="selected.status === 'pending'" class="border-t border-slate-100 bg-white px-5 py-4">
          <form v-if="rejecting" class="space-y-3" @submit.prevent="confirmReject">
            <label class="block">
              <span class="text-sm font-semibold text-slate-700">Lý do từ chối <span class="text-rose-500">*</span></span>
              <textarea
                ref="reasonInput"
                v-model="reason"
                rows="3"
                maxlength="300"
                placeholder="Nhập lý do để Expert chỉnh sửa lại…"
                class="mt-1.5 w-full resize-none rounded-xl border px-3 py-2 text-sm outline-none focus:ring-2"
                :class="reasonError ? 'border-rose-300 focus:ring-rose-100' : 'border-slate-200 focus:border-blue-400 focus:ring-blue-100'"
                @input="reasonError = ''"
              ></textarea>
            </label>
            <p v-if="reasonError" role="alert" class="text-xs text-rose-600">{{ reasonError }}</p>
            <div class="flex gap-3">
              <button type="button" class="h-11 flex-1 rounded-xl border border-slate-200 text-sm font-semibold text-slate-600 hover:bg-slate-50" @click="resetReject">Hủy</button>
              <button type="submit" class="h-11 flex-1 rounded-xl bg-rose-600 text-sm font-semibold text-white hover:bg-rose-700">Xác nhận từ chối</button>
            </div>
          </form>
          <div v-else class="flex gap-3">
            <button type="button" class="h-11 flex-1 rounded-xl border border-rose-200 text-sm font-semibold text-rose-600 hover:bg-rose-50" @click="startReject">Từ chối</button>
            <button type="button" class="h-11 flex-1 rounded-xl bg-emerald-600 text-sm font-semibold text-white hover:bg-emerald-700" @click="approve">Duyệt</button>
          </div>
        </footer>
      </aside>
    </Transition>
  </Teleport>
</template>
