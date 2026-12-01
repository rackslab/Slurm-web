import { describe, test, expect } from 'vitest'
import {
  isComparable,
  representSchedulingTrend,
  representMicroseconds,
  representSchedulingMetric,
  representTimestampAgo,
  schedulingSections,
  scheduleExitReasons,
  backfillExitReasons
} from '@/composables/SchedulingStatistics'
import type { SlurmDiagStatistics } from '@/composables/gateway/slurm/types'
import diag from '../assets/diag.json'

describe('SchedulingStatistics', () => {
  test('represent microseconds', () => {
    expect(representMicroseconds(0)).toBe('0 µs')
    expect(representMicroseconds(187)).toBe('187 µs')
    expect(representMicroseconds(1000)).toBe('1 ms')
    expect(representMicroseconds(52371)).toBe('52.4 ms')
    expect(representMicroseconds(6615840)).toBe('6.62 s')
  })
  test('represent scheduling metrics', () => {
    expect(representSchedulingMetric(12, 'count')).toBe('12')
    expect(representSchedulingMetric(true, 'boolean')).toBe('Yes')
    expect(representSchedulingMetric(false, 'boolean')).toBe('No')
    expect(representSchedulingMetric(2310, 'microseconds')).toBe('2.3 ms')
    expect(representSchedulingMetric(undefined, 'count')).toBe('-')
    expect(representSchedulingMetric({ set: false, infinite: false, number: 0 }, 'timestamp')).toBe(
      '-'
    )
    expect(
      representSchedulingMetric({ set: true, infinite: false, number: 1796112000 }, 'timestamp')
    ).toBe(new Date(1796112000 * 1000).toLocaleString())
  })
  test('represent timestamp ago', () => {
    const now = { set: true, infinite: false, number: 100000 }
    expect(representTimestampAgo({ set: true, infinite: false, number: 100000 - 90 }, now)).toBe(
      '1 minute ago'
    )
    expect(representTimestampAgo({ set: true, infinite: false, number: 100000 }, now)).toBe(
      'just now'
    )
    expect(representTimestampAgo({ set: false, infinite: false, number: 0 }, now)).toBe('')
    // Plain numbers are also supported
    expect(representTimestampAgo(100000 - 3600, 100000)).toBe('1 hour ago')
    // Seconds are kept below one minute, omitted above
    expect(representTimestampAgo(100000 - 59, 100000)).toBe('59 seconds ago')
    expect(representTimestampAgo(100000 - (9 * 3600 + 57 * 60 + 55), 100000)).toBe(
      '9 hours 57 minutes ago'
    )
  })
  test('all metrics are present in gateway asset', () => {
    for (const section of schedulingSections) {
      for (const metric of section.metrics) {
        expect(diag).toHaveProperty(metric.key)
        expect(metric.help.length).toBeGreaterThan(0)
      }
    }
  })
  test('all exit reasons in gateway asset have help', () => {
    const mainKeys = scheduleExitReasons.map((reason) => reason.key)
    for (const key of Object.keys(diag.schedule_exit)) {
      expect(mainKeys).toContain(key)
    }
    const backfillKeys = backfillExitReasons.map((reason) => reason.key)
    for (const key of Object.keys(diag.bf_exit)) {
      expect(backfillKeys).toContain(key)
    }
  })
  test('represent scheduling trends', () => {
    expect(representSchedulingTrend(15, 12, 'count', 'neutral')).toStrictEqual({
      change: '3',
      direction: 'increase',
      tone: 'neutral'
    })
    expect(representSchedulingTrend(10, 12, 'count', 'neutral')).toStrictEqual({
      change: '2',
      direction: 'decrease',
      tone: 'neutral'
    })
    expect(representSchedulingTrend(3400, 2200, 'microseconds', 'increase-bad')).toStrictEqual({
      change: '1.2 ms',
      direction: 'increase',
      tone: 'bad'
    })
    expect(representSchedulingTrend(2200, 3400, 'microseconds', 'increase-bad')).toStrictEqual({
      change: '1.2 ms',
      direction: 'decrease',
      tone: 'good'
    })
    // No variation
    expect(representSchedulingTrend(12, 12, 'count', 'neutral')).toBeUndefined()
    // Statistic without trend
    expect(representSchedulingTrend(15, 12, 'count')).toBeUndefined()
    // Non numeric values
    expect(representSchedulingTrend(true, false, 'boolean', 'neutral')).toBeUndefined()
    expect(representSchedulingTrend(15, undefined, 'count', 'neutral')).toBeUndefined()
  })
  test('statistics without trend', () => {
    const noTrend = schedulingSections
      .flatMap((section) => section.metrics)
      .filter((metric) => !metric.trend)
      .map((metric) => metric.key)
    expect(noTrend).toStrictEqual(['gettimeofday_latency', 'bf_active', 'bf_when_last_cycle'])
  })
  test('comparable results', () => {
    const current = diag as SlurmDiagStatistics
    const previous = { ...current, req_time: { ...current.req_time, number: 0 } }
    expect(isComparable(current, previous)).toBe(true)
    const reset = {
      ...current,
      req_time_start: { ...current.req_time_start, number: current.req_time_start.number + 1 }
    }
    expect(isComparable(current, reset)).toBe(false)
    expect(isComparable(current, undefined)).toBe(false)
    expect(isComparable(undefined, previous)).toBe(false)
  })
})
