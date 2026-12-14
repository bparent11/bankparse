"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FolderOpen } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ErrorMessage, PageHeader } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { api, unwrap } from "@/lib/api";

/** Functions offered by the desktop app's window (pywebview), absent in a browser. */
type DesktopBridge = { api?: { choose_folder?: () => Promise<string | null> } };
const desktopBridge = () => (window as unknown as { pywebview?: DesktopBridge }).pywebview?.api;

export function SettingsView() {
  const client = useQueryClient();
  const info = useQuery({ queryKey: ["app-info"], queryFn: () => unwrap(api.GET("/api/app/info")) });
  const [path, setPath] = useState<string | null>(null);

  const save = useMutation({
    mutationFn: (value: string) => unwrap(api.PUT("/api/app/data-dir", { body: { path: value } })),
    onSuccess: (data) => {
      client.setQueryData(["app-info"], data);
      setPath(null);
      toast.success(data.next_data_dir ? "Dossier enregistré : il sera utilisé au prochain démarrage." : "Dossier inchangé");
    },
    onError: (e) => toast.error(e.message),
  });

  const choose = async () => {
    const chosen = await desktopBridge()?.choose_folder?.();
    if (chosen) setPath(chosen);
  };

  if (info.error) return <ErrorMessage error={info.error} />;
  const d = info.data;
  return (
    <>
      <PageHeader title="Réglages" />
      {!d ? (
        <Skeleton className="h-48 max-w-2xl" />
      ) : (
        <div className="max-w-2xl space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Dossier des données</CardTitle>
              <CardDescription>
                La base (vos opérations, catégories, prévisions) et les relevés PDF importés. Rien ne quitte cet
                ordinateur.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <p>
                Dossier actuel : <code className="rounded bg-muted px-1.5 py-0.5 break-all">{d.data_dir}</code>
              </p>
              {d.next_data_dir && (
                <p className="text-amber-700 dark:text-amber-300">
                  Au prochain démarrage : <code className="break-all">{d.next_data_dir}</code>
                </p>
              )}
              {d.desktop ? (
                <form
                  className="space-y-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (path?.trim()) save.mutate(path.trim());
                  }}
                >
                  <div className="flex gap-2">
                    <Input
                      aria-label="Nouveau dossier des données"
                      placeholder="Ex : D:\Documents\Bankparse"
                      value={path ?? ""}
                      onChange={(e) => setPath(e.target.value)}
                    />
                    <Button type="button" variant="outline" onClick={choose}>
                      <FolderOpen /> Choisir…
                    </Button>
                    <Button type="submit" disabled={!path?.trim() || save.isPending}>
                      Enregistrer
                    </Button>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Pris en compte au prochain démarrage. Si ce dossier contient déjà une base bankparse, elle est
                    reprise ; sinon une base vide y est créée. Les données de l&apos;ancien dossier n&apos;y sont pas
                    copiées : déplacez le dossier vous-même pour les garder.
                  </p>
                </form>
              ) : (
                <p className="text-xs text-muted-foreground">
                  Défini par la variable d&apos;environnement <code>BANKPARSE_DATA_DIR</code> du serveur.
                </p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>À propos</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              bankparse {d.version}
              {d.desktop ? " · application de bureau" : " · version web"}
            </CardContent>
          </Card>
        </div>
      )}
    </>
  );
}
