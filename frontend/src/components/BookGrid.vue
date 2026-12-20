<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { Check } from '@lucide/vue'
import { longDuration } from '../format'
import type { Book } from '../types'
import BookCover from './BookCover.vue'

// Audiobooks as covers (a grid, or a row that scrolls) or as a list (`list`: a small cover, the
// title, author and narrator, how far along). A finished book has a check on its cover.
defineProps<{ books: Book[]; row?: boolean; list?: boolean }>()
const { t } = useI18n()

const left = (b: Book) => (b.progress ? Math.max(0, b.duration - b.progress.position) : b.duration)
const pct = (b: Book) => (b.progress && b.duration ? Math.min(100, (b.progress.position / b.duration) * 100) : 0)
const done = (b: Book) => !!b.progress?.finished
const listening = (b: Book) => !!b.progress && !b.progress.finished && b.progress.position > 0
</script>

<template>
  <ul v-if="list" class="-mx-2 flex flex-col">
    <li v-for="b in books" :key="b.id">
      <RouterLink :to="{ name: 'book', params: { id: b.id } }" class="flex items-center gap-3.5 rounded-xl px-2 py-2 hover:bg-surface">
        <BookCover :book-id="b.id" :has-cover="b.has_cover" :version="b.cover_v" rounded="rounded-md" class="w-12 flex-none" :class="done(b) ? 'opacity-60' : ''">
          <span v-if="done(b)" class="absolute right-0.5 top-0.5 grid size-4 place-items-center rounded-full bg-ink text-on-ink">
            <Check :size="11" :stroke-width="3" />
          </span>
        </BookCover>
        <span class="flex min-w-0 flex-1 flex-col gap-0.5">
          <span class="truncate text-[15px]">{{ b.title }}</span>
          <span class="truncate text-[13px] font-light text-muted">
            {{ b.authors || t('books.unknownAuthor') }}<template v-if="b.narrators"> · {{ t('books.narratedBy', { name: b.narrators }) }}</template>
          </span>
          <span v-if="b.series" class="truncate text-[12px] font-light text-subtle">{{ b.series_seq ? t('books.seriesSeq', { name: b.series, n: b.series_seq }) : b.series }}</span>
        </span>
        <span class="flex w-24 flex-none flex-col items-end gap-1 text-[12px] font-light text-muted sm:w-32">
          <span v-if="done(b)" class="flex items-center gap-1 font-medium text-accent"><Check :size="13" :stroke-width="2.4" />{{ t('books.finished') }}</span>
          <template v-else-if="listening(b)">
            <span>{{ t('books.left', { time: longDuration(left(b)) }) }}</span>
            <span class="h-1 w-full overflow-hidden rounded-full bg-line"><span class="block h-full bg-accent" :style="{ width: `${pct(b)}%` }" /></span>
          </template>
          <span v-else>{{ longDuration(b.duration) }}</span>
        </span>
      </RouterLink>
    </li>
  </ul>
  <div
    v-else
    :class="
      row
        ? '-mr-5 flex gap-3 overflow-x-auto pb-2 pr-5 [scrollbar-width:none] md:mr-0 md:pr-0'
        : 'grid grid-cols-2 gap-x-3 gap-y-6 sm:grid-cols-[repeat(auto-fill,minmax(150px,1fr))] sm:gap-x-5'
    "
  >
    <RouterLink
      v-for="b in books"
      :key="b.id"
      :to="{ name: 'book', params: { id: b.id } }"
      class="flex min-w-0 flex-col gap-2"
      :class="row ? 'w-[124px] flex-none sm:w-36' : ''"
    >
      <BookCover :book-id="b.id" :has-cover="b.has_cover" :version="b.cover_v">
        <span v-if="listening(b)" class="absolute inset-x-0 bottom-0 h-1 bg-black/20">
          <span class="block h-full bg-accent" :style="{ width: `${pct(b)}%` }" />
        </span>
        <span v-if="done(b)" class="absolute right-1.5 top-1.5 flex items-center gap-1 rounded-full bg-black/75 py-0.5 pl-1.5 pr-2 text-[11px] font-semibold text-white shadow backdrop-blur-sm">
          <Check :size="12" :stroke-width="3" />{{ t('books.finished') }}
        </span>
      </BookCover>
      <span class="flex min-w-0 flex-col">
        <span class="line-clamp-2 text-[15px] leading-snug">{{ b.title }}</span>
        <span class="truncate text-[13px] font-light text-muted">{{ b.authors || t('books.unknownAuthor') }}</span>
        <span class="truncate text-[12px] font-light text-subtle">
          <template v-if="done(b)">{{ t('books.finished') }}</template>
          <template v-else-if="b.progress">{{ t('books.left', { time: longDuration(left(b)) }) }}</template>
          <template v-else>{{ longDuration(b.duration) }}</template>
        </span>
      </span>
    </RouterLink>
  </div>
</template>
