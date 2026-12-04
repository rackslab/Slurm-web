import { describe, expect, test } from 'vitest'
import { qosLimitHelp } from '@/composables/gateway/slurm/qos'

describe('qosLimitHelp', () => {
  test('set number limit', () => {
    expect(qosLimitHelp('GrpJobs', 'study', { infinite: false, number: 60, set: true })).toEqual({
      title: 'Maximum number of running jobs',
      message:
        'Slurm does not execute simultaneously more than 60 jobs associated with this QOS study.'
    })
  })
  test('unset limit', () => {
    expect(
      qosLimitHelp('MaxJobsPerUser', 'normal', { infinite: true, number: 0, set: false }).message
    ).toBe('Slurm does not enforce this limit with QOS normal.')
  })
  test('TRES limit', () => {
    const help = qosLimitHelp('GrpTRES', 'study', [{ count: 50, id: 4, name: '', type: 'node' }])
    expect(help.title).toBe('Maximum quantity of resources allocated to jobs')
    expect(help.message).toContain('50 nodes')
    expect(qosLimitHelp('GrpTRES', 'study', []).message).toBe(
      'Slurm does not enforce this limit with QOS study.'
    )
  })
  test('time limit', () => {
    expect(
      qosLimitHelp('MaxWall', 'study', { infinite: false, number: 480, set: true }).title
    ).toBe('Maximum jobs time limit')
  })
  test('unknown limit', () => {
    expect(qosLimitHelp('Unknown', 'study', []).title).toBe('Undefined')
  })
})
