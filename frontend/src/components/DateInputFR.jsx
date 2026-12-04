import { useEffect, useState } from "react";
import { CalendarDays } from "lucide-react";
import { fr } from "date-fns/locale";
import { Popover, PopoverTrigger, PopoverContent } from "@/components/ui/popover";
import { Calendar } from "@/components/ui/calendar";

const toFr = (iso) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : "");
const mask = (v) => {
  const d = v.replace(/\D/g, "").slice(0, 8);
  return [d.slice(0, 2), d.slice(2, 4), d.slice(4)].filter(Boolean).join("/");
};
const pad = (n) => String(n).padStart(2, "0");
const isoOf = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

// Saisie de date JJ/MM/AAAA (clavier ou calendrier) ; valeur échangée au format ISO (AAAA-MM-JJ).
export const DateInputFR = ({ value, onChange, className = "", testId, placeholder = "JJ/MM/AAAA", calendar = false, ...rest }) => {
  const [text, setText] = useState(toFr(value));
  const [open, setOpen] = useState(false);
  useEffect(() => { setText(toFr(value)); }, [value]);
  const change = (e) => {
    const t = mask(e.target.value);
    setText(t);
    if (!t) onChange("");
    else if (t.length === 10) {
      const iso = `${t.slice(6)}-${t.slice(3, 5)}-${t.slice(0, 2)}`;
      const d = new Date(`${iso}T00:00:00Z`);
      if (!Number.isNaN(d.getTime()) && d.toISOString().startsWith(iso)) onChange(iso);
    }
  };
  const input = <input type="text" inputMode="numeric" placeholder={placeholder} value={text} onChange={change} maxLength={10} className={className} data-testid={testId} {...rest} />;
  if (!calendar) return input;
  return (
    <span className="inline-flex items-center gap-1">
      {input}
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <button type="button" aria-label="Ouvrir le calendrier" className="w-10 h-10 inline-flex items-center justify-center rounded-lg border border-[#E2E8F0] text-[#1F5FD1] hover:bg-[#E8EEF9]" data-testid={testId ? `${testId}-calendar` : undefined}><CalendarDays className="w-4 h-4" /></button>
        </PopoverTrigger>
        <PopoverContent className="w-auto p-0" align="end">
          <Calendar mode="single" locale={fr} weekStartsOn={1} selected={value ? new Date(`${value}T12:00:00`) : undefined} defaultMonth={value ? new Date(`${value}T12:00:00`) : undefined}
            onSelect={(d) => { onChange(d ? isoOf(d) : ""); setOpen(false); }} />
        </PopoverContent>
      </Popover>
    </span>
  );
};
