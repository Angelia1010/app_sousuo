<template>
  <section class="ai-box">
    <div class="ai-head">
      <div class="ai-title"><Icon name="spark" :size="16" color="#3D3AD9" />AI 帮你挑</div>
      <button class="tog" @click="open = !open">{{ open ? '收起' : '展开' }}</button>
    </div>
    <div class="inner">
      <template v-if="loading">
        <div class="skeleton" style="height: 18px; width: 85%"></div>
        <div v-if="open" style="display: flex; flex-direction: column; gap: 10px; margin-top: 10px">
          <div v-for="n in 3" :key="n" class="skeleton" style="height: 72px"></div>
        </div>
      </template>
      <template v-else-if="data">
        <p class="sum">{{ data.summary }}</p>
        <div v-if="open && data.recs.length" class="recs">
          <div v-for="(r, i) in data.recs" :key="r.item.id" class="rec">
            <button class="tb" aria-label="查看商品" @click="go(r.item)"><Thumb :item="r.item" :w="52" :h="64" /></button>
            <div style="flex: 1; min-width: 0">
              <div class="row1">
                <button class="nm" @click="go(r.item)">{{ i + 1 }}. {{ r.item.title }}</button>
                <span class="price">{{ r.item.price_text }}</span>
              </div>
              <div class="small why">{{ r.reason }}</div>
              <div v-if="r.item.deal" class="small deal">合约到手 {{ money(r.item.deal.hand_price) }}（{{ r.item.deal.plan_fee }}元档）</div>
              <div class="acts">
                <button class="pill" :class="{ on: store.inCmp(r.item.id) }" @click="store.toggleCmp(r.item)">{{ store.inCmp(r.item.id) ? '✓ 对比' : '＋ 对比' }}</button>
                <button v-if="r.item.kind === 'phone'" class="pill primary" @click="router.push({ path: '/p/' + r.item.id, query: { mode: 'contract' } })">合约购机</button>
                <button v-else class="pill outline" @click="go(r.item)">查看</button>
              </div>
            </div>
          </div>
        </div>
        <div v-if="open" class="tiny muted note">价格取自商品库；推荐理由由{{ data.source === 'llm' ? ' AI ' : '规则' }}依据商品信息生成{{ hasDeal ? '；合约到手价按示例补贴规则计算' : '' }}</div>
      </template>
      <p v-else-if="error" class="sum muted">{{ error }}</p>
    </div>
  </section>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import Icon from './Icon.vue'
import Thumb from './Thumb.vue'
import { store } from '../store'
import { money } from '../api'

const props = defineProps({ data: Object, loading: Boolean, error: String })
const open = ref(true)
const router = useRouter()
const go = (item) => router.push('/p/' + item.id)
const hasDeal = computed(() => props.data?.recs?.some((r) => r.item.deal))
</script>

<style scoped>
.tog { height: 30px; padding: 0 10px; border-radius: 15px; border: 0; background: #fff; color: var(--ai-ink); font-size: 12px; }
.inner { padding: 10px 12px 12px; }
.sum { margin: 0; font-size: 14px; line-height: 1.6; }
.recs { display: flex; flex-direction: column; gap: 10px; margin-top: 10px; }
.rec { display: flex; gap: 10px; padding: 10px; border-radius: 12px; background: #faf9f7; }
.tb { border: 0; padding: 0; background: transparent; }
.row1 { display: flex; justify-content: space-between; gap: 6px; align-items: baseline; }
.nm { border: 0; background: transparent; padding: 0; font-size: 14px; font-weight: 700; color: var(--ink); text-align: left; }
.why { color: var(--ink2); margin-top: 2px; }
.deal { color: var(--ai-ink); margin-top: 2px; }
.acts { display: flex; gap: 6px; margin-top: 8px; }
.note { margin-top: 10px; }
</style>
