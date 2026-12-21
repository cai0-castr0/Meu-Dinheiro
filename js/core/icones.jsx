const { useState, useMemo, useRef, useEffect } = React;

/* ================= ícones ================= */
const ICONS = {
  wallet: <><path d="M3 7a2 2 0 0 1 2-2h13a1 1 0 0 1 1 1v3H5a2 2 0 0 1-2-2Z"/><path d="M3 7v10a2 2 0 0 0 2 2h14a1 1 0 0 0 1-1v-8a1 1 0 0 0-1-1H5"/><circle cx="16.4" cy="14" r="1.15" fill="currentColor" stroke="none"/></>,
  up: <><line x1="7" y1="17" x2="17" y2="7"/><polyline points="8 7 17 7 17 16"/></>,
  down: <><line x1="7" y1="7" x2="17" y2="17"/><polyline points="17 8 17 17 8 17"/></>,
  card: <><rect x="2.5" y="5.5" width="19" height="13" rx="2.4"/><line x1="2.5" y1="10" x2="21.5" y2="10"/><line x1="6" y1="15" x2="10" y2="15"/></>,
  pencil: <><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4.2 1.2L4 16Z"/></>,
  plus: <><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></>,
  x: <><line x1="6" y1="6" x2="18" y2="18"/><line x1="18" y1="6" x2="6" y2="18"/></>,
  check: <polyline points="4.5 12.5 9 17 19.5 5.5"/>,
  shoppingBag: <><path d="M6.2 8h11.6l1 12a1.5 1.5 0 0 1-1.5 1.6H6.7A1.5 1.5 0 0 1 5.2 20Z"/><path d="M9 8V6.2a3 3 0 0 1 6 0V8"/></>,
  home: <><path d="M4 11 12 4l8 7"/><path d="M6 10v9a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1v-9"/></>,
  bank: <><path d="M4 9 12 4l8 5"/><path d="M4 9h16"/><path d="M6 11v7M10 11v7M14 11v7M18 11v7"/><path d="M4 20h16"/></>,
  list: <><line x1="4" y1="7" x2="20" y2="7"/><line x1="4" y1="12" x2="20" y2="12"/><line x1="4" y1="17" x2="14" y2="17"/></>,
  target: <><circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="1.3" fill="currentColor" stroke="none"/></>,
  flag: <><path d="M6 3v18"/><path d="M6 4h11l-2.5 4L17 12H6"/></>,
  download: <><path d="M12 3v12"/><path d="M7 11l5 5 5-5"/><path d="M4 19h16"/></>,
  upload: <><path d="M12 20V8"/><path d="M7 12l5-5 5 5"/><path d="M4 19h16"/></>,
  calendar: <><rect x="3.5" y="5" width="17" height="15.5" rx="2.2"/><path d="M3.5 10h17"/><path d="M8 3v4M16 3v4"/></>,
  chevronRight: <polyline points="9 5.5 15.5 12 9 18.5"/>,
  chevronDown: <polyline points="5.5 9 12 15.5 18.5 9"/>,
  sync: <><path d="M20 11a8 8 0 0 0-14.3-4.9L4 8"/><path d="M4 4v4h4"/><path d="M4 13a8 8 0 0 0 14.3 4.9L20 16"/><path d="M20 20v-4h-4"/></>,
  trash: <><path d="M4 7h16"/><path d="M9 7V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/><path d="M6 7l1 13a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1l1-13"/></>,
};
function Icon({ name, className = "w-5 h-5", strokeWidth = 1.75 }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth}
         strokeLinecap="round" strokeLinejoin="round" className={className}>
      {ICONS[name]}
    </svg>
  );
}
