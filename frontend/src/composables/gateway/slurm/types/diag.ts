/*
 * Copyright (c) 2026 Rackslab
 *
 * This file is part of Slurm-web.
 *
 * SPDX-License-Identifier: MIT
 */

import type { SlurmOptionalNumber } from './basics'

/* Slurm scheduling statistics, as reported by slurmctld (similarly to sdiag),
 * restricted to the fields selected by Slurm-web agent default filters. */
export interface SlurmDiagStatistics {
  req_time: SlurmOptionalNumber
  req_time_start: SlurmOptionalNumber
  server_thread_count: number
  agent_queue_size: number
  agent_count: number
  agent_thread_count: number
  dbd_agent_queue_size: number
  gettimeofday_latency: number
  schedule_cycle_max: number
  schedule_cycle_last: number
  schedule_cycle_sum: number
  schedule_cycle_total: number
  schedule_cycle_mean: number
  schedule_cycle_mean_depth: number
  schedule_cycle_per_minute: number
  schedule_cycle_depth: number
  schedule_exit: Record<string, number>
  schedule_queue_length: number
  jobs_submitted: number
  jobs_started: number
  jobs_completed: number
  jobs_canceled: number
  jobs_failed: number
  jobs_pending: number
  jobs_running: number
  job_states_ts: SlurmOptionalNumber
  bf_backfilled_jobs: number
  bf_last_backfilled_jobs: number
  bf_backfilled_het_jobs: number
  bf_cycle_counter: number
  bf_cycle_mean: number
  bf_depth_mean: number
  bf_depth_mean_try: number
  bf_cycle_sum: number
  bf_cycle_last: number
  bf_cycle_max: number
  bf_exit: Record<string, number>
  bf_last_depth: number
  bf_last_depth_try: number
  bf_depth_sum: number
  bf_depth_try_sum: number
  bf_queue_len: number
  bf_queue_len_mean: number
  bf_queue_len_sum: number
  bf_table_size: number
  bf_table_size_sum: number
  bf_table_size_mean: number
  bf_when_last_cycle: SlurmOptionalNumber
  bf_active: boolean
}
