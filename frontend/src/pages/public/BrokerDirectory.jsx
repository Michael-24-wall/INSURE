import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ArrowRight, BookOpen, Building2, Megaphone, Users } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { formatDate, titleize } from "../../lib/format";
import { Alert, Badge, EmptyState, PageLoader, SearchInput, SectionTitle } from "../../components/ui";
import { useState } from "react";

function contentTypeMeta(type) {
  if (type === "announcement") return { label: "Announcement", icon: Megaphone, tone: "amber" };
  if (type === "educational") return { label: "Educational", icon: BookOpen, tone: "blue" };
  return { label: titleize(type || "Content"), icon: BookOpen, tone: "gray" };
}

export function BrokerContentCard({ item }) {
  const meta = contentTypeMeta(item.content_type);
  const Icon = meta.icon;
  return (
    <Link to={`/marketplace/broker-content/${item.slug || item.id}`} className="surface flex h-full flex-col p-5 transition hover:-translate-y-0.5 hover:shadow-soft">
      <div className="flex items-start justify-between gap-3">
        <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-50 text-brand-700"><Icon className="h-5 w-5" /></span>
        <Badge tone={meta.tone}>{meta.label}</Badge>
      </div>
      <p className="mt-4 font-display text-base font-bold text-ink-950">{item.title}</p>
      <p className="mt-1 text-xs text-ink-400">{item.publisher_name || item.broker_name || "Broker publisher"}{item.published_at ? ` · ${formatDate(item.published_at)}` : ""}</p>
      <p className="mt-3 line-clamp-3 text-xs leading-relaxed text-ink-500">{item.summary || item.excerpt || item.description || "Read the full update from this verified broker publisher."}</p>
      <div className="mt-auto flex items-center justify-between pt-5 text-xs">
        <span className="text-ink-400">{item.category_name || item.line_name || "Insurance insight"}</span>
        <span className="flex items-center gap-1 font-bold text-brand-700">Read <ArrowRight className="h-3.5 w-3.5" /></span>
      </div>
    </Link>
  );
}

export default function BrokerDirectory() {
  const [search, setSearch] = useState("");
  const query = useQuery({
    queryKey: ["public-broker-content"],
    queryFn: async () => (await api.get("/public/broker-content/?page_size=100")).data,
  });

  const rows = useMemo(() => listData(query.data), [query.data]);
  const publishers = useMemo(() => {
    const map = new Map();
    for (const item of rows) {
      const id = item.publisher_id || item.broker_id || item.publisher?.id || item.broker?.id;
      if (!id) continue;
      const existing = map.get(String(id)) || {
        id,
        name: item.publisher_name || item.broker_name || item.publisher?.name || item.broker?.name || "Broker publisher",
        description: item.publisher_description || item.broker_description || "",
        contentCount: 0,
        latest: item.published_at || item.created_at,
      };
      existing.contentCount += 1;
      if ((item.published_at || item.created_at || "") > (existing.latest || "")) existing.latest = item.published_at || item.created_at;
      map.set(String(id), existing);
    }
    return [...map.values()].sort((a, b) => (b.latest || "").localeCompare(a.latest || ""));
  }, [rows]);

  const filteredPublishers = publishers.filter((p) => !search || p.name.toLowerCase().includes(search.toLowerCase()));
  const recent = rows.slice(0, 6);

  if (query.isLoading) return <PageLoader label="Loading broker directory…" />;
  if (query.isError) return <div className="mx-auto max-w-3xl px-4 py-20"><Alert title="Broker directory unavailable">{getErrorMessage(query.error)}</Alert></div>;

  return (
    <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
      <div className="max-w-3xl">
        <p className="eyebrow">Broker ecosystem</p>
        <h1 className="mt-3 font-display text-3xl font-bold tracking-tight text-ink-950 sm:text-4xl">Broker directory and insights.</h1>
        <p className="mt-4 text-sm leading-relaxed text-ink-500">Explore educational content and announcements published by brokers on INSURECONNECT. Content is published by verified participants and is informational, not a binding quote or policy.</p>
      </div>

      <div className="mt-8 max-w-md">
        <SearchInput value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search broker publishers" aria-label="Search broker publishers" />
      </div>

      <section className="mt-10">
        <SectionTitle title="Broker publishers" description="Publishers with public educational content or announcements." />
        {filteredPublishers.length ? (
          <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {filteredPublishers.map((publisher) => (
              <Link key={publisher.id} to={`/marketplace/brokers/${publisher.id}`} className="surface flex flex-col p-5 transition hover:-translate-y-0.5 hover:shadow-soft">
                <div className="flex items-start justify-between gap-3">
                  <span className="grid h-11 w-11 place-items-center rounded-2xl bg-brand-50 text-brand-700"><Users className="h-5 w-5" /></span>
                  <Badge tone="blue">{publisher.contentCount} post{publisher.contentCount === 1 ? "" : "s"}</Badge>
                </div>
                <p className="mt-4 font-display text-base font-bold text-ink-950">{publisher.name}</p>
                <p className="mt-2 line-clamp-2 text-xs leading-relaxed text-ink-500">{publisher.description || "Broker publisher on INSURECONNECT."}</p>
                <div className="mt-auto flex items-center justify-between pt-5 text-xs text-ink-400">
                  <span>{publisher.latest ? `Updated ${formatDate(publisher.latest)}` : "Publisher profile"}</span>
                  <span className="flex items-center gap-1 font-bold text-brand-700">View <ArrowRight className="h-3.5 w-3.5" /></span>
                </div>
              </Link>
            ))}
          </div>
        ) : (
          <div className="mt-6">
            <EmptyState icon={Building2} title="No broker publishers found" description={search ? "Try a different search term." : "Public broker content will appear here when publishers share educational updates or announcements."} />
          </div>
        )}
      </section>

      <section className="mt-14">
        <SectionTitle title="Recent broker content" description="Latest educational content and announcements." action={<div className="flex gap-3"><Link to="/marketplace/learn" className="text-sm font-bold text-brand-700 hover:underline">Educational content</Link><Link to="/marketplace/announcements" className="text-sm font-bold text-brand-700 hover:underline">Announcements</Link></div>} />
        {recent.length ? (
          <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{recent.map((item) => <BrokerContentCard key={item.id || item.slug} item={item} />)}</div>
        ) : (
          <div className="mt-6"><EmptyState icon={BookOpen} title="No content published yet" description="When brokers publish educational content or announcements, they will appear here." /></div>
        )}
      </section>
    </div>
  );
}
