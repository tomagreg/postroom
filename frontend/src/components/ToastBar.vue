<script setup>
import { etat, fermerToast } from '../store.js'
async function annuler() {
  const t = etat.toast
  fermerToast()
  if (t?.annuler) await t.annuler()
}
</script>

<template>
  <div v-if="etat.toast" :key="etat.toast.id" role="status" class="toast" :class="{ mobile: etat.mobile }">
    <span class="ms" :class="{ err: etat.toast.erreur }" aria-hidden="true">{{ etat.toast.icone }}</span>
    <span class="texte">{{ etat.toast.texte }}</span>
    <button v-if="etat.toast.annuler" class="annuler" @click="annuler">Annuler</button>
    <button v-else class="annuler ms" aria-label="Fermer" @click="fermerToast">close</button>
    <span class="barre" aria-hidden="true"></span>
  </div>
</template>

<style scoped>
.toast{position:absolute;left:50%;bottom:28px;transform:translateX(-50%);display:flex;align-items:center;gap:14px;min-height:48px;max-width:calc(100% - 24px);padding:4px 6px 4px 18px;background:var(--ink);color:#fff;border-radius:var(--r-md);box-shadow:var(--sh-lg);overflow:hidden;animation:pr-rise var(--dur-base) var(--ease);z-index:30}
.toast.mobile{bottom:96px}
.ms{font-size:20px;color:var(--turq)}
.ms.err{color:var(--coral)}
.texte{font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.annuler{height:40px;padding:0 14px;border:0;border-radius:var(--r-sm);background:rgba(255,255,255,.1);color:var(--turq);font-weight:800;cursor:pointer}
.annuler:hover{background:rgba(255,255,255,.18)}
.annuler.ms{width:40px;padding:0;font-size:18px;color:#fff}
.barre{position:absolute;left:0;right:0;bottom:0;height:3px;background:var(--turq);transform-origin:left;animation:pr-shrink 8s linear forwards}
</style>
