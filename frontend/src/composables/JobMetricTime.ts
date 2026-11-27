/*
 * Copyright (c) 2026 Rackslab
 *
 * This file is part of Slurm-web.
 *
 * SPDX-License-Identifier: MIT
 */

import { DateTime } from 'luxon'

/* Formats of times in jobs metrics charts and time range settings, either
 * absolute times in 24-hour clock or relative times elapsed since the job start.
 * Precision is second or minute. */
export type JobMetricTimePrecision = 'second' | 'minute'

const DATE_FORMAT = 'dd LLL'

function clockFormat(precision: JobMetricTimePrecision): string {
  return precision === 'second' ? 'HH:mm:ss' : 'HH:mm'
}

/* Format absolute time of timestamp in seconds, with date when requested */
export function formatJobMetricClock(
  timestamp: number,
  precision: JobMetricTimePrecision,
  withDate = false
): string {
  const format = clockFormat(precision)
  return DateTime.fromSeconds(timestamp).toFormat(withDate ? `${DATE_FORMAT} ${format}` : format)
}

/* Format date of timestamp in seconds */
export function formatJobMetricDate(timestamp: number): string {
  return DateTime.fromSeconds(timestamp).toFormat(DATE_FORMAT)
}

/* Format time elapsed since the job start, from a duration in seconds:
 * +M:SS under an hour with second precision, +H:MM[:SS] otherwise, with
 * number of days for durations over a day (eg. +2d 3:15). */
export function formatJobMetricElapsed(elapsed: number, precision: JobMetricTimePrecision): string {
  const pad = (value: number) => value.toString().padStart(2, '0')
  const total = Math.max(0, Math.round(elapsed))
  const days = Math.floor(total / 86400)
  const hours = Math.floor((total % 86400) / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const seconds = total % 60
  const suffix = precision === 'second' ? `:${pad(seconds)}` : ''
  if (days) return `+${days}d ${hours}:${pad(minutes)}${suffix}`
  if (hours || precision === 'minute') return `+${hours}:${pad(minutes)}${suffix}`
  return `+${minutes}:${pad(seconds)}`
}

/* True when both timestamps in seconds are on different days */
export function jobMetricSpansDays(start: number, end: number): boolean {
  return !DateTime.fromSeconds(start).hasSame(DateTime.fromSeconds(end), 'day')
}
