<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import AppPagination from '../../components/common/AppPagination.vue'
import { initialsOf } from '../../composable/useCurrentAccount'
import { expertStudentService } from '../../services/expertStudentService'

// Danh sách học viên thật (GET /expert/students). Dùng cho cả "Theo dõi học viên" và "Tiến độ học tập":
// tiến độ chi tiết theo từng lộ trình nằm trong hồ sơ học viên.
const route = useRoute()
const students = ref([])
const total = ref(0)
const skip = ref(0)
const limit = ref(20)
const loading = ref(false)
const errorMessage = ref('')
const search = ref('')

const isProgressPage = computed(() => route.name === 'ExpertProgress')
const visible = computed(() => {
  const query = search.value.trim().toLocaleLowerCase('vi')
  if (!query) return students.value
  return students.value.filter((student) => `${student.full_name} ${student.email}`.toLocaleLowerCase('vi').includes(query))
})

async function load() {
  loading.value = true
  errorMessage.value = ''
  try {
    const response = await expertStudentService.list({ skip: skip.value, limit: limit.value })
    students.value = response?.data || []
    total.value = response?.pagination?.total ?? students.value.length
  } catch (error) {
    students.value = []
    total.value = 0
    errorMessage.value = error?.message || 'Không thể tải danh sách học viên.'
  } finally {
    loading.value = false
  }
}

function onPage(page) {
  skip.value = page.skip
  limit.value = page.limit
  load()
}

onMounted(load)
</script>

<template>
  <section class="space-y-6 p-4 sm:p-7 lg:p-8">
    <div>
      <p class="text-sm font-semibold text-blue-600">KidSpeak · Giảng viên</p>
      <h2 class="mt-1 text-2xl font-extrabold tracking-tight text-slate-800 sm:text-3xl">{{ isProgressPage ? 'Tiến độ học tập' : 'Theo dõi học viên' }}</h2>
      <p class="mt-2 max-w-3xl text-sm leading-6 text-slate-500">
        {{ isProgressPage ? 'Chọn học viên để xem tiến độ theo từng lộ trình và từng chủ đề.' : 'Xem hồ sơ, xếp cấp độ đầu vào và quản lý lộ trình riêng của học viên được phân công.' }}
      </p>
    </div>

    <div class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div class="flex flex-col gap-3 border-b border-slate-100 p-4 sm:flex-row sm:items-center sm:justify-between sm:px-5">
        <label class="flex h-10 w-full items-center gap-2 rounded-xl border border-slate-200 px-3 text-slate-400 sm:max-w-sm">
          <AdminIcon name="search" :size="17" />
          <input v-model="search" class="min-w-0 flex-1 text-sm text-slate-700 outline-none placeholder:text-slate-400" placeholder="Tìm theo tên hoặc email..." aria-label="Tìm học viên" />
        </label>
        <button type="button" class="rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50 disabled:opacity-50" :disabled="loading" @click="load">Làm mới</button>
      </div>

      <div class="overflow-x-auto">
        <table class="w-full min-w-[680px] text-left text-sm">
          <thead class="bg-slate-50 text-[11px] font-bold uppercase tracking-wide text-slate-500">
            <tr>
              <th class="px-5 py-3">Học viên</th>
              <th class="px-5 py-3">Email</th>
              <th class="px-5 py-3">Ngày bắt đầu</th>
              <th class="px-5 py-3">Trạng thái</th>
              <th class="px-5 py-3 text-right">Thao tác</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100">
            <template v-if="loading && !students.length">
              <tr v-for="index in 4" :key="index"><td colspan="5" class="px-5 py-3"><div class="h-8 animate-pulse rounded-lg bg-slate-100"></div></td></tr>
            </template>
            <tr v-else-if="errorMessage">
              <td colspan="5" class="px-5 py-10 text-center text-sm text-rose-600">{{ errorMessage }} <button type="button" class="ml-1 font-semibold underline" @click="load">Thử lại</button></td>
            </tr>
            <tr v-else-if="!visible.length">
              <td colspan="5" class="px-5 py-12 text-center">
                <AdminIcon name="users" :size="26" class="mx-auto text-slate-300" />
                <p class="mt-2 font-semibold text-slate-600">{{ students.length ? 'Không tìm thấy học viên phù hợp' : 'Chưa có học viên nào' }}</p>
                <p class="mt-1 text-xs text-slate-400">Học viên được phân công cho bạn sẽ hiển thị tại đây.</p>
              </td>
            </tr>
            <template v-else>
              <tr v-for="student in visible" :key="student.id" class="hover:bg-slate-50/70">
                <td class="px-5 py-3">
                  <RouterLink :to="{ name: 'ExpertStudentProfile', params: { studentId: student.id } }" class="flex items-center gap-3">
                    <span class="flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-full bg-blue-100 text-xs font-bold text-blue-700">
                      <img v-if="student.avatar_url" :src="student.avatar_url" :alt="`Ảnh đại diện ${student.full_name}`" class="h-full w-full object-cover" />
                      <span v-else>{{ initialsOf(student.full_name) }}</span>
                    </span>
                    <span class="font-semibold text-slate-800 hover:text-blue-700">{{ student.full_name }}</span>
                  </RouterLink>
                </td>
                <td class="px-5 py-3 text-slate-600">{{ student.email }}</td>
                <td class="px-5 py-3 text-slate-600">{{ new Date(student.enrolled_at).toLocaleDateString('vi-VN') }}</td>
                <td class="px-5 py-3">
                  <span class="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ring-inset" :class="student.is_active ? 'bg-emerald-50 text-emerald-700 ring-emerald-600/20' : 'bg-rose-50 text-rose-700 ring-rose-600/20'"><span class="h-1.5 w-1.5 rounded-full bg-current"></span>{{ student.is_active ? 'Đang hoạt động' : 'Đã khóa' }}</span>
                </td>
                <td class="whitespace-nowrap px-5 py-3 text-right">
                  <div class="flex justify-end gap-1">
                    <RouterLink :to="{ name: 'ExpertStudentProfile', params: { studentId: student.id } }" class="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-600 hover:border-blue-200 hover:text-blue-700"><AdminIcon name="route" :size="14" />{{ isProgressPage ? 'Xem tiến độ' : 'Hồ sơ & lộ trình' }}</RouterLink>
                    <RouterLink :to="{ name: 'ExpertMessages', query: { to: student.id } }" class="rounded-lg p-2 text-slate-400 hover:bg-blue-50 hover:text-blue-600" title="Nhắn tin" :aria-label="`Nhắn tin cho ${student.full_name}`"><AdminIcon name="message" :size="16" /></RouterLink>
                  </div>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
      <AppPagination :skip="skip" :limit="limit" :total="total" :page-size-options="[10, 20, 50]" item-label="học viên" :disabled="loading" @change="onPage" />
    </div>
  </section>
</template>
