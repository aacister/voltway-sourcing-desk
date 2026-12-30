import { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router";

import { watchSignIn } from "./auth";
import { Header } from "./components/Header";
import { EventDetail } from "./pages/EventDetail";
import { Events } from "./pages/Events";
import { SignIn } from "./pages/SignIn";
import { SupplierProfilePage } from "./pages/SupplierProfile";
import { Suppliers } from "./pages/Suppliers";

/** The dashboard. Every page needs a signed-in user, and starts afresh for a different one. */
export function App() {
  const [userId, setUserId] = useState<string | null>();
  useEffect(() => watchSignIn(setUserId), []);

  if (userId === undefined) return null;
  if (userId === null) return <SignIn />;
  return (
    <BrowserRouter key={userId}>
      <Header />
      <Routes>
        <Route path="/events" element={<Events />} />
        <Route path="/events/:eventId" element={<EventDetail />} />
        <Route path="/suppliers" element={<Suppliers />} />
        <Route path="/suppliers/:supplierId" element={<SupplierProfilePage />} />
        <Route path="*" element={<Navigate to="/events" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
