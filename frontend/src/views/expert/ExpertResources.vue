 <script setup>
import { computed, ref } from 'vue'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import ResourceCard from '../../components/resources/ResourceCard.vue'
import ResourceCreateModal from '../../components/resources/ResourceCreateModal.vue'
import ResourceTypeIcon from '../../components/resources/ResourceTypeIcon.vue'
import ResourceUpdateModal from '../../components/resources/ResourceUpdateModal.vue'
import ResourceUseModal from '../../components/resources/ResourceUseModal.vue'
import { TONE_CLASS } from '../../components/resources/resourceTheme'
import { RESOURCE_TYPES, resourceStore, typeOf } from '../../data/learningResourceMock'
import { toast } from '../../composable/useToast'

// Màn Kho học liệu dùng chung cho Expert và Admin (chỉ giao diện, mock data)
const activeType = ref(null)
const keyword = ref('')
const createOpen = ref(false)
const updateTarget = ref(null)
const updateOpen = ref(false)
const useTarget = ref(null)
const useOpen = ref(false)

const counts = computed(() => Object.fromEntries(RESOURCE_TYPES.map((t) => [t.key, resourceStore.items.filter((r) => r.type === t.key).length])))
const activeMeta = computed(() => (activeType.value ? typeOf(activeType.value) : null))
const list = computed(() => {
  const q = keyword.value.trim().toLowerCase()
  return resourceStore.items.filter((r) => r.type === activeType.value && (!q || r.name.toLowerCase().includes(q)))
})

function openType(key) {
  activeType.value = key
  keyword.value = ''
}

function onCreate(payload) {
  resourceStore.add(payload)
  toast.success('Đã tạo học liệu', `“${payload.name}” đã được thêm vào kho.`)
  activeType.value = payload.type
}

function openUpdate(resource) {
  updateTarget.value = resource
  updateOpen.value = true
}

function openUse(resource) {
  useTarget.value = resource
  useOpen.value = true
}

function onSave({ id, name, file }) {
  resourceStore.update(id, { name, file })
  toast.success('Đã cập nhật học liệu', `“${name}” đã được lưu.`)
}

function onUse({ id, target }) {
  resourceStore.submit(id, target)
  toast.success('Đã gửi duyệt', `Học liệu áp dụng cho ${target.kind === 'topic' ? 'chủ đề' : 'từ vựng'} “${target.name}” đang chờ Admin duyệt.`)
}

function resubmit(resource) {
  if (!resource.target) return openUse(resource)
  resourceStore.submit(resource.id, resource.target)
  toast.success('Đã gửi duyệt lại', `“${resource.name}” đang chờ Admin duyệt.`)
}
</script>

<template>
  <section class="space-y-6 p-4 sm:p-7 lg:p-8">
    <header class="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
      <div class="min-w-0">
        <p class="text-sm font-semibold text-blue-600">Tương tác &amp; học liệu</p>
        <h1 class="mt-1 text-2xl font-extrabold text-slate-800 sm:text-3xl">Kho học liệu</h1>
        <p class="mt-2 text-sm text-slate-500">Quản lý tài liệu, hình ảnh, âm thanh, video dùng cho chủ đề và từ vựng.</p>
      </div>
      <button type="button" class="inline-flex h-11 items-center justify-center gap-2 rounded-xl bg-blue-600 px-4 text-sm font-semibold text-white hover:bg-blue-700" @click="createOpen = true">
        <AdminIcon name="plus" :size="18" /> Tạo kho học liệu
      </button>
    </header>

    <!-- Màn chính: 6 loại -->
    <div v-if="!activeType" class="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
      <button
        v-for="type in RESOURCE_TYPES"
        :key="type.key"
        type="button"
        class="group flex items-center gap-4 rounded-2xl border border-slate-200 bg-white p-5 text-left shadow-sm transition hover:-translate-y-0.5 hover:border-blue-300 hover:shadow-md"
        @click="openType(type.key)"
      >
        <span class="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl" :class="[TONE_CLASS[type.tone].bg, TONE_CLASS[type.tone].text]"><ResourceTypeIcon :type="type.key" :size="30" /></span>
        <span class="min-w-0 flex-1">
          <span class="block text-lg font-bold text-slate-800">{{ type.label }}</span>
          <span class="mt-0.5 block text-sm text-slate-500">{{ counts[type.key] }} học liệu</span>
          <span v-if="type.needsApproval" class="mt-1.5 inline-block rounded-md bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-700">Cần Admin duyệt</span>
        </span>
        <AdminIcon name="arrow" :size="18" class="text-slate-300 transition group-hover:text-blue-500" />
      </button>
    </div>

    <!-- Danh sách theo loại -->
    <template v-else>
      <div class="flex flex-wrap items-center gap-3">
        <button type="button" class="inline-flex h-10 items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 text-sm font-semibold text-slate-600 hover:bg-slate-50" @click="activeType = null"><AdminIcon name="back" :size="16" /> Tất cả loại</button>
        <h2 class="flex items-center gap-2 text-lg font-bold text-slate-800">
          <span class="flex h-9 w-9 items-center justify-center rounded-lg" :class="[TONE_CLASS[activeMeta.tone].bg, TONE_CLASS[activeMeta.tone].text]"><ResourceTypeIcon :type="activeType" :size="20" /></span>
          {{ activeMeta.label }} <span class="text-sm font-medium text-slate-400">({{ list.length }})</span>
        </h2>
        <label class="relative ml-auto w-full sm:w-72">
          <AdminIcon name="search" :size="16" class="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input v-model="keyword" type="search" placeholder="Tìm theo tên học liệu…" class="h-10 w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 text-sm outline-none focus:border-blue-400 focus:ring-2 focus:ring-blue-100" />
        </label>
      </div>

      <div v-if="!list.length" class="rounded-2xl border border-dashed border-slate-300 bg-white px-5 py-16 text-center">
        <span class="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-100 text-slate-400"><ResourceTypeIcon :type="activeType" :size="26" /></span>
        <p class="mt-3 font-semibold text-slate-600">{{ keyword ? 'Không tìm thấy học liệu phù hợp' : `Chưa có ${activeMeta.label.toLowerCase()} nào` }}</p>
        <p class="mt-1 text-sm text-slate-400">{{ keyword ? 'Thử từ khóa khác.' : 'Bấm “Tạo kho học liệu” để tải lên học liệu đầu tiên.' }}</p>
      </div>
      <div v-else class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4">
        <ResourceCard v-for="item in list" :key="item.id" :resource="item" @use="openUse" @update="openUpdate" @submit="resubmit" />
      </div>
    </template>

    <ResourceCreateModal v-model="createOpen" :default-type="activeType || ''" @create="onCreate" />
    <ResourceUpdateModal v-model="updateOpen" :resource="updateTarget" @save="onSave" />
    <ResourceUseModal v-model="useOpen" :resource="useTarget" @confirm="onUse" />
  </section>
</template>
