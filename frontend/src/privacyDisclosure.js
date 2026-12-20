export const PRIVACY_NOTICE_KEY = 'scam-shield-privacy-notice-v1'

export const PRIVACY_NOTICE = {
  en: {
    title: 'Privacy notice',
    processing:
      'With Groq configured, submitted message text (including phone numbers) may be sent to Groq for analysis. Telugu explanations may be sent to Gemini, Groq, Google Translate, or MyMemory for translation. When enabled, up to two phone numbers may be sent to Tavily. Screenshots may be sent to Gemini Vision and, if unavailable, OCR.space when enabled; otherwise OCR runs in your browser. Listen sends the explanation to Google gTTS; browser speech may use your device or browser voice service.',
    reports:
      'Community reports store and display in the shared feed a redacted excerpt from the first 200 input characters (recognized URLs, email addresses, and digit runs are removed), plus the verdict, category, and timestamp. The original message is not stored, and raw message text is not written to Scam Shield server logs.',
    acknowledge: 'Continue',
  },
  te: {
    title: 'గోప్యతా సమాచారం',
    processing:
      'Groq అమర్చినప్పుడు, తనిఖీ చేసే సందేశం (దానిలోని ఫోన్ నంబర్లతో సహా) విశ్లేషణ కోసం Groqకు పంపబడవచ్చు. తెలుగు వివరణలను Gemini, Groq, Google Translate లేదా MyMemory ద్వారా అనువదించవచ్చు. వెబ్ తనిఖీ ప్రారంభిస్తే, గరిష్ఠంగా రెండు ఫోన్ నంబర్లు Tavilyకు పంపబడవచ్చు. స్క్రీన్‌షాట్‌లు Gemini Visionకు, అది అందుబాటులో లేకపోతే OCR.space ప్రారంభించి ఉన్నప్పుడు అక్కడికి పంపబడవచ్చు; లేకపోతే OCR మీ బ్రౌజర్‌లోనే జరుగుతుంది. Listen నొక్కితే వివరణ Google gTTSకు పంపబడుతుంది; బ్రౌజర్ వాయిస్ మీ పరికరం లేదా బ్రౌజర్ వాయిస్ సేవను ఉపయోగించవచ్చు.',
    reports:
      'కమ్యూనిటీ ఫీడ్‌లో మొదటి 200 ఇన్‌పుట్ అక్షరాల నుండి తీసుకున్న భాగం (గుర్తించిన URLలు, ఈమెయిల్ చిరునామాలు, అంకెల వరుసలు తొలగించినది), verdict, category, timestamp నిల్వ చేసి చూపిస్తారు. అసలు సందేశం నిల్వ చేయబడదు; ముడి సందేశ పాఠ్యం Scam Shield సర్వర్ లాగ్‌లలో నమోదు చేయబడదు.',
    acknowledge: 'కొనసాగించండి',
  },
}

export function hasAcknowledgedPrivacyNotice(storage) {
  return storage.getItem(PRIVACY_NOTICE_KEY) === 'accepted'
}

export function acknowledgePrivacyNotice(storage) {
  storage.setItem(PRIVACY_NOTICE_KEY, 'accepted')
}
