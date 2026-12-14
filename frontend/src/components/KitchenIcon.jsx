const paths = {
  'my-cook': 'M8 11a4 4 0 1 1 8 0 M5 21v-2a7 7 0 0 1 14 0v2 M7 7a3 3 0 0 1 5-4 3 3 0 0 1 5 4 M8 8h8',
  today: 'M3 11l9-8 9 8 M5 10v11h14V10 M9 21v-7h6v7',
  upcoming: 'M4 5h16v16H4z M4 10h16 M8 3v4 M16 3v4 M8 14h8 M8 18h5',
  weekly: 'M4 5h16v16H4z M4 10h16 M9 10v11 M15 10v11 M4 15h16',
  pantry: 'M5 4h14v17H5z M5 10h14 M9 7h6 M9 14h6 M9 18h6',
  groceries: 'M3 4h3l3 12h10l3-9H7 M10 20h.01 M18 20h.01',
  requests: 'M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9 M10 21h4',
  settings: 'M4 6h16 M4 12h16 M4 18h16 M8 3v6 M16 9v6 M10 15v6',
  breakfast: 'M4 14h16 M6 14a6 6 0 0 1 12 0 M12 2v3 M3 7l2 2 M21 7l-2 2 M4 19h16',
  lunch: 'M12 4v2 M12 18v2 M4 12h2 M18 12h2 M6 6l1.5 1.5 M16.5 16.5L18 18 M6 18l1.5-1.5 M16.5 7.5L18 6 M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
  dinner: 'M20 14A8 8 0 0 1 10 4a8 8 0 1 0 10 10',
};
export default function KitchenIcon({ name }) {
  return <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name] || paths.today} /></svg>;
}
