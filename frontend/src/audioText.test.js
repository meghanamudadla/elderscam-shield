import { describe, expect, test } from 'vitest'
import { buildSpokenExplanation, splitSpeechText } from './audioText.js'

describe('buildSpokenExplanation', () => {
  test('speaks the verdict and top two advice items before other details', () => {
    const result = {
      verdict: 'scam',
      reasoning: 'It asks for a one-time password.',
      red_flags: ['It creates urgency.'],
      advice: ['Stop and do not reply.', 'Call your bank using its official number.', 'Save the message.'],
    }

    expect(
      buildSpokenExplanation(result, {
        scam: 'SCAM',
        suspicious: 'SUSPICIOUS',
        safe: 'SAFE',
      })
    ).toBe(
      'SCAM. Stop and do not reply. Call your bank using its official number. It asks for a one-time password. It creates urgency. Save the message.'
    )
  })
})

describe('splitSpeechText', () => {
  test('splits long text without dropping or reordering content', () => {
    const text = 'Stop and check today. '.repeat(80).trim()
    const chunks = splitSpeechText(text, 64)

    expect(chunks.length).toBeGreaterThan(1)
    expect(chunks.every((chunk) => chunk.length <= 64)).toBe(true)
    expect(chunks.join('')).toBe(text)
  })

  test('splits unusually long words without losing characters', () => {
    const text = `${'x'.repeat(90)} next`
    const chunks = splitSpeechText(text, 20)

    expect(chunks.every((chunk) => chunk.length <= 20)).toBe(true)
    expect(chunks.join('')).toBe(text)
  })
})
