import { describe, test, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import SchedulingExitReasons from '@/components/scheduling/SchedulingExitReasons.vue'
import SchedulingTrendBadge from '@/components/scheduling/SchedulingTrendBadge.vue'
import { backfillExitReasons } from '@/composables/SchedulingStatistics'

describe('SchedulingExitReasons.vue', () => {
  test('display only exit reasons reported by slurmctld', () => {
    const wrapper = mount(SchedulingExitReasons, {
      props: {
        title: 'Backfill scheduler',
        reasons: backfillExitReasons,
        counters: { end_job_queue: 42, bf_max_time: 3 }
      }
    })
    const lines = wrapper.findAll('dl > div')
    expect(lines.length).toBe(2)
    expect(lines[0].get('dt').text()).toContain('End of job queue')
    expect(lines[0].get('dd').text()).toBe('42')
    expect(lines[1].get('dt').text()).toContain('Time limit')
    expect(lines[1].get('dd').text()).toBe('3')
    expect(wrapper.findComponent(SchedulingTrendBadge).exists()).toBeFalsy()
  })
  test('display loading placeholder without counters', () => {
    const wrapper = mount(SchedulingExitReasons, {
      props: { title: 'Backfill scheduler', reasons: backfillExitReasons }
    })
    expect(wrapper.find('dl').exists()).toBeFalsy()
    expect(wrapper.find('.animate-pulse').exists()).toBeTruthy()
  })
  test('display trend badges for increased exit reasons', () => {
    const wrapper = mount(SchedulingExitReasons, {
      props: {
        title: 'Backfill scheduler',
        reasons: backfillExitReasons,
        counters: { end_job_queue: 42, bf_max_time: 3 },
        previous: { end_job_queue: 40, bf_max_time: 3 }
      }
    })
    const badges = wrapper.findAllComponents(SchedulingTrendBadge)
    expect(badges.length).toBe(1)
    expect(badges[0].props('trend')).toStrictEqual({
      change: '2',
      direction: 'increase',
      tone: 'neutral'
    })
    const lines = wrapper.findAll('dl > div')
    expect(lines[0].findComponent(SchedulingTrendBadge).exists()).toBeTruthy()
  })
})
