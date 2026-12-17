import { Navigate, Route, Routes } from "react-router-dom";
import AppShell from "@/components/AppShell";
import ClerkAuthLayout from "@/components/auth/ClerkAuthLayout";
import Landing from "@/pages/Landing";
import { SignInPage, SignUpPage } from "@/pages/Auth";
import Dashboard from "@/pages/Dashboard";
import { IncidentNewPage, IncidentsPage } from "@/pages/Incidents";
import IncidentDetailPage from "@/pages/IncidentDetail";
import Workspace from "@/pages/Workspace";
import { AnalyticsPage, MemoryExplorer } from "@/pages/MemoryAnalytics";
import { DemoPage, ProfilePage, SettingsPage } from "@/pages/More";
import TeamPage from "@/pages/Team";
import LearningPage from "@/pages/Learning";
import ReviewsPage from "@/pages/Reviews";

// One <Route> per page; BrowserRouter already wraps this in main.tsx.
export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<Navigate to="/sign-in" replace />} />
      <Route path="/register" element={<Navigate to="/sign-up" replace />} />
      <Route element={<ClerkAuthLayout />}>
        <Route path="/sign-in/*" element={<SignInPage />} />
        <Route path="/sign-up/*" element={<SignUpPage />} />
        <Route element={<AppShell />}>
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/incidents" element={<IncidentsPage />} />
          <Route path="/incidents/new" element={<IncidentNewPage />} />
          <Route path="/incidents/:id" element={<IncidentDetailPage />} />
          <Route path="/incidents/:id/investigate" element={<Workspace />} />
          <Route path="/memory" element={<MemoryExplorer />} />
          <Route path="/analytics" element={<AnalyticsPage />} />
          <Route path="/learning" element={<LearningPage />} />
          <Route path="/team" element={<TeamPage />} />
          <Route path="/reviews" element={<ReviewsPage />} />
          <Route path="/demo" element={<DemoPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/profile" element={<ProfilePage />} />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
