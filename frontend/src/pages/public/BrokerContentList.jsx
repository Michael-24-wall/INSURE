import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { BookOpen, Megaphone } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { Alert, EmptyState, PageLoader, SearchInput, SectionTitle } from "../../components/ui";
import { BrokerContentCard } from "./BrokerDirectory";

const CONFIG = {
  educational: {
    eyebrow: "Learn",
    title: "Educational insurance content",
    description: "Guides and educational posts from broker publishers. Information is educational and does not replace policy wording or professional advice.",
    icon: BookOpen,
    emptyTitle: "No educational content yet",
    emptyDescription: "Educational posts from broker publishers will appear here when available.",
  },
  announcement: {
    eyebrow: "Announcements",
    title: "Broker announcements",
    description: "Public announcements from broker publishers. Always confirm details with the publisher or insurer before acting.",
    icon: Megaphone,
    emptyTitle: "No announcements yet",
    emptyDescription: "Broker announcements will appear here when publishers share updates.",
  },
};

export default function BrokerContentList({ contentType }) {
  const cfg = CONFIG[contentType] || CONFIG.educational;
  const Icon = cfg.icon;
  const [search, setSearch] = useState("");
  const query = useQuery({
    queryKey: ["public-broker-content", contentType],
    queryFn: async () => (await api.get(`/public/broker-content/?page_size=100&content_type=${encodeURIComponent(contentType)}`)).data,
  });

  const rows = useMemo(() => listData(query.data), [query.data]);
  const filtered = rows.filter((item) => {
    if (!search) return true;
    const hay = `${item.title || ""} ${item.summary || ""} ${item.publisher_name || ""} ${item.broker_name || ""}`.toLowerCase();
    return hay.includes(search.toLowerCase());
  });

  if (query.isLoading) return <PageLoader label={`Loading ${cfg.title.toLowerCase()}…`} />;
  if (query.isError) return <div className="mx-auto max-w-3xl px-4 py-20"><Alert title="Content unavailable">{getErrorMessage(query.error)}</Alert></div>;

  return (
    <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
      <div className="max-w-3xl">
        <p className="eyebrow">{cfg.eyebrow}</p>
        <h1 className="mt-3 font-display text-3xl font-bold tracking-tight text-ink-950 sm:text-4xl">{cfg.title}</h1>
        <p className="mt-4 text-sm leading-relaxed text-ink-500">{cfg.description}</p>
      </div>
      <div className="mt-8 max-w-md">
        <SearchInput value={search} onChange={(e) => setSearch(e.target.value)} placeholder={`Search ${contentType} content`} aria-label={`Search ${contentType} content`} />
      </div>
      <section className="mt-10">
        <SectionTitle title={`${filtered.length} item${filtered.length === 1 ? "" : "s"}`} description="Published broker content from the public API." />
        {filtered.length ? (
          <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{filtered.map((item) => <BrokerContentCard key={item.id || item.slug} item={item} />)}</div>
        ) : (
          <div className="mt-6"><EmptyState icon={Icon} title={cfg.emptyTitle} description={search ? "Try a different search term." : cfg.emptyDescription} /></div>
        )}
      </section>
    </div>
  );
}
