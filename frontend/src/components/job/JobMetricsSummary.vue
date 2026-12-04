<!--
  Copyright (c) 2026 Rackslab

  This file is part of Slurm-web.

  SPDX-License-Identifier: MIT
-->

<script setup lang="ts">
import { computed } from 'vue'
import HelpPopover from '@/components/HelpPopover.vue'
import JobMetricGauge from '@/components/job/JobMetricGauge.vue'
import { useJobMetricsSummary } from '@/composables/JobMetricsSummary'
import type { SlurmJobDetail } from '@/composables/gateway/slurm/types'

/* The job is the displayed run of requeued job, given by its 1-based index in run
 * when it is not the latest run. */
const { cluster, id, job, run } = defineProps<{
  cluster: string
  id: number
  job: SlurmJobDetail
  run?: number
}>()

const { summary, tiles } = useJobMetricsSummary(
  () => cluster,
  () => id,
  () => job,
  () => run
)

/* Tiles span the full width: 2 columns for jobs without GPU, or 4 columns with
 * GPU tiles (2 columns on small screens). */
const wide = computed(() => tiles.value.length > 2)
</script>

<template>
  <div
    v-if="!summary.unable.value"
    :class="['mt-4 grid grid-cols-2 gap-4', wide ? 'sm:grid-cols-4' : '']"
    data-testid="job-metrics-summary"
  >
    <div
      v-for="tile in tiles"
      :key="tile.id"
      class="rounded-md border border-gray-200 px-4 py-3 dark:border-gray-700"
      :data-testid="`job-metrics-summary-${tile.id}`"
    >
      <div class="flex items-center gap-2">
        <span class="truncate text-sm font-medium text-gray-500 dark:text-gray-400">
          {{ tile.label }}
        </span>
        <HelpPopover :label="tile.label" :help="tile.help" />
      </div>
      <JobMetricGauge
        class="mt-2"
        :value="tile.value"
        :color="tile.color"
        :secondary="tile.secondary"
      />
    </div>
  </div>
</template>
