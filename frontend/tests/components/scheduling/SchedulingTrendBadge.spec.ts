import { describe, test, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import { ArrowDownIcon, ArrowUpIcon } from '@heroicons/vue/20/solid'
import SchedulingTrendBadge from '@/components/scheduling/SchedulingTrendBadge.vue'

// Heroicons are functional components that findComponent() cannot distinguish,
// rendered icons are compared to the paths of reference icons.
function iconPath(icon: typeof ArrowUpIcon): string {
  return mount(icon).get('path').attributes('d') as string
}

describe('SchedulingTrendBadge.vue', () => {
  test('display increase with up arrow', () => {
    const wrapper = mount(SchedulingTrendBadge, {
      props: { trend: { change: '3', direction: 'increase', tone: 'neutral' } }
    })
    expect(wrapper.findAll('svg').length).toBe(1)
    expect(wrapper.get('svg path').attributes('d')).toBe(iconPath(ArrowUpIcon))
    expect(wrapper.get('.sr-only').text()).toBe('Increased by')
    expect(wrapper.text()).toContain('3')
    expect(wrapper.classes()).toContain('bg-gray-100')
  })
  test('display decrease with down arrow', () => {
    const wrapper = mount(SchedulingTrendBadge, {
      props: { trend: { change: '1.2 ms', direction: 'decrease', tone: 'good' } }
    })
    expect(wrapper.findAll('svg').length).toBe(1)
    expect(wrapper.get('svg path').attributes('d')).toBe(iconPath(ArrowDownIcon))
    expect(wrapper.get('.sr-only').text()).toBe('Decreased by')
    expect(wrapper.text()).toContain('1.2 ms')
    expect(wrapper.classes()).toContain('bg-green-100')
  })
  test('display bad trend in red', () => {
    const wrapper = mount(SchedulingTrendBadge, {
      props: { trend: { change: '5', direction: 'increase', tone: 'bad' } }
    })
    expect(wrapper.classes()).toContain('bg-red-100')
    expect(wrapper.get('svg').classes()).toContain('text-red-500')
  })
})
