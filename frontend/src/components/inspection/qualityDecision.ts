export type Decision = { status: string; reason?: string; side: string; image_id: string }

export function ready(decision: Decision, side: string) {
  return decision.status === 'READY' && decision.side === side && !!decision.image_id
}
