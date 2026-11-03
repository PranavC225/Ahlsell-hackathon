/* Product illustrations for article categories (Apple-style "product shot" icons, drawn as SVG).
   window.GLASS_ICONS.svg(cat) -> SVG string; window.GLASS_ICONS.categorise(row) -> category key. */
(function () {
  const defs = `<defs>
    <linearGradient id="steel" x1="0" x2="1"><stop offset="0" stop-color="#9aa3b5"/><stop offset=".45" stop-color="#eef1f6"/><stop offset=".7" stop-color="#c3c9d6"/><stop offset="1" stop-color="#8a93a6"/></linearGradient>
    <linearGradient id="white" x1="0" x2="1"><stop offset="0" stop-color="#dfe3ec"/><stop offset=".5" stop-color="#ffffff"/><stop offset="1" stop-color="#d4d9e4"/></linearGradient>
    <linearGradient id="glass" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#cfe0ff"/><stop offset=".5" stop-color="#8ea2ff"/><stop offset="1" stop-color="#3d5afe"/></linearGradient>
    <linearGradient id="navy" x1="0" x2="1"><stop offset="0" stop-color="#0b1020"/><stop offset=".5" stop-color="#2a3352"/><stop offset="1" stop-color="#0b1020"/></linearGradient>
    <linearGradient id="wood" x1="0" x2="1"><stop offset="0" stop-color="#c79a63"/><stop offset=".5" stop-color="#e8c595"/><stop offset="1" stop-color="#b98952"/></linearGradient>
    <radialGradient id="shadow"><stop offset="0" stop-color="#0b1020" stop-opacity=".22"/><stop offset="1" stop-color="#0b1020" stop-opacity="0"/></radialGradient>
  </defs>`;
  const sh = (cx, w) => `<ellipse cx="${cx || 60}" cy="84" rx="${w || 34}" ry="4" fill="url(#shadow)"/>`;
  const ART = {
    mirror: `${sh()}<rect x="34" y="6" width="52" height="74" rx="6" fill="url(#steel)"/><rect x="37" y="9" width="46" height="68" rx="4" fill="url(#glass)"/><path d="M42 16 58 12 44 60z" fill="#fff" opacity=".35"/><circle cx="37" cy="12" r="2" fill="#6b7489"/><circle cx="83" cy="12" r="2" fill="#6b7489"/><circle cx="37" cy="74" r="2" fill="#6b7489"/><circle cx="83" cy="74" r="2" fill="#6b7489"/>`,
    soap: `${sh(60, 24)}<rect x="40" y="10" width="40" height="64" rx="10" fill="url(#white)" stroke="#c9cfdc"/><rect x="47" y="22" width="26" height="22" rx="5" fill="#e6eaff"/><path d="M50 40c3-8 17-8 20 0" fill="none" stroke="#8ea2ff" stroke-width="3"/><rect x="50" y="58" width="20" height="8" rx="3" fill="url(#navy)"/><path d="M60 74v6" stroke="#8a93a6" stroke-width="3" stroke-linecap="round"/><circle cx="60" cy="13" r="1.5" fill="#c8ff3d"/>`,
    towel: `${sh(60, 34)}<rect x="28" y="8" width="64" height="62" rx="9" fill="url(#steel)"/><rect x="34" y="14" width="52" height="40" rx="5" fill="#e9edf4" opacity=".7"/><rect x="40" y="60" width="40" height="5" rx="2.5" fill="#5b6478"/><path d="M44 65h32v10c0 3-3 5-6 5H50c-3 0-6-2-6-5z" fill="#fff" stroke="#d4d9e4"/><circle cx="60" cy="34" r="4" fill="#5b6478"/>`,
    toilet: `${sh(58, 30)}<rect x="22" y="22" width="10" height="34" rx="3" fill="url(#steel)"/><path d="M32 30h18" stroke="url(#steel)" stroke-width="6" stroke-linecap="round"/><circle cx="68" cy="40" r="22" fill="url(#white)" stroke="#d4d9e4"/><circle cx="68" cy="40" r="8" fill="#c3c9d6"/><circle cx="68" cy="40" r="4" fill="#8a93a6"/><path d="M68 62v14c0 2-2 4-4 4h-4" fill="#fff" stroke="#d4d9e4" stroke-width="3"/>`,
    hooks: `${sh(60, 44)}<rect x="12" y="24" width="96" height="16" rx="4" fill="url(#wood)"/>${[28, 52, 76, 96].map((x) => `<path d="M${x} 32v18c0 6 8 6 8 0" fill="none" stroke="url(#steel)" stroke-width="5" stroke-linecap="round"/><circle cx="${x}" cy="32" r="3.2" fill="#eef1f6" stroke="#8a93a6"/>`).join('')}`,
    handle: `${sh(60, 44)}<rect x="16" y="20" width="10" height="26" rx="4" fill="url(#steel)"/><rect x="94" y="20" width="10" height="26" rx="4" fill="url(#steel)"/><path d="M26 33h68" stroke="url(#steel)" stroke-width="9" stroke-linecap="round"/><path d="M28 30h64" stroke="#fff" stroke-width="2" opacity=".6" stroke-linecap="round"/>`,
    shower: `${sh(60, 40)}<rect x="22" y="4" width="76" height="78" rx="3" fill="url(#glass)" opacity=".55"/><rect x="22" y="4" width="4" height="78" fill="url(#steel)"/><rect x="94" y="4" width="4" height="78" fill="url(#steel)"/><path d="M26 8h68" stroke="url(#steel)" stroke-width="3"/><path d="M36 14 58 10 40 70z" fill="#fff" opacity=".35"/>`,
    bin: `${sh(60, 26)}<path d="M38 18h44l-5 60c0 2-2 4-4 4H47c-2 0-4-2-4-4z" fill="url(#steel)"/><rect x="34" y="12" width="52" height="9" rx="4" fill="url(#navy)"/><path d="M46 28v44M60 28v44M74 28v44" stroke="#fff" stroke-width="1.5" opacity=".45"/>`,
    shelf: `${sh(60, 46)}<path d="M28 34v14l10-14z" fill="url(#steel)"/><path d="M92 34v14l-10-14z" fill="url(#steel)"/><rect x="14" y="26" width="92" height="9" rx="3" fill="url(#white)" stroke="#c9cfdc"/><rect x="40" y="12" width="12" height="14" rx="3" fill="#8ea2ff"/><rect x="56" y="8" width="8" height="18" rx="3" fill="#c8ff3d"/><rect x="68" y="14" width="14" height="12" rx="3" fill="#3d5afe"/>`,
    mailbox: `${sh(60, 40)}<rect x="20" y="8" width="80" height="72" rx="5" fill="url(#steel)"/>${[0, 1, 2].map((r) => [0, 1].map((c) => `<rect x="${26 + c * 36}" y="${14 + r * 22}" width="32" height="18" rx="3" fill="#e9edf4" stroke="#aeb6c7"/><rect x="${35 + c * 36}" y="${20 + r * 22}" width="14" height="3" rx="1.5" fill="#5b6478"/><circle cx="${53 + c * 36}" cy="${27 + r * 22}" r="1.6" fill="#3d5afe"/>`).join('')).join('')}`,
    curtain: `${sh(60, 44)}<path d="M14 16h92" stroke="url(#steel)" stroke-width="5" stroke-linecap="round"/><path d="M22 18c0 20 4 40 0 62h34c-4-22 0-42 0-62z" fill="#e6eaff" stroke="#c8d1ff"/><path d="M30 20c2 18 2 38 0 58M40 20c2 18 2 38 0 58M48 20c-1 18-1 38 0 58" stroke="#8ea2ff" stroke-width="1.5" fill="none" opacity=".7"/>${[24, 34, 44, 54].map((x) => `<circle cx="${x}" cy="16" r="2.5" fill="#fff" stroke="#8a93a6"/>`).join('')}`,
    board: `${sh(60, 46)}<rect x="12" y="10" width="96" height="62" rx="4" fill="url(#steel)"/><rect x="16" y="14" width="88" height="54" rx="2" fill="#fff"/><path d="M26 30c8-6 16 6 24 0s14-6 20 0" fill="none" stroke="#3d5afe" stroke-width="2.5" stroke-linecap="round"/><path d="M26 46h40M26 54h26" stroke="#c8ff3d" stroke-width="3" stroke-linecap="round"/><rect x="40" y="72" width="40" height="4" rx="2" fill="#8a93a6"/>`,
    cabinet: `${sh(60, 30)}<rect x="30" y="6" width="60" height="74" rx="4" fill="url(#white)" stroke="#c9cfdc"/><path d="M60 8v70" stroke="#c9cfdc"/><rect x="32" y="9" width="26" height="40" rx="2" fill="url(#glass)" opacity=".75"/><rect x="62" y="9" width="26" height="40" rx="2" fill="url(#glass)" opacity=".75"/><rect x="54" y="56" width="3" height="12" rx="1.5" fill="#5b6478"/><rect x="63" y="56" width="3" height="12" rx="1.5" fill="#5b6478"/>`,
    other: `${sh(60, 30)}<rect x="30" y="18" width="60" height="56" rx="8" fill="url(#white)" stroke="#c9cfdc"/><path d="M30 34h60" stroke="#c9cfdc"/><path d="M50 18v-6h20v6" fill="none" stroke="#8a93a6" stroke-width="3"/><circle cx="60" cy="52" r="10" fill="none" stroke="#3d5afe" stroke-width="3"/><path d="M60 46v6l4 3" stroke="#3d5afe" stroke-width="3" fill="none" stroke-linecap="round"/>`,
  };
  const CATS = [
    { key: 'mirror', name: 'Mirrors', q: 'spegel', test: /spegel(?!skåp|klammer)/ },
    { key: 'soap', name: 'Soap & disinfectant', q: 'tvålautomat', test: /tvål|desinfektion|handsprit/ },
    { key: 'towel', name: 'Towel dispensers', q: 'handduksskåp', test: /pappershandduk|handduksskåp|pappersdispenser|handpapper|handduksdispenser/ },
    { key: 'toilet', name: 'Toilet roll holders', q: 'toalettpappershållare', test: /toalettpapper|toapapper|reservpapper/ },
    { key: 'hooks', name: 'Hooks & racks', q: 'krok', test: /krok|hatthylla|kapphylla|hängare/ },
    { key: 'handle', name: 'Handles & supports', q: 'handtag', test: /handtag|armstöd|stödhandtag/ },
    { key: 'shower', name: 'Shower walls', q: 'duschvägg', test: /duschvägg|duschskärm/ },
    { key: 'bin', name: 'Bins & bag holders', q: 'papperskorg', test: /papperskorg|sanitetspås|soppås|korg/ },
    { key: 'shelf', name: 'Shelves', q: 'hylla', test: /hylla|hyllplan|hyllsystem|torkställ/ },
    { key: 'mailbox', name: 'Mailboxes', q: 'svenskboxen', test: /postbox|brevlåda|fastighetsbox/ },
    { key: 'curtain', name: 'Curtain rails', q: 'gardin', test: /gardin|draperi/ },
    { key: 'board', name: 'Boards', q: 'tavla', test: /skrivtavla|whiteboard|tavla/ },
    { key: 'cabinet', name: 'Cabinets', q: 'skåp', test: /kommod|väggskåp|spegelskåp|skåp/ },
    { key: 'other', name: 'Other fittings', q: '', test: /.*/ },
  ];
  function categorise(row) {
    const pt = ((row.parsed && row.parsed.product_type) || '').toLowerCase();
    const full = (row.requirement_text || '').toLowerCase();
    const hit = (s) => CATS.find((c) => c.key !== 'other' && s && c.test.test(s));
    return (hit(pt) || hit(full) || CATS[CATS.length - 1]).key;
  }
  window.GLASS_ICONS = {
    cats: CATS,
    categorise,
    svg: (key) => `<svg viewBox="0 0 120 90" xmlns="http://www.w3.org/2000/svg" role="img" aria-hidden="true">${defs}${ART[key] || ART.other}</svg>`,
  };
})();
