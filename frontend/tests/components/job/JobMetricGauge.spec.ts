import { describe, test, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import JobMetricGauge from '@/components/job/JobMetricGauge.vue'

const color = 'rgba(16, 185, 129, 1)'

function mountGauge(props: InstanceType<typeof JobMetricGauge>['$props']) {
  return mount(JobMetricGauge, { props })
}

describe('JobMetricGauge.vue', () => {
  test('draw arc of value in percent', () => {
    const wrapper = mountGauge({ value: 41.2, color })
    const arc = wrapper.get('[data-testid="job-metric-gauge-value"]')
    expect(arc.attributes('pathLength')).toBe('100')
    expect(arc.attributes('stroke-dasharray')).toBe('41.2 100')
    expect(arc.attributes('stroke')).toBe(color)
    expect(wrapper.text()).toBe('41 %')
  })
  test('restrict arc to the gauge', () => {
    const wrapper = mountGauge({ value: 103.5, color })
    expect(
      wrapper.get('[data-testid="job-metric-gauge-value"]').attributes('stroke-dasharray')
    ).toBe('100 100')
    expect(wrapper.text()).toBe('104 %')
  })
  test('format small values with one decimal', () => {
    expect(mountGauge({ value: 8.42, color }).text()).toBe('8.4 %')
  })
  test('draw no arc for zero value', () => {
    const wrapper = mountGauge({ value: 0, color })
    expect(wrapper.find('[data-testid="job-metric-gauge-value"]').exists()).toBe(false)
    expect(wrapper.text()).toBe('0.0 %')
  })
  test('draw secondary arc with its value', () => {
    const wrapper = mountGauge({ value: 53.1, color, secondary: { label: 'avg', value: 30.8 } })
    expect(
      wrapper.get('[data-testid="job-metric-gauge-secondary"]').attributes('stroke-dasharray')
    ).toBe('30.8 100')
    expect(wrapper.text()).toBe('53 %avg 31 %')
  })
  test('hide secondary value when missing', () => {
    const wrapper = mountGauge({ value: 53.1, color, secondary: { label: 'avg', value: null } })
    expect(wrapper.find('[data-testid="job-metric-gauge-secondary"]').exists()).toBe(false)
    expect(wrapper.text()).toBe('53 %')
  })
  test('display no data without value', () => {
    const wrapper = mountGauge({ value: null, color })
    expect(wrapper.find('[data-testid="job-metric-gauge-value"]').exists()).toBe(false)
    expect(wrapper.text()).toBe('–No data')
  })
  test('display placeholder while loading', () => {
    const wrapper = mountGauge({ value: undefined, color })
    expect(wrapper.find('[data-testid="job-metrics-summary-loading"]').exists()).toBe(true)
    expect(wrapper.find('path').classes()).toContain('animate-pulse')
  })
})
