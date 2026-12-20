import { describe, expect, test } from 'vitest'
import { speechRecognitionErrorMessage } from './speechRecognitionErrors.js'

const messages = {
  micPermissionDenied: 'permission',
  micNoSpeech: 'no speech',
  micNetwork: 'network',
  micMicrophoneUnavailable: 'microphone unavailable',
  micUnsupported: 'unsupported',
  micError: 'error',
}

describe('speechRecognitionErrorMessage', () => {
  test.each([
    ['not-allowed', 'permission'],
    ['service-not-allowed', 'permission'],
    ['no-speech', 'no speech'],
    ['network', 'network'],
    ['audio-capture', 'microphone unavailable'],
    ['language-not-supported', 'unsupported'],
    ['unexpected-error', 'error'],
  ])('maps %s accurately', (error, expected) => {
    expect(speechRecognitionErrorMessage(error, messages)).toBe(expected)
  })
})
