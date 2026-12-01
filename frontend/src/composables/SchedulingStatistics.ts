/*
 * Copyright (c) 2026 Rackslab
 *
 * This file is part of Slurm-web.
 *
 * SPDX-License-Identifier: MIT
 */

import type { SlurmOptionalNumber } from '@/composables/gateway/slurm/types'
import type { SlurmDiagStatistics } from '@/composables/gateway/slurm/types'
import { representDuration } from '@/composables/TimeDuration'

/* Kind of value of a scheduling statistic, used to select its representation. */
export type SchedulingMetricUnit = 'count' | 'microseconds' | 'timestamp' | 'boolean'

/* How the variation of a scheduling statistic between two results is evaluated:
 * 'increase-bad' when an increase reveals a degradation (eg. longer cycles,
 * growing queues), 'neutral' otherwise. Statistics without trend do not report
 * variations. */
export type SchedulingTrendKind = 'neutral' | 'increase-bad'

export interface SchedulingMetric {
  key: keyof SlurmDiagStatistics
  label: string
  unit: SchedulingMetricUnit
  trend?: SchedulingTrendKind
  help: string
}

export interface SchedulingTrend {
  change: string
  direction: 'increase' | 'decrease'
  tone: 'good' | 'bad' | 'neutral'
}

export interface SchedulingSection {
  id: string
  title: string
  description: string
  metrics: SchedulingMetric[]
}

export interface SchedulingExitReason {
  key: string
  label: string
  help: string
}

export const schedulingSections: SchedulingSection[] = [
  {
    id: 'controller',
    title: 'Controller',
    description: 'Activity of Slurm controller daemon (slurmctld) threads and internal queues.',
    metrics: [
      {
        key: 'server_thread_count',
        label: 'Server threads',
        unit: 'count',
        trend: 'increase-bad',
        help:
          'Number of current active slurmctld threads. A high number of threads, close to ' +
          'the maximum of 256, indicates the controller is overloaded by requests (RPC) ' +
          'and reacts slowly.'
      },
      {
        key: 'agent_queue_size',
        label: 'Agent queue size',
        unit: 'count',
        trend: 'increase-bad',
        help:
          'Number of enqueued outgoing RPC requests in an internal retry list, typically ' +
          'messages sent by the controller to compute nodes. A growing value can reveal ' +
          'unresponsive compute nodes or network issues.'
      },
      {
        key: 'agent_count',
        label: 'Agents',
        unit: 'count',
        trend: 'neutral',
        help:
          'Number of agent threads. Agents are spawned by the controller to send messages ' +
          'to compute nodes, for example to launch or terminate jobs.'
      },
      {
        key: 'agent_thread_count',
        label: 'Agent threads',
        unit: 'count',
        trend: 'neutral',
        help: 'Total number of active threads created by all agent threads.'
      },
      {
        key: 'dbd_agent_queue_size',
        label: 'DBD agent queue size',
        unit: 'count',
        trend: 'increase-bad',
        help:
          'Number of messages for SlurmDBD that are queued. This value should be close to ' +
          'zero. A growing value indicates the accounting database daemon is unreachable ' +
          'or overloaded, in which case accounting messages may be lost when the queue ' +
          'limit is reached.'
      },
      {
        key: 'gettimeofday_latency',
        label: 'Time syscall latency',
        unit: 'microseconds',
        help:
          'Latency of 1000 calls to the gettimeofday() system call, as measured at ' +
          'controller startup. High values can explain slow scheduling performances due ' +
          'to slow time measurements on the controller host.'
      }
    ]
  },
  {
    id: 'jobs',
    title: 'Jobs',
    description: 'Jobs counters since last statistics reset.',
    metrics: [
      {
        key: 'jobs_submitted',
        label: 'Submitted',
        unit: 'count',
        trend: 'neutral',
        help: 'Number of jobs submitted since last statistics reset.'
      },
      {
        key: 'jobs_started',
        label: 'Started',
        unit: 'count',
        trend: 'neutral',
        help:
          'Number of jobs started since last statistics reset, including jobs started by ' +
          'the backfill scheduler.'
      },
      {
        key: 'jobs_completed',
        label: 'Completed',
        unit: 'count',
        trend: 'neutral',
        help: 'Number of jobs completed since last statistics reset.'
      },
      {
        key: 'jobs_canceled',
        label: 'Canceled',
        unit: 'count',
        trend: 'neutral',
        help: 'Number of jobs canceled since last statistics reset.'
      },
      {
        key: 'jobs_failed',
        label: 'Failed',
        unit: 'count',
        trend: 'increase-bad',
        help:
          'Number of jobs failed due to slurmd or other internal issues since last ' +
          'statistics reset.'
      },
      {
        key: 'jobs_pending',
        label: 'Pending',
        unit: 'count',
        trend: 'neutral',
        help: 'Number of jobs currently pending in queue.'
      },
      {
        key: 'jobs_running',
        label: 'Running',
        unit: 'count',
        trend: 'neutral',
        help: 'Number of jobs currently running.'
      }
    ]
  },
  {
    id: 'main',
    title: 'Main scheduler',
    description:
      'The main scheduler is triggered by events (job submission or termination, ' +
      'configuration changes) and periodically. It tries to start jobs in strict ' +
      'priority order.',
    metrics: [
      {
        key: 'schedule_cycle_last',
        label: 'Last cycle',
        unit: 'microseconds',
        trend: 'increase-bad',
        help: 'Execution time of the last main scheduling cycle.'
      },
      {
        key: 'schedule_cycle_max',
        label: 'Max cycle',
        unit: 'microseconds',
        trend: 'increase-bad',
        help: 'Execution time of the longest main scheduling cycle since last statistics reset.'
      },
      {
        key: 'schedule_cycle_mean',
        label: 'Mean cycle',
        unit: 'microseconds',
        trend: 'increase-bad',
        help: 'Mean execution time of main scheduling cycles since last statistics reset.'
      },
      {
        key: 'schedule_cycle_total',
        label: 'Total cycles',
        unit: 'count',
        trend: 'neutral',
        help: 'Number of main scheduling cycles since last statistics reset.'
      },
      {
        key: 'schedule_cycle_per_minute',
        label: 'Cycles per minute',
        unit: 'count',
        trend: 'neutral',
        help: 'Number of main scheduling cycles executed per minute.'
      },
      {
        key: 'schedule_cycle_mean_depth',
        label: 'Mean depth',
        unit: 'count',
        trend: 'neutral',
        help:
          'Mean number of jobs processed in main scheduling cycles. The depth of cycles ' +
          'can be limited by default_queue_depth parameter of SchedulerParameters.'
      },
      {
        key: 'schedule_queue_length',
        label: 'Queue length',
        unit: 'count',
        trend: 'neutral',
        help: 'Number of jobs pending in queue.'
      }
    ]
  },
  {
    id: 'backfill',
    title: 'Backfill scheduler',
    description:
      'The backfill scheduler periodically considers all pending jobs and starts lower ' +
      'priority jobs when this does not delay the expected start time of higher priority ' +
      'jobs.',
    metrics: [
      {
        key: 'bf_active',
        label: 'Active',
        unit: 'boolean',
        help: 'Whether the backfill scheduler is currently running.'
      },
      {
        key: 'bf_backfilled_jobs',
        label: 'Backfilled jobs',
        unit: 'count',
        trend: 'neutral',
        help: 'Number of jobs started through backfilling since last controller startup.'
      },
      {
        key: 'bf_last_backfilled_jobs',
        label: 'Backfilled since reset',
        unit: 'count',
        trend: 'neutral',
        help: 'Number of jobs started through backfilling since last statistics reset.'
      },
      {
        key: 'bf_backfilled_het_jobs',
        label: 'Backfilled heterogeneous jobs',
        unit: 'count',
        trend: 'neutral',
        help:
          'Number of heterogeneous job components started through backfilling since last ' +
          'controller startup.'
      },
      {
        key: 'bf_cycle_counter',
        label: 'Total cycles',
        unit: 'count',
        trend: 'neutral',
        help: 'Number of backfill scheduling cycles since last statistics reset.'
      },
      {
        key: 'bf_cycle_last',
        label: 'Last cycle',
        unit: 'microseconds',
        trend: 'increase-bad',
        help: 'Execution time of the last backfill scheduling cycle.'
      },
      {
        key: 'bf_cycle_max',
        label: 'Max cycle',
        unit: 'microseconds',
        trend: 'increase-bad',
        help:
          'Execution time of the longest backfill scheduling cycle since last statistics ' +
          'reset. Cycles are limited by bf_max_time parameter of SchedulerParameters.'
      },
      {
        key: 'bf_cycle_mean',
        label: 'Mean cycle',
        unit: 'microseconds',
        trend: 'increase-bad',
        help: 'Mean execution time of backfill scheduling cycles since last statistics reset.'
      },
      {
        key: 'bf_last_depth',
        label: 'Last depth',
        unit: 'count',
        trend: 'neutral',
        help:
          'Number of jobs processed during the last backfill scheduling cycle, including ' +
          'jobs skipped because of their configuration (ex: dependencies, limits).'
      },
      {
        key: 'bf_last_depth_try',
        label: 'Last depth (try)',
        unit: 'count',
        trend: 'neutral',
        help:
          'Number of jobs processed during the last backfill scheduling cycle that had a ' +
          'chance to start using available resources. These jobs are more expensive to ' +
          'process.'
      },
      {
        key: 'bf_depth_mean',
        label: 'Mean depth',
        unit: 'count',
        trend: 'neutral',
        help:
          'Mean number of eligible jobs processed during backfill scheduling cycles since ' +
          'last statistics reset.'
      },
      {
        key: 'bf_depth_mean_try',
        label: 'Mean depth (try)',
        unit: 'count',
        trend: 'neutral',
        help:
          'Mean number of jobs the backfill scheduler attempted to schedule during ' +
          'backfill scheduling cycles since last statistics reset.'
      },
      {
        key: 'bf_queue_len',
        label: 'Queue length',
        unit: 'count',
        trend: 'neutral',
        help: 'Number of jobs pending to be processed by the last backfill scheduling cycle.'
      },
      {
        key: 'bf_queue_len_mean',
        label: 'Mean queue length',
        unit: 'count',
        trend: 'neutral',
        help:
          'Mean number of jobs pending to be processed by backfill scheduling cycles since ' +
          'last statistics reset.'
      },
      {
        key: 'bf_table_size',
        label: 'Table size',
        unit: 'count',
        trend: 'neutral',
        help:
          'Number of different time slots tested by the backfill scheduler in its last ' +
          'cycle. It is limited by bf_node_space_size parameter of SchedulerParameters.'
      },
      {
        key: 'bf_table_size_mean',
        label: 'Mean table size',
        unit: 'count',
        trend: 'neutral',
        help:
          'Mean number of different time slots tested by the backfill scheduler since ' +
          'last statistics reset.'
      },
      {
        key: 'bf_when_last_cycle',
        label: 'Last cycle end',
        unit: 'timestamp',
        help: 'Time when the last backfill scheduling cycle ended.'
      }
    ]
  }
]

export const scheduleExitReasons: SchedulingExitReason[] = [
  {
    key: 'end_job_queue',
    label: 'End of job queue',
    help: 'Number of main scheduling cycles ended because all jobs in queue have been tested.'
  },
  {
    key: 'default_queue_depth',
    label: 'Queue depth limit',
    help:
      'Number of main scheduling cycles ended because the maximum number of jobs to test ' +
      '(default_queue_depth parameter of SchedulerParameters) has been reached.'
  },
  {
    key: 'max_job_start',
    label: 'Started jobs limit',
    help:
      'Number of main scheduling cycles ended because the maximum number of jobs to start ' +
      'in a cycle (sched_max_job_start parameter of SchedulerParameters) has been reached.'
  },
  {
    key: 'max_rpc_cnt',
    label: 'RPC count limit',
    help:
      'Number of main scheduling cycles ended because the number of pending RPC exceeded ' +
      'max_rpc_cnt parameter of SchedulerParameters.'
  },
  {
    key: 'max_sched_time',
    label: 'Scheduling time limit',
    help:
      'Number of main scheduling cycles ended because the maximum allowed time ' +
      '(max_sched_time parameter of SchedulerParameters) has been reached.'
  },
  {
    key: 'licenses',
    label: 'Licenses',
    help: 'Number of main scheduling cycles ended because of jobs blocked on licenses.'
  }
]

export const backfillExitReasons: SchedulingExitReason[] = [
  {
    key: 'end_job_queue',
    label: 'End of job queue',
    help: 'Number of backfill scheduling cycles ended because all jobs in queue have been tested.'
  },
  {
    key: 'bf_max_job_start',
    label: 'Started jobs limit',
    help:
      'Number of backfill scheduling cycles ended because the maximum number of jobs to ' +
      'start (bf_max_job_start parameter of SchedulerParameters) has been reached.'
  },
  {
    key: 'bf_max_job_test',
    label: 'Tested jobs limit',
    help:
      'Number of backfill scheduling cycles ended because the maximum number of jobs to ' +
      'test (bf_max_job_test parameter of SchedulerParameters) has been reached.'
  },
  {
    key: 'bf_max_time',
    label: 'Time limit',
    help:
      'Number of backfill scheduling cycles ended because the maximum allowed time ' +
      '(bf_max_time parameter of SchedulerParameters) has been reached.'
  },
  {
    key: 'bf_node_space_size',
    label: 'Node space size limit',
    help:
      'Number of backfill scheduling cycles ended because the maximum number of time ' +
      'slots (bf_node_space_size parameter of SchedulerParameters) has been reached.'
  },
  {
    key: 'state_changed',
    label: 'State changed',
    help:
      'Number of backfill scheduling cycles ended because of changes in the state of jobs, ' +
      'nodes or other resources during the cycle.'
  },
  {
    key: 'node_unavail',
    label: 'Node unavailable',
    help: 'Number of backfill scheduling cycles ended because a node became unavailable.'
  },
  {
    key: 'config_changed',
    label: 'Configuration changed',
    help: 'Number of backfill scheduling cycles ended because of Slurm configuration changes.'
  },
  {
    key: 'part_changed',
    label: 'Partition changed',
    help: 'Number of backfill scheduling cycles ended because of partitions changes.'
  },
  {
    key: 'node_changed',
    label: 'Node changed',
    help: 'Number of backfill scheduling cycles ended because of nodes changes.'
  },
  {
    key: 'job_changed',
    label: 'Job changed',
    help: 'Number of backfill scheduling cycles ended because of jobs changes.'
  },
  {
    key: 'resv_changed',
    label: 'Reservation changed',
    help: 'Number of backfill scheduling cycles ended because of reservations changes.'
  }
]

/* Return a human readable representation of a duration in microseconds. */
export function representMicroseconds(value: number): string {
  if (value < 1000) return `${value} µs`
  if (value < 1000000) return `${parseFloat((value / 1000).toFixed(1))} ms`
  return `${parseFloat((value / 1000000).toFixed(2))} s`
}

function optionalNumber(value: unknown): SlurmOptionalNumber | undefined {
  if (typeof value === 'number') return { set: true, infinite: false, number: value }
  if (value && typeof value === 'object' && 'number' in value) return value as SlurmOptionalNumber
  return undefined
}

/* Return a human readable representation of the time elapsed between the given
 * timestamp and the reference timestamp. Seconds are omitted when elapsed time
 * exceeds one minute. */
export function representTimestampAgo(value: unknown, reference: unknown): string {
  const timestamp = optionalNumber(value)
  const now = optionalNumber(reference)
  if (!timestamp || !timestamp.set || !timestamp.number || !now || !now.set) return ''
  if (now.number <= timestamp.number) return 'just now'
  const elapsed = now.number - timestamp.number
  const end = elapsed < 60 ? now : { ...now, number: now.number - (elapsed % 60) }
  return `${representDuration(timestamp, end)} ago`
}

/* Return a human readable representation of a scheduling statistic value. */
export function representSchedulingMetric(value: unknown, unit: SchedulingMetricUnit): string {
  if (value === undefined || value === null) return '-'
  switch (unit) {
    case 'boolean':
      return value ? 'Yes' : 'No'
    case 'microseconds':
      return typeof value === 'number' ? representMicroseconds(value) : '-'
    case 'timestamp': {
      const timestamp = optionalNumber(value)
      if (!timestamp || !timestamp.set || !timestamp.number) return '-'
      return new Date(timestamp.number * 1000).toLocaleString()
    }
    default:
      return String(value)
  }
}

/* Return the variation of a scheduling statistic between previous and current
 * values, or undefined when there is no variation to report. */
export function representSchedulingTrend(
  value: unknown,
  previousValue: unknown,
  unit: SchedulingMetricUnit,
  trend?: SchedulingTrendKind
): SchedulingTrend | undefined {
  if (!trend || typeof value !== 'number' || typeof previousValue !== 'number') return undefined
  const delta = value - previousValue
  if (delta === 0) return undefined
  const direction = delta > 0 ? 'increase' : 'decrease'
  let tone: SchedulingTrend['tone'] = 'neutral'
  if (trend === 'increase-bad') tone = delta > 0 ? 'bad' : 'good'
  const change =
    unit === 'microseconds' ? representMicroseconds(Math.abs(delta)) : String(Math.abs(delta))
  return { change, direction, tone }
}

/* Return true if both scheduling statistics results are available and can be
 * compared, ie. statistics have not been reset in between. */
export function isComparable(
  current?: SlurmDiagStatistics,
  previous?: SlurmDiagStatistics
): boolean {
  if (!current || !previous) return false
  const currentStart = optionalNumber(current.req_time_start)
  const previousStart = optionalNumber(previous.req_time_start)
  if (!currentStart || !previousStart) return false
  return currentStart.number === previousStart.number
}
