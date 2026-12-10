<template>
  <div>
    <div class="top">
      <button class="icon-btn" aria-label="返回" @click="router.back()"><Icon name="back" :size="22" /></button>
      <h1 class="ttl">{{ item ? item.title : '' }}</h1>
    </div>
    <div v-if="error" class="empty">{{ error }}</div>
    <div v-else-if="!item" style="padding: 12px"><div class="skeleton" style="height: 280px"></div></div>
    <div v-else style="padding-bottom: 84px">
      <div class="hero"><Thumb :item="item" :w="150" :h="150" /></div>
      <div class="pricebox">
        <div style="display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap">
          <span class="price" style="font-size: 24px">{{ item.price_text }}</span>
          <span class="small muted">{{ item.kind_label }}<template v-if="item.brand"> · {{ item.brand }}</template><template v-if="item.sku_count > 1"> · {{ item.sku_count }} 个在售版本</template></span>
        </div>
        <div v-if="p.selling_point || p.descrip" class="small" style="color: var(--ink2); margin-top: 4px">{{ p.selling_point || p.descrip }}</div>
        <div class="tags" style="margin-top: 6px">
          <span v-for="s in item.scene_tags" :key="s" class="tag plain">{{ s }}</span>
          <span v-for="b in item.benefits" :key="b" class="tag">{{ b }}</span>
          <span v-if="item.data_gb" class="tag ai">{{ item.data_gb }}GB 流量</span>
          <span v-if="item.voice_min" class="tag ai">{{ item.voice_min }} 分钟</span>
        </div>
      </div>

      <section v-if="detail.variants.length > 1" class="section">
        <h2>版本</h2>
        <div class="vars">
          <div v-for="v in detail.variants.slice(0, showAllVars ? 99 : 8)" :key="v.id" class="var">
            <span>{{ [v.storage, v.color].filter(Boolean).join(' · ') || v.title }}</span>
            <span class="price" style="font-size: 13px">{{ v.price_text }}</span>
          </div>
        </div>
        <button v-if="detail.variants.length > 8 && !showAllVars" class="pill" style="margin-top: 8px" @click="showAllVars = true">展开全部 {{ detail.variants.length }} 个版本</button>
      </section>

      <section v-if="item.kind === 'phone' && item.price_min" class="section">
        <h2>机卡合一 · 算到手价</h2>
        <div class="seg">
          <button v-for="m in modes" :key="m.k" :class="{ on: mode === m.k }" @click="mode = m.k">{{ m.n }}</button>
        </div>
        <div v-if="mode === 'contract' && dealRes" class="tiers">
          <button v-for="t in dealRes.tiers" :key="t.fee" class="pill" :class="{ on: planFee === t.fee }" @click="planFee = t.fee">{{ t.fee }}元档</button>
        </div>
        <div class="small" style="color: var(--ink2); margin-top: 8px">{{ dealRes ? dealRes.plan_note : '' }}</div>
        <div v-if="dealRes" class="dealrow">
          <div><div class="small muted">手机到手价</div><div class="hand">{{ money(dealRes.hand_price) }}</div></div>
          <div v-if="dealRes.monthly_avg" style="text-align: right">
            <div class="small muted">月均成本（机+套餐）</div>
            <div class="mon">{{ money(Math.round(dealRes.monthly_avg)) }}<span style="font-size: 13px; font-weight: 500">/月</span></div>
          </div>
        </div>
        <div v-if="dealRes" class="lines">
          <div v-for="ln in dealRes.lines" :key="ln.label" class="ln">
            <span style="color: var(--ink2)">{{ ln.label }}</span>
            <span :style="{ color: ln.sign === '-' ? 'var(--ok)' : ln.sign === '+' ? 'var(--warn)' : 'var(--ink)' }">{{ ln.sign === '-' ? '−' : ln.sign }}{{ money(ln.amount) }}</span>
          </div>
        </div>
        <label class="pts"><input v-model="usePoints" type="checkbox" />用积分抵扣（示例账户 12,800 积分）</label>
        <div class="tiny muted">机价取自商品库（取该机型在售最低版本）；{{ dealRes && dealRes.rule_note ? dealRes.rule_note : '补贴按套餐规则计算' }}</div>
      </section>

      <section class="section ask">
        <div class="tt"><Icon name="spark" :size="16" color="#3D3AD9" />问一问</div>
        <div class="qs">
          <button v-for="qq in detail.questions" :key="qq" class="qb" :class="{ on: asked === qq }" @click="ask(qq)">{{ qq }}</button>
        </div>
        <div v-if="asking" class="ans"><div class="skeleton" style="height: 16px; width: 80%"></div></div>
        <div v-else-if="answer" class="ans">
          <div style="font-size: 14px; line-height: 1.6; white-space: pre-wrap">{{ answer.answer }}</div>
          <div class="tiny" style="color: var(--ink2); margin-top: 4px">依据：{{ answer.basis }}<template v-if="answer.source !== 'llm'"> · 规则回答（未调用大模型）</template></div>
        </div>
        <form class="askbox" @submit.prevent="ask(freeQ)">
          <input v-model="freeQ" :placeholder="item.kind === 'phone' ? '关于这台手机，想问什么都行…' : '关于这个商品，想问什么都行…'" aria-label="提问" />
          <button type="submit" aria-label="发送" class="send"><Icon name="send" :size="16" color="#3D3AD9" /></button>
        </form>
      </section>
    </div>

    <div v-if="item" class="bottom">
      <button class="b1" :class="{ on: store.inCmp(item.id) }" @click="store.toggleCmp(item)">{{ store.inCmp(item.id) ? '✓ 已对比' : '加入对比' }}</button>
      <a v-if="p.detail_url" class="b2" :href="p.detail_url" target="_blank" rel="noopener">{{ buyLabel }}</a>
      <button v-else class="b2" @click="store.flash('进入下单：' + item.title + '（演示到此为止）')">{{ buyLabel }}</button>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from '../components/Icon.vue'
import Thumb from '../components/Thumb.vue'
import { api, money } from '../api'
import { store } from '../store'

const route = useRoute()
const router = useRouter()
const id = route.params.id
const detail = ref({ variants: [], questions: [] })
const item = ref(null)
const p = computed(() => detail.value.product || {})
const error = ref('')
const showAllVars = ref(false)
const modes = [{ k: 'bare', n: '单买手机' }, { k: 'contract', n: '合约购机' }, { k: 'deposit', n: '存费送机' }]
const mode = ref(route.query.mode || 'contract')
const planFee = ref(null)
const usePoints = ref(false)
const dealRes = ref(null)
const asked = ref('')
const answer = ref(null)
const asking = ref(false)
const freeQ = ref('')
const buyLabel = computed(() => (item.value?.kind === 'phone' ? { bare: '立即购买', contract: '合约购机', deposit: '存费送机' }[mode.value] : '立即办理'))

api.product(id).then((d) => {
  detail.value = d
  item.value = d.item
  if (d.item.kind === 'phone' && d.item.price_min) loadDeal()
}).catch((e) => (error.value = '商品加载失败：' + e.message))

async function loadDeal() {
  const params = { mode: mode.value, use_points: usePoints.value, points: usePoints.value ? 12800 : 0 }
  if (planFee.value) params.plan_fee = planFee.value
  dealRes.value = await api.deal(id, params)
  if (!planFee.value && dealRes.value.tier) planFee.value = dealRes.value.tier.fee
}
watch([mode, planFee, usePoints], () => item.value && loadDeal())

async function ask(question) {
  question = (question || '').trim()
  if (!question) return
  asked.value = question
  asking.value = true
  answer.value = null
  try {
    answer.value = await api.ask(id, question)
  } catch (e) {
    answer.value = { answer: '暂时无法回答：' + e.message, basis: '—', source: 'error' }
  } finally {
    asking.value = false
    freeQ.value = ''
  }
}
</script>

<style scoped>
.ttl { margin: 0; font-size: 16px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.hero { height: 190px; background: #efede8; display: flex; align-items: center; justify-content: center; }
.pricebox { background: #fff; padding: 12px 16px; }
.tags { display: flex; flex-wrap: wrap; gap: 4px; }
.vars { display: flex; flex-direction: column; gap: 6px; margin-top: 10px; }
.var { display: flex; justify-content: space-between; gap: 10px; font-size: 13px; padding: 8px 10px; border-radius: 10px; background: #faf9f7; }
.seg { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; margin-top: 10px; padding: 4px; border-radius: 12px; background: #f1f0ec; }
.seg button { height: 40px; border-radius: 9px; border: 0; background: transparent; font-size: 13px; color: var(--ink); }
.seg button.on { background: #fff; font-weight: 700; }
.tiers { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
.dealrow { display: flex; align-items: flex-end; justify-content: space-between; margin-top: 12px; }
.hand { font-size: 34px; font-weight: 900; line-height: 1.05; color: var(--brand-ink); white-space: nowrap; }
.mon { font-size: 22px; font-weight: 900; line-height: 1.1; white-space: nowrap; }
.lines { margin-top: 10px; border-top: 1px solid var(--line); padding-top: 8px; display: flex; flex-direction: column; gap: 4px; }
.ln { display: flex; justify-content: space-between; font-size: 13px; }
.pts { display: flex; align-items: center; gap: 10px; min-height: 44px; margin-top: 6px; font-size: 13px; }
.pts input { width: 20px; height: 20px; accent-color: var(--brand); }
.ask { border: 1.5px solid var(--ai-line); }
.tt { display: flex; align-items: center; gap: 6px; font-weight: 700; color: var(--ai-ink); }
.qs { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
.qb { min-height: 34px; padding: 4px 12px; border-radius: 17px; font-size: 13px; border: 1px solid var(--ai-line); background: #fff; color: var(--ai-ink); }
.qb.on { background: var(--ai-bg); }
.ans { margin-top: 10px; padding: 10px 12px; border-radius: 12px; background: var(--ai-bg); }
.askbox { display: flex; align-items: center; gap: 8px; margin-top: 10px; height: 40px; padding: 0 4px 0 12px; border-radius: 20px; background: #f1f0ec; }
.askbox input { flex: 1; min-width: 0; border: 0; outline: none; background: transparent; font-size: 13px; }
.send { width: 34px; height: 34px; border-radius: 17px; border: 0; background: #fff; display: flex; align-items: center; justify-content: center; }
.bottom { position: fixed; left: 50%; transform: translateX(-50%); bottom: 0; width: min(480px, 100vw); display: flex; gap: 8px; padding: 10px 12px 14px; background: #fff; border-top: 1px solid var(--line); z-index: 20; }
.b1 { flex: 1; height: 44px; border-radius: 22px; border: 1px solid #c8c6c0; background: #fff; font-size: 14px; color: var(--ink); }
.b1.on { border-color: var(--ai); background: var(--ai-bg); color: var(--ai-ink); }
.b2 { flex: 1.3; height: 44px; border-radius: 22px; border: 0; background: var(--brand); color: #fff; font-size: 14px; font-weight: 700; display: flex; align-items: center; justify-content: center; text-decoration: none; }
</style>
