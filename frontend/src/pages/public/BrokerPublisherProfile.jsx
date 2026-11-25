import { useMemo } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, BookOpen, UserPlus, Users } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { Alert, Badge, Button, EmptyState, PageLoader, SectionTitle } from "../../components/ui";
import { BrokerContentCard } from "./BrokerDirectory";

function normalizeId(value) {
  return value === undefined || value === null ? "" : String(value);
}

export default function BrokerPublisherProfile() {
  const { brokerId } = useParams();
  const { isAuthenticated } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();

  const contentQuery = useQuery({
    queryKey: ["public-broker-publisher-content", brokerId],
    queryFn: async () => (await api.get(`/public/broker-content/publishers/${brokerId}/`)).data,
  });
  const follows = useQuery({
    queryKey: ["broker-content-follows"],
    queryFn: async () => (await api.get("/broker-content/follows/?page_size=100")).data,
    enabled: isAuthenticated,
  });

  const payload = contentQuery.data;
  const rows = useMemo(() => listData(payload?.results ?? payload?.content ?? payload), [payload]);
  const publisher = payload?.publisher || payload?.broker || rows[0]?.publisher || rows[0]?.broker || null;
  const publisherName = publisher?.name || publisher?.display_name || rows[0]?.publisher_name || rows[0]?.broker_name || "Broker publisher";
  const publisherDescription = publisher?.description || rows[0]?.publisher_description || "Public broker publisher profile.";

  const followItem = useMemo(
    () => listData(follows.data).find((item) => normalizeId(item.publisher || item.broker || item.publisher_id || item.broker_id) === normalizeId(brokerId)),
    [follows.data, brokerId]
  );

  const followMutation = useMutation({
    mutationFn: async () => {
      if (followItem) return api.delete(`/broker-content/follows/${followItem.id}/`);
      return api.post("/broker-content/follows/", { publisher: brokerId });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["broker-content-follows"] });
      toast.push(followItem ? "Publisher unfollowed." : "Publisher followed.", "success");
    },
    onError: (err) => toast.push(getErrorMessage(err), "error"),
  });

  if (contentQuery.isLoading) return <PageLoader label="Loading publisher profile…" />;
  if (contentQuery.isError) return <div className="mx-auto max-w-3xl px-4 py-20"><Alert title="Publisher unavailable">{getErrorMessage(contentQuery.error)}</Alert></div>;

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
      <Link to="/marketplace/brokers" className="inline-flex items-center gap-1.5 text-xs font-bold text-ink-500 hover:text-ink-900"><ArrowLeft className="h-3.5 w-3.5" /> Broker directory</Link>
      <div className="mt-6 surface p-6 sm:p-8">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="blue"><Users className="mr-1 h-3 w-3" /> Broker publisher</Badge>
              <Badge tone="gray">{rows.length} publication{rows.length === 1 ? "" : "s"}</Badge>
            </div>
            <h1 className="mt-3 font-display text-3xl font-bold tracking-tight text-ink-950">{publisherName}</h1>
            <p className="mt-3 max-w-3xl text-sm leading-relaxed text-ink-500">{publisherDescription}</p>
          </div>
          <Button
            variant={followItem ? "secondary" : "brand"}
            icon={followItem ? Users : UserPlus}
            loading={followMutation.isPending}
            onClick={() => (isAuthenticated ? followMutation.mutate() : navigate("/login", { state: { from: `${location.pathname}${location.search}` } }))}
          >
            {followItem ? "Following" : "Follow publisher"}
          </Button>
        </div>
      </div>

      <section className="mt-10">
        <SectionTitle title="Published content" description="Public educational content and announcements from this publisher." />
        {rows.length ? (
          <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{rows.map((item) => <BrokerContentCard key={item.id || item.slug} item={item} />)}</div>
        ) : (
          <div className="mt-6"><EmptyState icon={BookOpen} title="No public content" description="This publisher has no public content available right now." /></div>
        )}
      </section>
    </div>
  );
}
