"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";

import { NativeSelect } from "@/components/native-select";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, unwrap, type ForecastItemInput, type Frequency } from "@/lib/api";
import { useAccounts, useCategories } from "@/lib/queries";
import { useSpace } from "@/lib/space";
import { cn } from "@/lib/utils";

import { FREQUENCY_LABELS, parseAmount } from "./forecast-format";

/** What the dialog edits: an existing item (with its id), a suggestion to add, or a blank item. */
export type ItemDraft = Partial<ForecastItemInput> & { id?: number };

type Form = {
  direction: "expense" | "income";
  amount: string;
  label: string;
  category: string;
  accountId: string;
  startDate: string;
  frequency: Frequency;
  end: "none" | "date" | "count";
  endDate: string;
  occurrences: string;
};

function toForm(draft: ItemDraft, today: string): Form {
  const amount = draft.amount ?? 0;
  return {
    direction: amount > 0 ? "income" : "expense",
    amount: amount ? String(Math.abs(amount)).replace(".", ",") : "",
    label: draft.label ?? "",
    category: draft.category ?? "",
    accountId: draft.account_id != null ? String(draft.account_id) : "",
    startDate: draft.start_date ?? today,
    frequency: draft.frequency ?? "once",
    end: draft.occurrences ? "count" : draft.end_date ? "date" : "none",
    endDate: draft.end_date ?? "",
    occurrences: draft.occurrences ? String(draft.occurrences) : "",
  };
}

export function ItemDialog({ draft, today, onClose }: { draft: ItemDraft | null; today: string; onClose: () => void }) {
  const { spaceId } = useSpace();
  const accounts = useAccounts();
  const categories = useCategories();
  const client = useQueryClient();
  const [form, setForm] = useState<Form | null>(null);
  const [openedFor, setOpenedFor] = useState<ItemDraft | null>(null);
  if (draft !== openedFor) {
    // Opened on another item: start from its values (React's "adjust state on prop change" pattern).
    setOpenedFor(draft);
    setForm(draft ? toForm(draft, today) : null);
  }
  const set = <K extends keyof Form>(key: K, value: Form[K]) => setForm((f) => (f ? { ...f, [key]: value } : f));

  const amount = form ? parseAmount(form.amount) : NaN;
  const occurrences = form ? Number(form.occurrences) : NaN;
  const recurring = form?.frequency !== "once";
  const problem = !form
    ? null
    : !form.label.trim()
      ? "Indiquez le motif."
      : !(amount > 0)
        ? "Indiquez un montant positif (choisissez Dépense ou Entrée pour le sens)."
        : !form.startDate
          ? "Indiquez la date."
          : recurring && form.end === "date" && (!form.endDate || form.endDate < form.startDate)
            ? "La date de fin doit être après la date de début."
            : recurring && form.end === "count" && !(Number.isInteger(occurrences) && occurrences >= 1 && occurrences <= 1000)
              ? "Le nombre d'échéances doit être un entier entre 1 et 1000."
              : null;

  const save = useMutation({
    mutationFn: () => {
      const f = form!;
      const body: ForecastItemInput = {
        label: f.label.trim(),
        amount: f.direction === "expense" ? -amount : amount,
        category: f.category || null,
        account_id: f.accountId ? Number(f.accountId) : null,
        start_date: f.startDate,
        frequency: f.frequency,
        end_date: recurring && f.end === "date" ? f.endDate : null,
        occurrences: recurring && f.end === "count" ? occurrences : null,
        suggestion_key: draft?.suggestion_key ?? null,
      };
      return draft?.id
        ? unwrap(api.PUT("/api/forecast/items/{item_id}", { params: { path: { item_id: draft.id } }, body }))
        : unwrap(api.POST("/api/forecast/items", { params: { query: { space_id: spaceId! } }, body }));
    },
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["forecast"] });
      toast.success(draft?.id ? "Prévision modifiée" : "Prévision ajoutée");
      onClose();
    },
    onError: (e) => toast.error(e.message),
  });

  return (
    <Dialog open={draft !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-lg">
        {form && (
          <form
            className="grid gap-4"
            onSubmit={(e) => {
              e.preventDefault();
              if (!problem) save.mutate();
            }}
          >
            <DialogHeader>
              <DialogTitle>{draft?.id ? "Modifier la prévision" : "Nouvelle prévision"}</DialogTitle>
              <DialogDescription>
                {draft?.suggestion_key
                  ? "Repérée dans vos relevés : vérifiez et ajustez avant d'ajouter."
                  : "Une dépense ou une entrée d'argent à venir, ponctuelle ou régulière."}
              </DialogDescription>
            </DialogHeader>

            <div className="grid grid-cols-2 gap-1 rounded-lg bg-muted p-1" role="radiogroup" aria-label="Sens">
              {(["expense", "income"] as const).map((d) => (
                <button
                  key={d}
                  type="button"
                  role="radio"
                  aria-checked={form.direction === d}
                  onClick={() => set("direction", d)}
                  className={cn(
                    "rounded-md px-3 py-1.5 text-sm font-medium text-muted-foreground transition-colors",
                    form.direction === d && "bg-card text-foreground shadow-xs",
                    form.direction === d && (d === "expense" ? "text-negative" : "text-positive"),
                  )}
                >
                  {d === "expense" ? "Dépense" : "Entrée d'argent"}
                </button>
              ))}
            </div>

            <div className="grid gap-3 sm:grid-cols-[1fr_9rem]">
              <Field label="Motif" htmlFor="fc-label">
                <Input
                  id="fc-label"
                  value={form.label}
                  maxLength={80}
                  placeholder="Ex : Loyer, Vacances d'été, Prime"
                  onChange={(e) => set("label", e.target.value)}
                />
              </Field>
              <Field label="Montant (€)" htmlFor="fc-amount">
                <Input
                  id="fc-amount"
                  inputMode="decimal"
                  value={form.amount}
                  placeholder="0,00"
                  onChange={(e) => set("amount", e.target.value)}
                />
              </Field>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Catégorie" htmlFor="fc-category">
                <NativeSelect id="fc-category" value={form.category} onChange={(e) => set("category", e.target.value)}>
                  <option value="">Sans catégorie</option>
                  {categories.data?.map((c) => (
                    <option key={c.id} value={c.name}>
                      {c.name}
                    </option>
                  ))}
                </NativeSelect>
              </Field>
              <Field label="Compte" htmlFor="fc-account">
                <NativeSelect id="fc-account" value={form.accountId} onChange={(e) => set("accountId", e.target.value)}>
                  <option value="">Tous les comptes</option>
                  {accounts.data?.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.label}
                    </option>
                  ))}
                </NativeSelect>
              </Field>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <Field label={recurring ? "Première échéance" : "Date"} htmlFor="fc-start">
                <Input id="fc-start" type="date" value={form.startDate} onChange={(e) => set("startDate", e.target.value)} />
              </Field>
              <Field label="Fréquence" htmlFor="fc-frequency">
                <NativeSelect
                  id="fc-frequency"
                  value={form.frequency}
                  onChange={(e) => set("frequency", e.target.value as Frequency)}
                >
                  {Object.entries(FREQUENCY_LABELS).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </NativeSelect>
              </Field>
            </div>

            {recurring && (
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Durée" htmlFor="fc-end">
                  <NativeSelect id="fc-end" value={form.end} onChange={(e) => set("end", e.target.value as Form["end"])}>
                    <option value="none">Sans fin</option>
                    <option value="date">Jusqu&apos;à une date</option>
                    <option value="count">Nombre d&apos;échéances</option>
                  </NativeSelect>
                </Field>
                {form.end === "date" && (
                  <Field label="Dernière échéance au plus tard le" htmlFor="fc-end-date">
                    <Input id="fc-end-date" type="date" value={form.endDate} onChange={(e) => set("endDate", e.target.value)} />
                  </Field>
                )}
                {form.end === "count" && (
                  <Field label="Nombre d'échéances" htmlFor="fc-count">
                    <Input
                      id="fc-count"
                      type="number"
                      min={1}
                      max={1000}
                      value={form.occurrences}
                      onChange={(e) => set("occurrences", e.target.value)}
                    />
                  </Field>
                )}
              </div>
            )}

            {problem && form.label && form.amount && <p className="text-sm text-muted-foreground">{problem}</p>}

            <DialogFooter>
              <Button type="button" variant="outline" onClick={onClose}>
                Annuler
              </Button>
              <Button type="submit" disabled={problem !== null || save.isPending || spaceId === undefined}>
                {draft?.id ? "Enregistrer" : "Ajouter"}
              </Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}

function Field({ label, htmlFor, children }: { label: string; htmlFor: string; children: React.ReactNode }) {
  return (
    <div className="grid content-start gap-1.5">
      <Label htmlFor={htmlFor}>{label}</Label>
      {children}
    </div>
  );
}
