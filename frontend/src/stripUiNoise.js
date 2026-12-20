const UI_NOISE_LINE_PATTERNS = [
  /^you reported this sender as fraud\.?$/i,
  /^this message is 100% secure\.?\s*truecaller never uses this information\.?$/i,
  /^everything is processed and stored on your phone\.?$/i,
  /^this contact is blocked\.?\s*unblock to communicate with them again\.?$/i,
  /^unblock$/i,
  /^messages and calls are end-to-end encrypted\.?$/i,
  /^tap to (learn more|call|video call)\.?$/i,
  /^(delivered|read|online|typing(?:\.{3}|…)?)[.!]?$/i,
  /^last seen .+$/i,
  /^(today|yesterday)$/i,
  /^sms\s*[•·]\s*\d{1,2}:\d{2}\s*(am|pm)?$/i,
  /^\d{1,2}:\d{2}\s*(am|pm)?$/i,
  /^(volte|lte|4g|5g|wifi)$/i,
  /^transaction$/i,
]

export function stripUiNoise(text) {
  return text
    .split(/\r?\n/)
    .filter((line) => {
      const trimmed = line.trim()
      return (
        trimmed &&
        !UI_NOISE_LINE_PATTERNS.some((pattern) => pattern.test(trimmed))
      )
    })
    .map((line) => line.trim())
    .join('\n')
    .trim()
}
