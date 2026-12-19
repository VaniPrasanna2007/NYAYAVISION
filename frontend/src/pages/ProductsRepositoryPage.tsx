import React, { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, Eye, FileText, Package, Plus, Search, X } from 'lucide-react';
import { productsApi } from '../api/analyticsAndProductsApi';
import { inspectionsApi } from '../api/inspectionsApi';
import { ErrorBanner, PageHeader, StatusBadge } from '../components/ui/DesignPrimitives';
import type { ProductRecord } from '../types/product';
import type { UserPublic } from '../types/rule';
import { ACTIVE_FOOD_CATEGORIES, DEFAULT_FOOD_CATEGORY, getCategoryLabel } from '../utils/categories';
import { formatIstDate, formatIstDateTime } from '../utils/dateTime';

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
    category: DEFAULT_FOOD_CATEGORY,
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
      setNewProd({ product_name: '', brand: '', category: DEFAULT_FOOD_CATEGORY, manufacturer: '' });
      await load();
    } catch (err) {
      setModalError(err instanceof Error ? err.message : 'Failed to create product');
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="space-y-4 nv-fade-in">
      <PageHeader
        icon={<Package className="w-5 h-5" />}
        title={`Product Repository (${total})`}
        subtitle="Packaged products with linked inspection history and provenance."
        breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Product Repository' }]}
        actions={
          canCreateProduct ? (
            <button
              onClick={() => setShowCreate(true)}
              className="nv-btn-ice inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs font-bold cursor-pointer"
            >
              <Plus className="w-4 h-4" /> Register Product
            </button>
          ) : undefined
        }
      />

      {error && <ErrorBanner message={error} onRetry={() => void load()} />}

      <div className="nv-card p-3.5 grid grid-cols-1 md:grid-cols-3 gap-3">
        <div className="relative md:col-span-2">
          <Search className="w-4 h-4 text-[#172B49]/45 absolute left-3 top-2.5" />
          <input
            value={search}
            onChange={(e) => {
              setPage(1);
              setSearch(e.target.value);
            }}
            placeholder="Search by product name, brand, manufacturer, or Product ID..."
            className="nv-input w-full pl-9 pr-3 py-2 text-xs"
          />
        </div>
        <select
          aria-label="Filter products by category"
          value={category}
          onChange={(e) => {
            setPage(1);
            setCategory(e.target.value);
          }}
          className="nv-select px-3 py-2 text-xs"
        >
          <option value="">All Categories</option>
          {ACTIVE_FOOD_CATEGORIES.map((cat) => (
            <option key={cat.value} value={cat.value}>
              {cat.label}
            </option>
          ))}
        </select>
      </div>

      <div className="hidden lg:block nv-card overflow-x-auto">
        <table className="w-full text-left border-collapse text-sm">
          <thead>
            <tr className="nv-panel-header text-xs uppercase tracking-wider">
              <th className="py-3 px-4">Product</th>
              <th className="py-3 px-4">Product ID</th>
              <th className="py-3 px-4">Manufacturer</th>
              <th className="py-3 px-4">Inspections</th>
              <th className="py-3 px-4">Latest Status</th>
              <th className="py-3 px-4">Last Inspected</th>
              <th className="py-3 px-4">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#B9C9D9]/45">
            {loading ? (
              <tr><td colSpan={7} className="py-8 text-center text-[#172B49]/65 text-xs">Loading product repository...</td></tr>
            ) : items.length === 0 ? (
              <tr><td colSpan={7} className="py-8 text-center text-[#172B49]/65 text-xs">No products recorded yet.</td></tr>
            ) : (
              items.map((p) => {
                const firstImg = p.attached_images[0];
                const lastScanDate = p.scan_history[0]?.scanned_at;
                return (
                  <tr key={p.product_id} className="hover:bg-[#F2F5F8]/70 transition">
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-3">
                        <ProductRowThumbnail
                          scanId={firstImg?.scan_id}
                          imageId={firstImg?.image_id}
                          alt={p.product_name}
                        />
                        <div>
                          <div className="font-semibold text-[#101D35]">{p.product_name}</div>
                          <div className="text-xs text-[#172B49]/65">{p.brand || 'Unbranded'} • {getCategoryLabel(p.category)}</div>
                        </div>
                      </div>
                    </td>
                    <td className="py-3 px-4 font-mono text-xs font-bold text-[#101D35]">{p.product_id}</td>
                    <td className="py-3 px-4 text-xs text-[#172B49]">{p.manufacturer || 'DATA NOT AVAILABLE'}</td>
                    <td className="py-3 px-4 text-xs font-bold text-[#101D35]">{p.scan_count}</td>
                    <td className="py-3 px-4 text-xs">
                      {p.latest_inspection_status ? (
                        <StatusBadge status={p.latest_inspection_status} />
                      ) : (
                        <span className="text-[#172B49]/60">DATA NOT AVAILABLE</span>
                      )}
                    </td>
                    <td className="py-3 px-4 text-xs text-[#172B49]/75">
                      {lastScanDate ? formatIstDate(lastScanDate) : 'DATA NOT AVAILABLE'}
                    </td>
                    <td className="py-3 px-4">
                      <button
                        onClick={() => void openDetail(p)}
                        className="nv-btn-navy inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
                      >
                        <Eye className="w-3.5 h-3.5 text-[#8DBBE8]" /> Details
                      </button>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {/* Tablet & Mobile Product Card List */}
      <div className="lg:hidden space-y-3">
        {loading ? (
          <div className="nv-card p-6 text-center text-xs text-[#172B49]/65">Loading product repository...</div>
        ) : items.length === 0 ? (
          <div className="nv-card p-6 text-center text-xs text-[#172B49]/65">No products recorded yet.</div>
        ) : (
          items.map((p) => {
            const firstImg = p.attached_images[0];
            const lastScanDate = p.scan_history[0]?.scanned_at;
            return (
              <div key={p.product_id} className="nv-card p-4 space-y-2.5 text-xs">
                <div className="flex items-center justify-between gap-3">
                  <div className="flex items-center gap-3 min-w-0">
                    <ProductRowThumbnail
                      scanId={firstImg?.scan_id}
                      imageId={firstImg?.image_id}
                      alt={p.product_name}
                    />
                    <div className="min-w-0">
                      <div className="text-sm font-semibold text-[#101D35] truncate">{p.product_name}</div>
                      <div className="text-[#172B49]/65 truncate">{p.brand || 'Unbranded'} • {getCategoryLabel(p.category)}</div>
                    </div>
                  </div>
                  <button
                    onClick={() => void openDetail(p)}
                    className="nv-btn-navy inline-flex items-center gap-1 px-3 py-1.5 rounded-lg font-semibold shrink-0 cursor-pointer"
                  >
                    <Eye className="w-3.5 h-3.5 text-[#8DBBE8]" /> Details
                  </button>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-1 text-[11px] text-[#172B49]/75 pt-1 border-t border-[#B9C9D9]/40">
                  <div>ID: <strong className="font-mono text-[#101D35]">{p.product_id}</strong></div>
                  <div>Manufacturer: <strong>{p.manufacturer || 'DATA NOT AVAILABLE'}</strong></div>
                  <div className="flex items-center gap-1.5">Scans: <strong>{p.scan_count}</strong> {p.latest_inspection_status && <StatusBadge status={p.latest_inspection_status} />}</div>
                  <div>Last Inspected: {lastScanDate ? formatIstDate(lastScanDate) : 'DATA NOT AVAILABLE'}</div>
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* Pagination */}
      <div className="flex items-center justify-between text-xs text-[#172B49]/75">
        <span>Showing page {page} of {totalPages} ({total} products)</span>
        <div className="flex gap-2">
          <button
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
            className="nv-btn-secondary flex items-center gap-1 px-3 py-1.5 rounded-lg disabled:opacity-40 cursor-pointer"
          >
            <ChevronLeft className="w-3.5 h-3.5" /> Prev
          </button>
          <button
            disabled={page >= totalPages}
            onClick={() => setPage((p) => p + 1)}
            className="nv-btn-secondary flex items-center gap-1 px-3 py-1.5 rounded-lg disabled:opacity-40 cursor-pointer"
          >
            Next <ChevronRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Product Detail Modal */}
      {selected && (
        <div role="dialog" aria-modal="true" aria-label={`Product details for ${selected.product_name}`} className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl max-w-4xl w-full max-h-[90vh] overflow-y-auto shadow-2xl border border-[#8DBBE8]">
            <div className="bg-[#101D35] text-white px-6 py-4 flex justify-between items-center border-b-2 border-[#8DBBE8]">
              <div>
                <div className="text-xs font-mono text-[#8DBBE8]">{selected.product_id} • {getCategoryLabel(selected.category)}</div>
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

              <div className="bg-[#F2F5F8]/60 border border-[#8DBBE8]/40 rounded-xl p-3 grid grid-cols-1 sm:grid-cols-3 gap-2 text-[11px]">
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
                <h4 className="font-bold text-[#101D35] mb-2">Scan History &amp; Previous Inspection Results</h4>
                {selected.scan_history.length === 0 ? (
                  <p className="text-slate-500">No scans linked yet.</p>
                ) : (
                  <div className="space-y-2">
                    {selected.scan_history.map((h) => (
                      <div key={h.scan_id} className="border border-slate-200 rounded-lg p-3 flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <div className="font-mono font-bold text-[#101D35]">{h.inspection_id} ({h.scan_id})</div>
                          <div className="text-slate-500">{formatIstDateTime(h.scanned_at)} • Inspector: {h.inspector_email}</div>
                        </div>
                        <div className="flex items-center gap-3">
                          <span className="font-mono">
                            <strong className="text-emerald-700">{h.verified_count} Verified</strong> •{' '}
                            <strong className="text-red-700">{h.potential_issue_count} Issues</strong> •{' '}
                            <strong className="text-[#172B49]">{h.review_required_count} Review</strong>
                          </span>
                          <button
                            onClick={() => {
                              setSelected(null);
                              onOpenEvidence(h.scan_id);
                            }}
                            className="px-2.5 py-1 rounded bg-[#101D35] text-[#8DBBE8] font-semibold cursor-pointer"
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
                <h4 className="font-bold text-[#101D35] mb-2">Attached Package Images ({selected.attached_images.length})</h4>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  {selected.attached_images.map((im) => (
                    <div key={`${im.scan_id}_${im.image_id}`} className="border border-slate-200 rounded-lg p-2 space-y-1">
                      {thumbUrls[`${im.scan_id}_${im.image_id}`] && (
                        <img src={thumbUrls[`${im.scan_id}_${im.image_id}`]} alt={im.side} className="w-full h-24 object-contain bg-slate-50 rounded" />
                      )}
                      <div className="font-bold uppercase text-[10px] text-[#101D35]">{im.side}</div>
                      <div className="text-[10px] text-slate-500 truncate">{im.original_filename}</div>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <h4 className="font-bold text-[#101D35] mb-2 flex items-center gap-1.5">
                  <FileText className="w-4 h-4 text-[#8DBBE8]" /> Reports ({selected.reports.length})
                </h4>
                {selected.reports.length === 0 ? (
                  <p className="text-slate-500">No compliance reports generated for this product yet.</p>
                ) : (
                  selected.reports.map((r, i) => (
                    <div key={i} className="border border-slate-200 rounded p-2">
                      {r.report_type} — {r.inspection_id} ({formatIstDateTime(r.generated_at)})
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
          <div className="bg-white rounded-xl max-w-md w-full shadow-2xl border border-[#8DBBE8]">
            <div className="bg-[#101D35] text-white px-5 py-3.5 flex justify-between items-center border-b-2 border-[#8DBBE8]">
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
                aria-label="Product category"
                value={newProd.category}
                onChange={(e) => setNewProd({ ...newProd, category: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg bg-white"
              >
                {ACTIVE_FOOD_CATEGORIES.map((cat) => (
                  <option key={cat.value} value={cat.value}>
                    {cat.label}
                  </option>
                ))}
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
                className="w-full py-2 rounded-lg bg-[#101D35] text-white font-semibold border-b-2 border-[#8DBBE8] disabled:opacity-60 cursor-pointer"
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
