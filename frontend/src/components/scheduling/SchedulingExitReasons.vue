<!--
  Copyright (c) 2026 Rackslab

  This file is part of Slurm-web.

  SPDX-License-Identifier: MIT
-->

<script setup lang="ts">
import { computed } from 'vue'
import {
  type SchedulingExitReason,
  representSchedulingTrend
} from '@/composables/SchedulingStatistics'
import SchedulingHelpPopover from '@/components/scheduling/SchedulingHelpPopover.vue'
import SchedulingTrendBadge from '@/components/scheduling/SchedulingTrendBadge.vue'

const { title, reasons, counters, previous } = defineProps<{
  title: string
  reasons: SchedulingExitReason[]
  counters?: Record<string, number>
  previous?: Record<string, number>
}>()

function reasonTrend(key: string) {
  if (!counters || !previous) return undefined
  return representSchedulingTrend(counters[key], previous[key], 'count', 'neutral')
}

/* Only show reasons reported by slurmctld, as available reasons depend on Slurm
 * version. */
const availableReasons = computed(() =>
  counters ? reasons.filter((reason) => reason.key in counters) : []
)
</script>

<template>
  <div class="rounded-lg bg-white p-4 ring-1 ring-gray-200 dark:bg-gray-900 dark:ring-gray-700">
    <h3 class="text-sm font-semibold text-gray-900 dark:text-gray-100">{{ title }}</h3>
    <dl v-if="counters" class="mt-2 divide-y divide-gray-100 dark:divide-gray-800">
      <div
        v-for="reason in availableReasons"
        :key="reason.key"
        class="flex items-center justify-between py-2 text-sm"
      >
        <dt class="flex items-center gap-x-1.5 text-gray-500 dark:text-gray-400">
          {{ reason.label }}
          <SchedulingHelpPopover :label="reason.label" :help="reason.help" />
        </dt>
        <dd class="flex items-center gap-x-3">
          <SchedulingTrendBadge v-if="reasonTrend(reason.key)" :trend="reasonTrend(reason.key)!" />
          <span
            :class="[
              counters[reason.key]
                ? 'text-gray-900 dark:text-gray-100'
                : 'text-gray-300 dark:text-gray-600',
              'font-medium'
            ]"
          >
            {{ counters[reason.key] }}
          </span>
        </dd>
      </div>
    </dl>
    <div v-else class="mt-2 flex animate-pulse space-x-4">
      <div class="h-8 w-full rounded-sm bg-slate-200 dark:bg-slate-800"></div>
    </div>
  </div>
</template>
