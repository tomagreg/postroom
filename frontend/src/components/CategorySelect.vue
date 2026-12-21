<script setup>
import { useCategories } from '../composables/categories.js'
const props = defineProps({ modelValue: String, label: { type: String, default: 'Catégorie' }, regles: Boolean })
defineEmits(['update:modelValue'])
const { groupes } = useCategories({ regles: props.regles })
</script>
<template>
  <select class="field" :aria-label="label" :value="modelValue" @change="$emit('update:modelValue', $event.target.value)">
    <optgroup v-for="g in groupes" :key="g.g" :label="g.g">
      <option v-for="o in g.o" :key="o.cle" :value="o.cle">{{ o.nom }}</option>
    </optgroup>
  </select>
</template>
