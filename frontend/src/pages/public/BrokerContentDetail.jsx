import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Bookmark, BookmarkCheck, MessageSquare, Send, UserPlus, Users } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { formatDate } from "../../lib/format";
import { Alert, Badge, Button, EmptyState, Input, PageLoader, Textarea } from "../../components/ui";

function normalizeId(value) {
  return value === undefined || value === null ? "" : String(value);
}

export default function BrokerContentDetail() {
  const { slug } = useParams();
  const { isAuthenticated, user } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const [enquiry, setEnquiry] = useState({ subject: "", message: "" });
  const [enquiryError, setEnquiryError] = useState("");

  const query = useQuery({
    queryKey: ["public-broker-content-detail", slug],
    queryFn: async () => (await api.get(`/public/broker-content/${slug}/`)).data,
  });

  const saved = useQuery({
    queryKey: ["broker-content-saved"],
    queryFn: async () => (await api.get("/broker-content/saved/?page_size=100")).data,
    enabled: isAuthenticated,
  });
  const follows = useQuery({
    queryKey: ["broker-content-follows"],
    queryFn: async () => (await api.get("/broker-content/follows/?page_size=100")).data,
    enabled: isAuthenticated,
  });

  const content = query.data;
  const publisherId = content?.publisher_id || content?.broker_id || content?.publisher?.id;
  const contentId = content?.id;

  const savedItem = useMemo(
    () => listData(saved.data).find((item) => normalizeId(item.content || item.content_id || item.broker_content) === normalizeId(contentId)),
    [saved.data, contentId]
  );
  const followItem = useMemo(
    () => listData(follows.data).find((item) => normalizeId(item.publisher || item.broker || item.publisher_id || item.broker_id) === normalizeId(publisherId)),
    [follows.data, publisherId]
  );

  const saveMutation = useMutation({
    mutationFn: async () => {
      if (savedItem) return api.delete(`/broker-content/saved/${savedItem.id}/`);
      return api.post("/broker-content/saved/", { content: contentId });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["broker-content-saved"] });
      toast.push(savedItem ? "Content removed from saved items." : "Content saved.", "success");
    },
    onError: (err) => toast.push(getErrorMessage(err), "error"),
  });

  const followMutation = useMutation({
    mutationFn: async () => {
      if (followItem) return api.delete(`/broker-content/follows/${followItem.id}/`);
      return api.post("/broker-content/follows/", { publisher: publisherId });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["broker-content-follows"] });
      toast.push(followItem ? "Publisher unfollowed." : "Publisher followed.", "success");
    },
    onError: (err) => toast.push(getErrorMessage(err), "error"),
  });

  const enquiryMutation = useMutation({
    mutationFn: async (payload) => (await api.post("/broker-content/enquiries/", payload)).data,
    onSuccess: () => {
      setEnquiry({ subject: "", message: "" });
      setEnquiryError("");
      queryClient.invalidateQueries({ queryKey: ["broker-content-enquiries"] });
      toast.push("Enquiry sent to the publisher.", "success");
    },
    onError: (err) => setEnquiryError(getErrorMessage(err)),
  });

  function requireAuth() {
    navigate("/login", { state: { from: `${location.pathname}${location.search}` } });
  }

  function submitEnquiry(event) {
    event.preventDefault();
    setEnquiryError("");
    if (!isAuthenticated) return requireAuth();
    if (!enquiry.subject.trim()) return setEnquiryError("Subject is required.");
    if (!enquiry.message.trim()) return setEnquiryError("Message is required.");
    enquiryMutation.mutate({
      content: contentId,
      publisher: publisherId,
      subject: enquiry.subject.trim(),
      message: enquiry.message.trim(),
    });
  }

  if (query.isLoading) return <PageLoader label="Loading content…" />;
  if (query.isError) return <div className="mx-auto max-w-3xl px-4 py-20"><Alert title="Content unavailable">{getErrorMessage(query.error)}</Alert></div>;
  if (!content) return <div className="mx-auto max-w-3xl px-4 py-20"><EmptyState icon={MessageSquare} title="Content not found" description="This broker content may have been removed or is not publicly available." /></div>;

  const body = content.body || content.content || content.description || "";

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
      <Link to="/marketplace/brokers" className="inline-flex items-center gap-1.5 text-xs font-bold text-ink-500 hover:text-ink-900"><ArrowLeft className="h-3.5 w-3.5" /> Broker directory</Link>
      <div className="mt-6 grid gap-8 lg:grid-cols-[1fr_320px]">
        <article className="surface p-6 sm:p-8">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={content.content_type === "announcement" ? "amber" : "blue"}>{content.content_type === "announcement" ? "Announcement" : "Educational"}</Badge>
            {content.category_name && <Badge tone="gray">{content.category_name}</Badge>}
          </div>
          <h1 className="mt-4 font-display text-3xl font-bold tracking-tight text-ink-950">{content.title}</h1>
          <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-400">
            <span>{content.publisher_name || content.broker_name || "Broker publisher"}</span>
            {content.published_at && <span>Published {formatDate(content.published_at)}</span>}
          </div>
          {content.summary && <p className="mt-5 rounded-2xl bg-ink-50 p-4 text-sm leading-relaxed text-ink-600">{content.summary}</p>}
          <div className="mt-6 whitespace-pre-wrap text-sm leading-relaxed text-ink-700">{body || "No additional details were provided for this content."}</div>
        </article>

        <aside className="space-y-4">
          <div className="surface p-5">
            <p className="text-sm font-bold text-ink-900">Publisher</p>
            <p className="mt-2 text-sm text-ink-700">{content.publisher_name || content.broker_name || "Broker publisher"}</p>
            <p className="mt-2 text-xs leading-relaxed text-ink-500">{content.publisher_description || "Verified broker publisher on INSURECONNECT."}</p>
            <div className="mt-4 flex flex-col gap-2">
              {publisherId ? (
                <Button variant={followItem ? "secondary" : "brand"} size="sm" icon={followItem ? Users : UserPlus} loading={followMutation.isPending} onClick={() => (isAuthenticated ? followMutation.mutate() : requireAuth())}>
                  {followItem ? "Following publisher" : "Follow publisher"}
                </Button>
              ) : null}
              {contentId ? (
                <Button variant="secondary" size="sm" icon={savedItem ? BookmarkCheck : Bookmark} loading={saveMutation.isPending} onClick={() => (isAuthenticated ? saveMutation.mutate() : requireAuth())}>
                  {savedItem ? "Saved" : "Save content"}
                </Button>
              ) : null}
              {publisherId ? <Link to={`/marketplace/brokers/${publisherId}`} className="text-xs font-bold text-brand-700 hover:underline">View publisher profile</Link> : null}
            </div>
            {!isAuthenticated && <p className="mt-3 text-[11px] text-ink-400">Sign in to save content, follow publishers, or send an enquiry.</p>}
          </div>

          <div className="surface p-5">
            <p className="text-sm font-bold text-ink-900">Send an enquiry</p>
            <p className="mt-1 text-xs text-ink-500">Ask the publisher about this content. Do not share payment credentials.</p>
            <form onSubmit={submitEnquiry} className="mt-4 space-y-3">
              {enquiryError && <Alert>{enquiryError}</Alert>}
              <Input label="Subject" required value={enquiry.subject} onChange={(e) => setEnquiry((c) => ({ ...c, subject: e.target.value }))} />
              <Textarea label="Message" required value={enquiry.message} onChange={(e) => setEnquiry((c) => ({ ...c, message: e.target.value }))} />
              <Button type="submit" size="sm" icon={Send} loading={enquiryMutation.isPending} className="w-full">
                {isAuthenticated ? "Send enquiry" : "Sign in to enquire"}
              </Button>
              {isAuthenticated && user?.role !== "customer" && <p className="text-[11px] text-ink-400">Enquiries are available to authenticated accounts; customer accounts are the primary audience.</p>}
            </form>
          </div>
        </aside>
      </div>
    </div>
  );
}
