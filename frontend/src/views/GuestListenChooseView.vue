<script setup>
import { computed } from 'vue'
import AppHeader from '../components/common/AppHeader.vue'
import Footer from '../components/common/Footer.vue'
import FeatureMaintenancePanel from '../components/common/FeatureMaintenancePanel.vue'
import ListenChooseGame from '../components/guest-learning/ListenChooseGame.vue'
import { FEATURE_STATES } from '../config/systemFeatures'
import { authStore } from '../stores/authStore'
import { systemStatusStore } from '../stores/systemStatusStore'

// Trò chơi thuộc «Học thử»: Admin đặt Bảo trì (hoặc cả hệ thống bảo trì) → hiện khối bảo trì.
const maintenance = computed(() => authStore.role !== 'ADMIN' && (
  systemStatusStore.featureState('guest.learning', 'GUEST') === FEATURE_STATES.MAINTENANCE
  || systemStatusStore.isSystemMaintenance(authStore.role)
))
</script>

<template>
  <div class="min-h-screen w-full overflow-x-clip bg-kids-bg">
    <AppHeader />
    <main>
      <FeatureMaintenancePanel v-if="maintenance" feature="guest.learning" class="py-16" />
      <ListenChooseGame v-else />
    </main>
    <Footer />
  </div>
</template>
