import { getStoredToken } from '../api/client';
import type { UILanguage } from '../i18n/translations';

const LOCALE_MAP: Record<UILanguage, string> = {
  en: 'en-IN',
  te: 'te-IN',
  hi: 'hi-IN',
};

const CODE_REPLACEMENTS: Array<[RegExp, string]> = [
  [/\bLM-PCR-R(\d+)-([A-Za-z0-9]+)\b/g, 'Legal Metrology Rule $1 sub-rule $2'],
  [/\bPOTENTIAL_ISSUE\b/g, 'Potential issue requiring review'],
  [/\bMANUAL_CHECK\b/g, 'Manual verification required'],
  [/\bEVIDENCE_INSUFFICIENT\b/g, 'Evidence insufficient'],
  [/\bCONFLICT_DETECTED\b/g, 'Conflicting values detected'],
  [/\bNOT_DETECTED\b/g, 'Declaration not detected'],
  [/\bNOT_APPLICABLE\b/g, 'Not applicable'],
  [/\bAPPEARS_CORRECT\b/g, 'Appears compliant'],
  [/\bREVIEW_REQUIRED\b/g, 'Manual review required'],
  [/\bRETAKE_REQUIRED\b/g, 'Photo retake required'],
  [/\bPENDING_LEGAL_REVIEW\b/g, 'Pending legal review'],
  [/\bUNREADABLE\b/g, 'Unreadable text region'],
];

export function formatSpokenSummary(raw: string): string {
  let text = (raw || '').trim();
  for (const [pattern, replacement] of CODE_REPLACEMENTS) {
    text = text.replace(pattern, replacement);
  }
  return text.replace(/[_|]+/g, ' ').replace(/\s{2,}/g, ' ').trim();
}

export interface TtsPlaybackController {
  speak: (rawText: string, language: UILanguage, callbacks?: {
    onStart?: () => void;
    onEnd?: () => void;
    onUnavailable?: () => void;
  }) => Promise<void>;
  stop: () => void;
}

let activeAudio: HTMLAudioElement | null = null;
let activeAudioUrl: string | null = null;

export function stopAllSpeech(): void {
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    try {
      window.speechSynthesis.cancel();
    } catch {
      // Ignore synthesis cancel errors
    }
  }
  if (activeAudio) {
    try {
      activeAudio.pause();
      activeAudio.src = '';
    } catch {
      // Ignore audio pause errors
    }
    activeAudio = null;
  }
  if (activeAudioUrl) {
    URL.revokeObjectURL(activeAudioUrl);
    activeAudioUrl = null;
  }
}

export async function speakTextInLanguage(
  rawText: string,
  language: UILanguage,
  callbacks: {
    onStart?: () => void;
    onEnd?: () => void;
    onUnavailable?: () => void;
  } = {},
): Promise<void> {
  stopAllSpeech();
  const cleanText = formatSpokenSummary(rawText);
  if (!cleanText) {
    callbacks.onUnavailable?.();
    callbacks.onEnd?.();
    return;
  }

  const locale = LOCALE_MAP[language] || 'en-IN';
  const langPrefix = locale.split('-')[0].toLowerCase();

  // 1. Try browser Web Speech API when a matching or default voice is available
  if (typeof window !== 'undefined' && 'speechSynthesis' in window && typeof SpeechSynthesisUtterance !== 'undefined') {
    const voices = window.speechSynthesis.getVoices();
    const matchedVoice =
      voices.find((v) => v.lang.toLowerCase() === locale.toLowerCase()) ||
      voices.find((v) => v.lang.toLowerCase().startsWith(langPrefix)) ||
      (language === 'en' ? voices.find((v) => v.lang.toLowerCase().startsWith('en')) : undefined);

    if (matchedVoice || (language === 'en' && voices.length === 0)) {
      const started = await new Promise<boolean>((resolve) => {
        try {
          const utt = new SpeechSynthesisUtterance(cleanText);
          utt.lang = locale;
          if (matchedVoice) utt.voice = matchedVoice;
          utt.rate = 0.96;
          utt.onstart = () => {
            callbacks.onStart?.();
            resolve(true);
          };
          utt.onend = () => {
            callbacks.onEnd?.();
          };
          utt.onerror = () => {
            resolve(false);
          };
          window.speechSynthesis.speak(utt);
          window.setTimeout(() => resolve(true), 250);
        } catch {
          resolve(false);
        }
      });
      if (started) return;
    }
  }

  // 2. Fallback to backend Edge-TTS MP3 synthesis if authenticated
  const token = getStoredToken();
  if (token) {
    try {
      const res = await fetch('/api/v1/sahayak/tts', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ text: cleanText.slice(0, 1200), language }),
      });
      if (res.ok) {
        const blob = await res.blob();
        activeAudioUrl = URL.createObjectURL(blob);
        activeAudio = new Audio(activeAudioUrl);
        activeAudio.onended = () => {
          stopAllSpeech();
          callbacks.onEnd?.();
        };
        activeAudio.onerror = () => {
          stopAllSpeech();
          callbacks.onUnavailable?.();
          callbacks.onEnd?.();
        };
        callbacks.onStart?.();
        await activeAudio.play();
        return;
      }
    } catch {
      // Fall through to unavailable visual notice
    }
  }

  callbacks.onUnavailable?.();
  callbacks.onEnd?.();
}
