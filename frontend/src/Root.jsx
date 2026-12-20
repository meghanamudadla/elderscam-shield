import { useEffect, useState } from 'react'
import App from './App.jsx'
import Gauntlet from './Gauntlet.jsx'
import { COLORS, FONT } from './tokens.js'
import {
  acknowledgePrivacyNotice,
  hasAcknowledgedPrivacyNotice,
  PRIVACY_NOTICE,
} from './privacyDisclosure.js'

const ROOT_COPY = {
  en: { checkTab: 'Check a message', practiceTab: 'Practice', langEn: 'EN', langTe: 'తె' },
  te: { checkTab: 'సందేశం తనిఖీ', practiceTab: 'ప్రాక్టీస్', langEn: 'EN', langTe: 'తె' },
}

export default function Root() {
  const [tab, setTab] = useState('check')
  const [lang, setLang] = useState(() =>
    localStorage.getItem('scam-shield-language') === 'te' ? 'te' : 'en'
  )
  const [showPrivacyNotice, setShowPrivacyNotice] = useState(
    () => !hasAcknowledgedPrivacyNotice(localStorage)
  )
  const t = ROOT_COPY[lang]
  const privacyNotice = PRIVACY_NOTICE[lang]

  const dismissPrivacyNotice = () => {
    acknowledgePrivacyNotice(localStorage)
    setShowPrivacyNotice(false)
  }

  useEffect(() => {
    localStorage.setItem('scam-shield-language', lang)
    document.documentElement.lang = lang
  }, [lang])

  return (
    <div>
      <style>{`
        .root-tab:hover:not(.active) { border-color: ${COLORS.lanternDark}; color: ${COLORS.lanternDark}; }
      `}</style>
      <div
        role="group"
        aria-label={lang === 'te' ? 'విభాగాలు' : 'Sections'}
        style={{
          position: 'sticky',
          top: 0,
          zIndex: 10,
          background: 'rgba(250, 248, 243, 0.94)',
          backdropFilter: 'blur(6px)',
          borderBottom: `1px solid ${COLORS.hairline}`,
          padding: '12px 20px',
        }}
      >
        <div
          style={{
            maxWidth: 860,
            margin: '0 auto',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 12,
            flexWrap: 'wrap',
          }}
        >
          <div
            style={{
              display: 'flex',
              gap: 6,
              background: COLORS.bgPanel,
              border: `1px solid ${COLORS.hairline}`,
              borderRadius: 999,
              padding: 4,
              width: 'fit-content',
            }}
          >
            {(['check', 'practice']).map((key) => (
              <button
                key={key}
                onClick={() => setTab(key)}
                aria-pressed={tab === key}
                className={`root-tab${tab === key ? ' active' : ''}`}
                style={{
                  border: `1px solid ${tab === key ? COLORS.lantern : COLORS.hairline}`,
                  background: tab === key ? COLORS.lantern : 'transparent',
                  color: COLORS.text,
                  fontFamily: FONT.sans,
                  fontWeight: 600,
                  fontSize: 16,
                  borderRadius: 999,
                  padding: '10px 22px',
                  cursor: 'pointer',
                }}
              >
                {key === 'check' ? t.checkTab : t.practiceTab}
              </button>
            ))}
          </div>
          <div
            role="group"
            aria-label={lang === 'te' ? 'భాష' : 'Language'}
            style={{
              display: 'flex',
              gap: 6,
              background: COLORS.bgPanel,
              border: `1px solid ${COLORS.hairline}`,
              borderRadius: 999,
              padding: 4,
              width: 'fit-content',
            }}
          >
            {['en', 'te'].map((code) => (
              <button
                key={code}
                onClick={() => setLang(code)}
                aria-label={code === 'en' ? 'English' : 'తెలుగు'}
                aria-pressed={lang === code}
                className={`root-tab${lang === code ? ' active' : ''}`}
                style={{
                  border: `1px solid ${lang === code ? COLORS.lantern : COLORS.hairline}`,
                  background: lang === code ? COLORS.lantern : 'transparent',
                  color: COLORS.text,
                  fontFamily: FONT.sans,
                  fontWeight: 600,
                  fontSize: 16,
                  borderRadius: 999,
                  padding: '8px 16px',
                  cursor: 'pointer',
                }}
              >
                {code === 'en' ? t.langEn : t.langTe}
              </button>
            ))}
          </div>
        </div>
      </div>
      {showPrivacyNotice && (
        <aside
          role="region"
          aria-labelledby="privacy-notice-title"
          style={{
            maxWidth: 860,
            margin: '16px auto',
            padding: '18px 22px',
            background: COLORS.bgPanel,
            border: `2px solid ${COLORS.lanternDark}`,
            borderRadius: 16,
            boxShadow: COLORS.cardShadow,
            color: COLORS.text,
            fontFamily: FONT.sans,
          }}
        >
          <h2 id="privacy-notice-title" style={{ margin: '0 0 10px', fontFamily: FONT.serif, fontSize: 22 }}>
            {privacyNotice.title}
          </h2>
          <p style={{ margin: '0 0 10px', fontSize: 16, lineHeight: 1.6 }}>
            {privacyNotice.processing}
          </p>
          <p style={{ margin: '0 0 14px', fontSize: 16, lineHeight: 1.6 }}>
            {privacyNotice.reports}
          </p>
          <button
            type="button"
            onClick={dismissPrivacyNotice}
            style={{
              background: COLORS.lantern,
              color: COLORS.text,
              border: 'none',
              borderRadius: 10,
              padding: '11px 20px',
              fontFamily: FONT.sans,
              fontSize: 16,
              fontWeight: 700,
              cursor: 'pointer',
            }}
          >
            {privacyNotice.acknowledge}
          </button>
        </aside>
      )}
      <div hidden={tab !== 'check'}>
        <App lang={lang} />
      </div>
      <div hidden={tab !== 'practice'}>
        <Gauntlet lang={lang} />
      </div>
    </div>
  )
}