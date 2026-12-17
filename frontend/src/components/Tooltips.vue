<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref } from 'vue'

// The tooltip of every button, icon and menu on the page, in one place (App.vue has it once): what an
// element says in `data-tip`, else its `title`, else its `aria-label`; a text too long for its place
// shows in full. With a mouse after a moment (at once when going from one to the next), with the
// keyboard on focus. Not by touch: holding something there opens its menu. The browser's own
// tooltip is kept from showing beside it: the title is put away meanwhile.
const TARGET = 'button, a, summary, select, label, input, [role="button"], [role="img"], [title], [data-tip]'
const text = ref('')
const spot = ref({ left: 0, top: 0 })
const box = ref<HTMLElement | null>(null)
let at: HTMLElement | null = null
let title: string | null = null
let timer: number | undefined
let hiddenAt = 0

function cut(el: HTMLElement): boolean {
  return [el, ...el.querySelectorAll<HTMLElement>('.truncate')].some((x) => x.scrollWidth > x.clientWidth + 1 && getComputedStyle(x).textOverflow === 'ellipsis')
}
function tipOf(el: HTMLElement): string {
  const said = el.dataset.tip || title || el.getAttribute('aria-label') || ''
  const shown = el.innerText?.replace(/\s+/g, ' ').trim() ?? ''
  if (said && said !== shown) return said
  return cut(el) ? shown : ''
}
/** The innermost element with something to say, from the one under the pointer up. */
function find(from: EventTarget | null): HTMLElement | null {
  let el = from instanceof Element ? from.closest<HTMLElement>(TARGET) : null
  for (let i = 0; el && i < 4; i++) {
    if (el.dataset.tip || el.title || el.getAttribute('aria-label') || cut(el)) return el
    el = el.parentElement?.closest<HTMLElement>(TARGET) ?? null
  }
  return null
}

function leave() {
  clearTimeout(timer)
  if (at && title !== null && !at.title) at.title = title // (unless the page gave it another one)
  if (text.value) hiddenAt = performance.now()
  at = title = null
  text.value = ''
}
function enter(el: HTMLElement | null, now = false) {
  if (el === at) return
  leave()
  if (!el) return
  at = el
  if (el.title) {
    title = el.title
    el.removeAttribute('title')
  }
  timer = window.setTimeout(show, now || performance.now() - hiddenAt < 300 ? 60 : 450)
}
async function show() {
  if (!at?.isConnected) return leave()
  const tip = tipOf(at)
  if (!tip) return
  text.value = tip
  spot.value = { left: -999, top: -999 }
  await nextTick()
  if (!at || !box.value) return
  const r = at.getBoundingClientRect()
  const b = box.value.getBoundingClientRect()
  const left = Math.min(window.innerWidth - b.width - 8, Math.max(8, r.left + r.width / 2 - b.width / 2))
  const under = r.bottom + 8 + b.height < window.innerHeight
  spot.value = { left, top: under ? r.bottom + 8 : Math.max(8, r.top - b.height - 8) }
}

const over = (e: PointerEvent) => e.pointerType !== 'touch' && enter(find(e.target))
const out = (e: PointerEvent) => !e.relatedTarget && leave()
const focus = (e: FocusEvent) => {
  if ((e.target as Element | null)?.matches?.(':focus-visible') && !(e.target as Element).matches('input, textarea')) enter(find(e.target), true)
}
const key = (e: KeyboardEvent) => e.key === 'Escape' && leave()
const events: [string, (e: never) => unknown][] = [
  ['pointerover', over], ['pointerout', out], ['focusin', focus], ['focusout', leave],
  ['pointerdown', leave], ['keydown', key], ['scroll', leave], ['wheel', leave],
]
onMounted(() => {
  for (const [type, fn] of events) document.addEventListener(type, fn as EventListener, { capture: true, passive: true })
})
onUnmounted(() => {
  for (const [type, fn] of events) document.removeEventListener(type, fn as EventListener, { capture: true })
  leave()
})
</script>

<template>
  <div
    v-if="text"
    ref="box"
    class="pointer-events-none fixed z-[100] w-max max-w-[280px] whitespace-pre-line break-keep rounded-lg bg-[#1c1c1f] px-2.5 py-1.5 text-[12.5px] leading-snug text-white shadow-[0_4px_16px_rgba(0,0,0,0.28)] ring-1 ring-white/15 [overflow-wrap:anywhere]"
    :style="{ left: `${spot.left}px`, top: `${spot.top}px` }"
    aria-hidden="true"
  >{{ text }}</div>
</template>
