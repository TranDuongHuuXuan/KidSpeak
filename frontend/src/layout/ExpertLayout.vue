<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import ExpertHeader from '../components/expert/ExpertHeader.vue'
import ExpertSidebar from '../components/expert/ExpertSidebar.vue'
import { useChatConnection } from '../composable/useChatConnection'
import SystemBanner from '../components/common/SystemBanner.vue'
import FeatureMaintenancePanel from '../components/common/FeatureMaintenancePanel.vue'
import { featureForRoute, FEATURE_STATES } from '../config/systemFeatures'
import { featureStateOf } from '../composable/useFeatureState'

useChatConnection()
const route = useRoute()
const mobileOpen = ref(false)
const collapsed = ref(false)
const title = computed(() => route.meta.title || 'Tổng quan')
const maintenanceFeature = computed(() => {
  const key = featureForRoute(route.name)
  return key && featureStateOf(key) === FEATURE_STATES.MAINTENANCE ? key : null
})

onMounted(() => document.documentElement.setAttribute('data-theme', 'expert'))
onUnmounted(() => document.documentElement.removeAttribute('data-theme'))
</script>

<template>
  <div class="flex h-dvh overflow-hidden bg-slate-50 text-slate-700">
    <ExpertSidebar
      :mobile-open="mobileOpen"
      :collapsed="collapsed"
      @close="mobileOpen = false"
      @navigate="mobileOpen = false"
      @toggle-collapse="collapsed = !collapsed"
    />
    <main class="flex min-w-0 flex-1 flex-col overflow-hidden">
      <ExpertHeader :title="title" @toggle-menu="mobileOpen = !mobileOpen" />
      <SystemBanner />
      <!-- relative: chứa các phần tử absolute (vd. input sr-only) trong vùng cuộn; thiếu nó chúng làm trang dài ra,
           cả khung bị cuộn theo cửa sổ và sidebar trôi mất. -->
      <div class="relative min-h-0 flex-1 overflow-y-auto">
        <!-- Chức năng đang bảo trì: giữ sidebar + header, thay nội dung trang bằng thông báo bảo trì. -->
        <FeatureMaintenancePanel v-if="maintenanceFeature" :feature="maintenanceFeature" theme="expert" />
        <RouterView v-else />
      </div>
    </main>
  </div>
</template>
