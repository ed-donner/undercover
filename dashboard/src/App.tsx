import { useEffect, useState } from "react";
import { ClaimPage } from "./ClaimPage";
import { InstructionsPage } from "./InstructionsPage";
import { QueuePage } from "./QueuePage";
import { useApi } from "./useApi";

function useHash(): string {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const changed = () => {
      setHash(window.location.hash);
    };
    window.addEventListener("hashchange", changed);
    return () => {
      window.removeEventListener("hashchange", changed);
    };
  }, []);
  return hash;
}

function healthText(status: number | undefined, up: boolean): string {
  if (status !== undefined) return "down";
  return up ? "up" : "checking";
}

function Page({ hash }: Readonly<{ hash: string }>) {
  const claim = /^#\/claims\/([\w-]+)$/.exec(hash);
  if (claim) return <ClaimPage key={claim[1]} claimId={claim[1]} />;
  if (hash === "#/instructions") return <InstructionsPage />;
  return <QueuePage />;
}

export function App() {
  const hash = useHash();
  const health = useApi<{ status: string }>("/api/health", true);
  const onQueue = !hash.startsWith("#/claims/") && hash !== "#/instructions";
  return (
    <>
      <header className="top">
        <a className="brand" href="#/">
          UnderCover
        </a>
        <span className="tagline">Claims dashboard</span>
        <nav aria-label="Main">
          <a href="#/" aria-current={onQueue ? "page" : undefined}>
            Queue
          </a>
          <a
            href="#/instructions"
            aria-current={hash === "#/instructions" ? "page" : undefined}
          >
            Instructions
          </a>
        </nav>
        <span className="health">
          Backend: {healthText(health.status, health.data !== undefined)}
        </span>
      </header>
      <main>
        <Page hash={hash} />
      </main>
    </>
  );
}
