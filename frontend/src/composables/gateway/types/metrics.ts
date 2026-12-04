/*
 * Copyright (c) 2026 Rackslab
 *
 * This file is part of Slurm-web.
 *
 * SPDX-License-Identifier: MIT
 */

export type MetricValue = [number, number]

const MetricRanges = ['week', 'day', 'hour'] as const
export type MetricRange = (typeof MetricRanges)[number]

export type MetricResourceState =
  | 'idle'
  | 'mixed'
  | 'allocated'
  | 'drain'
  | 'down'
  | 'error'
  | 'fail'
  | 'unknown'

export type MetricJobState =
  | 'running'
  | 'pending'
  | 'completing'
  | 'completed'
  | 'cancelled'
  | 'suspended'
  | 'preempted'
  | 'failed'
  | 'timeout'
  | 'node_fail'
  | 'boot_fail'
  | 'deadline'
  | 'out_of_memory'
  | 'unknown'

export type MetricCacheResult = 'hit' | 'miss'

/* Metrics of resources usage by individual jobs:
 * - cpu: CPU usage in percent of allocated CPUs
 * - memory: memory usage in bytes
 * - memory_allocated: memory allocated to the job in bytes
 * - gpu: GPU usage in percent, averaged over allocated GPUs
 * - gpu_memory: GPU memory usage in percent, averaged over allocated GPUs
 */
export type JobMetric = 'cpu' | 'memory' | 'memory_allocated' | 'gpu' | 'gpu_memory'
export type JobMetrics = Partial<Record<JobMetric, MetricValue[]>>

/* Series of a job metric for a node, or for a GPU of a node with GPU metrics */
export interface JobMetricDetailSeries {
  node: string
  gpu?: string
  values: MetricValue[]
}
export type JobMetricsDetail = Partial<Record<JobMetric, JobMetricDetailSeries[]>>

/* Query of job metrics, with run of requeued job (1-based index of runs sorted by
 * submission time, latest run when undefined), optional detail per node or GPU and
 * time range in timestamps (seconds). */
export interface JobMetricsQuery {
  job: number
  run?: number
  detail?: boolean
  start?: number
  end?: number
}

/* Summary of resources usage by a job over its lifetime, in percent of resources
 * allocated to the job, or null when no data is available:
 * - cpu: average CPU usage
 * - memory_peak: highest memory usage
 * - memory_average: average memory usage
 * - gpu: average GPU usage, averaged over allocated GPUs
 * - gpu_memory_peak: highest GPU memory usage, averaged over allocated GPUs
 * - gpu_memory_average: average GPU memory usage, averaged over allocated GPUs
 * All values are missing when the job is not started yet. */
export type JobMetricsSummaryKey =
  | 'cpu'
  | 'memory_peak'
  | 'memory_average'
  | 'gpu'
  | 'gpu_memory_peak'
  | 'gpu_memory_average'
export type JobMetricsSummary = Partial<Record<JobMetricsSummaryKey, number | null>>

/* Query of job metrics summary, with run of requeued job (1-based index of runs
 * sorted by submission time, latest run when undefined). */
export interface JobMetricsSummaryQuery {
  job: number
  run?: number
}

export function isMetricRange(range: unknown): range is MetricRange {
  return typeof range === 'string' && MetricRanges.includes(range as MetricRange)
}
