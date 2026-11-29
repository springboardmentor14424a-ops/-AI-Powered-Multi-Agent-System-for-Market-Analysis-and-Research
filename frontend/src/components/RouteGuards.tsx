import React from "react";
import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../auth";

function Loading() {
  return (
    <div className="center-screen">
      <div className="app-loading-spinner" role="status" aria-label="Loading">
        <div className="spinner-ring" />
        <p className="loading-text">Authenticating secure session…</p>
      </div>
    </div>
  );
}

export function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) return <Loading />;
  if (!user) return <Navigate to="/login" replace state={{ from: location }} />;
  return <>{children}</>;
}

export function GuestRoute({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) return <Loading />;
  if (user) return <Navigate to={location.state?.from?.pathname ?? "/dashboard"} replace />;
  return <>{children}</>;
}
