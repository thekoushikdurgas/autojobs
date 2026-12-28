import { redirect } from "next/navigation";

export default async function BrowseSearchRedirect({
  searchParams,
}: {
  searchParams: Promise<{ q?: string; work_mode?: string; type?: string }>;
}) {
  const sp = await searchParams;
  const qs = new URLSearchParams();
  if (sp.q) qs.set("q", sp.q);
  if (sp.work_mode) qs.set("work_mode", sp.work_mode);
  if (sp.type) qs.set("type", sp.type);
  const query = qs.toString();
  redirect(query ? `/search?${query}` : "/search");
}
