<script setup>
const P = {
  haute: { label: 'Haute', cls: 't-coral', point: 'var(--coral)', anneau: 'var(--coral)' },
  normale: { label: 'Normale', cls: 't-teal', point: 'var(--teal)', anneau: 'var(--teal)' },
  basse: { label: 'Basse', cls: 't-slate7', point: 'transparent', anneau: 'var(--slate)' },
}
const props = defineProps({ p: { type: String, default: 'normale' } })
const v = () => P[props.p] || P.normale
</script>
<template>
  <span class="tag" :class="v().cls"><span class="point" :style="{ background: v().point, borderColor: v().anneau }" aria-hidden="true"></span>{{ v().label }}</span>
</template>
<style scoped>.point{width:8px;height:8px;border-radius:50%;border:2px solid;flex:none}</style>
