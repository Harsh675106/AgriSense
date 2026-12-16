/**
 * Saved analysis results, one entry per field and kind.
 *
 * A result is used only while it is fresh (24 hours) and was made with the field's current farm
 * information (crop, sowing date, irrigation). Older or mismatched results are dropped, so the
 * page never shows another field's result or one made before the farmer changed the farm details.
 */
const STORE_KEY = "agrisense_analysis_v2";
const MAX_AGE_MS = 24 * 60 * 60 * 1000;
const LEGACY_KEYS = ["agrisense_crop_result", "agrisense_moisture_result"];

type Kind = "crop" | "moisture";

interface Entry {
  result: any;
  cachedAt: string;
  farmVersion: string | null;
}

type Store = Record<string, Partial<Record<Kind, Entry>>>;

// Results saved by older versions of the app may belong to another field: remove them.
LEGACY_KEYS.forEach((key) => {
  try {
    localStorage.removeItem(key);
  } catch {
    /* storage unavailable */
  }
});

function readStore(): Store {
  try {
    const raw = localStorage.getItem(STORE_KEY);
    const parsed = raw ? JSON.parse(raw) : {};
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    localStorage.removeItem(STORE_KEY);
    return {};
  }
}

function writeStore(store: Store): void {
  try {
    localStorage.setItem(STORE_KEY, JSON.stringify(store));
  } catch {
    // Storage full: keep only this write's field
    const ids = Object.keys(store);
    const last = ids[ids.length - 1];
    try {
      localStorage.setItem(STORE_KEY, JSON.stringify(last ? { [last]: store[last] } : {}));
    } catch {
      /* give up silently; results are simply not saved */
    }
  }
}

/**
 * The farm details a result depends on. The crop result depends on the confirmed crop and sowing
 * date; the moisture and irrigation result also on the irrigation method and last irrigation.
 */
export function farmVersion(kind: Kind, field: any): string {
  const parts = [field?.confirmed_crop, field?.sowing_date];
  if (kind === "moisture") parts.push(field?.irrigation_method, field?.last_irrigation_date);
  return parts.map((v) => v ?? "").join("|");
}

function savedFieldVersion(kind: Kind, fieldId: string): string | null {
  try {
    const saved = JSON.parse(localStorage.getItem("agrisense_selected_field") || "null");
    if (saved?.field_id === fieldId) return farmVersion(kind, saved);
  } catch {
    /* ignore */
  }
  return null;
}

function readEntry(kind: Kind, fieldId: string, farmVersionArg?: string | null): Entry | null {
  const store = readStore();
  const entry = store[fieldId]?.[kind];
  if (!entry) return null;
  const version = farmVersionArg === undefined ? savedFieldVersion(kind, fieldId) : farmVersionArg;
  const expired = Date.now() - new Date(entry.cachedAt).getTime() > MAX_AGE_MS;
  // A version of null means the field's details are unknown here (another field is active): keep the entry
  if (expired || (version !== null && (entry.farmVersion ?? null) !== version)) {
    delete store[fieldId]![kind];
    if (!Object.keys(store[fieldId]!).length) delete store[fieldId];
    writeStore(store);
    return null;
  }
  return entry;
}

function writeEntry(kind: Kind, fieldId: string, result: any, farmVersion: string | null): void {
  const store = readStore();
  store[fieldId] = { ...(store[fieldId] || {}), [kind]: { result, cachedAt: new Date().toISOString(), farmVersion } };
  writeStore(store);
}

export function getCachedCropResult(fieldId: string, farmVersion?: string | null): any | null {
  return readEntry("crop", fieldId, farmVersion)?.result ?? null;
}

export function setCachedCropResult(fieldId: string, result: any, farmVersion: string | null): void {
  writeEntry("crop", fieldId, result, farmVersion);
}

export function getCachedMoistureResult(fieldId: string, farmVersion?: string | null): any | null {
  return readEntry("moisture", fieldId, farmVersion)?.result ?? null;
}

export function setCachedMoistureResult(fieldId: string, result: any, farmVersion: string | null): void {
  writeEntry("moisture", fieldId, result, farmVersion);
}

export function getCachedAt(kind: Kind, fieldId: string): string | null {
  return readEntry(kind, fieldId)?.cachedAt ?? null;
}

export function hasCachedCropResult(fieldId: string): boolean {
  return readEntry("crop", fieldId) !== null;
}

export function hasCachedMoistureResult(fieldId: string): boolean {
  return readEntry("moisture", fieldId) !== null;
}

export function clearAnalysisCacheForField(fieldId: string): void {
  const store = readStore();
  if (store[fieldId]) {
    delete store[fieldId];
    writeStore(store);
  }
}

export function clearAllAnalysisCache(): void {
  localStorage.removeItem(STORE_KEY);
}

// Analyses take a while. Runs in progress are shared per key so that leaving the page and
// coming back joins the running request instead of starting a second one.
const inflightRuns = new Map<string, Promise<unknown>>();

export function shareInflightRun<T>(key: string, start: () => Promise<T>): Promise<T> {
  const existing = inflightRuns.get(key) as Promise<T> | undefined;
  if (existing) return existing;
  const run = start().finally(() => inflightRuns.delete(key));
  inflightRuns.set(key, run);
  return run;
}
