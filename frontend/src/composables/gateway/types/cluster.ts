/*
 * Copyright (c) 2026 Rackslab
 *
 * This file is part of Slurm-web.
 *
 * SPDX-License-Identifier: MIT
 */

export interface ClusterSlurmdbdLimits {
  jobs_max_hours: number
}

interface ClusterPermissions {
  roles: string[]
  actions: string[]
}

export interface ClusterVersions {
  slurm: string
  api: string
}

export interface ClusterStats {
  resources: {
    nodes: number
    cores: number
    memory: number
    gpus: number
  }
  jobs: {
    running: number
    total: number
  }
}

/* Availability of metrics on the cluster: metrics built into Slurm-web (eg.
 * history of resources and jobs states, cache statistics) and metrics of
 * resources usage by individual jobs. */
export interface ClusterMetrics {
  builtin: boolean
  jobs: boolean
}

export interface ClusterDescription {
  name: string
  racksdb: boolean
  infrastructure: string
  metrics: ClusterMetrics
  cache: boolean
  slurmdbd: ClusterSlurmdbdLimits
  permissions: ClusterPermissions
  versions?: ClusterVersions
  stats?: ClusterStats
  error?: boolean
}

export interface ClusterPingResponse {
  versions: ClusterVersions
}
