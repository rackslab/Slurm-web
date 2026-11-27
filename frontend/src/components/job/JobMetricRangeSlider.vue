<!--
  Copyright (c) 2026 Rackslab

  This file is part of Slurm-web.

  SPDX-License-Identifier: MIT
-->

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  formatJobMetricClock,
  formatJobMetricElapsed,
  jobMetricSpansDays
} from '@/composables/JobMetricTime'

/* Slider with two handles to select a time range within the job time range.
 * Handles positions are offsets in seconds from the job start. Bounds of time range
 * are timestamps in seconds, undefined bounds select the job start and end so that
 * the range follows running jobs. Bounds are updated when handles are released, to
 * avoid querying metrics again at every step. */
const { jobStart, jobEnd } = defineProps<{
  jobStart: number
  jobEnd: number
}>()

const start = defineModel<number | undefined>('start')
const end = defineModel<number | undefined>('end')
/* Times are displayed either as absolute date and time or as relative time
 * elapsed since the job start. */
const relative = defineModel<boolean>('relative', { required: true })

const duration = computed(() => Math.max(jobEnd - jobStart, 1))

/* Step of handles in seconds, adapted to the job duration */
const step = computed(() => {
  if (duration.value <= 3600) return 15
  if (duration.value <= 86400) return 60
  return 300
})

function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), max)
}

/* Positions of handles, updated while dragging and set again from the model */
const startOffset = ref(0)
const endOffset = ref(0)

function syncOffsets() {
  startOffset.value = clamp((start.value ?? jobStart) - jobStart, 0, duration.value)
  endOffset.value = clamp((end.value ?? jobEnd) - jobStart, 0, duration.value)
}
watch(() => [start.value, end.value, jobStart, jobEnd], syncOffsets, { immediate: true })

/* Move a handle while dragging, keeping handles at least one step apart */
function moveStart(input: HTMLInputElement) {
  startOffset.value = clamp(Number(input.value), 0, endOffset.value - step.value)
  input.value = startOffset.value.toString()
}

function moveEnd(input: HTMLInputElement) {
  endOffset.value = clamp(Number(input.value), startOffset.value + step.value, duration.value)
  input.value = endOffset.value.toString()
}

/* Update bounds when handles are released. Bounds on job start and end are
 * represented by undefined. */
function commit() {
  start.value = startOffset.value <= 0 ? undefined : jobStart + startOffset.value
  end.value = endOffset.value >= duration.value ? undefined : jobStart + endOffset.value
}

/* Handle being moved, with its time displayed over it. A handle is active while
 * it is dragged with the pointer or while it has keyboard focus. */
type Handle = 'start' | 'end'
const active = ref<Handle | null>(null)

function grab(handle: Handle) {
  active.value = handle
  window.addEventListener('pointerup', release, { once: true })
}

function release() {
  active.value = null
}

/* Times with seconds for jobs shorter than an hour, with date for jobs spanning
 * over multiple days. */
const precision = computed(() => (duration.value < 3600 ? 'second' : 'minute'))
const withDate = computed(() => jobMetricSpansDays(jobStart, jobEnd))

function formatTime(offset: number): string {
  if (relative.value) return formatJobMetricElapsed(offset, precision.value)
  return formatJobMetricClock(jobStart + offset, precision.value, withDate.value)
}

function percent(offset: number): number {
  return (offset / duration.value) * 100
}

/* Position of the time displayed over a handle. The center of the thumb (1rem
 * wide) moves from 0.5rem to 100% - 0.5rem along the track. The label is shifted
 * by its own width proportionally, so that it stays within the track. */
function tooltipStyle(offset: number) {
  const value = percent(offset)
  return {
    left: `calc(${value}% + ${(0.5 - value / 100).toFixed(4)}rem)`,
    transform: `translateX(-${value}%)`
  }
}

const toggleClasses =
  'relative inline-flex flex-1 items-center justify-center px-3 py-2 text-xs font-semibold ring-1 ring-gray-300 ring-inset focus:z-10 dark:ring-gray-600'
const activeClasses = 'bg-slurmweb dark:bg-slurmweb-dark text-white'
const inactiveClasses =
  'bg-white text-gray-900 hover:bg-gray-50 dark:bg-gray-800 dark:text-gray-200 hover:dark:bg-gray-700'
</script>

<template>
  <div data-testid="job-metric-range-slider">
    <span class="isolate flex rounded-md shadow-xs">
      <button
        type="button"
        data-testid="job-metric-range-absolute"
        :class="[!relative ? activeClasses : inactiveClasses, toggleClasses, 'rounded-l-md']"
        @click="relative = false"
      >
        Absolute
      </button>
      <button
        type="button"
        data-testid="job-metric-range-relative"
        :class="[relative ? activeClasses : inactiveClasses, toggleClasses, '-ml-px rounded-r-md']"
        @click="relative = true"
      >
        Relative
      </button>
    </span>
    <div class="relative mt-10 h-5">
      <div
        class="absolute inset-x-0 top-1/2 h-1 -translate-y-1/2 rounded-full bg-gray-200 dark:bg-gray-600"
      />
      <div
        class="bg-slurmweb dark:bg-slurmweb-light absolute top-1/2 h-1 -translate-y-1/2 rounded-full"
        :style="{
          left: `${percent(startOffset)}%`,
          width: `${percent(endOffset) - percent(startOffset)}%`
        }"
        data-testid="job-metric-range-fill"
      />
      <template v-for="handle in ['start', 'end'] as Handle[]" :key="handle">
        <div
          v-if="active === handle"
          class="pointer-events-none absolute bottom-full mb-2 rounded bg-gray-900 px-1.5 py-0.5 text-xs whitespace-nowrap text-white dark:bg-gray-100 dark:text-gray-900"
          :style="tooltipStyle(handle === 'start' ? startOffset : endOffset)"
          :data-testid="`job-metric-range-${handle}-tooltip`"
        >
          {{ formatTime(handle === 'start' ? startOffset : endOffset) }}
        </div>
      </template>
      <input
        type="range"
        class="range-thumb"
        aria-label="Start of time range"
        min="0"
        :max="duration"
        :step="step"
        :value="startOffset"
        :aria-valuetext="formatTime(startOffset)"
        data-testid="job-metric-range-start"
        @pointerdown="grab('start')"
        @keydown="active = 'start'"
        @blur="release()"
        @input="moveStart($event.target as HTMLInputElement)"
        @change="commit()"
      />
      <input
        type="range"
        class="range-thumb"
        aria-label="End of time range"
        min="0"
        :max="duration"
        :step="step"
        :value="endOffset"
        :aria-valuetext="formatTime(endOffset)"
        data-testid="job-metric-range-end"
        @pointerdown="grab('end')"
        @keydown="active = 'end'"
        @blur="release()"
        @input="moveEnd($event.target as HTMLInputElement)"
        @change="commit()"
      />
    </div>
    <div class="mt-2 flex justify-between text-xs text-gray-500 dark:text-gray-400">
      <span data-testid="job-metric-range-job-start">{{ formatTime(0) }}</span>
      <span data-testid="job-metric-range-job-end">{{ formatTime(duration) }}</span>
    </div>
  </div>
</template>

<style scoped>
/* Both inputs are stacked on the same track, only their thumbs catch pointer
 * events so that each handle can be dragged. */
.range-thumb {
  position: absolute;
  inset: 0;
  width: 100%;
  margin: 0;
  appearance: none;
  background: transparent;
  pointer-events: none;
}
.range-thumb:focus {
  outline: none;
}
.range-thumb::-webkit-slider-thumb {
  appearance: none;
  width: 1rem;
  height: 1rem;
  border-radius: 9999px;
  border: 2px solid white;
  background-color: var(--color-slurmweb);
  box-shadow: 0 1px 2px rgb(0 0 0 / 0.3);
  cursor: pointer;
  pointer-events: auto;
}
.range-thumb::-moz-range-thumb {
  width: 1rem;
  height: 1rem;
  border-radius: 9999px;
  border: 2px solid white;
  background-color: var(--color-slurmweb);
  box-shadow: 0 1px 2px rgb(0 0 0 / 0.3);
  cursor: pointer;
  pointer-events: auto;
}
.range-thumb:focus-visible::-webkit-slider-thumb {
  outline: 2px solid var(--color-slurmweb);
  outline-offset: 2px;
}
.range-thumb:focus-visible::-moz-range-thumb {
  outline: 2px solid var(--color-slurmweb);
  outline-offset: 2px;
}
</style>
