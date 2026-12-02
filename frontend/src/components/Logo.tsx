export function LogoMark({ size = 32 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="#0b1220" stroke="rgba(255,255,255,.12)" />
      <path d="M5 16s4-7 11-7 11 7 11 7-4 7-11 7S5 16 5 16z" fill="none" stroke="#22d3ee" strokeWidth="2.2" />
      <circle cx="16" cy="16" r="3.4" fill="#22d3ee" />
      <circle cx="22.5" cy="9.5" r="1.6" fill="#6366f1" />
    </svg>
  );
}

export function Brand() {
  return (
    <div className="brand">
      <LogoMark />
      <div>DATAVISION<small>Dados brutos, inteligência útil</small></div>
    </div>
  );
}
