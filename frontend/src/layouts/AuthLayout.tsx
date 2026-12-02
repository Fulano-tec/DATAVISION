import { Outlet } from "react-router-dom";
import { Brand } from "../components/Logo";

export function AuthLayout() {
  return (
    <div className="auth-wrap">
      <section className="auth-hero">
        <Brand />
        <h1>Transforme dados brutos em decisões confiáveis.</h1>
        <ul>
          <li>Importe planilhas CSV e Excel e veja a qualidade dos dados em segundos.</li>
          <li>Limpe, padronize e analise sem sair do navegador.</li>
          <li>Pergunte em português aos seus próprios dados com o DataVision AI.</li>
        </ul>
      </section>
      <main className="auth-panel"><div className="auth-card"><Outlet /></div></main>
    </div>
  );
}
