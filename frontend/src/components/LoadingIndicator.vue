<script setup lang="ts">
import { useI18n } from 'vue-i18n'

// What is shown wherever something is being fetched or made: a record turning with notes rising from
// it, and a line saying what is going on (`label`, else "Loading…"). `page`: in place of a page's or a
// list's content; `block` (default): a part of a page or a sheet; `inline`: small bars moving beside
// the words, inside a button or a line of text (in the text's own colour); `bars`: those bars alone,
// over a cover or a tile. It fades in a moment late, so what comes at once doesn't flicker.
withDefaults(defineProps<{ label?: string; size?: 'page' | 'block' | 'inline' | 'bars' }>(), { size: 'block' })
const { t } = useI18n()
</script>

<template>
  <span v-if="size === 'inline' || size === 'bars'" role="status" class="inline-flex items-center justify-center gap-2">
    <span class="bars" aria-hidden="true"><i /><i /><i /><i /></span>
    <span :class="size === 'bars' ? 'sr-only' : ''">{{ label ?? t('common.loading') }}</span>
  </span>
  <div v-else role="status" class="late flex flex-col items-center justify-center text-center text-muted" :class="size === 'page' ? 'gap-4 py-16 text-[15px]' : 'gap-2.5 py-5 text-[14px]'">
    <svg viewBox="0 0 120 120" aria-hidden="true" class="overflow-visible" :class="size === 'page' ? 'size-28' : 'size-16'">
      <g class="record">
        <circle cx="60" cy="66" r="46" fill="#1b1b1f" stroke="var(--color-line-strong)" stroke-width="1.5" />
        <g fill="none" stroke="#fff" stroke-opacity="0.16"><circle cx="60" cy="66" r="39" /><circle cx="60" cy="66" r="32" /><circle cx="60" cy="66" r="25" /></g>
        <!-- the light on the grooves: what shows that it turns -->
        <g fill="none" stroke="#fff" stroke-opacity="0.5" stroke-width="3" stroke-linecap="round">
          <path d="M60 30 A36 36 0 0 1 88 43.4" /><path d="M60 102 A36 36 0 0 1 32 88.6" />
        </g>
        <circle cx="60" cy="66" r="16" fill="var(--color-accent)" />
        <path d="M50 66 A10 10 0 0 1 60 56" fill="none" stroke="#fff" stroke-opacity="0.75" stroke-width="2.5" stroke-linecap="round" />
        <circle cx="60" cy="66" r="3" fill="#fff" />
      </g>
      <g fill="#FF2D95">
        <path class="note" d="M96 34 a5.5 4.2 -20 1 1 -2.6 -3.6 V10 l13 -3 v5 l-10.4 2.4 Z" />
        <path class="note second" d="M24 32 a5 3.8 -20 1 1 -2.4 -3.2 V10 h2.4 c1 5 6 5 5 11 c-1 -3 -3 -4 -5 -4.4 Z" />
      </g>
    </svg>
    <span>{{ label ?? t('common.loading') }}</span>
  </div>
</template>

<style scoped>
.late {
  animation: appear 200ms ease 120ms both;
}
.record {
  transform-origin: 60px 66px;
  animation: turn 1.8s linear infinite;
}
.note {
  transform-box: fill-box;
  transform-origin: center;
  animation: float 1.8s ease-in-out infinite;
}
.second {
  animation-delay: -0.9s;
}
.bars {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  height: 1em;
}
.bars i {
  width: 3px;
  height: 100%;
  border-radius: 2px;
  background: currentColor;
  animation: bar 0.9s ease-in-out infinite;
}
.bars i:nth-child(2) { animation-delay: -0.65s; }
.bars i:nth-child(3) { animation-delay: -0.3s; }
.bars i:nth-child(4) { animation-delay: -0.8s; }
@keyframes appear {
  from { opacity: 0; }
}
@keyframes turn {
  to { transform: rotate(360deg); }
}
@keyframes float {
  0% { opacity: 0; transform: translateY(12px) rotate(-8deg); }
  40% { opacity: 1; }
  100% { opacity: 0; transform: translateY(-12px) rotate(10deg); }
}
@keyframes bar {
  0%, 100% { transform: scaleY(0.3); }
  50% { transform: scaleY(1); }
}
/* nothing turns or rises for those who asked for less motion: it only breathes */
@media (prefers-reduced-motion: reduce) {
  .record, .note { animation: none; }
  .bars i { animation-name: breathe; animation-delay: 0s; }
  .late svg { animation: breathe 2s ease-in-out infinite; }
}
@keyframes breathe {
  50% { opacity: 0.45; }
}
</style>
