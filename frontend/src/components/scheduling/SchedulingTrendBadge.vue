<!--
  Copyright (c) 2026 Rackslab

  This file is part of Slurm-web.

  SPDX-License-Identifier: MIT
-->

<script setup lang="ts">
import { ArrowDownIcon, ArrowUpIcon } from '@heroicons/vue/20/solid'
import type { SchedulingTrend } from '@/composables/SchedulingStatistics'

const { trend } = defineProps<{ trend: SchedulingTrend }>()

const badgeClasses = {
  good: 'bg-green-100 text-green-800 dark:bg-green-400/10 dark:text-green-400',
  bad: 'bg-red-100 text-red-800 dark:bg-red-400/10 dark:text-red-400',
  neutral: 'bg-gray-100 text-gray-700 dark:bg-gray-400/10 dark:text-gray-300'
}
const iconClasses = {
  good: 'text-green-500 dark:text-green-400',
  bad: 'text-red-500 dark:text-red-400',
  neutral: 'text-gray-500 dark:text-gray-400'
}
</script>

<template>
  <span
    :class="[
      badgeClasses[trend.tone],
      'inline-flex items-baseline rounded-full px-2 py-0.5 text-xs font-medium'
    ]"
  >
    <ArrowUpIcon
      v-if="trend.direction === 'increase'"
      :class="[iconClasses[trend.tone], 'mr-0.5 -ml-0.5 size-4 shrink-0 self-center']"
      aria-hidden="true"
    />
    <ArrowDownIcon
      v-else
      :class="[iconClasses[trend.tone], 'mr-0.5 -ml-0.5 size-4 shrink-0 self-center']"
      aria-hidden="true"
    />
    <span class="sr-only">
      {{ trend.direction === 'increase' ? 'Increased' : 'Decreased' }} by
    </span>
    {{ trend.change }}
  </span>
</template>
