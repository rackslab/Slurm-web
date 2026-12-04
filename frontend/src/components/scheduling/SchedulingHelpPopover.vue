<!--
  Copyright (c) 2026 Rackslab

  This file is part of Slurm-web.

  SPDX-License-Identifier: MIT
-->

<script setup lang="ts">
import { Popover, PopoverButton, PopoverPanel } from '@headlessui/vue'
import { QuestionMarkCircleIcon } from '@heroicons/vue/20/solid'

/* Position classes of the panel relative to the button, centered by default. They
 * can be overridden to keep the panel inside its container. */
const {
  label,
  help,
  position = 'left-1/2 -translate-x-1/2'
} = defineProps<{ label: string; help: string; position?: string }>()
</script>

<template>
  <Popover class="relative inline-flex">
    <PopoverButton
      class="hover:text-slurmweb dark:hover:text-slurmweb-light rounded-full text-gray-300 focus:outline-hidden dark:text-gray-600"
    >
      <span class="sr-only">Help on {{ label }}</span>
      <QuestionMarkCircleIcon class="h-4 w-4" aria-hidden="true" />
    </PopoverButton>
    <transition
      enter-active-class="transition ease-out duration-200"
      enter-from-class="opacity-0 translate-y-1"
      enter-to-class="opacity-100 translate-y-0"
      leave-active-class="transition ease-in duration-150"
      leave-from-class="opacity-100 translate-y-0"
      leave-to-class="opacity-0 translate-y-1"
    >
      <PopoverPanel
        :class="position"
        class="absolute top-6 z-20 w-72 rounded-lg bg-white p-4 text-sm font-normal text-gray-600 shadow-lg ring-1 ring-gray-900/5 dark:bg-gray-800 dark:text-gray-300 dark:ring-gray-100/10"
      >
        <p class="mb-1 font-semibold text-gray-900 dark:text-gray-100">{{ label }}</p>
        <p class="leading-relaxed">{{ help }}</p>
      </PopoverPanel>
    </transition>
  </Popover>
</template>
