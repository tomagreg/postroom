<script setup>
import { computed } from 'vue'
import { court } from '../format.js'
const N = ['Commandé', 'Expédié', 'En livraison', 'Livré']
const props = defineProps({ etape: { type: Number, default: 1 }, dates: { type: Object, default: () => ({}) } })
const etapes = computed(() => N.map((nom, i) => {
  const k = i + 1
  return { nom, date: props.dates[k] ? court(props.dates[k]) : '—', fait: k < props.etape, cur: k === props.etape }
}))
const rempli = computed(() => ((props.etape - 1) / 3) * 75 + '%')
</script>
<template>
  <div role="img" :aria-label="`Étape ${etape} sur 4 : ${N[etape - 1]}`" class="prog">
    <div class="rail"></div>
    <div class="plein" :style="{ width: rempli }"></div>
    <div class="etapes">
      <div v-for="s in etapes" :key="s.nom" class="etape" :class="{ on: s.fait || s.cur, cur: s.cur }">
        <span class="zone"><span class="point"></span></span>
        <span class="nom">{{ s.nom }}<br><span class="d">{{ s.date }}</span></span>
      </div>
    </div>
  </div>
</template>
<style scoped>
.prog{position:relative;margin-right:56px}
.rail,.plein{position:absolute;left:12.5%;top:7px;height:4px;border-radius:4px}
.rail{right:12.5%;background:var(--slate-100)}
.plein{background:var(--turq);transition:width var(--dur-slow) var(--ease)}
.etapes{position:relative;display:flex}
.etape{flex:1;display:flex;flex-direction:column;align-items:center;gap:6px;text-align:center}
.zone{height:18px;display:grid;place-items:center}
.point{width:14px;height:14px;border-radius:50%;background:var(--surface);border:2px solid var(--line-strong)}
.on .point{background:var(--turq);border-color:var(--turq)}
.cur .point{width:18px;height:18px;box-shadow:0 0 0 5px var(--turq-100)}
.nom{font-size:var(--fs-xs);line-height:1.25;font-weight:600;color:var(--muted)}
.on .nom{color:var(--slate-700)}
.cur .nom{font-weight:800;color:var(--ink)}
.d{font-weight:600;color:var(--muted)}
@media (max-width:759px){.prog{margin-right:0}}
</style>
