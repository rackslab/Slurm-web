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
import {
  JOB_METRIC_CHARTS,
  JOB_METRICS_POLLING_INTERVAL,
  jobMetricsFinished
} from '@/composables/JobMetricsCharts'
import type { JobMetricChartId } from '@/composables/JobMetricsCharts'
import type {
  JobMetricsSummary,
  JobMetricsSummaryKey,
  JobMetricsSummaryQuery
} from '@/composables/gateway/types/metrics'
import type { SlurmJobDetail } from '@/composables/gateway/slurm/types'
import { jobAllocatedGPU } from '@/composables/gateway/slurm/job'

export interface JobMetricsSummaryTileDefinition {
  id: string
  label: string
  /* Explanation of how the value is computed */
  help: string
  /* Main value of the tile */
  key: JobMetricsSummaryKey
  /* Optional secondary value of the tile, with its label */
  secondary?: { key: JobMetricsSummaryKey; label: string }
  /* Chart of the same metric, whose color is reused in tile */
  chart: JobMetricChartId
  gpu?: boolean
}

export const JOB_METRICS_SUMMARY_TILES: JobMetricsSummaryTileDefinition[] = [
  {
    id: 'cpu',
    label: 'CPU',
    help: 'Average usage of allocated CPUs over the job lifetime: CPU time consumed by job processes (user and system) divided by the number of allocated CPUs and the elapsed time.',
    key: 'cpu',
    chart: 'cpu'
  },
  {
    id: 'memory',
    label: 'Memory peak',
    help: 'Highest memory used by the job processes, summed over all its nodes, in percent of memory allocated to the job. The average over the job lifetime is given below. Memory must be requested for the peak.',
    key: 'memory_peak',
    secondary: { key: 'memory_average', label: 'avg' },
    chart: 'memory'
  },
  {
    id: 'gpu',
    label: 'GPU',
    help: 'Average percentage of time allocated GPUs are busy running computations over the job lifetime, averaged over allocated GPUs.',
    key: 'gpu',
    chart: 'gpu',
    gpu: true
  },
  {
    id: 'gpu-memory',
    label: 'GPU memory peak',
    help: 'Highest percentage of allocated GPUs memory used by the job, averaged over allocated GPUs. The average over the job lifetime is given below.',
    key: 'gpu_memory_peak',
    secondary: { key: 'gpu_memory_average', label: 'avg' },
    chart: 'gpu-memory',
    gpu: true
  }
]

export interface JobMetricsSummaryTile {
  id: string
  label: string
  help: string
  color: string
  /* Value in percent, null when no data is available, undefined while loading */
  value: number | null | undefined
  secondary?: { label: string; value: number | null | undefined }
}

export interface JobMetricsSummaryTiles {
  summary: ClusterDataPoller<JobMetricsSummary>
  tiles: ComputedRef<JobMetricsSummaryTile[]>
}

/* Return color of the main series of the given chart */
function chartColor(id: JobMetricChartId): string {
  return JOB_METRIC_CHARTS.find((chart) => chart.id === id)?.series[0].color ?? 'gray'
}

/* Poll summary of resources usage by the given job and select the tiles to display,
 * GPU tiles being displayed only for jobs with allocated GPUs. The job may be
 * undefined while it is not loaded yet. With a requeued job, the job is the given
 * run. */
export function useJobMetricsSummary(
  cluster: MaybeRefOrGetter<string>,
  id: MaybeRefOrGetter<number>,
  job: MaybeRefOrGetter<SlurmJobDetail | undefined>,
  run?: MaybeRefOrGetter<number | undefined>
): JobMetricsSummaryTiles {
  function query(): JobMetricsSummaryQuery {
    const _run = toValue(run)
    return _run === undefined ? { job: toValue(id) } : { job: toValue(id), run: _run }
  }

  const summary = useClusterDataPoller<JobMetricsSummary>(
    toValue(cluster),
    'job_metrics_summary',
    JOB_METRICS_POLLING_INTERVAL,
    query()
  )

  const hasGPU = computed(() => {
    const _job = toValue(job)
    return _job !== undefined && jobAllocatedGPU(_job) > 0
  })

  /* Return value of the given key in loaded summary, undefined while loading. */
  function value(key: JobMetricsSummaryKey): number | null | undefined {
    if (!summary.loaded.value) return undefined
    const result = summary.data.value?.[key]
    return typeof result === 'number' ? result : null
  }

  const tiles = computed((): JobMetricsSummaryTile[] =>
    JOB_METRICS_SUMMARY_TILES.filter((tile) => !tile.gpu || hasGPU.value).map((tile) => ({
      id: tile.id,
      label: tile.label,
      help: tile.help,
      color: chartColor(tile.chart),
      value: value(tile.key),
      secondary: tile.secondary
        ? { label: tile.secondary.label, value: value(tile.secondary.key) }
        : undefined
    }))
  )

  /* Summary of finished jobs does not change anymore, stop polling once loaded. */
  watch(
    () => summary.data.value,
    () => {
      if (summary.loaded.value && jobMetricsFinished(toValue(job))) {
        summary.pause()
      }
    }
  )

  watch(
    () => toValue(cluster),
    (newCluster) => {
      summary.setCluster(newCluster)
    }
  )
  /* Restart polling only when the query actually changes. */
  watch(
    () => JSON.stringify(query()),
    () => {
      summary.setParam(query())
    }
  )

  return { summary, tiles }
}
