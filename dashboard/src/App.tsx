import { useSyncExternalStore } from "react";
import { loadInstructions } from "./api";
import { ClaimPage } from "./ClaimPage";
import { Queue } from "./Queue";
import { useResource } from "./useResource";
import "./styles.css";

function subscribe(listener: () => void) {
  window.addEventListener("hashchange", listener);
  return () => {
    window.removeEventListener("hashchange", listener);
  };
}

function getRoute() {
  return window.location.hash || "#/claims";
}

function Instructions() {
  const { value, error } = useResource(loadInstructions);
  return (
    <>
      <header className="page-heading">
        <h1>Agent instructions</h1>
        <p>Read the instructions used by the UnderCover Agent.</p>
      </header>
      {error && (
        <p className="notice" role="alert">
          Could not load instructions. {error}
        </p>
      )}
      {!value && !error && <p role="status">Loading instructions…</p>}
      {value && (
        <section className="panel section instructions">{value.text}</section>
      )}
    </>
  );
}

export function App() {
  const route = useSyncExternalStore(subscribe, getRoute);
  const instructions = route === "#/instructions";
  const claim = /^#\/claims\/([^/]+)$/.exec(route)?.[1];
  const claimsPage = claim ? (
    <ClaimPage key={claim} claimId={claim} />
  ) : (
    <Queue />
  );

  return (
    <>
      <header className="site-header">
        <div className="header-content">
          <a href="#/claims" className="brand">
            UnderCover
          </a>
          <nav aria-label="Main navigation">
            <a href="#/claims" aria-current={instructions ? undefined : "page"}>
              Claims queue
            </a>
            <a
              href="#/instructions"
              aria-current={instructions ? "page" : undefined}
            >
              Agent instructions
            </a>
          </nav>
        </div>
      </header>
      <main className="page">
        {instructions ? <Instructions /> : claimsPage}
      </main>
    </>
  );
}
