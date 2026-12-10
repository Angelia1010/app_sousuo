<template>
  <div>
    <div class="top">
      <button class="icon-btn" aria-label="返回" @click="router.back()"><Icon name="back" :size="22" /></button>
      <h1 style="margin: 0; font-size: 18px">对比 {{ data ? data.items.length : '' }} 款</h1>
    </div>
    <div v-if="!data && !error" style="padding: 12px"><div class="skeleton" style="height: 300px"></div></div>
    <div v-else-if="error" class="empty">{{ error }}</div>
    <div v-else style="padding: 12px">
      <section class="sumbox">
        <div class="tt"><Icon name="spark" :size="16" color="#3D3AD9" />{{ data.source === 'llm' ? 'AI 看差异' : '差异速览' }}</div>
        <p class="p1">{{ data.summary }}</p>
        <p v-if="data.advice" class="p1" style="font-weight: 700">{{ data.advice }}</p>
      </section>
      <div class="tbl">
        <table class="ct">
          <thead>
            <tr>
              <th scope="col" style="width: 22%; color: var(--muted); font-weight: 500">参数</th>
              <th v-for="it in data.items" :key="it.id" scope="col">
                <button class="hn" @click="router.push('/p/' + it.id)">{{ it.title }}</button>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in data.rows" :key="r.label">
              <th scope="row" :style="{ fontWeight: 500, color: r.differs ? 'var(--ink)' : '#8A8D94' }">{{ r.label }}</th>
              <td v-for="(v, i) in r.values" :key="i" :style="{ background: i === r.best ? '#FFE3D3' : 'transparent', fontWeight: i === r.best ? 700 : 400 }">{{ v }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="legend small"><span class="sw"></span>该项最优（仅在有差异时标出）<span style="flex: 1"></span>数据来自商品库</div>
      <div class="btns" :style="{ gridTemplateColumns: `repeat(${data.items.length}, minmax(0, 1fr))` }">
        <button v-for="it in data.items" :key="it.id" class="buy" @click="router.push({ path: '/p/' + it.id, query: it.kind === 'phone' ? { mode: 'contract' } : {} })">
          {{ it.kind === 'phone' ? '合约购机' : '查看' }}<br />{{ it.title }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from '../components/Icon.vue'
import { api } from '../api'

const route = useRoute()
const router = useRouter()
const data = ref(null)
const error = ref('')
const ids = String(route.query.ids || '').split(',').filter(Boolean)
api.compare(ids).then((d) => (data.value = d)).catch((e) => (error.value = '对比失败：' + e.message))
</script>

<style scoped>
.sumbox { background: var(--ai-bg); border-radius: 16px; padding: 12px 14px; }
.tt { display: flex; align-items: center; gap: 6px; font-weight: 700; color: var(--ai-ink); }
.p1 { margin: 6px 0 0; font-size: 14px; line-height: 1.6; }
.tbl { margin-top: 12px; background: #fff; border-radius: 16px; padding: 4px 8px; overflow-x: auto; }
.hn { border: 0; background: transparent; padding: 0; font-weight: 700; text-align: left; color: var(--ink); font-size: 13px; }
.legend { display: flex; align-items: center; gap: 8px; margin-top: 10px; color: var(--ink2); }
.sw { width: 14px; height: 14px; border-radius: 4px; background: #ffe3d3; }
.btns { display: grid; gap: 8px; margin-top: 14px; }
.buy { min-height: 44px; padding: 6px; border-radius: 12px; border: 0; background: var(--brand); color: #fff; font-size: 12px; font-weight: 700; }
</style>
