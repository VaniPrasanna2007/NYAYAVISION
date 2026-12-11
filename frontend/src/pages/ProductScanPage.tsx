import React, { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Crop,
  FileImage,
  RefreshCw,
  ScanLine,
  Trash2,
  UploadCloud,
} from 'lucide-react';
import { inspectionsApi, uploadProductScanWithProgress } from '../api/inspectionsApi';
import { ocrApi } from '../api/ocrApi';
import { evidenceApi } from '../api/evidenceApi';
import type { EvidenceWorkspaceResponse } from '../types/evidence';
import type { ScanOCRResponse } from '../types/ocr';
import type {
  CropRegion,
  ImageSourceType,
  InspectionScanResponse,
  PackageSide,
  ReadabilityStatus,
} from '../types/inspection';

interface StagedImage {
  localId: string;
  file: File;
  previewUrl: string;
  side: PackageSide;
  widthPx: number;
  heightPx: number;
  cropEnabled: boolean;
  crop: CropRegion;
}

const ALL_SIDES: { value: PackageSide; label: string }[] = [
  { value: 'front', label: 'Front (PDP)' },
  { value: 'back', label: 'Back Panel' },
  { value: 'left', label: 'Left Side' },
  { value: 'right', label: 'Right Side' },
  { value: 'top', label: 'Top Flap' },
  { value: 'bottom', label: 'Bottom Panel' },
];

const ALLOWED_TYPES = new Set(['image/jpeg', 'image/jpg', 'image/png', 'image/webp']);
const MAX_SIZE_BYTES = 15 * 1024 * 1024;

const READABILITY_BADGE: Record<ReadabilityStatus, string> = {
  GOOD: 'bg-emerald-100 text-emerald-900 border-emerald-300',
  FAIR: 'bg-amber-100 text-amber-900 border-amber-300',
  POOR: 'bg-red-100 text-red-900 border-red-300',
};

function readImageDimensions(file: File): Promise<{ url: string; width: number; height: number }> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => resolve({ url, width: img.naturalWidth, height: img.naturalHeight });
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error(`'${file.name}' could not be decoded as an image.`));
    };
    img.src = url;
  });
}

const AuthenticatedImage: React.FC<{
  scanId: string;
  imageId: string;
  variant: 'raw' | 'cropped' | 'preprocessed';
  alt: string;
}> = ({ scanId, imageId, variant, alt }) => {
  const [src, setSrc] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;
    inspectionsApi
      .fetchImageBlobUrl(scanId, imageId, variant)
      .then((url) => {
        if (active) {
          objectUrl = url;
          setSrc(url);
        } else {
          URL.revokeObjectURL(url);
        }
      })
      .catch(() => {
        if (active) setSrc(null);
      });
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [scanId, imageId, variant]);

  if (!src) {
    return (
      <div className="h-48 rounded-lg bg-slate-100 flex items-center justify-center text-xs text-slate-400">
        Loading {variant}...
      </div>
    );
  }
  return <img src={src} alt={alt} className="w-full h-48 object-contain rounded-lg bg-slate-900/5 border border-slate-200" />;
};

interface ProductScanPageProps {
  onOpenOcr?: (scanId: string) => void;
  onOpenEvidence?: (scanId: string) => void;
}

export const ProductScanPage: React.FC<ProductScanPageProps> = ({ onOpenOcr, onOpenEvidence }) => {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const replaceInputRef = useRef<HTMLInputElement | null>(null);
  const [replacingId, setReplacingId] = useState<string | null>(null);

  const [staged, setStaged] = useState<StagedImage[]>([]);
  const [productName, setProductName] = useState('');
  const [brand, setBrand] = useState('');
  const [category, setCategory] = useState('retail_non_food');
  const [isImported, setIsImported] = useState(false);
  const [isFood, setIsFood] = useState(false);
  const [isEcommerce, setIsEcommerce] = useState(false);
  const [isSmallPack, setIsSmallPack] = useState(false);
  const [isPanMasala, setIsPanMasala] = useState(false);
  const [calMode, setCalMode] = useState<'none' | 'pdp_dimensions' | 'dpi'>('none');
  const [pdpWidthCm, setPdpWidthCm] = useState('');
  const [pdpHeightCm, setPdpHeightCm] = useState('');
  const [dpi, setDpi] = useState('');
  const [imageSourceType, setImageSourceType] = useState<ImageSourceType>('mobile_camera');
  const [sourceUrl, setSourceUrl] = useState('');
  const [imageOwner, setImageOwner] = useState('');
  const [collectionDate, setCollectionDate] = useState(new Date().toISOString().slice(0, 10));
  const [usagePermitted, setUsagePermitted] = useState(false);
  const [allowDuplicate, setAllowDuplicate] = useState(false);
  const [autoFullAnalyze, setAutoFullAnalyze] = useState(true);

  const [uploading, setUploading] = useState(false);
  const [stageLabel, setStageLabel] = useState('');
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<InspectionScanResponse | null>(null);
  const [ocrSummary, setOcrSummary] = useState<ScanOCRResponse | null>(null);
  const [evSummary, setEvSummary] = useState<EvidenceWorkspaceResponse | null>(null);

  const pickNextFreeSide = (current: StagedImage[]): PackageSide => {
    const used = new Set(current.map((s) => s.side));
    const available = ALL_SIDES.find((s) => !used.has(s.value));
    return available ? available.value : 'front';
  };

  const validateClientFile = async (file: File): Promise<{ url: string; width: number; height: number }> => {
    if (!ALLOWED_TYPES.has(file.type.toLowerCase()) && !/\.(jpe?g|png|webp)$/i.test(file.name)) {
      throw new Error(`Unsupported file type for '${file.name}'. Allowed: JPG, JPEG, PNG, WEBP.`);
    }
    if (file.size === 0) {
      throw new Error(`File '${file.name}' is empty.`);
    }
    if (file.size > MAX_SIZE_BYTES) {
      throw new Error(`File '${file.name}' exceeds 15 MB limit.`);
    }
    const dim = await readImageDimensions(file);
    if (dim.width < 200 || dim.height < 200) {
      URL.revokeObjectURL(dim.url);
      throw new Error(`Image '${file.name}' (${dim.width}x${dim.height}px) is below minimum 200x200px.`);
    }
    return dim;
  };

  const handleAddFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    setError(null);
    const nextList = [...staged];

    for (const file of Array.from(fileList)) {
      if (nextList.length >= 6) {
        setError('Maximum 6 package side images allowed per scan.');
        break;
      }
      // Client-side quick duplicate filename+size check
      const sameSig = nextList.find((s) => s.file.name === file.name && s.file.size === file.size);
      if (sameSig) {
        setError(`Duplicate image '${file.name}' is already staged in this scan.`);
        continue;
      }
      try {
        const dim = await validateClientFile(file);
        nextList.push({
          localId: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
          file,
          previewUrl: dim.url,
          side: pickNextFreeSide(nextList),
          widthPx: dim.width,
          heightPx: dim.height,
          cropEnabled: false,
          crop: { x: 0.05, y: 0.05, width: 0.9, height: 0.9 },
        });
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Invalid image file');
      }
    }
    setStaged(nextList);
  };

  const handleReplaceFile = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0 || !replacingId) return;
    setError(null);
    const file = fileList[0];
    try {
      const dim = await validateClientFile(file);
      setStaged((prev) =>
        prev.map((item) => {
          if (item.localId !== replacingId) return item;
          URL.revokeObjectURL(item.previewUrl);
          return {
            ...item,
            file,
            previewUrl: dim.url,
            widthPx: dim.width,
            heightPx: dim.height,
          };
        }),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Replacement failed');
    } finally {
      setReplacingId(null);
    }
  };

  const handleRemove = (localId: string) => {
    setStaged((prev) => {
      const target = prev.find((i) => i.localId === localId);
      if (target) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((i) => i.localId !== localId);
    });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (staged.length === 0) {
      setError('Please upload at least one package image.');
      return;
    }
    const sides = staged.map((s) => s.side);
    if (new Set(sides).size !== sides.length) {
      setError('Each uploaded image must be assigned to a unique package side.');
      return;
    }

    setUploading(true);
    setProgress(0);
    setOcrSummary(null);
    setEvSummary(null);
    setStageLabel('Stage 1/3: Uploading images & running OpenCV preprocessing...');
    try {
      const res = await uploadProductScanWithProgress(
        staged.map((s) => s.file),
        {
          product_context: {
            product_name: productName.trim(),
            brand: brand.trim() || undefined,
            category,
            is_imported: isImported,
            is_food: isFood,
            is_ecommerce: isEcommerce,
            is_small_pack: isSmallPack,
            is_pan_masala: isPanMasala,
          },
          calibration: {
            mode: calMode,
            pdp_width_cm: calMode === 'pdp_dimensions' && pdpWidthCm ? Number(pdpWidthCm) : undefined,
            pdp_height_cm: calMode === 'pdp_dimensions' && pdpHeightCm ? Number(pdpHeightCm) : undefined,
            dpi: calMode === 'dpi' && dpi ? Number(dpi) : undefined,
          },
          provenance: {
            image_source_type: imageSourceType,
            source_url: sourceUrl.trim() || undefined,
            image_owner: imageOwner.trim() || undefined,
            collection_date: collectionDate || undefined,
            usage_permitted: usagePermitted,
            manually_verified: false,
          },
          assignments: staged.map((s) => ({
            side: s.side,
            crop: s.cropEnabled ? s.crop : null,
          })),
          allow_duplicate_across_scans: allowDuplicate,
        },
        setProgress,
      );
      setResult(res);

      if (autoFullAnalyze) {
        setStageLabel('Stage 2/3: Running local offline OCR & field declaration extraction...');
        const ocrRes = await ocrApi.runExtraction(res.scan_id);
        setOcrSummary(ocrRes);

        setStageLabel('Stage 3/3: Evaluating Legal Metrology rules & bounding-box evidence...');
        const evRes = await evidenceApi.evaluate(res.scan_id);
        setEvSummary(evRes);
      }
      setStageLabel('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Scan submission failed.');
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="nv-card border-l-4 border-l-[#C89B3C] p-5 space-y-3">
        <div>
          <h2 className="text-lg font-bold text-[#0F1E36] flex items-center gap-2">
            <ScanLine className="w-5 h-5 text-[#C89B3C]" />
            Product Package Upload &amp; OpenCV Quality Assessment
          </h2>
          <p className="text-xs text-slate-600 mt-0.5">
            Upload package surfaces (JPG, JPEG, PNG, WEBP). Each photo is validated, hashed, preprocessed with OpenCV, extracted with local OCR, and evaluated against effective rules.
          </p>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-1.5 pt-2 border-t border-slate-100 text-[10px]">
          {[
            { label: '1. Front Image', done: staged.some((s) => s.side === 'front') || Boolean(result) },
            { label: '2. Back Image', done: staged.some((s) => s.side === 'back') || Boolean(result?.images.some((i) => i.side === 'back')) },
            { label: '3. Image Quality', done: Boolean(result) },
            { label: '4. Process Images', done: Boolean(result) },
            { label: '5. Declarations', done: Boolean(ocrSummary) },
            { label: '6. Review OCR', done: Boolean(ocrSummary) },
            { label: '7. Evaluate Rules', done: Boolean(evSummary) },
            { label: '8. Findings', done: Boolean(evSummary) },
          ].map((step) => (
            <div
              key={step.label}
              className={`px-2 py-1.5 rounded border font-semibold truncate text-center ${
                step.done
                  ? 'bg-emerald-50 border-emerald-300 text-emerald-900'
                  : 'bg-slate-50 border-slate-200 text-slate-500'
              }`}
            >
              {step.label}
            </div>
          ))}
        </div>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-800 rounded-xl p-4 text-sm flex items-start gap-2.5">
          <AlertCircle className="w-5 h-5 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left: Product Metadata & Calibration */}
        <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-4 h-fit">
          <h3 className="text-sm font-bold text-[#0F1E36] border-b border-slate-200 pb-2">
            1. Product &amp; Calibration Metadata
          </h3>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Product / Commodity Name *</label>
            <input
              required
              minLength={2}
              value={productName}
              onChange={(e) => setProductName(e.target.value)}
              placeholder="e.g., Classic Salted Potato Chips 50g"
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:border-[#C89B3C]"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Brand</label>
              <input
                value={brand}
                onChange={(e) => setBrand(e.target.value)}
                placeholder="Optional"
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Category</label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
              >
                <option value="retail_non_food">Retail Non-Food</option>
                <option value="retail_food">Retail Food / Beverage</option>
                <option value="cosmetics_toiletries">Cosmetics &amp; Toiletries</option>
                <option value="electronics">Electronics / Appliances</option>
                <option value="imported_retail">Imported Retail Package</option>
                <option value="medical_devices">Medical Devices</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2 text-xs pt-1">
            {[
              { label: 'Imported Product', val: isImported, set: setIsImported },
              { label: 'Food Article', val: isFood, set: setIsFood },
              { label: 'E-Commerce Listing', val: isEcommerce, set: setIsEcommerce },
              { label: 'Small Pack <=10g/ml', val: isSmallPack, set: setIsSmallPack },
              { label: 'Pan Masala', val: isPanMasala, set: setIsPanMasala },
            ].map((flag) => (
              <label key={flag.label} className="flex items-center gap-2 text-slate-700">
                <input type="checkbox" checked={flag.val} onChange={(e) => flag.set(e.target.checked)} />
                {flag.label}
              </label>
            ))}
          </div>

          <div className="border-t border-slate-200 pt-3 space-y-2">
            <label className="block text-xs font-semibold text-[#0F1E36]">
              Physical Calibration (for Rule 7 mm Font Check)
            </label>
            <select
              value={calMode}
              onChange={(e) => setCalMode(e.target.value as 'none' | 'pdp_dimensions' | 'dpi')}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs bg-white"
            >
              <option value="none">Uncalibrated (Pixel Metrics Only)</option>
              <option value="pdp_dimensions">PDP Dimensions (Width × Height cm)</option>
              <option value="dpi">Scanner DPI</option>
            </select>

            {calMode === 'pdp_dimensions' && (
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="number"
                  step="0.1"
                  required
                  placeholder="Width (cm)"
                  value={pdpWidthCm}
                  onChange={(e) => setPdpWidthCm(e.target.value)}
                  className="px-2.5 py-1.5 border border-slate-300 rounded-lg text-xs"
                />
                <input
                  type="number"
                  step="0.1"
                  required
                  placeholder="Height (cm)"
                  value={pdpHeightCm}
                  onChange={(e) => setPdpHeightCm(e.target.value)}
                  className="px-2.5 py-1.5 border border-slate-300 rounded-lg text-xs"
                />
              </div>
            )}
            {calMode === 'dpi' && (
              <input
                type="number"
                required
                placeholder="DPI (e.g. 300)"
                value={dpi}
                onChange={(e) => setDpi(e.target.value)}
                className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg text-xs"
              />
            )}
          </div>

          <div className="border-t border-slate-200 pt-3 space-y-2 text-xs">
            <label className="block font-semibold text-[#0F1E36]">
              Image Provenance &amp; Usage Rights
            </label>
            <select
              value={imageSourceType}
              onChange={(e) => setImageSourceType(e.target.value as ImageSourceType)}
              className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg bg-white"
            >
              <option value="mobile_camera">Original Mobile Camera Photo</option>
              <option value="physical_scan">Flatbed / Physical Studio Capture</option>
              <option value="public_web_url">Publicly Available Image URL</option>
              <option value="user_upload">Other User Upload</option>
            </select>
            <input
              value={imageOwner}
              onChange={(e) => setImageOwner(e.target.value)}
              placeholder="Photographer / Image Owner"
              className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg"
            />
            {imageSourceType === 'public_web_url' && (
              <input
                value={sourceUrl}
                onChange={(e) => setSourceUrl(e.target.value)}
                placeholder="Original Public Source URL (https://...)"
                className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg"
              />
            )}
            <div className="flex items-center gap-2">
              <span className="text-slate-500 shrink-0">Collected:</span>
              <input
                type="date"
                value={collectionDate}
                onChange={(e) => setCollectionDate(e.target.value)}
                className="flex-1 px-2.5 py-1 border border-slate-300 rounded-lg"
              />
            </div>
            <label className="flex items-start gap-2 text-[11px] text-slate-600">
              <input
                type="checkbox"
                checked={usagePermitted}
                onChange={(e) => setUsagePermitted(e.target.checked)}
                className="mt-0.5"
              />
              <span>
                Image usage rights confirmed (publicly accessible images are <strong>not</strong> assumed free to reuse)
              </span>
            </label>
          </div>

          <label className="flex items-start gap-2 text-xs text-slate-600 border-t border-slate-200 pt-3">
            <input
              type="checkbox"
              checked={allowDuplicate}
              onChange={(e) => setAllowDuplicate(e.target.checked)}
              className="mt-0.5"
            />
            Allow re-scanning an image already stored in an earlier inspection
          </label>

          <label className="flex items-start gap-2 text-xs font-semibold text-[#0F1E36] bg-[#FBF5E6] border border-[#C89B3C]/60 rounded-lg p-2.5">
            <input
              type="checkbox"
              checked={autoFullAnalyze}
              onChange={(e) => setAutoFullAnalyze(e.target.checked)}
              className="mt-0.5"
            />
            <span>Run Local OCR &amp; Legal Compliance Analysis automatically when clicking Analyze Product</span>
          </label>
        </div>

        {/* Right: Multi-Side Uploader & Previews */}
        <div className="lg:col-span-2 space-y-4">
          <div
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              void handleAddFiles(e.dataTransfer.files);
            }}
            onClick={() => fileInputRef.current?.click()}
            className="bg-white border-2 border-dashed border-[#1E3A5F]/40 hover:border-[#C89B3C] rounded-xl p-8 text-center cursor-pointer transition"
          >
            <UploadCloud className="w-10 h-10 text-[#C89B3C] mx-auto mb-2" />
            <p className="text-sm font-semibold text-[#0F1E36]">
              Click to browse or drag &amp; drop packaged product images
            </p>
            <p className="text-xs text-slate-500 mt-1">
              Supports JPG, JPEG, PNG, WEBP • Max 15 MB per image • Up to 6 sides (Front, Back, Left, Right, Top, Bottom)
            </p>
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
              className="hidden"
              onChange={(e) => {
                void handleAddFiles(e.target.files);
                e.target.value = '';
              }}
            />
            <input
              ref={replaceInputRef}
              type="file"
              accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
              className="hidden"
              onChange={(e) => {
                void handleReplaceFile(e.target.files);
                e.target.value = '';
              }}
            />
          </div>

          {/* Staged Preview Cards */}
          {staged.length > 0 && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {staged.map((item) => (
                <div key={item.localId} className="bg-white rounded-xl border border-slate-200 p-4 space-y-3 shadow-sm">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <FileImage className="w-4 h-4 text-[#C89B3C] shrink-0" />
                      <span className="text-xs font-semibold text-[#0F1E36] truncate">{item.file.name}</span>
                    </div>
                    <span className="text-[11px] font-mono text-slate-500 shrink-0">
                      {item.widthPx}×{item.heightPx} • {(item.file.size / 1024).toFixed(0)} KB
                    </span>
                  </div>

                  <img
                    src={item.previewUrl}
                    alt={item.file.name}
                    className="w-full h-44 object-contain rounded-lg bg-slate-100 border border-slate-200"
                  />

                  <div className="flex items-center gap-2">
                    <select
                      value={item.side}
                      onChange={(e) => {
                        const newSide = e.target.value as PackageSide;
                        setStaged((prev) =>
                          prev.map((s) => (s.localId === item.localId ? { ...s, side: newSide } : s)),
                        );
                      }}
                      className="flex-1 px-2.5 py-1.5 border border-slate-300 rounded-lg text-xs font-semibold bg-white text-[#0F1E36]"
                    >
                      {ALL_SIDES.map((s) => (
                        <option key={s.value} value={s.value}>
                          {s.label}
                        </option>
                      ))}
                    </select>

                    <button
                      type="button"
                      onClick={() =>
                        setStaged((prev) =>
                          prev.map((s) =>
                            s.localId === item.localId ? { ...s, cropEnabled: !s.cropEnabled } : s,
                          ),
                        )
                      }
                      className={`p-1.5 rounded-lg border text-xs cursor-pointer ${
                        item.cropEnabled
                          ? 'bg-[#FBF5E6] border-[#C89B3C] text-[#0F1E36]'
                          : 'border-slate-300 text-slate-600 hover:bg-slate-50'
                      }`}
                      title="Toggle manual crop coordinates"
                    >
                      <Crop className="w-4 h-4" />
                    </button>

                    <button
                      type="button"
                      onClick={() => {
                        setReplacingId(item.localId);
                        replaceInputRef.current?.click();
                      }}
                      className="p-1.5 rounded-lg border border-slate-300 text-slate-700 hover:bg-slate-50 cursor-pointer"
                      title="Replace image"
                    >
                      <RefreshCw className="w-4 h-4" />
                    </button>

                    <button
                      type="button"
                      onClick={() => handleRemove(item.localId)}
                      className="p-1.5 rounded-lg border border-red-200 text-red-700 hover:bg-red-50 cursor-pointer"
                      title="Remove image"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>

                  {item.cropEnabled && (
                    <div className="bg-slate-50 border border-slate-200 rounded-lg p-2.5 grid grid-cols-4 gap-2 text-[11px]">
                      {(['x', 'y', 'width', 'height'] as const).map((field) => (
                        <label key={field} className="block">
                          <span className="uppercase text-slate-500">{field}</span>
                          <input
                            type="number"
                            step="0.05"
                            min={field === 'width' || field === 'height' ? 0.1 : 0}
                            max={1}
                            value={item.crop[field]}
                            onChange={(e) => {
                              const val = Number(e.target.value);
                              setStaged((prev) =>
                                prev.map((s) =>
                                  s.localId === item.localId
                                    ? { ...s, crop: { ...s.crop, [field]: val } }
                                    : s,
                                ),
                              );
                            }}
                            className="w-full mt-0.5 px-1.5 py-1 border border-slate-300 rounded bg-white"
                          />
                        </label>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          {/* Upload Progress + Submit */}
          {uploading && (
            <div className="nv-card border-l-4 border-l-[#C89B3C] p-4 space-y-2">
              <div className="flex justify-between text-xs font-semibold text-[#0F1E36]">
                <span>{stageLabel || 'Processing product images...'}</span>
                <span>{progress}% upload</span>
              </div>
              <div className="w-full h-2.5 bg-slate-200 rounded-full overflow-hidden">
                <div
                  className="h-full bg-[#C89B3C] transition-all duration-150"
                  style={{ width: `${progress}%` }}
                />
              </div>
            </div>
          )}

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={uploading || staged.length === 0}
              className="flex items-center gap-2 px-6 py-2.5 rounded-lg bg-[#0F1E36] hover:bg-[#162B4D] text-white font-semibold text-sm border-b-2 border-[#C89B3C] disabled:opacity-50 transition cursor-pointer"
            >
              <ScanLine className="w-4 h-4 text-[#C89B3C]" />
              {uploading ? 'Analyzing Product...' : `Analyze Product (${staged.length} Side${staged.length === 1 ? '' : 's'})`}
            </button>
          </div>
        </div>
      </form>

      {/* Post-Scan Real Backend Output */}
      {result && (
        <div className="bg-white rounded-xl border-2 border-[#C89B3C] p-6 space-y-5 shadow-md">
          <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-4">
            <div>
              <div className="text-xs font-mono text-[#A87E25] font-bold">
                SCAN ID: {result.scan_id} • Snapshot: {result.rule_set_snapshot_id}
              </div>
              <h3 className="text-lg font-bold text-[#0F1E36] mt-0.5">
                {result.product_context.product_name} — Scan Persisted in MongoDB
              </h3>
            </div>
            <div className="flex items-center gap-3">
              <div className="text-right">
                <div className="text-[11px] uppercase text-slate-500 font-semibold">Overall Quality</div>
                <div className="text-xl font-bold text-[#0F1E36]">{result.overall_image_quality_score}/100</div>
              </div>
              <span
                className={`px-3 py-1 rounded-lg border text-xs font-bold ${
                  READABILITY_BADGE[result.overall_readability_status]
                }`}
              >
                {result.overall_readability_status}
              </span>
              {onOpenOcr && (
                <button
                  type="button"
                  onClick={() => onOpenOcr(result.scan_id)}
                  className="px-3.5 py-2 rounded-lg border border-[#0F1E36] text-[#0F1E36] hover:bg-slate-50 text-xs font-semibold cursor-pointer"
                >
                  {ocrSummary ? 'View OCR & Declarations →' : 'Run OCR & Extract →'}
                </button>
              )}
              {onOpenEvidence && (
                <button
                  type="button"
                  onClick={() => onOpenEvidence(result.scan_id)}
                  className="px-4 py-2 rounded-lg bg-[#0F1E36] hover:bg-[#162B4D] text-white text-xs font-semibold border-b-2 border-[#C89B3C] cursor-pointer"
                >
                  Open Compliance &amp; Evidence Viewer →
                </button>
              )}
            </div>
          </div>

          {evSummary && (
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 bg-[#F4F6F9] border border-slate-200 rounded-xl p-3.5 text-xs">
              <div className="bg-emerald-50 border border-emerald-200 rounded-lg px-3 py-2">
                <div className="text-emerald-700 font-semibold">PASS</div>
                <div className="text-lg font-bold text-emerald-900">{evSummary.summary.verified_count}</div>
              </div>
              <div className="bg-red-50 border border-red-200 rounded-lg px-3 py-2">
                <div className="text-red-700 font-semibold">POTENTIAL ISSUE</div>
                <div className="text-lg font-bold text-red-900">{evSummary.summary.potential_issue_count}</div>
              </div>
              <div className="bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
                <div className="text-amber-700 font-semibold">REVIEW REQUIRED</div>
                <div className="text-lg font-bold text-amber-900">{evSummary.summary.review_required_count}</div>
              </div>
              <div className="bg-purple-50 border border-purple-200 rounded-lg px-3 py-2">
                <div className="text-purple-700 font-semibold">NOT DETECTED</div>
                <div className="text-lg font-bold text-purple-900">{evSummary.summary.not_detected_count ?? 0}</div>
              </div>
              <div className="bg-slate-100 border border-slate-300 rounded-lg px-3 py-2">
                <div className="text-slate-700 font-semibold">NOT APPLICABLE</div>
                <div className="text-lg font-bold text-slate-900">{evSummary.summary.not_applicable_count ?? 0}</div>
              </div>
            </div>
          )}

          {result.duplicate_warnings.length > 0 && (
            <div className="bg-amber-50 border border-amber-300 rounded-lg p-3 text-xs text-amber-900 space-y-1">
              {result.duplicate_warnings.map((w, idx) => (
                <div key={idx} className="flex items-center gap-1.5">
                  <AlertTriangle className="w-4 h-4 shrink-0" /> {w}
                </div>
              ))}
            </div>
          )}

          <div className="space-y-4">
            {result.images.map((img) => (
              <div key={img.image_id} className="border border-slate-200 rounded-xl p-4 space-y-3 bg-slate-50/50">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="px-2.5 py-0.5 rounded bg-[#0F1E36] text-white text-xs font-bold uppercase">
                      {img.side}
                    </span>
                    <span className="text-sm font-semibold text-[#0F1E36]">{img.original_filename}</span>
                    <span className="text-xs font-mono text-slate-500">{img.image_id}</span>
                  </div>
                  <span
                    className={`px-2.5 py-0.5 rounded border text-xs font-bold ${
                      READABILITY_BADGE[img.quality.readability_status]
                    }`}
                  >
                    Quality {img.quality.quality_score}/100 ({img.quality.readability_status})
                  </span>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div>
                    <div className="text-[11px] font-semibold text-slate-600 mb-1">
                      Original Upload ({img.quality.original_width_px}×{img.quality.original_height_px}px)
                    </div>
                    <AuthenticatedImage
                      scanId={result.scan_id}
                      imageId={img.image_id}
                      variant="raw"
                      alt={`Original ${img.side}`}
                    />
                  </div>
                  <div>
                    <div className="text-[11px] font-semibold text-slate-600 mb-1">
                      OpenCV Preprocessed ({img.quality.processed_width_px}×{img.quality.processed_height_px}px)
                    </div>
                    <AuthenticatedImage
                      scanId={result.scan_id}
                      imageId={img.image_id}
                      variant="preprocessed"
                      alt={`Preprocessed ${img.side}`}
                    />
                  </div>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-2 text-xs bg-white border border-slate-200 rounded-lg p-3">
                  <div><span className="text-slate-500">Blur Var:</span> <strong>{img.quality.blur_score}</strong></div>
                  <div><span className="text-slate-500">Brightness:</span> <strong>{img.quality.brightness_mean}</strong></div>
                  <div><span className="text-slate-500">Contrast σ:</span> <strong>{img.quality.contrast_std}</strong></div>
                  <div><span className="text-slate-500">Glare:</span> <strong>{(img.quality.glare_ratio * 100).toFixed(1)}%</strong></div>
                  <div><span className="text-slate-500">Skew:</span> <strong>{img.quality.skew_angle_deg}°</strong></div>
                  <div><span className="text-slate-500">Perspective:</span> <strong>{img.quality.perspective_corrected ? 'Warped' : 'Flat/Orig'}</strong></div>
                </div>

                {img.quality.warnings.length > 0 ? (
                  <div className="bg-amber-50 border border-amber-200 rounded-lg p-2.5 text-xs text-amber-900 space-y-1">
                    {img.quality.warnings.map((w, i) => (
                      <div key={i} className="flex items-start gap-1.5">
                        <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                        <span>{w}</span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="flex items-center gap-1.5 text-xs text-emerald-800 bg-emerald-50 border border-emerald-200 rounded-lg p-2">
                    <CheckCircle2 className="w-4 h-4 shrink-0" />
                    No readability hazards detected on this surface.
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
