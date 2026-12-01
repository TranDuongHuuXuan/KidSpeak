<script setup>
import ChatShell from '../../components/chat/ChatShell.vue'
</script>

<template>
  <ChatShell
    variant="admin"
    title="Tin nhắn"
    subtitle="Trao đổi với Quản trị viên và học sinh của bạn"
    :contact-roles="['ADMIN', 'STUDENT']"
    students-restricted
  />
</template>
