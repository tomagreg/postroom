// Appels à l'API Flask (même origine). Les erreurs ont la forme {error, message}.
export class ErreurApi extends Error {
  constructor(status, corps) {
    super((corps && corps.message) || `erreur ${status}`)
    this.status = status
    this.code = corps && corps.error
  }
}

async function appel(methode, chemin, corps) {
  const options = { method: methode, headers: { Accept: 'application/json' } }
  if (corps !== undefined) {
    options.headers['Content-Type'] = 'application/json'
    options.body = JSON.stringify(corps)
  }
  const r = await fetch('/api' + chemin, options)
  let donnees = null
  try { donnees = await r.json() } catch { /* réponse vide */ }
  if (!r.ok) throw new ErreurApi(r.status, donnees)
  return donnees
}

export const api = {
  get: (c) => appel('GET', c),
  post: (c, corps = {}) => appel('POST', c, corps),
  put: (c, corps = {}) => appel('PUT', c, corps),
  del: (c) => appel('DELETE', c),
}

export function avecBoite(chemin, box) {
  if (!box || box === 'Toutes') return chemin
  return chemin + (chemin.includes('?') ? '&' : '?') + 'box=' + encodeURIComponent(box)
}
