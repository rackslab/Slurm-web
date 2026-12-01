import { describe, test, expect, beforeEach, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { useRuntimeStore } from '@/stores/runtime'
import { useAuthStore } from '@/stores/auth'
import JobControlButtons from '@/components/job/JobControlButtons.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import { APIServerError, PermissionError } from '@/composables/HTTPErrors'
import { init_plugins } from '../../lib/common'
import jobRunning from '../../assets/job-running.json'
import jobPending from '../../assets/job-pending.json'
import jobCompleted from '../../assets/job-completed.json'
import jobHeldAsset from '../../assets/job-held.json'
import type { SlurmJobDetail } from '@/composables/gateway/slurm/types'

const jobHeld = jobHeldAsset as SlurmJobDetail

const mockGatewayAPI = {
  job_cancel: vi.fn(),
  job_hold: vi.fn(),
  job_release: vi.fn()
}

vi.mock('@/composables/GatewayAPI', () => ({
  useGatewayAPI: () => mockGatewayAPI
}))

function setActions(actions: string[]) {
  useRuntimeStore().availableClusters = [
    {
      name: 'foo',
      permissions: { roles: [], actions: actions },
      racksdb: true,
      infrastructure: 'foo',
      metrics: true,
      cache: true,
      slurmdbd: {
        jobs_max_hours: 168
      }
    }
  ]
}

function mountButtons(job: SlurmJobDetail) {
  return mount(JobControlButtons, {
    props: { cluster: 'foo', id: 1234, job: job },
    global: { stubs: { ConfirmDialog: true } }
  })
}

function buttonsIds(wrapper: ReturnType<typeof mountButtons>): string[] {
  return wrapper.findAll('button').map((button) => button.attributes('id') as string)
}

describe('JobControlButtons.vue', () => {
  beforeEach(() => {
    init_plugins()
    for (const fn of Object.values(mockGatewayAPI)) fn.mockReset()
    useAuthStore().username = 'nobody'
  })
  test('no buttons without permissions', () => {
    setActions([])
    const wrapper = mountButtons(jobPending as SlurmJobDetail)
    expect(wrapper.find('button').exists()).toBe(false)
  })
  test('hold and cancel buttons on pending job with broad permissions', () => {
    setActions(['jobs-cancel', 'jobs-hold'])
    const wrapper = mountButtons(jobPending as SlurmJobDetail)
    expect(buttonsIds(wrapper)).toStrictEqual(['job-hold-button', 'job-cancel-button'])
  })
  test('release and cancel buttons on held job', () => {
    // Slurm holds jobs held by Slurm-web with administrator hold.
    expect(jobHeld.state.reason).toBe('JobHeldAdmin')
    setActions(['jobs-cancel', 'jobs-hold'])
    const wrapper = mountButtons(jobHeld)
    expect(buttonsIds(wrapper)).toStrictEqual(['job-release-button', 'job-cancel-button'])
  })
  test('only cancel button on running job', () => {
    setActions(['jobs-cancel', 'jobs-hold'])
    const wrapper = mountButtons(jobRunning as SlurmJobDetail)
    expect(buttonsIds(wrapper)).toStrictEqual(['job-cancel-button'])
  })
  test('no buttons on terminated job', () => {
    setActions(['jobs-cancel', 'jobs-hold'])
    const wrapper = mountButtons(jobCompleted as SlurmJobDetail)
    expect(wrapper.find('button').exists()).toBe(false)
  })
  test('own permissions on own job', () => {
    setActions(['jobs-cancel-own', 'jobs-hold-own'])
    // Username comparison is case insensitive.
    useAuthStore().username = jobPending.user.toUpperCase()
    const wrapper = mountButtons(jobPending as SlurmJobDetail)
    expect(buttonsIds(wrapper)).toStrictEqual(['job-hold-button', 'job-cancel-button'])
  })
  test('own permissions on other user job', () => {
    setActions(['jobs-cancel-own', 'jobs-hold-own'])
    const wrapper = mountButtons(jobPending as SlurmJobDetail)
    expect(wrapper.find('button').exists()).toBe(false)
  })
  test('coord permissions on other user job', () => {
    setActions(['jobs-cancel-coord'])
    const wrapper = mountButtons(jobPending as SlurmJobDetail)
    expect(buttonsIds(wrapper)).toStrictEqual(['job-cancel-button'])
  })
  test('cancel job after confirmation', async () => {
    setActions(['jobs-cancel'])
    mockGatewayAPI.job_cancel.mockResolvedValue({ job_id: 1234, operation: 'cancel' })
    const wrapper = mountButtons(jobRunning as SlurmJobDetail)
    const dialog = wrapper.findComponent(ConfirmDialog)
    expect(dialog.props('show')).toBe(false)
    await wrapper.get('button#job-cancel-button').trigger('click')
    expect(dialog.props('show')).toBe(true)
    expect(dialog.props('title')).toBe('Cancel job 1234')
    expect(dialog.props('confirmLabel')).toBe('Cancel job')
    // Nothing is sent before confirmation
    expect(mockGatewayAPI.job_cancel).not.toHaveBeenCalled()
    dialog.vm.$emit('confirm')
    await flushPromises()
    expect(mockGatewayAPI.job_cancel).toHaveBeenCalledWith('foo', 1234)
    expect(dialog.props('show')).toBe(false)
    const notifications = useRuntimeStore().notifications
    expect(notifications[notifications.length - 1].message).toBe('Job 1234 cancelled')
  })
  test('hold and release job after confirmation', async () => {
    setActions(['jobs-hold'])
    for (const [job, operation] of [
      [jobPending, 'hold'],
      [jobHeld, 'release']
    ] as const) {
      const wrapper = mountButtons(job as SlurmJobDetail)
      await wrapper.get(`button#job-${operation}-button`).trigger('click')
      wrapper.findComponent(ConfirmDialog).vm.$emit('confirm')
      await flushPromises()
      expect(mockGatewayAPI[`job_${operation}`]).toHaveBeenCalledWith('foo', 1234)
    }
  })
  test('close dialog without operation', async () => {
    setActions(['jobs-cancel'])
    const wrapper = mountButtons(jobRunning as SlurmJobDetail)
    await wrapper.get('button#job-cancel-button').trigger('click')
    const dialog = wrapper.findComponent(ConfirmDialog)
    dialog.vm.$emit('close')
    await flushPromises()
    expect(dialog.props('show')).toBe(false)
    expect(mockGatewayAPI.job_cancel).not.toHaveBeenCalled()
  })
  test('report server error', async () => {
    setActions(['jobs-hold'])
    mockGatewayAPI.job_hold.mockRejectedValue(
      new APIServerError(400, 'Unable to hold job 1234: Job is no longer pending execution')
    )
    const wrapper = mountButtons(jobPending as SlurmJobDetail)
    await wrapper.get('button#job-hold-button').trigger('click')
    wrapper.findComponent(ConfirmDialog).vm.$emit('confirm')
    await flushPromises()
    const runtimeStore = useRuntimeStore()
    expect(runtimeStore.errors[runtimeStore.errors.length - 1].message).toBe(
      'Unable to hold job 1234: Job is no longer pending execution'
    )
    expect(wrapper.findComponent(ConfirmDialog).props('show')).toBe(false)
  })
  test('report permission error', async () => {
    setActions(['jobs-cancel-coord'])
    mockGatewayAPI.job_cancel.mockRejectedValue(new PermissionError('Forbidden'))
    const wrapper = mountButtons(jobRunning as SlurmJobDetail)
    await wrapper.get('button#job-cancel-button').trigger('click')
    wrapper.findComponent(ConfirmDialog).vm.$emit('confirm')
    await flushPromises()
    const runtimeStore = useRuntimeStore()
    expect(runtimeStore.errors[runtimeStore.errors.length - 1].message).toBe(
      'Permission error: Forbidden'
    )
  })
})
