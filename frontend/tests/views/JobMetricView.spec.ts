import { nextTick } from 'vue'
import { describe, test, expect, beforeEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import type { RouterMock } from 'vue-router-mock'
import { useRuntimeStore } from '@/stores/runtime'
import JobMetricView from '@/views/JobMetricView.vue'
import JobMetricChart from '@/components/job/JobMetricChart.vue'
import ErrorAlert from '@/components/ErrorAlert.vue'
import { init_plugins, getMockClusterDataPoller } from '../lib/common'
import jobRunning from '../assets/job-running.json'
import jobGpusRunning from '../assets/job-gpus-running.json'
import jobRequeued from '../assets/job-requeued.json'
import jobMetrics from '../assets/job-metrics.json'
import type { JobMetrics } from '@/composables/gateway/types/metrics'
import type { SlurmJobDetail } from '@/composables/gateway/slurm/types'

const mockJobDataPoller = getMockClusterDataPoller<SlurmJobDetail>()
const mockMetricsDataPoller = getMockClusterDataPoller<JobMetrics>()

const useClusterDataPoller = vi.hoisted(() => vi.fn())
vi.mock('@/composables/DataPoller', () => ({
  useClusterDataPoller
}))

let router: RouterMock

function setClusterJobMetrics(jobs: boolean) {
  useRuntimeStore().availableClusters = [
    {
      name: 'foo',
      permissions: { roles: [], actions: [] },
      racksdb: true,
      infrastructure: 'foo',
      metrics: { builtin: true, jobs: jobs },
      cache: true,
      slurmdbd: { jobs_max_hours: 168 }
    }
  ]
}

/* Requeued job with running latest run with GPU and a finished previous run without
 * GPU. */
const jobRequeuedGpusRunning = {
  ...jobGpusRunning,
  previous_runs: jobRequeued.previous_runs
}
const previousRun = jobRequeued.previous_runs[0]!

function mountView(metric: string, job: unknown = jobGpusRunning) {
  mockJobDataPoller.data.value = job as SlurmJobDetail
  return mount(JobMetricView, { props: { cluster: 'foo', id: 1234, metric } })
}

describe('JobMetricView.vue', () => {
  beforeEach(() => {
    router = init_plugins()
    setClusterJobMetrics(true)
    useClusterDataPoller.mockImplementation((cluster: string, callback: string) =>
      callback === 'job' ? mockJobDataPoller : mockMetricsDataPoller
    )
    mockJobDataPoller.loaded.value = true
    mockJobDataPoller.unable.value = false
    mockMetricsDataPoller.data.value = jobMetrics
    mockMetricsDataPoller.loaded.value = true
    mockMetricsDataPoller.unable.value = false
  })
  test('display chart of metric in fullscreen', () => {
    const wrapper = mountView('memory')
    expect(wrapper.get('h3').text()).toBe('Job 1234 · Memory usage')
    const chart = wrapper.getComponent(JobMetricChart)
    expect(chart.props('fullscreen')).toBe(true)
    expect(chart.props('unit')).toBe('bytes')
    expect(chart.props('series').map((serie) => serie.values)).toEqual([
      jobMetrics.memory,
      jobMetrics.memory_allocated
    ])
    expect(chart.props('range').min).toBe(jobGpusRunning.time.start * 1000)
    expect(router.replace).not.toHaveBeenCalled()
  })
  test('display help to read values of chart', () => {
    const wrapper = mountView('memory')
    expect(wrapper.get('[data-testid="job-metric-help"]').text()).toBe(
      'Memory used by job processes. The dashed line is the memory allocated to the job, which processes cannot exceed.'
    )
  })
  test('navigation with resource and kind of usage groups', () => {
    const wrapper = mountView('memory')
    const groups = wrapper.get('[data-testid="job-metric-navigation"]').findAll('span')
    expect(groups.map((group) => group.findAll('button').map((button) => button.text()))).toEqual([
      ['CPU', 'GPU'],
      ['Usage', 'Memory']
    ])
    // Memory chart is CPU resource and memory kind.
    expect(wrapper.get('[data-testid="job-metric-nav-cpu"]').classes()).toContain('bg-slurmweb')
    expect(wrapper.get('[data-testid="job-metric-nav-gpu"]').classes()).not.toContain('bg-slurmweb')
    expect(wrapper.get('[data-testid="job-metric-nav-usage"]').classes()).not.toContain(
      'bg-slurmweb'
    )
    expect(wrapper.get('[data-testid="job-metric-nav-memory"]').classes()).toContain('bg-slurmweb')
  })
  test('switch resource keeping kind of usage', async () => {
    const wrapper = mountView('memory')
    await wrapper.get('[data-testid="job-metric-nav-gpu"]').trigger('click')
    expect(router.push).toHaveBeenCalledWith({
      name: 'job-metric',
      params: { cluster: 'foo', id: 1234, metric: 'gpu-memory' },
      query: {}
    })
  })
  test('switch kind of usage keeping resource', async () => {
    const wrapper = mountView('gpu-memory')
    await wrapper.get('[data-testid="job-metric-nav-usage"]').trigger('click')
    expect(router.push).toHaveBeenCalledWith({
      name: 'job-metric',
      params: { cluster: 'foo', id: 1234, metric: 'gpu' },
      query: {}
    })
  })
  test('no navigation to current chart', async () => {
    const wrapper = mountView('cpu')
    await wrapper.get('[data-testid="job-metric-nav-cpu"]').trigger('click')
    await wrapper.get('[data-testid="job-metric-nav-usage"]').trigger('click')
    expect(router.push).not.toHaveBeenCalled()
  })
  test('GPU disabled for job without GPU', async () => {
    const wrapper = mountView('cpu', jobRunning)
    const gpu = wrapper.get('[data-testid="job-metric-nav-gpu"]')
    expect(gpu.attributes('disabled')).toBeDefined()
    expect(gpu.classes()).toContain('cursor-not-allowed')
    expect(wrapper.get('[data-testid="job-metric-nav-memory"]').attributes('disabled')).toBe(
      undefined
    )
    await gpu.trigger('click')
    expect(router.push).not.toHaveBeenCalled()
  })
  test('navigation centered between title and close button', () => {
    const wrapper = mountView('cpu')
    const header = wrapper.get('[data-testid="job-metric-navigation"]').element.parentElement
    // Side columns of the grid have the same width.
    expect(header?.classList).toContain('grid-cols-[1fr_auto_1fr]')
    expect(wrapper.get('h3').classes()).toContain('truncate')
  })
  test('close fullscreen view', async () => {
    const wrapper = mountView('cpu')
    await wrapper.get('[data-testid="job-metric-close"]').trigger('click')
    expect(router.push).toHaveBeenCalledWith({
      name: 'job',
      params: { cluster: 'foo', id: 1234 },
      query: {}
    })
  })
  test('redirect to job with unknown metric', () => {
    mountView('fail')
    expect(router.replace).toHaveBeenCalledWith({
      name: 'job',
      params: { cluster: 'foo', id: 1234 },
      query: {}
    })
  })
  test('redirect to job with GPU metric of job without GPU', () => {
    mountView('gpu', jobRunning)
    expect(router.replace).toHaveBeenCalledWith({
      name: 'job',
      params: { cluster: 'foo', id: 1234 },
      query: {}
    })
  })
  test('redirect to job without jobs metrics on cluster', () => {
    setClusterJobMetrics(false)
    mountView('cpu')
    expect(router.replace).toHaveBeenCalledWith({
      name: 'job',
      params: { cluster: 'foo', id: 1234 },
      query: {}
    })
  })
  test('wait for job before redirecting', async () => {
    mockJobDataPoller.loaded.value = false
    const wrapper = mountView('gpu', undefined)
    expect(router.replace).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('Loading job 1234')
    // Job with GPU is loaded, the chart is displayed.
    mockJobDataPoller.data.value = jobGpusRunning as SlurmJobDetail
    mockJobDataPoller.loaded.value = true
    await nextTick()
    expect(router.replace).not.toHaveBeenCalled()
    expect(wrapper.getComponent(JobMetricChart).props('title')).toBe('GPU usage')
  })
  test('display error when unable to retrieve job', () => {
    mockJobDataPoller.unable.value = true
    const wrapper = mountView('cpu')
    expect(wrapper.getComponent(ErrorAlert).text()).toBe(
      'Unable to retrieve job 1234 from cluster foo'
    )
    expect(wrapper.findComponent(JobMetricChart).exists()).toBe(false)
  })
  test('display error when unable to retrieve metrics', () => {
    mockMetricsDataPoller.unable.value = true
    const wrapper = mountView('cpu')
    expect(wrapper.getComponent(ErrorAlert).text()).toBe('Unable to retrieve job metrics.')
    expect(wrapper.findComponent(JobMetricChart).exists()).toBe(false)
  })
  test('display metrics of run selected in route query', () => {
    router.setQuery({ run: '1' })
    const wrapper = mountView('cpu', jobRequeuedGpusRunning)
    expect(useClusterDataPoller).toHaveBeenCalledWith('foo', 'job_metrics', 30000, {
      job: 1234,
      run: 1
    })
    const range = wrapper.getComponent(JobMetricChart).props('range')
    expect(range.min).toBe(previousRun.time.start * 1000)
    expect(range.max).toBe(previousRun.time.end * 1000)
    expect(router.replace).not.toHaveBeenCalled()
  })
  test('keep run in route query when switching chart', async () => {
    router.setQuery({ run: '1' })
    const wrapper = mountView('cpu', jobRequeuedGpusRunning)
    // Previous run has no GPU, only CPU charts are available.
    expect(wrapper.get('[data-testid="job-metric-nav-gpu"]').attributes('disabled')).toBeDefined()
    await wrapper.get('[data-testid="job-metric-nav-memory"]').trigger('click')
    expect(router.push).toHaveBeenCalledWith({
      name: 'job-metric',
      params: { cluster: 'foo', id: 1234, metric: 'memory' },
      query: { run: '1' }
    })
  })
  test('close fullscreen view to selected run', async () => {
    router.setQuery({ run: '1' })
    const wrapper = mountView('cpu', jobRequeuedGpusRunning)
    await wrapper.get('[data-testid="job-metric-close"]').trigger('click')
    expect(router.push).toHaveBeenCalledWith({
      name: 'job',
      params: { cluster: 'foo', id: 1234 },
      query: { run: '1' }
    })
  })
  test('redirect to selected run with GPU metric of run without GPU', () => {
    router.setQuery({ run: '1' })
    mountView('gpu', jobRequeuedGpusRunning)
    expect(router.replace).toHaveBeenCalledWith({
      name: 'job',
      params: { cluster: 'foo', id: 1234 },
      query: { run: '1' }
    })
  })
  test.each(['2', '5', '0'])('display metrics of latest run with run %s', (run) => {
    // Latest run (2) and unknown runs select the latest run, without run parameter.
    router.setQuery({ run })
    const wrapper = mountView('gpu', jobRequeuedGpusRunning)
    expect(useClusterDataPoller).toHaveBeenCalledWith('foo', 'job_metrics', 30000, {
      job: 1234
    })
    expect(wrapper.getComponent(JobMetricChart).props('range').min).toBe(
      jobGpusRunning.time.start * 1000
    )
    expect(router.replace).not.toHaveBeenCalled()
  })
})
