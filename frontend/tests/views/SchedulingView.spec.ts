import { describe, test, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import SchedulingView from '@/views/SchedulingView.vue'
import SchedulingMetricCard from '@/components/scheduling/SchedulingMetricCard.vue'
import SchedulingExitReasons from '@/components/scheduling/SchedulingExitReasons.vue'
import SchedulingTrendBadge from '@/components/scheduling/SchedulingTrendBadge.vue'
import ErrorAlert from '@/components/ErrorAlert.vue'
import { init_plugins, getMockClusterDataPoller } from '../lib/common'
import { useRuntimeStore } from '@/stores/runtime'
import { schedulingSections } from '@/composables/SchedulingStatistics'
import type { SlurmDiagStatistics } from '@/composables/gateway/slurm/types'
import diag from '../assets/diag.json'

const mockClusterDataPoller = getMockClusterDataPoller<SlurmDiagStatistics>()

vi.mock('@/composables/DataPoller', () => ({
  useClusterDataPoller: () => mockClusterDataPoller
}))

describe('SchedulingView.vue', () => {
  beforeEach(() => {
    init_plugins()
    useRuntimeStore().availableClusters = [
      {
        name: 'foo',
        permissions: { roles: [], actions: [] },
        racksdb: true,
        infrastructure: 'foo',
        metrics: true,
        cache: true,
        slurmdbd: {
          jobs_max_hours: 168
        }
      }
    ]
    mockClusterDataPoller.unable.value = false
    mockClusterDataPoller.loaded.value = true
    mockClusterDataPoller.data.value = undefined
  })
  test('display scheduling statistics', () => {
    mockClusterDataPoller.data.value = diag as SlurmDiagStatistics
    const wrapper = mount(SchedulingView, {
      props: {
        cluster: 'foo'
      }
    })
    // Check one card per metric of all sections
    const nbMetrics = schedulingSections.reduce(
      (total, section) => total + section.metrics.length,
      0
    )
    expect(wrapper.findAllComponents(SchedulingMetricCard).length).toBe(nbMetrics)
    // Check some metrics values
    expect(wrapper.get('#metric-jobs_submitted').text()).toBe(diag.jobs_submitted.toString())
    expect(wrapper.get('#metric-schedule_queue_length').text()).toBe(
      diag.schedule_queue_length.toString()
    )
    expect(wrapper.get('#metric-bf_active').text()).toBe(diag.bf_active ? 'Yes' : 'No')
    // Check start time of statistics is displayed in page header
    expect(wrapper.get('#statistics-since').text()).toContain(
      new Date(diag.req_time_start.number * 1000).toLocaleString()
    )
    expect(wrapper.get('#statistics-since').text()).toMatch(/\(.* ago\)$/)
    expect(wrapper.find('#metric-req_time_start').exists()).toBeFalsy()
    // Check durations in microseconds are represented with units
    expect(wrapper.get('#metric-schedule_cycle_last').text()).toMatch(/(µs|ms|s)$/)
    // Check exit reasons of both schedulers are displayed
    const exitReasons = wrapper.findAllComponents(SchedulingExitReasons)
    expect(exitReasons.length).toBe(2)
    expect(exitReasons[0].props('counters')).toStrictEqual(diag.schedule_exit)
    expect(exitReasons[1].props('counters')).toStrictEqual(diag.bf_exit)
  })
  test('show loading placeholders when statistics are not loaded', () => {
    mockClusterDataPoller.loaded.value = false
    const wrapper = mount(SchedulingView, {
      props: {
        cluster: 'foo'
      }
    })
    expect(wrapper.find('#metric-jobs_submitted').exists()).toBeFalsy()
    expect(wrapper.find('#statistics-since').exists()).toBeFalsy()
    expect(wrapper.get('h1 + p').text()).toBe(
      'Statistics of Slurm controller and schedulers. Counters are reset every day at midnight UTC.'
    )
    expect(wrapper.findAll('.animate-pulse').length).toBeGreaterThan(0)
  })
  test('show error alert when unable to retrieve scheduling statistics', () => {
    mockClusterDataPoller.unable.value = true
    const wrapper = mount(SchedulingView, {
      props: {
        cluster: 'foo'
      }
    })
    expect(wrapper.getComponent(ErrorAlert).text()).toBe(
      'Unable to retrieve scheduling statistics from cluster foo'
    )
    expect(wrapper.findAllComponents(SchedulingMetricCard).length).toBe(0)
  })
  test('display trends between successive results', async () => {
    const first = diag as SlurmDiagStatistics
    mockClusterDataPoller.data.value = first
    const wrapper = mount(SchedulingView, {
      props: {
        cluster: 'foo'
      }
    })
    // No trend on first result
    expect(wrapper.findAllComponents(SchedulingTrendBadge).length).toBe(0)
    // Same result received again (eg. from agent cache), still no trend
    mockClusterDataPoller.data.value = { ...first }
    await flushPromises()
    expect(wrapper.findAllComponents(SchedulingTrendBadge).length).toBe(0)
    // New result with more submitted jobs
    mockClusterDataPoller.data.value = {
      ...first,
      req_time: { ...first.req_time, number: first.req_time.number + 30 },
      jobs_submitted: first.jobs_submitted + 4
    }
    await flushPromises()
    const badges = wrapper.findAllComponents(SchedulingTrendBadge)
    expect(badges.length).toBe(1)
    expect(badges[0].props('trend')).toStrictEqual({
      change: '4',
      direction: 'increase',
      tone: 'neutral'
    })
  })
  test('no trends after statistics reset', async () => {
    const first = diag as SlurmDiagStatistics
    mockClusterDataPoller.data.value = first
    const wrapper = mount(SchedulingView, {
      props: {
        cluster: 'foo'
      }
    })
    mockClusterDataPoller.data.value = {
      ...first,
      req_time: { ...first.req_time, number: first.req_time.number + 30 },
      req_time_start: { ...first.req_time_start, number: first.req_time.number + 10 },
      jobs_submitted: 0
    }
    await flushPromises()
    expect(wrapper.findAllComponents(SchedulingTrendBadge).length).toBe(0)
  })
})
