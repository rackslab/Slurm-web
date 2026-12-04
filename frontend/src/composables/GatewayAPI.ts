/*
 * Copyright (c) 2023-2024 Rackslab
 *
 * This file is part of Slurm-web.
 *
 * SPDX-License-Identifier: MIT
 */

import { useRESTAPI } from '@/composables/RESTAPI'
import type { AxiosResponse } from 'axios'
import { useRuntimeConfiguration } from '@/plugins/runtimeConfiguration'
import { AuthenticationError, APIServerError } from '@/composables/HTTPErrors'
import type {
  AccountDescription,
  GatewayAnonymousLoginResponse,
  GatewayLoginResponse,
  LoginIdents,
  UserDescription
} from '@/composables/gateway/types/auth'
import type { CacheStatistics } from '@/composables/gateway/types/cache'
import type {
  ClusterDescription,
  ClusterPingResponse,
  ClusterStats
} from '@/composables/gateway/types/cluster'
import type {
  JobMetrics,
  JobMetricsDetail,
  JobMetricsQuery,
  JobMetricsSummary,
  JobMetricsSummaryQuery,
  MetricCacheResult,
  MetricJobState,
  MetricResourceState,
  MetricValue
} from '@/composables/gateway/types/metrics'
import type {
  RacksDBAPIImage,
  RacksDBInfrastructureCoordinates
} from '@/composables/gateway/types/racksdb'
import type {
  SlurmAcctJob,
  SlurmAssociation,
  SlurmJob,
  SlurmJobDetail,
  SlurmNode,
  SlurmNodeDetail,
  SlurmPartition,
  SlurmQos,
  SlurmReservation,
  SlurmDiagStatistics
} from '@/composables/gateway/slurm/types'

export type JobControlOperation = 'cancel' | 'hold' | 'release'

export interface JobControlResult {
  job_id: number
  operation: JobControlOperation
}

export const GatewayGenericAPIKeys = ['clusters', 'users', 'message_login'] as const
export type GatewayGenericAPIKey = (typeof GatewayGenericAPIKeys)[number]

/* Cluster API requests which can be sent by data pollers and getters, with the
 * cluster name as first argument and an optional additional parameter. */
export const GatewayClusterAPIKeys = [
  'stats',
  'jobs',
  'jobsPast',
  'job',
  'job_metrics',
  'job_metrics_summary',
  'nodes',
  'node',
  'partitions',
  'qos',
  'reservations',
  'accounts',
  'associations',
  'diag',
  'cache_stats',
  'metrics_nodes',
  'metrics_cores',
  'metrics_gpus',
  'metrics_jobs',
  'metrics_cache'
] as const
export type GatewayAnyClusterApiKey = (typeof GatewayClusterAPIKeys)[number]

export function isValidGatewayGenericAPIKey(key: string): key is GatewayGenericAPIKey {
  return typeof key === 'string' && GatewayGenericAPIKeys.includes(key as GatewayGenericAPIKey)
}

export function useGatewayAPI() {
  const restAPI = useRESTAPI()
  const runtimeConfiguration = useRuntimeConfiguration()

  async function login(idents: LoginIdents): Promise<GatewayLoginResponse> {
    try {
      return (await restAPI.post('/login', idents, false)) as GatewayLoginResponse
    } catch (error) {
      if (error instanceof APIServerError && error.status == 401) {
        throw new AuthenticationError(error.message)
      }
      throw error
    }
  }

  async function oidcSession(): Promise<GatewayLoginResponse> {
    try {
      return (await restAPI.get('/oidc/session', false, 'json', true)) as GatewayLoginResponse
    } catch (error) {
      if (error instanceof APIServerError && error.status == 401) {
        throw new AuthenticationError(error.message)
      }
      throw error
    }
  }

  async function anonymousLogin(): Promise<GatewayAnonymousLoginResponse> {
    try {
      return (await restAPI.get('/anonymous', false)) as GatewayAnonymousLoginResponse
    } catch (error) {
      if (error instanceof APIServerError && error.status == 401) {
        throw new AuthenticationError(error.message)
      }
      throw error
    }
  }

  async function message_login(): Promise<string> {
    return await restAPI.get<string>('/messages/login', false)
  }

  async function clusters(): Promise<Array<ClusterDescription>> {
    return await restAPI.get<ClusterDescription[]>(`/clusters`)
  }

  async function users(): Promise<Array<UserDescription>> {
    return await restAPI.get<UserDescription[]>(`/users`)
  }

  async function ping(cluster: string): Promise<ClusterPingResponse> {
    return await restAPI.get<ClusterPingResponse>(`/agents/${cluster}/ping`)
  }

  async function stats(cluster: string): Promise<ClusterStats> {
    return await restAPI.get<ClusterStats>(`/agents/${cluster}/stats`)
  }

  async function jobs(cluster: string, node?: string): Promise<SlurmJob[]> {
    if (node) return await restAPI.get<SlurmJob[]>(`/agents/${cluster}/jobs?node=${node}`)
    return await restAPI.get<SlurmJob[]>(`/agents/${cluster}/jobs`)
  }

  async function jobsPast(cluster: string, hours: number): Promise<SlurmAcctJob[]> {
    return await restAPI.get<SlurmAcctJob[]>(`/agents/${cluster}/jobs/past?hours=${hours}`)
  }

  async function job(cluster: string, jobId: number): Promise<SlurmJobDetail> {
    return await restAPI.get<SlurmJobDetail>(`/agents/${cluster}/job/${jobId}`)
  }

  async function nodes(cluster: string): Promise<SlurmNode[]> {
    return await restAPI.get<SlurmNode[]>(`/agents/${cluster}/nodes`)
  }

  async function node(cluster: string, nodeName: string): Promise<SlurmNodeDetail> {
    return await restAPI.get<SlurmNodeDetail>(`/agents/${cluster}/node/${nodeName}`)
  }

  async function partitions(cluster: string): Promise<SlurmPartition[]> {
    return await restAPI.get<SlurmPartition[]>(`/agents/${cluster}/partitions`)
  }

  async function qos(cluster: string): Promise<SlurmQos[]> {
    return await restAPI.get<SlurmQos[]>(`/agents/${cluster}/qos`)
  }

  async function reservations(cluster: string): Promise<SlurmReservation[]> {
    return await restAPI.get<SlurmReservation[]>(`/agents/${cluster}/reservations`)
  }

  async function accounts(cluster: string): Promise<Array<AccountDescription>> {
    return await restAPI.get<AccountDescription[]>(`/agents/${cluster}/accounts`)
  }

  async function associations(cluster: string): Promise<Array<SlurmAssociation>> {
    return await restAPI.get<SlurmAssociation[]>(`/agents/${cluster}/associations`)
  }

  async function diag(cluster: string): Promise<SlurmDiagStatistics> {
    return await restAPI.get<SlurmDiagStatistics>(`/agents/${cluster}/diag`)
  }

  async function job_cancel(cluster: string, job: number): Promise<JobControlResult> {
    return await restAPI.post<JobControlResult>(`/agents/${cluster}/job/${job}/cancel`, {})
  }

  async function job_hold(cluster: string, job: number): Promise<JobControlResult> {
    return await restAPI.post<JobControlResult>(`/agents/${cluster}/job/${job}/hold`, {})
  }

  async function job_release(cluster: string, job: number): Promise<JobControlResult> {
    return await restAPI.post<JobControlResult>(`/agents/${cluster}/job/${job}/release`, {})
  }

  /* Return job metrics of a run of requeued job (latest run by default), with optional
   * detail per node or GPU and time range. */
  async function job_metrics(
    cluster: string,
    query: JobMetricsQuery
  ): Promise<JobMetrics | JobMetricsDetail> {
    const parameters = new URLSearchParams()
    if (query.run !== undefined) parameters.set('run', query.run.toString())
    if (query.detail) parameters.set('detail', 'true')
    if (query.start !== undefined) parameters.set('start', query.start.toString())
    if (query.end !== undefined) parameters.set('end', query.end.toString())
    const suffix = parameters.size ? `?${parameters.toString()}` : ''
    return await restAPI.get<JobMetrics | JobMetricsDetail>(
      `/agents/${cluster}/job/${query.job}/metrics${suffix}`
    )
  }

  /* Return summary of resources usage by the job over its lifetime, for a run of
   * requeued job (latest run by default). */
  async function job_metrics_summary(
    cluster: string,
    query: JobMetricsSummaryQuery
  ): Promise<JobMetricsSummary> {
    const suffix = query.run !== undefined ? `?run=${query.run}` : ''
    return await restAPI.get<JobMetricsSummary>(
      `/agents/${cluster}/job/${query.job}/metrics/summary${suffix}`
    )
  }

  async function cache_stats(cluster: string): Promise<CacheStatistics> {
    return await restAPI.get<CacheStatistics>(`/agents/${cluster}/cache/stats`)
  }

  async function cache_reset(cluster: string): Promise<CacheStatistics> {
    return await restAPI.post<CacheStatistics>(`/agents/${cluster}/cache/reset`, {})
  }

  async function metrics_nodes(
    cluster: string,
    last: string
  ): Promise<Record<MetricResourceState, MetricValue[]>> {
    return await restAPI.get<Record<MetricResourceState, MetricValue[]>>(
      `/agents/${cluster}/metrics/nodes?range=${last}`
    )
  }

  async function metrics_cores(
    cluster: string,
    last: string
  ): Promise<Record<MetricResourceState, MetricValue[]>> {
    return await restAPI.get<Record<MetricResourceState, MetricValue[]>>(
      `/agents/${cluster}/metrics/cores?range=${last}`
    )
  }

  async function metrics_gpus(
    cluster: string,
    last: string
  ): Promise<Record<MetricResourceState, MetricValue[]>> {
    return await restAPI.get<Record<MetricResourceState, MetricValue[]>>(
      `/agents/${cluster}/metrics/gpus?range=${last}`
    )
  }

  async function metrics_jobs(
    cluster: string,
    last: string
  ): Promise<Record<MetricJobState, MetricValue[]>> {
    return await restAPI.get<Record<MetricJobState, MetricValue[]>>(
      `/agents/${cluster}/metrics/jobs?range=${last}`
    )
  }

  async function metrics_cache(
    cluster: string,
    last: string
  ): Promise<Record<MetricCacheResult, MetricValue[]>> {
    return await restAPI.get<Record<MetricCacheResult, MetricValue[]>>(
      `/agents/${cluster}/metrics/cache?range=${last}`
    )
  }

  /* Return RacksDB racks colors drawing parameters adapted to color scheme. */
  function racksColors(): Record<string, string> {
    if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
      return { frame: '#555555', pane: '#505050' }
    }
    return {}
  }

  async function infrastructureImagePng(
    cluster: string,
    infrastructure: string,
    width: number,
    height: number
  ): Promise<[RacksDBAPIImage, RacksDBInfrastructureCoordinates]> {
    const rack_colors = racksColors()
    const response = await restAPI.postRaw<AxiosResponse>(
      `/agents/${cluster}/racksdb/draw/infrastructure/${infrastructure}.png?coordinates`,
      {
        general: { pixel_perfect: true },
        dimensions: { width: width, height: height },
        infrastructure: { equipment_labels: false, ghost_unselected: true },
        row: { labels: runtimeConfiguration.racksdb_rows_labels },
        rack: { labels: runtimeConfiguration.racksdb_racks_labels },
        colors: { racks: [rack_colors] }
      },
      true,
      'arraybuffer'
    )
    const multipart = await new Response(response.data, {
      headers: response.headers as HeadersInit
    }).formData()
    const image = multipart.get('image') as File
    const coordinates = JSON.parse(await (multipart.get('coordinates') as File)?.text())
    return [
      new Blob([image], { type: image.type }) as RacksDBAPIImage,
      coordinates as RacksDBInfrastructureCoordinates
    ]
  }

  /* Return 3D representation of the infrastructure in glTF binary format. */
  async function infrastructureGlb(cluster: string, infrastructure: string): Promise<ArrayBuffer> {
    const response = await restAPI.postRaw<AxiosResponse<ArrayBuffer>>(
      `/agents/${cluster}/racksdb/draw/infrastructure/${infrastructure}.glb`,
      {
        infrastructure: { ghost_unselected: true },
        colors: { racks: [racksColors()] }
      },
      true,
      'arraybuffer'
    )
    return response.data
  }

  function abort() {
    console.log('Aborting requests')
    restAPI.abortController()
  }

  return {
    login,
    oidcSession,
    anonymousLogin,
    message_login,
    clusters,
    users,
    ping,
    stats,
    jobs,
    jobsPast,
    job,
    job_cancel,
    job_hold,
    job_release,
    job_metrics,
    job_metrics_summary,
    nodes,
    node,
    partitions,
    qos,
    reservations,
    accounts,
    associations,
    diag,
    cache_stats,
    cache_reset,
    metrics_nodes,
    metrics_cores,
    metrics_gpus,
    metrics_jobs,
    metrics_cache,
    infrastructureImagePng,
    infrastructureGlb,
    abort,
    isValidGatewayGenericAPIKey
  }
}

export type GatewayAPI = ReturnType<typeof useGatewayAPI>

/* Additional parameter of cluster API request, after the cluster name, of the
 * given request or of any cluster API request by default */
export type GatewayClusterAPIParam<K extends GatewayAnyClusterApiKey = GatewayAnyClusterApiKey> =
  Parameters<GatewayAPI[K]>[1]

/* Result of cluster API request */
export type GatewayClusterAPIResult<K extends GatewayAnyClusterApiKey> = Awaited<
  ReturnType<GatewayAPI[K]>
>

/* Send the cluster API request of the given key, with the cluster name and the
 * optional additional parameter of this request. */
export function requestClusterAPI<K extends GatewayAnyClusterApiKey>(
  gateway: GatewayAPI,
  key: K,
  cluster: string,
  param?: GatewayClusterAPIParam<K>
): Promise<GatewayClusterAPIResult<K>> {
  /* TypeScript cannot relate the function to the key in the union of keys, the
   * types of the parameter and result are checked by the signature above. */
  const request = gateway[key] as unknown as (
    cluster: string,
    param?: GatewayClusterAPIParam<K>
  ) => Promise<GatewayClusterAPIResult<K>>
  return request(cluster, param)
}
