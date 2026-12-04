import { describe, expect, test, beforeEach, afterEach, vi } from 'vitest'

import { useGatewayAPI, requestClusterAPI } from '@/composables/GatewayAPI'

// Stub REST API for infrastructureImagePng tests; we only care about parsing.
const mockRestAPI = {
  post: vi.fn(),
  postRaw: vi.fn(),
  get: vi.fn()
}

vi.mock('@/composables/RESTAPI', () => ({
  useRESTAPI: () => mockRestAPI
}))

// Provide minimal runtime configuration for GatewayAPI initialization.
vi.mock('@/plugins/runtimeConfiguration', () => ({
  useRuntimeConfiguration: () => ({
    api_server: 'http://localhost',
    authentication: true,
    racksdb_rows_labels: true,
    racksdb_racks_labels: true,
    version: 'test'
  })
}))

describe('infrastructureImagePng', () => {
  const originalResponse = globalThis.Response
  const coordinates = { node1: [0, 0, 10, 10] }
  const imageBytes = new Uint8Array([0x89, 0x50, 0x4e, 0x47])

  beforeEach(() => {
    // The response body is not used by our fake Response, but keep a realistic
    // shape so GatewayAPI continues to call Response.formData().
    mockRestAPI.postRaw.mockResolvedValue({
      headers: { 'content-type': 'multipart/form-data; boundary=mock' },
      data: new Uint8Array([0x00])
    })

    // Build a minimal FormData-like object with the parts GatewayAPI expects.
    // This avoids undici multipart parsing in tests while still exercising
    // the extraction and JSON parsing logic.
    const image = new Blob([imageBytes], { type: 'image/png' })
    const coordinatesFile = new Blob([JSON.stringify(coordinates)], {
      type: 'application/json'
    })
    const formData = {
      get: (key: string) => {
        if (key === 'image') return image
        if (key === 'coordinates') return coordinatesFile
        return null
      }
    }

    // Fake Response.formData() to return our synthetic parts.
    globalThis.Response = class {
      constructor() {}
      async formData() {
        return formData
      }
    } as typeof Response
  })

  afterEach(() => {
    globalThis.Response = originalResponse
    vi.clearAllMocks()
  })

  test('parses image and coordinates from multipart response', async () => {
    const gateway = useGatewayAPI()
    const [image, parsedCoordinates] = await gateway.infrastructureImagePng(
      'cluster',
      'infra',
      100,
      100
    )

    expect(image).toBeInstanceOf(Blob)
    expect((image as Blob).type).toBe('image/png')
    expect(parsedCoordinates).toStrictEqual(coordinates)
  })
})

describe('infrastructureGlb', () => {
  afterEach(() => {
    vi.clearAllMocks()
  })

  test('requests glb drawing of infrastructure', async () => {
    const glb = new Uint8Array([0x67, 0x6c, 0x54, 0x46]).buffer
    mockRestAPI.postRaw.mockResolvedValue({ headers: {}, data: glb })
    const gateway = useGatewayAPI()
    const result = await gateway.infrastructureGlb('cluster', 'infra')
    expect(result).toBe(glb)
    expect(mockRestAPI.postRaw).toHaveBeenCalledWith(
      '/agents/cluster/racksdb/draw/infrastructure/infra.glb',
      { infrastructure: { ghost_unselected: true }, colors: { racks: [{}] } },
      true,
      'arraybuffer'
    )
  })
})

describe('job control', () => {
  afterEach(() => {
    vi.clearAllMocks()
  })

  test.each(['cancel', 'hold', 'release'] as const)('requests job %s', async (operation) => {
    const response = { job_id: 1234, operation: operation }
    mockRestAPI.post.mockResolvedValue(response)
    const gateway = useGatewayAPI()
    const result = await gateway[`job_${operation}`]('cluster', 1234)
    expect(result).toStrictEqual(response)
    expect(mockRestAPI.post).toHaveBeenCalledWith(`/agents/cluster/job/1234/${operation}`, {})
  })
})

describe('requestClusterAPI', () => {
  afterEach(() => {
    vi.clearAllMocks()
  })

  test('requests cluster API without parameter', async () => {
    mockRestAPI.get.mockResolvedValue([])
    await requestClusterAPI(useGatewayAPI(), 'nodes', 'foo')
    expect(mockRestAPI.get).toHaveBeenCalledWith('/agents/foo/nodes')
  })

  test('requests cluster API with string parameter', async () => {
    mockRestAPI.get.mockResolvedValue({})
    await requestClusterAPI(useGatewayAPI(), 'node', 'foo', 'cn1')
    expect(mockRestAPI.get).toHaveBeenCalledWith('/agents/foo/node/cn1')
  })

  test('requests cluster API with number parameter', async () => {
    mockRestAPI.get.mockResolvedValue({})
    await requestClusterAPI(useGatewayAPI(), 'job', 'foo', 42)
    expect(mockRestAPI.get).toHaveBeenCalledWith('/agents/foo/job/42')
  })

  test('requests cluster API with query parameter', async () => {
    mockRestAPI.get.mockResolvedValue({})
    await requestClusterAPI(useGatewayAPI(), 'job_metrics', 'foo', { job: 42, run: 1 })
    expect(mockRestAPI.get).toHaveBeenCalledWith('/agents/foo/job/42/metrics?run=1')
  })

  test('requests job metrics summary cluster API with query parameter', async () => {
    mockRestAPI.get.mockResolvedValue({})
    await requestClusterAPI(useGatewayAPI(), 'job_metrics_summary', 'foo', { job: 42, run: 2 })
    expect(mockRestAPI.get).toHaveBeenCalledWith('/agents/foo/job/42/metrics/summary?run=2')
  })

  test('returns result of cluster API', async () => {
    mockRestAPI.get.mockResolvedValue([{ name: 'cn1' }])
    expect(await requestClusterAPI(useGatewayAPI(), 'nodes', 'foo')).toStrictEqual([
      { name: 'cn1' }
    ])
  })
})

describe('job_metrics', () => {
  afterEach(() => {
    vi.clearAllMocks()
  })

  test('requests job metrics without options', async () => {
    mockRestAPI.get.mockResolvedValue({})
    await useGatewayAPI().job_metrics('foo', { job: 42 })
    expect(mockRestAPI.get).toHaveBeenCalledWith('/agents/foo/job/42/metrics')
  })

  test('requests job metrics of run', async () => {
    mockRestAPI.get.mockResolvedValue({})
    await useGatewayAPI().job_metrics('foo', { job: 42, run: 1 })
    expect(mockRestAPI.get).toHaveBeenCalledWith('/agents/foo/job/42/metrics?run=1')
  })

  test('requests job metrics with detail and time range', async () => {
    mockRestAPI.get.mockResolvedValue({})
    await useGatewayAPI().job_metrics('foo', {
      job: 42,
      run: 1,
      detail: true,
      start: 1000,
      end: 2000
    })
    expect(mockRestAPI.get).toHaveBeenCalledWith(
      '/agents/foo/job/42/metrics?run=1&detail=true&start=1000&end=2000'
    )
  })

  test('omits detail when false', async () => {
    mockRestAPI.get.mockResolvedValue({})
    await useGatewayAPI().job_metrics('foo', { job: 42, detail: false, end: 2000 })
    expect(mockRestAPI.get).toHaveBeenCalledWith('/agents/foo/job/42/metrics?end=2000')
  })
})

describe('job_metrics_summary', () => {
  afterEach(() => {
    vi.clearAllMocks()
  })

  test('requests job metrics summary of latest run', async () => {
    mockRestAPI.get.mockResolvedValue({ cpu: 12.5 })
    expect(await useGatewayAPI().job_metrics_summary('foo', { job: 42 })).toStrictEqual({
      cpu: 12.5
    })
    expect(mockRestAPI.get).toHaveBeenCalledWith('/agents/foo/job/42/metrics/summary')
  })

  test('requests job metrics summary of run', async () => {
    mockRestAPI.get.mockResolvedValue({})
    await useGatewayAPI().job_metrics_summary('foo', { job: 42, run: 1 })
    expect(mockRestAPI.get).toHaveBeenCalledWith('/agents/foo/job/42/metrics/summary?run=1')
  })
})
