import React, { useState } from 'react';
import { Camera, CheckCircle2, FileCheck2, ScanText, Scale, ShieldAlert, X } from 'lucide-react';
import { useLanguage } from '../../i18n/LanguageContext';

interface OnboardingModalProps {
  open: boolean;
  onClose: (completed: boolean) => void;
}

const STEP_META = [
  { key: '1', titleKey: 'onboard.step1Title', bodyKey: 'onboard.step1Body', icon: Camera },
  { key: '2', titleKey: 'onboard.step2Title', bodyKey: 'onboard.step2Body', icon: ScanText },
  { key: '3', titleKey: 'onboard.step3Title', bodyKey: 'onboard.step3Body', icon: Scale },
  { key: '4', titleKey: 'onboard.step4Title', bodyKey: 'onboard.step4Body', icon: ShieldAlert },
  { key: '5', titleKey: 'onboard.step5Title', bodyKey: 'onboard.step5Body', icon: FileCheck2 },
] as const;

export const OnboardingModal: React.FC<OnboardingModalProps> = ({ open, onClose }) => {
  const { t } = useLanguage();
  const [stepIdx, setStepIdx] = useState(0);

  if (!open) return null;

  const step = STEP_META[stepIdx];
  const Icon = step.icon;
  const isFirst = stepIdx === 0;
  const isLast = stepIdx === STEP_META.length - 1;

  const handleClose = (completed: boolean) => {
    setStepIdx(0);
    onClose(completed);
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="onboarding-step-title"
      className="fixed inset-0 z-50 bg-[#091224]/70 backdrop-blur-xs flex items-center justify-center p-3 sm:p-4"
    >
      <div className="bg-white border border-[#B9C9D9] rounded-2xl shadow-2xl w-full max-w-lg max-h-[90dvh] overflow-y-auto text-[#172B49]">
        <div className="bg-[#101D35] text-[#F2F5F8] px-4 sm:px-5 py-3.5 flex items-center justify-between gap-2 rounded-t-2xl">
          <div className="flex items-center gap-2 min-w-0">
            <span className="px-2 py-0.5 rounded-full bg-[#8DBBE8]/20 border border-[#8DBBE8]/50 text-[#8DBBE8] text-[11px] font-bold">
              {t('onboard.badge')}
            </span>
            <span className="text-xs text-[#B9C9D9] font-semibold">
              {stepIdx + 1} / {STEP_META.length}
            </span>
          </div>
          <button
            type="button"
            onClick={() => handleClose(false)}
            aria-label={t('common.close')}
            className="p-1.5 rounded-lg hover:bg-[#172B49] text-[#B9C9D9] hover:text-white cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 sm:p-6 space-y-4">
          <div className="flex items-center gap-1.5" aria-hidden="true">
            {STEP_META.map((s, idx) => (
              <div
                key={s.key}
                className={`h-1.5 flex-1 rounded-full transition-all ${
                  idx <= stepIdx ? 'bg-[#101D35]' : 'bg-[#DCEBFA]'
                }`}
              />
            ))}
          </div>

          <div className="flex items-start gap-3.5 pt-1">
            <div className="w-11 h-11 rounded-xl bg-[#EAF3FC] border border-[#8DBBE8] flex items-center justify-center text-[#101D35] shrink-0">
              <Icon className="w-5 h-5" />
            </div>
            <div className="space-y-1.5 min-w-0">
              <h2 id="onboarding-step-title" className="text-base sm:text-lg font-bold text-[#101D35]">
                {t(step.titleKey)}
              </h2>
              <p className="text-xs sm:text-sm text-[#172B49]/85 leading-relaxed">
                {t(step.bodyKey)}
              </p>
            </div>
          </div>

          <div className="pt-2 flex flex-wrap items-center justify-between gap-2 border-t border-[#E2E8F0]">
            <button
              type="button"
              onClick={() => handleClose(true)}
              className="px-3 py-1.5 rounded-lg text-xs font-semibold text-[#172B49]/75 hover:bg-[#F2F5F8] cursor-pointer"
            >
              {t('common.skip')}
            </button>

            <div className="flex items-center gap-2">
              {!isFirst && (
                <button
                  type="button"
                  onClick={() => setStepIdx((i) => Math.max(0, i - 1))}
                  className="nv-btn-secondary px-3.5 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
                >
                  {t('common.back')}
                </button>
              )}
              {!isLast ? (
                <button
                  type="button"
                  onClick={() => setStepIdx((i) => Math.min(STEP_META.length - 1, i + 1))}
                  className="nv-btn-navy px-4 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
                >
                  {t('common.next')}
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => handleClose(true)}
                  className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold cursor-pointer"
                >
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  <span>{t('common.finish')}</span>
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
