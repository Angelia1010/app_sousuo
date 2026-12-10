import { createApp } from 'vue'
import { createRouter, createWebHashHistory } from 'vue-router'
import App from './App.vue'
import Home from './views/Home.vue'
import Results from './views/Results.vue'
import Compare from './views/Compare.vue'
import Detail from './views/Detail.vue'
import './styles.css'

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', component: Home },
    { path: '/search', component: Results },
    { path: '/compare', component: Compare },
    { path: '/p/:id', component: Detail },
  ],
  scrollBehavior: (to, from, saved) => saved || { top: 0 },
})

createApp(App).use(router).mount('#app')
