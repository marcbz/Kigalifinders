"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import { SearchBarPlaceholder } from "@/components/search/search-bar-placeholder";

const SearchBar = dynamic(
  () => import("@/components/search/search-bar").then((mod) => mod.SearchBar),
  { ssr: false, loading: () => <SearchBarPlaceholder /> },
);

/** Keep the static shell first; hydrate the interactive search after idle. */
export function DeferredSearchBar() {
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const show = () => {
      if (!cancelled) setReady(true);
    };

    const ric = (window as Window & { requestIdleCallback?: typeof requestIdleCallback })
      .requestIdleCallback;
    if (typeof ric === "function") {
      const id = ric(show, { timeout: 2500 });
      return () => {
        cancelled = true;
        window.cancelIdleCallback?.(id);
      };
    }

    const t = window.setTimeout(show, 900);
    return () => {
      cancelled = true;
      window.clearTimeout(t);
    };
  }, []);

  if (!ready) return <SearchBarPlaceholder />;
  return <SearchBar />;
}
