import { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Outlet, Route, Routes } from "react-router";

import { getMe } from "./api";
import { watchSignIn } from "./auth";
import { Header } from "./components/Header";
import { Problem } from "./components/Problem";
import { EvaluationResults } from "./pages/EvaluationResults";
import { EventDetail } from "./pages/EventDetail";
import { Events } from "./pages/Events";
import { GradeMessages } from "./pages/GradeMessages";
import { Scoreboard } from "./pages/Scoreboard";
import { SignIn } from "./pages/SignIn";
import { Simulations } from "./pages/Simulations";
import { SupplierProfilePage } from "./pages/SupplierProfile";
import { Suppliers } from "./pages/Suppliers";
import { useLoad } from "./useLoad";

/** The dashboard. Every page needs a signed-in user, and starts afresh for a different one. */
export function App() {
  const [userId, setUserId] = useState<string | null>();
  useEffect(() => watchSignIn(setUserId), []);

  if (userId === undefined) return null;
  if (userId === null) return <SignIn />;
  return (
    <BrowserRouter key={userId}>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/events" element={<Events />} />
          <Route path="/events/:eventId" element={<EventDetail />} />
          <Route path="/suppliers" element={<Suppliers />} />
          <Route path="/suppliers/:supplierId" element={<SupplierProfilePage />} />
          <Route path="/simulations" element={<Simulations />} />
          <Route path="/scoreboard" element={<Scoreboard />} />
          <Route path="/scoreboard/:evaluationId" element={<EvaluationResults />} />
          <Route path="/scoreboard/:evaluationId/grade" element={<GradeMessages />} />
          <Route path="*" element={<Navigate to="/events" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

/** The header above every page, which each page shares the signed-in user with. */
function Layout() {
  const { data: user, error } = useLoad(getMe);
  return (
    <>
      <Header user={user} />
      <Problem text={error} />
      <Outlet context={user} />
    </>
  );
}
