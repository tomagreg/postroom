// Liste d'éléments chargée depuis l'API, rechargée quand la boîte change ou au rafraîchissement.
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api, avecBoite } from '../api.js'
import { etat, rafraichir, toast, toastErreur } from '../store.js'

export function useListe(chemin) {
  const route = useRoute()
  const items = ref([])
  const charge = ref(false)
  const cachés = ref(new Set())

  async function charger() {
    const c = typeof chemin === 'function' ? chemin() : chemin
    if (!c) return
    try {
      items.value = await api.get(avecBoite(c, etat.box))
      charge.value = true
    } catch (e) { toastErreur(e) }
  }
  watch(() => [etat.box, etat.tick, typeof chemin === 'function' ? chemin() : chemin], charger, { immediate: true })

  const visibles = computed(() => {
    const f = route.query.filter || 'all'
    return items.value.filter((x) => !cachés.value.has(x.id) && (f === 'all' || (f === 'read') === !!x.lu))
  })
  const nonLus = computed(() => items.value.filter((x) => !cachés.value.has(x.id) && !x.lu).length)

  async function basculerLu(x, lu = !x.lu) {
    x.lu = lu
    try { await api.post(`/items/${x.id}/read`, { lu }); rafraichir() } catch (e) { x.lu = !lu; toastErreur(e) }
  }

  // ✕ : l'élément disparaît, le mail part dans Suppression après 30 s sauf « Annuler »
  async function supprimer(x, { chemin: c = `/items/${x.id}`, texte = 'Élément supprimé' } = {}) {
    cachés.value = new Set([...cachés.value, x.id])
    try {
      const r = await api.del(c)
      toast(texte, {
        icone: 'delete',
        annuler: async () => {
          try {
            await api.post(`/gestes/${r.geste_id}/cancel`)
            const s = new Set(cachés.value); s.delete(x.id); cachés.value = s
            rafraichir()
          } catch (e) { toastErreur(e) }
        },
      })
      rafraichir()
    } catch (e) {
      const s = new Set(cachés.value); s.delete(x.id); cachés.value = s
      toastErreur(e)
    }
  }
  return { items, visibles, nonLus, charge, charger, basculerLu, supprimer }
}

export function surTouche(action) {
  return (e) => {
    if (e.target !== e.currentTarget) return
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); action() }
  }
}
