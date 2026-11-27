/*
 * Copyright (c) 2026 Rackslab
 *
 * This file is part of Slurm-web.
 *
 * SPDX-License-Identifier: MIT
 */

import { watch, onMounted, onUnmounted } from 'vue'
import type { Ref } from 'vue'
import { Chart } from 'chart.js/auto'
import type { ChartDataset, ChartOptions, Tick } from 'chart.js'
import { DateTime } from 'luxon'
import 'chartjs-adapter-luxon'
import { type MetricValue } from '@/composables/gateway/types/metrics'
import { getBytesHumanUnit } from '@/composables/gateway/slurm/sizes'
import {
  formatJobMetricClock,
  formatJobMetricDate,
  formatJobMetricElapsed,
  jobMetricSpansDays
} from '@/composables/JobMetricTime'

export type JobMetricUnit = 'percent' | 'bytes'

export interface JobMetricSeries {
  label: string
  color: string
  values: MetricValue[]
  /* Dashed line without area, eg. for limits */
  dashed?: boolean
}

/* Range of the x-axis, timestamps in milliseconds */
export interface JobMetricRange {
  min: number
  max: number
}

/* Times on x-axis, either absolute or relative to origin (timestamp in
 * milliseconds, typically the job start). */
export interface JobMetricTimeAxis {
  origin: number
  relative: boolean
}

/* Steps between ticks of x-axis, in seconds */
const TICK_STEPS = [
  1, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 10800, 21600, 43200, 86400, 172800,
  604800
]
const MAX_TICKS = 8

/* Select step in seconds between ticks of x-axis, the smallest step with a
 * limited number of ticks in the range. */
export function jobMetricTickStep(range: JobMetricRange): number {
  const duration = (range.max - range.min) / 1000
  return (
    TICK_STEPS.find((step) => duration / step <= MAX_TICKS) ?? TICK_STEPS[TICK_STEPS.length - 1]
  )
}

/* Return ticks values (timestamps in milliseconds) of x-axis, on multiples of
 * step from the job start with relative times, from the start of the day with
 * absolute times so that ticks are on round clock times. */
export function jobMetricTicks(range: JobMetricRange, axis: JobMetricTimeAxis): number[] {
  const step = jobMetricTickStep(range) * 1000
  const origin = axis.relative
    ? axis.origin
    : DateTime.fromMillis(range.min).startOf('day').toMillis()
  const ticks: number[] = []
  let value = origin + Math.ceil((range.min - origin) / step) * step
  for (; value <= range.max; value += step) ticks.push(value)
  return ticks
}

/* Return label of x-axis tick at value (timestamp in milliseconds) among ticks
 * values. Times have seconds with steps shorter than a minute. With relative
 * times, labels are times elapsed since origin. With absolute times, labels are
 * dates with steps of days, otherwise the date is added on a second line on the
 * first tick when the range spans over multiple days and on the first tick of
 * every day. */
export function jobMetricTickLabel(
  value: number,
  index: number,
  ticks: number[],
  range: JobMetricRange,
  axis: JobMetricTimeAxis
): string | string[] {
  const step = jobMetricTickStep(range)
  const precision = step < 60 ? 'second' : 'minute'
  if (axis.relative) return formatJobMetricElapsed((value - axis.origin) / 1000, precision)
  if (step >= 86400) return formatJobMetricDate(value / 1000)
  const time = formatJobMetricClock(value / 1000, precision)
  const withDate =
    index === 0
      ? jobMetricSpansDays(range.min / 1000, range.max / 1000)
      : jobMetricSpansDays(ticks[index - 1] / 1000, value / 1000)
  return withDate ? [time, formatJobMetricDate(value / 1000)] : time
}

/* Format value on y-axis depending on unit. */
export function jobMetricFormatValue(unit: JobMetricUnit, value: number): string {
  if (unit === 'percent') return `${Math.round(value * 100) / 100}%`
  return getBytesHumanUnit(value)
}

/* Return step between ticks on y-axis for values in bytes up to max, as a power
 * of two to get round values in binary units (eg. 512MB, 1GB, 1.5GB). Return
 * undefined when max is not positive, to let chart.js select the step. */
export function jobMetricBytesStep(max: number): number | undefined {
  if (!(max > 0)) return undefined
  /* Target about 6 ticks */
  const target = max / 6
  let step = 1
  while (step * 2 <= target) step *= 2
  return step
}

/* Line chart of a job metric over the lifetime of the job. */
export function useJobMetricLine(
  chartCanvas: Ref<HTMLCanvasElement | null>,
  unit: JobMetricUnit,
  series: Ref<JobMetricSeries[]>,
  range: Ref<JobMetricRange>,
  axis: Ref<JobMetricTimeAxis>
) {
  let chart: Chart<'line', MetricValue[]> | null = null

  /* Detect dark mode to set darker grid and axis colors */
  if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
    Chart.defaults.borderColor = '#333333'
  }

  function datasets(): ChartDataset<'line', MetricValue[]>[] {
    /* Areas are filled under a single plain series only, filled areas of multiple
     * series (eg. per node) would hide each other. */
    const filled = series.value.filter((serie) => !serie.dashed).length === 1
    return series.value.map((serie) => ({
      label: serie.label,
      data: serie.values,
      borderColor: serie.color,
      backgroundColor: serie.dashed
        ? 'transparent'
        : filled
          ? serie.color.replace(/1\)$/, '0.2)')
          : serie.color,
      borderDash: serie.dashed ? [6, 4] : [],
      borderWidth: 2,
      fill: filled && !serie.dashed,
      pointRadius: 0,
      tension: 0.2
    }))
  }

  function options(): ChartOptions<'line'> {
    const max = Math.max(
      0,
      ...series.value.flatMap((serie) => serie.values.map((value) => value[1]))
    )
    return {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { display: series.value.length > 1 },
        tooltip: {
          callbacks: {
            title: (items) =>
              items.length && axis.value.relative
                ? formatJobMetricElapsed((items[0].parsed.x! - axis.value.origin) / 1000, 'second')
                : undefined,
            label: (context) =>
              `${context.dataset.label}: ${jobMetricFormatValue(unit, context.parsed.y ?? 0)}`
          }
        }
      },
      scales: {
        y: {
          beginAtZero: true,
          suggestedMax: unit === 'percent' ? 100 : undefined,
          ticks: {
            stepSize: unit === 'bytes' ? jobMetricBytesStep(max) : undefined,
            callback: (value) =>
              typeof value === 'number' ? jobMetricFormatValue(unit, value) : value
          }
        },
        x: {
          type: 'time',
          min: range.value.min,
          max: range.value.max,
          time: { tooltipFormat: 'dd LLL yyyy HH:mm:ss' },
          afterBuildTicks: (scale) => {
            scale.ticks = jobMetricTicks(range.value, axis.value).map((value): Tick => ({ value }))
          },
          ticks: {
            maxRotation: 0,
            callback: (value, index, ticks) =>
              jobMetricTickLabel(
                Number(value),
                index,
                ticks.map((tick) => tick.value),
                range.value,
                axis.value
              )
          }
        }
      }
    }
  }

  function update() {
    if (!chart) return
    chart.data.datasets = datasets()
    chart.options = options()
    chart.update()
  }

  watch([series, range, axis], update, { deep: true })

  onMounted(() => {
    if (chartCanvas.value) {
      chart = new Chart(chartCanvas.value, {
        type: 'line',
        data: { datasets: datasets() },
        options: options()
      })
    }
  })

  onUnmounted(() => {
    if (chart) {
      chart.destroy()
      chart = null
    }
  })
}
