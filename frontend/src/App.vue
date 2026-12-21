<script setup>
import { computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { etat, demarrerInterrogation, chargerStatus, rafraichir } from './store.js'
import { relatif } from './format.js'
import ReaderPanel from './components/ReaderPanel.vue'
import ToastBar from './components/ToastBar.vue'

const route = useRoute()
const router = useRouter()
demarrerInterrogation()

watch(() => route.query.box, (b) => {
  const box = b || 'Toutes'
  if (box !== etat.box) { etat.box = box; rafraichir() }
}, { immediate: true })

function choisirBoite(b) {
  router.push({ query: { ...route.query, box: b === 'Toutes' ? undefined : b } })
}

const page = computed(() => route.name)
const nl = computed(() => etat.status?.non_lus || {})
const nav = computed(() => [
  { k: 'home', to: '/', label: 'Accueil', court: 'Accueil', icone: 'space_dashboard', n: 0 },
  { k: 'inbox', to: '/inbox/reply', label: 'Boîte de réception', court: 'Réception', icone: 'inbox', n: nl.value.inbox || 0, ton: 't-coral' },
  { k: 'notifs', to: '/notifs/orders', label: 'Notifications', court: 'Notifs', icone: 'notifications', n: nl.value.notifs || 0, ton: 't-slate7' },
  { k: 'flux', to: '/flux', label: 'Flux', court: 'Flux', icone: 'view_stream', n: nl.value.flux || 0, ton: 't-slate7' },
  { k: 'debug', to: '/debug', label: 'Debug', court: 'Debug', icone: 'tune', n: nl.value.debug || 0, ton: 't-sand' },
  { k: 'settings', to: '/settings', label: 'Réglages', court: 'Réglages', icone: 'settings', n: 0 },
])
const lienNav = (n) => ({ path: n.to, query: route.query.box ? { box: route.query.box } : {} })

const service = computed(() => {
  const s = etat.status
  if (!s) return { texte: 'Service injoignable', ok: false, court: 'hors ligne' }
  if (s.en_cours) return { texte: 'Tri en cours…', ok: true, court: 'tri en cours' }
  if (!s.dernier_passage) return { texte: 'Aucun tri lancé', ok: false, court: 'aucun tri' }
  const quand = relatif(s.dernier_passage)
  return { texte: `${s.service === 'actif' ? 'Service actif' : 'Service en retard'} · dernier tri : ${quand}`, ok: s.service === 'actif', court: `tri ${quand}` }
})
const lecteurOuvert = computed(() => !!route.query.lire)
chargerStatus()
</script>

<template>
  <div class="shell" :class="{ mobile: etat.mobile }">
    <div class="shell-in" :class="{ floute: lecteurOuvert }" :aria-hidden="lecteurOuvert ? 'true' : undefined">
      <header v-if="!etat.mobile" class="top">
        <div class="marque"><span class="ms logo" aria-hidden="true">markunread_mailbox</span><span>Postroom</span></div>
        <div role="group" aria-label="Boîte affichée" class="boites">
          <button v-for="b in etat.boites" :key="b" :aria-pressed="etat.box === b" :class="{ on: etat.box === b }" @click="choisirBoite(b)">{{ b }}</button>
        </div>
        <div class="service"><span class="pouls" :class="{ ko: !service.ok }" aria-hidden="true"></span><span>{{ service.texte }}</span></div>
      </header>
      <header v-else class="top-m">
        <div class="ligne">
          <span class="ms logo-m" aria-hidden="true">markunread_mailbox</span><strong>Postroom</strong>
          <span class="service-m"><span class="pouls" :class="{ ko: !service.ok }" aria-hidden="true"></span>{{ service.court }}</span>
        </div>
        <div role="group" aria-label="Boîte affichée" class="boites-m">
          <button v-for="b in etat.boites" :key="b" :aria-pressed="etat.box === b" :class="{ on: etat.box === b }" @click="choisirBoite(b)">{{ b }}</button>
        </div>
      </header>

      <div class="milieu">
        <nav v-if="!etat.mobile" aria-label="Navigation principale" class="nav">
          <RouterLink v-for="n in nav" :key="n.k" :to="lienNav(n)" class="nav-item" :class="{ on: page === n.k }" :aria-current="page === n.k ? 'page' : undefined">
            <span class="ms" aria-hidden="true">{{ n.icone }}</span><span class="nav-label">{{ n.label }}</span>
            <span v-if="n.n" class="count" :class="n.ton" :aria-label="n.n + ' non lus'">{{ n.n }}</span>
          </RouterLink>
        </nav>
        <main class="main">
          <div class="contenu"><RouterView /></div>
        </main>
      </div>

      <nav v-if="etat.mobile" aria-label="Navigation principale" class="nav-m">
        <RouterLink v-for="n in nav" :key="n.k" :to="lienNav(n)" :class="{ on: page === n.k }" :aria-current="page === n.k ? 'page' : undefined">
          <span class="pastille"><span class="ms" aria-hidden="true">{{ n.icone }}</span>
            <span v-if="n.n" class="badge" :class="n.ton" :aria-label="n.n + ' non lus'">{{ n.n }}</span></span>
          <span class="ellipsis">{{ n.court }}</span>
        </RouterLink>
      </nav>
    </div>
    <ReaderPanel />
    <ToastBar />
  </div>
</template>

<style scoped>
.shell{position:relative;height:100%;overflow:hidden}
.shell-in{height:100%;display:flex;flex-direction:column;transition:filter var(--dur-base) var(--ease)}
.shell-in.floute{filter:var(--blur-back) brightness(var(--dim-back))}
.top{flex:none;height:68px;display:flex;align-items:center;gap:28px;padding:0 24px;background:var(--surface);border-bottom:1px solid var(--line)}
.marque{display:flex;align-items:center;gap:10px;width:212px;flex:none;font-size:var(--fs-xl);font-weight:800;letter-spacing:-.01em}
.logo{width:36px;height:36px;border-radius:var(--r-md);background:var(--slate);color:#fff;display:grid;place-items:center;font-size:22px}
.boites{display:flex;gap:4px;padding:4px;background:var(--slate-50);border:1px solid var(--line);border-radius:var(--r-pill)}
.boites button{height:36px;padding:0 16px;border:0;border-radius:var(--r-pill);background:transparent;font-size:var(--fs-sm);font-weight:600;color:var(--muted);cursor:pointer;transition:background var(--dur-fast) var(--ease)}
.boites button.on{background:var(--surface);box-shadow:var(--sh-sm);font-weight:800;color:var(--ink)}
.service{margin-left:auto;display:flex;align-items:center;gap:8px;font-size:var(--fs-sm);color:var(--muted)}
.pouls{width:8px;height:8px;border-radius:50%;background:var(--turq);animation:pr-pulse var(--dur-ambient) var(--ease) infinite;flex:none}
.pouls.ko{background:var(--coral);animation:none}
.top-m{flex:none;display:flex;flex-direction:column;gap:10px;padding:14px 16px 12px;background:var(--surface);border-bottom:1px solid var(--line)}
.top-m .ligne{display:flex;align-items:center;gap:10px;font-size:var(--fs-xl)}
.logo-m{width:32px;height:32px;border-radius:10px;background:var(--slate);color:#fff;display:grid;place-items:center;font-size:20px}
.service-m{margin-left:auto;display:flex;align-items:center;gap:6px;font-size:var(--fs-xs);color:var(--muted)}
.boites-m{display:flex;gap:4px;overflow-x:auto;scrollbar-width:none;padding:2px 0}
.boites-m button{flex:none;height:40px;padding:0 11px;border:1px solid var(--line);border-radius:var(--r-pill);background:var(--surface);font-size:var(--fs-sm);font-weight:600;color:var(--slate-700);cursor:pointer}
.boites-m button.on{background:var(--slate);color:#fff;font-weight:800}
.milieu{flex:1;display:flex;min-height:0}
.nav{flex:none;width:240px;padding:24px 16px;display:flex;flex-direction:column;gap:4px;border-right:1px solid var(--line)}
.nav-item{display:flex;align-items:center;gap:12px;height:44px;padding:0 10px 0 12px;border:1px solid transparent;border-radius:var(--r-md);color:var(--muted);font-weight:600;text-decoration:none;transition:background var(--dur-fast) var(--ease)}
.nav-item .ms{font-size:22px}
.nav-item.on{background:var(--surface);border-color:var(--line);box-shadow:var(--sh-sm);color:var(--ink);font-weight:800}
.nav-item.on .ms{color:var(--slate)}
.nav-item:hover{color:var(--ink)}
.nav-label{flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.nav-item .count{min-width:24px;height:22px;padding:0 7px}
.main{flex:1;min-width:0;overflow-y:auto;padding:32px 40px 56px}
.mobile .main{padding:20px 16px 32px}
.contenu{max-width:960px;margin:0 auto}
.nav-m{flex:none;display:flex;padding:6px 4px 10px;background:var(--surface);border-top:1px solid var(--line)}
.nav-m a{flex:1;min-width:0;min-height:56px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;color:var(--muted);font-size:11px;font-weight:600;text-decoration:none}
.nav-m a.on{color:var(--ink);font-weight:800}
.pastille{position:relative;width:52px;height:30px;border-radius:var(--r-pill);display:grid;place-items:center}
.pastille .ms{font-size:22px}
.nav-m a.on .pastille{background:var(--slate-100)}
.badge{position:absolute;top:-4px;right:0;min-width:18px;height:18px;padding:0 5px;border-radius:var(--r-pill);border:2px solid var(--surface);font-size:10px;font-weight:800;display:grid;place-items:center}
</style>
