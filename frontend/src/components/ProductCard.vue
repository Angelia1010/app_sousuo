<template>
  <div class="card">
    <button class="tb" aria-label="查看商品" @click="open"><Thumb :item="item" /></button>
    <div class="body">
      <button class="name" @click="open">{{ item.title }}</button>
      <div class="small sub">{{ subline }}</div>
      <div class="tags">
        <span v-for="s in item.matched_scenes" :key="'m' + s" class="tag ai">{{ s }}</span>
        <span v-for="s in otherScenes" :key="s" class="tag plain">{{ s }}</span>
        <span v-for="b in item.benefits.slice(0, 3)" :key="b" class="tag">{{ b }}</span>
      </div>
      <div class="pr">
        <span class="price big">{{ item.price_text }}</span>
        <span v-if="item.deal" class="small muted">合约到手 {{ money(item.deal.hand_price) }}</span>
        <span v-else-if="item.monthly_fee && item.kind === 'plan'" class="small muted">月费 {{ money(item.monthly_fee) }}</span>
      </div>
      <div class="acts">
        <button class="pill" :class="{ on: store.inCmp(item.id) }" @click="store.toggleCmp(item)">{{ store.inCmp(item.id) ? '✓ 已加入对比' : '＋ 对比' }}</button>
        <span style="flex: 1"></span>
        <button v-if="item.kind === 'phone'" class="pill primary" @click="router.push({ path: '/p/' + item.id, query: { mode: 'contract' } })">合约购机</button>
        <button v-else class="pill outline" @click="open">查看</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import Thumb from './Thumb.vue'
import { store } from '../store'
import { money } from '../api'

const props = defineProps({ item: Object })
const router = useRouter()
const open = () => router.push('/p/' + props.item.id)
const otherScenes = computed(() => props.item.scene_tags.filter((s) => !props.item.matched_scenes.includes(s)).slice(0, 2))
const subline = computed(() => {
  const i = props.item
  if (i.kind === 'phone') {
    const parts = []
    if (i.storages.length) parts.push(i.storages.join(' / '))
    if (i.colors.length) parts.push(`${i.colors.length} 种颜色`)
    if (!parts.length) parts.push(`${i.sku_count} 个在售版本`)
    return parts.join(' · ')
  }
  const parts = [i.kind_label]
  if (i.data_gb) parts.push(`${i.data_gb}GB 流量`)
  if (i.voice_min) parts.push(`${i.voice_min} 分钟`)
  if (parts.length === 1 && (i.selling_point || i.descrip)) parts.push((i.selling_point || i.descrip).slice(0, 26))
  return parts.join(' · ')
})
</script>

<style scoped>
.card { display: flex; gap: 10px; padding: 12px; border-radius: 14px; background: #fff; }
.tb { border: 0; padding: 0; background: transparent; }
.body { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.name { border: 0; background: transparent; padding: 0; text-align: left; font-size: 15px; font-weight: 700; color: var(--ink); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.sub { color: var(--ink2); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tags { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 4px; min-height: 4px; }
.pr { display: flex; align-items: baseline; gap: 6px; margin-top: 4px; flex-wrap: wrap; }
.big { font-size: 18px; }
.acts { display: flex; align-items: center; gap: 6px; margin-top: 6px; }
</style>
