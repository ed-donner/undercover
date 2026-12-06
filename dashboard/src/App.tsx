import { Link, Route, Routes } from "react-router";
import { ClaimPage } from "./pages/ClaimPage";
import { QueuePage } from "./pages/QueuePage";

export function App() {
  return (
    <>
      <header className="site-header">
        <Link to="/" className="brand">
          UnderCover
        </Link>
        <span className="tagline">Claims</span>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<QueuePage />} />
          <Route path="/claims/:claimId" element={<ClaimPage />} />
        </Routes>
      </main>
    </>
  );
}
