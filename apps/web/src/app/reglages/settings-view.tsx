"use client";

import { useQuery } from "@tanstack/react-query";

import { ErrorMessage, PageHeader } from "@/components/common";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { api, unwrap } from "@/lib/api";

export function SettingsView() {
  const info = useQuery({ queryKey: ["app-info"], queryFn: () => unwrap(api.GET("/api/app/info")) });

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
              <CardTitle>Données</CardTitle>
              <CardDescription>
                La base (opérations, catégories, prévisions, utilisateurs) et les relevés PDF importés. Rien ne quitte
                cet ordinateur.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-sm">
              <p>
                Dossier : <code className="rounded bg-muted px-1.5 py-0.5 break-all">{d.data_dir}</code>
              </p>
              <p className="text-xs text-muted-foreground">
                {d.desktop
                  ? "L'application range toujours ses données ici. Une mise à jour ou une désinstallation n'y touche pas."
                  : "Défini par la variable d'environnement BANKPARSE_DATA_DIR du serveur."}
              </p>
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
