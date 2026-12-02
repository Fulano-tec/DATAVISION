import { useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { BarChart3, Database, FileText, History, LayoutDashboard, LogOut, Menu, Settings, Sparkles, Upload } from "lucide-react";
import { Brand } from "../components/Logo";
import { useAuth } from "../contexts/AuthContext";

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/import", label: "Importar dados", icon: Upload },
  { to: "/datasets", label: "Conjuntos de dados", icon: Database },
  { to: "/ai", label: "DataVision AI", icon: Sparkles },
  { to: "/reports", label: "Relatórios", icon: FileText },
  { to: "/history", label: "Histórico", icon: History },
  { to: "/settings", label: "Configurações", icon: Settings },
];

export function AppLayout() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const [lastPath, setLastPath] = useState(location.pathname);
  if (lastPath !== location.pathname) { setLastPath(location.pathname); setOpen(false); }

  return (
    <div className="app">
      <div className={`scrim ${open ? "open" : ""}`} onClick={() => setOpen(false)} />
      <aside className={`sidebar ${open ? "open" : ""}`} aria-label="Navegação principal">
        <Brand />
        <nav className="nav">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end}><Icon size={18} />{label}</NavLink>
          ))}
        </nav>
        <div className="sidebar-foot">
          <div className="who">{user?.full_name}<span>{user?.email}</span></div>
          <button className="btn btn-ghost" onClick={() => void logout()}><LogOut size={16} />Sair</button>
        </div>
      </aside>
      <div className="main">
        <header className="topbar">
          <button className="icon-btn" onClick={() => setOpen(true)} aria-label="Abrir menu"><Menu size={22} /></button>
          <BarChart3 size={20} color="#22d3ee" /><strong style={{ letterSpacing: ".12em" }}>DATAVISION</strong>
        </header>
        <main className="content"><Outlet /></main>
      </div>
    </div>
  );
}
