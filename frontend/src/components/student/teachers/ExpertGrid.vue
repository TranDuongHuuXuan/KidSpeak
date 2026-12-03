<script setup>
import AdminIcon from '../../admin/AdminIcon.vue'
import ExpertCard from './ExpertCard.vue'

// Lưới giảng viên + các trạng thái: đang tải, lỗi, chưa có API, trống, không tìm thấy.
defineProps({
  experts: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  errorMessage: { type: String, default: '' },
  endpointMissing: { type: Boolean, default: false },
  search: { type: String, default: '' },
  skeletonCount: { type: Number, default: 10 },
})
const emit = defineEmits(['open', 'retry', 'clear-search'])
</script>

<template>
  <div v-if="loading" class="grid grid-cols-1 gap-4 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5" aria-busy="true" aria-label="Đang tải danh sách giảng viên">
    <div v-for="index in skeletonCount" :key="index" class="overflow-hidden rounded-[22px] border border-amber-100 bg-white">
      <div class="aspect-square w-full animate-pulse bg-slate-100"></div>
      <div class="space-y-2 p-4"><div class="h-4 w-3/4 animate-pulse rounded bg-slate-100"></div><div class="h-3 w-full animate-pulse rounded bg-slate-100"></div><div class="h-3 w-1/2 animate-pulse rounded bg-slate-100"></div><div class="mt-3 h-9 animate-pulse rounded-xl bg-slate-100"></div></div>
    </div>
  </div>

  <div v-else-if="endpointMissing" class="rounded-[22px] border border-dashed border-sky-200 bg-white p-8 text-center" role="status">
    <p class="text-4xl" aria-hidden="true">🛠️</p>
    <p class="mt-2 font-extrabold text-kids-text">Chức năng đang được kết nối máy chủ</p>
    <p class="mt-1 text-sm text-slate-500">Danh sách giảng viên sẽ hiển thị khi hệ thống hoàn tất. Con quay lại sau nhé!</p>
  </div>

  <div v-else-if="errorMessage" class="flex flex-col items-center gap-3 rounded-[22px] border border-rose-100 bg-rose-50 p-8 text-center text-sm text-rose-700" role="alert">
    <AdminIcon name="close" :size="22" />
    <p>{{ errorMessage }}</p>
    <button type="button" class="rounded-xl bg-white px-4 py-2 font-bold text-rose-700 shadow-sm hover:bg-rose-100" @click="emit('retry')">Thử lại</button>
  </div>

  <div v-else-if="!experts.length" class="rounded-[22px] border border-dashed border-amber-200 bg-white p-10 text-center">
    <p class="text-4xl" aria-hidden="true">{{ search ? '🔍' : '👩‍🏫' }}</p>
    <p class="mt-2 font-extrabold text-kids-text">{{ search ? `Không tìm thấy giảng viên “${search}”` : 'Chưa có giảng viên nào' }}</p>
    <p class="mt-1 text-sm text-slate-500">{{ search ? 'Con thử tìm bằng tên khác nhé.' : 'Danh sách sẽ xuất hiện khi có giảng viên mở lớp.' }}</p>
    <button v-if="search" type="button" class="mt-3 text-sm font-bold text-sky-700 underline" @click="emit('clear-search')">Xóa tìm kiếm</button>
  </div>

  <ul v-else class="grid grid-cols-1 gap-4 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
    <li v-for="expert in experts" :key="expert.id">
      <ExpertCard :expert="expert" @open="(item, event) => emit('open', item, event)" />
    </li>
  </ul>
</template>
