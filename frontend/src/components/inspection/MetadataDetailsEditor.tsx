import React, { useState } from 'react';
import { CheckCircle2, Save } from 'lucide-react';
import { inspectionsApi } from '../../api/inspectionsApi';
import type { CalibrationInput, ImageProvenance, ImageSourceType, ProductContextInput } from '../../types/inspection';
import {
  ACTIVE_FOOD_CATEGORIES,
  DEFAULT_FOOD_CATEGORY,
  getCategoryLabel,
  isActiveFoodCategory,
} from '../../utils/categories';

interface Props {
  scanId: string;
  productContext: ProductContextInput;
  calibration: CalibrationInput;
  provenance?: ImageProvenance | null;
  canEdit: boolean;
  onUpdated: () => Promise<void> | void;
}

export const MetadataDetailsEditor: React.FC<Props> = ({
  scanId,
  productContext,
  calibration,
  provenance,
  canEdit,
  onUpdated,
}) => {
  const [name, setName] = useState(productContext.product_name || '');
  const [brand, setBrand] = useState(productContext.brand || '');
  const [category, setCategory] = useState(productContext.category || DEFAULT_FOOD_CATEGORY);
  const [packageType, setPackageType] = useState(productContext.package_type || '');
  const [manufacturerOrPacker, setManufacturerOrPacker] = useState(productContext.manufacturer_or_packer || '');
  const [batchLotNumber, setBatchLotNumber] = useState(productContext.batch_lot_number || '');
  const [countryOfOrigin, setCountryOfOrigin] = useState(productContext.country_of_origin || '');
  const [isImported, setIsImported] = useState(Boolean(productContext.is_imported));
  const [isFood, setIsFood] = useState(Boolean(productContext.is_food));
  const [isEcommerce, setIsEcommerce] = useState(Boolean(productContext.is_ecommerce));
  const [isSmallPack, setIsSmallPack] = useState(Boolean(productContext.is_small_pack));
  const [isPanMasala, setIsPanMasala] = useState(Boolean(productContext.is_pan_masala));

  const [calMode, setCalMode] = useState<'none' | 'pdp_dimensions' | 'dpi'>(calibration.mode || 'none');
  const [pdpW, setPdpW] = useState(calibration.pdp_width_cm ? String(calibration.pdp_width_cm) : '');
  const [pdpH, setPdpH] = useState(calibration.pdp_height_cm ? String(calibration.pdp_height_cm) : '');
  const [dpi, setDpi] = useState(calibration.dpi ? String(calibration.dpi) : '');

  const [srcType, setSrcType] = useState<ImageSourceType>(provenance?.image_source_type || 'mobile_camera');
  const [owner, setOwner] = useState(provenance?.image_owner || '');
  const [srcUrl, setSrcUrl] = useState(provenance?.source_url || '');
  const [colDate, setColDate] = useState(provenance?.collection_date || '');
  const [usagePerm, setUsagePerm] = useState<boolean>(Boolean(provenance?.usage_permitted));

  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setMsg(null);
    setErr(null);
    try {
      await inspectionsApi.updateMetadata(scanId, {
        product_context: {
          product_name: name.trim() || undefined,
          brand: brand.trim() || undefined,
          category,
          package_type: packageType.trim() || undefined,
          manufacturer_or_packer: manufacturerOrPacker.trim() || undefined,
          batch_lot_number: batchLotNumber.trim() || undefined,
          country_of_origin: countryOfOrigin.trim() || undefined,
          is_imported: isImported,
          is_food: isFood,
          is_ecommerce: isEcommerce,
          is_small_pack: isSmallPack,
          is_pan_masala: isPanMasala,
        },
        calibration: {
          mode: calMode,
          pdp_width_cm: calMode === 'pdp_dimensions' && pdpW ? Number(pdpW) : undefined,
          pdp_height_cm: calMode === 'pdp_dimensions' && pdpH ? Number(pdpH) : undefined,
          dpi: calMode === 'dpi' && dpi ? Number(dpi) : undefined,
        },
        provenance: {
          image_source_type: srcType,
          image_owner: owner.trim() || undefined,
          source_url: srcUrl.trim() || undefined,
          collection_date: colDate || undefined,
          usage_permitted: usagePerm,
          manually_verified: Boolean(provenance?.manually_verified),
        },
      });
      await onUpdated();
      setMsg('Inspection details saved. Click Re-Evaluate Rules if scope or calibration changed.');
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : 'Failed to update inspection details');
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={handleSave} className="border border-slate-200 rounded-xl p-3.5 bg-slate-50/70 space-y-3 text-xs">
      <div className="font-bold text-[#101D35]">Optional Inspection Scope, Calibration &amp; Provenance</div>

      {msg && (
        <div className="bg-emerald-50 border border-emerald-200 text-emerald-900 rounded p-2 flex items-center gap-1.5 text-[11px]">
          <CheckCircle2 className="w-3.5 h-3.5 shrink-0" /> {msg}
        </div>
      )}
      {err && <div className="bg-red-50 border border-red-200 text-red-800 rounded p-2 text-[11px]">{err}</div>}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
        <input
          disabled={!canEdit}
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Product / Commodity Name"
          className="px-2.5 py-1.5 border border-slate-300 rounded bg-white"
        />
        <input
          disabled={!canEdit}
          value={brand}
          onChange={(e) => setBrand(e.target.value)}
          placeholder="Brand (optional)"
          className="px-2.5 py-1.5 border border-slate-300 rounded bg-white"
        />
        <select
          aria-label="Category of Commodity"
          disabled={!canEdit}
          value={category}
          onChange={(e) => {
            const nextCat = e.target.value;
            setCategory(nextCat);
            if (isActiveFoodCategory(nextCat)) {
              setIsFood(true);
            }
          }}
          className="px-2.5 py-1.5 border border-slate-300 rounded bg-white"
        >
          {!isActiveFoodCategory(category) && category && (
            <option value={category} disabled>
              {getCategoryLabel(category)}
            </option>
          )}
          {ACTIVE_FOOD_CATEGORIES.map((cat) => (
            <option key={cat.value} value={cat.value}>
              {cat.label}
            </option>
          ))}
        </select>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
        <input
          disabled={!canEdit}
          value={packageType}
          onChange={(e) => setPackageType(e.target.value)}
          placeholder="Package Type (Pouch, Box...)"
          className="px-2.5 py-1.5 border border-slate-300 rounded bg-white"
        />
        <input
          disabled={!canEdit}
          value={manufacturerOrPacker}
          onChange={(e) => setManufacturerOrPacker(e.target.value)}
          placeholder="Manufacturer / Packer"
          className="px-2.5 py-1.5 border border-slate-300 rounded bg-white"
        />
        <input
          disabled={!canEdit}
          value={batchLotNumber}
          onChange={(e) => setBatchLotNumber(e.target.value)}
          placeholder="Batch / Lot No."
          className="px-2.5 py-1.5 border border-slate-300 rounded bg-white"
        />
        <input
          disabled={!canEdit}
          value={countryOfOrigin}
          onChange={(e) => setCountryOfOrigin(e.target.value)}
          placeholder="Country of Origin"
          className="px-2.5 py-1.5 border border-slate-300 rounded bg-white"
        />
      </div>

      <div className="flex flex-wrap gap-x-4 gap-y-1.5">
        {[
          { label: 'Imported', val: isImported, set: setIsImported },
          { label: 'Food Article', val: isFood, set: setIsFood },
          { label: 'E-Commerce', val: isEcommerce, set: setIsEcommerce },
          { label: 'Small Pack <=10g/ml', val: isSmallPack, set: setIsSmallPack },
          { label: 'Pan Masala', val: isPanMasala, set: setIsPanMasala },
        ].map((f) => (
          <label key={f.label} className="flex items-center gap-1.5 text-slate-700">
            <input type="checkbox" disabled={!canEdit} checked={f.val} onChange={(e) => f.set(e.target.checked)} />
            {f.label}
          </label>
        ))}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
        <select
          disabled={!canEdit}
          value={calMode}
          onChange={(e) => setCalMode(e.target.value as 'none' | 'pdp_dimensions' | 'dpi')}
          className="px-2.5 py-1.5 border border-slate-300 rounded bg-white"
        >
          <option value="none">Uncalibrated (Pixels)</option>
          <option value="pdp_dimensions">PDP Dimensions (cm)</option>
          <option value="dpi">Scanner DPI</option>
        </select>
        {calMode === 'pdp_dimensions' && (
          <>
            <input
              type="number"
              step="0.1"
              disabled={!canEdit}
              value={pdpW}
              onChange={(e) => setPdpW(e.target.value)}
              placeholder="PDP Width (cm)"
              className="px-2.5 py-1.5 border border-slate-300 rounded bg-white"
            />
            <input
              type="number"
              step="0.1"
              disabled={!canEdit}
              value={pdpH}
              onChange={(e) => setPdpH(e.target.value)}
              placeholder="PDP Height (cm)"
              className="px-2.5 py-1.5 border border-slate-300 rounded bg-white"
            />
          </>
        )}
        {calMode === 'dpi' && (
          <input
            type="number"
            disabled={!canEdit}
            value={dpi}
            onChange={(e) => setDpi(e.target.value)}
            placeholder="Scanner DPI (e.g. 300)"
            className="px-2.5 py-1.5 border border-slate-300 rounded bg-white"
          />
        )}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
        <select
          disabled={!canEdit}
          value={srcType}
          onChange={(e) => setSrcType(e.target.value as ImageSourceType)}
          className="px-2.5 py-1.5 border border-slate-300 rounded bg-white"
        >
          <option value="mobile_camera">Mobile Camera Photo</option>
          <option value="physical_scan">Physical Studio Scan</option>
          <option value="public_web_url">Public Web URL</option>
          <option value="user_upload">User Upload</option>
        </select>
        <input
          disabled={!canEdit}
          value={owner}
          onChange={(e) => setOwner(e.target.value)}
          placeholder="Photographer / Image Owner"
          className="px-2.5 py-1.5 border border-slate-300 rounded bg-white"
        />
        <input
          type="date"
          disabled={!canEdit}
          value={colDate}
          onChange={(e) => setColDate(e.target.value)}
          className="px-2.5 py-1.5 border border-slate-300 rounded bg-white"
        />
      </div>

      {srcType === 'public_web_url' && (
        <input
          disabled={!canEdit}
          value={srcUrl}
          onChange={(e) => setSrcUrl(e.target.value)}
          placeholder="Original Source URL"
          className="w-full px-2.5 py-1.5 border border-slate-300 rounded bg-white"
        />
      )}

      <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
        <label className="flex items-center gap-1.5 text-[11px] text-slate-600">
          <input type="checkbox" disabled={!canEdit} checked={usagePerm} onChange={(e) => setUsagePerm(e.target.checked)} />
          Image usage rights confirmed
        </label>
        {canEdit && (
          <button
            type="submit"
            disabled={saving}
            className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[#101D35] text-white font-semibold border-b-2 border-[#8DBBE8] disabled:opacity-50 cursor-pointer"
          >
            <Save className="w-3.5 h-3.5 text-[#8DBBE8]" />
            {saving ? 'Saving...' : 'Save Inspection Details'}
          </button>
        )}
      </div>
    </form>
  );
};
