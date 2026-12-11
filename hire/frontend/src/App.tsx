import { ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AppShell } from "@/components/Layout";
import { Skeleton } from "@/components/ui";
import { Role } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import Admin from "@/pages/Admin";
import Applications from "@/pages/Applications";
import Assessments from "@/pages/Assessments";
import { Login, Register } from "@/pages/Auth";
import { CompanyDetail, Companies } from "@/pages/Companies";
import Network from "@/pages/Network";
import Billing from "@/pages/Billing";
import Career from "@/pages/Career";
import { CourseDetail, Courses } from "@/pages/Courses";
import ResumeMaker from "@/pages/ResumeMaker";
import Settings from "@/pages/Settings";
import NotificationsPage from "@/components/Notifications";
import FindJobs from "@/pages/FindJobs";
import Interview from "@/pages/Interview";
import LandingPage from "@/pages/Landing";
import JobDetail from "@/pages/JobDetail";
import Messages from "@/pages/Messages";
import Profile from "@/pages/Profile";
import Recruiter from "@/pages/Recruiter";

const home = (r: Role) => (r === "recruiter" ? "/recruiter" : r === "admin" ? "/admin" : "/jobs");

function Protected({ roles, children }: { roles?: Role[]; children: ReactNode }) {
  const { me, loading } = useAuth();
  if (loading) return <div className="mx-auto max-w-5xl space-y-4 p-6"><Skeleton className="h-16" /><Skeleton className="h-64" /></div>;
  if (!me) return <Navigate to="/login" replace />;
  if (roles && !roles.includes(me.role)) return <Navigate to={home(me.role)} replace />;
  return <AppShell>{children}</AppShell>;
}

function FeedRedirect() { const l = useLocation(); return <Navigate to={`/network${l.search}`} replace />; }

function Landing() {
  const { me, loading } = useAuth();
  if (loading) return null;
  return me ? <Navigate to={home(me.role)} replace /> : <LandingPage />;
}

export default function App() {
  const seeker: Role[] = ["job_seeker"];
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="/jobs" element={<Protected><FindJobs /></Protected>} />
      <Route path="/jobs/:id" element={<Protected><JobDetail /></Protected>} />
      <Route path="/companies" element={<Protected><Companies /></Protected>} />
      <Route path="/companies/:id" element={<Protected><CompanyDetail /></Protected>} />
      <Route path="/network" element={<Protected><Network /></Protected>} />
      <Route path="/feed" element={<FeedRedirect />} />
      <Route path="/notifications" element={<Protected><NotificationsPage /></Protected>} />
      <Route path="/settings" element={<Protected><Settings /></Protected>} />
      <Route path="/billing" element={<Protected roles={["job_seeker", "recruiter"]}><Billing /></Protected>} />
      <Route path="/courses" element={<Protected roles={seeker}><Courses /></Protected>} />
      <Route path="/courses/:id" element={<Protected><CourseDetail /></Protected>} />
      <Route path="/career" element={<Protected roles={seeker}><Career /></Protected>} />
      <Route path="/resume-maker" element={<Protected roles={seeker}><ResumeMaker /></Protected>} />
      <Route path="/messages" element={<Protected><Messages /></Protected>} />
      <Route path="/profile" element={<Protected><Profile /></Protected>} />
      <Route path="/profile/:id" element={<Protected><Profile /></Protected>} />
      <Route path="/applications" element={<Protected roles={seeker}><Applications /></Protected>} />
      <Route path="/assessments" element={<Protected roles={seeker}><Assessments /></Protected>} />
      <Route path="/interview/:applicationId" element={<Protected roles={seeker}><Interview /></Protected>} />
      <Route path="/recruiter" element={<Protected roles={["recruiter", "admin"]}><Recruiter /></Protected>} />
      <Route path="/admin" element={<Protected roles={["admin"]}><Admin /></Protected>} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
