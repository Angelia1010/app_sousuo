<template>
  <div class="app">
    <router-view :key="$route.fullPath" />
    <div v-if="store.toast" class="toast" role="status">{{ store.toast }}</div>
  </div>
</template>

<script setup>
import { store } from './store'
</script>
