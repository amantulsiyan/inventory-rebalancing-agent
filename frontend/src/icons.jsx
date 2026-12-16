const s = { fill: "none", stroke: "currentColor", strokeWidth: 1.8, strokeLinecap: "round", strokeLinejoin: "round" };

export const Calendar = () => (
  <svg viewBox="0 0 24 24" {...s}><rect x="3.5" y="5" width="17" height="15" rx="3" /><path d="M8 3v4M16 3v4M3.5 10h17M8 14h3M8 17h6" /></svg>
);
export const Dots = () => (
  <svg viewBox="0 0 24 24" fill="currentColor"><circle cx="6" cy="12" r="1.6" /><circle cx="12" cy="12" r="1.6" /><circle cx="18" cy="12" r="1.6" /></svg>
);
export const Sparkle = () => (
  <svg viewBox="0 0 24 24" fill="currentColor"><path d="M10 3l1.6 4.9L16.5 9.5l-4.9 1.6L10 16l-1.6-4.9L3.5 9.5l4.9-1.6z" /><path d="M18 13l.8 2.2L21 16l-2.2.8L18 19l-.8-2.2L15 16l2.2-.8z" /></svg>
);
export const Refresh = () => (
  <svg viewBox="0 0 24 24" {...s}><path d="M20 11a8 8 0 0 0-14.5-4.5L4 8M4 4v4h4M4 13a8 8 0 0 0 14.5 4.5L20 16M20 20v-4h-4" /></svg>
);
export const Close = () => (
  <svg viewBox="0 0 24 24" {...s}><path d="M6 6l12 12M18 6L6 18" /></svg>
);
export const Bulb = () => (
  <svg viewBox="0 0 24 24" {...s} width="14" height="14"><path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z" /></svg>
);
export const Up = () => (<svg viewBox="0 0 10 10" fill="currentColor"><path d="M5 1l4 7H1z" /></svg>);
export const Down = () => (<svg viewBox="0 0 10 10" fill="currentColor"><path d="M5 9L1 2h8z" /></svg>);
export const Download = () => (
  <svg viewBox="0 0 24 24" {...s}><path d="M12 4v11M7 10.5l5 5 5-5M5 19.5h14" /></svg>
);

// Brand mark: the depot chart in miniature (three rounded bars, the tallest capped by its marker)
export const Mark = () => (
  <svg viewBox="0 0 32 32" aria-hidden="true">
    <defs><linearGradient id="mark-g" x1="0" x2="1"><stop offset="0" stopColor="#4f8bff" /><stop offset="1" stopColor="#f07a1a" /></linearGradient></defs>
    <rect width="32" height="32" rx="10" fill="#111214" />
    <rect x="8" y="16" width="4" height="8" rx="2" fill="#fff" opacity=".45" />
    <rect x="14" y="11" width="4" height="13" rx="2" fill="#fff" />
    <rect x="20" y="18" width="4" height="6" rx="2" fill="#fff" opacity=".45" />
    <rect x="12.5" y="7" width="7" height="2.4" rx="1.2" fill="url(#mark-g)" />
  </svg>
);
