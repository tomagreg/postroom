// État partagé : boîte affichée, état du service, toast, rafraîchissement toutes les 60 s.
import { reactive, ref } from 'vue'
import { api, avecBoite } from './api.js'

export const etat = reactive({
  box: 'Toutes',
  boites: ['Toutes'],
  status: null,
  mobile: false,
  tick: 0, // incrémenté à chaque rafraîchissement : les pages rechargent leurs données
  toast: null,
})

const mq = window.matchMedia('(max-width: 759px)')
etat.mobile = mq.matches
mq.addEventListener('change', (e) => { etat.mobile = e.matches })

export async function chargerStatus() {
  try {
    etat.status = await api.get(avecBoite('/status', etat.box))
    const actives = etat.status.comptes.filter((c) => c.mode !== 'inactif').map((c) => c.cle)
    etat.boites = ['Toutes', ...actives]
  } catch { /* service injoignable : la barre l'indique */ }
}

export function rafraichir() {
  etat.tick++
  chargerStatus()
}

let minuteur = null
export function demarrerInterrogation() {
  const lancer = () => { clearInterval(minuteur); minuteur = setInterval(rafraichir, 60000) }
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) clearInterval(minuteur)
    else { rafraichir(); lancer() }
  })
  chargerStatus()
  lancer()
}

let minuteurToast = null
export function toast(texte, { icone = 'check_circle', annuler = null, erreur = false } = {}) {
  clearTimeout(minuteurToast)
  etat.toast = { id: Date.now(), texte, icone, annuler, erreur }
  minuteurToast = setTimeout(() => { etat.toast = null }, 8000)
}
export function fermerToast() { clearTimeout(minuteurToast); etat.toast = null }
export function toastErreur(e) { toast(e.message || String(e), { icone: 'error', erreur: true }) }

export const lecteur = ref(null) // mail_id ouvert dans la fenêtre de lecture
