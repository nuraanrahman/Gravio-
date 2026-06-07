import { Navigate, Route, Routes } from "react-router-dom";
import Login from "./auth/Login";
import Register from "./auth/Register";
import { useAuth } from "./auth/AuthContext";
import Workspace from "./Workspace";

function RequireAuth({ children }: { children: React.ReactElement }) {
  const { me, loading } = useAuth();
  if (loading) return <div className="centered">Loading…</div>;
  if (!me) return <Navigate to="/login" replace />;
  return children;
}

function RedirectIfAuthed({ children }: { children: React.ReactElement }) {
  const { me, loading } = useAuth();
  if (loading) return <div className="centered">Loading…</div>;
  if (me) return <Navigate to="/" replace />;
  return children;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<RedirectIfAuthed><Login /></RedirectIfAuthed>} />
      <Route path="/register" element={<RedirectIfAuthed><Register /></RedirectIfAuthed>} />
      <Route path="/" element={<RequireAuth><Workspace /></RequireAuth>} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
