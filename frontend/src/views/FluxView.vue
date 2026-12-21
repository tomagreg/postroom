<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api, avecBoite } from '../api.js'
import { etat, rafraichir, toast, toastErreur } from '../store.js'
import { heure, libelleJour, cleJourParis } from '../format.js'
import { surTouche } from '../composables/liste.js'
import PageHeader from '../components/PageHeader.vue'
import EmptyState from '../components/EmptyState.vue'

const route = useRoute()
const lignes = ref([])
const charge = ref(false)
const fin = ref(false)
const type = ref('Tous')
const caches = ref(new Set())
const TAILLE = 150

async function charger(plus = false) {
  const avant = plus && lignes.value.length ? `&before=${encodeURIComponent(lignes.value.at(-1).heure)}` : ''
  try {
    const r = await api.get(avecBoite(`/flux?type=${encodeURIComponent(type.value)}&limit=${TAILLE}${avant}`, etat.box))
    lignes.value = plus ? [...lignes.value, ...r] : r
    fin.value = r.length < TAILLE
    charge.value = true
  } catch (e) { toastErreur(e) }
}
watch(() => [etat.box, etat.tick, type.value], () => charger(), { immediate: true })

const f = computed(() => route.query.filter || 'all')
const visibles = computed(() => lignes.value.filter((l) => !caches.value.has(l.id) && (f.value === 'all' || (f.value === 'read') === l.lu)))
const nonLus = computed(() => lignes.value.filter((l) => !caches.value.has(l.id) && !l.lu).length)
const jours = computed(() => {
  const g = []
  for (const l of visibles.value) {
    const k = cleJourParis(l.heure)
    if (!g.length || g.at(-1).k !== k) g.push({ k, label: libelleJour(l.heure), lignes: [] })
    g.at(-1).lignes.push(l)
  }
  return g
})
const TONS = { Paiements: 't-teal', Sécurité: 't-coral', Livraisons: 't-turq', Promos: 't-teal', Autres: 't-slate' }
const TYPES = [['Tous', 'apps'], ['Paiements', 'payments'], ['Sécurité', 'shield'], ['Livraisons', 'local_shipping'], ['Promos', 'sell'], ['Autres', 'more_horiz']]

async function basculer(l) {
  l.lu = !l.lu
  try { await api.post(`/flux/${l.id}/read`, { lu: l.lu }); rafraichir() } catch (e) { l.lu = !l.lu; toastErreur(e) }
}
async function supprimer(l) {
  caches.value = new Set([...caches.value, l.id])
  try {
    const r = await api.del(`/flux/${l.id}`)
    toast(r.actions.length ? 'Ligne supprimée, mail envoyé dans Suppression' : 'Ligne supprimée', {
      icone: 'delete',
      annuler: async () => {
        await api.post(`/gestes/${r.geste_id}/cancel`)
        const s = new Set(caches.value); s.delete(l.id); caches.value = s
      },
    })
  } catch (e) { const s = new Set(caches.value); s.delete(l.id); caches.value = s; toastErreur(e) }
}
</script>

<template>
  <PageHeader titre="Flux" sous-titre="Une ligne par mail traité, du plus récent au plus ancien." :non-lus="nonLus" />
  <div role="group" aria-label="Filtrer par type" class="types">
    <button v-for="[k, icone] in TYPES" :key="k" :aria-pressed="type === k" :class="{ on: type === k }" @click="type = k"><span class="ms" aria-hidden="true">{{ icone }}</span>{{ k === 'Tous' ? 'Tous les types' : k }}</button>
  </div>
  <div class="jours">
    <section v-for="j in jours" :key="j.k" class="jour">
      <h2>{{ j.label }}</h2>
      <div v-for="l in j.lignes" :key="l.id" role="button" tabindex="0" class="ligne" :class="{ lu: l.lu }" :aria-label="l.texte + (l.lu ? ' · lu' : ' · non lu')"
           @click="basculer(l)" @keydown="surTouche(() => basculer(l))($event)">
        <span class="pt" aria-hidden="true"></span>
        <span class="ic ms" :class="TONS[l.type]" aria-hidden="true">{{ l.icone || 'mail' }}</span>
        <div class="corps">
          <span class="texte">{{ l.texte }}</span>
          <span class="meta">
            <span class="tag tag-acct">{{ l.compte }}</span>
            <span class="h">{{ heure(l.heure) }}</span>
            <span class="voir"><a v-if="l.gmail" :href="l.gmail" target="_blank" rel="noopener noreferrer" @click.stop>voir le mail</a></span>
          </span>
        </div>
        <button aria-label="Supprimer la ligne" class="btn-x ms" @click.stop="supprimer(l)">close</button>
      </div>
    </section>
  </div>
  <div v-if="charge && !fin && visibles.length" class="plus"><button class="btn btn-line" @click="charger(true)">Afficher plus</button></div>
  <EmptyState v-if="charge && !visibles.length" titre="Aucune ligne pour ces filtres." sous-titre="Modifiez la boîte ou le type sélectionné." icone="view_stream" />
</template>

<style scoped>
.types{display:flex;flex-wrap:wrap;gap:6px;margin:-4px 0 18px}
.types button{display:flex;align-items:center;gap:6px;height:40px;padding:0 14px;border:1px solid var(--line-strong);border-radius:var(--r-pill);background:var(--surface);color:var(--slate-700);font-size:var(--fs-sm);font-weight:700;cursor:pointer}
.types button .ms{font-size:16px}
.types button.on{background:var(--slate);border-color:var(--slate);color:#fff}
.jours{display:flex;flex-direction:column;gap:18px}
.jour{display:flex;flex-direction:column;gap:6px}
.jour h2{margin:0 0 4px;font-size:var(--fs-sm);font-weight:800;color:var(--slate-700)}
.ligne{display:flex;align-items:center;gap:10px;min-height:44px;padding:2px 4px 2px 10px;background:var(--surface);border:1px solid var(--line);border-radius:var(--r-md);box-shadow:var(--sh-sm);cursor:pointer;transition:background-color var(--dur-fast) var(--ease),box-shadow var(--dur-fast) var(--ease)}
.ligne:hover{box-shadow:var(--sh-md)}
.ligne.lu{background:var(--slate-50)}
.pt{width:6px;height:6px;border-radius:50%;background:var(--ink);flex:none}
.ligne.lu .pt{visibility:hidden}
.ic{width:28px;height:28px;flex:none;border-radius:var(--r-sm);display:grid;place-items:center;font-size:17px}
.corps{flex:1;min-width:0;display:flex;flex-wrap:wrap;align-items:center;gap:2px 12px}
.texte{flex:1 1 240px;min-width:0;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ligne.lu .texte{font-weight:400}
.meta{display:flex;align-items:center;gap:10px;flex:none}
.meta .tag{height:22px;padding:0 9px}
.h{width:40px;font-size:var(--fs-sm);color:var(--muted);font-variant-numeric:tabular-nums}
.voir{width:84px;display:flex}
.voir a{font-size:var(--fs-sm);font-weight:700;color:var(--slate);white-space:nowrap}
.btn-x{font-size:18px}
.plus{display:flex;justify-content:center;margin-top:18px}
</style>
