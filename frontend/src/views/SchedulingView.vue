<!--
  Copyright (c) 2026 Rackslab

  This file is part of Slurm-web.

  SPDX-License-Identifier: MIT
-->

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { useClusterDataPoller } from '@/composables/DataPoller'
import type { SlurmDiagStatistics } from '@/composables/gateway/slurm/types'
import {
  isComparable,
  representSchedulingMetric,
  representTimestampAgo,
  schedulingSections,
  scheduleExitReasons,
  backfillExitReasons
} from '@/composables/SchedulingStatistics'
import ClusterMainLayout from '@/components/ClusterMainLayout.vue'
import ErrorAlert from '@/components/ErrorAlert.vue'
import SchedulingMetricCard from '@/components/scheduling/SchedulingMetricCard.vue'
import SchedulingExitReasons from '@/components/scheduling/SchedulingExitReasons.vue'

const { cluster } = defineProps<{ cluster: string }>()

const { data, unable, loaded, setCluster } = useClusterDataPoller<SlurmDiagStatistics>(
  cluster,
  'diag',
  30000
)

/* Previous scheduling statistics result, to report variations of statistics
 * between results. */
const previous = ref<SlurmDiagStatistics>()

watch(data, (newData, oldData) => {
  /* Keep previous result unchanged when the same result is received again (eg.
   * from agent cache). */
  if (newData && oldData && newData.req_time.number !== oldData.req_time.number) {
    previous.value = oldData
  }
})

/* Start time of all statistics counters, ie. controller startup or last
 * statistics reset. */
const statisticsSince = computed(() => {
  if (!loaded.value || !data.value) return undefined
  const since = representSchedulingMetric(data.value.req_time_start, 'timestamp')
  if (since === '-') return undefined
  const ago = representTimestampAgo(data.value.req_time_start, data.value.req_time)
  return ago ? `${since} (${ago})` : since
})

/* Previous result is not comparable with current result after statistics reset. */
const comparablePrevious = computed(() =>
  loaded.value && data.value && isComparable(data.value, previous.value)
    ? previous.value
    : undefined
)

watch(
  () => cluster,
  (new_cluster) => {
    previous.value = undefined
    setCluster(new_cluster)
  }
)
</script>

<template>
  <ClusterMainLayout
    menu-entry="scheduling"
    :cluster="cluster"
    :breadcrumb="[{ title: 'Scheduling' }]"
  >
    <div>
      <div class="px-4 py-16 sm:px-6 lg:px-8">
        <h1 class="text-3xl font-bold tracking-tight text-gray-900 dark:text-gray-100">
          Scheduling
        </h1>
        <p class="mt-4 max-w-3xl text-sm font-light text-gray-600 dark:text-gray-300">
          Statistics of Slurm controller and schedulers<template v-if="statisticsSince">
            since
            <span id="statistics-since" class="font-medium">{{ statisticsSince }}</span></template
          >. Counters are reset every day at midnight UTC.
        </p>
      </div>
      <ErrorAlert v-if="unable"
        >Unable to retrieve scheduling statistics from cluster
        <span class="font-medium">{{ cluster }}</span></ErrorAlert
      >
      <div v-else class="space-y-10 pb-10">
        <section
          v-for="section in schedulingSections"
          :id="`section-${section.id}`"
          :key="section.id"
        >
          <h2 class="text-lg font-semibold text-gray-900 dark:text-gray-100">
            {{ section.title }}
          </h2>
          <p class="mt-1 mb-4 max-w-3xl text-sm text-gray-500 dark:text-gray-400">
            {{ section.description }}
          </p>
          <dl
            class="3xl:grid-cols-6 grid grid-cols-1 gap-px sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4"
          >
            <SchedulingMetricCard
              v-for="metric in section.metrics"
              :key="metric.key"
              :metric="metric"
              :diag="loaded && data ? data : undefined"
              :previous="comparablePrevious"
            />
          </dl>
        </section>
        <section id="section-exit">
          <h2 class="text-lg font-semibold text-gray-900 dark:text-gray-100">
            Scheduling cycles exit reasons
          </h2>
          <p class="mt-1 mb-4 max-w-3xl text-sm text-gray-500 dark:text-gray-400">
            Number of scheduling cycles ended for each reason since last statistics reset. Cycles
            frequently ended by limits may indicate scheduler parameters need tuning.
          </p>
          <div class="grid grid-cols-1 gap-6 md:grid-cols-2">
            <SchedulingExitReasons
              id="exit-main"
              title="Main scheduler"
              :reasons="scheduleExitReasons"
              :counters="loaded && data ? data.schedule_exit : undefined"
              :previous="comparablePrevious?.schedule_exit"
            />
            <SchedulingExitReasons
              id="exit-backfill"
              title="Backfill scheduler"
              :reasons="backfillExitReasons"
              :counters="loaded && data ? data.bf_exit : undefined"
              :previous="comparablePrevious?.bf_exit"
            />
          </div>
        </section>
      </div>
    </div>
  </ClusterMainLayout>
</template>
