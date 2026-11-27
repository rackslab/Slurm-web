import { describe, test, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import { DateTime } from 'luxon'
import JobMetricRangeSlider from '@/components/job/JobMetricRangeSlider.vue'

const JOB_START = 1800000000

function mountSlider(props: Record<string, unknown> = {}) {
  const wrapper = mount(JobMetricRangeSlider, {
    props: {
      jobStart: JOB_START,
      jobEnd: JOB_START + 3600 * 2,
      start: undefined,
      end: undefined,
      relative: false,
      // Relative times model bound like v-model in parent
      'onUpdate:relative': (value: boolean) => wrapper.setProps({ relative: value }),
      ...props
    }
  })
  return wrapper
}

function clock(timestamp: number, format: string): string {
  return DateTime.fromSeconds(timestamp).toFormat(format)
}

function inputElement(wrapper: ReturnType<typeof mountSlider>, testid: string): HTMLInputElement {
  return wrapper.get(`[data-testid="${testid}"]`).element as HTMLInputElement
}

describe('JobMetricRangeSlider.vue', () => {
  test('handles on job bounds by default', () => {
    const wrapper = mountSlider()
    expect(inputElement(wrapper, 'job-metric-range-start').value).toBe('0')
    expect(inputElement(wrapper, 'job-metric-range-end').value).toBe('7200')
    expect(wrapper.get('[data-testid="job-metric-range-start"]').attributes('max')).toBe('7200')
  })
  test('handles on time range', () => {
    const wrapper = mountSlider({ start: JOB_START + 1800, end: JOB_START + 4500 })
    expect(inputElement(wrapper, 'job-metric-range-start').value).toBe('1800')
    expect(inputElement(wrapper, 'job-metric-range-end').value).toBe('4500')
    expect(wrapper.get('[data-testid="job-metric-range-fill"]').attributes('style')).toContain(
      'left: 25%; width: 37.5%'
    )
  })
  test('job bounds in absolute and relative times', async () => {
    const wrapper = mountSlider()
    expect(wrapper.get('[data-testid="job-metric-range-job-start"]').text()).toBe(
      clock(JOB_START, 'HH:mm')
    )
    expect(wrapper.get('[data-testid="job-metric-range-job-end"]').text()).toBe(
      clock(JOB_START + 7200, 'HH:mm')
    )
    expect(wrapper.get('[data-testid="job-metric-range-absolute"]').classes()).toContain(
      'bg-slurmweb'
    )
    await wrapper.get('[data-testid="job-metric-range-relative"]').trigger('click')
    expect(wrapper.emitted('update:relative')).toEqual([[true]])
    expect(wrapper.get('[data-testid="job-metric-range-relative"]').classes()).toContain(
      'bg-slurmweb'
    )
    expect(wrapper.get('[data-testid="job-metric-range-job-start"]').text()).toBe('+0:00')
    expect(wrapper.get('[data-testid="job-metric-range-job-end"]').text()).toBe('+2:00')
  })
  test('step and times depending on job duration', async () => {
    // Job shorter than an hour: times with seconds
    let wrapper = mountSlider({ jobEnd: JOB_START + 1200 })
    expect(wrapper.get('[data-testid="job-metric-range-start"]').attributes('step')).toBe('15')
    expect(wrapper.get('[data-testid="job-metric-range-job-end"]').text()).toBe(
      clock(JOB_START + 1200, 'HH:mm:ss')
    )
    await wrapper.get('[data-testid="job-metric-range-relative"]').trigger('click')
    expect(wrapper.get('[data-testid="job-metric-range-job-end"]').text()).toBe('+20:00')
    // Job of a few hours
    wrapper = mountSlider()
    expect(wrapper.get('[data-testid="job-metric-range-start"]').attributes('step')).toBe('60')
    // Job over multiple days: times with date
    wrapper = mountSlider({ jobEnd: JOB_START + 86400 * 3 })
    expect(wrapper.get('[data-testid="job-metric-range-start"]').attributes('step')).toBe('300')
    expect(wrapper.get('[data-testid="job-metric-range-job-end"]').text()).toBe(
      clock(JOB_START + 86400 * 3, 'dd LLL HH:mm')
    )
    await wrapper.get('[data-testid="job-metric-range-relative"]').trigger('click')
    expect(wrapper.get('[data-testid="job-metric-range-job-end"]').text()).toBe('+3d 0:00')
  })
  test('time of handle displayed over it while sliding', async () => {
    const wrapper = mountSlider()
    const start = wrapper.get('[data-testid="job-metric-range-start"]')
    expect(wrapper.find('[data-testid="job-metric-range-start-tooltip"]').exists()).toBe(false)
    await start.trigger('pointerdown')
    ;(start.element as HTMLInputElement).value = '1800'
    await start.trigger('input')
    expect(wrapper.get('[data-testid="job-metric-range-start-tooltip"]').text()).toBe(
      clock(JOB_START + 1800, 'HH:mm')
    )
    expect(wrapper.find('[data-testid="job-metric-range-end-tooltip"]').exists()).toBe(false)
    await wrapper.get('[data-testid="job-metric-range-relative"]').trigger('click')
    expect(wrapper.get('[data-testid="job-metric-range-start-tooltip"]').text()).toBe('+0:30')
    // Time is hidden when the handle is released
    window.dispatchEvent(new Event('pointerup'))
    await wrapper.vm.$nextTick()
    expect(wrapper.find('[data-testid="job-metric-range-start-tooltip"]').exists()).toBe(false)
  })
  test('time of handle displayed over it while moved with keyboard', async () => {
    const wrapper = mountSlider()
    const end = wrapper.get('[data-testid="job-metric-range-end"]')
    await end.trigger('keydown', { key: 'ArrowLeft' })
    expect(wrapper.get('[data-testid="job-metric-range-end-tooltip"]').text()).toBe(
      clock(JOB_START + 7200, 'HH:mm')
    )
    await end.trigger('blur')
    expect(wrapper.find('[data-testid="job-metric-range-end-tooltip"]').exists()).toBe(false)
  })
  test('move handles without updating time range until release', async () => {
    const wrapper = mountSlider()
    const start = wrapper.get('[data-testid="job-metric-range-start"]')
    ;(start.element as HTMLInputElement).value = '1800'
    await start.trigger('input')
    expect(wrapper.emitted('update:start')).toBeUndefined()
    await start.trigger('change')
    expect(wrapper.emitted('update:start')).toEqual([[JOB_START + 1800]])
    // End of job is kept undefined
    expect(wrapper.emitted('update:end')).toBeUndefined()
  })
  test('time range bounds of job are undefined', async () => {
    const wrapper = mountSlider({ start: JOB_START + 1800, end: JOB_START + 3600 })
    const start = wrapper.get('[data-testid="job-metric-range-start"]')
    ;(start.element as HTMLInputElement).value = '0'
    await start.trigger('input')
    await start.trigger('change')
    expect(wrapper.emitted('update:start')).toEqual([[undefined]])
    const end = wrapper.get('[data-testid="job-metric-range-end"]')
    ;(end.element as HTMLInputElement).value = '7200'
    await end.trigger('input')
    await end.trigger('change')
    expect(wrapper.emitted('update:end')!.at(-1)).toEqual([undefined])
  })
  test('handles do not cross', async () => {
    const wrapper = mountSlider({ start: JOB_START + 1800, end: JOB_START + 3600 })
    const start = wrapper.get('[data-testid="job-metric-range-start"]')
    ;(start.element as HTMLInputElement).value = '5400'
    await start.trigger('input')
    // Start is kept one step before end
    expect((start.element as HTMLInputElement).value).toBe('3540')
    const end = wrapper.get('[data-testid="job-metric-range-end"]')
    ;(end.element as HTMLInputElement).value = '0'
    await end.trigger('input')
    expect((end.element as HTMLInputElement).value).toBe('3600')
    await end.trigger('change')
    expect(wrapper.emitted('update:start')).toEqual([[JOB_START + 3540]])
    // End is unchanged
    expect(wrapper.emitted('update:end')).toBeUndefined()
  })
  test('handles follow time range updates', async () => {
    const wrapper = mountSlider()
    await wrapper.setProps({ start: JOB_START + 900 })
    expect(inputElement(wrapper, 'job-metric-range-start').value).toBe('900')
  })
})
