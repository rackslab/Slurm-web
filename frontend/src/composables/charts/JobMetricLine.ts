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
import type { ChartDataset, ChartOptions, Plugin, Tick } from 'chart.js'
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

/* Minimal width in pixels of a drag selection to zoom, to ignore simple clicks */
export const JOB_METRIC_ZOOM_MIN_WIDTH = 5

/* Return the range of x-axis values selected by dragging from startPx to endPx
 * pixels, with bounds sorted, or undefined if the selection is too narrow. */
export function jobMetricZoomRange(
  startPx: number,
  endPx: number,
  pixelToValue: (pixel: number) => number
): JobMetricRange | undefined {
  if (Math.abs(endPx - startPx) < JOB_METRIC_ZOOM_MIN_WIDTH) return undefined
  const values = [pixelToValue(startPx), pixelToValue(endPx)]
  return { min: Math.min(...values), max: Math.max(...values) }
}

/* Line chart of a job metric over the lifetime of the job. When onZoom is
 * defined, a time range can be selected by dragging on the chart and onZoom is
 * called with the selected range. */
export function useJobMetricLine(
  chartCanvas: Ref<HTMLCanvasElement | null>,
  unit: JobMetricUnit,
  series: Ref<JobMetricSeries[]>,
  range: Ref<JobMetricRange>,
  axis: Ref<JobMetricTimeAxis>,
  onZoom?: (range: JobMetricRange) => void
) {
  let chart: Chart<'line', MetricValue[]> | null = null

  /* Current drag selection, in pixels relative to the canvas */
  let drag: { start: number; current: number } | null = null

  /* Return the x position of the mouse event relative to the canvas, clamped to
   * the chart area. */
  function canvasX(event: MouseEvent): number {
    if (!chart || !chartCanvas.value) return 0
    const x = event.clientX - chartCanvas.value.getBoundingClientRect().left
    return Math.min(Math.max(x, chart.chartArea.left), chart.chartArea.right)
  }

  function onMouseDown(event: MouseEvent) {
    if (!chart || !chartCanvas.value || event.button !== 0) return
    const rect = chartCanvas.value.getBoundingClientRect()
    const x = event.clientX - rect.left
    const y = event.clientY - rect.top
    const area = chart.chartArea
    if (x < area.left || x > area.right || y < area.top || y > area.bottom) return
    event.preventDefault()
    drag = { start: x, current: x }
    window.addEventListener('mousemove', onMouseMove)
    window.addEventListener('mouseup', onMouseUp)
    window.addEventListener('keydown', onKeyDown)
  }

  function onMouseMove(event: MouseEvent) {
    if (!chart || !drag) return
    drag.current = canvasX(event)
    chart.draw()
  }

  function stopDrag() {
    drag = null
    window.removeEventListener('mousemove', onMouseMove)
    window.removeEventListener('mouseup', onMouseUp)
    window.removeEventListener('keydown', onKeyDown)
    if (chart) chart.draw()
  }

  function onMouseUp(event: MouseEvent) {
    if (!chart || !drag || !onZoom) return stopDrag()
    const scale = chart.scales.x
    const selected = jobMetricZoomRange(
      drag.start,
      canvasX(event),
      (pixel) => scale.getValueForPixel(pixel) ?? 0
    )
    stopDrag()
    if (selected) onZoom(selected)
  }

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === 'Escape') stopDrag()
  }

  /* Draw the drag selection over the chart area */
  const zoomPlugin: Plugin<'line'> = {
    id: 'jobMetricZoom',
    afterDraw: (target) => {
      if (!drag || drag.start === drag.current) return
      const area = target.chartArea
      const left = Math.min(drag.start, drag.current)
      const width = Math.abs(drag.current - drag.start)
      const context = target.ctx
      context.save()
      context.fillStyle = 'rgba(117, 154, 184, 0.15)'
      context.strokeStyle = 'rgba(117, 154, 184, 0.8)'
      context.lineWidth = 1
      context.fillRect(left, area.top, width, area.bottom - area.top)
      context.strokeRect(left, area.top, width, area.bottom - area.top)
      context.restore()
    }
  }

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
        options: options(),
        plugins: onZoom ? [zoomPlugin] : []
      })
      if (onZoom) {
        chartCanvas.value.style.cursor = 'crosshair'
        chartCanvas.value.addEventListener('mousedown', onMouseDown)
      }
    }
  })

  onUnmounted(() => {
    if (onZoom) {
      stopDrag()
      chartCanvas.value?.removeEventListener('mousedown', onMouseDown)
    }
    if (chart) {
      chart.destroy()
      chart = null
    }
  })
}
