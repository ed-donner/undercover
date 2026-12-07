import { ClaimPage } from "./ClaimPage";
import { InstructionsPage } from "./InstructionsPage";
import { Link } from "./Link";
import { QueuePage } from "./QueuePage";
import { usePath } from "./router";

function Page({ path }: Readonly<{ path: string }>) {
  if (path === "/") return <QueuePage />;
  if (path === "/instructions") return <InstructionsPage />;
  const claim = /^\/claims\/([^/]+)$/.exec(path);
  if (claim?.[1]) {
    const claimId = decodeURIComponent(claim[1]);
    return <ClaimPage key={claimId} claimId={claimId} />;
  }
  return (
    <p>
      There's no page here. <Link to="/">Go to the queue</Link>.
    </p>
  );
}

export function App() {
  const path = usePath();
  return (
    <div className="app">
      <header className="masthead">
        <Link to="/" className="brand">
          UnderCover
        </Link>
        <span className="tagline">Travel insurance claims</span>
        <nav aria-label="Main">
          <Link to="/">Queue</Link>
          <Link to="/instructions">Agent instructions</Link>
        </nav>
      </header>
      <main>
        <Page path={path} />
      </main>
    </div>
  );
}
