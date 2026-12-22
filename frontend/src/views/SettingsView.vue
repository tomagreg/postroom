<script setup>
import { computed, ref, watch } from 'vue'
import { api } from '../api.js'
import { etat, chargerStatus, toast, toastErreur } from '../store.js'
import { relatif } from '../format.js'
import { chargerCategories, useCategories } from '../composables/categories.js'
import CategorySelect from '../components/CategorySelect.vue'

const { liste: categories, noms } = useCategories()
const comptes = ref([])
const reglages = ref({})
const regles = ref([])
const rubriques = ref([])
const usage = ref({ day: null, month: null })
const ajout = ref({ cle: null, utilisateur: '', mot_de_passe: '', jours: 30 })
const nouvelleRegle = ref({ type: 'expediteur', valeur: '', categorie: 'offre' })
const tests = ref({})

async function charger() {
  try {
    const [c, s, r, rb, ud, um] = await Promise.all([api.get('/accounts'), api.get('/settings'), api.get('/rules?etat=active'),
      api.get('/rubriques'), api.get('/usage?period=day'), api.get('/usage?period=month')])
    comptes.value = c; reglages.value = s; regles.value = r; rubriques.value = rb; usage.value = { day: ud, month: um }
  } catch (e) { toastErreur(e) }
}
watch(() => etat.tick, charger, { immediate: true })

const DELAIS = [
  ['attente_jours', 'Avant « Sans réponse »', 'Durée avant la bannière dans En attente'],
  ['relance_jours', 'Délai de relance (X)', 'Nouveau cycle après « Relancer »'],
  ['offre_jours', 'Suppression · promos', "Effacement de l'élément (le mail est déjà dans Suppression)"],
  ['social_jours', 'Suppression · notifications sociales', "Effacement de l'élément"],
  ['purge_jours', 'Libellé « Suppression »', 'Passage dans la Corbeille Gmail (gardé encore 30 jours)'],
  ['alerte_jours', "Péremption des liens d'alerte", "Durée par défaut si le mail n'en indique pas"],
  ['commande_livree_jours', 'Commande livrée', 'Retrait de la commande après « Livré »'],
  ['suggestion_jours', 'Suggestions de stage', 'Retrait des offres suggérées'],
  ['flux_jours', 'Lignes du Flux', 'Conservation des lignes'],
  ['seuil_confiance', 'Seuil de confiance (%)', "Sous ce seuil, le mail va dans À trier"],
]
async function enregistrer(cle, valeur) {
  try {
    await api.put('/settings', { [cle]: valeur })
    reglages.value[cle] = String(valeur)
    toast('Réglage enregistré')
  } catch (e) { toastErreur(e); charger() }
}
const MODES = { inactif: 'Inactive', simulation: 'Simulation', reel: 'Réelle' }
async function changerMode(c, mode) {
  if (mode === 'reel' && !confirm(`Passer ${c.cle} en mode réel ? Postroom déplacera alors les mails de cette boîte (libellés Suppression et Conservés).`)) return
  try { await api.post(`/accounts/${c.cle}/mode`, { mode }); toast(`${c.cle} : ${MODES[mode].toLowerCase()}`); charger(); chargerStatus() } catch (e) { toastErreur(e); charger() }
}
async function tester(c) {
  tests.value[c.cle] = '…'
  try { const r = await api.post(`/accounts/${c.cle}/test`); tests.value[c.cle] = r.statut === 'ok' ? `connexion ok · ${r.messages} mails` : `${r.statut} : ${r.detail}` } catch (e) { tests.value[c.cle] = e.message }
}
async function ajouter() {
  const a = ajout.value
  try {
    await api.post(`/accounts/${a.cle}/credentials`, { utilisateur: a.utilisateur, mot_de_passe: a.mot_de_passe })
    a.mot_de_passe = ''
    const t = await api.post(`/accounts/${a.cle}/test`)
    if (t.statut !== 'ok') { toast(`Connexion impossible : ${t.detail}`, { icone: 'error', erreur: true }); return }
    await api.post(`/accounts/${a.cle}/mode`, { mode: 'simulation' })
    await api.post(`/accounts/${a.cle}/scan`, { jours: a.jours })
    toast(`${a.cle} ajoutée en simulation, analyse des ${a.jours} derniers jours lancée`, { icone: 'sync' })
    ajout.value = { cle: null, utilisateur: '', mot_de_passe: '', jours: 30 }
    charger(); chargerStatus()
  } catch (e) { toastErreur(e) }
}
const libresPourAjout = computed(() => comptes.value.filter((c) => !c.via))
async function majRegle(r, champ, valeur) {
  try { await api.put(`/rules/${r.id}`, { [champ]: valeur }); r[champ] = valeur; toast('Règle modifiée') } catch (e) { toastErreur(e) }
}
async function retirerRegle(r) {
  try { await api.del(`/rules/${r.id}`); regles.value = regles.value.filter((x) => x.id !== r.id); toast('Règle retirée', { icone: 'delete' }) } catch (e) { toastErreur(e) }
}
async function ajouterRegle() {
  try { await api.post('/rules', nouvelleRegle.value); nouvelleRegle.value.valeur = ''; toast('Règle ajoutée'); charger() } catch (e) { toastErreur(e) }
}
const TYPES_REGLE = { domaine: 'Domaine', expediteur: 'Expéditeur', mot_cle: 'Mot-clé', mot_cle_objet: 'Mot-clé (objet)', exception_domaine: 'Exception' }
async function majCategorie(c, champ, valeur) {
  try { await api.put(`/categories/${c.cle}`, { [champ]: valeur }); await chargerCategories(true); toast('Catégorie modifiée') } catch (e) { toastErreur(e); chargerCategories(true) }
}
async function majRubrique(r, champ, valeur) {
  try { await api.put(`/rubriques/${r.cle}`, { [champ]: valeur }); toast('Rubrique modifiée'); charger() } catch (e) { toastErreur(e) }
}
const nouvelleCat = ref({ cle: '', nom: '', description: '', rubrique: 'offers', flux: 'Autres', duree_jours: 7, sort: 'suppression' })
async function ajouterCategorie() {
  try { await api.post('/categories', { ...nouvelleCat.value, comportement: 'simple' }); await chargerCategories(true); toast('Catégorie ajoutée, proposée à l’IA dès le prochain tri'); nouvelleCat.value = { cle: '', nom: '', description: '', rubrique: 'offers', flux: 'Autres', duree_jours: 7, sort: 'suppression' } } catch (e) { toastErreur(e) }
}
const SORTS = { suppression: 'Suppression', conserves: 'Conservés', garder: 'Reste dans la boîte' }
const euros = (x) => (x == null ? '—' : x.toFixed(2).replace('.', ',') + ' $')
</script>

<template>
  <div class="page-head"><h1>Réglages</h1><p class="muted">Boîtes, délais, libellés, règles et catégories du tri.</p></div>
  <div class="grille">
    <section class="panel panel-lg plein">
      <h2>Comptes</h2>
      <p class="muted petit intro">État et mode de chaque boîte. Une boîte passe une semaine en simulation avant le mode réel.</p>
      <div class="comptes">
        <div v-for="c in comptes" :key="c.cle" class="compte">
          <div class="c-tete"><span class="ms c-ic" aria-hidden="true">{{ c.cle === 'voile' ? 'sailing' : c.cle === 'cours' ? 'school' : 'mail' }}</span><strong>{{ c.nom }}</strong><span class="muted xs">{{ c.cle }}{{ c.via ? ' · via ' + c.via : '' }}</span></div>
          <span class="mono ellipsis fonce">{{ c.adresse || 'non configurée' }}</span>
          <span v-if="c.erreur" class="tag t-coral ellipsis" :title="c.erreur"><span class="ms" aria-hidden="true">error</span>{{ c.erreur }}</span>
          <span v-else-if="c.mode !== 'inactif'" class="tag t-turq"><span class="ms" aria-hidden="true">check_circle</span>Connectée · {{ c.derniere_synchro ? relatif(c.derniere_synchro) : 'jamais lue' }}</span>
          <span v-else class="tag t-slate7">{{ c.configure ? 'Configurée, inactive' : 'Non configurée' }}</span>
          <label class="mode"><span class="xs muted">Mode</span>
            <select class="field" :value="c.mode" :disabled="!c.configure" @change="changerMode(c, $event.target.value)">
              <option value="inactif">Inactive</option><option value="simulation">Simulation</option>
              <option value="reel" :disabled="!c.ecriture_autorisee">Réelle{{ c.ecriture_autorisee ? '' : ' (verrouillée)' }}</option>
            </select></label>
          <span class="xs muted">{{ c.mails }} mail{{ c.mails > 1 ? 's' : '' }} lu{{ c.mails > 1 ? 's' : '' }}<template v-if="c.mode === 'simulation' && c.simulation_depuis"> · simulation depuis {{ relatif(c.simulation_depuis) }}</template></span>
          <div class="c-actions"><button class="btn btn-line petitb" :disabled="!c.configure" @click="tester(c)">Tester</button><span class="xs muted">{{ tests[c.cle] }}</span></div>
        </div>
      </div>
      <details class="ajout">
        <summary>Ajouter ou reconfigurer une boîte Gmail</summary>
        <p class="muted petit">Mot de passe d'application Google (validation en deux étapes requise). Les identifiants sont écrits dans <span class="mono">accounts.env</span> et ne reviennent jamais vers cette page. La boîte démarre en simulation, avec l'analyse des derniers jours.</p>
        <div class="formu">
          <select v-model="ajout.cle" class="field" aria-label="Boîte"><option :value="null" disabled>Boîte…</option><option v-for="c in libresPourAjout" :key="c.cle" :value="c.cle">{{ c.nom }} ({{ c.cle }})</option></select>
          <input v-model="ajout.utilisateur" class="field" type="email" placeholder="adresse@gmail.com" aria-label="Adresse" autocomplete="off">
          <input v-model="ajout.mot_de_passe" class="field" type="password" placeholder="mot de passe d'application" aria-label="Mot de passe d'application" autocomplete="new-password">
          <label class="jours"><input v-model.number="ajout.jours" class="field num" type="number" min="1" max="365" aria-label="Jours à analyser"> jours</label>
          <button class="btn btn-primary" :disabled="!ajout.cle || !ajout.utilisateur || !ajout.mot_de_passe" @click="ajouter">Tester et ajouter</button>
        </div>
      </details>
    </section>

    <section class="panel panel-lg">
      <h2>Délais</h2>
      <div class="delais">
        <label v-for="[cle, label, aide] in DELAIS" :key="cle" class="delai">
          <span class="d-txt"><span class="fort">{{ label }}</span><span class="xs muted">{{ aide }}</span></span>
          <span class="d-val"><input type="number" min="0" max="365" class="field num" :value="reglages[cle]" @change="enregistrer(cle, $event.target.value)"><span class="unite muted">{{ cle === 'seuil_confiance' ? '%' : 'jours' }}</span></span>
        </label>
      </div>
    </section>

    <div class="pile">
      <section class="panel panel-lg">
        <h2>Libellés Gmail</h2>
        <p class="muted petit intro">Où partent les mails une fois convertis en éléments.</p>
        <label class="lib"><span class="fort">Mails supprimés</span><input class="field mono" :value="reglages.libelle_suppression" @change="enregistrer('libelle_suppression', $event.target.value)"></label>
        <label class="lib"><span class="fort">Mails à conserver (pièce jointe ou catégorie « Conservés »)</span><input class="field mono" :value="reglages.libelle_conserves" @change="enregistrer('libelle_conserves', $event.target.value)"></label>
      </section>
      <section class="panel panel-lg">
        <h2>Priorité</h2>
        <p class="muted petit intro">Décidée par l'IA pour les mails À répondre.</p>
        <div class="prios"><span class="tag t-coral"><span class="pt pc"></span>Haute</span><span class="tag t-teal"><span class="pt pn"></span>Normale</span><span class="tag t-slate7"><span class="pt vide"></span>Basse</span></div>
      </section>
      <section class="panel panel-lg">
        <h2>Usage de l'IA</h2>
        <p class="muted petit intro">Haiku 5.5 par {{ usage.month?.moteur === 'api' ? "l'API" : "l'abonnement Pro" }} · équivalent en prix de l'API.</p>
        <div class="usage">
          <div><span class="u-n">{{ usage.day?.mails ?? '—' }}</span><span class="xs muted">mails triés aujourd'hui</span></div>
          <div><span class="u-n">{{ usage.month?.mails ?? '—' }}</span><span class="xs muted">ce mois-ci</span></div>
          <div><span class="u-n">{{ euros(usage.month?.equivalent_api) }}</span><span class="xs muted">équivalent API du mois</span></div>
        </div>
      </section>
    </div>

    <section class="panel panel-lg plein">
      <h2>Règles et liste blanche</h2>
      <p class="muted petit intro">Expéditeurs, domaines et mots-clés traités sans passer par l'IA (les règles proposées se valident dans Debug).</p>
      <div class="regles">
        <div v-for="r in regles" :key="r.id" class="regle">
          <span class="tag t-slate7 r-type">{{ TYPES_REGLE[r.type] || r.type }}</span>
          <span class="mono r-val">{{ r.valeur }}</span>
          <span class="muted petit">classer en</span>
          <CategorySelect regles :model-value="r.categorie" label="Catégorie de la règle" class="r-sel" @update:model-value="majRegle(r, 'categorie', $event)" />
          <button aria-label="Retirer la règle" class="btn-x ms rouge" @click="retirerRegle(r)">close</button>
        </div>
      </div>
      <div class="formu">
        <select v-model="nouvelleRegle.type" class="field" aria-label="Type de règle"><option v-for="(l, k) in TYPES_REGLE" :key="k" :value="k">{{ l }}</option></select>
        <input v-model="nouvelleRegle.valeur" class="field mono" placeholder="exemple.com" aria-label="Valeur">
        <CategorySelect v-model="nouvelleRegle.categorie" regles />
        <button class="btn btn-primary" :disabled="!nouvelleRegle.valeur" @click="ajouterRegle">Ajouter</button>
      </div>
    </section>

    <section class="panel panel-lg plein">
      <h2>Catégories du tri</h2>
      <p class="muted petit intro">La description est donnée à l'IA. Une durée vide reprend le délai par défaut.</p>
      <div class="cats">
        <div v-for="c in categories.filter((x) => x.cle !== 'liste_blanche')" :key="c.cle" class="cat" :class="{ off: !c.active }">
          <input class="field c-nom" :value="c.nom" aria-label="Nom" @change="majCategorie(c, 'nom', $event.target.value)">
          <textarea class="field c-desc" :value="c.description" aria-label="Description pour l'IA" rows="2" @change="majCategorie(c, 'description', $event.target.value)"></textarea>
          <span class="c-opts">
            <label class="xs muted">Mail <select class="field sel-sort" :value="c.sort" :disabled="!!c.systeme" aria-label="Où va le mail" @change="majCategorie(c, 'sort', $event.target.value)"><option v-for="(l, k) in SORTS" :key="k" :value="k">{{ l }}</option></select></label>
            <label class="xs muted">Durée <input class="field num" type="number" min="0" max="365" :value="c.duree_jours ?? ''" @change="majCategorie(c, 'duree_jours', $event.target.value === '' ? null : Number($event.target.value))"></label>
            <label class="xs muted"><input type="checkbox" :checked="!!c.active" :disabled="!!c.systeme" @change="majCategorie(c, 'active', $event.target.checked ? 1 : 0)"> active</label>
          </span>
        </div>
      </div>
      <details class="ajout">
        <summary>Ajouter une catégorie (carte simple)</summary>
        <div class="formu">
          <input v-model="nouvelleCat.cle" class="field" placeholder="cle_sans_espace" aria-label="Clé">
          <input v-model="nouvelleCat.nom" class="field" placeholder="Nom affiché" aria-label="Nom">
          <input v-model="nouvelleCat.description" class="field large" placeholder="Description pour l'IA" aria-label="Description">
          <select v-model="nouvelleCat.sort" class="field" aria-label="Où va le mail"><option v-for="(l, k) in SORTS" :key="k" :value="k">{{ l }}</option></select>
          <select v-model="nouvelleCat.rubrique" class="field" aria-label="Rubrique"><option v-for="r in rubriques.filter((x) => x.page === 'notifs')" :key="r.cle" :value="r.cle">{{ r.nom }}</option></select>
          <button class="btn btn-primary" :disabled="!nouvelleCat.cle || !nouvelleCat.nom" @click="ajouterCategorie">Ajouter</button>
        </div>
      </details>
      <h2 class="sous">Rubriques (onglets)</h2>
      <div class="rubs">
        <label v-for="r in rubriques" :key="r.cle" class="rub"><span class="ms" aria-hidden="true">{{ r.icone }}</span><input class="field" :value="r.nom" :aria-label="'Nom de la rubrique ' + r.cle" @change="majRubrique(r, 'nom', $event.target.value)"><span class="xs muted">{{ r.page === 'inbox' ? 'Réception' : 'Notifications' }}</span></label>
      </div>
    </section>
  </div>
</template>

<style scoped>
.grille{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,380px),1fr));gap:16px;align-items:start}
.plein{grid-column:1/-1}
.pile{display:flex;flex-direction:column;gap:16px}
.panel h2{margin-bottom:4px}
.intro{margin-bottom:14px}
.petit{font-size:var(--fs-sm)}
.xs{font-size:var(--fs-xs)}
.fort{font-weight:700}
.fonce{color:var(--slate-700)}
.comptes{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px}
.compte{display:flex;flex-direction:column;gap:8px;padding:14px;border:1px solid var(--line);border-radius:var(--r-md);background:var(--slate-50);min-width:0}
.compte .tag{align-self:flex-start;max-width:100%}
.c-tete{display:flex;align-items:center;gap:8px;font-size:var(--fs-lg)}
.c-tete .xs{margin-left:auto}
.c-ic{font-size:20px;color:var(--slate)}
.mode{display:flex;align-items:center;gap:8px}
.mode .field{flex:1}
.c-actions{display:flex;align-items:center;gap:8px}
.petitb{height:34px;padding:0 12px}
.ajout{margin-top:14px}
.ajout summary{cursor:pointer;font-weight:700;color:var(--slate)}
.ajout p{margin:8px 0}
.formu{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:10px}
.formu .large{flex:1 1 260px}
.jours{display:flex;align-items:center;gap:6px;font-size:var(--fs-sm);color:var(--muted)}
.num{width:72px;text-align:right;font-weight:700}
.delais{display:flex;flex-direction:column}
.delai{display:flex;align-items:center;gap:12px;padding:8px 0;border-bottom:1px solid var(--slate-50)}
.d-txt{flex:1;min-width:0;display:flex;flex-direction:column}
.d-val{display:flex;align-items:center;gap:6px}
.unite{width:36px;font-size:var(--fs-sm)}
.lib{display:flex;flex-direction:column;gap:6px;margin-bottom:12px}
.prios{display:flex;flex-wrap:wrap;gap:8px}
.prios .tag{height:28px;padding:0 12px}
.pt{width:8px;height:8px;border-radius:50%}
.pt.vide{border:2px solid var(--slate)}
.pc{background:var(--coral)}.pn{background:var(--teal)}
.usage{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.usage div{display:flex;flex-direction:column}
.u-n{font-size:var(--fs-2xl);font-weight:800}
.regles{display:flex;flex-direction:column;gap:8px;max-height:520px;overflow-y:auto}
.regle{display:flex;flex-wrap:wrap;align-items:center;gap:10px 14px;padding:8px 8px 8px 14px;border:1px solid var(--line);border-radius:var(--r-md)}
.r-type{width:110px;justify-content:center}
.r-val{flex:1 1 200px;font-size:13px}
.r-sel{min-width:220px}
.rouge{color:var(--coral-700)}
.cats{display:flex;flex-direction:column;gap:8px}
.cat{display:grid;grid-template-columns:200px 1fr auto;gap:10px;align-items:start;padding:10px;border:1px solid var(--line);border-radius:var(--r-md)}
.cat.off{opacity:.6}
.c-desc{height:auto;min-height:40px;padding:8px 12px;font-weight:400;resize:vertical}
.c-opts{display:flex;flex-direction:column;gap:6px}
.c-opts label{display:flex;align-items:center;gap:6px}
.sel-sort{height:32px;padding:0 8px;font-size:var(--fs-sm)}
.sous{margin-top:22px}
.rubs{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:8px}
.rub{display:flex;align-items:center;gap:8px}
.rub .ms{font-size:20px;color:var(--slate)}
.rub .field{flex:1}
@media (max-width:759px){.cat{grid-template-columns:1fr}}
</style>
