import { describe, test, beforeEach, expect, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { init_plugins, getMockClusterDataPoller } from '../../lib/common'
import JobMetricsSummary from '@/components/job/JobMetricsSummary.vue'
import SchedulingHelpPopover from '@/components/scheduling/SchedulingHelpPopover.vue'
import jobRunning from '../../assets/job-running.json'
import jobGpusRunning from '../../assets/job-gpus-running.json'
import type { JobMetricsSummary as JobMetricsSummaryResult } from '@/composables/gateway/types/metrics'
import type { SlurmJobDetail } from '@/composables/gateway/slurm/types'

const mockClusterDataPoller = getMockClusterDataPoller<JobMetricsSummaryResult>()

const useClusterDataPoller = vi.hoisted(() => vi.fn())
vi.mock('@/composables/DataPoller', () => ({
  useClusterDataPoller
}))

const summary: JobMetricsSummaryResult = {
  cpu: 23.4,
  memory_peak: 41.2,
  memory_average: 30.6,
  gpu: 8.42,
  gpu_memory_peak: 12.0,
  gpu_memory_average: 9.1
}

function mountSummary(job: unknown, run?: number) {
  return mount(JobMetricsSummary, {
    props: { cluster: 'foo', id: 1234, job: job as SlurmJobDetail, run }
  })
}

function tileText(wrapper: ReturnType<typeof mountSummary>, id: string) {
  return wrapper.get(`[data-testid="job-metrics-summary-${id}"]`).text()
}

describe('JobMetricsSummary.vue', () => {
  beforeEach(() => {
    init_plugins()
    useClusterDataPoller.mockClear()
    useClusterDataPoller.mockReturnValue(mockClusterDataPoller)
    mockClusterDataPoller.data.value = summary
    mockClusterDataPoller.loaded.value = true
    mockClusterDataPoller.unable.value = false
    vi.mocked(mockClusterDataPoller.pause).mockClear()
    vi.mocked(mockClusterDataPoller.setParam).mockClear()
  })
  test('poll summary of the job', () => {
    mountSummary(jobRunning)
    expect(useClusterDataPoller).toHaveBeenCalledWith('foo', 'job_metrics_summary', 30000, {
      job: 1234
    })
  })
  test('poll summary of the selected run of requeued job', () => {
    mountSummary(jobRunning, 2)
    expect(useClusterDataPoller).toHaveBeenCalledWith('foo', 'job_metrics_summary', 30000, {
      job: 1234,
      run: 2
    })
  })
  test('update query when selected run changes', async () => {
    const wrapper = mountSummary(jobRunning, 2)
    await wrapper.setProps({ run: 1 })
    expect(mockClusterDataPoller.setParam).toHaveBeenCalledWith({ job: 1234, run: 1 })
  })
  test('display CPU and memory tiles for job without GPU', () => {
    const wrapper = mountSummary(jobRunning)
    expect(wrapper.find('[data-testid="job-metrics-summary-cpu"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="job-metrics-summary-memory"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="job-metrics-summary-gpu"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="job-metrics-summary-gpu-memory"]').exists()).toBe(false)
    expect(tileText(wrapper, 'cpu')).toBe('CPUHelp on CPU23 %')
    expect(tileText(wrapper, 'memory')).toBe('Memory peakHelp on Memory peak41 %avg 31 %')
  })
  test('display GPU tiles for job with GPU', () => {
    const wrapper = mountSummary(jobGpusRunning)
    expect(tileText(wrapper, 'gpu')).toBe('GPUHelp on GPU8.4 %')
    expect(tileText(wrapper, 'gpu-memory')).toBe(
      'GPU memory peakHelp on GPU memory peak12 %avg 9.1 %'
    )
  })
  test('display help on every value', () => {
    const wrapper = mountSummary(jobGpusRunning)
    const helps = wrapper.findAllComponents(SchedulingHelpPopover)
    expect(helps.map((help) => help.props('label'))).toEqual([
      'CPU',
      'Memory peak',
      'GPU',
      'GPU memory peak'
    ])
    expect(helps[0].props('help')).toContain('CPU time consumed')
    expect(helps[1].props('help')).toContain('memory allocated to the job')
  })
  test('keep help popovers inside the grid of tiles', () => {
    const wrapper = mountSummary(jobGpusRunning)
    const helps = wrapper.findAllComponents(SchedulingHelpPopover)
    // First tile extends to the right, last tile to the left.
    expect(helps[0].props('position')).toBe('left-0')
    expect(helps[3].props('position')).toBe('right-0')
  })
  test('span 2 tiles over the full width for job without GPU', () => {
    const wrapper = mountSummary(jobRunning)
    const grid = wrapper.get('[data-testid="job-metrics-summary"]')
    expect(grid.classes()).toContain('grid-cols-2')
    expect(grid.classes()).not.toContain('sm:grid-cols-4')
    const helps = wrapper.findAllComponents(SchedulingHelpPopover)
    expect(helps.map((help) => help.props('position'))).toEqual(['left-0', 'right-0'])
  })
  test('display 4 columns of tiles for job with GPU', () => {
    const wrapper = mountSummary(jobGpusRunning)
    expect(wrapper.get('[data-testid="job-metrics-summary"]').classes()).toContain('sm:grid-cols-4')
  })
  test('display no data for null values', () => {
    mockClusterDataPoller.data.value = {
      cpu: null,
      memory_peak: null,
      memory_average: null,
      gpu: null,
      gpu_memory_peak: null,
      gpu_memory_average: null
    }
    const wrapper = mountSummary(jobGpusRunning)
    expect(tileText(wrapper, 'cpu')).toBe('CPUHelp on CPU–No data')
    expect(tileText(wrapper, 'memory')).toBe('Memory peakHelp on Memory peak–No data')
    expect(wrapper.findAll('[data-testid="job-metrics-summary-value"]')).toHaveLength(0)
  })
  test('hide average when missing', () => {
    mockClusterDataPoller.data.value = { ...summary, memory_average: null }
    const wrapper = mountSummary(jobRunning)
    expect(tileText(wrapper, 'memory')).toBe('Memory peakHelp on Memory peak41 %')
  })
  test('display no data for empty summary of job not started', () => {
    mockClusterDataPoller.data.value = {}
    const wrapper = mountSummary(jobRunning)
    expect(tileText(wrapper, 'cpu')).toBe('CPUHelp on CPU–No data')
  })
  test('display placeholders while loading', () => {
    mockClusterDataPoller.loaded.value = false
    mockClusterDataPoller.data.value = undefined
    const wrapper = mountSummary(jobRunning)
    expect(wrapper.findAll('[data-testid="job-metrics-summary-loading"]')).toHaveLength(2)
    expect(wrapper.findAll('[data-testid="job-metrics-summary-value"]')).toHaveLength(0)
  })
  test('hide summary when unable to retrieve it', () => {
    mockClusterDataPoller.unable.value = true
    const wrapper = mountSummary(jobRunning)
    expect(wrapper.find('[data-testid="job-metrics-summary"]').exists()).toBe(false)
  })
  test('pause polling of finished job once summary is loaded', async () => {
    // Job terminated 1 hour ago
    const end = Math.floor(Date.now() / 1000) - 3600
    mockClusterDataPoller.data.value = undefined
    mountSummary({ ...jobRunning, time: { ...jobRunning.time, end: end } })
    mockClusterDataPoller.data.value = summary
    await flushPromises()
    expect(mockClusterDataPoller.pause).toHaveBeenCalledOnce()
  })
  test('keep polling running job', async () => {
    mockClusterDataPoller.data.value = undefined
    mountSummary(jobRunning)
    mockClusterDataPoller.data.value = summary
    await flushPromises()
    expect(mockClusterDataPoller.pause).not.toHaveBeenCalled()
  })
})
