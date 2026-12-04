<!--
  Copyright (c) 2026 Rackslab

  This file is part of Slurm-web.

  SPDX-License-Identifier: MIT
-->

<script setup lang="ts">
import { computed } from 'vue'

/* Half circle gauge of a percentage, with optional secondary value (eg. average
 * below a peak) drawn as a thin inner arc. Value is null when no data is
 * available and undefined while loading. */
const { value, color, secondary } = defineProps<{
  value: number | null | undefined
  color: string
  secondary?: { label: string; value: number | null | undefined }
}>()

/* Arcs are drawn with pathLength 100, so the length of the dash is the percentage,
 * restricted to the arc. */
function dash(percent: number): string {
  return `${Math.min(100, Math.max(0, percent))} 100`
}

const secondaryValue = computed((): number | undefined =>
  typeof secondary?.value === 'number' ? secondary.value : undefined
)

/* Format percentage with one decimal below 10 % and without decimal above. */
function formatPercent(percent: number): string {
  return percent < 10 ? percent.toFixed(1) : Math.round(percent).toString()
}
</script>

<template>
  <div class="relative mx-auto w-full max-w-40">
    <svg viewBox="0 0 100 54" class="w-full" aria-hidden="true">
      <!-- Main arc: track and value -->
      <path
        d="M 6 50 A 44 44 0 0 1 94 50"
        fill="none"
        stroke-width="7"
        stroke-linecap="round"
        :class="[
          'stroke-gray-100 dark:stroke-gray-800',
          value === undefined ? 'animate-pulse' : ''
        ]"
      />
      <path
        v-if="typeof value === 'number' && value > 0"
        d="M 6 50 A 44 44 0 0 1 94 50"
        fill="none"
        stroke-width="7"
        stroke-linecap="round"
        pathLength="100"
        :stroke="color"
        :stroke-dasharray="dash(value)"
        data-testid="job-metric-gauge-value"
      />
      <!-- Secondary arc: track and value -->
      <template v-if="secondary">
        <path
          d="M 16 50 A 34 34 0 0 1 84 50"
          fill="none"
          stroke-width="3"
          stroke-linecap="round"
          class="stroke-gray-100 dark:stroke-gray-800"
        />
        <path
          v-if="secondaryValue !== undefined && secondaryValue > 0"
          d="M 16 50 A 34 34 0 0 1 84 50"
          fill="none"
          stroke-width="3"
          stroke-linecap="round"
          pathLength="100"
          :stroke="color"
          stroke-opacity="0.75"
          :stroke-dasharray="dash(secondaryValue)"
          data-testid="job-metric-gauge-secondary"
        />
      </template>
    </svg>
    <div class="absolute inset-x-0 bottom-0 flex flex-col items-center leading-none">
      <span
        v-if="value === undefined"
        class="mb-1 inline-block h-5 w-12 animate-pulse rounded bg-gray-200 dark:bg-gray-700"
        data-testid="job-metrics-summary-loading"
      />
      <template v-else-if="value === null">
        <span class="text-xl font-semibold text-gray-400 dark:text-gray-500">–</span>
        <span class="text-xs text-gray-400 dark:text-gray-500">No data</span>
      </template>
      <template v-else>
        <span
          class="text-xl font-semibold text-gray-900 dark:text-gray-100"
          data-testid="job-metrics-summary-value"
          >{{ formatPercent(value) }} %</span
        >
        <span
          v-if="secondary && secondaryValue !== undefined"
          class="mt-0.5 text-xs text-gray-500 dark:text-gray-400"
          data-testid="job-metrics-summary-secondary"
          >{{ secondary.label }} {{ formatPercent(secondaryValue) }} %</span
        >
      </template>
    </div>
  </div>
</template>
