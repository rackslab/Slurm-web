import { nextTick } from 'vue'
import { describe, test, expect, beforeEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { useRuntimeStore } from '@/stores/runtime'
import JobView from '@/views/JobView.vue'
import JobBackButton from '@/components/job/JobBackButton.vue'
import JobRunSelector from '@/components/job/JobRunSelector.vue'
import JobStatusBadge from '@/components/job/JobStatusBadge.vue'
import JobControlButtons from '@/components/job/JobControlButtons.vue'
import { init_plugins, getMockClusterDataPoller } from '../lib/common'
import jobRunning from '../assets/job-running.json'
import jobRequeued from '../assets/job-requeued.json'
import jobHeld from '../assets/job-held.json'
import jobPending from '../assets/job-pending.json'
import JobMetricsCharts from '@/components/job/JobMetricsCharts.vue'
import type { RouterMock } from 'vue-router-mock'
import JobFieldRaw from '@/components/job/JobFieldRaw.vue'
import type { SlurmJobDetail } from '@/composables/gateway/slurm/types'

const mockClusterDataPoller = getMockClusterDataPoller<SlurmJobDetail>()

vi.mock('@/composables/DataPoller', () => ({
  useClusterDataPoller: () => mockClusterDataPoller
}))

let router: RouterMock

describe('JobView.vue', () => {
  beforeEach(() => {
    router = init_plugins()
    useRuntimeStore().availableClusters = [
      {
        name: 'foo',
        permissions: { roles: [], actions: [] },
        racksdb: true,
        infrastructure: 'foo',
        metrics: { builtin: true, jobs: true },
        cache: true,
        slurmdbd: {
          jobs_max_hours: 168
        }
      }
    ]
  })
  test('display job details', () => {
    mockClusterDataPoller.data.value = jobRunning
    mockClusterDataPoller.loaded.value = true
    const wrapper = mount(JobView, {
      props: {
        cluster: 'foo',
        id: 1234
      }
    })
    // Check JobBackButton component is rendered
    const backButton = wrapper.findComponent(JobBackButton)
    expect(backButton.exists()).toBe(true)
    expect(backButton.props('cluster')).toBe('foo')
    expect(backButton.text()).toBe('Back to jobs')
    // Check some jobs fields

    // User field has RouterLink, so check JobFieldRaw component and props
    const userField = wrapper.get('dl div#user').getComponent(JobFieldRaw)
    expect(userField.props('field')).toBe(jobRunning.user)
    expect(userField.props('to')).toEqual({
      name: 'user',
      params: { cluster: 'foo', user: jobRunning.user }
    })

    // Account field has RouterLink, so check JobFieldRaw component and props
    const accountField = wrapper.get('dl div#account').getComponent(JobFieldRaw)
    expect(accountField.props('field')).toBe(jobRunning.account)
    expect(accountField.props('to')).toEqual({
      name: 'account',
      params: { cluster: 'foo', account: jobRunning.account }
    })
    // Fields without RouterLink should have text directly accessible
    expect(wrapper.get('dl div#group dd').text()).toBe(jobRunning.group)
    expect(wrapper.get('dl div#priority dd').text()).toBe(jobRunning.priority.number.toString())
    expect(wrapper.get('dl div#workdir dd').text()).toBe(jobRunning.working_directory)
    expect(wrapper.get('dl div#nodes dd').text()).toBe(jobRunning.nodes)
    expect(wrapper.get('dl div#partition dd').text()).toBe(jobRunning.partition)
    expect(wrapper.get('dl div#qos dd').text()).toBe(jobRunning.qos)
  })
  test('highlight job field in route hash', async () => {
    await router.setHash('#user')
    mockClusterDataPoller.data.value = jobRunning
    const wrapper = mount(JobView, {
      props: {
        cluster: 'foo',
        id: 1234
      }
    })
    await nextTick()
    // Check user field is highlighted with specific background color due to
    // #user hash in route while group field is not highlighted.
    expect(wrapper.get('dl div#user').classes('bg-slurmweb-light')).toBe(true)
    expect(wrapper.get('dl div#group').classes('bg-slurmweb-light')).toBe(false)
  })
  test('display state reason of pending job', () => {
    mockClusterDataPoller.data.value = {
      ...jobRunning,
      state: { current: ['PENDING'], reason: 'Priority' }
    }
    mockClusterDataPoller.loaded.value = true
    const wrapper = mount(JobView, {
      props: {
        cluster: 'foo',
        id: 1234
      }
    })
    expect(wrapper.get('#job-state-reason').text()).toBe('Priority')
  })
  test('hide outdated state reason of running job', () => {
    mockClusterDataPoller.data.value = {
      ...jobRunning,
      state: { current: ['RUNNING'], reason: 'BeginTime' }
    }
    mockClusterDataPoller.loaded.value = true
    const wrapper = mount(JobView, {
      props: {
        cluster: 'foo',
        id: 1234
      }
    })
    expect(wrapper.find('#job-state-reason').exists()).toBe(false)
  })
  test('run selector hidden without previous runs', () => {
    mockClusterDataPoller.data.value = jobRunning
    mockClusterDataPoller.loaded.value = true
    const wrapper = mount(JobView, {
      props: {
        cluster: 'foo',
        id: 1234
      }
    })
    expect(wrapper.findComponent(JobRunSelector).exists()).toBe(false)
  })
  test('display latest run of requeued job by default', () => {
    mockClusterDataPoller.data.value = jobRequeued as unknown as SlurmJobDetail
    mockClusterDataPoller.loaded.value = true
    const wrapper = mount(JobView, {
      props: {
        cluster: 'foo',
        id: 1234
      }
    })
    const selector = wrapper.getComponent(JobRunSelector)
    expect(selector.get('#run-label').text()).toBe('Run 2 of 2')
    expect(wrapper.get('dl div#nodes dd').text()).toBe(jobRequeued.nodes)
    expect(wrapper.getComponent(JobStatusBadge).props('status')).toEqual(jobRequeued.state.current)
  })
  test('display previous run of requeued job selected in URL', () => {
    mockClusterDataPoller.data.value = jobRequeued as unknown as SlurmJobDetail
    mockClusterDataPoller.loaded.value = true
    const previousRun = jobRequeued.previous_runs[0]!
    const wrapper = mount(JobView, {
      props: {
        cluster: 'foo',
        id: 1234,
        run: 1
      }
    })
    const selector = wrapper.getComponent(JobRunSelector)
    expect(selector.get('#run-label').text()).toBe('Run 1 of 2')
    expect(wrapper.get('dl div#nodes dd').text()).toBe(previousRun.nodes)
    expect(wrapper.get('dl div#exit-code dd').text()).toContain(previousRun.exit_code.status[0])
    expect(wrapper.getComponent(JobStatusBadge).props('status')).toEqual(['NODE_FAIL'])
  })
  test.each([5, 0, NaN])('display latest run of requeued job with invalid run %s', (run) => {
    mockClusterDataPoller.data.value = jobRequeued as unknown as SlurmJobDetail
    mockClusterDataPoller.loaded.value = true
    const wrapper = mount(JobView, {
      props: {
        cluster: 'foo',
        id: 1234,
        run: run
      }
    })
    expect(wrapper.getComponent(JobRunSelector).get('#run-label').text()).toBe('Run 2 of 2')
    expect(wrapper.get('dl div#nodes dd').text()).toBe(jobRequeued.nodes)
  })
  test('select previous run of requeued job in URL', async () => {
    mockClusterDataPoller.data.value = jobRequeued as unknown as SlurmJobDetail
    mockClusterDataPoller.loaded.value = true
    const wrapper = mount(JobView, {
      props: {
        cluster: 'foo',
        id: 1234
      }
    })
    await wrapper.getComponent(JobRunSelector).get('#run-previous').trigger('click')
    expect(router.push).toHaveBeenCalledWith({
      name: 'job',
      params: { cluster: 'foo', id: 1234 },
      query: { run: 1 },
      hash: ''
    })
  })
  test('select latest run of requeued job removes run from URL', async () => {
    mockClusterDataPoller.data.value = jobRequeued as unknown as SlurmJobDetail
    mockClusterDataPoller.loaded.value = true
    const wrapper = mount(JobView, {
      props: {
        cluster: 'foo',
        id: 1234,
        run: 1
      }
    })
    await wrapper.getComponent(JobRunSelector).get('#run-next').trigger('click')
    expect(router.push).toHaveBeenCalledWith({
      name: 'job',
      params: { cluster: 'foo', id: 1234 },
      query: {},
      hash: ''
    })
  })
  test('display job control buttons with permissions', () => {
    useRuntimeStore().availableClusters[0].permissions.actions = ['jobs-cancel', 'jobs-hold']
    mockClusterDataPoller.data.value = {
      ...jobRunning,
      state: { current: ['PENDING'], reason: 'Priority' }
    }
    mockClusterDataPoller.loaded.value = true
    const wrapper = mount(JobView, {
      props: {
        cluster: 'foo',
        id: 1234
      }
    })
    const controls = wrapper.getComponent(JobControlButtons)
    expect(controls.props('cluster')).toBe('foo')
    expect(controls.props('id')).toBe(1234)
    expect(controls.find('#job-hold-button').exists()).toBe(true)
    expect(controls.find('#job-cancel-button').exists()).toBe(true)
  })
  test('hide job control buttons without permissions', () => {
    mockClusterDataPoller.data.value = jobRunning
    mockClusterDataPoller.loaded.value = true
    const wrapper = mount(JobView, {
      props: {
        cluster: 'foo',
        id: 1234
      }
    })
    expect(wrapper.find('#job-cancel-button').exists()).toBe(false)
  })
  test('hide job control buttons on previous run of requeued job', () => {
    useRuntimeStore().availableClusters[0].permissions.actions = ['jobs-cancel', 'jobs-hold']
    mockClusterDataPoller.data.value = jobRequeued as unknown as SlurmJobDetail
    mockClusterDataPoller.loaded.value = true
    const wrapper = mount(JobView, {
      props: {
        cluster: 'foo',
        id: 1234,
        run: 1
      }
    })
    expect(wrapper.findComponent(JobControlButtons).exists()).toBe(false)
  })
  test('display held job reason and release button', () => {
    useRuntimeStore().availableClusters[0].permissions.actions = ['jobs-hold']
    mockClusterDataPoller.data.value = jobHeld as SlurmJobDetail
    mockClusterDataPoller.loaded.value = true
    const wrapper = mount(JobView, {
      props: {
        cluster: 'foo',
        id: 1234
      }
    })
    expect(wrapper.get('#job-state-reason').text()).toBe('JobHeldAdmin')
    expect(wrapper.find('#job-release-button').exists()).toBe(true)
    expect(wrapper.find('#job-hold-button').exists()).toBe(false)
  })
  test('display job metrics charts for started job', () => {
    mockClusterDataPoller.data.value = jobRunning
    mockClusterDataPoller.loaded.value = true
    const wrapper = mount(JobView, {
      props: { cluster: 'foo', id: 1234 },
      global: { stubs: { JobMetricsCharts: true } }
    })
    const charts = wrapper.findComponent(JobMetricsCharts)
    expect(charts.exists()).toBe(true)
    expect(charts.props('cluster')).toBe('foo')
    expect(charts.props('id')).toBe(1234)
  })
  test('display job metrics charts of previous run selected in URL', () => {
    // Latest run of requeued job is pending, previous run is finished.
    mockClusterDataPoller.data.value = jobRequeued as unknown as SlurmJobDetail
    mockClusterDataPoller.loaded.value = true
    const wrapper = mount(JobView, {
      props: { cluster: 'foo', id: 1234, run: 1 },
      global: { stubs: { JobMetricsCharts: true } }
    })
    const charts = wrapper.findComponent(JobMetricsCharts)
    expect(charts.exists()).toBe(true)
    expect(charts.props('job')).toEqual(jobRequeued.previous_runs[0])
    expect(charts.props('run')).toBe(1)
  })
  test('hide job metrics charts of pending latest run of requeued job', () => {
    mockClusterDataPoller.data.value = jobRequeued as unknown as SlurmJobDetail
    mockClusterDataPoller.loaded.value = true
    const wrapper = mount(JobView, {
      props: { cluster: 'foo', id: 1234 },
      global: { stubs: { JobMetricsCharts: true } }
    })
    expect(wrapper.findComponent(JobMetricsCharts).exists()).toBe(false)
  })
  test('display job metrics charts of latest run of requeued job without run', () => {
    mockClusterDataPoller.data.value = {
      ...jobRunning,
      previous_runs: jobRequeued.previous_runs
    } as unknown as SlurmJobDetail
    mockClusterDataPoller.loaded.value = true
    const wrapper = mount(JobView, {
      props: { cluster: 'foo', id: 1234, run: 2 },
      global: { stubs: { JobMetricsCharts: true } }
    })
    const charts = wrapper.findComponent(JobMetricsCharts)
    expect(charts.props('job').job_id).toBe(jobRunning.job_id)
    expect(charts.props('job').time).toEqual(jobRunning.time)
    // Latest run is not given to follow the latest run when job is requeued again.
    expect(charts.props('run')).toBeUndefined()
  })
  test('hide job metrics charts for pending job', () => {
    mockClusterDataPoller.data.value = jobPending
    mockClusterDataPoller.loaded.value = true
    const wrapper = mount(JobView, {
      props: { cluster: 'foo', id: 1234 },
      global: { stubs: { JobMetricsCharts: true } }
    })
    expect(wrapper.findComponent(JobMetricsCharts).exists()).toBe(false)
  })
  test('hide job metrics charts without job metrics on cluster', () => {
    useRuntimeStore().availableClusters[0].metrics.jobs = false
    mockClusterDataPoller.data.value = jobRunning
    mockClusterDataPoller.loaded.value = true
    const wrapper = mount(JobView, {
      props: { cluster: 'foo', id: 1234 },
      global: { stubs: { JobMetricsCharts: true } }
    })
    expect(wrapper.findComponent(JobMetricsCharts).exists()).toBe(false)
  })
  test('hide job metrics charts without jobs-metrics-view permission', () => {
    const runtimeStore = useRuntimeStore()
    runtimeStore.currentCluster = runtimeStore.availableClusters[0]
    runtimeStore.currentCluster.permissions.actions = ['jobs-view']
    mockClusterDataPoller.data.value = jobRunning
    mockClusterDataPoller.loaded.value = true
    const wrapper = mount(JobView, {
      props: { cluster: 'foo', id: 1234 },
      global: { stubs: { JobMetricsCharts: true } }
    })
    expect(wrapper.findComponent(JobMetricsCharts).exists()).toBe(false)
  })
  test('display job metrics charts with jobs-metrics-view permission', () => {
    const runtimeStore = useRuntimeStore()
    runtimeStore.currentCluster = runtimeStore.availableClusters[0]
    runtimeStore.currentCluster.permissions.actions = ['jobs-view', 'jobs-metrics-view']
    mockClusterDataPoller.data.value = jobRunning
    mockClusterDataPoller.loaded.value = true
    const wrapper = mount(JobView, {
      props: { cluster: 'foo', id: 1234 },
      global: { stubs: { JobMetricsCharts: true } }
    })
    expect(wrapper.findComponent(JobMetricsCharts).exists()).toBe(true)
  })
})
