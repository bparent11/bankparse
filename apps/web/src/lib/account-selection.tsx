"use client";

import { useQuery } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useMemo, useState } from "react";

import { api, unwrap, type Account } from "./api";
import { useSpace } from "./space";

/**
 * The accounts chosen in the side panel, shared by every page (overview, operations, categories, accounts,
 * files, forecasts). Remembered per user in this browser, as the accounts left out: an account imported later
 * is shown by default.
 */
type AccountSelectionValue = {
  /** Every account of the current user (unfiltered: the selector's options). */
  accounts: Account[];
  /** Selected account ids as strings, null = every account. Never empty. */
  selection: string[] | null;
  /** For API queries: undefined = every account (no filter sent). */
  accountIds: number[] | undefined;
  isSelected: (accountId: number) => boolean;
  setSelection: (selection: string[] | null) => void;
  /** False until the accounts are known when a selection is remembered: queries wait so they run once. */
  ready: boolean;
};

const STORAGE_KEY = "bankparse.hiddenAccounts"; // { [spaceId]: account ids left out }
const AccountSelectionContext = createContext<AccountSelectionValue | null>(null);

type Hidden = Record<string, string[]>;

function readStored(): Hidden {
  try {
    const value = JSON.parse(window.localStorage.getItem(STORAGE_KEY) ?? "{}");
    return value && typeof value === "object" ? value : {};
  } catch {
    return {};
  }
}

export function AccountSelectionProvider({ children }: { children: React.ReactNode }) {
  const { spaceId, ready: spaceReady } = useSpace();
  const query = useQuery({
    queryKey: ["accounts", spaceId], // same key as useAccounts: one request, one cache entry
    queryFn: () => unwrap(api.GET("/api/accounts", { params: { query: { space_id: spaceId } } })),
    enabled: spaceReady,
  });
  const [hiddenBySpace, setHiddenBySpace] = useState<Hidden>(() =>
    typeof window === "undefined" ? {} : readStored(),
  );

  const accounts = useMemo(() => query.data ?? [], [query.data]);
  const spaceKey = String(spaceId ?? "all");
  const hidden = hiddenBySpace[spaceKey];
  const remembered = (hidden?.length ?? 0) > 0;

  const selection = useMemo(() => {
    if (!remembered || accounts.length === 0) return null;
    const kept = accounts.map((a) => String(a.id)).filter((id) => !hidden!.includes(id));
    // Every account left out (e.g. accounts moved away): show everything rather than nothing.
    return kept.length === 0 || kept.length === accounts.length ? null : kept;
  }, [accounts, hidden, remembered]);

  const setSelection = useCallback(
    (next: string[] | null) => {
      const nextHidden = next === null ? [] : accounts.map((a) => String(a.id)).filter((id) => !next.includes(id));
      setHiddenBySpace((prev) => {
        const updated = { ...prev, [spaceKey]: nextHidden };
        try {
          window.localStorage.setItem(STORAGE_KEY, JSON.stringify(updated));
        } catch {
          // private window or blocked storage: the choice just lasts for this tab
        }
        return updated;
      });
    },
    [accounts, spaceKey],
  );

  const value = useMemo<AccountSelectionValue>(
    () => ({
      accounts,
      selection,
      accountIds: selection?.map(Number),
      isSelected: (id) => selection === null || selection.includes(String(id)),
      setSelection,
      ready: spaceReady && (!remembered || !query.isPending),
    }),
    [accounts, selection, setSelection, spaceReady, remembered, query.isPending],
  );
  return <AccountSelectionContext.Provider value={value}>{children}</AccountSelectionContext.Provider>;
}

export function useAccountSelection(): AccountSelectionValue {
  const value = useContext(AccountSelectionContext);
  if (value === null) throw new Error("useAccountSelection must be used inside <AccountSelectionProvider>");
  return value;
}
