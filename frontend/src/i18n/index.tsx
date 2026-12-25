import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { en, type Messages, type MessageKey } from "./en";
import { hi } from "./hi";
import { ta } from "./ta";
import type { Language } from "../api/types";

export type { MessageKey } from "./en";

const MESSAGES: Record<Language, Messages> = { en, hi, ta };

interface I18nValue {
  lang: Language;
  setLang: (lang: Language) => void;
  t: (key: MessageKey, vars?: Record<string, string | number>) => string;
}

const I18nContext = createContext<I18nValue | null>(null);

/** True when a string is a known message key, such as a `monitor.*` key from the API. */
export function isMessageKey(value: string): value is MessageKey {
  return Object.prototype.hasOwnProperty.call(en, value);
}

function format(template: string, vars?: Record<string, string | number>): string {
  if (!vars) return template;
  return template.replace(/\{(\w+)\}/g, (match, name: string) =>
    name in vars ? String(vars[name]) : match,
  );
}

export type Translate = I18nValue["t"];

/** Translate `prefix + value` when the key exists, else show the raw value (for example a
 * status or tool name that the frontend does not know yet). */
export function labelFor(prefix: string, value: string, t: Translate): string {
  const key = `${prefix}${value}`;
  return isMessageKey(key) ? t(key) : value;
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLang] = useState<Language>("en");

  const t = useCallback(
    (key: MessageKey, vars?: Record<string, string | number>) =>
      format(MESSAGES[lang][key] ?? en[key], vars),
    [lang],
  );

  const value = useMemo(() => ({ lang, setLang, t }), [lang, t]);

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nValue {
  const value = useContext(I18nContext);
  if (!value) {
    throw new Error("useI18n must be used inside I18nProvider.");
  }
  return value;
}
