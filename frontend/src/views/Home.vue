<template>
  <div>
    <div class="head">
      <div class="brandrow">
        <div class="logo"><span style="color: var(--brand)">AI</span> 商城搜索</div>
        <div class="small muted">{{ llmText }}</div>
      </div>
      <form class="bar" @submit.prevent="go(q)">
        <div class="box">
          <Icon name="search" color="#6B6E75" />
          <input v-model="q" aria-label="搜索商品或说出需求" placeholder="试试：三千以内拍照好的手机" />
        </div>
        <button class="sbtn" type="submit">搜索</button>
      </form>
    </div>
    <div class="content">
      <section class="tip">
        <div class="tt"><Icon name="spark" :size="16" color="#3D3AD9" />直接说需求，AI 帮你挑</div>
        <div class="exs">
          <button v-for="ex in home.examples" :key="ex" class="ex" @click="go(ex)">“{{ ex }}”</button>
        </div>
      </section>
      <section v-if="store.history.length">
        <div class="h2row"><h2>搜索历史</h2><button class="link small muted" @click="store.clearHistory()">清空</button></div>
        <div class="chips"><button v-for="h in store.history" :key="h" class="chipbtn" @click="go(h)">{{ h }}</button></div>
      </section>
      <section>
        <h2>大家在搜</h2>
        <div class="chips"><button v-for="h in home.hot" :key="h" class="chipbtn" @click="go(h)">{{ h }}</button></div>
      </section>
      <section>
        <h2>类目</h2>
        <div class="cats">
          <button v-for="c in home.categories" :key="c.key" class="cat" @click="goCat(c)">
            <span class="ck" :style="{ background: catColor[c.key] }">{{ c.label.slice(0, 1) }}</span>
            <span class="small">{{ c.label }}</span>
          </button>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '../components/Icon.vue'
import { api } from '../api'
import { store } from '../store'

const router = useRouter()
const q = ref('')
const home = reactive({ examples: [], hot: [], categories: [] })
const health = ref(null)
const catColor = { phone: '#D2410A', plan: '#3D3AD9', broadband: '#1F6B4A', data_pack: '#2E6F8E', benefit: '#B13505', voucher: '#8A5A00', device: '#2B2F3A', goods: '#6B6E75' }
const llmText = computed(() => (health.value ? (health.value.llm.enabled ? `大模型：${health.value.llm.model}` : '未配置大模型 · 规则模式') : ''))

onMounted(async () => {
  Object.assign(home, await api.home())
  health.value = await api.health().catch(() => null)
})
function go(text) {
  text = (text || '').trim() || '三千以内拍照好的手机'
  store.addHistory(text)
  router.push({ path: '/search', query: { q: text } })
}
function goCat(c) {
  router.push({ path: '/search', query: { q: c.label, kind: c.key } })
}
</script>

<style scoped>
.head { background: #fff; padding: 18px 16px 14px; display: flex; flex-direction: column; gap: 12px; }
.brandrow { display: flex; align-items: center; justify-content: space-between; }
.logo { font-size: 20px; font-weight: 900; letter-spacing: -0.02em; }
.bar { display: flex; align-items: center; gap: 8px; }
.box { flex: 1; display: flex; align-items: center; gap: 8px; height: 46px; padding: 0 14px; border: 2px solid var(--ink); border-radius: 23px; }
.box input { flex: 1; min-width: 0; border: 0; outline: none; font-size: 15px; background: transparent; }
.sbtn { height: 46px; padding: 0 16px; border-radius: 23px; border: 0; background: var(--brand); color: #fff; font-size: 15px; font-weight: 700; }
.content { padding: 14px 16px 24px; display: flex; flex-direction: column; gap: 20px; }
h2 { margin: 0; font-size: 16px; }
.h2row { display: flex; justify-content: space-between; align-items: baseline; }
.link { border: 0; background: transparent; }
.tip { background: var(--ai-bg); border-radius: 16px; padding: 14px; }
.tt { display: flex; align-items: center; gap: 6px; font-weight: 700; color: var(--ai-ink); }
.exs { display: flex; flex-direction: column; gap: 8px; margin-top: 10px; }
.ex { text-align: left; min-height: 44px; padding: 10px 12px; border-radius: 12px; border: 0; background: #fff; font-size: 14px; color: var(--ink); }
.chips { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
.chipbtn { height: 34px; padding: 0 14px; border-radius: 17px; border: 0; background: #fff; font-size: 13px; color: var(--ink); }
.cats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin-top: 10px; }
.cat { display: flex; flex-direction: column; align-items: center; gap: 6px; padding: 10px 0; background: #fff; border-radius: 14px; border: 0; color: var(--ink); }
.ck { width: 38px; height: 38px; border-radius: 12px; display: flex; align-items: center; justify-content: center; font-weight: 900; color: #fff; }
</style>
