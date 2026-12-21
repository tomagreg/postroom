<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api.js'
import { etat, rafraichir, toast, toastErreur } from '../store.js'
import { relatif } from '../format.js'
import { useListe, surTouche } from '../composables/liste.js'
import PageHeader from '../components/PageHeader.vue'
import PriorityTag from '../components/PriorityTag.vue'
import EmptyState from '../components/EmptyState.vue'

const route = useRoute()
const router = useRouter()
const tab = computed(() => route.params.tab)
const rep = useListe('/inbox/reply')
const att = useListe('/inbox/waiting')
const cur = computed(() => (tab.value === 'reply' ? rep : att))
const filtre = computed(() => route.query.filter || 'all')
const onglets = computed(() => [
  { to: '/inbox/reply', label: 'À répondre', icone: 'reply', n: rep.nonLus.value, on: tab.value === 'reply' },
  { to: '/inbox/waiting', label: 'En attente', icone: 'hourglass_top', n: att.nonLus.value, on: tab.value === 'waiting' },
])

function ouvrir(x) {
  if (!x.lu) rep.basculerLu(x, true)
  router.push({ query: { ...route.query, lire: x.mail_id, el: x.id, prio: x.priorite || 'normale', relance: x.relance ? 1 : undefined } })
}
async function relancer(x) {
  try {
    await api.post(`/waiting/${x.id}/relance`)
    toast('Relance ajoutée dans À répondre', { icone: 'replay' })
    rafraichir()
  } catch (e) { toastErreur(e) }
}
async function archiver(x) {
  try {
    await api.post(`/waiting/${x.id}/archive`)
    toast('Élément archivé, mail conservé', {
      icone: 'archive',
      annuler: async () => { await api.post(`/waiting/${x.id}/unarchive`); rafraichir() },
    })
    rafraichir()
  } catch (e) { toastErreur(e) }
}
const vide = computed(() => {
  if (filtre.value !== 'all') return { titre: filtre.value === 'read' ? 'Aucun élément lu.' : 'Tout est lu.', sous: 'Aucun élément ne correspond à ce filtre.', icone: 'filter_alt_off' }
  return tab.value === 'reply'
    ? { titre: 'Rien à répondre. Boîte à zéro.', sous: 'Les mails qui demandent une réponse apparaîtront ici.', icone: 'done_all', zero: true }
    : { titre: 'Aucun mail en attente.', sous: 'Les mails envoyés sans réponse apparaîtront ici.', icone: 'hourglass_empty' }
})
</script>

<template>
  <PageHeader titre="Boîte de réception" sous-titre="Les mails qui attendent vraiment une réponse. Vous répondez depuis Gmail." :onglets="onglets" :non-lus="cur.nonLus.value" />

  <div v-if="tab === 'reply'" class="list">
    <div v-for="x in rep.visibles.value" :key="x.id" role="button" tabindex="0" class="card" :class="{ lu: x.lu }"
         :aria-label="x.titre + (x.lu ? ' · lu' : ' · non lu')" @click="ouvrir(x)" @keydown="surTouche(() => ouvrir(x))($event)">
      <span class="unread-dot" aria-hidden="true"></span>
      <span class="ico t-slate ms" aria-hidden="true">mail</span>
      <div class="card-body">
        <div class="card-text">
          <div class="card-title">{{ x.titre || '(sans objet)' }}</div>
          <div class="card-sub"><strong>{{ x.sous_titre }}</strong> · {{ x.resume }}</div>
        </div>
        <div class="card-meta">
          <PriorityTag :p="x.priorite || 'normale'" />
          <span v-if="x.relance" class="tag t-sand"><span class="ms" aria-hidden="true">replay</span>Relance</span>
          <span class="tag tag-acct">{{ x.compte }}</span>
          <span class="date">{{ relatif(x.date) }}</span>
        </div>
      </div>
      <button aria-label="Supprimer l'élément" class="btn-x ms" @click.stop="rep.supprimer(x)">close</button>
    </div>
  </div>

  <div v-else class="list">
    <div v-for="x in att.visibles.value" :key="x.id" role="button" tabindex="0" class="card col" :class="{ lu: x.lu }"
         :aria-label="x.titre + (x.lu ? ' · lu' : ' · non lu')" @click="att.basculerLu(x)" @keydown="surTouche(() => att.basculerLu(x))($event)">
      <div class="row">
        <span class="unread-dot" aria-hidden="true"></span>
        <span class="ico t-sand ms" aria-hidden="true">schedule_send</span>
        <div class="card-body">
          <div class="card-text">
            <div class="card-title">{{ x.titre || '(sans objet)' }}</div>
            <div class="card-sub">À : <strong>{{ x.destinataire }}</strong> · Envoyé il y a {{ x.jours }} jour{{ x.jours > 1 ? 's' : '' }}</div>
          </div>
          <div class="card-meta">
            <span v-if="x.sans_reponse" class="tag t-sand"><span class="ms" aria-hidden="true">priority_high</span>À relancer</span>
            <span v-else class="tag t-slate7"><span class="ms" aria-hidden="true">hourglass_top</span>En attente</span>
            <span class="tag tag-acct">{{ x.compte }}</span>
            <span class="date">{{ relatif(x.date) }}</span>
          </div>
        </div>
        <button aria-label="Supprimer l'élément" class="btn-x ms" @click.stop="att.supprimer(x)">close</button>
      </div>
      <div v-if="x.sans_reponse" class="banniere indent" @click.stop>
        <span class="ms" aria-hidden="true">hourglass_bottom</span>
        <span class="b-texte">Sans réponse depuis {{ x.jours }} jours</span>
        <div class="b-actions">
          <button class="btn btn-primary" @click="relancer(x)"><span class="ms" aria-hidden="true">replay</span>Relancer</button>
          <button class="btn b-archiver" @click="archiver(x)"><span class="ms" aria-hidden="true">archive</span>Archiver</button>
        </div>
      </div>
    </div>
    <p v-if="att.visibles.value.length" class="note">La bannière « Sans réponse » apparaît après le délai réglé dans Réglages. Relancer n'envoie rien : relancez depuis Gmail.</p>
  </div>

  <EmptyState v-if="cur.charge.value && !cur.visibles.value.length" :titre="vide.titre" :sous-titre="vide.sous" :icone="vide.icone" :zero="vide.zero" />
</template>

<style scoped>
.banniere{margin-right:8px;display:flex;flex-wrap:wrap;align-items:center;gap:10px 16px;padding:12px 12px 12px 16px;background:var(--sand-100);border-radius:var(--r-md);cursor:default}
.banniere > .ms{font-size:22px;color:var(--sand-700)}
.b-texte{flex:1 1 200px;color:var(--sand-ink);font-weight:700}
.b-actions{display:flex;gap:8px}
.b-archiver{border:1px solid var(--sand-700);background:transparent;color:var(--sand-ink)}
.note{margin:6px 0 0;font-size:var(--fs-sm);color:var(--muted)}
</style>
