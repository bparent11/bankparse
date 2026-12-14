"use client";

import { toast } from "sonner";

import { MultiSelect } from "@/components/multi-select";
import { useAccountSelection } from "@/lib/account-selection";
import { BANK_LABELS } from "@/lib/format";

/** The accounts shown on every page (side panel, under the user). */
export function AccountSwitcher() {
  const { accounts, selection, setSelection } = useAccountSelection();
  if (accounts.length < 2) return null;
  return (
    <div className="mb-2 md:mb-4">
      <p className="mb-1 hidden px-1 text-xs text-muted-foreground md:block">Comptes affichés</p>
      <MultiSelect
        label="comptes"
        allLabel="Tous les comptes"
        options={accounts.map((a) => ({ value: String(a.id), label: a.label, hint: BANK_LABELS[a.bank_code] ?? a.bank_code }))}
        value={selection}
        onChange={(next) => {
          if (next?.length === 0) {
            toast.info("Gardez au moins un compte affiché.");
            return;
          }
          setSelection(next);
        }}
        className="bg-card/60"
      />
    </div>
  );
}
