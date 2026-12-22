import { afterEach, describe, expect, test, vi } from 'vitest'
import { createWorkerCache, fetchWithTimeout } from './imagePerformance.js'

describe('fetchWithTimeout', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  test('aborts a stalled image request at the timeout', async () => {
    vi.useFakeTimers()
    const fetchImpl = vi.fn(
      (_url, { signal }) =>
        new Promise((_resolve, reject) => {
          signal.addEventListener(
            'abort',
            () => {
              const error = new Error('request aborted')
              error.name = 'AbortError'
              reject(error)
            },
            { once: true }
          )
        })
    )

    const request = fetchWithTimeout('/api/image', {}, 100, fetchImpl)
    const rejection = expect(request).rejects.toMatchObject({ name: 'AbortError' })
    await vi.advanceTimersByTimeAsync(100)

    await rejection
    expect(fetchImpl.mock.calls[0][1].signal.aborted).toBe(true)
  })

  test('clears the timeout after a successful response', async () => {
    vi.useFakeTimers()
    const fetchImpl = vi.fn(async () => ({ ok: true }))

    await expect(
      fetchWithTimeout('/api/image', {}, 100, fetchImpl)
    ).resolves.toEqual({ ok: true })

    await vi.advanceTimersByTimeAsync(100)
    expect(fetchImpl.mock.calls[0][1].signal.aborted).toBe(false)
  })
})

describe('createWorkerCache', () => {
  test('reuses one worker promise for repeated screenshot fallbacks', async () => {
    const worker = { recognize: vi.fn() }
    const createWorker = vi.fn(async () => worker)
    const cache = createWorkerCache(createWorker)

    await expect(cache.get()).resolves.toBe(worker)
    await expect(cache.get()).resolves.toBe(worker)

    expect(createWorker).toHaveBeenCalledTimes(1)
  })

  test('allows a retry if worker creation fails', async () => {
    const worker = { recognize: vi.fn() }
    const createWorker = vi
      .fn()
      .mockRejectedValueOnce(new Error('initialization failed'))
      .mockResolvedValueOnce(worker)
    const cache = createWorkerCache(createWorker)

    await expect(cache.get()).rejects.toThrow('initialization failed')
    await expect(cache.get()).resolves.toBe(worker)
    expect(createWorker).toHaveBeenCalledTimes(2)
  })
})
