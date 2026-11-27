<!--
  Copyright (c) 2026 Rackslab

  This file is part of Slurm-web.

  SPDX-License-Identifier: MIT
-->

<script setup lang="ts">
import { computed } from 'vue'
import {
  Dialog,
  DialogPanel,
  Disclosure,
  DisclosureButton,
  DisclosurePanel,
  TransitionChild,
  TransitionRoot
} from '@headlessui/vue'
import {
  ChartBarIcon,
  ChevronDownIcon,
  ClockIcon,
  EyeIcon,
  Square2StackIcon
} from '@heroicons/vue/20/solid'
import { XMarkIcon } from '@heroicons/vue/24/outline'
import JobMetricRangeSlider from '@/components/job/JobMetricRangeSlider.vue'
import type { JobMetricDetailItem, JobMetricResource } from '@/composables/JobMetricsCharts'

/* Settings drawer of job metric chart in fullscreen view: display of job aggregate
 * or detail per node or GPU with selection of nodes or GPUs, and time range with
 * absolute or relative times. Time range bounds are timestamps in seconds,
 * undefined bounds select the job start and end. An empty selection selects all
 * nodes or GPUs. */
const { resource, items, jobStart, jobEnd } = defineProps<{
  resource: JobMetricResource
  items: JobMetricDetailItem[]
  jobStart: number
  jobEnd: number
}>()

/* Drawer is opened from the right side of the screen, like filters panels */
const open = defineModel<boolean>('open', { required: true })

const detail = defineModel<boolean>('detail', { required: true })
const selection = defineModel<string[]>('selection', { required: true })
const start = defineModel<number | undefined>('start')
const end = defineModel<number | undefined>('end')
const relative = defineModel<boolean>('relative', { required: true })

const detailLabel = computed(() => (resource === 'gpu' ? 'Per GPU' : 'Per node'))
const itemsTitle = computed(() => (resource === 'gpu' ? 'GPUs' : 'Nodes'))

function isSelected(id: string): boolean {
  return selection.value.length === 0 || selection.value.includes(id)
}

function toggleItem(id: string) {
  const selected = items.map((item) => item.id).filter((itemId) => isSelected(itemId))
  const result = isSelected(id) ? selected.filter((itemId) => itemId !== id) : [...selected, id]
  // All items selected is represented by an empty selection, so that items
  // appearing later are also displayed. Keep at least one item selected.
  if (result.length === 0) return
  selection.value = result.length === items.length ? [] : result
}

function selectOnly(id: string) {
  selection.value = items.length === 1 ? [] : [id]
}

const buttonClasses =
  'relative inline-flex flex-1 items-center justify-center px-3 py-2 text-xs font-semibold ring-1 ring-gray-300 ring-inset focus:z-10 dark:ring-gray-600'
const activeClasses = 'bg-slurmweb dark:bg-slurmweb-dark text-white'
const inactiveClasses =
  'bg-white text-gray-900 hover:bg-gray-50 dark:bg-gray-800 dark:text-gray-200 hover:dark:bg-gray-700'
/* Sections of the pane, with the same look as jobs and resources filters panels */
const sectionClasses = 'border-t border-gray-200 px-4 py-6 dark:border-gray-600'
const sectionButtonClasses =
  'flex w-full items-center justify-between px-2 py-3 text-sm text-gray-400'
const sectionIconClasses = '-mt-1 mr-2 -ml-1 h-8 w-8 rounded-full p-2 text-white'
const iconButtonClasses =
  'text-gray-400 hover:text-slurmweb dark:hover:text-slurmweb-light rounded-md'
</script>

<template>
  <TransitionRoot as="template" :show="open">
    <Dialog as="div" class="relative z-40" @close="open = false">
      <TransitionChild
        as="template"
        enter="ease-in-out duration-500"
        enter-from="opacity-0"
        enter-to="opacity-100"
        leave="ease-in-out duration-500"
        leave-from="opacity-100"
        leave-to="opacity-0"
      >
        <div class="fixed inset-0 bg-gray-400/50 transition-opacity dark:bg-gray-900/60" />
      </TransitionChild>

      <div class="fixed inset-0 z-40 flex">
        <TransitionChild
          as="template"
          enter="transition ease-in-out duration-300 transform"
          enter-from="translate-x-full"
          enter-to="translate-x-0"
          leave="transition ease-in-out duration-300 transform"
          leave-from="translate-x-0"
          leave-to="translate-x-full"
        >
          <DialogPanel
            class="relative ml-auto flex h-full w-full max-w-xs flex-col overflow-y-auto bg-white py-4 pb-12 shadow-xl dark:bg-gray-700"
            data-testid="job-metric-settings"
          >
            <div class="flex items-center justify-between px-4">
              <h2 class="text-lg font-medium text-gray-900 dark:text-gray-100">Chart options</h2>
              <button
                type="button"
                class="-mr-2 flex h-10 w-10 items-center justify-center rounded-md p-2 text-gray-400"
                data-testid="job-metric-settings-close"
                @click="open = false"
              >
                <span class="sr-only">Close</span>
                <XMarkIcon class="h-6 w-6" aria-hidden="true" />
              </button>
            </div>

            <div class="mt-4">
              <Disclosure
                as="div"
                :class="sectionClasses"
                :default-open="true"
                v-slot="{ open }"
                data-testid="job-metric-section-series"
              >
                <h3 class="-mx-2 -my-3 flow-root">
                  <DisclosureButton :class="sectionButtonClasses">
                    <span class="flex">
                      <ChartBarIcon :class="[sectionIconClasses, 'bg-slurmweb']" />
                      <span class="font-medium text-gray-900 dark:text-gray-100">Series</span>
                    </span>
                    <span class="ml-6 flex items-center">
                      <ChevronDownIcon
                        :class="[open ? '-rotate-180' : 'rotate-0', 'h-5 w-5 transform']"
                        aria-hidden="true"
                      />
                    </span>
                  </DisclosureButton>
                </h3>
                <DisclosurePanel class="pt-6">
                  <span class="isolate flex rounded-md shadow-xs">
                    <button
                      type="button"
                      data-testid="job-metric-display-job"
                      :class="[
                        !detail ? activeClasses : inactiveClasses,
                        buttonClasses,
                        'rounded-l-md'
                      ]"
                      @click="detail = false"
                    >
                      Job
                    </button>
                    <button
                      type="button"
                      data-testid="job-metric-display-detail"
                      :class="[
                        detail ? activeClasses : inactiveClasses,
                        buttonClasses,
                        'rounded-r-md'
                      ]"
                      @click="detail = true"
                    >
                      {{ detailLabel }}
                    </button>
                  </span>
                  <div v-if="detail" class="mt-6" data-testid="job-metric-items">
                    <div class="mb-3 flex items-center justify-between">
                      <h4 class="text-sm font-medium text-gray-900 dark:text-gray-100">
                        {{ itemsTitle }}
                      </h4>
                      <button
                        v-if="selection.length"
                        type="button"
                        :class="iconButtonClasses"
                        title="Select all"
                        data-testid="job-metric-items-all"
                        @click="selection = []"
                      >
                        <span class="sr-only">Select all</span>
                        <Square2StackIcon class="h-5 w-5" aria-hidden="true" />
                      </button>
                    </div>
                    <p v-if="!items.length" class="text-sm text-gray-400">No data available</p>
                    <ul class="space-y-4">
                      <li
                        v-for="item in items"
                        :key="item.id"
                        class="group flex items-center justify-between"
                      >
                        <label class="flex min-w-0 items-center">
                          <input
                            type="checkbox"
                            class="text-slurmweb focus:ring-slurmweb h-4 w-4 rounded-sm border-gray-300"
                            :data-testid="`job-metric-item-${item.id}`"
                            :checked="isSelected(item.id)"
                            @change="toggleItem(item.id)"
                          />
                          <span class="ml-3 truncate text-sm text-gray-500 dark:text-gray-300">{{
                            item.label
                          }}</span>
                        </label>
                        <button
                          type="button"
                          :class="[
                            iconButtonClasses,
                            'invisible group-hover:visible focus:visible'
                          ]"
                          :title="`Show only ${item.label}`"
                          :data-testid="`job-metric-item-only-${item.id}`"
                          @click="selectOnly(item.id)"
                        >
                          <span class="sr-only">Show only {{ item.label }}</span>
                          <EyeIcon class="h-4 w-4" aria-hidden="true" />
                        </button>
                      </li>
                    </ul>
                  </div>
                </DisclosurePanel>
              </Disclosure>

              <Disclosure
                as="div"
                :class="sectionClasses"
                :default-open="true"
                v-slot="{ open }"
                data-testid="job-metric-section-range"
              >
                <h3 class="-mx-2 -my-3 flow-root">
                  <DisclosureButton :class="sectionButtonClasses">
                    <span class="flex">
                      <ClockIcon :class="[sectionIconClasses, 'bg-gray-600 dark:bg-gray-500']" />
                      <span class="font-medium text-gray-900 dark:text-gray-100">Time range</span>
                    </span>
                    <span class="ml-6 flex items-center">
                      <ChevronDownIcon
                        :class="[open ? '-rotate-180' : 'rotate-0', 'h-5 w-5 transform']"
                        aria-hidden="true"
                      />
                    </span>
                  </DisclosureButton>
                </h3>
                <DisclosurePanel class="pt-6">
                  <JobMetricRangeSlider
                    v-model:start="start"
                    v-model:end="end"
                    v-model:relative="relative"
                    :job-start="jobStart"
                    :job-end="jobEnd"
                  />
                </DisclosurePanel>
              </Disclosure>
            </div>
          </DialogPanel>
        </TransitionChild>
      </div>
    </Dialog>
  </TransitionRoot>
</template>
