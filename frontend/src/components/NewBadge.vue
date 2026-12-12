<script setup lang="ts">
import { computed } from 'vue'
import { isNew } from '../format'

// "NEW" on an album, chart or theme added in the last week, in the theme's own accent colour.
// An album made lately from songs that were already here (`added`: its first song's) had its tags
// changed: "UPDATED", quieter.
const props = defineProps<{ created?: string | null; added?: string | null }>()
const updated = computed(() => !!props.added && isNew(props.created) && !isNew(props.added))
</script>

<template>
  <span v-if="updated" class="flex-none rounded border border-line-strong px-1 text-[10px] font-bold leading-[14px] tracking-wide text-muted">UPDATED</span>
  <span
    v-else-if="isNew(created)"
    class="flex-none rounded bg-new px-1 text-[10px] font-bold leading-[16px] tracking-wide text-on-new"
  >NEW</span>
</template>
