<!--
  Copyright (c) 2026 Rackslab

  This file is part of Slurm-web.

  SPDX-License-Identifier: MIT
-->

<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Component } from 'vue'
import { PauseCircleIcon, PlayCircleIcon, XCircleIcon } from '@heroicons/vue/24/outline'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import { useGatewayAPI } from '@/composables/GatewayAPI'
import type { JobControlOperation } from '@/composables/GatewayAPI'
import { useErrorsHandler } from '@/composables/ErrorsHandler'
import {
  APIServerError,
  AuthenticationError,
  CanceledRequestError,
  PermissionError
} from '@/composables/HTTPErrors'
import { isJobActive, isJobHeld, isJobPending } from '@/composables/gateway/slurm/job'
import type { SlurmJobDetail } from '@/composables/gateway/slurm/types'
import { useRuntimeStore } from '@/stores/runtime'
import { useAuthStore } from '@/stores/auth'

const { cluster, id, job } = defineProps<{
  cluster: string
  id: number
  job: SlurmJobDetail
}>()

const gateway = useGatewayAPI()
const runtimeStore = useRuntimeStore()
const authStore = useAuthStore()
const { reportAuthenticationError, reportPermissionError, reportServerError } = useErrorsHandler()

/* Check user is allowed to perform the verb on the job, with either the broad
 * jobs-{verb} action, the jobs-own-{verb} action on its own jobs or the
 * jobs-coord-{verb} action. Coordinated accounts are not known by the frontend, the
 * agent eventually checks the job account is coordinated by the user. */
function allowed(verb: string): boolean {
  if (runtimeStore.hasClusterPermission(cluster, `jobs-${verb}`)) return true
  if (
    runtimeStore.hasClusterPermission(cluster, `jobs-own-${verb}`) &&
    authStore.username !== null &&
    job.user.toLowerCase() === authStore.username.toLowerCase()
  ) {
    return true
  }
  return runtimeStore.hasClusterPermission(cluster, `jobs-coord-${verb}`)
}

interface JobControl {
  operation: JobControlOperation
  label: string
  icon: Component
  title: string
  message: string
  success: string
}

const controls = computed((): JobControl[] => {
  const result: JobControl[] = []
  const states = job.state.current
  const held = isJobHeld(states, job.state.reason)
  if (allowed('hold') && isJobPending(states)) {
    if (held) {
      result.push({
        operation: 'release',
        label: 'Release',
        icon: PlayCircleIcon,
        title: `Release job ${id}`,
        message: `Job ${id} will be released and become eligible for scheduling again.`,
        success: `Job ${id} released`
      })
    } else {
      result.push({
        operation: 'hold',
        label: 'Hold',
        icon: PauseCircleIcon,
        title: `Hold job ${id}`,
        message: `Job ${id} will be held and not scheduled until it is released.`,
        success: `Job ${id} held`
      })
    }
  }
  if (allowed('cancel') && isJobActive(states)) {
    result.push({
      operation: 'cancel',
      label: 'Cancel',
      icon: XCircleIcon,
      title: `Cancel job ${id}`,
      message: `Job ${id} will be cancelled. This action cannot be undone.`,
      success: `Job ${id} cancelled`
    })
  }
  return result
})

/* Control selected by user, waiting for confirmation in dialog. The selected control
 * is kept when the dialog is closed, so that its content does not change during the
 * leaving transition. */
const selected = ref<JobControl | null>(null)
const dialogOpen = ref(false)
const busy = ref(false)

function select(control: JobControl) {
  selected.value = control
  dialogOpen.value = true
}

async function confirm() {
  if (!selected.value) return
  const control = selected.value
  busy.value = true
  try {
    if (control.operation === 'cancel') {
      await gateway.job_cancel(cluster, id)
    } else if (control.operation === 'hold') {
      await gateway.job_hold(cluster, id)
    } else {
      await gateway.job_release(cluster, id)
    }
    runtimeStore.reportInfo(control.success)
  } catch (error) {
    if (error instanceof AuthenticationError) {
      reportAuthenticationError(error)
    } else if (error instanceof PermissionError) {
      reportPermissionError(error)
    } else if (error instanceof APIServerError) {
      runtimeStore.reportError(error.message)
    } else if (!(error instanceof CanceledRequestError) && error instanceof Error) {
      reportServerError(error)
    }
  } finally {
    busy.value = false
    dialogOpen.value = false
  }
}
</script>

<template>
  <div v-if="controls.length" class="flex gap-2">
    <!-- Buttons styled like Terminated jobs button in jobs page, with red
         background for cancel. -->
    <button
      v-for="control in controls"
      :key="control.operation"
      type="button"
      :id="`job-${control.operation}-button`"
      :class="[
        control.operation === 'cancel'
          ? 'bg-red-600 font-semibold text-white ring-red-600 hover:bg-red-500 dark:bg-red-700 dark:ring-red-700 dark:hover:bg-red-600'
          : 'bg-white font-medium text-gray-700 ring-gray-300 hover:bg-gray-50 dark:bg-gray-800 dark:text-gray-300 dark:ring-gray-600 dark:hover:bg-gray-700',
        'inline-flex items-center gap-x-1.5 rounded-md px-3 py-2 text-sm ring-1'
      ]"
      @click="select(control)"
    >
      <component :is="control.icon" class="-ml-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
      {{ control.label }}
    </button>
    <ConfirmDialog
      :show="dialogOpen"
      :title="selected?.title ?? ''"
      :confirm-label="selected ? `${selected.label} job` : ''"
      :busy="busy"
      @confirm="confirm"
      @close="dialogOpen = false"
    >
      <p>{{ selected?.message }}</p>
    </ConfirmDialog>
  </div>
</template>
