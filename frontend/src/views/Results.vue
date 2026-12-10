<template>
  <div>
    <form class="top" @submit.prevent="submit">
      <button type="button" class="icon-btn" aria-label="返回" @click="router.push('/')"><Icon name="back" :size="22" /></button>
      <div class="searchbox"><input v-model="input" aria-label="搜索" /></div>
      <button class="btn-text" type="submit">搜索</button>
    </form>

    <div v-if="res && isAI" style="padding: 10px 12px 0">
      <AiCard v-if="res.total && aiMode" :data="rec" :loading="recLoading" :error="recError" />
      <div class="chips-wrap">
        <div class="small muted" style="margin-bottom: 6px">
          {{ res.parse_source === 'llm' ? 'AI 理解的条件' : res.parse_source === 'user' ? '当前条件' : '识别到的条件' }} · 点标签可修改
        </div>
        <div class="chips">
          <div v-for="c in res.chips" :key="c.key" class="chip">
            <template v-if="editing === c.key">
              <input v-model.number="editVal" class="chip-in" type="number" :aria-label="c.label" @keydown.enter.prevent="applyEdit(c)" @blur="applyEdit(c)" />
            </template>
            <button v-else class="cl" @click="startEdit(c)">{{ chipLabel(c) }}</button>
            <button class="cx" aria-label="删除条件" @click="removeChip(c)">×</button>
          </div>
          <div class="add-wrap">
            <button class="add" @click="showAdd = !showAdd">＋ 加条件</button>
            <div v-if="showAdd" class="menu">
              <button v-for="s in addOptions" :key="s.label" class="mi" @click="addChip(s)">{{ s.label }}</button>
              <div v-if="!addOptions.length" class="small muted" style="padding: 8px">没有更多可加的条件</div>
            </div>
          </div>
        </div>
        <div v-if="res.relaxed.length" class="small relax">没有完全符合的商品，已放宽：{{ res.relaxed.join('、') }}</div>
      </div>
    </div>

    <div class="sortbar">
      <button v-for="s in sorts" :key="s.k" class="sb" :class="{ on: sort === s.k }" @click="setSort(s.k)">{{ s.n }}</button>
      <span style="flex: 1"></span>
      <span class="small muted">共 {{ res ? res.total : '…' }} 件</span>
    </div>

    <div v-if="loading && !res" style="padding: 0 12px; display: flex; flex-direction: column; gap: 8px">
      <div v-for="n in 4" :key="n" class="skeleton" style="height: 136px; border-radius: 14px"></div>
    </div>
    <div v-else-if="error" class="empty">{{ error }}</div>
    <div v-else-if="res && !res.total" class="empty">没有符合条件的商品。删掉一个标签试试，或换个说法。</div>
    <div class="list">
      <ProductCard v-for="it in items" :key="it.group_key" :item="it" />
      <button v-if="res && items.length < res.total" class="more" :disabled="loading" @click="loadMore">{{ loading ? '加载中…' : '加载更多' }}</button>
    </div>

    <div v-if="store.cmp.length" class="cmp-bar">
      <div style="flex: 1; font-size: 13px">已选 {{ store.cmp.length }}/3 款 · {{ store.cmp.length < 2 ? '再选 1 款' : 'AI 会标出差异' }}</div>
      <button class="cb-clear" @click="store.clearCmp()">清空</button>
      <button class="cb-go" :class="{ ready: store.cmp.length >= 2 }" @click="goCompare">开始对比</button>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from '../components/Icon.vue'
import AiCard from '../components/AiCard.vue'
import ProductCard from '../components/ProductCard.vue'
import { api } from '../api'
import { store } from '../store'

const route = useRoute()
const router = useRouter()
const q = route.query.q || ''
const input = ref(q)
const res = ref(null)
const items = ref([])
const loading = ref(false)
const error = ref('')
const sort = ref('relevance')
const page = ref(1)
const filters = ref(null)
const rec = ref(null)
const recLoading = ref(false)
const recError = ref('')
const editing = ref('')
const editVal = ref(null)
const showAdd = ref(false)
let recSeq = 0
const aiMode = ref(false) // 只有需求句才出 AI 卡片；短词、型号、类目浏览不出

const isAI = computed(() => res.value && (res.value.mode === 'ai' || res.value.parse_source === 'user'))
const sorts = computed(() => [
  { k: 'relevance', n: isAI.value ? 'AI 综合' : '综合' },
  { k: 'price_asc', n: '价格↑' },
  { k: 'price_desc', n: '价格↓' },
])
const SCENES = ['拍照', '大屏', '长续航', '小屏轻巧', '游戏性能', '性价比', '适合长辈', '折叠屏']
const PRICES = [1000, 2000, 3000, 5000, 8000]

const addOptions = computed(() => {
  if (!res.value) return []
  const f = filters.value || {}
  const out = []
  const isPhone = (f.kinds || []).includes('phone') || res.value.items.some((i) => i.kind === 'phone')
  if (isPhone) SCENES.filter((s) => !(f.scenes || []).includes(s)).forEach((s) => out.push({ label: s, patch: { scenes: [...(f.scenes || []), s] } }))
  if (!f.price_max) PRICES.forEach((p) => out.push({ label: `¥${p.toLocaleString()}以内`, patch: { price_max: p } }))
  res.value.facets.brands.filter((b) => !(f.brands || []).includes(b)).slice(0, 6).forEach((b) => out.push({ label: b, patch: { brands: [...(f.brands || []), b] } }))
  if (isPhone && !f.storage_min_gb) [256, 512].forEach((g) => out.push({ label: `存储≥${g}GB`, patch: { storage_min_gb: g } }))
  return out
})

function chipLabel(c) {
  return c.key.startsWith('scenes:') && c.label !== '折叠屏' ? c.label + '优先' : c.label
}

async function run(reset = true) {
  loading.value = true
  error.value = ''
  try {
    if (reset) page.value = 1
    const body = { q, sort: sort.value, page: page.value, size: 20 }
    if (filters.value) body.filters = filters.value
    else if (route.query.kind) body.filters = { kinds: [route.query.kind] }
    const r = await api.search(body)
    if (reset) items.value = r.items
    else items.value = items.value.concat(r.items)
    const filtersChanged = JSON.stringify(r.filters) !== JSON.stringify(filters.value)
    if (!res.value) aiMode.value = r.mode === 'ai' && !route.query.kind
    res.value = r
    filters.value = r.filters
    if (reset && filtersChanged && aiMode.value && r.total) loadRec()
  } catch (e) {
    error.value = '搜索失败：' + e.message
  } finally {
    loading.value = false
  }
}

async function loadRec() {
  const seq = ++recSeq
  recLoading.value = true
  recError.value = ''
  try {
    const r = await api.recommend(q || input.value, filters.value)
    if (seq === recSeq) rec.value = r
  } catch (e) {
    if (seq === recSeq) recError.value = 'AI 推荐暂时不可用，下方结果不受影响。'
  } finally {
    if (seq === recSeq) recLoading.value = false
  }
}

function patchFilters(patch) {
  filters.value = { ...filters.value, ...patch }
  showAdd.value = false
  run()
}

function removeChip(c) {
  const f = { ...filters.value }
  const [k, v] = c.key.split(':')
  if (v !== undefined) f[k] = (f[k] || []).filter((x) => x !== v)
  else if (k === 'price_range') { f.price_min = null; f.price_max = null }
  else if (k === 'keywords') f.keywords = ''
  else f[k] = null
  filters.value = f
  run()
}

function startEdit(c) {
  if (!c.editable) return store.flash('数值类标签可点击修改，其他标签可 × 删除')
  editing.value = c.key
  editVal.value = c.value
}

function applyEdit(c) {
  if (editing.value !== c.key) return
  editing.value = ''
  const v = Number(editVal.value)
  if (!v || v <= 0) return
  const key = c.key === 'price_range' ? 'price_max' : c.key
  patchFilters({ [key]: v })
}

function addChip(s) { patchFilters(s.patch) }
function setSort(k) { sort.value = k; run() }
function loadMore() { page.value += 1; run(false) }
function submit() {
  const t = input.value.trim()
  if (!t) return
  store.addHistory(t)
  router.push({ path: '/search', query: { q: t } })
}
function goCompare() {
  if (store.cmp.length < 2) return store.flash('至少选 2 款才能对比')
  router.push({ path: '/compare', query: { ids: store.cmp.map((x) => x.id).join(',') } })
}

run()
</script>

<style scoped>
.chips-wrap { padding: 10px 0 2px; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.chip { display: flex; align-items: center; height: 32px; border-radius: 16px; background: var(--ink); color: #fff; overflow: hidden; }
.cl { height: 32px; padding: 0 4px 0 12px; border: 0; background: transparent; color: #fff; font-size: 13px; }
.cx { width: 28px; height: 32px; border: 0; background: transparent; color: #b9bbc1; font-size: 15px; }
.chip-in { width: 80px; height: 26px; margin-left: 6px; border: 0; border-radius: 13px; padding: 0 8px; font-size: 13px; }
.add-wrap { position: relative; }
.add { height: 32px; padding: 0 12px; border-radius: 16px; border: 1px dashed #8a8d94; background: transparent; font-size: 13px; color: var(--ink); }
.menu { position: absolute; z-index: 15; top: 36px; left: 0; width: 220px; max-height: 280px; overflow: auto; background: #fff; border-radius: 12px; box-shadow: 0 8px 28px rgba(0, 0, 0, .14); padding: 6px; display: flex; flex-wrap: wrap; gap: 6px; }
.mi { height: 30px; padding: 0 10px; border-radius: 15px; border: 1px solid var(--line); background: #faf9f7; font-size: 12px; }
.relax { margin-top: 8px; color: var(--warn); background: var(--warn-bg); padding: 6px 10px; border-radius: 8px; }
.sortbar { display: flex; align-items: center; gap: 4px; padding: 10px 12px 6px; position: sticky; top: 64px; z-index: 5; background: var(--bg); }
.sb { height: 34px; padding: 0 10px; border: 0; background: transparent; font-size: 14px; color: var(--ink); }
.sb.on { font-weight: 700; color: var(--brand-ink); }
.list { display: flex; flex-direction: column; gap: 8px; padding: 2px 12px 90px; }
.more { height: 44px; border-radius: 22px; border: 1px solid #c8c6c0; background: #fff; }
.cb-clear { height: 38px; padding: 0 10px; border: 0; background: transparent; color: #b9bbc1; font-size: 13px; }
.cb-go { height: 38px; padding: 0 16px; border-radius: 19px; border: 0; font-size: 14px; font-weight: 700; background: #4a4d55; color: #b9bbc1; }
.cb-go.ready { background: var(--brand); color: #fff; }
</style>
