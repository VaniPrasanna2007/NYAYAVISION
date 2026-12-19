import { useState } from 'react'
import { createPortal } from 'react-dom'
import { request } from '../../api/client'
import { ready, type Decision } from './qualityDecision'

type Attempt = { label: string; reason: string; retry: (file: File) => void }

export function useQualityGate(onError: (message: string) => void) {
  const [queue, setQueue] = useState<Attempt[]>([])
  const [pending, setPending] = useState(0)
  const active = queue[0]
  const dismiss = () => setQueue(q => q.slice(1))
  async function check(file: File, side: string, product: string, retry: Attempt['retry']) {
    setPending(n => n + 1)
    try {
      if (!file.size || file.size > 15 * 1024 * 1024) throw new Error('Select a nonempty image up to 15 MB.')
      const form = new FormData()
      form.append('file', file)
      form.append('side', side)
      const result = await request<Decision>('/inspections/quality', { method: 'POST', body: form })
      if (ready(result, side)) return true
      if (result.status !== 'RETAKE_REQUIRED') throw new Error('Quality check unavailable. Try again.')
      setQueue(q => [...q, { label: [product, side.toUpperCase(), file.name].filter(Boolean).join(' ? '),
        reason: result.reason || 'Label detail is insufficient.', retry }])
    } catch (e) {
      onError(e instanceof Error ? e.message : 'Cannot check this image.')
    } finally { setPending(n => n - 1) }
    return false
  }
  const modal = active ? createPortal(
    <dialog open aria-modal="true" aria-labelledby="retake-title" onKeyDown={e => { if (e.key === 'Escape') dismiss() }}
      className="fixed inset-0 z-[99999] m-0 grid h-dvh max-h-none w-screen max-w-none place-items-center overflow-auto bg-slate-950/65 p-4">
      <section className="max-w-lg rounded-2xl bg-white p-6 text-sm text-slate-800 shadow-xl">
        <p className="break-all text-xs font-semibold text-amber-800">{active.label}</p>
        <h2 id="retake-title" className="my-3 text-xl font-bold">Image Quality Check ? Retake Required</h2>
        <p className="mb-3 rounded-lg bg-amber-50 p-3 font-medium">{active.reason}</p>
        <p>The uploaded image is blurry or unclear. Please capture the package again with better focus and sufficient lighting to ensure accurate text extraction.</p>
        <ul className="my-4 list-disc space-y-1 pl-5">
          <li>Hold the camera steady.</li><li>Focus clearly on the package text.</li>
          <li>Ensure sufficient lighting.</li><li>Keep the package straight.</li>
          <li>Capture the complete label without cutting off important information.</li>
        </ul>
        <div className="flex flex-wrap gap-3">
          <button type="button" autoFocus className="rounded-lg bg-slate-900 px-4 py-2 font-bold text-white" onClick={() => {
            const input = document.createElement('input')
            input.type = 'file'
            input.accept = 'image/jpeg,image/png,image/webp'
            input.onchange = () => { const f = input.files?.[0]; if (f) { dismiss(); active.retry(f) } }
            input.click()
          }}>Retake / Upload Again</button>
          <button type="button" className="text-red-700" onClick={dismiss}>Remove Image</button>
          <button type="button" onClick={dismiss}>Cancel</button>
        </div>
        <p className="mt-3 text-xs text-slate-500">This image was excluded. You can continue with the other readable sides.</p>
      </section>
    </dialog>, document.body) : pending ? <p role="status" className="text-sm text-slate-700">Checking label quality?</p> : null
  return { check, modal, pending }
}
