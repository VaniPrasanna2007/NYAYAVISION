import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Camera, Check, RefreshCw, Upload, X, AlertCircle } from 'lucide-react';
import type { PackageSide } from '../../types/inspection';

const SIDES: { value: PackageSide; label: string }[] = [
  { value: 'front', label: 'FRONT' },
  { value: 'back', label: 'BACK' },
  { value: 'side', label: 'SIDE' },
];

interface Props {
  open: boolean;
  usedSides: PackageSide[];
  defaultSide?: PackageSide;
  onAcceptCapture: (file: File, side: PackageSide) => void;
  onFallbackUpload: () => void;
  onClose: () => void;
}

export const CameraCaptureModal: React.FC<Props> = ({
  open,
  usedSides,
  defaultSide,
  onAcceptCapture,
  onFallbackUpload,
  onClose,
}) => {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const [cameraSupported] = useState<boolean>(() =>
    typeof navigator !== 'undefined' && Boolean(navigator.mediaDevices?.getUserMedia),
  );
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [capturedBlob, setCapturedBlob] = useState<Blob | null>(null);
  const [capturedPreview, setCapturedPreview] = useState<string | null>(null);
  const [selectedSide, setSelectedSide] = useState<PackageSide>(
    defaultSide || SIDES.find((s) => !usedSides.includes(s.value))?.value || 'front',
  );
  const [capturedCount, setCapturedCount] = useState(0);

  const stopStream = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
  }, []);

  const startCamera = useCallback(async () => {
    stopStream();
    setError(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      setError('This browser or device does not support live camera capture. Use Upload Images instead.');
      return;
    }
    setStarting(true);
    try {
      let stream: MediaStream;
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: 'environment' }, width: { ideal: 1920 }, height: { ideal: 1080 } },
          audio: false,
        });
      } catch {
        // Fallback to any available video device if environment constraint cannot be satisfied
        stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      }
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play().catch(() => undefined);
      }
    } catch (err) {
      const name = err instanceof DOMException ? err.name : '';
      if (name === 'NotAllowedError' || name === 'PermissionDeniedError') {
        setError('Camera permission was denied. Allow camera permission in browser settings or use file upload fallback.');
      } else if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
        setError('No accessible camera was found on this device. Use Upload Images to select product photos.');
      } else {
        setError(err instanceof Error ? err.message : 'Unable to initialize device camera.');
      }
    } finally {
      setStarting(false);
    }
  }, [stopStream]);

  useEffect(() => {
    if (!open) {
      stopStream();
      if (capturedPreview) URL.revokeObjectURL(capturedPreview);
      setCapturedBlob(null);
      setCapturedPreview(null);
      setCapturedCount(0);
      return;
    }
    const nextFree = defaultSide || SIDES.find((s) => !usedSides.includes(s.value))?.value || 'front';
    setSelectedSide(nextFree);
    void startCamera();
    return () => {
      stopStream();
    };
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    return () => {
      stopStream();
    };
  }, [stopStream]);

  if (!open) return null;

  const handleCapture = () => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas || !video.videoWidth) return;
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        if (capturedPreview) URL.revokeObjectURL(capturedPreview);
        setCapturedBlob(blob);
        setCapturedPreview(URL.createObjectURL(blob));
      },
      'image/jpeg',
      0.92,
    );
  };

  const handleRetake = () => {
    if (capturedPreview) URL.revokeObjectURL(capturedPreview);
    setCapturedBlob(null);
    setCapturedPreview(null);
    if (!streamRef.current) {
      void startCamera();
    }
  };

  const handleAccept = (continueScanning: boolean) => {
    if (!capturedBlob) return;
    const file = new File([capturedBlob], `camera_${selectedSide}_${Date.now()}.jpg`, {
      type: 'image/jpeg',
    });
    onAcceptCapture(file, selectedSide);
    setCapturedCount((c) => c + 1);
    if (capturedPreview) URL.revokeObjectURL(capturedPreview);
    setCapturedBlob(null);
    setCapturedPreview(null);

    if (continueScanning) {
      const nextUsed = [...usedSides, selectedSide];
      const nextSide = SIDES.find((s) => !nextUsed.includes(s.value))?.value || 'back';
      setSelectedSide(nextSide);
    } else {
      stopStream();
      onClose();
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Camera Product Capture"
      className="fixed inset-0 z-50 bg-black/65 flex items-center justify-center p-3 sm:p-4"
    >
      <div className="bg-white rounded-xl max-w-2xl w-full overflow-hidden shadow-2xl border border-[#8DBBE8]">
        <div className="bg-[#101D35] text-white px-4 py-3 flex items-center justify-between border-b border-[#8DBBE8]/60">
          <div className="flex items-center gap-2 text-sm font-bold">
            <Camera className="w-4 h-4 text-[#8DBBE8]" />
            <span>Capture Package Photograph</span>
            {capturedCount > 0 && (
              <span className="text-[11px] bg-[#172B49] text-[#8DBBE8] px-2 py-0.5 rounded">
                {capturedCount} added
              </span>
            )}
          </div>
          <button
            type="button"
            aria-label="Close camera modal"
            onClick={() => {
              stopStream();
              onClose();
            }}
            className="p-1 rounded hover:bg-[#172B49] cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-4 space-y-3">
          {!cameraSupported || error ? (
            <div className="nv-notice-banner p-4 space-y-3 text-xs">
              <div className="flex items-start gap-2">
                <AlertCircle className="w-4 h-4 text-[#172B49] shrink-0 mt-0.5" />
                <span>{error || 'Live camera is unsupported in this browser.'}</span>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => {
                    stopStream();
                    onClose();
                    onFallbackUpload();
                  }}
                  className="flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#101D35] text-white font-semibold cursor-pointer"
                >
                  <Upload className="w-3.5 h-3.5 text-[#8DBBE8]" /> Upload Image File Instead
                </button>
                {cameraSupported && (
                  <button
                    type="button"
                    onClick={() => void startCamera()}
                    className="px-3.5 py-2 rounded-lg border border-slate-300 bg-white font-semibold text-[#101D35] cursor-pointer"
                  >
                    Retry Camera Permission
                  </button>
                )}
              </div>
            </div>
          ) : (
            <>
              <div className="relative bg-slate-900 rounded-lg overflow-hidden aspect-[4/3] max-h-[360px] mx-auto flex items-center justify-center">
                {capturedPreview ? (
                  <img src={capturedPreview} alt="Captured package" className="w-full h-full object-contain" />
                ) : (
                  <>
                    <video
                      ref={videoRef}
                      playsInline
                      muted
                      autoPlay
                      className="w-full h-full object-contain"
                    />
                    {starting && (
                      <div className="absolute inset-0 flex items-center justify-center bg-black/50 text-white text-xs">
                        Starting rear camera...
                      </div>
                    )}
                  </>
                )}
                <canvas ref={canvasRef} className="hidden" />
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                <div className="flex items-center gap-2 text-xs">
                  <span className="font-semibold text-[#101D35]">Package Side:</span>
                  <select
                    aria-label="Assign captured side"
                    value={selectedSide}
                    onChange={(e) => setSelectedSide(e.target.value as PackageSide)}
                    className="px-2.5 py-1.5 border border-slate-300 rounded-lg bg-white text-xs font-semibold text-[#101D35]"
                  >
                    {SIDES.map((s) => (
                      <option key={s.value} value={s.value}>
                        {s.label} {usedSides.includes(s.value) ? '(will replace)' : ''}
                      </option>
                    ))}
                  </select>
                </div>

                {!capturedPreview ? (
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        stopStream();
                        onClose();
                        onFallbackUpload();
                      }}
                      className="px-3 py-2 rounded-lg border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
                    >
                      Use File Upload
                    </button>
                    <button
                      type="button"
                      disabled={starting}
                      onClick={handleCapture}
                      className="flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#101D35] text-white text-xs font-bold border-b-2 border-[#8DBBE8] disabled:opacity-50 cursor-pointer"
                    >
                      <Camera className="w-4 h-4 text-[#8DBBE8]" /> Capture Photo
                    </button>
                  </div>
                ) : (
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={handleRetake}
                      className="flex items-center gap-1 px-3 py-2 rounded-lg border border-slate-300 text-xs font-semibold text-[#101D35] hover:bg-slate-50 cursor-pointer"
                    >
                      <RefreshCw className="w-3.5 h-3.5" /> Retake
                    </button>
                    <button
                      type="button"
                      onClick={() => handleAccept(true)}
                      className="px-3.5 py-2 rounded-lg bg-[#8DBBE8] hover:bg-[#172B49] text-[#101D35] text-xs font-bold cursor-pointer"
                    >
                      Accept &amp; Capture Next Side
                    </button>
                    <button
                      type="button"
                      onClick={() => handleAccept(false)}
                      className="flex items-center gap-1 px-3.5 py-2 rounded-lg bg-[#101D35] text-white text-xs font-bold border-b-2 border-[#8DBBE8] cursor-pointer"
                    >
                      <Check className="w-3.5 h-3.5 text-[#8DBBE8]" /> Accept &amp; Done
                    </button>
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
