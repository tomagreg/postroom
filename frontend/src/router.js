import { createRouter, createWebHistory } from 'vue-router'
import HomeView from './views/HomeView.vue'
import InboxView from './views/InboxView.vue'
import NotifsView from './views/NotifsView.vue'
import FluxView from './views/FluxView.vue'
import DebugView from './views/DebugView.vue'
import SettingsView from './views/SettingsView.vue'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'home', component: HomeView },
    { path: '/inbox', redirect: (to) => ({ path: '/inbox/reply', query: to.query }) },
    { path: '/inbox/:tab(reply|waiting)', name: 'inbox', component: InboxView },
    { path: '/notifs', redirect: (to) => ({ path: '/notifs/orders', query: to.query }) },
    { path: '/notifs/:tab', name: 'notifs', component: NotifsView },
    { path: '/flux', name: 'flux', component: FluxView },
    { path: '/debug', name: 'debug', component: DebugView },
    { path: '/settings', name: 'settings', component: SettingsView },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
  scrollBehavior: () => ({ top: 0 }),
})
