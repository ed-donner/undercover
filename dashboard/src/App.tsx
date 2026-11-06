import { Queue } from "./Queue";
import { useRoute } from "./route";

export function App() {
  const route = useRoute();

  return (
    <>
      <header className="header">
        <a className="brand" href="#/">
          UnderCover
          <span className="tagline">Claims</span>
        </a>
        <nav aria-label="Main">
          <a
            href="#/"
            aria-current={route.page === "instructions" ? undefined : "page"}
          >
            Queue
          </a>
          <a
            href="#/instructions"
            aria-current={route.page === "instructions" ? "page" : undefined}
          >
            Agent instructions
          </a>
        </nav>
      </header>
      <main className="main">
        {route.page === "queue" && <Queue />}
        {route.page !== "queue" && <p className="muted">Coming soon</p>}
      </main>
    </>
  );
}
