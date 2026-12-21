<script setup>
import { computed, ref, watch } from 'vue'
import { api, avecBoite } from '../api.js'
import { etat, rafraichir, toast, toastErreur } from '../store.js'
import { relatif } from '../format.js'
import { useCategories } from '../composables/categories.js'
import CategorySelect from '../components/CategorySelect.vue'

const { noms } = useCategories()
const tri = ref([])
const choix = ref({})
const decisions = ref([])
const desaccords = ref([])
const corbeille = ref([])
const simu = ref({ resume: [], actions: [] })
const erreurs = ref([])
const proposees = ref([])
const libelle = ref('Suppression')
const voirSimu = ref(false)

async function charger() {
  const b = (c) => avecBoite(c, etat.box)
  try {
    const [t, d, x, c, s, e, r, reg] = await Promise.all([
      api.get(b('/debug/tri')), api.get(b('/debug/decisions?limit=60')), api.get(b('/debug/decisions?fixed=1&limit=100')),
      api.get(b('/debug/trash')), api.get(b('/debug/simulated')), api.get('/debug/errors'), api.get('/rules?etat=proposee'), api.get('/settings'),
    ])
    tri.value = t; decisions.value = d; desaccords.value = x; corbeille.value = c; simu.value = s; erreurs.value = e
    proposees.value = r.filter((y) => y.origine === 'proposee')
    libelle.value = reg.libelle_suppression || 'Suppression'
    for (const y of t) if (!(y.id in choix.value)) choix.value[y.id] = y.proposition && y.proposition !== 'a_trier' ? y.proposition : 'a_repondre'
  } catch (e) { toastErreur(e) }
}
watch(() => [etat.box, etat.tick], charger, { immediate: true })

async function proposerRegle(r) {
  if (!r.regle || r.regle.etat !== 'proposee') return
  const id = r.regle.id
  toast(`Règle proposée : ${r.regle.valeur} → ${noms.value[r.regle.categorie] || r.regle.categorie}`, {
    icone: 'rule',
    annuler: null,
  })
  proposees.value = [{ id, type: 'expediteur', valeur: r.regle.valeur, categorie: r.regle.categorie, origine: 'proposee' }, ...proposees.value.filter((p) => p.id !== id)]
}
async function valider(t) {
  try {
    const r = await api.post(`/tri/${t.id}/validate`, { categorie: choix.value[t.id] })
    toast('Décision enregistrée')
    await proposerRegle(r)
    rafraichir()
  } catch (e) { toastErreur(e) }
}
async function corriger(d, categorie) {
  try {
    const r = await api.post(`/decisions/${d.id}/category`, { categorie })
    d.categorie = categorie; d.corrige = true
    toast('Catégorie corrigée')
    await proposerRegle(r)
    rafraichir()
  } catch (e) { toastErreur(e) }
}
async function regle(p, accepter) {
  try {
    if (accepter) await api.post(`/rules/${p.id}/accept`); else await api.del(`/rules/${p.id}`)
    proposees.value = proposees.value.filter((x) => x.id !== p.id)
    toast(accepter ? 'Règle activée' : 'Règle refusée', { icone: accepter ? 'check_circle' : 'block' })
  } catch (e) { toastErreur(e) }
}
async function restaurer(m) {
  try {
    await api.post(`/trash/${m.mail_id}/restore`)
    corbeille.value = corbeille.value.filter((x) => x.mail_id !== m.mail_id)
    toast('Mail restauré dans la boîte de réception', { icone: 'restore_from_trash' })
    rafraichir()
  } catch (e) { toastErreur(e) }
}
const SIMU = { suppression: 'vers Suppression', conserves: 'vers Conservés', corbeille: 'vers la Corbeille', restaurer: 'restauré' }
const resumeSimu = computed(() => {
  const g = {}
  for (const r of simu.value.resume) (g[r.compte] ||= []).push(`${r.n} ${SIMU[r.type] || r.type}`)
  return Object.entries(g)
})
const confCouleur = (c) => (c < 70 ? 'var(--sand)' : 'var(--turq)')
</script>

<template>
  <div class="page-head"><h1>Debug</h1><p class="muted">Contrôle du tri : cas ambigus, décisions, corrections et suppressions récentes.</p></div>

  <section class="bloc">
    <h2>À trier<span class="tag t-sand"><span class="ms" aria-hidden="true">help</span>{{ tri.length }} en attente de décision</span></h2>
    <div v-for="t in tri" :key="t.id" class="tri">
      <span class="ico t-sand ms" aria-hidden="true">help</span>
      <div class="tri-txt">
        <div class="card-title">{{ t.objet || '(sans objet)' }}</div>
        <div class="card-sub">{{ t.expediteur }} · <span class="mono">{{ t.adresse }}</span> · {{ t.compte }}</div>
      </div>
      <span class="muted petit">IA hésite : <strong class="fonce">{{ noms[t.proposition] || '—' }}</strong> · {{ t.confiance }} %</span>
      <CategorySelect v-model="choix[t.id]" class="sel" />
      <button class="btn btn-primary" @click="valider(t)">Valider</button>
    </div>
    <p v-if="!tri.length" class="empty-note">Aucun mail à trier.</p>
  </section>

  <section v-if="proposees.length" class="bloc">
    <h2>Règles proposées</h2>
    <p class="muted petit">Déduites de vos corrections : acceptées, elles trient ces expéditeurs sans passer par l'IA.</p>
    <div v-for="p in proposees" :key="p.id" class="regle">
      <span class="tag t-slate7 type">{{ p.type === 'expediteur' ? 'Expéditeur' : p.type === 'domaine' ? 'Domaine' : p.type }}</span>
      <span class="mono val">{{ p.valeur }}</span>
      <span class="muted petit">→ {{ noms[p.categorie] || p.categorie }}</span>
      <button class="btn btn-primary" @click="regle(p, true)"><span class="ms" aria-hidden="true">check</span>Accepter</button>
      <button class="btn btn-line" @click="regle(p, false)">Refuser</button>
    </div>
  </section>

  <section class="bloc">
    <h2>Toutes les décisions</h2>
    <div class="table-wrap">
      <div role="table" class="table">
        <div role="row" class="tr th"><span role="columnheader">Mail</span><span role="columnheader">Catégorie choisie</span><span role="columnheader">Source</span><span role="columnheader">Confiance</span><span role="columnheader">Action</span></div>
        <div v-for="d in decisions" :key="d.id" role="row" class="tr">
          <span role="cell" class="mail"><span class="ellipsis fort">{{ d.objet || '(sans objet)' }}</span>
            <span v-if="d.corrige" class="corrige"><span class="ms" aria-hidden="true">edit</span>corrigé à la main</span>
            <span v-if="d.erreur" class="corrige err">erreur de tri</span></span>
          <span role="cell"><CategorySelect :model-value="d.categorie" class="pleine" @update:model-value="corriger(d, $event)" /></span>
          <span role="cell"><span class="tag" :class="d.source === 'ia' ? 't-teal' : 't-slate7'"><span class="ms" aria-hidden="true">{{ d.source === 'ia' ? 'auto_awesome' : 'rule' }}</span>{{ d.source === 'ia' ? 'IA' : 'Règle' }}</span></span>
          <span role="cell" class="conf"><span class="jauge" aria-hidden="true"><span :style="{ width: d.confiance + '%', background: confCouleur(d.confiance) }"></span></span><span class="pc">{{ d.confiance }} %</span></span>
          <span role="cell" class="muted petit">{{ d.action }}<template v-if="d.emplacement !== 'inbox'"> · {{ d.emplacement }}</template></span>
        </div>
      </div>
    </div>
  </section>

  <section class="bloc">
    <h2>Désaccords</h2>
    <p class="muted petit">Écarts entre le tri automatique et vos corrections.</p>
    <div v-for="r in desaccords" :key="r.id" class="desac">
      <span class="ellipsis fort grand">{{ r.objet }}</span>
      <span class="muted petit">Tri auto <span class="tag t-slate7 barre">{{ noms[r.categorie_auto] || r.categorie_auto }}</span></span>
      <span class="ms muted" aria-hidden="true">arrow_forward</span>
      <span class="muted petit">Correction <span class="tag t-turq"><span class="ms" aria-hidden="true">check</span>{{ noms[r.categorie] || r.categorie }}</span></span>
    </div>
    <p v-if="!desaccords.length" class="empty-note">Aucune correction pour l'instant.</p>
  </section>

  <section class="bloc">
    <h2>Supprimés récemment</h2>
    <div v-for="m in corbeille" :key="m.mail_id" class="suppr">
      <span class="ms ic-s" aria-hidden="true">{{ m.emplacement === 'corbeille' ? 'delete_forever' : 'delete' }}</span>
      <div class="ellipsis grand-b"><div class="fort ellipsis">{{ m.objet || '(sans objet)' }}</div>
        <div class="muted petit">{{ m.origine === 'utilisateur' ? 'Supprimé à la main' : m.categorie || 'Tri' }} · {{ m.emplacement === 'corbeille' ? 'Corbeille Gmail' : 'libellé' }} <span v-if="m.emplacement !== 'corbeille'" class="mono">{{ libelle }}</span> · {{ m.compte }}</div></div>
      <span class="restant muted petit"><span class="mini" aria-hidden="true"><span :style="{ width: (m.jours_restants / 30) * 100 + '%' }"></span></span>encore {{ m.jours_restants }} jours</span>
      <button class="btn btn-line" @click="restaurer(m)"><span class="ms" aria-hidden="true">restore_from_trash</span>Restaurer</button>
    </div>
    <p v-if="!corbeille.length" class="empty-note">Aucun mail supprimé récemment.</p>
  </section>

  <section class="bloc">
    <h2>Simulation</h2>
    <p class="muted petit">Ce que Postroom aurait fait sur les boîtes en mode simulation (rien n'a été déplacé).</p>
    <div v-for="[c, l] in resumeSimu" :key="c" class="simu-l"><span class="tag tag-acct">{{ c }}</span><span>{{ l.join(' · ') }}</span></div>
    <p v-if="!resumeSimu.length" class="empty-note">Aucune boîte en simulation.</p>
    <button v-if="simu.actions.length" class="btn btn-line" @click="voirSimu = !voirSimu">{{ voirSimu ? 'Masquer le détail' : 'Voir le détail' }}</button>
    <div v-if="voirSimu" class="simu-d">
      <div v-for="a in simu.actions" :key="a.id" class="simu-a"><span class="tag t-slate7">{{ SIMU[a.type] }}</span><span class="ellipsis">{{ a.objet }}</span><span class="muted petit">{{ a.expediteur }} · {{ a.compte }} · {{ relatif(a.execute_le) }}</span></div>
    </div>
  </section>

  <section v-if="erreurs.length" class="bloc">
    <h2>Actions en erreur</h2>
    <div v-for="a in erreurs" :key="a.id" class="simu-a"><span class="tag t-coral">{{ SIMU[a.type] || a.type }}</span><span class="ellipsis">{{ a.objet }}</span><span class="muted petit">{{ a.compte }} · {{ a.essais }} essai(s) · {{ a.erreur }}</span></div>
  </section>
</template>

<style scoped>
.bloc{display:flex;flex-direction:column;gap:10px;margin-bottom:36px}
.bloc h2{display:flex;align-items:center;gap:10px;font-size:var(--fs-xl);font-weight:800}
.petit{font-size:var(--fs-sm)}
.fort{font-weight:700}
.fonce{color:var(--slate-700)}
.tri{display:flex;flex-wrap:wrap;align-items:center;gap:12px 16px;padding:14px 14px 14px 12px;background:var(--surface);border:1px solid var(--line);border-radius:var(--r-md);box-shadow:var(--sh-sm)}
.tri-txt{flex:1 1 240px;min-width:0}
.sel{min-width:210px}
.regle{display:flex;flex-wrap:wrap;align-items:center;gap:10px 14px;padding:8px 8px 8px 14px;border:1px solid var(--line);border-radius:var(--r-md);background:var(--surface)}
.regle .type{width:96px;justify-content:center}
.regle .val{flex:1 1 200px;font-size:13px}
.table-wrap{overflow-x:auto;background:var(--surface);border:1px solid var(--line);border-radius:var(--r-lg);box-shadow:var(--sh-sm)}
.table{min-width:820px}
.tr{display:grid;grid-template-columns:minmax(0,2.2fr) minmax(0,1.7fr) 76px 120px minmax(0,1.5fr);gap:14px;align-items:center;padding:8px 18px;border-bottom:1px solid var(--slate-50)}
.th{padding:12px 18px;border-bottom:1px solid var(--line);font-size:var(--fs-xs);font-weight:800;color:var(--muted)}
.mail{min-width:0;display:flex;flex-direction:column;gap:2px}
.corrige{align-self:flex-start;display:inline-flex;align-items:center;gap:4px;height:20px;padding:0 8px;border-radius:var(--r-pill);background:var(--slate-100);color:var(--slate-700);font-size:11px;font-weight:700}
.corrige .ms{font-size:13px}
.corrige.err{background:var(--coral-100);color:var(--coral-700)}
.pleine{width:100%;padding:0 10px}
.conf{display:flex;align-items:center;gap:8px}
.jauge{flex:1;height:4px;border-radius:4px;background:var(--slate-100);overflow:hidden}
.jauge span{display:block;height:100%;border-radius:4px}
.pc{width:38px;text-align:right;font-size:var(--fs-sm);font-weight:700;font-variant-numeric:tabular-nums}
.desac{display:flex;flex-wrap:wrap;align-items:center;gap:10px 14px;padding:12px 16px;background:var(--surface);border:1px solid var(--line);border-radius:var(--r-md)}
.grand{flex:1 1 220px}
.barre{text-decoration:line-through}
.suppr{display:flex;flex-wrap:wrap;align-items:center;gap:10px 16px;padding:10px 12px 10px 14px;background:var(--surface);border:1px solid var(--line);border-radius:var(--r-md)}
.ic-s{width:32px;height:32px;flex:none;border-radius:var(--r-sm);display:grid;place-items:center;background:var(--slate-100);color:var(--muted);font-size:18px}
.grand-b{flex:1 1 220px}
.restant{display:flex;align-items:center;gap:8px}
.mini{width:72px;height:4px;border-radius:4px;background:var(--slate-100);overflow:hidden}
.mini span{display:block;height:100%;background:var(--edge)}
.simu-l{display:flex;align-items:center;gap:10px;font-weight:700}
.simu-d{display:flex;flex-direction:column;gap:6px}
.simu-a{display:flex;flex-wrap:wrap;align-items:center;gap:6px 12px;padding:8px 12px;background:var(--surface);border:1px solid var(--line);border-radius:var(--r-md)}
.simu-a .ellipsis{flex:1 1 200px}
</style>
