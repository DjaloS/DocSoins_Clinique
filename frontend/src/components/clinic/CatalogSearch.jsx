import { useEffect, useRef, useState } from "react";
import api from "@/lib/api";
import { INPUT } from "@/components/clinic/ClinicUi";

export const Bold = ({ text, match }) => {
  if (!match) return <>{text}</>;
  const [a, b] = match;
  return <>{text.slice(0, a)}<b className="font-bold text-[#0B3A5C]">{text.slice(a, b)}</b>{text.slice(b)}</>;
};

// Recherche instantanée dans un catalogue de la clinique (classement côté serveur).
export const CatalogSearch = ({ kind, placeholder, onPick, render, empty, testId, suggest = true }) => {
  const [q, setQ] = useState("");
  const [items, setItems] = useState([]);
  const seq = useRef(0);
  useEffect(() => {
    const n = ++seq.current;
    const t = setTimeout(() => api.get(`/clinic/catalog/${kind}`, { params: { q } }).then(({ data }) => n === seq.current && setItems(data.items)).catch(() => {}), q ? 120 : 0);
    return () => clearTimeout(t);
  }, [q, kind]);
  return (
    <div data-testid={testId}>
      <input className={INPUT} value={q} onChange={(e) => setQ(e.target.value)} placeholder={placeholder} data-testid={`${testId}-input`} />
      {!q && suggest && items.length > 0 && <p className="text-[12px] text-[#5F7085] mt-2">Fréquents</p>}
      <div className="mt-1 max-h-[220px] overflow-y-auto">
        {(q || suggest ? items : []).map((i) => <button key={i.id} type="button" onClick={() => { onPick(i); setQ(""); }} className="w-full text-left px-2.5 py-2 rounded-lg text-[13.5px] text-[#34506B] hover:bg-[#EEF3FC]" data-testid={`${testId}-item-${i.id}`}>
          <Bold text={i.name} match={i.match} />{render && <span className="text-[12px] text-[#5F7085]"> · {render(i)}</span>}</button>)}
        {q && !items.length && empty(q)}
      </div>
    </div>
  );
};

export const printSheet = (title, header, patient, lines) => {
  const w = window.open("", "_blank", "width=720,height=900");
  if (!w) return;
  const rows = lines.map((l) => `<li><b>${l.name}</b>${l.detail ? `<br/><span>${l.detail}</span>` : ""}</li>`).join("");
  w.document.write(`<html><head><title>${title}</title><style>body{font-family:Poppins,Arial,sans-serif;color:#0B3A5C;padding:32px}h1{font-size:20px;margin:0}.bar{height:4px;background:linear-gradient(90deg,#1F5FD1 33%,#F2A516 33% 66%,#0B3A5C 66%);margin:14px 0}h2{letter-spacing:6px;text-align:center;font-size:16px}li{margin:10px 0;font-size:14px}span{color:#34506B}</style></head><body>
    <h1>${header.name}</h1><p>${header.address || ""}</p><div class="bar"></div><p>Patient : <b>${patient}</b> · ${new Date().toLocaleDateString("fr-FR")}</p><h2>${title.toUpperCase()}</h2><ol>${rows}</ol>
    <script>window.onload=function(){window.print();}</script></body></html>`);
  w.document.close();
};
