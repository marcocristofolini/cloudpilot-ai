import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import AIGateway from "./AIGateway";
import Approvals from "./Approvals";
import { api, getUser, setUser } from "./api";
import Audit from "./Audit";
import Catalog from "./Catalog";
import FinOpsReport from "./FinOpsReport";
import { LANGUAGES, setLanguage, type Language } from "./i18n";
import NewRequest from "./NewRequest";
import Overview from "./Overview";
import RequestDetail from "./RequestDetail";
import Requests from "./Requests";
import Reviewer from "./Reviewer";
import { ErrorAlert, Loading, useLoad } from "./ui";

type Page = "overview" | "new" | "requests" | "approvals" | "catalog" | "review" | "finops" | "ai" | "audit";
type View = { name: Page } | { name: "detail"; id: string };

const GROUPS: { label: "groupWork" | "groupGovern"; pages: Page[] }[] = [
  { label: "groupWork", pages: ["overview", "new", "requests", "approvals"] },
  { label: "groupGovern", pages: ["catalog", "review", "finops", "ai", "audit"] },
];

export default function App() {
  const { t, i18n } = useTranslation();
  // The view lives here, above the language switch, so changing language never loses the open request.
  const [view, setView] = useState<View>({ name: "overview" });
  const [user, setUserState] = useState(getUser());
  const users = useLoad(api.users);
  const me = useLoad(api.me, [user]);
  // A single-page app does not reload on navigation, so move focus to the new content: keyboard and
  // screen-reader users otherwise stay on the nav button and get no sign that the page changed.
  const viewKey = view.name === "detail" ? `detail:${view.id}` : view.name;
  const firstRender = useRef(true);
  useEffect(() => {
    if (firstRender.current) firstRender.current = false;
    else document.getElementById("main")?.focus();
  }, [viewKey]);
  const lang: Language = i18n.resolvedLanguage === "en" ? "en" : "pt-BR";

  const switchUser = (u: string) => {
    setUser(u);
    setUserState(u);
    setView({ name: "overview" });
  };
  const open = (id: string) => setView({ name: "detail", id });
  const active = view.name === "detail" ? "requests" : view.name;

  return (
    <div className="shell">
      <a href="#main" className="skip">
        {t("app.skip")}
      </a>
      <header className="side">
        <div className="brand">
          <p className="name">{t("app.name")}</p>
          <p className="muted">{t("app.tagline")}</p>
        </div>
        <nav aria-label={t("app.navLabel")}>
          {GROUPS.map((g) => (
            <div key={g.label} className="nav-group">
              <p className="nav-label">{t(`nav.${g.label}`)}</p>
              {g.pages.map((p) => (
                <button key={p} className="nav-item" aria-current={active === p ? "page" : undefined} onClick={() => setView({ name: p })}>
                  {t(`nav.${p}`)}
                </button>
              ))}
            </div>
          ))}
        </nav>
        <div className="side-foot">
          <label htmlFor="user">{t("app.demoUser")}</label>
          <select id="user" value={user} onChange={(e) => switchUser(e.target.value)}>
            {users.data?.map((u) => (
              <option key={u.username} value={u.username}>
                {u.display_name}
              </option>
            ))}
            {!users.data && <option>{user}</option>}
          </select>
          <label htmlFor="lang">{t("app.language")}</label>
          <select id="lang" value={lang} onChange={(e) => void setLanguage(e.target.value as Language)}>
            {LANGUAGES.map((l) => (
              <option key={l} value={l} lang={l}>
                {l === "en" ? "English" : "Português"}
              </option>
            ))}
          </select>
        </div>
      </header>
      <div className="content">
        <aside className="banner" aria-label={t("app.demoNoticeLabel")}>
          {t("app.demoBanner")}
        </aside>
        <main id="main" tabIndex={-1}>
          <ErrorAlert message={users.error ?? me.error} />
          {me.loading && <Loading what="session" />}
          {me.data && (
            <div key={user}>
              {view.name === "overview" && <Overview onOpen={open} onNew={() => setView({ name: "new" })} onApprovals={() => setView({ name: "approvals" })} canApprove={me.data.role === "approver"} />}
              {view.name === "new" && <NewRequest onCreated={open} />}
              {view.name === "requests" && <Requests onOpen={open} />}
              {view.name === "approvals" && <Approvals onOpen={open} />}
              {view.name === "detail" && <RequestDetail id={view.id} me={me.data} />}
              {view.name === "catalog" && <Catalog />}
              {view.name === "review" && <Reviewer />}
              {view.name === "finops" && <FinOpsReport />}
              {view.name === "ai" && <AIGateway />}
              {view.name === "audit" && <Audit />}
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
