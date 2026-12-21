<script setup>
// Fenêtre de lecture : ?lire=<mail_id>[&el=<element_id>] ; Échap ou clic à côté la ferme.
import { computed, onBeforeUnmount, onMounted, ref, watch, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api.js'
import { etat, rafraichir, toastErreur } from '../store.js'
import { complet, taille } from '../format.js'
import PriorityTag from './PriorityTag.vue'

const route = useRoute()
const router = useRouter()
const mail = ref(null)
const erreur = ref('')
const boite = ref(null)
const mailId = computed(() => route.query.lire)
const elementId = computed(() => route.query.el)
const priorite = computed(() => route.query.prio || mail.value?.decision?.priorite)

watch(mailId, async (id) => {
  mail.value = null
  erreur.value = ''
  if (!id) return
  try { mail.value = await api.get('/mails/' + id) } catch (e) { erreur.value = e.message }
  await nextTick()
  boite.value?.querySelector('button')?.focus()
}, { immediate: true })

function fermer() {
  const q = { ...route.query }
  delete q.lire; delete q.el; delete q.prio
  router.replace({ query: q })
}
async function nonLu() {
  try {
    if (elementId.value) await api.post(`/items/${elementId.value}/read`, { lu: false })
    rafraichir()
  } catch (e) { toastErreur(e) }
  fermer()
}
function touche(e) { if (e.key === 'Escape' && mailId.value) fermer() }
onMounted(() => window.addEventListener('keydown', touche))
onBeforeUnmount(() => window.removeEventListener('keydown', touche))
</script>

<template>
  <div v-if="mailId" class="fond" :class="{ mobile: etat.mobile }" @click="fermer">
    <div ref="boite" role="dialog" aria-modal="true" :aria-label="mail?.objet || 'Mail'" class="fenetre" @click.stop>
      <div class="defile">
        <div class="tete">
          <PriorityTag v-if="priorite" :p="priorite" />
          <span v-if="route.query.relance" class="tag t-sand">Relance</span>
          <span v-if="mail" class="tag tag-acct">{{ mail.compte }}</span>
          <button aria-label="Fermer" class="fermer ms" @click="fermer">close</button>
        </div>
        <p v-if="erreur" class="muted">{{ erreur }}</p>
        <template v-if="mail">
          <h2 class="objet">{{ mail.objet || '(sans objet)' }}</h2>
          <dl class="entetes">
            <dt>De</dt><dd><strong>{{ mail.expediteur }}</strong> <span class="mono muted">{{ mail.adresse }}</span></dd>
            <dt>À</dt><dd><span class="mono">{{ mail.destinataires.join(', ') }}</span></dd>
            <dt>Date</dt><dd>{{ complet(mail.date) }}</dd>
          </dl>
          <div class="texte">
            <p v-for="(p, i) in mail.paragraphes" :key="i">{{ p }}</p>
            <p v-if="!mail.paragraphes.length" class="muted">Le texte de ce mail n'est plus conservé.</p>
          </div>
          <div v-if="mail.pieces_jointes.length" class="pj">
            <span class="pj-titre">Pièces jointes</span>
            <div class="pj-liste">
              <span v-for="f in mail.pieces_jointes" :key="f.nom" class="pj-item"><span class="ms" aria-hidden="true">attach_file</span><span class="mono">{{ f.nom }}</span><span class="muted">{{ taille(f.taille) }}</span></span>
            </div>
          </div>
        </template>
        <p v-else-if="!erreur" class="muted">Chargement…</p>
      </div>
      <div class="pied">
        <a v-if="mail?.gmail" :href="mail.gmail" target="_blank" rel="noopener noreferrer" class="btn btn-primary gros"><span class="ms" aria-hidden="true">open_in_new</span>Ouvrir dans Gmail</a>
        <button v-if="elementId" class="btn btn-line gros" @click="nonLu">Marquer comme non lu</button>
        <span v-if="!etat.mobile" class="echap">Échap pour fermer</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.fond{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;padding:32px;background:rgba(18,48,60,.08);animation:pr-fade var(--dur-base) var(--ease);z-index:20}
.fond.mobile{align-items:flex-end;padding:24px 0 0}
.fenetre{width:100%;max-width:700px;max-height:100%;display:flex;flex-direction:column;background:var(--surface);border-radius:var(--r-xl);box-shadow:var(--sh-lg);overflow:hidden;animation:pr-rise var(--dur-base) var(--ease)}
.mobile .fenetre{max-width:100%;border-radius:24px 24px 0 0}
.defile{flex:1;overflow-y:auto;padding:28px 32px}
.mobile .defile{padding:20px 20px 24px}
.tete{display:flex;align-items:center;gap:8px;margin-bottom:14px}
.fermer{margin-left:auto;width:40px;height:40px;border:0;border-radius:var(--r-pill);background:var(--slate-50);color:var(--slate-700);cursor:pointer;display:grid;place-items:center;font-size:22px}
.fermer:hover{background:var(--slate-100)}
.objet{margin:0 0 18px;font-size:var(--fs-2xl);font-weight:800;line-height:var(--lh-tight);text-wrap:pretty}
.entetes{display:grid;grid-template-columns:52px 1fr;gap:6px 12px;margin:0 0 20px;padding-bottom:20px;border-bottom:1px solid var(--line);font-size:var(--fs-sm)}
.entetes dt{color:var(--muted)}.entetes dd{margin:0;min-width:0;overflow-wrap:anywhere}
.texte{display:flex;flex-direction:column;gap:14px;font-size:var(--fs-lg);line-height:var(--lh-read);max-width:62ch;white-space:pre-line;overflow-wrap:anywhere}
.pj{margin-top:24px;display:flex;flex-direction:column;gap:8px}
.pj-titre{font-size:var(--fs-xs);font-weight:800;color:var(--muted)}
.pj-liste{display:flex;flex-wrap:wrap;gap:8px}
.pj-item{display:inline-flex;align-items:center;gap:8px;height:40px;padding:0 14px;border:1px solid var(--line);border-radius:var(--r-md);background:var(--slate-50);font-size:var(--fs-sm)}
.pj-item .ms{font-size:18px;color:var(--slate)}
.pied{flex:none;display:flex;flex-wrap:wrap;align-items:center;gap:10px;padding:16px 32px;border-top:1px solid var(--line)}
.gros{height:44px;padding:0 20px}
.echap{margin-left:auto;font-size:var(--fs-xs);color:var(--muted)}
</style>
