<script setup>
defineProps({ titre: String, sousTitre: String, icone: { type: String, default: 'inbox' }, zero: Boolean })
</script>
<template>
  <div class="vide">
    <div class="cercle"><span class="halo" :class="{ zero }" aria-hidden="true"></span><span class="ms icone" :class="zero ? 't-turq' : 't-slate'" aria-hidden="true">{{ icone }}</span></div>
    <p class="titre">{{ titre }}</p>
    <p class="muted sous">{{ sousTitre }}</p>
  </div>
</template>
<style scoped>
.vide{display:flex;flex-direction:column;align-items:center;text-align:center;gap:10px;padding:72px 16px 40px}
.cercle{position:relative;width:120px;height:120px;display:grid;place-items:center;margin-bottom:10px}
.halo{position:absolute;inset:0;border-radius:50%;background:var(--slate-50);animation:pr-halo var(--dur-ambient) var(--ease) infinite}
.halo.zero{background:var(--turq-100)}
.icone{position:relative;width:84px;height:84px;border-radius:50%;display:grid;place-items:center;font-size:40px}
.titre{font-size:var(--fs-2xl);font-weight:800}
.sous{max-width:360px;text-wrap:pretty}
</style>
