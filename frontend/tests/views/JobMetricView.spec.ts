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
import jobCompleted from '../assets/job-completed.json'
import jobMetrics from '../assets/job-metrics.json'
import jobMetricsDetail from '../assets/job-metrics-detail.json'
import JobMetricSettingsPane from '@/components/job/JobMetricSettingsPane.vue'
import type { JobMetrics, JobMetricsDetail } from '@/composables/gateway/types/metrics'
import type { SlurmJobDetail } from '@/composables/gateway/slurm/types'

const mockJobDataPoller = getMockClusterDataPoller<SlurmJobDetail>()
const mockMetricsDataPoller = getMockClusterDataPoller<JobMetrics | JobMetricsDetail>()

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
  return mount(JobMetricView, {
    props: { cluster: 'foo', id: 1234, metric },
    global: {
      stubs: {
        // Headless UI stubs for settings drawer
        teleport: true,
        Dialog: { template: '<div v-bind="$attrs"><slot /></div>' },
        DialogPanel: { template: '<div v-bind="$attrs"><slot /></div>' },
        TransitionRoot: { props: ['show'], template: '<div v-if="show"><slot /></div>' },
        TransitionChild: { template: '<div><slot /></div>' }
      }
    }
  })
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
    vi.mocked(mockJobDataPoller.pause).mockClear()
  })
  test('pause polling of finished job once loaded', () => {
    mountView('memory', jobCompleted)
    expect(mockJobDataPoller.pause).toHaveBeenCalledOnce()
  })
  test('pause polling of job once it is finished', async () => {
    mountView('memory')
    expect(mockJobDataPoller.pause).not.toHaveBeenCalled()
    // Job terminated 1 hour ago
    const end = Math.floor(Date.now() / 1000) - 3600
    mockJobDataPoller.data.value = {
      ...jobGpusRunning,
      time: { ...jobGpusRunning.time, end }
    } as unknown as SlurmJobDetail
    await nextTick()
    // Views mounted by previous tests share the mocked poller, pause can be called
    // by their watchers as well.
    expect(mockJobDataPoller.pause).toHaveBeenCalled()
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
  test('poll aggregated metrics of whole job by default', () => {
    mountView('cpu')
    expect(useClusterDataPoller).toHaveBeenCalledWith('foo', 'job_metrics', 30000, {
      job: 1234,
      run: undefined,
      detail: undefined,
      start: undefined,
      end: undefined
    })
    expect(mockMetricsDataPoller.setParam).not.toHaveBeenCalled()
  })
  test('read settings from route query', () => {
    router.setQuery({ view: 'detail', series: 'gpu2', start: '1800000000', end: 'fail' })
    mockMetricsDataPoller.data.value = jobMetricsDetail
    const wrapper = mountView('memory')
    expect(useClusterDataPoller).toHaveBeenCalledWith('foo', 'job_metrics', 30000, {
      job: 1234,
      run: undefined,
      detail: true,
      start: 1800000000,
      end: undefined
    })
    const pane = wrapper.getComponent(JobMetricSettingsPane)
    expect(pane.props('detail')).toBe(true)
    expect(pane.props('selection')).toEqual(['gpu2'])
    expect(pane.props('start')).toBe(1800000000)
    expect(pane.props('end')).toBeUndefined()
    expect(pane.props('resource')).toBe('cpu')
    expect(pane.props('items')).toEqual([
      { id: 'gpu1', label: 'gpu1' },
      { id: 'gpu2', label: 'gpu2' }
    ])
  })
  test('display detailed series of selected nodes with allocated memory', () => {
    router.setQuery({ view: 'detail', series: 'gpu2' })
    mockMetricsDataPoller.data.value = jobMetricsDetail
    const wrapper = mountView('memory')
    const series = wrapper.getComponent(JobMetricChart).props('series')
    expect(series.map((serie) => serie.label)).toEqual(['gpu2', 'gpu2 allocated'])
    expect(series[1].dashed).toBe(true)
    // Node keeps its color whatever the selection, allocated memory has the same color.
    expect(series[0].color).toBe(series[1].color)
    expect(series[0].values).toEqual(jobMetricsDetail.memory[1].values)
    expect(series[1].values).toEqual(jobMetricsDetail.memory_allocated[1].values)
  })
  test('display detailed series of all GPUs', () => {
    router.setQuery({ view: 'detail' })
    mockMetricsDataPoller.data.value = jobMetricsDetail
    const wrapper = mountView('gpu')
    const series = wrapper.getComponent(JobMetricChart).props('series')
    expect(series.map((serie) => serie.label)).toEqual(['gpu1 · GPU 0', 'gpu2 · GPU 0'])
    expect(series[0].color).not.toBe(series[1].color)
    expect(wrapper.getComponent(JobMetricSettingsPane).props('items')).toEqual([
      { id: 'gpu1/0', label: 'gpu1 · GPU 0' },
      { id: 'gpu2/0', label: 'gpu2 · GPU 0' }
    ])
  })
  test('title with job aggregated series', () => {
    mockMetricsDataPoller.data.value = jobMetricsDetail
    const wrapper = mountView('cpu')
    expect(wrapper.get('h3').text()).toBe('Job 1234 · CPU usage')
  })
  test('title with series of all nodes', () => {
    router.setQuery({ view: 'detail', series: 'gpu1,gpu2' })
    mockMetricsDataPoller.data.value = jobMetricsDetail
    const wrapper = mountView('cpu')
    expect(wrapper.get('h3').text()).toBe('Job 1234 · CPU usage per node')
  })
  test('title with series of all GPUs', () => {
    router.setQuery({ view: 'detail' })
    mockMetricsDataPoller.data.value = jobMetricsDetail
    const wrapper = mountView('gpu')
    expect(wrapper.get('h3').text()).toBe('Job 1234 · GPU usage per GPU')
  })
  test('title with series of all nodes while loading', () => {
    router.setQuery({ view: 'detail', series: 'gpu2' })
    mockMetricsDataPoller.data.value = jobMetrics
    const wrapper = mountView('cpu')
    expect(wrapper.get('h3').text()).toBe('Job 1234 · CPU usage per node')
  })
  test('title with name of single selected node', () => {
    router.setQuery({ view: 'detail', series: 'gpu2' })
    mockMetricsDataPoller.data.value = jobMetricsDetail
    const wrapper = mountView('cpu')
    expect(wrapper.get('h3').text()).toBe('Job 1234 · CPU usage of gpu2')
  })
  test('title with number of selected nodes', () => {
    router.setQuery({ view: 'detail', series: 'gpu1,gpu3' })
    mockMetricsDataPoller.data.value = {
      ...jobMetricsDetail,
      cpu: [...jobMetricsDetail.cpu, { ...jobMetricsDetail.cpu[0]!, node: 'gpu3' }]
    } as JobMetricsDetail
    const wrapper = mountView('cpu')
    expect(wrapper.get('h3').text()).toBe('Job 1234 · CPU usage of 2 nodes')
  })
  test('help independent of detail and selection', () => {
    mockMetricsDataPoller.data.value = jobMetricsDetail
    const help = mountView('cpu').get('[data-testid="job-metric-help"]').text()
    router.setQuery({ view: 'detail', series: 'gpu2' })
    expect(mountView('cpu').get('[data-testid="job-metric-help"]').text()).toBe(help)
  })
  test('no aggregated values while detailed series are loaded', () => {
    // Detailed series are still loaded after switching back to job view.
    mockMetricsDataPoller.data.value = jobMetricsDetail
    const wrapper = mountView('cpu')
    expect(wrapper.getComponent(JobMetricChart).props('series')[0].values).toEqual([])
  })
  test('restrict range to time range of settings', () => {
    const start = jobGpusRunning.time.start + 60
    router.setQuery({ start: start.toString() })
    const wrapper = mountView('cpu')
    expect(wrapper.getComponent(JobMetricChart).props('range').min).toBe(start * 1000)
  })
  test('update route query with settings', async () => {
    router.setQuery({ start: '1800000000' })
    const wrapper = mountView('cpu')
    const pane = wrapper.getComponent(JobMetricSettingsPane)
    pane.vm.$emit('update:detail', true)
    expect(router.replace).toHaveBeenLastCalledWith({
      name: 'job-metric',
      params: { cluster: 'foo', id: 1234, metric: 'cpu' },
      query: { view: 'detail', start: '1800000000' }
    })
    pane.vm.$emit('update:end', 1800000600)
    expect(router.replace).toHaveBeenLastCalledWith({
      name: 'job-metric',
      params: { cluster: 'foo', id: 1234, metric: 'cpu' },
      query: { start: '1800000000', end: '1800000600' }
    })
  })
  test('absolute times relative to job start in route query', async () => {
    let wrapper = mountView('cpu')
    let chart = wrapper.getComponent(JobMetricChart)
    expect(chart.props('relative')).toBe(false)
    expect(chart.props('origin')).toBe(jobGpusRunning.time.start * 1000)
    expect(wrapper.getComponent(JobMetricSettingsPane).props('relative')).toBe(false)
    wrapper.getComponent(JobMetricSettingsPane).vm.$emit('update:relative', true)
    expect(router.replace).toHaveBeenLastCalledWith({
      name: 'job-metric',
      params: { cluster: 'foo', id: 1234, metric: 'cpu' },
      query: { time: 'relative' }
    })
    router.setQuery({ time: 'relative' })
    wrapper = mountView('cpu')
    chart = wrapper.getComponent(JobMetricChart)
    expect(chart.props('relative')).toBe(true)
    expect(wrapper.getComponent(JobMetricSettingsPane).props('relative')).toBe(true)
  })
  test('update route query with selection in detail view', async () => {
    router.setQuery({ view: 'detail' })
    const wrapper = mountView('cpu')
    wrapper.getComponent(JobMetricSettingsPane).vm.$emit('update:selection', ['cn1', 'cn2'])
    expect(router.replace).toHaveBeenLastCalledWith({
      name: 'job-metric',
      params: { cluster: 'foo', id: 1234, metric: 'cpu' },
      query: { view: 'detail', series: 'cn1,cn2' }
    })
  })
  test('keep settings when switching kind of usage', async () => {
    router.setQuery({ view: 'detail', series: 'gpu1', start: '1800000000' })
    const wrapper = mountView('cpu')
    await wrapper.get('[data-testid="job-metric-nav-memory"]').trigger('click')
    expect(router.push).toHaveBeenCalledWith({
      name: 'job-metric',
      params: { cluster: 'foo', id: 1234, metric: 'memory' },
      query: { view: 'detail', series: 'gpu1', start: '1800000000' }
    })
  })
  test('drop selection when switching resource', async () => {
    router.setQuery({ view: 'detail', series: 'gpu1', end: '1800000000' })
    const wrapper = mountView('cpu')
    await wrapper.get('[data-testid="job-metric-nav-gpu"]').trigger('click')
    expect(router.push).toHaveBeenCalledWith({
      name: 'job-metric',
      params: { cluster: 'foo', id: 1234, metric: 'gpu' },
      query: { view: 'detail', end: '1800000000' }
    })
  })
  test('open settings drawer', async () => {
    const wrapper = mountView('cpu')
    const pane = wrapper.getComponent(JobMetricSettingsPane)
    // Drawer is closed by default, chart has full width.
    expect(pane.props('open')).toBe(false)
    await wrapper.get('[data-testid="job-metric-settings-open"]').trigger('click')
    expect(pane.props('open')).toBe(true)
    pane.vm.$emit('update:open', false)
    await nextTick()
    expect(pane.props('open')).toBe(false)
    expect(wrapper.find('[data-testid="job-metric-settings-open"]').exists()).toBe(true)
  })
  test('redirect to job without jobs-metrics-view permission', () => {
    const runtimeStore = useRuntimeStore()
    runtimeStore.currentCluster = runtimeStore.availableClusters[0]
    runtimeStore.currentCluster.permissions.actions = ['jobs-view']
    mountView('cpu')
    expect(router.replace).toHaveBeenCalledWith({
      name: 'job',
      params: { cluster: 'foo', id: 1234 },
      query: {}
    })
  })
  test('no redirect with jobs-metrics-view permission', () => {
    const runtimeStore = useRuntimeStore()
    runtimeStore.currentCluster = runtimeStore.availableClusters[0]
    runtimeStore.currentCluster.permissions.actions = ['jobs-view', 'jobs-metrics-view']
    mountView('cpu')
    expect(router.replace).not.toHaveBeenCalled()
  })
  test('zoom on time range selected on chart', () => {
    const start = jobGpusRunning.time.start
    const wrapper = mountView('cpu')
    const chart = wrapper.getComponent(JobMetricChart)
    expect(chart.props('zoomable')).toBe(true)
    // Bounds in milliseconds are rounded outward to seconds.
    chart.vm.$emit('zoom', { min: (start + 600) * 1000 + 400, max: (start + 1200) * 1000 + 400 })
    expect(router.replace).toHaveBeenLastCalledWith({
      name: 'job-metric',
      params: { cluster: 'foo', id: 1234, metric: 'cpu' },
      query: { start: (start + 600).toString(), end: (start + 1201).toString() }
    })
  })
  test('zoom clamped to job time range keeps job bounds undefined', () => {
    const start = jobGpusRunning.time.start
    router.setQuery({ view: 'detail' })
    const wrapper = mountView('cpu')
    // Selection before job start and after now on running job
    wrapper
      .getComponent(JobMetricChart)
      .vm.$emit('zoom', { min: (start - 600) * 1000, max: (start + 1200) * 1000 })
    expect(router.replace).toHaveBeenLastCalledWith({
      name: 'job-metric',
      params: { cluster: 'foo', id: 1234, metric: 'cpu' },
      query: { view: 'detail', end: (start + 1200).toString() }
    })
    wrapper
      .getComponent(JobMetricChart)
      .vm.$emit('zoom', { min: (start + 600) * 1000, max: Date.now() + 3600 * 1000 })
    expect(router.replace).toHaveBeenLastCalledWith({
      name: 'job-metric',
      params: { cluster: 'foo', id: 1234, metric: 'cpu' },
      query: { view: 'detail', start: (start + 600).toString() }
    })
  })
  test('ignore zoom outside job time range', () => {
    const start = jobGpusRunning.time.start
    const wrapper = mountView('cpu')
    wrapper
      .getComponent(JobMetricChart)
      .vm.$emit('zoom', { min: (start - 1200) * 1000, max: (start - 600) * 1000 })
    expect(router.replace).not.toHaveBeenCalled()
  })
  test('no reset zoom button on whole job', () => {
    const wrapper = mountView('cpu')
    expect(wrapper.find('[data-testid="job-metric-zoom-reset"]').exists()).toBe(false)
  })
  test('reset zoom', async () => {
    router.setQuery({ view: 'detail', start: '1800000000', end: '1800000600' })
    const wrapper = mountView('cpu')
    await wrapper.get('[data-testid="job-metric-zoom-reset"]').trigger('click')
    expect(router.replace).toHaveBeenLastCalledWith({
      name: 'job-metric',
      params: { cluster: 'foo', id: 1234, metric: 'cpu' },
      query: { view: 'detail' }
    })
  })
})
