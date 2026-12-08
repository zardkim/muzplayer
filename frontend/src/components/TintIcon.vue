<script setup lang="ts">
import { computed, type Component } from 'vue'

// An icon in its own colour: on a soft tile of that colour (box), or bare. Mixed with the theme's
// ink and background, so it reads in every theme: darker on the light ones, lighter on the dark ones.
const props = withDefaults(defineProps<{ icon: Component; tint: string; size?: number; box?: number; stroke?: number }>(), {
  size: 18,
  box: 0, // 0: the icon alone
  stroke: 1.7,
})
const style = computed(() => ({
  color: `color-mix(in oklab, ${props.tint} 78%, var(--color-ink))`,
  ...(props.box
    ? { width: `${props.box}px`, height: `${props.box}px`, background: `color-mix(in oklab, ${props.tint} 18%, var(--color-bg))` }
    : {}),
}))
</script>

<template>
  <span class="inline-grid flex-none place-items-center" :class="box ? 'rounded-lg' : ''" :style="style" aria-hidden="true">
    <component :is="icon" :size="size" :stroke-width="stroke" />
  </span>
</template>
