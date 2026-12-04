import { describe, test, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import SchedulingMetricCard from '@/components/scheduling/SchedulingMetricCard.vue'
import HelpPopover from '@/components/HelpPopover.vue'
import SchedulingTrendBadge from '@/components/scheduling/SchedulingTrendBadge.vue'
import type { SchedulingMetric } from '@/composables/SchedulingStatistics'
import type { SlurmDiagStatistics } from '@/composables/gateway/slurm/types'
import diag from '../../assets/diag.json'

const metric: SchedulingMetric = {
  key: 'bf_cycle_max',
  label: 'Max cycle',
  unit: 'microseconds',
  trend: 'increase-bad',
  help: 'Execution time of the longest backfill scheduling cycle.'
}

describe('SchedulingMetricCard.vue', () => {
  test('display metric label and value', () => {
    const wrapper = mount(SchedulingMetricCard, {
      props: { metric: metric, diag: { ...diag, bf_cycle_max: 98213 } as SlurmDiagStatistics }
    })
    expect(wrapper.text()).toContain('Max cycle')
    expect(wrapper.get('#metric-bf_cycle_max').text()).toBe('98.2 ms')
  })
  test('display time elapsed for timestamps', () => {
    const wrapper = mount(SchedulingMetricCard, {
      props: {
        metric: {
          key: 'bf_when_last_cycle',
          label: 'Last cycle end',
          unit: 'timestamp',
          help: 'Time when the last backfill scheduling cycle ended.'
        },
        diag: {
          ...diag,
          req_time: { set: true, infinite: false, number: 1000 },
          bf_when_last_cycle: { set: true, infinite: false, number: 977 }
        } as SlurmDiagStatistics
      }
    })
    expect(wrapper.get('#metric-bf_when_last_cycle').text()).toBe(
      new Date(977 * 1000).toLocaleString()
    )
    expect(wrapper.text()).toContain('23 seconds ago')
  })
  test('display loading placeholder without data', () => {
    const wrapper = mount(SchedulingMetricCard, { props: { metric: metric } })
    expect(wrapper.find('#metric-bf_cycle_max').exists()).toBeFalsy()
    expect(wrapper.find('.animate-pulse').exists()).toBeTruthy()
  })
  test('show help on click', async () => {
    const wrapper = mount(SchedulingMetricCard, {
      props: { metric: metric, diag: diag as SlurmDiagStatistics },
      global: { stubs: { teleport: true } }
    })
    const popover = wrapper.getComponent(HelpPopover)
    expect(popover.text()).not.toContain(metric.help)
    await popover.get('button').trigger('click')
    expect(popover.text()).toContain(metric.help)
  })
  test('display trend badge with previous result', () => {
    const wrapper = mount(SchedulingMetricCard, {
      props: {
        metric: metric,
        diag: { ...diag, bf_cycle_max: 98213 } as SlurmDiagStatistics,
        previous: { ...diag, bf_cycle_max: 50000 } as SlurmDiagStatistics
      }
    })
    const badge = wrapper.getComponent(SchedulingTrendBadge)
    expect(badge.props('trend')).toStrictEqual({
      change: '48.2 ms',
      direction: 'increase',
      tone: 'bad'
    })
    expect(badge.classes()).toContain('bg-red-100')
  })
  test('no trend badge without previous result', () => {
    const wrapper = mount(SchedulingMetricCard, {
      props: { metric: metric, diag: diag as SlurmDiagStatistics }
    })
    expect(wrapper.findComponent(SchedulingTrendBadge).exists()).toBeFalsy()
  })
  test('no trend badge for timestamps', () => {
    const wrapper = mount(SchedulingMetricCard, {
      props: {
        metric: {
          key: 'bf_when_last_cycle',
          label: 'Last cycle end',
          unit: 'timestamp',
          help: 'Time when the last backfill scheduling cycle ended.'
        },
        diag: diag as SlurmDiagStatistics,
        previous: {
          ...diag,
          bf_when_last_cycle: { set: true, infinite: false, number: 1 }
        } as SlurmDiagStatistics
      }
    })
    expect(wrapper.findComponent(SchedulingTrendBadge).exists()).toBeFalsy()
  })
})
