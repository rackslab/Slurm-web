/*
 * Copyright (c) 2026 Rackslab
 *
 * This file is part of Slurm-web.
 *
 * SPDX-License-Identifier: MIT
 */

import { computed, toValue, watch } from 'vue'
import type { ComputedRef, MaybeRefOrGetter } from 'vue'
import { useClusterDataPoller } from '@/composables/DataPoller'
import type { ClusterDataPoller } from '@/composables/DataPoller'
import { useRuntimeStore } from '@/stores/runtime'
import type {
  JobMetricRange,
  JobMetricSeries,
  JobMetricUnit
} from '@/composables/charts/JobMetricLine'
import type { JobMetric, JobMetrics } from '@/composables/gateway/types/metrics'
import type { JobMetricsQuery } from '@/composables/gateway/types/metrics'
import type { SlurmJobDetail } from '@/composables/gateway/slurm/types'
import { jobAllocatedGPU } from '@/composables/gateway/slurm/job'

const JobMetricChartIds = ['cpu', 'memory', 'gpu', 'gpu-memory'] as const
export type JobMetricChartId = (typeof JobMetricChartIds)[number]

export function isJobMetricChartId(id: unknown): id is JobMetricChartId {
  return typeof id === 'string' && JobMetricChartIds.includes(id as JobMetricChartId)
}

/* Resource and kind of usage of job metric charts, combined in fullscreen view
 * navigation. */
export type JobMetricResource = 'cpu' | 'gpu'
export type JobMetricKind = 'usage' | 'memory'

export interface JobMetricChartDefinition {
  id: JobMetricChartId
  title: string
  /* Help to read values of the chart, displayed in fullscreen view */
  description: string
  resource: JobMetricResource
  kind: JobMetricKind
  unit: JobMetricUnit
  /* Main metric of the chart */
  metric: JobMetric
  series: { metric: JobMetric; label: string; color: string; dashed?: boolean }[]
  gpu?: boolean
}

export const JOB_METRIC_CHARTS: JobMetricChartDefinition[] = [
  {
    id: 'cpu',
    title: 'CPU usage',
    description:
      'Percentage of allocated CPUs busy running job processes (user and system time). 100% means all allocated CPUs are fully used.',
    resource: 'cpu',
    kind: 'usage',
    unit: 'percent',
    metric: 'cpu',
    series: [{ metric: 'cpu', label: 'CPU', color: 'rgba(59, 130, 246, 1)' }]
  },
  {
    id: 'memory',
    title: 'Memory usage',
    description:
      'Memory used by job processes. The dashed line is the memory allocated to the job, which processes cannot exceed.',
    resource: 'cpu',
    kind: 'memory',
    unit: 'bytes',
    metric: 'memory',
    series: [
      { metric: 'memory', label: 'Used', color: 'rgba(16, 185, 129, 1)' },
      {
        metric: 'memory_allocated',
        label: 'Allocated',
        color: 'rgba(107, 114, 128, 1)',
        dashed: true
      }
    ]
  },
  {
    id: 'gpu',
    title: 'GPU usage',
    description: 'Percentage of time allocated GPUs are busy running computations.',
    resource: 'gpu',
    kind: 'usage',
    unit: 'percent',
    metric: 'gpu',
    series: [{ metric: 'gpu', label: 'GPU', color: 'rgba(168, 85, 247, 1)' }],
    gpu: true
  },
  {
    id: 'gpu-memory',
    title: 'GPU memory usage',
    description: 'Percentage of allocated GPUs memory used by the job.',
    resource: 'gpu',
    kind: 'memory',
    unit: 'percent',
    metric: 'gpu_memory',
    series: [{ metric: 'gpu_memory', label: 'GPU memory', color: 'rgba(236, 72, 153, 1)' }],
    gpu: true
  }
]

/* Delay after job end during which metrics are still polled, so the last samples
 * scraped by Prometheus after the end of the job are retrieved. */
const FINISHED_JOB_POLLING_DELAY = 2 * 60 * 1000

/* Options of job metrics charts: run of requeued job (1-based index of runs sorted
 * by submission time, latest run when undefined). */
export interface JobMetricsChartsOptions {
  run?: number
}

export interface JobMetricsCharts {
  metrics: ClusterDataPoller<JobMetrics>
  displayedCharts: ComputedRef<JobMetricChartDefinition[]>
  range: ComputedRef<JobMetricRange>
  chartSeries: (chart: JobMetricChartDefinition) => JobMetricSeries[]
}

/* Poll metrics of the given job and select the charts to display, depending on
 * the availability of jobs metrics on the cluster and the job resources. The job may be
 * undefined while it is not loaded yet. With a requeued job, the job is the run given
 * in options. */
export function useJobMetricsCharts(
  cluster: MaybeRefOrGetter<string>,
  id: MaybeRefOrGetter<number>,
  job: MaybeRefOrGetter<SlurmJobDetail | undefined>,
  options?: MaybeRefOrGetter<JobMetricsChartsOptions>
): JobMetricsCharts {
  const runtimeStore = useRuntimeStore()

  function query(): JobMetricsQuery {
    const _options = toValue(options)
    return {
      job: toValue(id),
      run: _options?.run
    }
  }

  const metrics = useClusterDataPoller<JobMetrics>(toValue(cluster), 'job_metrics', 30000, query())

  /* True when jobs metrics are available on the cluster */
  const available = computed(
    (): boolean => runtimeStore.getCluster(toValue(cluster))?.metrics.jobs ?? false
  )

  /* GPU charts are displayed only for jobs with allocated GPUs */
  const hasGPU = computed(() => {
    const _job = toValue(job)
    return _job !== undefined && jobAllocatedGPU(_job) > 0
  })

  const displayedCharts = computed(() =>
    available.value ? JOB_METRIC_CHARTS.filter((chart) => !chart.gpu || hasGPU.value) : []
  )

  /* Range of x-axis, from job start to job end or now for running jobs. */
  const range = computed((): JobMetricRange => {
    const now = Date.now()
    const _job = toValue(job)
    if (!_job) return { min: now, max: now }
    const end = _job.time.end && _job.time.end * 1000 < now ? _job.time.end * 1000 : now
    return { min: _job.time.start * 1000, max: end }
  })

  /* True when job is terminated for long enough to get all its metrics. */
  function jobFinished(): boolean {
    const _job = toValue(job)
    return (
      _job !== undefined &&
      _job.time.end > 0 &&
      _job.time.end * 1000 + FINISHED_JOB_POLLING_DELAY < Date.now()
    )
  }

  /* Metrics of finished jobs do not change anymore, stop polling them once
   * loaded. */
  watch(
    () => metrics.data.value,
    () => {
      if (metrics.loaded.value && jobFinished()) {
        metrics.pause()
      }
    }
  )

  function chartSeries(chart: JobMetricChartDefinition): JobMetricSeries[] {
    return chart.series.map((serie) => ({
      label: serie.label,
      color: serie.color,
      dashed: serie.dashed,
      values: metrics.data.value?.[serie.metric] ?? []
    }))
  }

  watch(
    () => toValue(cluster),
    (newCluster) => {
      metrics.setCluster(newCluster)
    }
  )
  /* Restart polling only when the query actually changes. */
  watch(
    () => JSON.stringify(query()),
    () => {
      metrics.setParam(query())
    }
  )

  return { metrics, displayedCharts, range, chartSeries }
}
