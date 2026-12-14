"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CalendarClock, Lightbulb, Pencil, Plus, Trash2, X } from "lucide-react";
import { useState } from "react";
import { Area, AreaChart, CartesianGrid, ReferenceLine, XAxis, YAxis } from "recharts";
import { toast } from "sonner";

import { Amount, BankBadge, EmptyState, ErrorMessage, PageHeader } from "@/components/common";
import { MultiSelect } from "@/components/multi-select";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { api, unwrap, type ForecastItem, type ForecastProjection, type ForecastSuggestion } from "@/lib/api";
import { categoryColor } from "@/lib/category-color";
import { formatCompactEUR, formatDate, formatEUR, formatShortDate } from "@/lib/format";
import { useAccounts, useForecastItems, useForecastProjection, useForecastSuggestions } from "@/lib/queries";
import { useSpace } from "@/lib/space";
import { cn } from "@/lib/utils";

import { FREQUENCY_SHORT, addMonths, describeSchedule, useToday } from "./forecast-format";
import { ItemDialog, type ItemDraft } from "./item-dialog";

const HORIZONS = [
  { months: 3, label: "3 mois" },
  { months: 6, label: "6 mois" },
  { months: 12, label: "1 an" },
  { months: 60, label: "5 ans" },
];
const STALE_DAYS = 90; // a balance this much older than the most recent one is flagged

const chartConfig = { balance: { label: "Solde prévu", color: "var(--chart-2)" } } satisfies ChartConfig;

export function ForecastView() {
  const { spaceId } = useSpace();
  // A new user starts from a fresh page: the account filter and an open form belong to the previous one.
  return <SpaceForecast key={spaceId ?? 0} />;
}

function SpaceForecast() {
  const today = useToday();
  const { spaceId, ready } = useSpace();
  const [months, setMonths] = useState<number | null>(12);
  const [customEnd, setCustomEnd] = useState("");
  const [accountFilter, setAccountFilter] = useState<string[] | null>(null);
  const [draft, setDraft] = useState<ItemDraft | null>(null);

  const endDate = today === null ? null : months !== null ? addMonths(today, months) : customEnd || null;
  const accountIds = accountFilter?.map(Number) ?? null;
  const projection = useForecastProjection(endDate, accountIds);
  const items = useForecastItems();
  const accounts = useAccounts();

  if (projection.error) return <ErrorMessage error={projection.error} />;
  const noUser = ready && spaceId === undefined;

  return (
    <>
      <PageHeader
        title="Prévisions"
        description="Votre solde à venir : le dernier solde de vos relevés, plus les dépenses et entrées que vous prévoyez."
        actions={
          <Button size="sm" disabled={today === null || noUser} onClick={() => setDraft({})}>
            <Plus /> Nouvelle prévision
          </Button>
        }
      />

      {noUser ? (
        <EmptyState icon={CalendarClock} title="Aucun utilisateur pour le moment">
          Importez un relevé ou ajoutez un utilisateur dans le menu pour préparer vos prévisions.
        </EmptyState>
      ) : (
        <>
          <div className="mb-4 flex flex-wrap items-end gap-3">
            <div>
              <p className="mb-1 text-xs text-muted-foreground">Horizon</p>
              <div className="flex flex-wrap gap-1" role="group" aria-label="Horizon de la prévision">
                {HORIZONS.map((h) => (
                  <Button
                    key={h.months}
                    size="sm"
                    variant={months === h.months ? "default" : "outline"}
                    aria-pressed={months === h.months}
                    onClick={() => setMonths(h.months)}
                  >
                    {h.label}
                  </Button>
                ))}
              </div>
            </div>
            <label className="grid gap-1 text-xs text-muted-foreground">
              Jusqu&apos;au
              <Input
                type="date"
                className={cn("h-7 w-40", months === null && "border-primary/60")}
                value={months === null ? customEnd : (endDate ?? "")}
                min={today ?? undefined}
                onChange={(e) => {
                  setCustomEnd(e.target.value);
                  setMonths(null);
                }}
              />
            </label>
            <div className="grid w-60 gap-1 text-xs text-muted-foreground">
              Comptes
              <MultiSelect
                label="comptes"
                allLabel="Tous les comptes"
                options={(accounts.data ?? []).map((a) => ({ value: String(a.id), label: a.label }))}
                value={accountFilter}
                onChange={setAccountFilter}
              />
            </div>
          </div>

          {accountFilter?.length === 0 ? (
            <p className="mb-6 text-sm text-muted-foreground">Choisissez au moins un compte.</p>
          ) : !projection.data ? (
            <div className="mb-6 space-y-4">
              <div className="grid gap-4 sm:grid-cols-4">
                {[0, 1, 2, 3].map((i) => (
                  <Skeleton key={i} className="h-20" />
                ))}
              </div>
              <Skeleton className="h-72" />
            </div>
          ) : (
            <ProjectionPanel p={projection.data} filtered={accountFilter !== null} />
          )}

          <ItemsCard
            items={items.data}
            byItem={projection.data?.by_item}
            endDate={projection.data?.end_date}
            onEdit={(item) => setDraft({ ...item })}
          />
          <SuggestionsCard onAdd={(s) => setDraft(fromSuggestion(s))} />
          {projection.data && <StartCard p={projection.data} />}
        </>
      )}

      {today && <ItemDialog draft={draft} today={today} onClose={() => setDraft(null)} />}
    </>
  );
}

function fromSuggestion(s: ForecastSuggestion): ItemDraft {
  return {
    label: s.label,
    amount: s.amount,
    category: s.category,
    account_id: s.account_id,
    start_date: s.next_date,
    frequency: s.frequency,
    suggestion_key: s.key,
  };
}

// ---------------------------------------------------------------- projection
function ProjectionPanel({ p, filtered }: { p: ForecastProjection; filtered: boolean }) {
  const negative = p.min_balance < 0;
  return (
    <>
      <div className="mb-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Tile label={`Solde au ${formatDate(p.start_date)}`}>
          <Amount value={p.start_balance} signed={false} />
        </Tile>
        <Tile label="Entrées prévues">
          <Amount value={p.income} />
        </Tile>
        <Tile label="Sorties prévues">
          <Amount value={p.expense} />
        </Tile>
        <Tile label={`Solde au ${formatDate(p.end_date)}`} highlight>
          <Amount value={p.end_balance} signed={false} />
        </Tile>
      </div>

      <Card className="mb-6">
        <CardHeader>
          <CardTitle>Évolution du solde prévu</CardTitle>
          <CardDescription className={cn(negative && "text-negative")}>
            {negative && <AlertTriangle className="mr-1 inline size-4 align-text-bottom" />}
            Point le plus bas : {formatEUR(p.min_balance)} le {formatDate(p.min_balance_date)}
            {filtered && " · comptes choisis seulement (les prévisions « tous les comptes » ne sont pas comptées)"}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <ChartContainer config={chartConfig} className="aspect-auto h-72 w-full">
            <AreaChart data={p.points} margin={{ left: 4, right: 12, top: 8 }}>
              <defs>
                <linearGradient id="forecast-fill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="var(--color-balance)" stopOpacity={0.3} />
                  <stop offset="100%" stopColor="var(--color-balance)" stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <CartesianGrid vertical={false} />
              <XAxis
                dataKey="date"
                tickLine={false}
                axisLine={false}
                tickMargin={8}
                minTickGap={32}
                tickFormatter={(v) => formatShortDate(String(v))}
              />
              <YAxis tickLine={false} axisLine={false} width={64} tickFormatter={(v) => formatCompactEUR(Number(v))} />
              {negative && <ReferenceLine y={0} stroke="var(--negative)" strokeDasharray="4 4" />}
              <ChartTooltip
                content={
                  <ChartTooltipContent
                    hideIndicator
                    labelFormatter={(_, payload) => formatDate(payload?.[0]?.payload?.date)}
                    formatter={(value) => <span className="font-mono tabular-nums">{formatEUR(Number(value))}</span>}
                  />
                }
              />
              <Area
                dataKey="balance"
                type="stepAfter"
                stroke="var(--color-balance)"
                strokeWidth={2}
                fill="url(#forecast-fill)"
                isAnimationActive={false}
              />
            </AreaChart>
          </ChartContainer>
          {p.by_category.length > 0 && <CategoryTotals totals={p.by_category} />}
        </CardContent>
      </Card>
    </>
  );
}

function CategoryTotals({ totals }: { totals: ForecastProjection["by_category"] }) {
  const max = Math.max(...totals.map((t) => Math.abs(t.total)));
  return (
    <div className="mt-6">
      <p className="mb-2 text-sm font-medium">Par catégorie sur la période</p>
      <ul className="grid gap-x-8 gap-y-1.5 sm:grid-cols-2">
        {totals.map((t) => (
          <li key={t.category} className="grid grid-cols-[minmax(0,9rem)_1fr_auto] items-center gap-3 text-sm">
            <span className="truncate">{t.category}</span>
            <span className="h-2 rounded-full bg-muted">
              <span
                className="category-dot block h-2 rounded-full"
                style={
                  {
                    "--c": categoryColor(t.category),
                    width: `${Math.max(2, (Math.abs(t.total) / max) * 100)}%`,
                  } as React.CSSProperties
                }
              />
            </span>
            <Amount value={t.total} />
          </li>
        ))}
      </ul>
    </div>
  );
}

function Tile({ label, highlight, children }: { label: string; highlight?: boolean; children: React.ReactNode }) {
  return (
    <div className={cn("rounded-xl border bg-card px-4 py-3 shadow-xs", highlight && "border-primary/50 bg-primary/5")}>
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-0.5 text-xl font-semibold">{children}</p>
    </div>
  );
}

// ---------------------------------------------------------------- items
function ItemsCard({
  items,
  byItem,
  endDate,
  onEdit,
}: {
  items?: ForecastItem[];
  byItem?: ForecastProjection["by_item"];
  endDate?: string;
  onEdit: (item: ForecastItem) => void;
}) {
  const client = useQueryClient();
  const [deleting, setDeleting] = useState<ForecastItem | null>(null);
  const remove = useMutation({
    mutationFn: (id: number) => unwrap(api.DELETE("/api/forecast/items/{item_id}", { params: { path: { item_id: id } } })),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["forecast"] });
      toast.success("Prévision supprimée");
      setDeleting(null);
    },
    onError: (e) => toast.error(e.message),
  });
  const impact = new Map(byItem?.map((i) => [i.item_id, i]));

  return (
    <Card className="mb-6">
      <CardHeader>
        <CardTitle>Vos prévisions</CardTitle>
        <CardDescription>
          Seules les échéances postérieures au dernier solde de vos relevés sont comptées : rien n&apos;est compté deux fois.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {!items ? (
          <Skeleton className="h-24" />
        ) : items.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            Aucune prévision pour le moment. Ajoutez-en une, ou partez d&apos;une suggestion ci-dessous.
          </p>
        ) : (
          <ul className="divide-y">
            {items.map((item) => {
              const used = impact.get(item.id);
              return (
                <li key={item.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2.5">
                  <div className="min-w-0 flex-1">
                    <p className="flex items-center gap-2 font-medium">
                      <span className="truncate">{item.label}</span>
                      {item.category && <CategoryChip name={item.category} />}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {describeSchedule(item)} · {item.account_label ?? "Tous les comptes"}
                    </p>
                  </div>
                  <div className="text-right">
                    <Amount value={item.amount} className="font-medium" />
                    <p className="text-xs text-muted-foreground">
                      {item.frequency !== "once" && `${FREQUENCY_SHORT[item.frequency]} · `}
                      {used ? (
                        <>
                          {used.count} fois d&apos;ici le {formatShortDate(endDate)} : {formatEUR(used.total)}
                        </>
                      ) : (
                        "hors période"
                      )}
                    </p>
                  </div>
                  <div className="flex shrink-0 gap-1">
                    <Button variant="ghost" size="icon-sm" aria-label={`Modifier ${item.label}`} onClick={() => onEdit(item)}>
                      <Pencil />
                    </Button>
                    <Button variant="ghost" size="icon-sm" aria-label={`Supprimer ${item.label}`} onClick={() => setDeleting(item)}>
                      <Trash2 />
                    </Button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </CardContent>

      <Dialog open={deleting !== null} onOpenChange={(open) => !open && setDeleting(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Supprimer « {deleting?.label} » ?</DialogTitle>
            <DialogDescription>Cette prévision ne sera plus comptée dans le solde prévu.</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <DialogClose render={<Button variant="outline" />}>Annuler</DialogClose>
            <Button variant="destructive" disabled={remove.isPending} onClick={() => deleting && remove.mutate(deleting.id)}>
              Supprimer
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Card>
  );
}

function CategoryChip({ name }: { name: string }) {
  return (
    <span
      style={{ "--c": categoryColor(name) } as React.CSSProperties}
      className="category-chip inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2 py-0.5 text-xs font-normal"
    >
      <span aria-hidden className="category-dot size-1.5 rounded-full" />
      {name}
    </span>
  );
}

// ---------------------------------------------------------------- suggestions
function SuggestionsCard({ onAdd }: { onAdd: (s: ForecastSuggestion) => void }) {
  const { spaceId } = useSpace();
  const client = useQueryClient();
  const { data, error } = useForecastSuggestions();
  const refresh = () => client.invalidateQueries({ queryKey: ["forecast", "suggestions"] });
  const dismiss = useMutation({
    mutationFn: (key: string) =>
      unwrap(api.POST("/api/forecast/suggestions/dismiss", { body: { space_id: spaceId!, key } })),
    onSuccess: refresh,
    onError: (e) => toast.error(e.message),
  });
  const restore = useMutation({
    mutationFn: () =>
      unwrap(api.DELETE("/api/forecast/suggestions/dismissed", { params: { query: { space_id: spaceId! } } })),
    onSuccess: refresh,
    onError: (e) => toast.error(e.message),
  });

  if (error) return null;
  return (
    <Card className="mb-6">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Lightbulb className="size-4 text-amber-500" /> Suggestions
        </CardTitle>
        <CardDescription>
          Opérations qui reviennent régulièrement dans vos relevés (même montant à 10 % près, à quelques jours près).
          Rien n&apos;est ajouté sans votre accord.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {!data ? (
          <Skeleton className="h-20" />
        ) : data.items.length === 0 ? (
          <p className="text-sm text-muted-foreground">Aucune nouvelle suggestion.</p>
        ) : (
          <ul className="divide-y">
            {data.items.map((s) => (
              <li key={s.key} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2.5">
                <div className="min-w-0 flex-1">
                  <p className="flex items-center gap-2 font-medium">
                    <span className="truncate">{s.label}</span>
                    {s.category && <CategoryChip name={s.category} />}
                  </p>
                  <p className="truncate text-xs text-muted-foreground" title={s.example_label}>
                    {s.count} fois de suite, dernière le {formatDate(s.last_date)} · {s.account_label} · {s.example_label}
                  </p>
                </div>
                <div className="text-right">
                  <Amount value={s.amount} className="font-medium" />
                  <p className="text-xs text-muted-foreground">
                    {FREQUENCY_SHORT[s.frequency]} · prochaine le {formatShortDate(s.next_date)}
                  </p>
                </div>
                <div className="flex shrink-0 gap-1">
                  <Button size="sm" variant="outline" onClick={() => onAdd(s)}>
                    <Plus /> Ajouter…
                  </Button>
                  <Button
                    size="icon-sm"
                    variant="ghost"
                    aria-label={`Ignorer ${s.label}`}
                    title="Ignorer cette suggestion"
                    disabled={dismiss.isPending}
                    onClick={() => dismiss.mutate(s.key)}
                  >
                    <X />
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
        {data && data.dismissed > 0 && (
          <p className="mt-3 text-xs text-muted-foreground">
            {data.dismissed} suggestion{data.dismissed > 1 ? "s" : ""} ignorée{data.dismissed > 1 ? "s" : ""} ·{" "}
            <button type="button" className="text-primary hover:underline" onClick={() => restore.mutate()}>
              les réafficher
            </button>
          </p>
        )}
      </CardContent>
    </Card>
  );
}

// ---------------------------------------------------------------- starting point
function StartCard({ p }: { p: ForecastProjection }) {
  const start = new Date(`${p.start_date}T00:00:00Z`).getTime();
  return (
    <Card>
      <CardHeader>
        <CardTitle>Point de départ</CardTitle>
        <CardDescription>Le dernier solde lu sur vos relevés, compte par compte.</CardDescription>
      </CardHeader>
      <CardContent>
        <ul className="divide-y">
          {p.accounts.map((a) => {
            const stale = a.date != null && (start - new Date(`${a.date}T00:00:00Z`).getTime()) / 86_400_000 > STALE_DAYS;
            return (
              <li key={a.account_id} className="flex items-center justify-between gap-3 py-2.5">
                <div className="min-w-0">
                  <p className="truncate font-medium">{a.label}</p>
                  <div className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                    <BankBadge code={a.bank_code} />
                    {a.date ? <span>au {formatDate(a.date)}</span> : <span>aucun solde lu : non compté</span>}
                    {stale && (
                      <span className="flex items-center gap-1 text-amber-600">
                        <AlertTriangle className="size-3.5" /> solde ancien : décochez ce compte s&apos;il est clos
                      </span>
                    )}
                  </div>
                </div>
                {a.balance != null ? (
                  <Amount value={a.balance} signed={false} className="font-medium" />
                ) : (
                  <span className="text-muted-foreground">—</span>
                )}
              </li>
            );
          })}
        </ul>
      </CardContent>
    </Card>
  );
}
