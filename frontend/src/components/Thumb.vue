<template>
  <div class="thumb" :style="{ width: w + 'px', height: h + 'px', background: img && !broken ? '#efede8' : color }">
    <img v-if="img && !broken" :src="img" alt="" loading="lazy" referrerpolicy="no-referrer" @error="broken = true" />
    <span v-else :style="{ fontSize: Math.round(w / 3.2) + 'px' }">{{ letter }}</span>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
const props = defineProps({ item: Object, w: { type: Number, default: 92 }, h: { type: Number, default: 112 } })
const broken = ref(false)
const img = computed(() => props.item?.thumb)
const COLORS = { phone: '#2b2f3a', plan: '#3d3ad9', broadband: '#1f6b4a', data_pack: '#2e6f8e', benefit: '#b13505', voucher: '#8a5a00', device: '#4e5866', goods: '#6b6e75' }
const color = computed(() => COLORS[props.item?.kind] || '#6b6e75')
const letter = computed(() => (props.item?.brand || props.item?.kind_label || props.item?.title || '商').slice(0, 1))
</script>
