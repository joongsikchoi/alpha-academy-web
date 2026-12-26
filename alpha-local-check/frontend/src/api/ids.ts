// 페르소나 id는 백엔드 id로 통일한다. 예전 링크(#.../warren-buffett)만 여기서 변환.
export type PersonaId = 'buffett' | 'dalio' | 'wood' | 'burry' | 'dennis' | 'asness';
export const PERSONA_IDS: PersonaId[] = ['buffett', 'dalio', 'wood', 'burry', 'dennis', 'asness'];
const LEGACY: Record<string, PersonaId> = {
  'warren-buffett': 'buffett', 'ray-dalio': 'dalio', 'cathie-wood': 'wood',
  'michael-burry': 'burry', 'richard-dennis': 'dennis', 'cliff-asness': 'asness',
};
/** 백엔드 id → 팀원 화면 id(warren-buffett 등) */
export function toUiPersonaId(id: string): string {
  return Object.entries(LEGACY).find(([, v]) => v === id)?.[0] ?? id;
}
export function toPersonaId(id: string): PersonaId | null {
  if ((PERSONA_IDS as string[]).includes(id)) return id as PersonaId;
  return LEGACY[id] ?? null;
}
