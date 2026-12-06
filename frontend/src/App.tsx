import { useState } from "react";
import { api, getUser, setUser } from "./api";
import FinOpsReport from "./FinOpsReport";
import NewRequest from "./NewRequest";
import RequestDetail from "./RequestDetail";
import Requests from "./Requests";
import Reviewer from "./Reviewer";
import { ErrorAlert, Loading, useLoad } from "./ui";

type View = { name: "new" | "requests" | "review" | "finops" } | { name: "detail"; id: string };

export default function App() {
  const [view, setView] = useState<View>({ name: "new" });
  const [user, setUserState] = useState(getUser());
  const users = useLoad(api.users);
  const me = useLoad(api.me, [user]);

  const switchUser = (u: string) => {
    setUser(u);
    setUserState(u);
    setView({ name: "new" });
  };
  const nav = (name: View["name"], label: string) => (
    <button key={name} aria-current={view.name === name ? "page" : undefined} onClick={() => setView({ name } as View)}>
      {label}
    </button>
  );

  return (
    <>
      <header>
        <h1>CloudPilot AI</h1>
        <nav aria-label="Main">
          {nav("new", "New request")}
          {nav("requests", "Requests")}
          {nav("review", "Plan reviewer")}
          {nav("finops", "FinOps")}
        </nav>
        <div>
          <label htmlFor="user">Demo user</label>
          <select id="user" value={user} onChange={(e) => switchUser(e.target.value)}>
            {users.data?.map((u) => (
              <option key={u.username} value={u.username}>
                {u.display_name}
              </option>
            ))}
            {!users.data && <option>{user}</option>}
          </select>
        </div>
      </header>
      <div className="banner" role="note">
        Demo build: identities are demonstration-only (not production authentication) and cost figures are demonstration
        estimates, not AWS prices. Nothing is provisioned.
      </div>
      <main>
        <ErrorAlert message={users.error ?? me.error} />
        {me.loading && <Loading what="session" />}
        {me.data && (
          <div key={user}>
            {view.name === "new" && <NewRequest onCreated={(id) => setView({ name: "detail", id })} />}
            {view.name === "requests" && <Requests onOpen={(id) => setView({ name: "detail", id })} />}
            {view.name === "detail" && <RequestDetail id={view.id} me={me.data} />}
            {view.name === "review" && <Reviewer />}
            {view.name === "finops" && <FinOpsReport />}
          </div>
        )}
      </main>
    </>
  );
}
