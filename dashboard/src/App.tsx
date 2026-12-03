import { ClaimPage } from "./ClaimPage";
import { InstructionsPage } from "./InstructionsPage";
import { QueuePage } from "./QueuePage";
import { useRoute } from "./router";

export function App() {
  const route = useRoute();

  return (
    <div className="shell">
      <header className="topbar">
        <a className="brand" href="#/">
          UnderCover
        </a>
        <span className="tagline">Claims, handled with care</span>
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
            Instructions
          </a>
        </nav>
      </header>
      <main>
        {route.page === "queue" && <QueuePage />}
        {route.page === "claim" && (
          <ClaimPage key={route.claimId} claimId={route.claimId} />
        )}
        {route.page === "instructions" && <InstructionsPage />}
      </main>
    </div>
  );
}
