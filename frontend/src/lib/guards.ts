/** Small checks for data that comes from outside: the backend and the browser's storage. */
export const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v)
export const isCount = (v: unknown): v is number => Number.isInteger(v) && (v as number) >= 0
