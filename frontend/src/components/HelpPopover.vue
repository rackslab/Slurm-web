<!--
  Copyright (c) 2026 Rackslab

  This file is part of Slurm-web.

  SPDX-License-Identifier: MIT
-->

<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, useTemplateRef } from 'vue'
import type { ComponentPublicInstance } from 'vue'
import { Popover, PopoverButton, PopoverPanel } from '@headlessui/vue'
import { QuestionMarkCircleIcon } from '@heroicons/vue/20/solid'

const { label, help } = defineProps<{ label: string; help: string }>()

/* Width of the panel in pixels, must match its w-72 class. */
const PANEL_WIDTH = 288
/* Gap between the button and the panel, in pixels. */
const GAP = 8
/* Minimal distance between the panel and the edges of the viewport or the left
 * menu, in pixels. */
const MARGIN = 8

const button = useTemplateRef<ComponentPublicInstance>('button')
const panel = useTemplateRef<ComponentPublicInstance>('panel')
const style = ref({ top: '0px', left: '0px' })

function element(instance: ComponentPublicInstance | null): HTMLElement | null {
  return (instance?.$el as HTMLElement | undefined) ?? null
}

/* Left limit of the panel, on the right of the left menu when it is displayed
 * beside the content. */
function minLeft(): number {
  const menu = document.querySelector('[data-main-menu]')
  if (menu) {
    const rect = menu.getBoundingClientRect()
    if (rect.width > 0) {
      return rect.right + MARGIN
    }
  }
  return MARGIN
}

/* Place the panel in fixed position below the button, centered on it, but kept
 * inside the viewport and never below the left menu. It is displayed above the
 * button when there is not enough room below. */
function updatePosition() {
  const buttonElement = element(button.value)
  if (!buttonElement) {
    return
  }
  const rect = buttonElement.getBoundingClientRect()
  const maxLeft = window.innerWidth - PANEL_WIDTH - MARGIN
  const left = Math.max(minLeft(), Math.min(rect.left + rect.width / 2 - PANEL_WIDTH / 2, maxLeft))
  let top = rect.bottom + GAP
  const panelElement = element(panel.value)
  if (panelElement) {
    const height = panelElement.offsetHeight
    if (top + height > window.innerHeight - MARGIN && rect.top - GAP - height >= MARGIN) {
      top = rect.top - GAP - height
    }
  }
  style.value = { top: `${top}px`, left: `${left}px` }
}

async function open() {
  updatePosition()
  /* Update again once the panel is rendered, with its actual height. */
  await nextTick()
  updatePosition()
}

function follow() {
  if (panel.value) {
    updatePosition()
  }
}

/* When the popover is closed with a click outside, headlessui gives focus back to
 * the button. This focus is not wanted with a mouse, it would keep the button
 * styled as focused (ex: revealed) until the next click. */
function release(event: MouseEvent) {
  const buttonElement = element(button.value)
  const target = event.target as Node | null
  if (
    buttonElement &&
    document.activeElement === buttonElement &&
    target &&
    !buttonElement.contains(target) &&
    !element(panel.value)?.contains(target)
  ) {
    buttonElement.blur()
  }
}

onMounted(() => {
  window.addEventListener('scroll', follow, { capture: true, passive: true })
  window.addEventListener('resize', follow, { passive: true })
  window.addEventListener('click', release)
})

onBeforeUnmount(() => {
  window.removeEventListener('scroll', follow, { capture: true })
  window.removeEventListener('resize', follow)
  window.removeEventListener('click', release)
})
</script>

<template>
  <Popover class="relative inline-flex">
    <PopoverButton
      ref="button"
      class="hover:text-slurmweb dark:hover:text-slurmweb-light rounded-full text-gray-300 focus:outline-hidden dark:text-gray-600"
      @click="open"
    >
      <span class="sr-only">Help on {{ label }}</span>
      <QuestionMarkCircleIcon class="h-4 w-4" aria-hidden="true" />
    </PopoverButton>
    <Teleport to="body">
      <transition
        enter-active-class="transition-opacity ease-out duration-200"
        enter-from-class="opacity-0"
        enter-to-class="opacity-100"
        leave-active-class="transition-opacity ease-in duration-150"
        leave-from-class="opacity-100"
        leave-to-class="opacity-0"
      >
        <PopoverPanel
          ref="panel"
          :style="style"
          class="fixed z-50 w-72 rounded-lg bg-white p-4 text-left text-sm font-normal whitespace-normal text-gray-600 shadow-lg ring-1 ring-gray-900/5 dark:bg-gray-800 dark:text-gray-300 dark:ring-gray-100/10"
        >
          <p class="mb-1 font-semibold text-gray-900 dark:text-gray-100">{{ label }}</p>
          <p class="leading-relaxed">{{ help }}</p>
        </PopoverPanel>
      </transition>
    </Teleport>
  </Popover>
</template>
