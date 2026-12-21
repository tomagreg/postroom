<script setup>
// Titre, onglets et filtre Tous / Non lus / Lus (?filter=all|unread|read).
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
const props = defineProps({ titre: String, sousTitre: String, onglets: { type: Array, default: () => [] }, nonLus: { type: Number, default: 0 }, filtre: { type: Boolean, default: true } })
const route = useRoute()
const router = useRouter()
const f = computed(() => route.query.filter || 'all')
const segs = [['all', 'Tous'], ['unread', 'Non lus'], ['read', 'Lus']]
const choisir = (k) => router.replace({ query: { ...route.query, filter: k === 'all' ? undefined : k } })
const lien = (o) => ({ path: o.to, query: { box: route.query.box } })
</script>
<template>
  <div class="page-head"><h1>{{ titre }}</h1><p class="muted">{{ sousTitre }}</p></div>
  <div class="barre">
    <div role="tablist" class="onglets">
      <RouterLink v-for="o in onglets" :key="o.to" role="tab" :aria-selected="o.on" :to="lien(o)" class="onglet" :class="{ on: o.on }">
        <span class="ms" aria-hidden="true">{{ o.icone }}</span>{{ o.label }}
        <span v-if="o.n" class="count t-slate7">{{ o.n }}</span>
      </RouterLink>
    </div>
    <div v-if="filtre" role="group" aria-label="Filtrer par état de lecture" class="segs">
      <button v-for="[k, label] in segs" :key="k" :aria-pressed="f === k" :class="{ on: f === k }" @click="choisir(k)">{{ label }}
        <span v-if="k === 'unread' && props.nonLus" class="count c">{{ props.nonLus }}</span></button>
    </div>
  </div>
</template>
<style scoped>
.barre{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:12px 24px;margin-bottom:20px;border-bottom:1px solid var(--line);min-height:1px}
.onglets{display:flex;gap:22px;overflow-x:auto;scrollbar-width:none;max-width:100%}
.onglet{flex:none;display:flex;align-items:center;gap:8px;height:48px;padding:0 2px;border-bottom:3px solid transparent;color:var(--muted);font-weight:600;text-decoration:none;white-space:nowrap;transition:color var(--dur-fast) var(--ease)}
.onglet .ms{font-size:20px}
.onglet.on{border-bottom-color:var(--slate);color:var(--ink);font-weight:800}
.segs{display:flex;gap:6px;padding-bottom:8px}
.segs button{display:flex;align-items:center;gap:6px;height:40px;padding:0 14px;border:0;border-radius:var(--r-pill);background:var(--slate-100);color:var(--slate-700);font-size:var(--fs-sm);font-weight:700;cursor:pointer;transition:background var(--dur-fast) var(--ease)}
.segs button.on{background:var(--slate);color:#fff}
.c{background:var(--surface);color:var(--slate-700)}
.segs button.on .c{background:rgba(255,255,255,.2);color:#fff}
</style>
