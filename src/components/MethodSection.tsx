// ============================================================
// ODIN — Método (adendo editorial) · sem IA
// Replica no dashboard os três blocos de método do site odin.hubstry.dev:
// OSINT, múltiplas hélices da inovação e Regra de Chatham House.
// Texto estático, bilíngue (PT/EN), sem dados calculados e sem rede.
// ============================================================
import { useEffect, useState } from "react";
import { BookOpen, ChevronDown, Search, Network, ShieldCheck, ExternalLink } from "lucide-react";
import { getLocale, subscribe } from "@/i18n";

type Bi = { pt: string; en: string };

interface MethodBlock {
  id: string;
  icon: typeof BookOpen;
  title: Bi;
  paragraphs: Bi[];
  items?: Bi[];
}

const BLOCKS: MethodBlock[] = [
  {
    id: "osint",
    icon: Search,
    title: { pt: "Tese e método: OSINT", en: "Thesis and method: OSINT" },
    paragraphs: [
      {
        pt: "OSINT (Open Source Intelligence, inteligência de fontes abertas) é o método de base do ODIN. Ele trabalha só com informação pública.",
        en: "OSINT (Open Source Intelligence) is ODIN's base method. It works only with public information.",
      },
      {
        pt: "O documento primário vem antes das fontes institucionais, acadêmicas ou analíticas. Cada edição separa fato verificável, inferência e tese editorial.",
        en: "The primary document comes before institutional, academic or analytical sources. Each edition separates verifiable fact, inference and editorial thesis.",
      },
      {
        pt: "Limites: o OSINT não substitui auditoria forense, perícia técnica nem parecer jurídico individualizado.",
        en: "Limits: OSINT does not replace a forensic audit, a technical expert report or an individual legal opinion.",
      },
    ],
    items: [
      { pt: "Identificar", en: "Identify" },
      { pt: "Coletar", en: "Collect" },
      { pt: "Cruzar", en: "Cross-check" },
      { pt: "Classificar", en: "Classify" },
    ],
  },
  {
    id: "helices",
    icon: Network,
    title: { pt: "Múltiplas hélices da inovação", en: "Multiple helices of innovation" },
    paragraphs: [
      {
        pt: "Cada tema é lido pelas hélices da inovação. Cada hélice acrescenta um ator à anterior.",
        en: "Each topic is read through the helices of innovation. Each helix adds one actor to the previous one.",
      },
      {
        pt: "A leitura Overall 720° coordena essas dimensões com normas, dados, infraestrutura e evidência.",
        en: "The Overall 720° reading coordinates these dimensions with norms, data, infrastructure and evidence.",
      },
    ],
    items: [
      { pt: "Tripla: Estado, universidade e indústria", en: "Triple: state, university and industry" },
      { pt: "Quádrupla: + sociedade civil", en: "Quadruple: + civil society" },
      { pt: "Quíntupla: + meio ambiente natural", en: "Quintuple: + natural environment" },
    ],
  },
  {
    id: "chatham",
    icon: ShieldCheck,
    title: { pt: "Regra de Chatham House", en: "Chatham House Rule" },
    paragraphs: [
      {
        pt: "Conversas de bastidor seguem a Regra de Chatham House quando os participantes a combinam antes.",
        en: "Background conversations follow the Chatham House Rule when participants agree to it beforehand.",
      },
      {
        pt: "A informação pode ser usada. A identidade e a filiação de quem falou não são reveladas.",
        en: "The information may be used. The identity and affiliation of the speaker are not disclosed.",
      },
      {
        pt: "A regra não é o mesmo que “off the record” (em off), em que a informação não pode ser publicada.",
        en: "The rule is not the same as “off the record”, where the information cannot be published.",
      },
    ],
  },
];

export default function MethodSection() {
  const [, forceUpdate] = useState(0);
  useEffect(() => {
    const unsub = subscribe(() => forceUpdate((v) => v + 1));
    return () => { unsub(); };
  }, []);
  const locale = getLocale();
  const tr = (b: Bi) => (locale === "pt" ? b.pt : b.en);

  return (
    <section id="metodo" className="bg-[#050505] border-t border-[#1a1a1a] scroll-mt-20" data-method-section>
      <div className="max-w-[1440px] mx-auto px-4 py-8">
        <details className="group border border-[#00FFFF]/15 bg-[#00FFFF]/[0.03]">
          <summary className="list-none cursor-pointer select-none px-4 py-3 flex items-center justify-between gap-3 hover:bg-[#00FFFF]/5 transition-colors">
            <div className="flex items-center gap-2 min-w-0 flex-wrap">
              <BookOpen size={12} className="text-[#00FFFF] shrink-0" />
              <span className="text-[9px] font-mono uppercase tracking-widest text-[#00FFFF]">
                {locale === "pt" ? "Método ODIN" : "ODIN method"}
              </span>
              <span className="text-[8px] font-mono text-[#444]">
                · {locale === "pt" ? "OSINT · hélices da inovação · Chatham House" : "OSINT · innovation helices · Chatham House"}
              </span>
            </div>
            <ChevronDown size={14} className="text-[#555] transition-transform group-open:rotate-180 shrink-0" />
          </summary>

          <div className="px-4 pb-5 pt-2 grid grid-cols-1 md:grid-cols-3 gap-6">
            {BLOCKS.map((block) => {
              const Icon = block.icon;
              return (
                <article key={block.id} data-method-block={block.id}>
                  <div className="flex items-center gap-2 mb-3">
                    <Icon size={11} className="text-[#00FFFF]" />
                    <h3 className="text-[10px] font-mono uppercase tracking-widest text-[#bbb]">{tr(block.title)}</h3>
                  </div>
                  {block.paragraphs.map((p, i) => (
                    <p key={i} className="text-[11px] text-[#999] leading-relaxed mb-2">{tr(p)}</p>
                  ))}
                  {block.items && (
                    <ul className="mt-2 space-y-1">
                      {block.items.map((item, i) => (
                        <li key={i} className="text-[10px] font-mono text-[#777] border-l border-[#00FFFF]/30 pl-2">{tr(item)}</li>
                      ))}
                    </ul>
                  )}
                </article>
              );
            })}
          </div>

          <div className="px-4 pb-4">
            <a
              href="https://odin.hubstry.dev/#tese"
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-[9px] font-mono text-[#00FFFF]/60 hover:text-[#00FFFF] transition-colors"
            >
              {locale === "pt" ? "Método completo em odin.hubstry.dev" : "Full method at odin.hubstry.dev"}
              <ExternalLink size={9} />
            </a>
          </div>
        </details>
      </div>
    </section>
  );
}
