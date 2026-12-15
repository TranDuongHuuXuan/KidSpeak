<script setup>
import { onMounted, ref } from 'vue'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import { notifyExpert } from '../../services/expertService'
import { authService } from '../../services/authService'
import { mediaStorageService } from '../../services/mediaStorageService'
import { expertStudentService } from '../../services/expertStudentService'
import AppPagination from '../../components/common/AppPagination.vue'
import ChangePasswordPanel from '../../components/common/ChangePasswordPanel.vue'
import { initialsOf, roleLabelOf, useCurrentAccount } from '../../composable/useCurrentAccount'
import { authStore } from '../../stores/authStore'

// Trang hồ sơ cá nhân của giảng viên.
const account = useCurrentAccount()
// Ảnh đại diện dùng chung với header/sidebar để đổi ảnh là cập nhật ở mọi nơi.
const profileImage = account.avatarUrl
const profileLoading = ref(false)
const profileSaving = ref(false)
const changePasswordOpen = ref(false)
// Danh sách học viên đang học (GET /expert/students)
const students = ref([])
const studentsTotal = ref(0)
const studentsSkip = ref(0)
const studentsLimit = ref(10)
const studentsLoading = ref(false)
const studentsError = ref('')

async function loadStudents() {
  studentsLoading.value = true
  studentsError.value = ''
  try {
    const response = await expertStudentService.list({ skip: studentsSkip.value, limit: studentsLimit.value })
    students.value = response?.data || []
    studentsTotal.value = response?.pagination?.total ?? students.value.length
  } catch (error) {
    students.value = []
    studentsTotal.value = 0
    studentsError.value = error?.message || 'Không thể tải danh sách học viên.'
  } finally {
    studentsLoading.value = false
  }
}

function onStudentsPage({ skip, limit }) {
  studentsSkip.value = skip
  studentsLimit.value = limit
  loadStudents()
}
const profile = ref({ id: null, name: '', email: '', dateOfBirth: '', role: '', roleKey: '', specialty: '', bio: '', createdAt: '', updatedAt: '', isActive: false })

onMounted(async () => {
  // Hiện ngay thông tin của phiên đăng nhập, sau đó làm mới từ /auth/me.
  if (authStore.user) profile.value = mapAccountProfile(authStore.user)
  profileLoading.value = true
  account.loadAvatar(true)
  loadStudents()
  try {
    const user = await authService.getCurrentUser()
    authStore.updateUser(user)
    profile.value = mapAccountProfile(user)
  } catch (error) {
    notifyExpert(error.message || 'Không thể tải hồ sơ tài khoản.', 'error')
  } finally {
    profileLoading.value = false
  }
})

function mapAccountProfile(user) {
  return {
    id: user.id,
    name: user.full_name || '',
    email: user.email || '',
    dateOfBirth: user.date_of_birth ? String(user.date_of_birth).slice(0, 10) : '',
    role: roleLabelOf(user.role_name),
    roleKey: user.role_name || '',
    specialty: user.specialty || '',
    bio: user.bio || '',
    createdAt: user.created_at || '',
    updatedAt: user.updated_at || '',
    isActive: user.is_active,
  }
}

async function saveProfile(event) {
  if (!event.currentTarget.reportValidity() || profileSaving.value) return
  profileSaving.value = true
  try {
    // updateCurrentUser cập nhật authStore → header/sidebar đổi tên ngay.
    const payload = {
      full_name: profile.value.name.trim(),
      date_of_birth: profile.value.dateOfBirth || null,
    }
    // Chuyên môn / giới thiệu: chỉ giảng viên — hiển thị cho học viên ở màn "Đăng ký giáo viên học tập".
    if (profile.value.roleKey === 'EXPERT') {
      payload.specialty = profile.value.specialty.trim()
      payload.bio = profile.value.bio.trim()
    }
    const user = await authService.updateCurrentUser(payload)
    profile.value = mapAccountProfile(user)
    notifyExpert('Đã cập nhật hồ sơ tài khoản.')
  } catch (error) {
    notifyExpert(error.message || 'Không thể cập nhật hồ sơ.', 'error')
  } finally {
    profileSaving.value = false
  }
}

async function updateProfileImage(event) {
  const input = event.currentTarget
  const file = input.files?.[0]
  if (!file) return

  if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
    notifyExpert('Vui lòng chọn ảnh JPEG, PNG hoặc WebP.', 'error')
    input.value = ''
    return
  }

  if (file.size > 2 * 1024 * 1024) {
    notifyExpert('Ảnh đại diện không được lớn hơn 2 MB.', 'error')
    input.value = ''
    return
  }

  input.value = ''
  try {
    const uploaded = await mediaStorageService.uploadAvatar(file)
    account.setAvatar(uploaded.url)
    notifyExpert('Đã cập nhật ảnh đại diện.')
  } catch (error) {
    notifyExpert(error.message || 'Không thể tải ảnh đại diện lên.', 'error')
  }
}

async function removeProfileImage() {
  try {
    await mediaStorageService.deleteAvatar()
    account.setAvatar('')
    notifyExpert('Đã xóa ảnh đại diện.')
  } catch (error) {
    notifyExpert(error.message || 'Không thể xóa ảnh đại diện.', 'error')
  }
}
</script>

<template>
  <section class="h-full min-h-0 p-4 sm:p-7 lg:p-8">
    <section class="grid gap-5 xl:grid-cols-[minmax(0,1fr)_320px]">
      <form class="flex h-full flex-col rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-7" @submit.prevent="saveProfile">
        <h3 class="font-bold text-slate-800">Thông tin tài khoản</h3><p class="mt-1 text-sm text-slate-400">{{ profileLoading ? 'Đang tải thông tin tài khoản…' : 'Thông tin được tải từ tài khoản KidSpeak của bạn.' }}</p>
        <div class="mt-6 grid gap-4 sm:grid-cols-2">
          <label class="space-y-1.5 text-xs font-semibold text-slate-600">Họ và tên<input v-model="profile.name" required class="h-11 w-full rounded-xl border border-slate-200 px-3 text-sm font-normal text-slate-700 outline-none focus:border-blue-400" /></label>
          <label class="space-y-1.5 text-xs font-semibold text-slate-600">Email<span class="flex h-11 items-center rounded-xl bg-slate-50 px-3 text-sm font-normal text-slate-500">{{ profile.email || '—' }}</span></label>
          <label class="space-y-1.5 text-xs font-semibold text-slate-600">Ngày sinh<input v-model="profile.dateOfBirth" type="date" class="h-11 w-full rounded-xl border border-slate-200 px-3 text-sm font-normal text-slate-700 outline-none focus:border-blue-400" /></label>
          <div class="space-y-1.5 text-xs font-semibold text-slate-600">Vai trò<span class="flex h-11 items-center rounded-xl bg-slate-50 px-3 text-sm font-normal text-slate-500">{{ profile.role || '—' }}</span></div>
          <div class="space-y-1.5 text-xs font-semibold text-slate-600">Trạng thái<span class="flex h-11 items-center rounded-xl bg-slate-50 px-3"><span class="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ring-inset" :class="profile.isActive ? 'bg-emerald-50 text-emerald-700 ring-emerald-600/20' : 'bg-rose-50 text-rose-700 ring-rose-600/20'"><span class="h-1.5 w-1.5 rounded-full bg-current" :class="profile.isActive && 'animate-pulse'"></span>{{ profile.isActive ? 'Đang hoạt động' : 'Đã khóa' }}</span></span></div>
          <div class="space-y-1.5 text-xs font-semibold text-slate-600">Ngày tạo<span class="flex h-11 items-center rounded-xl bg-slate-50 px-3 text-sm font-normal text-slate-500">{{ profile.createdAt ? new Date(profile.createdAt).toLocaleString('vi-VN') : '—' }}</span></div>
          <div class="space-y-1.5 text-xs font-semibold text-slate-600">Cập nhật gần nhất<span class="flex h-11 items-center rounded-xl bg-slate-50 px-3 text-sm font-normal text-slate-500">{{ profile.updatedAt ? new Date(profile.updatedAt).toLocaleString('vi-VN') : '—' }}</span></div>
        </div>
        <fieldset v-if="profile.roleKey === 'EXPERT'" class="mt-6 space-y-4 border-t border-slate-100 pt-5">
          <legend class="sr-only">Hồ sơ giảng viên</legend>
          <div>
            <h4 class="text-sm font-bold text-slate-800">Hồ sơ giảng viên</h4>
            <p class="mt-1 text-xs text-slate-400">Học viên sẽ thấy phần này khi chọn giảng viên ở màn "Đăng ký giáo viên học tập".</p>
          </div>
          <label class="block space-y-1.5 text-xs font-semibold text-slate-600">Chuyên môn
            <input v-model="profile.specialty" maxlength="150" placeholder="Ví dụ: Luyện phát âm cho trẻ 4–8 tuổi" class="h-11 w-full rounded-xl border border-slate-200 px-3 text-sm font-normal text-slate-700 outline-none focus:border-blue-400" />
          </label>
          <label class="block space-y-1.5 text-xs font-semibold text-slate-600">
            <span class="flex items-center justify-between">Giới thiệu<span class="font-normal text-slate-400">{{ profile.bio.length }}/1000</span></span>
            <textarea v-model="profile.bio" rows="4" maxlength="1000" placeholder="Kinh nghiệm giảng dạy, phương pháp, điều bạn muốn phụ huynh và học viên biết..." class="w-full rounded-xl border border-slate-200 p-3 text-sm font-normal leading-6 text-slate-700 outline-none focus:border-blue-400"></textarea>
          </label>
        </fieldset>
        <button type="submit" :disabled="profileSaving" class="mt-6 self-start rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 xl:mt-auto">{{ profileSaving ? 'Đang lưu…' : 'Lưu hồ sơ' }}</button>
      </form>
      <article class="h-full rounded-2xl border border-slate-200 bg-white p-6 text-center shadow-sm">
        <div class="mx-auto flex h-20 w-20 items-center justify-center overflow-hidden rounded-full bg-blue-100 text-xl font-bold text-blue-700">
          <img v-if="profileImage" :src="profileImage" alt="Ảnh đại diện giảng viên" class="h-full w-full object-cover" />
          <span v-else>{{ initialsOf(profile.name) || 'EX' }}</span>
        </div>
        <div class="mt-3 flex justify-center gap-2">
          <label class="cursor-pointer rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-600 transition hover:border-blue-200 hover:bg-blue-50 hover:text-blue-700">
            {{ profileImage ? 'Đổi ảnh' : 'Tải ảnh lên' }}
            <input type="file" accept="image/*" class="sr-only" aria-label="Tải ảnh đại diện lên" @change="updateProfileImage" />
          </label>
          <button v-if="profileImage" type="button" class="rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-rose-600 hover:bg-rose-50" @click="removeProfileImage">Xóa ảnh</button>
        </div>
        <p class="mt-2 text-[11px] text-slate-400">Ảnh JPEG, PNG hoặc WebP, tối đa 2 MB. Được lưu riêng tư trên MinIO.</p>
        <h3 class="mt-4 font-bold text-slate-800">{{ profile.name || 'Chưa cập nhật tên' }}</h3><p class="mt-1 text-xs text-slate-500">{{ profile.role || 'Expert' }} · KidSpeak</p><p v-if="profile.specialty" class="mt-1 text-xs font-semibold text-blue-600">{{ profile.specialty }}</p>
        <div class="mt-5 space-y-2 border-t border-slate-100 pt-4 text-left text-xs text-slate-500"><p class="truncate">{{ profile.email || '—' }}</p><p>Tham gia từ: {{ profile.createdAt ? new Date(profile.createdAt).toLocaleDateString('vi-VN') : '—' }}</p><p class="flex items-center gap-2">Trạng thái: <span class="inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset" :class="profile.isActive ? 'bg-emerald-50 text-emerald-700 ring-emerald-600/20' : 'bg-rose-50 text-rose-700 ring-rose-600/20'"><span class="h-1.5 w-1.5 rounded-full bg-current"></span>{{ profile.isActive ? 'Đang hoạt động' : 'Đã khóa' }}</span></p></div>
      </article>
      <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6 xl:col-span-2" aria-labelledby="expert-security-heading">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div class="flex items-center gap-3">
            <span class="flex h-10 w-10 items-center justify-center rounded-xl bg-violet-50 text-violet-700"><AdminIcon name="lock" :size="18" /></span>
            <div><h3 id="expert-security-heading" class="font-bold text-slate-800">Bảo mật tài khoản</h3><p class="mt-1 text-xs text-slate-500">Đổi mật khẩu cần xác nhận bằng mã gửi tới {{ profile.email || 'email của bạn' }}.</p></div>
          </div>
          <button type="button" class="rounded-xl border border-slate-200 px-4 py-2 text-sm font-semibold text-slate-700 hover:border-violet-200 hover:bg-violet-50 hover:text-violet-700" :aria-expanded="changePasswordOpen" @click="changePasswordOpen = !changePasswordOpen">{{ changePasswordOpen ? 'Đóng' : 'Đổi mật khẩu' }}</button>
        </div>
        <div v-if="changePasswordOpen" class="max-w-md">
          <ChangePasswordPanel />
        </div>
      </article>
      <article class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm xl:col-span-2">
        <header class="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-4">
          <div><h3 class="font-bold text-slate-800">Học viên đang học</h3><p class="mt-1 text-xs text-slate-500">{{ studentsTotal }} học viên được phân công cho bạn</p></div>
          <button type="button" class="rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50 disabled:opacity-50" :disabled="studentsLoading" @click="loadStudents">Làm mới</button>
        </header>
        <div class="overflow-x-auto">
          <table class="w-full min-w-[620px] text-left text-sm">
            <thead class="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th class="px-5 py-3 font-semibold">Học viên</th>
                <th class="px-5 py-3 font-semibold">Email</th>
                <th class="px-5 py-3 font-semibold">Ngày bắt đầu</th>
                <th class="px-5 py-3 font-semibold">Trạng thái</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-100">
              <template v-if="studentsLoading && !students.length">
                <tr v-for="index in 3" :key="index"><td colspan="4" class="px-5 py-3"><div class="h-8 animate-pulse rounded-lg bg-slate-100"></div></td></tr>
              </template>
              <tr v-else-if="studentsError">
                <td colspan="4" class="px-5 py-10 text-center text-sm text-rose-600">{{ studentsError }} <button type="button" class="ml-1 font-semibold underline" @click="loadStudents">Thử lại</button></td>
              </tr>
              <tr v-else-if="!students.length">
                <td colspan="4" class="px-5 py-12 text-center">
                  <AdminIcon name="users" :size="26" class="mx-auto text-slate-300" />
                  <p class="mt-2 font-semibold text-slate-600">Chưa có học viên nào</p>
                  <p class="mt-1 text-xs text-slate-400">Học viên được phân công cho bạn sẽ hiển thị tại đây.</p>
                </td>
              </tr>
              <template v-else>
                <tr v-for="student in students" :key="student.id" class="hover:bg-slate-50/70">
                  <td class="px-5 py-3">
                    <div class="flex items-center gap-3">
                      <span class="flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-full bg-blue-100 text-xs font-bold text-blue-700">
                        <img v-if="student.avatar_url" :src="student.avatar_url" :alt="`Ảnh đại diện ${student.full_name}`" class="h-full w-full object-cover" />
                        <span v-else>{{ initialsOf(student.full_name) }}</span>
                      </span>
                      <span class="font-semibold text-slate-800">{{ student.full_name }}</span>
                    </div>
                  </td>
                  <td class="px-5 py-3 text-slate-600">{{ student.email }}</td>
                  <td class="px-5 py-3 text-slate-600">{{ new Date(student.enrolled_at).toLocaleDateString('vi-VN') }}</td>
                  <td class="px-5 py-3">
                    <span class="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ring-inset" :class="student.is_active ? 'bg-emerald-50 text-emerald-700 ring-emerald-600/20' : 'bg-rose-50 text-rose-700 ring-rose-600/20'"><span class="h-1.5 w-1.5 rounded-full bg-current"></span>{{ student.is_active ? 'Đang hoạt động' : 'Đã khóa' }}</span>
                  </td>
                </tr>
              </template>
            </tbody>
          </table>
        </div>
        <AppPagination :skip="studentsSkip" :limit="studentsLimit" :total="studentsTotal" :page-size-options="[10, 20, 50]" item-label="học viên" :disabled="studentsLoading" @change="onStudentsPage" />
      </article>
    </section>
  </section>
</template>
