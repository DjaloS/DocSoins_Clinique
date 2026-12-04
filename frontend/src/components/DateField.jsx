import { useState } from "react";
import { format, parse } from "date-fns";
import { fr } from "date-fns/locale";
import { CalendarDays, X } from "lucide-react";
import { Calendar } from "@/components/ui/calendar";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Button } from "@/components/ui/button";

const toDate = (s) => (s ? parse(s, "yyyy-MM-dd", new Date()) : undefined);
const toStr = (d) => format(d, "yyyy-MM-dd");
const today = () => toStr(new Date());

// Sélecteur de date en français (jj/mm/aaaa) ; valeur échangée au format ISO YYYY-MM-DD.
export const DateField = ({ value, onChange, min, max, birth = false, clearable = false, placeholder = "jj/mm/aaaa", testId, className = "" }) => {
  const [open, setOpen] = useState(false);
  const selected = toDate(value);
  const minD = toDate(min === "today" ? today() : min);
  const maxD = toDate(max === "today" ? today() : max);
  const disabled = [minD && { before: minD }, maxD && { after: maxD }].filter(Boolean);
  const year = new Date().getFullYear();

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <div className={`relative ${className}`}>
        <PopoverTrigger asChild>
          <Button type="button" variant="outline" className="w-full justify-start font-normal h-11 rounded-xl border-[#E2E8F0] text-sm bg-white hover:bg-[#F4F6F8] hover:text-[#0B3A5C] data-[state=open]:bg-white data-[state=open]:border-[#1F5FD1]" data-testid={testId}>
            <CalendarDays className="w-4 h-4 mr-2 text-[#1F5FD1]" />
            <span className={selected ? "text-[#1A2E26]" : "text-[#8A9A92]"} data-testid={testId && `${testId}-value`}>{selected ? format(selected, "dd/MM/yyyy") : placeholder}</span>
          </Button>
        </PopoverTrigger>
        {clearable && selected && (
          <button type="button" onClick={() => onChange("")} className="absolute right-2 top-1/2 -translate-y-1/2 text-[#8A9A92] hover:text-[#C92A2A]" aria-label="Effacer" data-testid={testId && `${testId}-clear`}>
            <X className="w-4 h-4" />
          </button>
        )}
      </div>
      <PopoverContent className="w-auto p-0" align="start">
        <Calendar
          mode="single"
          locale={fr}
          weekStartsOn={1}
          selected={selected}
          defaultMonth={selected || (birth ? new Date(year - 30, 0, 1) : minD)}
          onSelect={(d) => { if (d) { onChange(toStr(d)); setOpen(false); } }}
          disabled={disabled}
          {...(birth ? { captionLayout: "dropdown-buttons", fromYear: year - 110, toYear: year } : {})}
          classNames={birth ? { caption_label: "hidden", caption_dropdowns: "flex gap-2", dropdown: "border border-[#E2E8F0] rounded-md px-1 py-0.5 text-sm bg-white", vhidden: "hidden" } : undefined}
          initialFocus
        />
      </PopoverContent>
    </Popover>
  );
};
