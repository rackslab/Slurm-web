import { describe, expect, test } from 'vitest'
import { DateTime } from 'luxon'
import {
  jobMetricBytesStep,
  jobMetricFormatValue,
  jobMetricTickLabel,
  jobMetricTicks,
  jobMetricTickStep,
  jobMetricZoomRange
} from '@/composables/charts/JobMetricLine'

/* Timestamp in milliseconds of local date and time */
function local(iso: string): number {
  return DateTime.fromISO(iso).toMillis()
}

describe('jobMetricTickStep', () => {
  test('limited number of ticks', () => {
    expect(jobMetricTickStep({ min: 0, max: 40 * 1000 })).toBe(5)
    expect(jobMetricTickStep({ min: 0, max: 3 * 60 * 1000 })).toBe(30)
    expect(jobMetricTickStep({ min: 0, max: 3600 * 1000 })).toBe(600)
    expect(jobMetricTickStep({ min: 0, max: 30 * 3600 * 1000 })).toBe(21600)
    expect(jobMetricTickStep({ min: 0, max: 5 * 86400 * 1000 })).toBe(86400)
  })
})

describe('jobMetricTicks', () => {
  test('absolute ticks on round clock times', () => {
    const range = { min: local('2026-11-30T21:19:42'), max: local('2026-11-30T22:19:51') }
    expect(jobMetricTicks(range, { origin: range.min, relative: false })).toEqual(
      ['21:20', '21:30', '21:40', '21:50', '22:00', '22:10'].map((time) =>
        local(`2026-11-30T${time}:00`)
      )
    )
  })
  test('relative ticks on multiples of step from origin', () => {
    const origin = local('2026-11-30T21:19:42')
    const range = { min: origin + 100 * 1000, max: origin + 280 * 1000 }
    expect(jobMetricTicks(range, { origin, relative: true })).toEqual(
      [120, 150, 180, 210, 240, 270].map((offset) => origin + offset * 1000)
    )
  })
})

describe('jobMetricTickLabel', () => {
  function labels(range: { min: number; max: number }, origin: number, relative: boolean) {
    const axis = { origin, relative }
    const ticks = jobMetricTicks(range, axis)
    return ticks.map((value, index) => jobMetricTickLabel(value, index, ticks, range, axis))
  }
  test('absolute times with minutes', () => {
    const range = { min: local('2026-11-30T21:19:42'), max: local('2026-11-30T22:19:51') }
    expect(labels(range, range.min, false)).toEqual([
      '21:20',
      '21:30',
      '21:40',
      '21:50',
      '22:00',
      '22:10'
    ])
  })
  test('absolute times with seconds on short range', () => {
    const range = { min: local('2026-11-30T21:20:00'), max: local('2026-11-30T21:21:00') }
    expect(labels(range, range.min, false)).toEqual([
      '21:20:00',
      '21:20:10',
      '21:20:20',
      '21:20:30',
      '21:20:40',
      '21:20:50',
      '21:21:00'
    ])
  })
  test('absolute times with date on first tick of every day', () => {
    const range = { min: local('2026-11-30T20:00:00'), max: local('2026-12-01T08:00:00') }
    expect(labels(range, range.min, false)).toEqual([
      ['20:00', '30 Nov'],
      '22:00',
      ['00:00', '01 Dec'],
      '02:00',
      '04:00',
      '06:00',
      '08:00'
    ])
  })
  test('absolute dates on range of multiple days', () => {
    const range = { min: local('2026-11-30T00:00:00'), max: local('2026-12-05T00:00:00') }
    expect(labels(range, range.min, false)).toEqual([
      '30 Nov',
      '01 Dec',
      '02 Dec',
      '03 Dec',
      '04 Dec',
      '05 Dec'
    ])
  })
  test('relative times', () => {
    const origin = local('2026-11-30T21:19:42')
    expect(labels({ min: origin, max: origin + 3609 * 1000 }, origin, true)).toEqual([
      '+0:00',
      '+0:10',
      '+0:20',
      '+0:30',
      '+0:40',
      '+0:50',
      '+1:00'
    ])
    expect(labels({ min: origin + 100 * 1000, max: origin + 160 * 1000 }, origin, true)).toEqual([
      '+1:40',
      '+1:50',
      '+2:00',
      '+2:10',
      '+2:20',
      '+2:30',
      '+2:40'
    ])
    expect(labels({ min: origin, max: origin + 3 * 86400 * 1000 }, origin, true)).toEqual([
      '+0:00',
      '+12:00',
      '+1d 0:00',
      '+1d 12:00',
      '+2d 0:00',
      '+2d 12:00',
      '+3d 0:00'
    ])
  })
})

describe('jobMetricFormatValue', () => {
  test('percent', () => {
    expect(jobMetricFormatValue('percent', 50)).toBe('50%')
    expect(jobMetricFormatValue('percent', 99.37007)).toBe('99.37%')
  })
  test('bytes', () => {
    expect(jobMetricFormatValue('bytes', 4 * 1024 ** 3)).toBe('4GB')
    expect(jobMetricFormatValue('bytes', 0)).toBe('0')
  })
})

describe('jobMetricBytesStep', () => {
  test('power of two step for about 6 ticks', () => {
    // 4GB max: 512MB step, 9 ticks
    expect(jobMetricBytesStep(4 * 1024 ** 3)).toBe(512 * 1024 ** 2)
    // 32GB max: 4GB step
    expect(jobMetricBytesStep(32 * 1024 ** 3)).toBe(4 * 1024 ** 3)
    // 517MB max: 64MB step
    expect(jobMetricBytesStep(542142464)).toBe(64 * 1024 ** 2)
  })
  test('small values', () => {
    expect(jobMetricBytesStep(1)).toBe(1)
  })
  test('undefined without positive max', () => {
    expect(jobMetricBytesStep(0)).toBeUndefined()
    expect(jobMetricBytesStep(-1)).toBeUndefined()
    expect(jobMetricBytesStep(NaN)).toBeUndefined()
  })
})

describe('jobMetricZoomRange', () => {
  const pixelToValue = (pixel: number) => 1000000 + pixel * 1000
  test('convert pixels to range', () => {
    expect(jobMetricZoomRange(10, 110, pixelToValue)).toEqual({ min: 1010000, max: 1110000 })
  })
  test('sort bounds of reversed selection', () => {
    expect(jobMetricZoomRange(110, 10, pixelToValue)).toEqual({ min: 1010000, max: 1110000 })
  })
  test('ignore narrow selection', () => {
    expect(jobMetricZoomRange(10, 10, pixelToValue)).toBeUndefined()
    expect(jobMetricZoomRange(10, 14, pixelToValue)).toBeUndefined()
    expect(jobMetricZoomRange(14, 10, pixelToValue)).toBeUndefined()
    expect(jobMetricZoomRange(10, 15, pixelToValue)).toEqual({ min: 1010000, max: 1015000 })
  })
})
