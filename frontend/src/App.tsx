import { useState } from "react";
import { Activity, BookOpen, Braces, CircleHelp, Code2, Fingerprint, Info, Layers, Route, ShieldCheck, Users } from "lucide-react";
import ApiExplorer from "./ApiExplorer";
import Identities from "./Identities";
import Knowledge from "./Knowledge";
import Lifecycle from "./Lifecycle";
import Quiz from "./Quiz";
import BookLink from "./BookLink";
import TokensAudit from "./TokensAudit";

const workspacePages = ["Token Lifecycle", "Identities & Scopes", "Tokens & Audit"];
const knowledgePages = ["About this Project", "From the Book", "Code Explained", "Tools & Frameworks", "Term Glossary", "API Explorer"];
const pageIcons: Record<string, typeof Info> = {
  "Token Lifecycle": Route, "Identities & Scopes": Users, "Tokens & Audit": Activity,
  "About this Project": Info, "Code Explained": Code2, "Tools & Frameworks": Layers,
  "Term Glossary": BookOpen, "API Explorer": Braces, "Check My Understanding": CircleHelp,
};

export default function App() {
  const [page, setPage] = useState("Token Lifecycle");
  const [module, setModule] = useState("broker");

  const nav = (label: string, sub = false) => {
    const Icon = pageIcons[label] ?? Info;
    return (
      <button key={label} className={`nav-item ${page === label ? "active" : ""} ${sub ? "sub" : ""}`}
        aria-current={page === label ? "page" : undefined} onClick={() => setPage(label)}>
        <Icon size={17} /><span>{label}</span>{page === label && <span className="nav-indicator" />}
      </button>
    );
  };

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand"><div className="brand-icon"><Fingerprint size={23} /></div><div>AGENT<span>ENGINEERING LABS</span></div></div>
        <div className="project-switch"><span className="project-icon">32</span><div>Workload Identity<small>Volume 05 / Project 32</small></div></div>
        <nav aria-label="Main navigation">
          <span className="nav-label">WORKSPACE</span>
          {workspacePages.map((label) => nav(label))}
          <span className="nav-label knowledge-label"><BookOpen size={13} /> KNOWLEDGE BASE</span>
          {knowledgePages.map((label) => nav(label, true))}
        </nav>
        <div className="sidebar-bottom">
          {nav("Check My Understanding")}
          <div className="environment"><span className="connection-dot online" />
            <div>Fixture identity<small>Local signing key, in memory</small></div>
          </div>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div>Projects / <span>P32</span> / <strong>{page}</strong></div>
          <span className="top-label"><ShieldCheck size={14} /> Deny by default</span>
        </header>
        <main>
          {page === "Token Lifecycle" && <Lifecycle />}
          {page === "Identities & Scopes" && <Identities />}
          {page === "Tokens & Audit" && <TokensAudit />}
          {["About this Project", "Term Glossary", "Tools & Frameworks", "Code Explained"].includes(page) && (
            <Knowledge page={page} module={module} setModule={setModule} />
          )}
          {page === "API Explorer" && <ApiExplorer />}
          {page === "From the Book" && <BookLink />}
        {page === "Check My Understanding" && <Quiz />}
        </main>
      </div>
    </div>
  );
}
