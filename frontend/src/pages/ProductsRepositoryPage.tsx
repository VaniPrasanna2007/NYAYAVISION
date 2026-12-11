import React, { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, Eye, FileText, Package, Plus, Search, X } from 'lucide-react';
import { productsApi } from '../api/analyticsAndProductsApi';
import { inspectionsApi } from '../api/inspectionsApi';
import type { ProductRecord } from '../types/product';
import type { UserPublic } from '../types/rule';

interface Props {
  user: UserPublic;
  onOpenEvidence: (scanId: string) => void;
}

const ProductRowThumbnail: React.FC<{ scanId?: string; imageId?: string; alt: string }> = ({
  scanId,
  imageId,
  alt,
}) => {
  const [src, setSrc] = useState<string | null>(null);

  useEffect(() => {
    if (!scanId || !imageId) return;
    let active = true;
    let objUrl: string | null = null;
    inspectionsApi
      .fetchImageBlobUrl(scanId, imageId, 'raw')
      .then((u) => {
        if (active) {
          objUrl = u;
          setSrc(u);
        } else {
          URL.revokeObjectURL(u);
        }
      })
      .catch(() => {
        if (active) setSrc(null);
      });
    return () => {
      active = false;
      if (objUrl) URL.revokeObjectURL(objUrl);
    };
  }, [scanId, imageId]);

  if (!src) {
    return (
      <div className="w-10 h-10 rounded-lg bg-slate-100 border border-slate-200 flex items-center justify-center shrink-0">
        <Package className="w-4 h-4 text-slate-400" />
      </div>
    );
  }
  return <img src={src} alt={alt} className="w-10 h-10 rounded-lg object-cover border border-slate-200 shrink-0" />;
};

export const ProductsRepositoryPage: React.FC<Props> = ({ user, onOpenEvidence }) => {
  const canCreateProduct = user.role === 'inspector' || user.role === 'reviewer' || user.role === 'admin';
  const [items, setItems] = useState<ProductRecord[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalError, setModalError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  const [selected, setSelected] = useState<ProductRecord | null>(null);
  const [thumbUrls, setThumbUrls] = useState<Record<string, string>>({});
  const [showCreate, setShowCreate] = useState(false);
  const [newProd, setNewProd] = useState({
    product_name: '',
    brand: '',
    category: 'retail_non_food',
    manufacturer: '',
  });

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await productsApi.list({ search, category, page, page_size: 10 });
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load products');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, [search, category, page]);

  const openDetail = async (p: ProductRecord) => {
    setSelected(p);
    const urls: Record<string, string> = {};
    for (const im of p.attached_images.slice(0, 8)) {
      try {
        urls[`${im.scan_id}_${im.image_id}`] = await inspectionsApi.fetchImageBlobUrl(
          im.scan_id,
          im.image_id,
          'raw',
        );
      } catch {
        // ignore missing deleted image
      }
    }
    setThumbUrls(urls);
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setModalError(null);
    setCreating(true);
    try {
      await productsApi.create({
        product_name: newProd.product_name,
        brand: newProd.brand || undefined,
        category: newProd.category,
        manufacturer: newProd.manufacturer || undefined,
      });
      setShowCreate(false);
      setNewProd({ product_name: '', brand: '', category: 'retail_non_food', manufacturer: '' });
      await load();
    } catch (err) {
      setModalError(err instanceof Error ? err.message : 'Failed to create product');
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="space-y-4 nv-fade-in">
      <div className="nv-card border-l-4 border-l-[#C89B3C] p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-bold text-[#0F1E36] flex items-center gap-2">
            <Package className="w-5 h-5 text-[#C89B3C]" />
            Product Repository ({total})
          </h2>
          <p className="text-xs text-slate-600">
            Cataloged packaged products with linked scan history, inspection results, attached images, and reports.
          </p>
        </div>
        {canCreateProduct && (
          <button
            onClick={() => setShowCreate(true)}
            className="flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#C89B3C] hover:bg-[#A87E25] text-[#0A1628] text-xs font-bold cursor-pointer"
          >
            <Plus className="w-4 h-4" /> Register Product
          </button>
        )}
      </div>

      {error && <div className="bg-red-50 border border-red-200 text-red-800 rounded-xl p-3 text-sm">{error}</div>}

      <div className="bg-white rounded-xl border border-slate-200 p-4 grid grid-cols-1 md:grid-cols-3 gap-3">
        <div className="relative md:col-span-2">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            value={search}
            onChange={(e) => {
              setPage(1);
              setSearch(e.target.value);
            }}
            placeholder="Search by product name, brand, manufacturer, or Product ID..."
            className="w-full pl-9 pr-3 py-2 border border-slate-300 rounded-lg text-sm"
          />
        </div>
        <select
          value={category}
          onChange={(e) => {
            setPage(1);
            setCategory(e.target.value);
          }}
          className="px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
        >
          <option value="">All Categories</option>
          <option value="retail_non_food">Retail Non-Food</option>
          <option value="retail_food">Retail Food / Beverage</option>
          <option value="cosmetics_toiletries">Cosmetics &amp; Toiletries</option>
          <option value="electronics">Electronics / Appliances</option>
          <option value="imported_retail">Imported Retail Package</option>
          <option value="medical_devices">Medical Devices</option>
        </select>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto shadow-sm">
        <table className="w-full text-left border-collapse text-sm">
          <thead>
            <tr className="bg-[#0F1E36] text-white text-xs uppercase tracking-wider">
              <th className="py-3 px-4">Product</th>
              <th className="py-3 px-4">Product ID</th>
              <th className="py-3 px-4">Manufacturer</th>
              <th className="py-3 px-4">Inspections</th>
              <th className="py-3 px-4">Latest Status</th>
              <th className="py-3 px-4">Last Inspected</th>
              <th className="py-3 px-4">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {loading ? (
              <tr><td colSpan={7} className="py-8 text-center text-slate-500">Loading product repository...</td></tr>
            ) : items.length === 0 ? (
              <tr><td colSpan={7} className="py-8 text-center text-slate-500">No products recorded yet.</td></tr>
            ) : (
              items.map((p) => {
                const firstImg = p.attached_images[0];
                const lastScanDate = p.scan_history[0]?.scanned_at;
                return (
                  <tr key={p.product_id} className="hover:bg-slate-50">
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-3">
                        <ProductRowThumbnail
                          scanId={firstImg?.scan_id}
                          imageId={firstImg?.image_id}
                          alt={p.product_name}
                        />
                        <div>
                          <div className="font-semibold text-[#0F1E36]">{p.product_name}</div>
                          <div className="text-xs text-slate-500">{p.brand || 'Unbranded'} • {p.category}</div>
                        </div>
                      </div>
                    </td>
                    <td className="py-3 px-4 font-mono text-xs font-bold text-[#0F1E36]">{p.product_id}</td>
                    <td className="py-3 px-4 text-xs text-slate-700">{p.manufacturer || 'DATA NOT AVAILABLE'}</td>
                    <td className="py-3 px-4 text-xs font-bold">{p.scan_count}</td>
                    <td className="py-3 px-4 text-xs">
                      {p.latest_inspection_status ? (
                        <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-300 font-semibold">
                          {p.latest_inspection_status}
                        </span>
                      ) : (
                        'DATA NOT AVAILABLE'
                      )}
                    </td>
                    <td className="py-3 px-4 text-xs text-slate-600">
                      {lastScanDate ? new Date(lastScanDate).toLocaleDateString() : 'DATA NOT AVAILABLE'}
                    </td>
                    <td className="py-3 px-4">
                      <button
                        onClick={() => void openDetail(p)}
                        className="flex items-center gap-1 px-3 py-1 rounded bg-[#0F1E36] text-white text-xs cursor-pointer"
                      >
                        <Eye className="w-3.5 h-3.5 text-[#C89B3C]" /> Details
                      </button>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      <div className="flex items-center justify-between text-xs text-slate-600">
        <span>Showing page {page} of {totalPages} ({total} products)</span>
        <div className="flex gap-2">
          <button
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
            className="flex items-center gap-1 px-3 py-1.5 rounded border border-slate-300 bg-white disabled:opacity-40 cursor-pointer"
          >
            <ChevronLeft className="w-3.5 h-3.5" /> Prev
          </button>
          <button
            disabled={page >= totalPages}
            onClick={() => setPage((p) => p + 1)}
            className="flex items-center gap-1 px-3 py-1.5 rounded border border-slate-300 bg-white disabled:opacity-40 cursor-pointer"
          >
            Next <ChevronRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Product Detail Modal */}
      {selected && (
        <div role="dialog" aria-modal="true" aria-label={`Product details for ${selected.product_name}`} className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl max-w-4xl w-full max-h-[90vh] overflow-y-auto shadow-2xl border border-[#C89B3C]">
            <div className="bg-[#0F1E36] text-white px-6 py-4 flex justify-between items-center border-b-2 border-[#C89B3C]">
              <div>
                <div className="text-xs font-mono text-[#DDB75F]">{selected.product_id} • {selected.category}</div>
                <h3 className="font-bold text-base">{selected.product_name} {selected.brand ? `(${selected.brand})` : ''}</h3>
              </div>
              <button type="button" aria-label="Close product details modal" onClick={() => setSelected(null)} className="cursor-pointer"><X className="w-5 h-5" /></button>
            </div>
            <div className="p-6 space-y-5 text-xs">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 bg-slate-50 border border-slate-200 rounded-xl p-3">
                <div><span className="text-slate-500">Manufacturer:</span><div className="font-bold">{selected.manufacturer || 'DATA NOT AVAILABLE'}</div></div>
                <div><span className="text-slate-500">Total Scans:</span><div className="font-bold">{selected.scan_count}</div></div>
                <div><span className="text-slate-500">Latest Inspection:</span><div className="font-mono font-bold">{selected.latest_inspection_id || 'DATA NOT AVAILABLE'}</div></div>
                <div><span className="text-slate-500">Status:</span><div className="font-bold">{selected.latest_inspection_status || 'DATA NOT AVAILABLE'}</div></div>
              </div>

              <div className="bg-[#FBF5E6]/60 border border-[#C89B3C]/40 rounded-xl p-3 grid grid-cols-1 sm:grid-cols-3 gap-2 text-[11px]">
                <div><span className="text-slate-500">Image Source:</span> <strong>{selected.provenance?.image_source_type || 'DATA NOT AVAILABLE'}</strong></div>
                <div><span className="text-slate-500">Owner:</span> <strong>{selected.provenance?.image_owner || 'DATA NOT AVAILABLE'}</strong></div>
                <div><span className="text-slate-500">Collected:</span> <strong>{selected.provenance?.collection_date || 'DATA NOT AVAILABLE'}</strong></div>
                <div className="sm:col-span-2 truncate"><span className="text-slate-500">Source URL:</span> <strong>{selected.provenance?.source_url || 'DATA NOT AVAILABLE'}</strong></div>
                <div>
                  <span className="text-slate-500">Usage Permitted:</span>{' '}
                  <strong>
                    {selected.provenance?.usage_permitted === true
                      ? 'Yes'
                      : selected.provenance?.usage_permitted === false
                      ? 'No / Unconfirmed'
                      : 'DATA NOT AVAILABLE'}
                  </strong>
                </div>
              </div>

              <div>
                <h4 className="font-bold text-[#0F1E36] mb-2">Scan History &amp; Previous Inspection Results</h4>
                {selected.scan_history.length === 0 ? (
                  <p className="text-slate-500">No scans linked yet.</p>
                ) : (
                  <div className="space-y-2">
                    {selected.scan_history.map((h) => (
                      <div key={h.scan_id} className="border border-slate-200 rounded-lg p-3 flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <div className="font-mono font-bold text-[#0F1E36]">{h.inspection_id} ({h.scan_id})</div>
                          <div className="text-slate-500">{new Date(h.scanned_at).toLocaleString()} • Inspector: {h.inspector_email}</div>
                        </div>
                        <div className="flex items-center gap-3">
                          <span className="font-mono">
                            <strong className="text-emerald-700">{h.verified_count} Verified</strong> •{' '}
                            <strong className="text-red-700">{h.potential_issue_count} Issues</strong> •{' '}
                            <strong className="text-amber-700">{h.review_required_count} Review</strong>
                          </span>
                          <button
                            onClick={() => {
                              setSelected(null);
                              onOpenEvidence(h.scan_id);
                            }}
                            className="px-2.5 py-1 rounded bg-[#0F1E36] text-[#DDB75F] font-semibold cursor-pointer"
                          >
                            Open Evidence
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div>
                <h4 className="font-bold text-[#0F1E36] mb-2">Attached Package Images ({selected.attached_images.length})</h4>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  {selected.attached_images.map((im) => (
                    <div key={`${im.scan_id}_${im.image_id}`} className="border border-slate-200 rounded-lg p-2 space-y-1">
                      {thumbUrls[`${im.scan_id}_${im.image_id}`] && (
                        <img src={thumbUrls[`${im.scan_id}_${im.image_id}`]} alt={im.side} className="w-full h-24 object-contain bg-slate-50 rounded" />
                      )}
                      <div className="font-bold uppercase text-[10px] text-[#0F1E36]">{im.side}</div>
                      <div className="text-[10px] text-slate-500 truncate">{im.original_filename}</div>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <h4 className="font-bold text-[#0F1E36] mb-2 flex items-center gap-1.5">
                  <FileText className="w-4 h-4 text-[#C89B3C]" /> Reports ({selected.reports.length})
                </h4>
                {selected.reports.length === 0 ? (
                  <p className="text-slate-500">No compliance reports generated for this product yet.</p>
                ) : (
                  selected.reports.map((r, i) => (
                    <div key={i} className="border border-slate-200 rounded p-2">
                      {r.report_type} — {r.inspection_id} ({new Date(r.generated_at).toLocaleString()})
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Create Product Modal */}
      {showCreate && (
        <div role="dialog" aria-modal="true" aria-label="Register Product SKU" className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl max-w-md w-full shadow-2xl border border-[#C89B3C]">
            <div className="bg-[#0F1E36] text-white px-5 py-3.5 flex justify-between items-center border-b-2 border-[#C89B3C]">
              <h3 className="font-bold text-sm">Register Product SKU</h3>
              <button type="button" aria-label="Close register product modal" onClick={() => setShowCreate(false)} className="cursor-pointer"><X className="w-4 h-4" /></button>
            </div>
            <form onSubmit={handleCreate} className="p-5 space-y-3 text-sm">
              {modalError && <div className="bg-red-50 border border-red-200 text-red-800 rounded-lg p-2.5 text-xs">{modalError}</div>}
              <input
                required
                placeholder="Product Name *"
                value={newProd.product_name}
                onChange={(e) => setNewProd({ ...newProd, product_name: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg"
              />
              <input
                placeholder="Brand"
                value={newProd.brand}
                onChange={(e) => setNewProd({ ...newProd, brand: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg"
              />
              <select
                value={newProd.category}
                onChange={(e) => setNewProd({ ...newProd, category: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg bg-white"
              >
                <option value="retail_non_food">Retail Non-Food</option>
                <option value="retail_food">Retail Food / Beverage</option>
                <option value="cosmetics_toiletries">Cosmetics &amp; Toiletries</option>
                <option value="electronics">Electronics / Appliances</option>
                <option value="imported_retail">Imported Retail Package</option>
                <option value="medical_devices">Medical Devices</option>
              </select>
              <input
                placeholder="Manufacturer Name"
                value={newProd.manufacturer}
                onChange={(e) => setNewProd({ ...newProd, manufacturer: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg"
              />
              <button
                type="submit"
                disabled={creating}
                className="w-full py-2 rounded-lg bg-[#0F1E36] text-white font-semibold border-b-2 border-[#C89B3C] disabled:opacity-60 cursor-pointer"
              >
                {creating ? 'Saving Product...' : 'Save Product Record'}
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
