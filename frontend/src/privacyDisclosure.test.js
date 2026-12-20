import { describe, expect, test } from 'vitest'
import {
  acknowledgePrivacyNotice,
  hasAcknowledgedPrivacyNotice,
  PRIVACY_NOTICE,
} from './privacyDisclosure.js'

function createStorage() {
  const values = new Map()
  return {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
  }
}

describe('first-run privacy notice', () => {
  test('shows the notice until the user acknowledges it', () => {
    const storage = createStorage()

    expect(hasAcknowledgedPrivacyNotice(storage)).toBe(false)
    acknowledgePrivacyNotice(storage)
    expect(hasAcknowledgedPrivacyNotice(storage)).toBe(true)
  })

  test('discloses third-party processing and report storage in both languages', () => {
    for (const language of ['en', 'te']) {
      expect(PRIVACY_NOTICE[language].processing).toBeTruthy()
      expect(PRIVACY_NOTICE[language].reports).toBeTruthy()
      expect(PRIVACY_NOTICE[language].acknowledge).toBeTruthy()
    }

    for (const service of [
      'Groq',
      'Gemini',
      'Google Translate',
      'MyMemory',
      'Tavily',
      'Gemini Vision',
      'OCR.space',
      'gTTS',
    ]) {
      expect(PRIVACY_NOTICE.en.processing).toContain(service)
      expect(PRIVACY_NOTICE.te.processing).toContain(service)
    }
    expect(PRIVACY_NOTICE.en.reports).toContain('redacted')
    expect(PRIVACY_NOTICE.en.reports).toContain('shared feed')
    expect(PRIVACY_NOTICE.en.reports).toContain('timestamp')
    expect(PRIVACY_NOTICE.en.reports).toContain('server logs')
    expect(PRIVACY_NOTICE.te.reports).toContain('timestamp')
    expect(PRIVACY_NOTICE.te.reports).toContain('అసలు సందేశం')
  })
})
