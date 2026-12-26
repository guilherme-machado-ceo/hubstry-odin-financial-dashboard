// ============================================================
// GOLD & OIL DATA ENGINE v2.4
// Sources: World Gold Council (IMF IFS data) for gold. Oil moved to openMarkets.ts (EIA via FRED, PR 2c).
// ============================================================

export interface GoldReserve { year: number; China: number; Russia: number; India: number; Brazil: number; Turkey: number; Poland: number; }
export interface GoldShare { flag: string; country: string; countryPt: string; pct2025: number; }
export interface ContextBannerData { tag: string; tagPt: string; headline: string; headlinePt: string; summary: string; summaryPt: string; source: string; sourceUrl: string; date: string; datePt?: string; }

// Fonte: World Gold Council, "Quarterly time series on world official gold
// reserves since 2000" (dados do FMI IFS), atualizado em set/2026. Posição de
// fim de período (Q4 de cada ano), em toneladas, 1 casa decimal. Uso de extrato
// limitado com citação, conforme os termos do WGC. Auditoria: dataAudit.ts.
export const goldReserves: GoldReserve[] = [
  { year: 2015, China: 1762.3, Russia: 1414.5, India: 557.7, Brazil: 67.2, Turkey: 116.1, Poland: 102.9 },
  { year: 2016, China: 1842.6, Russia: 1615.2, India: 557.8, Brazil: 67.3, Turkey: 116.1, Poland: 103.0 },
  { year: 2017, China: 1842.6, Russia: 1838.8, India: 558.1, Brazil: 67.3, Turkey: 202.0, Poland: 103.0 },
  { year: 2018, China: 1852.5, Russia: 2113.0, India: 600.4, Brazil: 67.4, Turkey: 253.5, Poland: 128.6 },
  { year: 2019, China: 1948.3, Russia: 2271.2, India: 635.0, Brazil: 67.4, Turkey: 379.0, Poland: 228.6 },
  { year: 2020, China: 1948.3, Russia: 2298.5, India: 676.6, Brazil: 67.4, Turkey: 394.6, Poland: 228.7 },
  { year: 2021, China: 1948.3, Russia: 2301.6, India: 754.1, Brazil: 129.7, Turkey: 394.2, Poland: 230.8 },
  { year: 2022, China: 2010.5, Russia: 2332.7, India: 787.4, Brazil: 129.7, Turkey: 541.8, Poland: 228.7 },
  { year: 2023, China: 2235.4, Russia: 2332.7, India: 803.6, Brazil: 129.7, Turkey: 540.2, Poland: 358.7 },
  { year: 2024, China: 2279.6, Russia: 2332.7, India: 876.2, Brazil: 129.7, Turkey: 587.6, Poland: 448.2 },
  { year: 2025, China: 2306.3, Russia: 2326.5, India: 880.3, Brazil: 172.4, Turkey: 614.3, Poland: 550.2 },
];

// Ouro como % das reservas totais ao fim de 2025 (Q4 2025), mesma fonte WGC/FMI IFS.
// A Rússia não aparece: o WGC não publica o total de reservas russas na série.
export const goldShare: GoldShare[] = [
  { flag: "TR", country: "Turkey", countryPt: "Turquia", pct2025: 54.6 },
  { flag: "PL", country: "Poland", countryPt: "Polonia", pct2025: 28.4 },
  { flag: "ZA", country: "South Africa", countryPt: "Africa do Sul", pct2025: 23.2 },
  { flag: "IN", country: "India", countryPt: "India", pct2025: 17.7 },
  { flag: "CN", country: "China", countryPt: "China", pct2025: 8.6 },
  { flag: "BR", country: "Brazil", countryPt: "Brasil", pct2025: 6.8 },
  { flag: "MX", country: "Mexico", countryPt: "Mexico", pct2025: 6.6 },
  { flag: "US", country: "United States", countryPt: "Estados Unidos", pct2025: 82.4 },
];

export const contextBanner: ContextBannerData = {
  tag: "GEOPOLITICAL ECONOMY",
  tagPt: "ECONOMIA GEOPOLITICA",
  headline: "Brazil debuts in Panda Bonds, raising RMB 4.5 billion in China",
  headlinePt: "Brasil estreia em Panda Bonds e capta RMB 4,5 bilhões na China",
  summary: "On Dec 10, 2026, Brazil's National Treasury released the result of the first Brazilian sovereign bond issuance in China's domestic market: RMB 4.5 billion, below the RMB 5 billion ceiling announced on Dec 8. It comprises RMB 3.9 billion maturing on Dec 17, 2029, with a 2.60% annual coupon, and RMB 600 million maturing on Dec 17, 2031, with a 2.99% annual coupon. The release set financial settlement for Dec 17, 2026. According to the Treasury, it is the first issuance by a Latin American sovereign and the second-largest sovereign debut in this market. Analysis of the offering in ODIN News Ed. 019.",
  summaryPt: "O Tesouro Nacional divulgou em 10/12/2026 o resultado da primeira emissão de títulos soberanos brasileiros no mercado doméstico chinês: RMB 4,5 bilhões, abaixo do teto de RMB 5 bilhões anunciado em 08/12. São RMB 3,9 bilhões com vencimento em 17/12/2029 e cupom de 2,60% ao ano, e RMB 600 milhões com vencimento em 17/12/2031 e cupom de 2,99% ao ano. O comunicado fixou a liquidação financeira para 17/12/2026. Segundo o Tesouro, é a primeira emissão de um soberano da América Latina e a segunda maior estreia soberana nesse mercado. Análise da oferta na Ed. 019 do ODIN News.",
  source: "Tesouro Nacional, via Agência Gov (10/12/2026)",
  sourceUrl: "https://agenciagov.ebc.com.br/noticias/202612/brasil-anuncia-resultado-de-sua-primeira-emissao-no-mercado-domestico-chines-1",
  date: "December 10, 2026",
  datePt: "10 dez 2026",
};
