import type { Metadata } from "next";

import { ForecastView } from "./forecast-view";

export const metadata: Metadata = { title: "Prévisions" };

export default function ForecastPage() {
  return <ForecastView />;
}
