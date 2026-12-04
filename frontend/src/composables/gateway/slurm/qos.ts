/*
 * Copyright (c) 2026 Rackslab
 *
 * This file is part of Slurm-web.
 *
 * SPDX-License-Identifier: MIT
 */

import { renderSlurmOptionalNumber } from '@/composables/gateway/slurm/numbers'
import { renderSlurmTRESHuman } from '@/composables/gateway/slurm/tres'
import { renderSlurmDurationMinutes } from '@/composables/gateway/slurm/time'
import type { SlurmOptionalNumber, SlurmTRES } from '@/composables/gateway/slurm/types'

export function renderQosLabel(list?: string[]): string {
  if (!list || list.length === 0) {
    return '∅'
  }
  return list.join(', ')
}

export function renderQosFlag(flag: string): string {
  switch (flag) {
    case 'OVERRIDE_PARTITION_QOS':
      return 'OverPartQos'
    default:
      return flag
  }
}

/* Title and explanation message of a QOS limit, given by its Slurm name. */
export function qosLimitHelp(
  id: string,
  qos: string,
  value: SlurmOptionalNumber | SlurmTRES[]
): { title: string; message: string } {
  const limit = { id: id, qos: qos, value: value }

  function isSlurmTRES(value: unknown): value is SlurmTRES[] {
    return Array.isArray(value)
  }

  function ifValueDefined(message: string): string {
    if (isSlurmTRES(limit.value)) {
      return limit.value.length
        ? message
        : `Slurm does not enforce this limit with QOS ${limit.qos}.`
    } else {
      return limit.value.set ? message : `Slurm does not enforce this limit with QOS ${limit.qos}.`
    }
  }

  function renderValue(): string {
    if (isSlurmTRES(limit.value)) {
      return renderSlurmTRESHuman(limit.value)
    } else {
      return renderSlurmOptionalNumber(limit.value)
    }
  }

  switch (limit.id) {
    case 'GrpJobs':
      return {
        title: 'Maximum number of running jobs',
        message: ifValueDefined(
          `Slurm does not execute simultaneously more than ${renderValue()} jobs associated with this QOS ${
            limit.qos
          }.`
        )
      }
    case 'MaxSubmitJobsPerUser':
      return {
        title: 'Maximum number of jobs submitted per user',
        message: ifValueDefined(
          `Slurm does not accept a single user to submit more than ${renderValue()} jobs associated with this QOS ${
            limit.qos
          } in cluster queue.`
        )
      }
    case 'MaxSubmitJobsPerAccount':
      return {
        title: 'Maximum number of jobs submitted per account',
        message: ifValueDefined(
          `Slurm does not accept submission of more than ${renderValue()} jobs associated with this QOS ${
            limit.qos
          } per account in cluster queue.`
        )
      }
    case 'MaxJobsPerUser':
      return {
        title: 'Maximum number of running jobs per user',
        message: ifValueDefined(
          `Slurm does not execute simultaneously more than ${renderValue()} jobs associated with this QOS ${
            limit.qos
          } per single user.`
        )
      }
    case 'MaxJobsPerAccount':
      return {
        title: 'Maximum number of running jobs per account',
        message: ifValueDefined(
          `Slurm does not execute simultaneously more than ${renderValue()} jobs associated with this QOS ${
            limit.qos
          } per account.`
        )
      }
    case 'GrpTRES':
      return {
        title: 'Maximum quantity of resources allocated to jobs',
        message: ifValueDefined(
          `Slurm does not allocate simultaneously more than ${renderValue()} to jobs associated with this QOS ${
            limit.qos
          }.`
        )
      }
    case 'MaxTRESPerUser':
      return {
        title: 'Maximum quantity of resources allocated to jobs per user',
        message: ifValueDefined(
          `Slurm does not allocate simultaneously more than ${renderValue()} to jobs associated with this QOS ${
            limit.qos
          } per single user.`
        )
      }
    case 'MaxTRESPerAccount':
      return {
        title: 'Maximum quantity of resources allocated to jobs per account',
        message: ifValueDefined(
          `Slurm does not allocate simultaneously more than ${renderValue()} to jobs associated with this QOS ${
            limit.qos
          } per account.`
        )
      }
    case 'MaxTRESPerJob':
      return {
        title: 'Maximum quantity of resources allocated per job',
        message: ifValueDefined(
          `Slurm does not allocate more than ${renderValue()} per job associated with this QOS ${
            limit.qos
          }.`
        )
      }
    case 'MaxTRESPerNode':
      return {
        title: 'Maximum quantity of resources allocated per node',
        message: ifValueDefined(
          `Slurm does not allocate more than ${renderValue()} per node to jobs associated with this QOS ${
            limit.qos
          }.`
        )
      }
    case 'MaxWall':
      return {
        title: 'Maximum jobs time limit',
        message: ifValueDefined(
          `Slurm does not allow jobs requiring more than ${
            isSlurmTRES(limit.value) ? 'N/A' : renderSlurmDurationMinutes(limit.value)
          } with this QOS ${limit.qos}.`
        )
      }
    default:
      return {
        title: 'Undefined',
        message: 'Undefined message'
      }
  }
}
