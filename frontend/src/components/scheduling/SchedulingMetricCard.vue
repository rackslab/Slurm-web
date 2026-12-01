<!--
  Copyright (c) 2026 Rackslab

  This file is part of Slurm-web.

  SPDX-License-Identifier: MIT
-->

<script setup lang="ts">
import { computed } from 'vue'
import type { SlurmDiagStatistics } from '@/composables/gateway/slurm/types'
import {
  type SchedulingMetric,
  representSchedulingMetric,
  representSchedulingTrend,
  representTimestampAgo
} from '@/composables/SchedulingStatistics'
import SchedulingHelpPopover from '@/components/scheduling/SchedulingHelpPopover.vue'
import SchedulingTrendBadge from '@/components/scheduling/SchedulingTrendBadge.vue'

const { metric, diag, previous } = defineProps<{
  metric: SchedulingMetric
  diag?: SlurmDiagStatistics
  previous?: SlurmDiagStatistics
}>()

const value = computed(() =>
  diag ? representSchedulingMetric(diag[metric.key], metric.unit) : undefined
)
const ago = computed(() =>
  diag && metric.unit === 'timestamp' ? representTimestampAgo(diag[metric.key], diag.req_time) : ''
)
const trend = computed(() =>
  diag && previous
    ? representSchedulingTrend(diag[metric.key], previous[metric.key], metric.unit, metric.trend)
    : undefined
)
</script>

<template>
  <div
    class="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-2 bg-white px-4 py-8 ring-1 ring-gray-200 sm:px-6 xl:px-8 dark:bg-gray-900 dark:ring-gray-800"
  >
    <dt
      class="flex items-center gap-x-1.5 text-sm leading-6 font-medium text-gray-400 dark:text-gray-200"
    >
      {{ metric.label }}
      <SchedulingHelpPopover :label="metric.label" :help="metric.help" />
    </dt>
    <dd v-if="trend">
      <SchedulingTrendBadge :trend="trend" />
    </dd>
    <dd v-if="value !== undefined" class="w-full flex-none">
      <span
        :id="`metric-${metric.key}`"
        :class="[
          metric.unit === 'timestamp' ? 'text-base' : 'text-4xl',
          'font-semibold tracking-tight text-gray-600 dark:text-gray-500'
        ]"
      >
        {{ value }}
      </span>
      <p v-if="ago" class="text-xs text-gray-400 dark:text-gray-500">{{ ago }}</p>
    </dd>
    <dd v-else class="flex w-full flex-none animate-pulse space-x-4">
      <div class="h-10 w-10 rounded-full bg-slate-200 dark:bg-slate-800"></div>
    </dd>
  </div>
</template>
