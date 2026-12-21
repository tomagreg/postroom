<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, avecBoite } from '../api.js'
import { etat } from '../store.js'
import { relatif, court, expireDans, joursDepuisAujourdhui } from '../format.js'
import { useListe, surTouche } from '../composables/liste.js'
import PageHeader from '../components/PageHeader.vue'
import EmptyState from '../components/EmptyState.vue'
import OrderProgress from '../components/OrderProgress.vue'

const route = useRoute()
const router = useRouter()
const tab = computed(() => route.params.tab)
const rubriques = ref([])
const compteurs = ref({})
api.get('/rubriques').then((r) => { rubriques.value = r.filter((x) => x.page === 'notifs') })
watch(() => [etat.box, etat.tick], async () => {
  try {
    const h = await api.get(avecBoite('/home', etat.box))
    const c = {}
    for (const r of ['orders', 'events', 'alerts', 'offers', 'applications']) c[r] = (h[r] || []).filter((x) => !x.lu).length
    compteurs.value = c
  } catch { /* les compteurs restent */ }
}, { immediate: true })

const L = useListe(() => `/notifs/${tab.value}`)
const LIBELLES = { orders: 'Commandes et livraisons', events: 'Événements et échéances', alerts: 'Alertes', offers: 'Offres et actualités', applications: 'Candidatures' }
const onglets = computed(() => rubriques.value.map((r) => ({
  to: `/notifs/${r.cle}`, label: LIBELLES[r.cle] || r.nom, icone: r.icone || 'label', n: compteurs.value[r.cle] || 0, on: tab.value === r.cle,
})))
const ouverts = ref(new Set())
const basculer = (x) => { const s = new Set(ouverts.value); s.has(x.id) ? s.delete(x.id) : s.add(x.id); ouverts.value = s }
const lire = (x) => router.push({ query: { ...route.query, lire: x.mail_id, el: x.id } })

const commandes = computed(() => {
  const v = L.visibles.value
  return [{ titre: '', items: v.filter((o) => (o.commande?.etape || 1) < 4) }, { titre: 'Livrées récemment', items: v.filter((o) => o.commande?.etape === 4) }].filter((g) => g.items.length)
})
function compteRebours(x) {
  const j = joursDepuisAujourdhui(x.echeance || x.expire_le)
  if (x.expire || j === null || j < 0) return { passe: true }
  if (j === 0) return { pre: '', num: "Auj.", unite: '' }
  return { pre: 'dans', num: String(j), unite: j > 1 ? 'jours' : 'jour' }
}
const ICONES_EVT = { candidature: 'work', evenement: 'event' }
const STATUTS = { suggestion: ['Suggestion', 't-slate7'], envoyee: ['Envoyée', 't-slate7'], recue: ['Reçue', 't-teal'], test: ['Test', 't-sand'], entretien: ['Entretien', 't-turq'], proposition: ['Proposition', 't-turq'], refus: ['Refus', 't-coral'], autre: ['Suivi', 't-slate7'] }
const statut = (x) => STATUTS[x.candidature?.statut || x.sous_type] || STATUTS.autre
const vides = {
  orders: ['Aucune commande en cours.', 'Les commandes apparaissent dès la confirmation reçue.', 'package_2'],
  events: ['Aucun événement à venir.', 'Billets et échéances apparaîtront ici.', 'event_available'],
  alerts: ['Aucune alerte en cours.', 'Les alertes de sécurité et rappels de compte apparaîtront ici.', 'verified_user'],
  offers: ['Aucune offre en cours.', 'Promos et actualités apparaîtront ici.', 'sell'],
  applications: ['Aucune candidature suivie.', 'Candidatures et offres de stage apparaîtront ici.', 'work'],
}
const vide = computed(() => {
  const f = route.query.filter || 'all'
  if (f !== 'all') return [f === 'read' ? 'Aucun élément lu.' : 'Tout est lu.', 'Aucun élément ne correspond à ce filtre.', 'filter_alt_off']
  return vides[tab.value] || ['Rien ici.', '', 'inbox']
})
</script>

<template>
  <PageHeader titre="Notifications" sous-titre="Tout ce que Postroom a lu pour vous, rangé par thème." :onglets="onglets" :non-lus="L.nonLus.value" />

  <!-- Commandes -->
  <div v-if="tab === 'orders'" class="list">
    <template v-for="g in commandes" :key="g.titre">
      <h2 v-if="g.titre" class="groupe"><span class="ms" aria-hidden="true">check_circle</span>{{ g.titre }}</h2>
      <div v-for="x in g.items" :key="x.id" role="button" tabindex="0" class="card col" :class="{ lu: x.lu }" :aria-label="x.titre + (x.lu ? ' · lu' : ' · non lu')"
           @click="L.basculerLu(x)" @keydown="surTouche(() => L.basculerLu(x))($event)">
        <div class="row">
          <span class="unread-dot" aria-hidden="true"></span>
          <span class="ico ms" :class="x.commande.etape === 4 ? 't-turq' : 't-slate'" aria-hidden="true">{{ x.commande.etape === 4 ? 'inventory' : 'package_2' }}</span>
          <div class="card-body">
            <div class="card-text">
              <div class="card-title">{{ x.titre }}</div>
              <div class="card-sub">{{ x.commande.boutique || x.sous_titre }}<template v-if="x.commande.numero"> · n° <span class="mono">{{ x.commande.numero }}</span></template></div>
            </div>
            <div class="card-meta">
              <span v-if="x.commande.alerte" class="tag t-coral"><span class="ms" aria-hidden="true">error</span>{{ x.commande.alerte }}</span>
              <span class="tag tag-acct">{{ x.compte }}</span>
              <span class="date">{{ relatif(x.date) }}</span>
            </div>
          </div>
          <button aria-label="Supprimer l'élément" class="btn-x ms" @click.stop="L.supprimer(x)">close</button>
        </div>
        <div class="indent"><OrderProgress :etape="x.commande.etape" :dates="x.commande.dates" /></div>
      </div>
    </template>
  </div>

  <!-- Événements -->
  <div v-else-if="tab === 'events'" class="list">
    <div v-for="x in L.visibles.value" :key="x.id" role="button" tabindex="0" class="card" :class="{ lu: x.lu, passe: compteRebours(x).passe }" :aria-label="x.titre + (x.lu ? ' · lu' : ' · non lu')"
         @click="L.basculerLu(x)" @keydown="surTouche(() => L.basculerLu(x))($event)">
      <span class="unread-dot" aria-hidden="true"></span>
      <span class="ico t-teal ms" aria-hidden="true">{{ ICONES_EVT[x.categorie] || 'event' }}</span>
      <div class="card-body">
        <div class="card-text">
          <div class="card-title">{{ x.titre }}</div>
          <div class="card-sub">{{ [x.sous_titre, x.echeance ? court(x.echeance) : null].filter(Boolean).join(' · ') || x.resume }}</div>
        </div>
        <div class="card-meta">
          <div class="rebours" :class="compteRebours(x).passe ? 't-slate' : 'actif'">
            <template v-if="compteRebours(x).passe"><span class="u">Passé</span></template>
            <template v-else><span class="p">{{ compteRebours(x).pre }}</span><span class="n">{{ compteRebours(x).num }}</span><span class="u">{{ compteRebours(x).unite }}</span></template>
          </div>
          <span class="tag tag-acct">{{ x.compte }}</span>
        </div>
      </div>
      <button aria-label="Supprimer l'élément" class="btn-x ms" @click.stop="L.supprimer(x)">close</button>
    </div>
  </div>

  <!-- Alertes -->
  <div v-else-if="tab === 'alerts'" class="list">
    <div v-for="x in L.visibles.value" :key="x.id" role="button" tabindex="0" class="card col" :class="{ lu: x.lu }" :aria-label="x.titre + (x.lu ? ' · lu' : ' · non lu')"
         @click="L.basculerLu(x)" @keydown="surTouche(() => L.basculerLu(x))($event)">
      <div class="row">
        <span class="unread-dot" aria-hidden="true"></span>
        <span class="ico ms" :class="x.securite ? 't-coral' : 't-slate'" aria-hidden="true">{{ x.securite ? 'shield_person' : 'notifications' }}</span>
        <div class="card-body">
          <div class="card-text">
            <div class="card-title">{{ x.titre }}</div>
            <div class="card-sub">{{ x.sous_titre || x.domaine || 'Alerte' }}{{ x.securite ? ' · alerte de sécurité' : '' }}</div>
          </div>
          <div class="card-meta">
            <span class="tag tag-acct">{{ x.compte }}</span>
            <span class="date">{{ relatif(x.date) }}</span>
            <button :aria-expanded="ouverts.has(x.id)" aria-label="Afficher le résumé" class="deplier" @click.stop="basculer(x)"><span class="ms" :class="{ tourne: ouverts.has(x.id) }" aria-hidden="true">expand_more</span></button>
          </div>
        </div>
        <button aria-label="Supprimer l'élément" class="btn-x ms" @click.stop="L.supprimer(x)">close</button>
      </div>
      <div class="resume indent" :class="{ ouvert: ouverts.has(x.id) }"><div><p>{{ x.resume }}</p></div></div>
      <div class="liens indent">
        <a v-if="x.lien" :href="x.lien" target="_blank" rel="noopener noreferrer" class="link-btn" @click.stop>Ouvrir le lien<span class="mono muted">{{ x.domaine }}</span><span class="ms" aria-hidden="true">open_in_new</span></a>
        <button class="lire" @click.stop="lire(x)">Voir le mail</button>
        <span class="exp"><span class="ms" aria-hidden="true">timer</span>{{ x.lien ? expireDans(x.expire_le) : 'pas de lien' }}</span>
      </div>
    </div>
  </div>

  <!-- Offres -->
  <div v-else-if="tab === 'offers'" class="list">
    <div v-for="x in L.visibles.value" :key="x.id" role="button" tabindex="0" class="card" :class="{ lu: x.lu }" :aria-label="x.titre + (x.lu ? ' · lu' : ' · non lu')"
         @click="L.basculerLu(x)" @keydown="surTouche(() => L.basculerLu(x))($event)">
      <span class="unread-dot" aria-hidden="true"></span>
      <span class="ico t-teal ms" aria-hidden="true">{{ x.sous_type === 'social' ? 'group' : 'sell' }}</span>
      <div class="card-body">
        <div class="card-text">
          <div class="card-title">{{ x.titre }}</div>
          <div class="card-sub"><strong>{{ x.sous_titre || 'Offre' }}</strong> · {{ x.sous_type === 'social' ? 'notification sociale · ' : '' }}{{ x.expire ? 'expirée' : expireDans(x.expire_le) }}</div>
        </div>
        <div class="card-meta">
          <a v-if="x.lien" :href="x.lien" target="_blank" rel="noopener noreferrer" class="link-btn dom" @click.stop><span class="mono">{{ x.domaine }}</span><span class="ms" aria-hidden="true">open_in_new</span></a>
          <span class="tag tag-acct">{{ x.compte }}</span>
          <span class="date">{{ relatif(x.date) }}</span>
        </div>
      </div>
      <button aria-label="Supprimer l'élément" class="btn-x ms" @click.stop="L.supprimer(x)">close</button>
    </div>
  </div>

  <!-- Candidatures et rubriques ajoutées -->
  <div v-else class="list">
    <div v-for="x in L.visibles.value" :key="x.id" role="button" tabindex="0" class="card col" :class="{ lu: x.lu }" :aria-label="x.titre + (x.lu ? ' · lu' : ' · non lu')"
         @click="L.basculerLu(x)" @keydown="surTouche(() => L.basculerLu(x))($event)">
      <div class="row">
        <span class="unread-dot" aria-hidden="true"></span>
        <span class="ico t-slate ms" aria-hidden="true">{{ x.type === 'candidature' ? 'work' : 'label' }}</span>
        <div class="card-body">
          <div class="card-text">
            <div class="card-title">{{ x.candidature?.poste || x.titre }}</div>
            <div class="card-sub"><strong>{{ x.candidature?.entreprise || x.sous_titre }}</strong><template v-if="x.candidature?.reference"> · réf. <span class="mono">{{ x.candidature.reference }}</span></template> · {{ x.resume }}</div>
          </div>
          <div class="card-meta">
            <span v-if="x.type === 'candidature'" class="tag" :class="statut(x)[1]">{{ statut(x)[0] }}</span>
            <span class="tag tag-acct">{{ x.compte }}</span>
            <span class="date">{{ relatif(x.date) }}</span>
          </div>
        </div>
        <button aria-label="Supprimer l'élément" class="btn-x ms" @click.stop="L.supprimer(x)">close</button>
      </div>
      <div v-if="x.candidature?.historique?.length > 1" class="histo indent">
        <span v-for="(h, i) in x.candidature.historique" :key="i" class="tag t-slate7">{{ (STATUTS[h.statut] || STATUTS.autre)[0] }} · {{ court(h.date) }}</span>
      </div>
      <div v-if="x.lien" class="liens indent"><a :href="x.lien" target="_blank" rel="noopener noreferrer" class="link-btn" @click.stop>Voir l'offre<span class="mono muted">{{ x.domaine }}</span><span class="ms" aria-hidden="true">open_in_new</span></a></div>
    </div>
  </div>

  <EmptyState v-if="L.charge.value && !L.visibles.value.length" :titre="vide[0]" :sous-titre="vide[1]" :icone="vide[2]" />
</template>

<style scoped>
.groupe{margin:18px 0 2px;font-size:var(--fs-md);font-weight:800;color:var(--slate-700);display:flex;align-items:center;gap:8px}
.groupe .ms{font-size:18px;color:var(--turq-700)}
.card.passe{opacity:.62;filter:grayscale(1)}
.rebours{min-width:96px;height:52px;padding:9px 14px 0;border-radius:var(--r-md);display:flex;align-items:baseline;justify-content:center;gap:5px}
.rebours.actif{background:var(--teal-100);color:var(--teal-ink)}
.rebours .p{font-size:var(--fs-xs);font-weight:700}
.rebours .n{font-size:var(--fs-3xl);font-weight:800;line-height:1}
.rebours .u{font-size:var(--fs-sm);font-weight:700}
.deplier{width:40px;height:40px;border:1px solid var(--line);border-radius:var(--r-pill);background:var(--surface);color:var(--slate);cursor:pointer;display:grid;place-items:center}
.deplier:hover{background:var(--slate-50)}
.deplier .ms{font-size:22px;transition:transform var(--dur-base) var(--ease)}
.deplier .tourne{transform:rotate(180deg)}
.resume{margin-right:56px;display:grid;grid-template-rows:0fr;opacity:0;transition:grid-template-rows var(--dur-base) var(--ease),opacity var(--dur-base) var(--ease)}
.resume.ouvert{grid-template-rows:1fr;opacity:1}
.resume > div{overflow:hidden}
.resume p{padding:12px 14px;border-radius:var(--r-md);background:var(--slate-50);color:var(--slate-700);line-height:var(--lh-read);text-wrap:pretty}
.liens{margin-right:8px;margin-bottom:2px;display:flex;flex-wrap:wrap;align-items:center;gap:8px 16px}
.exp{display:inline-flex;align-items:center;gap:6px;font-size:var(--fs-sm);color:var(--muted)}
.exp .ms{font-size:16px}
.lire{border:0;background:none;color:var(--slate);font-weight:700;font-size:var(--fs-sm);cursor:pointer;text-decoration:underline;padding:0}
.dom{gap:6px;padding:0 12px;font-weight:400}
.histo{display:flex;flex-wrap:wrap;gap:6px}
@media (max-width:759px){.resume{margin-right:0}}
</style>
