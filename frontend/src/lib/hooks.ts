import { useQuery } from "@tanstack/react-query";
import { apiGet } from "@/lib/api";
import type { Profile, Taxonomy } from "@/lib/types";

export const useMe = () =>
  useQuery({ queryKey: ["me"], queryFn: () => apiGet<Profile>("/me"), retry: 1 });

export const useTaxonomy = () =>
  useQuery({
    queryKey: ["taxonomy"],
    queryFn: () => apiGet<Taxonomy>("/meta/taxonomy"),
    staleTime: Infinity,
  });

// Backend stores naive UTC; treat offset-less ISO strings as UTC.
export function parseUtc(iso: string | null | undefined): Date | null {
  if (!iso) return null;
  return new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`);
}

export function timeAgo(iso: string | null | undefined): string {
  const d = parseUtc(iso);
  if (!d) return "—";
  const mins = Math.max(0, Math.round((Date.now() - d.getTime()) / 60000));
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const h = Math.round(mins / 60);
  if (h < 48) return `${h}h ago`;
  return `${Math.round(h / 24)}d ago`;
}

export function formatDateLong(dateIso: string): string {
  const d = new Date(`${dateIso}T12:00:00Z`);
  return d.toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric", year: "numeric" });
}

export const pct = (n: number | undefined | null, digits = 1) => `${((n ?? 0) * 100).toFixed(digits)}%`;
