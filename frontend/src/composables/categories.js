import { computed, ref } from 'vue'
import { api } from '../api.js'

const liste = ref([])
let promesse = null
export function chargerCategories(forcer = false) {
  if (!promesse || forcer) promesse = api.get('/categories').then((r) => { liste.value = r })
  return promesse
}
export function useCategories({ regles = false } = {}) {
  chargerCategories()
  const noms = computed(() => Object.fromEntries(liste.value.map((c) => [c.cle, c.nom])))
  // groupes du sélecteur, comme dans la maquette
  const groupes = computed(() => {
    const actives = liste.value.filter((c) => c.active && c.cle !== 'liste_blanche')
    const g = [
      { g: 'Boîte de réception', o: actives.filter((c) => c.comportement === 'reponse') },
      { g: 'Éléments et flux', o: actives.filter((c) => c.comportement !== 'reponse' && c.cle !== 'a_trier' && (c.comportement !== 'aucun' || c.flux)) },
      { g: 'Supprimé direct', o: actives.filter((c) => c.comportement === 'aucun' && !c.flux && c.cle !== 'a_trier') },
      { g: 'Ambigu', o: actives.filter((c) => c.cle === 'a_trier') },
    ]
    if (regles) g.push({ g: 'Liste blanche', o: liste.value.filter((c) => c.cle === 'liste_blanche') })
    return g.filter((x) => x.o.length)
  })
  return { liste, noms, groupes }
}
