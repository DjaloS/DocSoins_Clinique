import { useEffect, useState } from "react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatDateFr } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Star, Loader2, MessageSquareReply, EyeOff, Eye } from "lucide-react";
import { toast } from "sonner";

const fmtAvg = (v) => Number(v).toFixed(1).replace(".", ",");

// « 4,8 · 23 avis » ou badge « Nouveau » sans avis.
export const RatingBadge = ({ d, small }) => (
  d.review_count > 0
    ? <span className={`inline-flex items-center gap-1 font-semibold text-[#1A2E26] ${small ? "text-xs" : "text-sm"}`} data-testid="rating-badge"><Star className={`${small ? "w-3.5 h-3.5" : "w-4 h-4"} fill-[#E09F00] text-[#E09F00]`} />{fmtAvg(d.rating_avg)} · {d.review_count} avis</span>
    : <span className="inline-flex items-center rounded-full bg-[#E6F4EE] text-[#0A6E4F] px-2 py-0.5 text-xs font-semibold" data-testid="rating-new-badge">Nouveau</span>
);

const Stars = ({ value }) => <span className="inline-flex">{[1, 2, 3, 4, 5].map((i) => <Star key={i} className={`w-3.5 h-3.5 ${i <= value ? "fill-[#E09F00] text-[#E09F00]" : "text-[#CBD5E1]"}`} />)}</span>;

const ReviewItem = ({ r, children }) => (
  <div className="border-b border-[#F0F3F1] last:border-0 py-3" data-testid={`review-${r.id}`}>
    <div className="flex items-center justify-between gap-2 text-sm"><span className="font-medium text-[#1A2E26]">{r.patient_name}</span><Stars value={r.rating} /></div>
    <div className="text-xs text-[#5A6E65]">{formatDateFr(r.created_at)}{r.doctor_name ? ` · ${r.doctor_name}` : ""}{r.hidden ? " · Masqué" : ""}</div>
    {r.comment && <p className="text-sm text-[#1A2E26] mt-1">{r.comment}</p>}
    {r.reply && <p className="text-sm bg-[#F7FAF8] border-l-2 border-[#0A6E4F] pl-3 py-1.5 mt-2 text-[#5A6E65]" data-testid={`review-reply-${r.id}`}><b className="text-[#0A6E4F]">Réponse du praticien :</b> {r.reply}</p>}
    {children}
  </div>
);

export const PublicReviews = ({ doctorId }) => {
  const [items, setItems] = useState([]);
  useEffect(() => { api.get(`/reviews/doctor/${doctorId}`).then(({ data }) => setItems(data.items)).catch(() => {}); }, [doctorId]);
  if (!items.length) return null;
  return (
    <section className="bg-white rounded-2xl border border-[#E2E8F0] p-5 mt-6" data-testid="public-reviews">
      <h2 className="font-heading font-semibold text-[#1A2E26] text-base md:text-lg mb-1">Avis certifiés</h2>
      <p className="text-xs text-[#5A6E65] mb-2">Laissés uniquement par des patients après une consultation terminée.</p>
      {items.map((r) => <ReviewItem key={r.id} r={r} />)}
    </section>
  );
};

export const ReviewForm = ({ appt, onDone }) => {
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const send = async () => {
    setBusy(true);
    try { await api.post("/reviews", { appointment_id: appt.id, rating, comment }); toast.success("Merci pour votre avis"); onDone(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
    finally { setBusy(false); }
  };
  return (
    <div className="rounded-xl border border-[#E2E8F0] p-4 space-y-3" data-testid="review-form">
      <p className="font-semibold text-sm text-[#1A2E26]">Notez votre consultation</p>
      <div className="flex gap-1">{[1, 2, 3, 4, 5].map((i) => (
        <button key={i} type="button" onClick={() => setRating(i)} aria-label={`${i} étoile${i > 1 ? "s" : ""}`} className="w-12 h-12 flex items-center justify-center rounded-xl hover:bg-[#FFF7E0]" data-testid={`review-star-${i}`}>
          <Star className={`w-7 h-7 ${i <= rating ? "fill-[#E09F00] text-[#E09F00]" : "text-[#CBD5E1]"}`} />
        </button>))}</div>
      <Textarea value={comment} onChange={(e) => setComment(e.target.value)} maxLength={600} placeholder="Commentaire (facultatif)" data-testid="review-comment" />
      <Button onClick={send} disabled={!rating || busy} className="w-full min-h-[48px] bg-[#0A6E4F] hover:bg-[#00432A] text-white" data-testid="review-submit">{busy ? <Loader2 className="w-4 h-4 animate-spin" /> : "Publier mon avis"}</Button>
    </div>
  );
};

const ReplyBox = ({ r, onSaved }) => {
  const [text, setText] = useState("");
  const save = async () => {
    try { await api.post(`/reviews/${r.id}/reply`, { reply: text }); toast.success("Réponse publiée"); onSaved(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  return (
    <div className="mt-2 flex flex-col sm:flex-row gap-2">
      <Textarea value={text} onChange={(e) => setText(e.target.value)} placeholder="Répondre publiquement…" className="min-h-[48px]" data-testid={`reply-input-${r.id}`} />
      <Button onClick={save} disabled={text.trim().length < 2} className="min-h-[48px] bg-[#0A6E4F] hover:bg-[#00432A] text-white" data-testid={`reply-submit-${r.id}`}><MessageSquareReply className="w-4 h-4 mr-1" />Répondre</Button>
    </div>
  );
};

export const DoctorReviewsPanel = () => {
  const [items, setItems] = useState(null);
  const load = () => api.get("/reviews/mine-as-doctor").then(({ data }) => setItems(data.items)).catch(() => setItems([]));
  useEffect(() => { load(); }, []);
  return (
    <section className="bg-white rounded-2xl border border-[#E2E8F0] p-5" data-testid="doctor-reviews-panel">
      <h2 className="font-heading font-semibold text-[#1A2E26] text-base md:text-lg mb-2">Avis patients</h2>
      {items?.length === 0 && <p className="text-sm text-[#5A6E65]">Aucun avis pour le moment.</p>}
      {items?.map((r) => <ReviewItem key={r.id} r={r}>{!r.reply && <ReplyBox r={r} onSaved={load} />}</ReviewItem>)}
    </section>
  );
};

export const AdminReviewsPanel = () => {
  const [items, setItems] = useState(null);
  const load = () => api.get("/admin/reviews").then(({ data }) => setItems(data.items)).catch(() => setItems([]));
  useEffect(() => { load(); }, []);
  const toggle = async (r) => {
    try { await api.patch(`/admin/reviews/${r.id}`, { hidden: !r.hidden }); load(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  return (
    <section className="bg-white rounded-2xl border border-[#E2E8F0] p-5" data-testid="admin-reviews-panel">
      <h2 className="font-heading font-semibold text-[#1A2E26] text-base md:text-lg mb-2">Modération des avis</h2>
      {items?.length === 0 && <p className="text-sm text-[#5A6E65]">Aucun avis.</p>}
      {items?.map((r) => (
        <ReviewItem key={r.id} r={r}>
          <Button variant="outline" onClick={() => toggle(r)} className={`mt-2 min-h-[48px] ${r.hidden ? "" : "border-[#C92A2A] text-[#C92A2A]"}`} data-testid={`review-toggle-${r.id}`}>
            {r.hidden ? <><Eye className="w-4 h-4 mr-1" />Réafficher</> : <><EyeOff className="w-4 h-4 mr-1" />Masquer (abusif)</>}
          </Button>
        </ReviewItem>
      ))}
    </section>
  );
};
