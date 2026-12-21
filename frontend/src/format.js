// Dates : ISO UTC venues de l'API, affichées en heure de Paris.
const TZ = 'Europe/Paris'
const jourFmt = new Intl.DateTimeFormat('fr-FR', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit' })
const courtFmt = new Intl.DateTimeFormat('fr-FR', { timeZone: TZ, day: 'numeric', month: 'short' })
const heureFmt = new Intl.DateTimeFormat('fr-FR', { timeZone: TZ, hour: '2-digit', minute: '2-digit' })
const completFmt = new Intl.DateTimeFormat('fr-FR', { timeZone: TZ, weekday: 'long', day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit' })
const titreJourFmt = new Intl.DateTimeFormat('fr-FR', { timeZone: TZ, weekday: 'long', day: 'numeric', month: 'long' })

export const d = (v) => (v ? new Date(v) : null)
const cleJour = (date) => jourFmt.format(date).split('/').reverse().join('-')

// nombre de jours calendaires (Paris) entre aujourd'hui et la date
export function joursDepuisAujourdhui(v, maintenant = new Date()) {
  const date = d(v)
  if (!date) return null
  const a = new Date(cleJour(maintenant) + 'T00:00:00Z'), b = new Date(cleJour(date) + 'T00:00:00Z')
  return Math.round((b - a) / 86400000)
}

export function relatif(v, maintenant = new Date()) {
  const date = d(v)
  if (!date) return ''
  const s = (maintenant - date) / 1000
  if (s < 60) return "à l'instant"
  if (s < 3600) return `il y a ${Math.floor(s / 60)} min`
  const j = joursDepuisAujourdhui(v, maintenant)
  if (j === 0) return `il y a ${Math.floor(s / 3600)} h`
  if (j === -1) return 'hier'
  return court(v)
}
export const court = (v) => (v ? courtFmt.format(d(v)).replace('.', '.') : '')
export const heure = (v) => (v ? heureFmt.format(d(v)) : '')
export const complet = (v) => (v ? completFmt.format(d(v)) : '')
export function libelleJour(v, maintenant = new Date()) {
  const j = joursDepuisAujourdhui(v, maintenant)
  const t = titreJourFmt.format(d(v))
  if (j === 0) return "Aujourd'hui · " + t
  if (j === -1) return 'Hier · ' + t
  return t.charAt(0).toUpperCase() + t.slice(1)
}
export const cleJourParis = (v) => cleJour(d(v))
export function aujourdhuiTitre(maintenant = new Date()) {
  const t = titreJourFmt.format(maintenant)
  return t.charAt(0).toUpperCase() + t.slice(1)
}
export function expireDans(v, maintenant = new Date()) {
  if (!v) return 'sans date de péremption'
  const j = joursDepuisAujourdhui(v, maintenant)
  if (d(v) <= maintenant) return 'expiré'
  if (j <= 0) return "expire aujourd'hui"
  if (j === 1) return 'expire demain'
  return `expire dans ${j} jours`
}
export function taille(octets) {
  if (octets == null) return ''
  if (octets < 1024) return octets + ' o'
  if (octets < 1048576) return Math.round(octets / 1024) + ' Ko'
  return (octets / 1048576).toFixed(1).replace('.', ',') + ' Mo'
}
export const pluriel = (n, un, plusieurs) => `${n} ${n > 1 ? plusieurs : un}`
