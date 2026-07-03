import { Routes, Route, Link } from "react-router-dom";
import { ProjectList } from "./pages/ProjectList";
import { NewProject } from "./pages/NewProject";
import { ProjectDetail } from "./pages/ProjectDetail";

export function App() {
  return (
    <div style={appStyle}>
      <header style={headerStyle}>
        <Link to="/" style={logoStyle}>
          <span style={logoDotStyle}></span>
          <span style={logoTextStyle}>SWAS</span>
        </Link>
      </header>
      <main style={mainStyle}>
        <Routes>
          <Route path="/" element={<ProjectList />} />
          <Route path="/new" element={<NewProject />} />
          <Route path="/projects/:id" element={<ProjectDetail />} />
        </Routes>
      </main>
    </div>
  );
}

const appStyle = {
  display: "flex",
  flexDirection: "column",
  minHeight: "100vh",
};

const headerStyle = {
  height: 48,
  borderBottom: "1px solid var(--border)",
  padding: "0 24px",
  display: "flex",
  alignItems: "center",
  flexShrink: 0,
};

const logoStyle = {
  display: "flex",
  alignItems: "center",
  gap: 8,
  textDecoration: "none",
};

const logoDotStyle = {
  width: 10,
  height: 10,
  borderRadius: "50%",
  background: "var(--accent)",
  display: "inline-block",
};

const logoTextStyle = {
  fontFamily: "var(--font-mono)",
  fontSize: 16,
  fontWeight: 600,
  color: "var(--text-primary)",
  letterSpacing: "0.02em",
};

const mainStyle = {
  flex: 1,
  padding: "32px 24px",
  maxWidth: 880,
  width: "100%",
  margin: "0 auto",
};
