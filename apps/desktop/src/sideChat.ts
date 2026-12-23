/** Pure helpers for the side-chat streaming bubble (unit-testable without React). */
export const TERMINAL_STATUSES = ['completed', 'error', 'aborted', 'timeout']

export type SideEvent = { type?: string; data?: { text?: string } }

export function sideEventText(events: SideEvent[] | undefined | null): { text: string; reasoning: string } {
  let text = ''
  let reasoning = ''
  for (const event of events || []) {
    if (event?.type === 'assistant_delta') text += event.data?.text || ''
    if (event?.type === 'reasoning_delta') reasoning += event.data?.text || ''
  }
  return { text, reasoning }
}

export function isTerminalStatus(status: unknown): boolean {
  return TERMINAL_STATUSES.includes(String(status || ''))
}

export function sideReplyText(snapshot: any): string {
  const reply = typeof snapshot?.reply === 'string' ? snapshot.reply : ''
  if (reply) return reply
  return sideEventText(snapshot?.events).text
}

export function sideDeltaText(snapshot: any): { text: string; reasoning: string } {
  const delta = sideEventText(snapshot?.events)
  const reply = typeof snapshot?.reply === 'string' ? snapshot.reply : ''
  return { text: delta.text || reply, reasoning: delta.reasoning }
}
