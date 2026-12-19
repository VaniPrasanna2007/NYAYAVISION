import React from 'react';
import { Barcode, ChevronsDown, ChevronsUp, FileCheck2, Scale } from 'lucide-react';

/**
 * Pure decorative 3D holographic packaged-commodity scanning chamber for LoginPage.
 * Displays synchronized vertical package levitation and top-to-bottom cyan optical scan sweep
 * WITHOUT any fabricated OCR confidence scores, fake compliance metrics, or fake PASS indicators.
 */
export const HoloProductScanner: React.FC = () => {
  return (
    <div
      className="relative w-full max-w-[520px] mx-auto select-none flex items-center justify-center py-1 lg:py-2"
      aria-label="Holographic 3D packaged commodity scanning preview"
    >
      {/* Ambient Radial Cyan Aura */}
      <div
        className="pointer-events-none absolute inset-x-10 top-2 bottom-4 rounded-full bg-radial from-sky-400/20 via-[#8DBBE8]/10 to-transparent blur-2xl"
        aria-hidden="true"
      />

      {/* Left Flanking HUD Indicators (Barcode & OCR Recognition) */}
      <div className="hidden sm:flex flex-col gap-3.5 mr-3 md:mr-5 z-10">
        <div className="w-15 h-15 xl:w-17 xl:h-17 rounded-xl bg-[#172B49]/75 border border-[#8DBBE8]/35 backdrop-blur-md flex flex-col items-center justify-center shadow-[0_0_24px_rgba(141,187,232,0.18)]">
          <Barcode className="w-6 h-6 xl:w-7 xl:h-7 text-[#8DBBE8]" />
          <span className="mt-1 text-[9px] font-bold tracking-wider uppercase text-[#B9C9D9]">Barcode</span>
        </div>
        <div className="w-15 h-15 xl:w-17 xl:h-17 rounded-xl bg-[#172B49]/75 border border-[#8DBBE8]/35 backdrop-blur-md flex flex-col items-center justify-center shadow-[0_0_24px_rgba(141,187,232,0.18)]">
          <div className="px-2 py-0.5 rounded border border-sky-300/70 text-[10px] xl:text-[11px] font-extrabold tracking-widest text-sky-200">
            OCR
          </div>
          <span className="mt-1 text-[9px] font-bold tracking-wider uppercase text-[#B9C9D9]">Labels</span>
        </div>
      </div>

      {/* Central Translucent Scanning Chamber */}
      <div className="relative w-[210px] sm:w-[232px] xl:w-[250px] h-[206px] sm:h-[224px] xl:h-[252px] flex flex-col items-center justify-center">
        {/* Top Motion Chevron */}
        <ChevronsUp className="w-4 h-4 xl:w-5 xl:h-5 text-sky-300/75 mb-1 drop-shadow-[0_0_8px_rgba(56,189,248,0.65)]" />

        {/* Scanner Framing Brackets + Chamber */}
        <div className="nv-holo-stage relative w-[172px] sm:w-[188px] xl:w-[206px] h-[150px] sm:h-[164px] xl:h-[186px] flex items-center justify-center rounded-2xl bg-gradient-to-b from-sky-300/10 via-[#172B49]/35 to-sky-400/15 border border-[#8DBBE8]/20 backdrop-blur-[2px]">
          {/* Corner Targeting Brackets */}
          <span className="absolute top-0 left-0 w-5 h-5 border-t-2 border-l-2 border-sky-300 rounded-tl-xl shadow-[-2px_-2px_10px_rgba(56,189,248,0.45)]" />
          <span className="absolute top-0 right-0 w-5 h-5 border-t-2 border-r-2 border-sky-300 rounded-tr-xl shadow-[2px_-2px_10px_rgba(56,189,248,0.45)]" />
          <span className="absolute bottom-0 left-0 w-5 h-5 border-b-2 border-l-2 border-sky-300 rounded-bl-xl shadow-[-2px_2px_10px_rgba(56,189,248,0.45)]" />
          <span className="absolute bottom-0 right-0 w-5 h-5 border-b-2 border-r-2 border-sky-300 rounded-br-xl shadow-[2px_2px_10px_rgba(56,189,248,0.45)]" />

          {/* Levitating 3D Foil Packaged Commodity Pouch SVG */}
          <div className="nv-holo-packet relative w-[96px] sm:w-[106px] xl:w-[118px] h-[116px] sm:h-[128px] xl:h-[144px] flex items-center justify-center">
            <svg
              viewBox="0 0 140 170"
              className="w-full h-full drop-shadow-[0_14px_24px_rgba(10,20,40,0.65)]"
              role="img"
              aria-label="3D packaged product pouch illustration"
            >
              <defs>
                <linearGradient id="nvPouchBody" x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" stopColor="#60A5FA" stopOpacity="0.45" />
                  <stop offset="35%" stopColor="#1E3A5F" stopOpacity="0.82" />
                  <stop offset="68%" stopColor="#38BDF8" stopOpacity="0.32" />
                  <stop offset="100%" stopColor="#0F172A" stopOpacity="0.92" />
                </linearGradient>
                <linearGradient id="nvPouchSheen" x1="0%" y1="0%" x2="100%" y2="0%">
                  <stop offset="0%" stopColor="#E0F2FE" stopOpacity="0.05" />
                  <stop offset="45%" stopColor="#BAE6FD" stopOpacity="0.42" />
                  <stop offset="100%" stopColor="#E0F2FE" stopOpacity="0.04" />
                </linearGradient>
                <linearGradient id="nvSeal" x1="0%" y1="0%" x2="0%" y2="100%">
                  <stop offset="0%" stopColor="#93C5FD" stopOpacity="0.65" />
                  <stop offset="100%" stopColor="#1E3A5F" stopOpacity="0.9" />
                </linearGradient>
              </defs>

              {/* Top & Bottom Crimp Seals */}
              <path
                d="M24,10 L116,10 L112,24 Q70,28 28,24 Z"
                fill="url(#nvSeal)"
                stroke="#8DBBE8"
                strokeWidth="1.2"
              />
              <path
                d="M28,146 Q70,142 112,146 L116,160 L24,160 Z"
                fill="url(#nvSeal)"
                stroke="#8DBBE8"
                strokeWidth="1.2"
              />

              {/* Curved 3D Cushion Pouch Silhouette */}
              <path
                d="M28,24 Q15,85 28,146 Q70,152 112,146 Q125,85 112,24 Q70,18 28,24 Z"
                fill="url(#nvPouchBody)"
                stroke="#7DD3FC"
                strokeWidth="1.5"
              />
              {/* Specular Foil Highlight */}
              <path
                d="M36,28 Q26,85 36,142 L68,144 Q62,85 68,26 Z"
                fill="url(#nvPouchSheen)"
              />

              {/* Abstract Packaging Label Panels (Zero fake text/numbers) */}
              <rect
                x="41"
                y="40"
                width="58"
                height="24"
                rx="4"
                fill="#101D35"
                fillOpacity="0.55"
                stroke="#8DBBE8"
                strokeOpacity="0.65"
                strokeWidth="1"
              />
              <line x1="48" y1="49" x2="92" y2="49" stroke="#BAE6FD" strokeWidth="2.4" strokeLinecap="round" />
              <line x1="54" y1="56" x2="86" y2="56" stroke="#8DBBE8" strokeOpacity="0.7" strokeWidth="1.6" strokeLinecap="round" />

              {/* Decorative Commodity Emblem */}
              <circle cx="70" cy="88" r="14" fill="#38BDF8" fillOpacity="0.16" stroke="#7DD3FC" strokeOpacity="0.75" strokeWidth="1.1" />
              <circle cx="70" cy="88" r="6" fill="#BAE6FD" fillOpacity="0.55" />

              {/* Abstract Barcode / Statutory Block Lines */}
              <rect
                x="41"
                y="112"
                width="58"
                height="22"
                rx="3"
                fill="#0F172A"
                fillOpacity="0.65"
                stroke="#8DBBE8"
                strokeOpacity="0.5"
                strokeWidth="0.9"
              />
              {[47, 51, 54, 59, 63, 66, 70, 74, 77, 81, 86, 90].map((bx, i) => (
                <line
                  key={bx}
                  x1={bx}
                  y1="117"
                  x2={bx}
                  y2="129"
                  stroke="#BAE6FD"
                  strokeOpacity="0.8"
                  strokeWidth={i % 3 === 0 ? '2' : '1'}
                />
              ))}
            </svg>
          </div>

          {/* Continuous Top-to-Bottom Optical Scanning Beam */}
          <div
            className="nv-holo-beam pointer-events-none absolute left-[-10%] right-[-10%] h-8 -translate-y-1/2 flex flex-col items-center justify-center z-20"
            aria-hidden="true"
          >
            <div className="w-full h-6 bg-gradient-to-b from-transparent via-cyan-300/25 to-transparent blur-[2px]" />
            <div className="w-[106%] h-[2.5px] rounded-full bg-gradient-to-r from-transparent via-cyan-300 to-transparent shadow-[0_0_20px_5px_rgba(56,189,248,0.85)]" />
          </div>
        </div>

        {/* 3D Holographic Pedestal Base */}
        <div className="relative w-44 h-8 -mt-2 flex items-center justify-center" aria-hidden="true">
          <div
            className="nv-holo-ring-spin absolute w-40 h-40 rounded-full border border-dashed border-sky-300/55 shadow-[0_0_18px_rgba(56,189,248,0.35)]"
            style={{ transform: 'rotateX(72deg)' }}
          />
          <div className="w-36 h-4 rounded-full bg-gradient-to-r from-[#172B49] via-sky-300/45 to-[#172B49] border border-sky-300/60 shadow-[0_0_24px_rgba(56,189,248,0.45)]" />
        </div>

        {/* Bottom Motion Chevron */}
        <ChevronsDown className="w-5 h-5 text-sky-300/75 mt-1 drop-shadow-[0_0_8px_rgba(56,189,248,0.65)]" />
      </div>

      {/* Right Flanking HUD Indicators (Declaration & Legal Rules) */}
      <div className="hidden sm:flex flex-col gap-3.5 ml-3 md:ml-5 z-10">
        <div className="w-15 h-15 xl:w-17 xl:h-17 rounded-xl bg-[#172B49]/75 border border-[#8DBBE8]/35 backdrop-blur-md flex flex-col items-center justify-center shadow-[0_0_24px_rgba(141,187,232,0.18)]">
          <FileCheck2 className="w-6 h-6 xl:w-7 xl:h-7 text-[#8DBBE8]" />
          <span className="mt-1 text-[9px] font-bold tracking-wider uppercase text-[#B9C9D9]">Fields</span>
        </div>
        <div className="w-15 h-15 xl:w-17 xl:h-17 rounded-xl bg-[#172B49]/75 border border-[#8DBBE8]/35 backdrop-blur-md flex flex-col items-center justify-center shadow-[0_0_24px_rgba(141,187,232,0.18)]">
          <Scale className="w-6 h-6 xl:w-7 xl:h-7 text-[#8DBBE8]" />
          <span className="mt-1 text-[9px] font-bold tracking-wider uppercase text-[#B9C9D9]">Rules</span>
        </div>
      </div>
    </div>
  );
};
