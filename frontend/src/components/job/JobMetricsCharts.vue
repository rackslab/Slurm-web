<!--
  Copyright (c) 2026 Rackslab

  This file is part of Slurm-web.

  SPDX-License-Identifier: MIT
-->

<script setup lang="ts">
import ErrorAlert from '@/components/ErrorAlert.vue'
import JobMetricChart from '@/components/job/JobMetricChart.vue'
import JobMetricsSummary from '@/components/job/JobMetricsSummary.vue'
import { useJobMetricsCharts } from '@/composables/JobMetricsCharts'
import type { SlurmJobDetail } from '@/composables/gateway/slurm/types'

/* The job is the displayed run of requeued job, given by its 1-based index in run
 * when it is not the latest run. */
const { cluster, id, job, run } = defineProps<{
  cluster: string
  id: number
  job: SlurmJobDetail
  run?: number
}>()

const { metrics, displayedCharts, range, chartSeries } = useJobMetricsCharts(
  () => cluster,
  () => id,
  () => job,
  () => ({ run })
)
</script>

<template>
  <div v-if="displayedCharts.length" class="mt-8">
    <h3 class="text-base leading-7 font-semibold text-gray-900 dark:text-gray-100">
      Resources usage
    </h3>
    <JobMetricsSummary :cluster="cluster" :id="id" :job="job" :run="run" />
    <ErrorAlert v-if="metrics.unable.value" class="mt-4"
      >Unable to retrieve job metrics.</ErrorAlert
    >
    <div v-else class="mt-4 grid grid-cols-1 gap-4 min-[1920px]:grid-cols-2">
      <JobMetricChart
        v-for="chart in displayedCharts"
        :key="chart.id"
        :id="`job-metric-${chart.id}`"
        :title="chart.title"
        :unit="chart.unit"
        :series="chartSeries(chart)"
        :range="range"
        :loaded="metrics.loaded.value"
        :fullscreen-route="{
          name: 'job-metric',
          params: { cluster, id, metric: chart.id },
          query: run === undefined ? {} : { run }
        }"
      />
    </div>
  </div>
</template>
