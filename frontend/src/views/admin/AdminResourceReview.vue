<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import AdminPageShell from '../../components/admin/AdminPageShell.vue'
import AppPagination from '../../components/common/AppPagination.vue'
import ResourceStatusBadge from '../../components/resources/ResourceStatusBadge.vue'
import ResourceThumb from '../../components/resources/ResourceThumb.vue'
import ResourceTypeIcon from '../../components/resources/ResourceTypeIcon.vue'
import { REVIEW_TYPES, describeTarget, formatDateTime, formatSize, typeOf } from '../../components/resources/resourceConfig'
import { adminResourceReviewService } from '../../services/adminResourceReviewService'
import { adminResourceStore } from '../../stores/adminResourceStore'
import { toast } from '../../composable/useToast'

const STATUSES = [
  { key: 'pending', label: 'Chờ duyệt' },
  { key: 'approved', label: 'Đã duyệt' },
  { key: 'rejected', label: 'Từ chối' },
]

// ── Bộ lọc + danh sách (chờ duyệt luôn lên đầu, do backend sắp xếp) ─────────
const nameFilter = ref('')
const emailFilter = ref('')
const typeFilter = ref('')
const statusFilter = ref('')
const items = ref([])
const total = ref(0)
const skip = ref(0)
const limit = ref(12)
const loading = ref(false)
const errorMessage = ref('')
const hasFilters = computed(() => Boolean(nameFilter.value.trim() || emailFilter.value.trim() || typeFilter.value || statusFilter.value))
let requestId = 0
let searchTimer = null

async function loadList() {
  const current = ++requestId
  loading.value = true
  errorMessage.value = ''
  try {
    const result = await adminResourceReviewService.list({
      expertName: nameFilter.value.trim(),
      expertEmail: emailFilter.value.trim(),
      status: statusFilter.value,
      resourceType: typeFilter.value,
      skip: skip.value,
      limit: limit.value,
    })
    if (current !== requestId) return
    items.value = result.items
    total.value = result.pagination?.total ?? result.items.length
  } catch (error) {
    if (current !== requestId) return
    items.value = []
    total.value = 0
    errorMessage.value = error?.message || 'Không thể tải danh sách yêu cầu.'
  } finally {
    if (current === requestId) loading.value = false
  }
}

function reloadFromFirstPage() {
  skip.value = 0
  loadList()
}

watch([typeFilter, statusFilter], reloadFromFirstPage)
watch([nameFilter, emailFilter], () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(reloadFromFirstPage, 350)
})

function resetFilters() {
  nameFilter.value = ''
  emailFilter.value = ''
  typeFilter.value = ''
  statusFilter.value = ''
}

function onPage({ skip: nextSkip, limit: nextLimit }) {
  skip.value = nextSkip
  limit.value = nextLimit
  loadList()
}

function refreshAll() {
  loadList()
  adminResourceStore.refreshPendingCount()
}

// ── Side panel chi tiết ──────────────────────────────────────────────────────
const selected = ref(null)
const panelOpen = computed(() => !!selected.value)
const rejecting = ref(false)
const reason = ref('')
const reasonError = ref('')
const reasonInput = ref(null)
const acting = ref(false)

function resetReject() {
  rejecting.value = false
  reason.value = ''
  reasonError.value = ''
}

function select(item) {
  if (selected.value?.id === item.id) return
  selected.value = item
  resetReject()
}

function closePanel() {
  if (acting.value) return
  selected.value = null
  resetReject()
}

async function startReject() {
  rejecting.value = true
  await nextTick()
  reasonInput.value?.focus()
}

function applyResult(updated) {
  items.value = items.value.map((item) => (item.id === updated.id ? updated : item))
  selected.value = updated
  adminResourceStore.refreshPendingCount()
}

async function approve() {
  if (acting.value) return
  acting.value = true
  try {
    const updated = await adminResourceReviewService.approve(selected.value.id)
    applyResult(updated)
    toast.success('Đã duyệt học liệu', `“${updated.name}” đã được duyệt.`)
  } catch (error) {
    toast.error('Không thể duyệt', error?.message || 'Vui lòng thử lại.')
    if (error?.status === 409) loadList()
  } finally {
    acting.value = false
  }
}

async function confirmReject() {
  if (acting.value) return
  if (!reason.value.trim()) {
    reasonError.value = 'Vui lòng nhập lý do từ chối.'
    reasonInput.value?.focus()
    return
  }
  acting.value = true
  try {
    const updated = await adminResourceReviewService.reject(selected.value.id, reason.value.trim())
    applyResult(updated)
    resetReject()
    toast.warning('Đã từ chối học liệu', `“${updated.name}” bị từ chối. Expert sẽ thấy lý do.`)
  } catch (error) {
    toast.error('Không thể từ chối', error?.message || 'Vui lòng thử lại.')
    if (error?.status === 409) loadList()
  } finally {
    acting.value = false
  }
}

function onKeydown(event) {
  if (event.key === 'Escape' && panelOpen.value) closePanel()
}

onMounted(() => {
  window.addEventListener('keydown', onKeydown)
  loadList()
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  clearTimeout(searchTimer)
})
</script>

<template>
  <!-- Desktop: nội dung tự co lại nhường chỗ cho panel; mobile/tablet: panel nằm trên lớp overlay -->
  <div class="transition-[padding] duration-[250ms] ease-out" :class="panelOpen && 'lg:pr-[max(420px,40vw)]'">
    <AdminPageShell title="Duyệt kho học liệu" description="Yêu cầu đính kèm hình ảnh, âm thanh, video của Expert vào chủ đề hoặc từ vựng. Yêu cầu chờ duyệt luôn hiển thị trước.">
      <template #actions>
        <span v-if="adminResourceStore.pendingCount" class="inline-flex h-11 items-center gap-2 rounded-xl bg-amber-50 px-4 text-sm font-semibold text-amber-700">
          <span class="h-2 w-2 animate-pulse rounded-full bg-amber-500"></span>{{ adminResourceStore.pendingCount }} yêu cầu chờ duyệt
        </span>
        <button type="button" class="inline-flex h-11 items-center rounded-xl border border-slate-200 bg-white px-4 text-sm font-semibold text-slate-600 hover:bg-slate-50 disabled:opacity-50" :disabled="loading" @click="refreshAll">Làm mới</button>
      </template>

      <div class="grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:grid-cols-2" :class="panelOpen ? '2xl:grid-cols-[repeat(4,minmax(0,1fr))_auto]' : 'xl:grid-cols-[repeat(4,minmax(0,1fr))_auto]'">
        <label class="relative">
          <span class="sr-only">Tên Expert</span>
          <AdminIcon name="search" :size="16" class="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input v-model="nameFilter" type="search" placeholder="Tên Expert…" class="h-10 w-full rounded-xl border border-slate-200 pl-9 pr-3 text-sm outline-none focus:border-blue-400 focus:ring-2 focus:ring-blue-100" />
        </label>
        <label class="relative">
          <span class="sr-only">Email Expert</span>
          <AdminIcon name="message" :size="16" class="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input v-model="emailFilter" type="search" placeholder="Email Expert…" class="h-10 w-full rounded-xl border border-slate-200 pl-9 pr-3 text-sm outline-none focus:border-blue-400 focus:ring-2 focus:ring-blue-100" />
        </label>
        <label>
          <span class="sr-only">Trạng thái</span>
          <select v-model="statusFilter" class="h-10 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm outline-none focus:border-blue-400">
            <option value="">Tất cả trạng thái</option>
            <option v-for="s in STATUSES" :key="s.key" :value="s.key">{{ s.label }}</option>
          </select>
        </label>
        <label>
          <span class="sr-only">Loại file</span>
          <select v-model="typeFilter" class="h-10 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm outline-none focus:border-blue-400">
            <option value="">Tất cả loại file</option>
            <option v-for="t in REVIEW_TYPES" :key="t.apiType" :value="t.apiType">{{ t.label }}</option>
          </select>
        </label>
        <button type="button" class="h-10 rounded-xl border border-slate-200 px-4 text-sm font-semibold text-slate-600 hover:bg-slate-50 disabled:opacity-40" :disabled="!hasFilters" @click="resetFilters">Xóa lọc</button>
      </div>

      <div v-if="errorMessage" role="alert" class="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
        <span>{{ errorMessage }}</span>
        <button type="button" class="font-semibold underline" @click="loadList">Thử lại</button>
      </div>

      <div v-if="loading && !items.length" class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4" aria-live="polite">
        <div v-for="index in 4" :key="index" class="h-72 animate-pulse rounded-2xl bg-slate-100"></div>
      </div>
      <div v-else-if="!items.length && !errorMessage" class="rounded-2xl border border-dashed border-slate-300 bg-white px-5 py-16 text-center">
        <AdminIcon name="check" :size="28" class="mx-auto text-slate-300" />
        <p class="mt-3 font-semibold text-slate-600">{{ hasFilters ? 'Không có yêu cầu phù hợp' : 'Chưa có yêu cầu đính kèm nào' }}</p>
        <p class="mt-1 text-sm text-slate-400">{{ hasFilters ? 'Thử thay đổi bộ lọc.' : 'Khi Expert đính kèm hình ảnh, âm thanh, video, yêu cầu sẽ hiện ở đây.' }}</p>
      </div>

      <div v-else-if="items.length" class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div class="grid gap-4 p-4 transition-opacity" :class="[panelOpen ? 'sm:grid-cols-2 2xl:grid-cols-3' : 'sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4', loading && 'opacity-60']">
          <button
            v-for="item in items"
            :key="item.id"
            type="button"
            class="relative flex flex-col overflow-hidden rounded-xl border bg-white text-left transition hover:-translate-y-0.5 hover:shadow-md"
            :class="item.id === selected?.id ? 'border-blue-500 ring-2 ring-blue-500/30 shadow-md' : item.status === 'pending' ? 'border-amber-300 hover:border-amber-400' : 'border-slate-200 hover:border-blue-300'"
            :aria-pressed="item.id === selected?.id"
            @click="select(item)"
          >
            <span v-if="item.status === 'pending'" class="absolute left-2 top-2 z-10 rounded-md bg-amber-500 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-white shadow">Cần duyệt</span>
            <ResourceThumb :resource="item" />
            <span class="flex flex-1 flex-col gap-2 p-3.5">
              <span class="flex items-start justify-between gap-2">
                <span class="line-clamp-2 font-bold leading-snug text-slate-800">{{ item.name }}</span>
                <ResourceStatusBadge :status="item.status" class="shrink-0" />
              </span>
              <span class="flex items-center gap-1.5 text-xs text-slate-500"><ResourceTypeIcon :type="item.type" :size="14" /> {{ typeOf(item.type).label }} · {{ formatSize(item.resource.file_size) }}</span>
              <span class="line-clamp-2 rounded-lg bg-blue-50 px-2.5 py-1.5 text-xs font-bold text-blue-700">Áp dụng cho: {{ describeTarget(item) }}</span>
              <span class="mt-auto text-xs text-slate-500">
                <b class="text-slate-700">{{ item.expert.full_name }}</b> · <span class="break-all">{{ item.expert.email }}</span><br />
                Gửi lúc {{ formatDateTime(item.submitted_at) }}
              </span>
            </span>
          </button>
        </div>
        <AppPagination :skip="skip" :limit="limit" :total="total" :page-size-options="[12, 24, 48]" item-label="yêu cầu" :disabled="loading" @change="onPage" />
      </div>
    </AdminPageShell>
  </div>

  <Teleport to="body">
    <Transition enter-active-class="transition-opacity duration-[250ms]" leave-active-class="transition-opacity duration-200" enter-from-class="opacity-0" leave-to-class="opacity-0">
      <div v-if="panelOpen" class="fixed inset-0 z-40 bg-slate-900/25 lg:hidden" aria-hidden="true" @click="closePanel"></div>
    </Transition>

    <Transition enter-active-class="transition-transform duration-[250ms] ease-out" leave-active-class="transition-transform duration-200 ease-in" enter-from-class="translate-x-full" leave-to-class="translate-x-full">
      <aside
        v-if="selected"
        role="dialog"
        aria-modal="false"
        :aria-label="`Chi tiết yêu cầu ${selected.name}`"
        class="fixed inset-y-0 right-0 z-50 flex w-full flex-col border-l border-slate-200 bg-white shadow-2xl sm:w-[max(420px,40vw)]"
      >
        <header class="flex items-start gap-3 border-b border-slate-100 px-5 py-4">
          <div class="min-w-0 flex-1">
            <p class="text-xs font-semibold uppercase tracking-wider text-slate-400">Yêu cầu đính kèm #{{ selected.id }}</p>
            <h2 class="mt-1 break-words text-lg font-bold leading-snug text-slate-800">{{ selected.name }}</h2>
            <ResourceStatusBadge :status="selected.status" class="mt-2" />
          </div>
          <button type="button" class="rounded-lg p-2 text-slate-500 hover:bg-slate-100" aria-label="Đóng (Esc)" title="Đóng (Esc)" @click="closePanel">
            <AdminIcon name="close" :size="20" />
          </button>
        </header>

        <div class="min-h-0 flex-1 space-y-5 overflow-y-auto px-5 py-5">
          <div :key="selected.id" class="overflow-hidden rounded-xl border border-slate-200 bg-slate-50">
            <template v-if="selected.url">
              <img v-if="selected.type === 'image'" :src="selected.url" :alt="selected.name" class="max-h-[50vh] w-full bg-slate-100 object-contain" />
              <video v-else-if="selected.type === 'video'" :src="selected.url" controls preload="metadata" class="aspect-video w-full bg-black"></video>
              <div v-else class="flex flex-col items-center justify-center gap-4 bg-gradient-to-br from-amber-100 to-amber-50 p-6">
                <span class="flex h-16 w-16 items-center justify-center rounded-2xl bg-white/80 text-amber-600"><ResourceTypeIcon type="audio" :size="32" /></span>
                <audio :src="selected.url" controls preload="metadata" class="w-full"></audio>
              </div>
            </template>
            <p v-else class="px-4 py-10 text-center text-sm text-slate-500">Không tải được file xem trước. Kiểm tra kết nối MinIO.</p>
          </div>

          <div class="rounded-xl border border-blue-200 bg-blue-50 px-4 py-3">
            <p class="text-xs font-semibold uppercase tracking-wider text-blue-500">Áp dụng cho</p>
            <p class="mt-1 text-base font-bold text-blue-800">{{ describeTarget(selected) }}</p>
          </div>

          <div v-if="selected.status === 'rejected' && selected.reject_reason" class="rounded-xl border border-rose-200 border-l-4 border-l-rose-500 bg-rose-50 px-4 py-3">
            <p class="text-xs font-semibold uppercase tracking-wider text-rose-500">Lý do từ chối</p>
            <p class="mt-1 text-sm leading-6 text-rose-800">{{ selected.reject_reason }}</p>
          </div>

          <dl class="grid grid-cols-[110px_1fr] gap-x-3 gap-y-3 text-sm">
            <dt class="text-slate-500">Tên học liệu</dt><dd class="break-words font-semibold text-slate-800">{{ selected.name }}</dd>
            <dt class="text-slate-500">Loại file</dt><dd class="flex items-center gap-1.5 font-semibold text-slate-800"><ResourceTypeIcon :type="selected.type" :size="16" /> {{ typeOf(selected.type).label }} · {{ selected.resource.mime_type }}</dd>
            <dt class="text-slate-500">Kích thước</dt><dd class="font-semibold text-slate-800">{{ formatSize(selected.resource.file_size) }}</dd>
            <dt class="text-slate-500">Người gửi</dt><dd class="min-w-0 font-semibold text-slate-800">{{ selected.expert.full_name }}<span class="block break-all text-xs font-normal text-slate-500">{{ selected.expert.email }}</span></dd>
            <dt class="text-slate-500">Ngày gửi</dt><dd class="font-semibold text-slate-800">{{ formatDateTime(selected.submitted_at) }}</dd>
            <template v-if="selected.reviewed_at">
              <dt class="text-slate-500">Người duyệt</dt><dd class="font-semibold text-slate-800">{{ selected.reviewer_name || '—' }}</dd>
              <dt class="text-slate-500">Xử lý lúc</dt><dd class="font-semibold text-slate-800">{{ formatDateTime(selected.reviewed_at) }}</dd>
            </template>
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
                maxlength="1000"
                :disabled="acting"
                placeholder="Nhập lý do để Expert chỉnh sửa lại…"
                class="mt-1.5 w-full resize-none rounded-xl border px-3 py-2 text-sm outline-none focus:ring-2"
                :class="reasonError ? 'border-rose-300 focus:ring-rose-100' : 'border-slate-200 focus:border-blue-400 focus:ring-blue-100'"
                @input="reasonError = ''"
              ></textarea>
            </label>
            <p v-if="reasonError" role="alert" class="text-xs text-rose-600">{{ reasonError }}</p>
            <div class="flex gap-3">
              <button type="button" :disabled="acting" class="h-11 flex-1 rounded-xl border border-slate-200 text-sm font-semibold text-slate-600 hover:bg-slate-50" @click="resetReject">Hủy</button>
              <button type="submit" :disabled="acting" class="h-11 flex-1 rounded-xl bg-rose-600 text-sm font-semibold text-white hover:bg-rose-700 disabled:opacity-60">{{ acting ? 'Đang gửi…' : 'Xác nhận từ chối' }}</button>
            </div>
          </form>
          <div v-else class="flex gap-3">
            <button type="button" :disabled="acting" class="h-11 flex-1 rounded-xl border border-rose-200 text-sm font-semibold text-rose-600 hover:bg-rose-50 disabled:opacity-60" @click="startReject">Từ chối</button>
            <button type="button" :disabled="acting" class="h-11 flex-1 rounded-xl bg-emerald-600 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-60" @click="approve">{{ acting ? 'Đang duyệt…' : 'Duyệt' }}</button>
          </div>
        </footer>
      </aside>
    </Transition>
  </Teleport>
</template>
