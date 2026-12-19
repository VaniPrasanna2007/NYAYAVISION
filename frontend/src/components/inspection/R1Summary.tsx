import { useEffect, useState } from 'react'
import { request } from '../../api/client'

type Counts = { total: number; correct: number; incorrect: number; missed: number; accuracy: number | null }
type Summary = Counts & {
  photos: number; verified_photos: number; products: number; independent: number; incomplete: number
  status: string; dataset: string; fields: Record<string, Counts>; languages: Record<string, Counts>
  excluded: Record<string, number>
}
const score = (r: Counts) => r.total ? `${r.accuracy}% (${r.correct}/${r.total})` : 'NOT VERIFIED'
const help = 'OCR confidence estimates recognition reliability on this inspection. R1 compares extracted values with reference annotations across the evaluation dataset.'

export function R1Summary() {
  const [data, setData] = useState<Summary>()
  useEffect(() => {
    let active = true
    request<Summary>('/inspections/r1-summary').then(d => { if (active && d.fields) setData(d) }).catch(() => {})
    return () => { active = false }
  }, [])
  return <details className="rounded-lg border border-slate-300 bg-slate-50 text-xs text-slate-800">
    <summary className="cursor-pointer p-2.5" title={help}>
      <span className="font-bold tracking-wide">R1 FIELD-LEVEL ACCURACY</span>
      {data ? <>
        <strong className="ml-2 tabular-nums">{score(data)}</strong>
        <span className="ml-2">{data.photos}/50 photos</span>
        <span className={`ml-2 font-bold ${data.status === 'PASS' ? 'text-emerald-800' : 'text-amber-800'}`}>Phase 2 ? {data.status}</span>
        <span className="mt-1 block text-slate-600">Evaluation dataset ? {data.independent}/{data.total} checks independently verified ? target ?85%</span>
      </> : ' ? NOT VERIFIED'}
    </summary>
    <div className="max-h-72 space-y-2 overflow-y-auto border-t border-slate-200 p-3">
      <p>{help}</p>
      {data && <>
        <p>Dataset {data.dataset} ? {data.photos} unique originals ? {data.verified_photos} verified photos ? {data.products} products</p>
        <p>{data.correct} correct ? {data.incorrect} incorrect ? {data.missed} missed ? {data.incomplete} unlabelled fields</p>
        <p>{Object.entries(data.excluded).map(([k,n]) => k.replace(/_/g,' ')+' '+n).join(' ? ')}</p>
        {[data.fields, data.languages].map((group, i) => <table key={i} className="w-full tabular-nums">
          <caption className="text-left font-bold">{i ? 'Verified language checks' : 'Reference checks by field'}</caption>
          <tbody>{Object.entries(group).map(([name,row]) => <tr key={name} className="border-t border-slate-200">
            <th className="py-1 text-left font-normal capitalize">{name.replace(/_/g,' ')}</th><td className="text-right">{score(row)}</td>
          </tr>)}</tbody>
        </table>)}
      </>}
    </div>
  </details>
}
