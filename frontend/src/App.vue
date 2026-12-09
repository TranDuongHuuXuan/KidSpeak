<script setup>
import { computed, onMounted, onUnmounted } from 'vue'
import { useRoute } from 'vue-router'
import ToastContainer from './components/common/toast/ToastContainer.vue'
import SystemBanner from './components/common/SystemBanner.vue'
import { toast } from './composable/useToast'

const route = useRoute()
// Trang công khai (trang chủ, đăng nhập, tin tức...) hiện banner ở đầu trang; trang trong khu vực
// học sinh / giáo viên đặt banner dưới header của layout; khu vực Admin không hiện.
const isPublicPage = computed(() => route.matched.length > 0 && !route.matched.some((record) => record.meta.requiresAuth))

function showForbidden(event) {
  toast.error('Không có quyền', event.detail?.message || 'Bạn không có quyền thực hiện thao tác này.')
}

function showAccountDisabled(event) {
  toast.error('Tài khoản đã bị khóa', event.detail?.message || 'Tài khoản của quý khách đã bị khóa! Vui lòng liên hệ bộ phận hỗ trợ để được giải quyết.')
}

onMounted(() => window.addEventListener('kidspeak:api-forbidden', showForbidden))
onMounted(() => window.addEventListener('kidspeak:account-disabled', showAccountDisabled))
onUnmounted(() => {
  window.removeEventListener('kidspeak:api-forbidden', showForbidden)
  window.removeEventListener('kidspeak:account-disabled', showAccountDisabled)
})
</script>

<template>
  <SystemBanner v-if="isPublicPage" />
  <RouterView />
  <ToastContainer />
</template>
