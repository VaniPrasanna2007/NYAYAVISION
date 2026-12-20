import React, { useEffect, useState } from 'react';
import { RotateCcw, Square, Volume2, VolumeX } from 'lucide-react';
import { useLanguage } from '../../i18n/LanguageContext';
import { speakTextInLanguage, stopAllSpeech } from '../../utils/tts';

interface SpeakButtonProps {
  text: string;
  labelKey?: string;
  variant?: 'result' | 'alert';
  compact?: boolean;
}

export const SpeakButton: React.FC<SpeakButtonProps> = ({
  text,
  labelKey,
  variant = 'result',
  compact = false,
}) => {
  const { language, t } = useLanguage();
  const [speaking, setSpeaking] = useState(false);
  const [hasPlayed, setHasPlayed] = useState(false);
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    return () => {
      if (speaking) stopAllSpeech();
    };
  }, [speaking]);

  const handlePlay = async () => {
    setUnavailable(false);
    await speakTextInLanguage(text, language, {
      onStart: () => {
        setSpeaking(true);
        setHasPlayed(true);
      },
      onEnd: () => {
        setSpeaking(false);
      },
      onUnavailable: () => {
        setSpeaking(false);
        setUnavailable(true);
      },
    });
  };

  const handleStop = () => {
    stopAllSpeech();
    setSpeaking(false);
  };

  const playLabel = labelKey
    ? t(labelKey)
    : variant === 'alert'
    ? t('tts.speakAlert')
    : t('tts.speakResult');

  return (
    <div className="inline-flex flex-col items-start gap-1">
      <div className="inline-flex flex-wrap items-center gap-1.5">
        {!speaking ? (
          <button
            type="button"
            onClick={() => void handlePlay()}
            aria-label={playLabel}
            className={`inline-flex items-center gap-1.5 rounded-lg border font-semibold transition cursor-pointer ${
              compact ? 'px-2.5 py-1 text-[11px]' : 'px-3 py-1.5 text-xs'
            } ${
              variant === 'alert'
                ? 'border-amber-300 bg-amber-50 text-amber-900 hover:bg-amber-100'
                : 'border-[#8DBBE8] bg-[#EAF3FC] text-[#101D35] hover:bg-[#DCEBFA]'
            }`}
          >
            <Volume2 className="w-3.5 h-3.5 shrink-0" />
            <span>{playLabel}</span>
          </button>
        ) : (
          <button
            type="button"
            onClick={handleStop}
            aria-label={t('tts.stop')}
            className={`inline-flex items-center gap-1.5 rounded-lg border border-red-300 bg-red-50 text-red-900 hover:bg-red-100 font-semibold transition cursor-pointer ${
              compact ? 'px-2.5 py-1 text-[11px]' : 'px-3 py-1.5 text-xs'
            }`}
          >
            <Square className="w-3 h-3 fill-current shrink-0" />
            <span>{t('tts.stop')}</span>
          </button>
        )}

        {hasPlayed && !speaking && (
          <button
            type="button"
            onClick={() => void handlePlay()}
            aria-label={t('tts.replay')}
            className={`inline-flex items-center gap-1 rounded-lg border border-[#B9C9D9] bg-white text-[#172B49] hover:bg-[#F2F5F8] font-semibold transition cursor-pointer ${
              compact ? 'px-2 py-1 text-[11px]' : 'px-2.5 py-1.5 text-xs'
            }`}
          >
            <RotateCcw className="w-3 h-3 shrink-0" />
            <span>{t('tts.replay')}</span>
          </button>
        )}
      </div>

      {unavailable && (
        <div
          role="status"
          className="inline-flex items-center gap-1.5 text-[11px] text-amber-900 bg-amber-50 border border-amber-200 rounded-md px-2 py-1 max-w-sm"
        >
          <VolumeX className="w-3.5 h-3.5 shrink-0 text-amber-700" />
          <span>{t('tts.unavailable')}</span>
        </div>
      )}
    </div>
  );
};
