// Let local OCR take over instead of waiting through a Render cold start.
export const IMAGE_VISION_TIMEOUT_MS = 12_000

export async function fetchWithTimeout(
  url,
  options,
  timeoutMs = IMAGE_VISION_TIMEOUT_MS,
  fetchImpl = fetch
) {
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), timeoutMs)

  try {
    return await fetchImpl(url, {
      ...options,
      signal: controller.signal,
    })
  } finally {
    clearTimeout(timeout)
  }
}

export function createWorkerCache(createWorker) {
  let workerPromise = null

  return {
    get() {
      if (!workerPromise) {
        workerPromise = Promise.resolve()
          .then(createWorker)
          .catch((error) => {
            workerPromise = null
            throw error
          })
      }
      return workerPromise
    },
    clear() {
      workerPromise = null
    },
  }
}
