import { reactive } from 'vue'

const saved = JSON.parse(localStorage.getItem('cmp') || '[]')
const hist = JSON.parse(localStorage.getItem('history') || '[]')

export const store = reactive({
  cmp: saved, // [{id, title, kind}]
  history: hist,
  toast: '',
  toggleCmp(item) {
    const i = this.cmp.findIndex((x) => x.id === item.id)
    if (i >= 0) this.cmp.splice(i, 1)
    else if (this.cmp.length >= 3) return this.flash('最多对比 3 款')
    else if (this.cmp.length && this.cmp[0].kind !== item.kind && (this.cmp[0].kind === 'phone' || item.kind === 'phone'))
      return this.flash('手机只能和手机对比')
    else this.cmp.push({ id: item.id, title: item.title, kind: item.kind })
    localStorage.setItem('cmp', JSON.stringify(this.cmp))
  },
  inCmp(id) { return this.cmp.some((x) => x.id === id) },
  clearCmp() { this.cmp.splice(0); localStorage.setItem('cmp', '[]') },
  addHistory(q) {
    q = q.trim()
    if (!q) return
    const i = this.history.indexOf(q)
    if (i >= 0) this.history.splice(i, 1)
    this.history.unshift(q)
    this.history.splice(8)
    localStorage.setItem('history', JSON.stringify(this.history))
  },
  clearHistory() { this.history.splice(0); localStorage.setItem('history', '[]') },
  flash(t) {
    this.toast = t
    clearTimeout(this._t)
    this._t = setTimeout(() => (this.toast = ''), 1800)
  },
})
