<template>
  <svg :width="size" :height="size" viewBox="0 0 24 24" aria-hidden="true" v-bind="attrs">
    <template v-if="name === 'search'"><circle cx="11" cy="11" r="7" /><path d="M20 20l-4-4" /></template>
    <template v-else-if="name === 'back'"><path d="M15 5l-7 7 7 7" /></template>
    <template v-else-if="name === 'spark'"><path d="M12 2l2.2 6.3L20 10l-5.8 1.7L12 18l-2.2-6.3L4 10l5.8-1.7z" /><path d="M19 15l.9 2.4L22 18l-2.1.6L19 21l-.9-2.4L16 18l2.1-.6z" /></template>
    <template v-else-if="name === 'close'"><path d="M6 6l12 12M18 6L6 18" /></template>
    <template v-else-if="name === 'send'"><path d="M4 12l16-8-6 16-2-6z" /></template>
  </svg>
</template>

<script setup>
import { computed } from 'vue'
const props = defineProps({ name: String, size: { type: Number, default: 18 }, color: { type: String, default: 'currentColor' } })
const attrs = computed(() =>
  props.name === 'spark'
    ? { fill: props.color }
    : { fill: 'none', stroke: props.color, 'stroke-width': 2.2, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' },
)
</script>
