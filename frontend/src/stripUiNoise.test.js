import { describe, expect, test } from 'vitest'
import { stripUiNoise } from './stripUiNoise.js'

describe('stripUiNoise', () => {
  test('preserves deadlines and ordinary message words', () => {
    const message = 'Pay today before 9:30 PM. The message was read and the sender is online.'

    expect(stripUiNoise(message)).toBe(message)
  })

  test('removes only whole lines that look like app chrome', () => {
    const message = [
      'Today',
      '9:30 PM',
      'Delivered',
      'Your electricity bill is due today before 9:30 PM.',
    ].join('\n')

    expect(stripUiNoise(message)).toBe('Your electricity bill is due today before 9:30 PM.')
  })
})
