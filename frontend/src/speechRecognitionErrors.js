export function speechRecognitionErrorMessage(error, messages) {
  switch (error) {
    case 'not-allowed':
    case 'service-not-allowed':
      return messages.micPermissionDenied
    case 'no-speech':
      return messages.micNoSpeech
    case 'network':
      return messages.micNetwork
    case 'audio-capture':
      return messages.micMicrophoneUnavailable
    case 'language-not-supported':
    case 'unsupported':
      return messages.micUnsupported
    default:
      return messages.micError
  }
}
