<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, avecBoite } from '../api.js'
import { etat, toastErreur } from '../store.js'
import { aujourdhuiTitre, court, expireDans, joursDepuisAujourdhui, relatif } from '../format.js'

const route = useRoute()
const router = useRouter()
const h = ref(null)
watch(() => [etat.box, etat.tick], async () => {
  try { h.value = await api.get(avecBoite('/home', etat.box)) } catch (e) { toastErreur(e) }
}, { immediate: true })

const aller = (path, query = {}) => router.push({ path, query: { box: route.query.box, ...query } })
const PRIO = [['haute', 'Haute', 't-coral', 'var(--coral)'], ['normale', 'Normale', 't-teal', 'var(--teal)'], ['basse', 'Basse', 't-slate7', 'var(--edge)']]
const reply = computed(() => h.value?.reply || [])
const prios = computed(() => PRIO.map(([k, label, cls, barre]) => ({ k, label, cls, barre, n: reply.value.filter((r) => (r.priorite || 'normale') === k).length })).filter((p) => p.n))
const relances = computed(() => reply.value.filter((r) => r.relance).length)
const titre = computed(() => {
  const n = reply.value.length
  return n ? (n === 1 ? '1 mail attend votre réponse.' : `${n} mails attendent votre réponse.`) : 'Rien à répondre. Boîte à zéro.'
})
const actives = computed(() => (h.value?.orders || []).filter((o) => (o.commande?.etape || 1) < 4))
const aRelancer = computed(() => (h.value?.waiting || []).filter((w) => w.sans_reponse))
const securite = computed(() => (h.value?.alerts || []).filter((a) => a.securite && !a.expire))
const kpis = computed(() => {
  if (!h.value) return []
  const w = h.value.waiting, al = h.value.alerts.filter((a) => !a.expire), o = h.value.orders
  return [
    { label: 'En attente', icone: 'hourglass_top', cls: 't-sand', n: w.length, sous: aRelancer.value.length ? `${aRelancer.value.length} à relancer` : 'aucune relance', flag: aRelancer.value.length ? 'priority_high' : null, fort: aRelancer.value.length ? 'sand' : '', go: () => aller('/inbox/waiting') },
    { label: 'Alertes', icone: 'shield', cls: 't-coral', n: al.length, sous: securite.value.length ? `${securite.value.length} de sécurité` : 'aucune de sécurité', flag: securite.value.length ? 'error' : null, fort: securite.value.length ? 'coral' : '', go: () => aller('/notifs/alerts') },
    { label: 'Commandes', icone: 'package_2', cls: 't-turq', n: actives.value.length, sous: `${o.length - actives.value.length} livrée${o.length - actives.value.length > 1 ? 's' : ''} récemment`, flag: o.length > actives.value.length ? 'check_circle' : null, fort: 'turq', go: () => aller('/notifs/orders') },
    { label: 'À trier', icone: 'help', cls: 't-sand', n: h.value.a_trier, sous: h.value.a_trier ? 'décision requise' : 'rien à trier', flag: null, fort: '', go: () => aller('/debug') },
  ]
})
const todo = computed(() => {
  if (!h.value) return []
  return [
    ...reply.value.filter((r) => r.priorite === 'haute').map((r) => ({ cls: 't-coral', icone: 'mail', titre: r.titre, sous: `${r.sous_titre || ''} · ${relatif(r.date)}`, tag: 'Haute', compte: r.compte, go: () => aller('/inbox/reply', { lire: r.mail_id, el: r.id, prio: 'haute' }) })),
    ...aRelancer.value.map((w) => ({ cls: 't-sand', icone: 'hourglass_bottom', titre: w.titre, sous: `Sans réponse depuis ${w.jours} jours`, tag: 'À relancer', compte: w.compte, go: () => aller('/inbox/waiting') })),
    ...securite.value.map((a) => ({ cls: 't-coral', icone: 'shield_person', titre: a.titre, sous: expireDans(a.expire_le), tag: 'Sécurité', compte: a.compte, go: () => aller('/notifs/alerts') })),
    ...(h.value.orders || []).filter((o) => o.commande?.alerte).map((o) => ({ cls: 't-coral', icone: 'package_2', titre: o.titre, sous: o.commande.alerte, tag: 'Commande', compte: o.compte, go: () => aller('/notifs/orders') })),
    ...(h.value.a_trier ? [{ cls: 't-sand', icone: 'help', titre: `${h.value.a_trier} mail${h.value.a_trier > 1 ? 's' : ''} à trier`, sous: 'Le tri automatique hésite', tag: 'Debug', compte: '', go: () => aller('/debug') }] : []),
  ]
})
const boites = computed(() => {
  const l = (h.value?.par_boite || []).filter((b) => b.mode !== 'inactif')
  const mx = Math.max(1, ...l.map((b) => b.traites))
  return l.map((b) => ({ ...b, w: (b.traites / mx) * 100 + '%', on: etat.box === b.cle, dim: etat.box !== 'Toutes' && etat.box !== b.cle }))
})
const choisirBoite = (b) => router.push({ query: { ...route.query, box: etat.box === b.cle ? undefined : b.cle } })

// frise : événements, échéances et liens qui expirent dans les 30 jours
const VOIES = [[0, 44, 72], [54, 98, 18], [136, 124, 12], [188, 124, 64]]
const frise = computed(() => {
  if (!h.value) return []
  const m = []
  for (const e of h.value.events) m.push({ id: 'e' + e.id, d: joursDepuisAujourdhui(e.echeance || e.expire_le), label: e.titre, icone: e.categorie === 'candidature' ? 'work' : 'event', cls: 't-teal', point: 'var(--teal)', go: () => aller('/notifs/events') })
  for (const a of h.value.alerts) if (a.lien && !a.expire) m.push({ id: 'a' + a.id, d: joursDepuisAujourdhui(a.expire_le), label: 'Lien qui expire : ' + a.titre, icone: a.securite ? 'shield_person' : 'link', cls: a.securite ? 't-coral' : 't-slate', point: a.securite ? 'var(--coral)' : 'var(--slate)', go: () => aller('/notifs/alerts') })
  const offres = h.value.offers.filter((o) => !o.expire && o.sous_type !== 'social' && o.lien)
  for (const o of offres.slice(0, 3)) m.push({ id: 'o' + o.id, d: joursDepuisAujourdhui(o.expire_le), label: 'Fin : ' + (o.sous_titre || o.titre), icone: 'sell', cls: 't-teal', point: 'var(--teal)', go: () => aller('/notifs/offers') })
  const garde = m.filter((x) => x.d !== null && x.d >= 0 && x.d <= 30).sort((a, b) => a.d - b.d).slice(0, 8)
  return garde.map((x, i) => {
    const [labTop, lineTop, lineH] = VOIES[i % 4]
    return { ...x, left: (x.d / 30) * 100 + '%', labTop: labTop + 'px', lineTop: lineTop + 'px', lineH: lineH + 'px', tx: x.d / 30 > 0.75 ? 'translateX(-100%)' : 'translateX(-14px)', quand: x.d === 0 ? "aujourd'hui" : x.d === 1 ? 'demain' : `dans ${x.d} jours` }
  })
})
const N = ['Commandé', 'Expédié', 'En livraison', 'Livré']
const boiteLabel = computed(() => (etat.box === 'Toutes' ? `les ${Math.max(1, (h.value?.par_boite || []).filter((b) => b.mode !== 'inactif').length)} boîtes` : 'boîte ' + etat.box))
</script>

<template>
  <div v-if="h" class="home" :class="{ mobile: etat.mobile }">
    <div class="rangee">
      <section class="panel hero">
        <span class="muted fort petit">{{ aujourdhuiTitre() }} · {{ boiteLabel }}</span>
        <h1>{{ titre }}</h1>
        <div v-if="reply.length" class="barres" aria-hidden="true"><span v-for="p in prios" :key="p.k" :style="{ flex: p.n, background: p.barre }"></span></div>
        <div class="chips">
          <span v-for="p in prios" :key="p.k" class="tag chip" :class="p.cls">{{ p.n }} {{ p.label }}</span>
          <span v-if="relances" class="tag chip t-sand"><span class="ms" aria-hidden="true">replay</span>{{ relances }} relance{{ relances > 1 ? 's' : '' }}</span>
          <button class="btn btn-primary ouvrir" @click="aller('/inbox/reply')">Ouvrir la boîte<span class="ms" aria-hidden="true">arrow_forward</span></button>
        </div>
      </section>
      <section class="panel donut">
        <div role="img" :aria-label="`${h.sortis.pct} % des mails traités sont sortis de la boîte`" class="anneau" :style="{ background: `conic-gradient(var(--turq) 0 ${h.sortis.pct}%, var(--slate-100) 0)` }">
          <div class="anneau-in"><span class="pct">{{ h.sortis.pct }}%</span><span class="xs muted fort">sortis</span></div>
        </div>
        <div class="d-txt">
          <h2 class="muted xs-h">Boîte Gmail · 7 jours</h2>
          <p class="gros"><strong>{{ h.sortis.restent }}</strong> mails restent dans la boîte</p>
          <p class="muted petit">{{ h.sortis.convertis }} convertis en éléments ou lignes de flux<template v-if="h.sortis.prevus"> · {{ h.sortis.prevus }} sortiraient en mode réel</template></p>
        </div>
      </section>
    </div>

    <div class="kpis">
      <button v-for="k in kpis" :key="k.label" class="kpi" @click="k.go()">
        <span class="k-tete"><span class="k-ic ms" :class="k.cls" aria-hidden="true">{{ k.icone }}</span><span class="k-label ellipsis">{{ k.label }}</span><span v-if="!etat.mobile" class="ms muted chev" aria-hidden="true">chevron_right</span></span>
        <span class="k-n">{{ k.n }}</span>
        <span class="k-sous" :class="k.fort"><span v-if="k.flag" class="ms" aria-hidden="true">{{ k.flag }}</span>{{ k.sous }}</span>
      </button>
    </div>

    <div class="rangee">
      <section class="panel todo">
        <h2>À faire maintenant<span class="count t-coral">{{ todo.length }}</span></h2>
        <button v-for="(t, i) in todo" :key="i" class="t-ligne" @click="t.go()">
          <span class="t-ic ms" :class="t.cls" aria-hidden="true">{{ t.icone }}</span>
          <span class="t-txt"><span class="fort ellipsis">{{ t.titre }}</span><span class="muted petit ellipsis"><span v-if="etat.mobile" class="t-tagm">{{ t.tag }} · </span>{{ t.sous }}</span></span>
          <span v-if="!etat.mobile" class="tag" :class="t.cls">{{ t.tag }}</span>
          <span v-if="t.compte && !etat.mobile" class="tag tag-acct">{{ t.compte }}</span>
          <span class="ms muted" aria-hidden="true">chevron_right</span>
        </button>
        <p v-if="!todo.length" class="rien muted">Rien d'urgent.</p>
      </section>
      <section class="panel comptes">
        <h2>Par boîte</h2>
        <div class="c-liste">
          <button v-for="b in boites" :key="b.cle" :aria-pressed="b.on" class="c-btn" :class="{ on: b.on, dim: b.dim }" @click="choisirBoite(b)">
            <span class="c-tete"><strong>{{ b.cle }}</strong>
              <span v-if="b.erreur" class="etat ko"><span class="p"></span>erreur</span>
              <span v-else class="etat"><span class="p"></span>{{ b.mode === 'reel' ? 'connectée' : 'simulation' }}</span></span>
            <span class="c-stats">
              <span><span class="c-n" :class="{ rouge: b.reponses }">{{ b.reponses }}</span><span class="xs muted">à répondre</span></span>
              <span><span class="c-n">{{ b.notifs }}</span><span class="xs muted">notifs non lues</span></span>
              <span><span class="c-n">{{ b.traites }}</span><span class="xs muted">traités (7 j)</span></span>
            </span>
            <span class="c-barre" aria-hidden="true"><span :style="{ width: b.w }"></span></span>
          </button>
        </div>
      </section>
    </div>

    <section class="panel">
      <h2 class="tl-h">Les 30 prochains jours</h2>
      <p class="muted petit tl-p">Événements, échéances et liens qui expirent.</p>
      <template v-if="!etat.mobile">
        <div class="frise">
          <div class="axe" aria-hidden="true"></div><div class="origine" aria-hidden="true"></div>
          <div v-for="m in frise" :key="m.id" class="jalon" :style="{ left: m.left }">
            <span class="trait" :style="{ top: m.lineTop, height: m.lineH }" aria-hidden="true"></span>
            <span class="pt" :style="{ background: m.point }" aria-hidden="true"></span>
            <button class="etiq" :style="{ top: m.labTop, transform: m.tx }" @click="m.go()">
              <span class="e-ic ms" :class="m.cls" aria-hidden="true">{{ m.icone }}</span>
              <span class="e-txt"><span class="fort petit e-lab">{{ m.label }}</span><span class="xs muted">{{ m.quand }}</span></span>
            </button>
          </div>
        </div>
        <div class="graduations" aria-hidden="true"><span class="g0">aujourd'hui</span><span class="g1">+1 sem.</span><span class="g2">+2 sem.</span><span class="g3">+3 sem.</span><span class="g4">+30 j</span></div>
      </template>
      <div v-else class="frise-m">
        <button v-for="m in frise" :key="m.id" class="fm" @click="m.go()">
          <span class="fm-j"><span class="fm-n">{{ m.d }}</span><span class="fm-u muted">jours</span></span>
          <span class="e-ic ms" :class="m.cls" aria-hidden="true">{{ m.icone }}</span>
          <span class="fort ellipsis">{{ m.label }}</span>
        </button>
      </div>
      <p v-if="!frise.length" class="rien muted">Rien de prévu dans les 30 jours.</p>
    </section>

    <section v-if="actives.length" class="panel">
      <h2>Commandes en cours</h2>
      <div class="cmds">
        <button v-for="o in actives" :key="o.id" class="cmd" @click="aller('/notifs/orders')">
          <span class="cmd-t"><span class="ms" aria-hidden="true">package_2</span><strong class="ellipsis">{{ o.titre }}</strong></span>
          <span role="img" :aria-label="`Étape ${o.commande.etape} sur 4 : ${N[o.commande.etape - 1]}`" class="segs"><span v-for="(n, i) in N" :key="n" :class="{ on: i < o.commande.etape }"></span></span>
          <span class="cmd-b"><strong>{{ N[o.commande.etape - 1] }}</strong><span class="muted">{{ court(o.commande.dates[o.commande.etape] || o.date) }}</span>
            <span v-if="o.commande.alerte" class="tag t-coral al"><span class="ms" aria-hidden="true">error</span>{{ o.commande.alerte }}</span></span>
        </button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.home{display:flex;flex-direction:column;gap:16px}
.home.mobile{gap:12px}
.rangee{display:flex;flex-wrap:wrap;gap:16px;align-items:flex-start}
.mobile .rangee{display:contents}
.mobile .hero,.mobile .donut,.mobile .todo,.mobile .comptes{flex:none}
.petit{font-size:var(--fs-sm)}.xs{font-size:var(--fs-xs)}.fort{font-weight:700}
.hero{flex:2 1 440px;padding:28px 28px 24px;display:flex;flex-direction:column;gap:18px}
.mobile .hero{order:1;padding:20px 18px 18px}
.hero h1{font-size:34px;font-weight:800;line-height:1.15;letter-spacing:-.015em;text-wrap:balance}
.mobile .hero h1{font-size:26px}
.barres{display:flex;gap:4px;height:14px}
.barres span{border-radius:var(--r-pill)}
.chips{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.chip{height:28px;padding:0 12px;font-size:var(--fs-sm)}
.ouvrir{margin-left:auto;height:44px;padding:0 18px;gap:8px}
.ouvrir .ms{font-size:20px}
.mobile .ouvrir{width:100%}
.donut{flex:1 1 280px;display:flex;align-items:center;gap:20px}
.mobile .donut{order:6}
.anneau{width:124px;height:124px;flex:none;border-radius:50%;display:grid;place-items:center}
.anneau-in{width:94px;height:94px;border-radius:50%;background:var(--surface);display:flex;flex-direction:column;align-items:center;justify-content:center;line-height:1.1}
.mobile .anneau{width:96px;height:96px}.mobile .anneau-in{width:72px;height:72px}
.pct{font-size:var(--fs-3xl);font-weight:800}
.d-txt{min-width:0;display:flex;flex-direction:column;gap:6px}
.xs-h{font-size:var(--fs-sm);font-weight:800;margin:0}
.gros{font-size:var(--fs-lg);line-height:1.3}
.gros strong{font-size:var(--fs-2xl);font-weight:800}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}
.mobile .kpis{order:3;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.kpi{min-width:0;display:flex;flex-direction:column;align-items:flex-start;gap:10px;padding:18px;border:1px solid var(--line);border-radius:var(--r-lg);background:var(--surface);box-shadow:var(--sh-sm);text-align:left;cursor:pointer;transition:box-shadow var(--dur-fast) var(--ease)}
.kpi:hover{box-shadow:var(--sh-md)}
.mobile .kpi{padding:14px;gap:8px}
.k-tete{display:flex;align-items:center;gap:8px;width:100%}
.k-ic{width:36px;height:36px;flex:none;border-radius:var(--r-md);display:grid;place-items:center;font-size:20px}
.mobile .k-ic{width:28px;height:28px}
.k-label{font-size:var(--fs-sm);font-weight:800;color:var(--slate-700)}
.chev{margin-left:auto;font-size:18px}
.k-n{font-size:var(--fs-4xl);font-weight:800;line-height:1}
.mobile .k-n{font-size:30px}
.k-sous{display:inline-flex;align-items:center;gap:4px;font-size:var(--fs-sm);font-weight:700;color:var(--muted)}
.mobile .k-sous{font-size:12px}
.k-sous .ms{font-size:15px}
.k-sous.sand{color:var(--sand-700)}.k-sous.coral{color:var(--coral-700)}.k-sous.turq{color:var(--turq-700)}
.todo{flex:3 1 420px;padding:22px 22px 14px}
.mobile .todo{order:2;padding:18px 14px 8px}
.todo h2{display:flex;align-items:center;gap:10px;margin-bottom:12px}
.todo .count{min-width:24px;height:22px;padding:0 7px}
.t-ligne{width:100%;display:flex;align-items:center;gap:12px;min-height:56px;padding:8px 6px;border:0;border-top:1px solid var(--slate-50);background:transparent;text-align:left;cursor:pointer;border-radius:var(--r-sm)}
.t-ligne:hover{background:var(--slate-50)}
.t-ic{width:36px;height:36px;flex:none;border-radius:var(--r-md);display:grid;place-items:center;font-size:20px}
.t-txt{flex:1;min-width:0;display:flex;flex-direction:column}
.t-tagm{font-weight:800}
.rien{padding:24px 0;text-align:center}
.comptes{flex:2 1 300px}
.mobile .comptes{order:7}
.c-liste{display:flex;flex-direction:column;gap:10px}
.c-btn{display:flex;flex-direction:column;gap:10px;padding:12px 14px;border:1px solid var(--line);border-radius:var(--r-md);background:var(--surface);text-align:left;cursor:pointer;transition:opacity var(--dur-fast) var(--ease)}
.c-btn.on{border-color:var(--slate);background:var(--slate-50)}
.c-btn.dim{opacity:.5}
.c-tete{display:flex;align-items:center;gap:8px;font-size:var(--fs-lg)}
.etat{display:inline-flex;align-items:center;gap:4px;font-size:var(--fs-xs);font-weight:700;color:var(--turq-700)}
.etat .p{width:7px;height:7px;border-radius:50%;background:var(--turq)}
.etat.ko{color:var(--coral-700)}.etat.ko .p{background:var(--coral)}
.c-stats{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;width:100%}
.c-stats > span{display:flex;flex-direction:column}
.c-n{font-size:var(--fs-2xl);font-weight:800;line-height:1.1}
.c-n.rouge{color:var(--coral-700)}
.c-barre{display:block;width:100%;height:4px;border-radius:4px;background:var(--slate-100);overflow:hidden}
.c-barre span{display:block;height:100%;background:var(--teal);border-radius:4px}
.mobile .panel:not(.hero):not(.todo):not(.donut):not(.comptes){order:4}
.tl-h{margin-bottom:4px}.tl-p{margin-bottom:8px}
.frise{position:relative;height:236px;margin:0 8px}
.axe{position:absolute;left:0;right:0;top:116px;height:4px;border-radius:4px;background:linear-gradient(90deg,var(--slate),var(--slate-100) 30%)}
.origine{position:absolute;left:0;top:110px;width:16px;height:16px;border-radius:50%;background:var(--surface);border:4px solid var(--slate);transform:translateX(-50%)}
.jalon{position:absolute;top:0;bottom:0;width:0}
.trait{position:absolute;left:-1px;width:2px;background:var(--line-strong)}
.jalon .pt{position:absolute;left:-6px;top:112px;width:12px;height:12px;border-radius:50%;box-shadow:0 0 0 3px var(--surface)}
.etiq{position:absolute;left:0;display:flex;align-items:center;gap:8px;height:44px;max-width:260px;padding:0 12px 0 6px;border:1px solid var(--line);border-radius:var(--r-md);background:var(--surface);box-shadow:var(--sh-sm);white-space:nowrap;cursor:pointer}
.etiq:hover{box-shadow:var(--sh-md)}
.e-ic{width:30px;height:30px;flex:none;border-radius:var(--r-sm);display:grid;place-items:center;font-size:18px}
.e-txt{display:flex;flex-direction:column;align-items:flex-start;line-height:1.2;min-width:0}
.e-lab{max-width:200px;overflow:hidden;text-overflow:ellipsis}
.graduations{position:relative;height:18px;margin:0 8px;font-size:var(--fs-xs);font-weight:700;color:var(--muted)}
.graduations span{position:absolute}
.g0{left:0}.g1{left:23.3%;transform:translateX(-50%)}.g2{left:46.7%;transform:translateX(-50%)}.g3{left:70%;transform:translateX(-50%)}.g4{right:0}
.frise-m{display:flex;flex-direction:column;margin-top:6px}
.fm{display:flex;align-items:center;gap:12px;min-height:52px;padding:6px 0;border:0;border-top:1px solid var(--slate-50);background:transparent;text-align:left;cursor:pointer}
.fm-j{width:52px;flex:none;display:flex;flex-direction:column;align-items:center;line-height:1}
.fm-n{font-size:var(--fs-2xl);font-weight:800}
.fm-u{font-size:11px;font-weight:700}
.cmds{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}
.cmd{display:flex;flex-direction:column;gap:10px;padding:14px;border:1px solid var(--line);border-radius:var(--r-md);background:var(--slate-50);text-align:left;cursor:pointer;min-width:0}
.cmd:hover{background:var(--slate-100)}
.cmd-t{display:flex;align-items:center;gap:8px;width:100%;min-width:0}
.cmd-t .ms{font-size:20px;color:var(--slate)}
.segs{display:flex;gap:4px;width:100%}
.segs span{flex:1;height:6px;border-radius:6px;background:var(--slate-100)}
.segs span.on{background:var(--turq)}
.cmd-b{display:flex;align-items:center;gap:8px;width:100%;font-size:var(--fs-sm)}
.al{margin-left:auto;height:22px;padding:0 8px;font-size:11px}
</style>
