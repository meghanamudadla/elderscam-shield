function joinSpeechParts(parts) {
  return parts
    .map((part) => part?.trim())
    .filter(Boolean)
    .reduce((text, part) => {
      if (!text) return part
      return `${text}${/[.!?…]$/.test(text) ? ' ' : '. '}${part}`
    }, '')
}

export function buildSpokenExplanation(result, verdictLabels) {
  if (!result) return ''

  const advice = result.advice || []
  return joinSpeechParts([
    verdictLabels[result.verdict],
    ...advice.slice(0, 2),
    result.reasoning,
    ...(result.red_flags || []),
    ...advice.slice(2),
  ])
}

export function splitSpeechText(text, maxLength = 500) {
  if (!text) return []
  if (!Number.isInteger(maxLength) || maxLength < 1) {
    throw new RangeError('maxLength must be a positive integer')
  }

  const chunks = []
  let start = 0
  while (start < text.length) {
    let end = Math.min(start + maxLength, text.length)
    if (end < text.length) {
      const lastSpace = text.lastIndexOf(' ', end - 1)
      if (lastSpace >= start) end = lastSpace + 1
    }
    chunks.push(text.slice(start, end))
    start = end
  }
  return chunks
}
