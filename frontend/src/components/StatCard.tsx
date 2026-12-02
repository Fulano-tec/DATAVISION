import type { ReactNode } from "react";

export function StatCard({ icon, label, value, hint }: { icon: ReactNode; label: string; value: string; hint?: string }) {
  return (
    <div className="card stat">
      <div className="ico">{icon}</div>
      <div><div className="val">{value}</div><div className="lab">{label}</div>{hint && <div className="hint">{hint}</div>}</div>
    </div>
  );
}

export function QualityRing({ score }: { score: number }) {
  const color = score >= 85 ? "#16a34a" : score >= 60 ? "#d97706" : "#dc2626";
  return <div className="score" style={{ ["--p" as string]: score, ["--c" as string]: color }} role="img" aria-label={`Qualidade ${score} de 100`}><span>{Math.round(score)}</span></div>;
}
