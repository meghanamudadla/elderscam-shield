import { describe, expect, test } from 'vitest'
import { COLORS } from './tokens.js'

function parseColor(color, background = [255, 255, 255]) {
  if (color.startsWith('rgba(')) {
    const [, red, green, blue, alpha] = color.match(
      /rgba\((\d+),\s*(\d+),\s*(\d+),\s*([\d.]+)\)/
    )
    return [red, green, blue].map((channel, index) =>
      Math.round(Number(channel) * Number(alpha) + background[index] * (1 - Number(alpha)))
    )
  }
  const hex = color.slice(1)
  return [0, 2, 4].map((offset) => Number.parseInt(hex.slice(offset, offset + 2), 16))
}

function luminance(color) {
  const [red, green, blue] = color.map((channel) => {
    const normalized = channel / 255
    return normalized <= 0.04045
      ? normalized / 12.92
      : ((normalized + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue
}

function contrastRatio(foreground, background) {
  const foregroundLuminance = luminance(parseColor(foreground, parseColor(background)))
  const backgroundLuminance = luminance(parseColor(background))
  const [lighter, darker] = [foregroundLuminance, backgroundLuminance].sort((a, b) => b - a)
  return (lighter + 0.05) / (darker + 0.05)
}

describe('accessible text contrast', () => {
  test.each([
    ['primary text on the page', COLORS.text, COLORS.bg],
    ['primary text on the panel', COLORS.text, COLORS.bgPanel],
    ['primary text on the raised surface', COLORS.text, COLORS.bgPanelRaised],
    ['muted text on the page', COLORS.textMuted, COLORS.bg],
    ['muted text on the panel', COLORS.textMuted, COLORS.bgPanel],
    ['muted text on the raised surface', COLORS.textMuted, COLORS.bgPanelRaised],
    ['red verdict text', COLORS.danger, COLORS.bgPanel],
    ['red verdict text on its tinted badge', COLORS.danger, COLORS.dangerSoft],
    ['amber verdict text', COLORS.caution, COLORS.bgPanel],
    ['amber verdict text on its tinted badge', COLORS.caution, COLORS.cautionSoft],
    ['green verdict text', COLORS.safe, COLORS.bgPanel],
    ['green verdict text on its tinted badge', COLORS.safe, COLORS.safeSoft],
    ['amber helper text', COLORS.lanternDark, COLORS.bgPanel],
    ['white text on the red button', '#ffffff', COLORS.danger],
    ['white text on the amber button', '#ffffff', COLORS.caution],
    ['white text on the green button', '#ffffff', COLORS.safe],
    ['white text on an active amber button', '#ffffff', COLORS.lanternDark],
    ['primary button text', COLORS.text, COLORS.lantern],
    ['primary button text on hover', COLORS.text, '#e8ab4f'],
    ['focus outline on the page', COLORS.lanternDark, COLORS.bg],
  ])('%s meets WCAG AA for normal text', (_name, foreground, background) => {
    expect(contrastRatio(foreground, background)).toBeGreaterThanOrEqual(4.5)
  })
})
