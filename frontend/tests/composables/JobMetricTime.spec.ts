import { describe, expect, test } from 'vitest'
import { DateTime } from 'luxon'
import {
  formatJobMetricClock,
  formatJobMetricDate,
  formatJobMetricElapsed,
  jobMetricSpansDays
} from '@/composables/JobMetricTime'

function local(iso: string): number {
  return DateTime.fromISO(iso).toSeconds()
}

describe('formatJobMetricClock', () => {
  test('24-hour clock with minutes or seconds', () => {
    expect(formatJobMetricClock(local('2026-11-30T21:19:42'), 'minute')).toBe('21:19')
    expect(formatJobMetricClock(local('2026-11-30T09:19:42'), 'second')).toBe('09:19:42')
  })
  test('with date', () => {
    expect(formatJobMetricClock(local('2026-11-30T21:19:42'), 'minute', true)).toBe('30 Nov 21:19')
  })
})

describe('formatJobMetricDate', () => {
  test('day and month', () => {
    expect(formatJobMetricDate(local('2026-12-01T21:19:42'))).toBe('01 Dec')
  })
})

describe('formatJobMetricElapsed', () => {
  test('minutes and seconds under an hour', () => {
    expect(formatJobMetricElapsed(0, 'second')).toBe('+0:00')
    expect(formatJobMetricElapsed(195, 'second')).toBe('+3:15')
  })
  test('hours and minutes', () => {
    expect(formatJobMetricElapsed(195, 'minute')).toBe('+0:03')
    expect(formatJobMetricElapsed(3900, 'minute')).toBe('+1:05')
    expect(formatJobMetricElapsed(3915, 'second')).toBe('+1:05:15')
  })
  test('days', () => {
    expect(formatJobMetricElapsed(3 * 86400, 'minute')).toBe('+3d 0:00')
    expect(formatJobMetricElapsed(86400 + 3900 + 15, 'second')).toBe('+1d 1:05:15')
  })
})

describe('jobMetricSpansDays', () => {
  test('same or different days', () => {
    expect(jobMetricSpansDays(local('2026-11-30T00:00:00'), local('2026-11-30T23:59:59'))).toBe(
      false
    )
    expect(jobMetricSpansDays(local('2026-11-30T23:50:00'), local('2026-12-01T00:10:00'))).toBe(
      true
    )
  })
})
