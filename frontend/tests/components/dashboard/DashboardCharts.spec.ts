import { describe, test, beforeEach, expect } from 'vitest'
import { shallowMount } from '@vue/test-utils'
import { useRuntimeStore } from '@/stores/runtime'
import { init_plugins } from '../../lib/common'
import DashboardCharts from '@/components/dashboard/DashboardCharts.vue'
import ChartJobsHistogram from '@/components/dashboard/ChartJobsHistogram.vue'
import ChartResourcesHistogram from '@/components/dashboard/ChartResourcesHistogram.vue'

describe('DashboardCharts.vue', () => {
  beforeEach(() => {
    init_plugins()
    const cluster = {
      name: 'foo',
      permissions: { roles: ['admin'], actions: ['nodes-view', 'jobs-view'] },
      racksdb: true,
      infrastructure: 'foo',
      metrics: { builtin: true, jobs: false },
      cache: true,
      slurmdbd: {
        jobs_max_hours: 168
      }
    }
    const runtimeStore = useRuntimeStore()
    runtimeStore.availableClusters = [cluster]
    runtimeStore.currentCluster = cluster
  })
  test('should display resources and jobs charts', () => {
    const wrapper = shallowMount(DashboardCharts, {
      props: {
        cluster: 'foo'
      }
    })
    // Check presence of resources and jobs charts component
    wrapper.getComponent(ChartResourcesHistogram)
    wrapper.getComponent(ChartJobsHistogram)
  })
  test('should not display resources charts without nodes-view permission', () => {
    const runtimeStore = useRuntimeStore()
    runtimeStore.currentCluster!.permissions.actions =
      runtimeStore.currentCluster!.permissions.actions.filter((action) => action !== 'nodes-view')
    const wrapper = shallowMount(DashboardCharts, {
      props: {
        cluster: 'foo'
      }
    })
    // Check absence of resources chart and presence of jobs charts
    expect(wrapper.findComponent(ChartResourcesHistogram).exists()).toBe(false)
    wrapper.getComponent(ChartJobsHistogram)
  })
  test('should not display jobs charts without jobs-view permission', () => {
    const runtimeStore = useRuntimeStore()
    runtimeStore.currentCluster!.permissions.actions =
      runtimeStore.currentCluster!.permissions.actions.filter((action) => action !== 'jobs-view')
    const wrapper = shallowMount(DashboardCharts, {
      props: {
        cluster: 'foo'
      }
    })
    // Check absence of jobs chart and presence of resources charts
    wrapper.getComponent(ChartResourcesHistogram)
    expect(wrapper.findComponent(ChartJobsHistogram).exists()).toBe(false)
  })
})
