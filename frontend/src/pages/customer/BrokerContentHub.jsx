import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Bookmark, BookmarkX, MessageSquare, Send, UserMinus, Users } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { useToast } from "../../context/ToastContext";
import { formatDate } from "../../lib/format";
import { Alert, Button, EmptyState, Input, Modal, PageHeader, PageLoader, SectionTitle, Select, Textarea } from "../../components/ui";

function normalizeId(value) {
  return value === undefined || value === null ? "" : String(value);
}

export default function BrokerContentHub() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [enquiryOpen, setEnquiryOpen] = useState(false);
  const [enquiryForm, setEnquiryForm] = useState({ publisher: "", content: "", subject: "", message: "" });
  const [enquiryError, setEnquiryError] = useState("");

  const savedQuery = useQuery({
    queryKey: ["broker-content-saved"],
    queryFn: async () => (await api.get("/broker-content/saved/?page_size=100")).data,
  });
  const followsQuery = useQuery({
    queryKey: ["broker-content-follows"],
    queryFn: async () => (await api.get("/broker-content/follows/?page_size=100")).data,
  });
  const enquiriesQuery = useQuery({
    queryKey: ["broker-content-enquiries"],
    queryFn: async () => (await api.get("/broker-content/enquiries/?page_size=100")).data,
  });

  const saved = useMemo(() => listData(savedQuery.data), [savedQuery.data]);
  const follows = useMemo(() => listData(followsQuery.data), [followsQuery.data]);
  const enquiries = useMemo(() => listData(enquiriesQuery.data), [enquiriesQuery.data]);

  const publisherOptions = follows
    .map((item) => ({
      value: normalizeId(item.publisher || item.broker || item.publisher_id || item.broker_id),
      label: item.publisher_name || item.broker_name || item.publisher?.name || "Publisher",
    }))
    .filter((item) => item.value);

  const contentOptions = saved
    .map((item) => {
      const content = item.content_detail || item.content || item.broker_content_detail || {};
      const id = normalizeId(content.id || item.content || item.content_id || item.broker_content);
      const title = content.title || item.content_title || "Saved content";
      return { value: id, label: title };
    })
    .filter((item) => item.value);

  const removeSaved = useMutation({
    mutationFn: async (id) => api.delete(`/broker-content/saved/${id}/`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["broker-content-saved"] });
      toast.push("Saved content removed.", "success");
    },
    onError: (err) => toast.push(getErrorMessage(err), "error"),
  });

  const unfollow = useMutation({
    mutationFn: async (id) => api.delete(`/broker-content/follows/${id}/`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["broker-content-follows"] });
      toast.push("Publisher unfollowed.", "success");
    },
    onError: (err) => toast.push(getErrorMessage(err), "error"),
  });

  const createEnquiry = useMutation({
    mutationFn: async (payload) => (await api.post("/broker-content/enquiries/", payload)).data,
    onSuccess: () => {
      setEnquiryOpen(false);
      setEnquiryForm({ publisher: "", content: "", subject: "", message: "" });
      setEnquiryError("");
      queryClient.invalidateQueries({ queryKey: ["broker-content-enquiries"] });
      toast.push("Enquiry sent.", "success");
    },
    onError: (err) => setEnquiryError(getErrorMessage(err)),
  });

  function submitEnquiry(event) {
    event.preventDefault();
    setEnquiryError("");
    if (!enquiryForm.publisher) return setEnquiryError("Select a publisher.");
    if (!enquiryForm.subject.trim()) return setEnquiryError("Subject is required.");
    if (!enquiryForm.message.trim()) return setEnquiryError("Message is required.");
    const payload = {
      publisher: enquiryForm.publisher,
      subject: enquiryForm.subject.trim(),
      message: enquiryForm.message.trim(),
    };
    if (enquiryForm.content) payload.content = enquiryForm.content;
    createEnquiry.mutate(payload);
  }

  const loading = savedQuery.isLoading || followsQuery.isLoading || enquiriesQuery.isLoading;
  const error = savedQuery.error || followsQuery.error || enquiriesQuery.error;
  if (loading) return <PageLoader label="Loading broker content…" />;

  return (
    <div>
      <PageHeader
        eyebrow="Customer workspace"
        title="Saved broker content & enquiries"
        description="Track saved educational content, followed publishers, and enquiries you have sent to broker publishers."
        actions={<Button icon={Send} onClick={() => { setEnquiryError(""); setEnquiryOpen(true); }}>New enquiry</Button>}
      />

      {error && <div className="mb-5"><Alert title="Some broker content could not be loaded">{getErrorMessage(error)}</Alert></div>}

      <div className="grid gap-6 xl:grid-cols-2">
        <section className="surface p-5 sm:p-6">
          <SectionTitle title="Saved content" description="Content you saved for later." />
          <div className="mt-4 space-y-3">
            {saved.length ? saved.map((item) => {
              const content = item.content_detail || item.broker_content_detail || {};
              const id = normalizeId(content.id || item.content || item.content_id || item.broker_content);
              const title = content.title || item.content_title || "Saved content";
              const slug = content.slug || item.content_slug;
              return (
                <div key={item.id} className="flex items-start justify-between gap-3 rounded-2xl border border-ink-100 p-4">
                  <div>
                    <p className="text-sm font-bold text-ink-900">{title}</p>
                    <p className="mt-1 text-xs text-ink-500">{content.publisher_name || item.publisher_name || "Broker publisher"}{item.created_at ? ` · Saved ${formatDate(item.created_at)}` : ""}</p>
                    {slug || id ? <Link to={slug ? `/marketplace/broker-content/${slug}` : "/marketplace/brokers"} className="mt-2 inline-block text-xs font-bold text-brand-700 hover:underline">View content</Link> : null}
                  </div>
                  <Button size="sm" variant="secondary" icon={BookmarkX} loading={removeSaved.isPending} onClick={() => removeSaved.mutate(item.id)}>Remove</Button>
                </div>
              );
            }) : <EmptyState icon={Bookmark} title="No saved content" description="Save broker educational content or announcements from the public marketplace." action={<Link to="/marketplace/brokers"><Button size="sm" variant="secondary">Browse broker content</Button></Link>} />}
          </div>
        </section>

        <section className="surface p-5 sm:p-6">
          <SectionTitle title="Followed publishers" description="Publishers you follow for updates." />
          <div className="mt-4 space-y-3">
            {follows.length ? follows.map((item) => {
              const publisherId = normalizeId(item.publisher || item.broker || item.publisher_id || item.broker_id);
              const name = item.publisher_name || item.broker_name || item.publisher?.name || "Publisher";
              return (
                <div key={item.id} className="flex items-start justify-between gap-3 rounded-2xl border border-ink-100 p-4">
                  <div>
                    <p className="text-sm font-bold text-ink-900">{name}</p>
                    <p className="mt-1 text-xs text-ink-500">{item.created_at ? `Following since ${formatDate(item.created_at)}` : "Following"}</p>
                    {publisherId ? <Link to={`/marketplace/brokers/${publisherId}`} className="mt-2 inline-block text-xs font-bold text-brand-700 hover:underline">Publisher profile</Link> : null}
                  </div>
                  <Button size="sm" variant="secondary" icon={UserMinus} loading={unfollow.isPending} onClick={() => unfollow.mutate(item.id)}>Unfollow</Button>
                </div>
              );
            }) : <EmptyState icon={Users} title="No followed publishers" description="Follow broker publishers to keep track of their public content." action={<Link to="/marketplace/brokers"><Button size="sm" variant="secondary">Find publishers</Button></Link>} />}
          </div>
        </section>
      </div>

      <section className="surface mt-6 p-5 sm:p-6">
        <SectionTitle title="Enquiries" description="Messages sent to broker publishers." />
        <div className="mt-4 space-y-3">
          {enquiries.length ? enquiries.map((item) => (
            <div key={item.id} className="rounded-2xl border border-ink-100 p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-sm font-bold text-ink-900">{item.subject || "Enquiry"}</p>
                  <p className="mt-1 text-xs text-ink-500">{item.publisher_name || item.broker_name || "Publisher"}{item.created_at ? ` · ${formatDate(item.created_at)}` : ""}</p>
                </div>
                {item.status && <span className="rounded-full bg-ink-100 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide text-ink-600">{item.status}</span>}
              </div>
              <p className="mt-3 whitespace-pre-wrap text-xs leading-relaxed text-ink-600">{item.message}</p>
            </div>
          )) : <EmptyState icon={MessageSquare} title="No enquiries yet" description="Send an enquiry from broker content when you need more information." />}
        </div>
      </section>

      <Modal open={enquiryOpen} onClose={() => setEnquiryOpen(false)} title="Send enquiry" description="Contact a followed publisher. Do not include payment credentials." footer={<><Button variant="secondary" onClick={() => setEnquiryOpen(false)}>Cancel</Button><Button onClick={submitEnquiry} loading={createEnquiry.isPending} icon={Send}>Send enquiry</Button></>}>
        <form onSubmit={submitEnquiry} className="space-y-4">
          {enquiryError && <Alert>{enquiryError}</Alert>}
          <Select label="Publisher" required value={enquiryForm.publisher} onChange={(e) => setEnquiryForm((c) => ({ ...c, publisher: e.target.value }))} placeholder="Select a publisher" options={publisherOptions} />
          <Select label="Related saved content" value={enquiryForm.content} onChange={(e) => setEnquiryForm((c) => ({ ...c, content: e.target.value }))} placeholder="Optional" options={contentOptions} />
          <Input label="Subject" required value={enquiryForm.subject} onChange={(e) => setEnquiryForm((c) => ({ ...c, subject: e.target.value }))} />
          <Textarea label="Message" required value={enquiryForm.message} onChange={(e) => setEnquiryForm((c) => ({ ...c, message: e.target.value }))} />
        </form>
      </Modal>
    </div>
  );
}
