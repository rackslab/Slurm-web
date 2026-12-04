<!--
  Copyright (c) 2026 Rackslab

  This file is part of Slurm-web.

  SPDX-License-Identifier: MIT
-->

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { LocationQueryRaw } from 'vue-router'
import {
  AdjustmentsHorizontalIcon,
  MagnifyingGlassMinusIcon,
  XMarkIcon
} from '@heroicons/vue/24/outline'
import { useClusterDataPoller } from '@/composables/DataPoller'
import { useRuntimeStore } from '@/stores/runtime'
import {
  isJobMetricChartId,
  JOB_METRICS_POLLING_INTERVAL,
  jobMetricsFinished,
  useJobMetricsCharts
} from '@/composables/JobMetricsCharts'
import type {
  JobMetricChartDefinition,
  JobMetricKind,
  JobMetricResource
} from '@/composables/JobMetricsCharts'
import JobMetricChart from '@/components/job/JobMetricChart.vue'
import JobMetricSettingsPane from '@/components/job/JobMetricSettingsPane.vue'
import ErrorAlert from '@/components/ErrorAlert.vue'
import LoadingSpinner from '@/components/LoadingSpinner.vue'
import type { SlurmJobDetail } from '@/composables/gateway/slurm/types'
import type { JobMetricRange } from '@/composables/charts/JobMetricLine'

/* Fullscreen view of a job metric chart, with the metric given by the route. */
const { cluster, id, metric } = defineProps<{ cluster: string; id: number; metric: string }>()

const router = useRouter()
const route = useRoute()
const runtimeStore = useRuntimeStore()

/* Settings of the chart, kept in route query: detail per node or GPU (view),
 * selection of nodes or GPUs (series), time range (start and end
 * timestamps in seconds), times relative to job start (time) and run of
 * requeued job (1-based index of runs, latest run when undefined). */
interface JobMetricSettings {
  detail: boolean
  selection: string[]
  start?: number
  end?: number
  relative: boolean
  run?: number
}

function queryInteger(name: string): number | undefined {
  const value = route.query[name]
  if (typeof value !== 'string' || !/^\d+$/.test(value)) return undefined
  return parseInt(value)
}

const settings = computed((): JobMetricSettings => {
  const series = route.query.series
  return {
    detail: route.query.view === 'detail',
    selection: typeof series === 'string' && series.length ? series.split(',') : [],
    start: queryInteger('start'),
    end: queryInteger('end'),
    relative: route.query.time === 'relative',
    run: queryInteger('run')
  }
})

function settingsQuery(value: JobMetricSettings): LocationQueryRaw {
  const query: LocationQueryRaw = {}
  if (value.detail) {
    query.view = 'detail'
    if (value.selection.length) query.series = value.selection.join(',')
  }
  if (value.start !== undefined) query.start = value.start.toString()
  if (value.end !== undefined) query.end = value.end.toString()
  if (value.relative) query.time = 'relative'
  if (value.run !== undefined) query.run = value.run.toString()
  return query
}

function updateSettings(changes: Partial<JobMetricSettings>) {
  router.replace({
    name: 'job-metric',
    params: { cluster, id, metric },
    query: settingsQuery({ ...settings.value, ...changes })
  })
}

const detail = computed({
  get: () => settings.value.detail,
  set: (value: boolean) => updateSettings({ detail: value })
})
const selection = computed({
  get: () => settings.value.selection,
  set: (value: string[]) => updateSettings({ selection: value })
})
const start = computed({
  get: () => settings.value.start,
  set: (value: number | undefined) => updateSettings({ start: value })
})
const end = computed({
  get: () => settings.value.end,
  set: (value: number | undefined) => updateSettings({ end: value })
})
const relative = computed({
  get: () => settings.value.relative,
  set: (value: boolean) => updateSettings({ relative: value })
})

/* The job is polled for its time range, which ends now until the job is
 * terminated, and its runs, at the interval of metrics. */
const job = useClusterDataPoller<SlurmJobDetail>(cluster, 'job', JOB_METRICS_POLLING_INTERVAL, id)

/* All runs of the job (more than one when the job has been requeued), sorted by
 * submission time. The latest run is the last item. */
const runs = computed((): SlurmJobDetail[] => {
  if (!job.data.value) return []
  const { previous_runs, ...latest } = job.data.value
  return [...(previous_runs ?? []), latest]
})

/* Job does not change anymore once its latest run is finished, stop polling it
 * once loaded, along with its metrics. */
watch(
  () => job.data.value,
  () => {
    if (job.loaded.value && jobMetricsFinished(runs.value.at(-1))) {
      job.pause()
    }
  },
  { immediate: true }
)

/* Run of requeued job selected in settings, kept until the job is loaded. Once
 * loaded, the latest run is selected (undefined) when the run is not a previous run
 * of the job, like in job page. */
const selectedRun = computed((): number | undefined => {
  const run = settings.value.run
  if (run === undefined || !job.loaded.value) return run
  return run >= 1 && run < runs.value.length ? run : undefined
})

/* Displayed run of the job, undefined while the job is not loaded */
const displayedRun = computed((): SlurmJobDetail | undefined =>
  selectedRun.value !== undefined ? runs.value[selectedRun.value - 1] : runs.value.at(-1)
)

/* Route query with the displayed run of requeued job */
function runQuery(): LocationQueryRaw {
  return selectedRun.value === undefined ? {} : { run: selectedRun.value.toString() }
}

/* Settings drawer, opened with Options button like filters panels */
const settingsOpen = ref(false)

const { metrics, displayedCharts, range, chartSeries, chartDetailItems, chartDetailSeries } =
  useJobMetricsCharts(
    () => cluster,
    () => id,
    () => displayedRun.value,
    () => ({
      run: selectedRun.value,
      detail: settings.value.detail,
      start: settings.value.start,
      end: settings.value.end
    })
  )

/* Time range of the job in timestamps (seconds), up to now for running jobs */
const jobStart = computed(() => displayedRun.value?.time.start ?? 0)
const jobEnd = computed(() => {
  const now = Math.floor(Date.now() / 1000)
  const end = displayedRun.value?.time.end ?? 0
  return end && end < now ? end : now
})

/* Zoom on the time range selected by dragging on the chart (in milliseconds).
 * The range is clamped to the job time range, bounds equal to the job bounds
 * are left undefined to follow the job like in settings drawer. */
function zoomTo(selected: JobMetricRange) {
  const zoomStart = Math.max(Math.floor(selected.min / 1000), jobStart.value)
  const zoomEnd = Math.min(Math.ceil(selected.max / 1000), jobEnd.value)
  if (zoomEnd <= zoomStart) return
  updateSettings({
    start: zoomStart > jobStart.value ? zoomStart : undefined,
    end: zoomEnd < jobEnd.value ? zoomEnd : undefined
  })
}

/* True when the chart is restricted to a time range */
const zoomed = computed(() => start.value !== undefined || end.value !== undefined)

function resetZoom() {
  updateSettings({ start: undefined, end: undefined })
}

const chart = computed(() => displayedCharts.value.find((chart) => chart.id === metric))

/* Title of the chart describing displayed series: job aggregate, all nodes or
 * GPUs, the name of the only selected node or GPU, or the number of selected nodes
 * or GPUs. */
const title = computed((): string => {
  if (!chart.value) return ''
  if (!detail.value) return chart.value.title
  const gpu = chart.value.resource === 'gpu'
  const items = chartDetailItems(chart.value)
  const selected = items.filter(
    (item) => !selection.value.length || selection.value.includes(item.id)
  )
  if (!selected.length || selected.length === items.length) {
    return `${chart.value.title} per ${gpu ? 'GPU' : 'node'}`
  }
  if (selected.length === 1) return `${chart.value.title} of ${selected[0].label}`
  return `${chart.value.title} of ${selected.length} ${gpu ? 'GPUs' : 'nodes'}`
})

function backToJob() {
  router.push({ name: 'job', params: { cluster, id }, query: runQuery() })
}

/* Navigation buttons: resource (CPU or GPU) and kind of usage (usage or memory)
 * are combined to select the chart. */
const resources: { value: JobMetricResource; label: string }[] = [
  { value: 'cpu', label: 'CPU' },
  { value: 'gpu', label: 'GPU' }
]
const kinds: { value: JobMetricKind; label: string }[] = [
  { value: 'usage', label: 'Usage' },
  { value: 'memory', label: 'Memory' }
]

/* Return the displayed chart with the given resource and kind, or undefined if
 * this chart is not displayed for this job. */
function findChart(
  resource: JobMetricResource,
  kind: JobMetricKind
): JobMetricChartDefinition | undefined {
  return displayedCharts.value.find((item) => item.resource === resource && item.kind === kind)
}

function resourceTarget(resource: JobMetricResource): JobMetricChartDefinition | undefined {
  return chart.value ? findChart(resource, chart.value.kind) : undefined
}

function kindTarget(kind: JobMetricKind): JobMetricChartDefinition | undefined {
  return chart.value ? findChart(chart.value.resource, kind) : undefined
}

/* Switch to another chart, keeping settings. The selection of nodes or GPUs is
 * kept only for charts of the same resource. */
function switchTo(target: JobMetricChartDefinition | undefined) {
  if (!target || target.id === metric) return
  router.push({
    name: 'job-metric',
    params: { cluster, id, metric: target.id },
    query: settingsQuery({
      ...settings.value,
      selection: target.resource === chart.value?.resource ? settings.value.selection : []
    })
  })
}

/* Go back to job page when jobs metrics are not permitted, when the metric is
 * unknown, or when it is not displayed for this job once loaded (eg. GPU metric
 * of a job without GPU, or jobs metrics not available on cluster). */
watch(
  [() => metric, () => job.loaded.value, displayedCharts],
  () => {
    if (
      !runtimeStore.hasPermission('jobs-metrics-view') ||
      !isJobMetricChartId(metric) ||
      (job.loaded.value && !chart.value)
    ) {
      router.replace({ name: 'job', params: { cluster, id }, query: runQuery() })
    }
  },
  { immediate: true }
)

const buttonClasses =
  'relative inline-flex items-center px-3 py-2 text-xs font-semibold ring-1 ring-gray-300 ring-inset focus:z-10 dark:ring-gray-600'
const activeClasses = 'bg-slurmweb dark:bg-slurmweb-dark text-white'
const inactiveClasses =
  'bg-white text-gray-900 hover:bg-gray-50 dark:bg-gray-800 dark:text-gray-200 hover:dark:bg-gray-700'
const disabledClasses =
  'cursor-not-allowed bg-white text-gray-300 dark:bg-gray-800 dark:text-gray-600'

function navigationClasses(
  target: JobMetricChartDefinition | undefined,
  active: boolean,
  index: number,
  count: number
) {
  return [
    target === undefined ? disabledClasses : active ? activeClasses : inactiveClasses,
    buttonClasses,
    index === 0 ? 'rounded-l-md' : '',
    index === count - 1 ? 'rounded-r-md' : ''
  ]
}
</script>

<template>
  <div class="relative flex h-screen min-w-full flex-col bg-white dark:bg-gray-900">
    <!-- Side columns have the same width so navigation stays centered whatever the
    title length. -->
    <div class="grid grid-cols-[1fr_auto_1fr] items-center gap-4 p-6">
      <div class="min-w-0">
        <h3 class="truncate text-base leading-6 font-semibold text-gray-900 dark:text-gray-100">
          Job {{ id }}<span v-if="chart"> · {{ title }}</span>
        </h3>
        <p
          v-if="chart"
          class="mt-1 text-sm text-gray-500 dark:text-gray-400"
          data-testid="job-metric-help"
        >
          {{ chart.description }}
        </p>
      </div>
      <div
        v-if="chart && displayedCharts.length > 1"
        class="flex items-center justify-center gap-3"
        data-testid="job-metric-navigation"
      >
        <span class="isolate inline-flex rounded-md shadow-xs">
          <button
            v-for="(item, index) in resources"
            :key="item.value"
            type="button"
            :data-testid="`job-metric-nav-${item.value}`"
            :disabled="resourceTarget(item.value) === undefined"
            :class="
              navigationClasses(
                resourceTarget(item.value),
                chart.resource === item.value,
                index,
                resources.length
              )
            "
            @click="switchTo(resourceTarget(item.value))"
          >
            {{ item.label }}
          </button>
        </span>
        <span class="isolate inline-flex rounded-md shadow-xs">
          <button
            v-for="(item, index) in kinds"
            :key="item.value"
            type="button"
            :data-testid="`job-metric-nav-${item.value}`"
            :disabled="kindTarget(item.value) === undefined"
            :class="
              navigationClasses(
                kindTarget(item.value),
                chart.kind === item.value,
                index,
                kinds.length
              )
            "
            @click="switchTo(kindTarget(item.value))"
          >
            {{ item.label }}
          </button>
        </span>
      </div>
      <div v-else></div>
      <div class="flex items-center justify-end gap-3">
        <button
          v-if="chart && zoomed"
          type="button"
          class="bg-slurmweb dark:bg-slurmweb-verydark hover:bg-slurmweb-darker focus-visible:outline-slurmweb inline-flex items-center gap-x-1.5 rounded-md px-3 py-2 text-sm font-semibold text-white shadow-xs focus-visible:outline-2 focus-visible:outline-offset-2"
          data-testid="job-metric-zoom-reset"
          @click="resetZoom()"
        >
          <MagnifyingGlassMinusIcon class="-ml-0.5 h-5 w-5" aria-hidden="true" />
          Reset zoom
        </button>
        <button
          v-if="chart"
          type="button"
          class="bg-slurmweb dark:bg-slurmweb-verydark hover:bg-slurmweb-darker focus-visible:outline-slurmweb inline-flex items-center gap-x-1.5 rounded-md px-3 py-2 text-sm font-semibold text-white shadow-xs focus-visible:outline-2 focus-visible:outline-offset-2"
          data-testid="job-metric-settings-open"
          @click="settingsOpen = true"
        >
          <AdjustmentsHorizontalIcon class="-ml-0.5 h-5 w-5" aria-hidden="true" />
          Options
        </button>
        <button
          type="button"
          class="rounded-lg p-2 text-gray-400 hover:bg-gray-100 hover:text-gray-500 dark:text-gray-600 hover:dark:bg-gray-700 hover:dark:text-gray-100"
          data-testid="job-metric-close"
          title="Close"
          @click="backToJob()"
        >
          <span class="sr-only">Close</span>
          <XMarkIcon class="h-6 w-6" />
        </button>
      </div>
    </div>

    <div v-if="job.unable.value" class="px-6">
      <ErrorAlert
        >Unable to retrieve job {{ id }} from cluster
        <span class="font-medium">{{ cluster }}</span></ErrorAlert
      >
    </div>
    <div v-else-if="metrics.unable.value" class="px-6">
      <ErrorAlert>Unable to retrieve job metrics.</ErrorAlert>
    </div>
    <div v-else-if="!job.loaded.value" class="px-6 text-gray-400">
      <LoadingSpinner :size="5" />
      Loading job {{ id }}
    </div>
    <div v-else-if="chart" class="flex min-h-0 flex-1 flex-col px-6 pb-6">
      <JobMetricChart
        :key="chart.id"
        :title="chart.title"
        :unit="chart.unit"
        :series="detail ? chartDetailSeries(chart, selection) : chartSeries(chart)"
        :range="range"
        :loaded="metrics.loaded.value"
        :fullscreen="true"
        :zoomable="true"
        :origin="jobStart * 1000"
        :relative="relative"
        @zoom="zoomTo"
      />
      <JobMetricSettingsPane
        v-model:open="settingsOpen"
        v-model:detail="detail"
        v-model:selection="selection"
        v-model:start="start"
        v-model:end="end"
        v-model:relative="relative"
        :resource="chart.resource"
        :items="chartDetailItems(chart)"
        :job-start="jobStart"
        :job-end="jobEnd"
      />
    </div>
  </div>
</template>
