import { Navigate, Route, Routes } from "react-router-dom";
import { ApplicationDetail } from "./pages/ApplicationDetail";
import { Applications } from "./pages/Applications";
import { ApprovalQueue } from "./pages/ApprovalQueue";
import { Dashboard } from "./pages/Dashboard";
import { FreelanceBids } from "./pages/FreelanceBids";
import { InterviewCoach } from "./pages/InterviewCoach";
import { Jobs } from "./pages/Jobs";
import { LearningHub } from "./pages/LearningHub";
import { Replies } from "./pages/Replies";
import { Resumes } from "./pages/Resumes";
import { RunHistory } from "./pages/RunHistory";
import { Settings } from "./pages/Settings";
import { StoryBank } from "./pages/StoryBank";
import { Trainer } from "./pages/Trainer";

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<Dashboard />} />
      <Route path="/jobs" element={<Jobs />} />
      <Route path="/applications" element={<Applications />} />
      <Route path="/applications/:id" element={<ApplicationDetail />} />
      <Route path="/approval-queue" element={<ApprovalQueue />} />
      <Route path="/replies" element={<Replies />} />
      <Route path="/resumes" element={<Resumes />} />
      <Route path="/runs" element={<RunHistory />} />
      <Route path="/interview-coach" element={<InterviewCoach />} />
      <Route path="/story-bank" element={<StoryBank />} />
      <Route path="/learning-hub" element={<LearningHub />} />
      <Route path="/trainer" element={<Trainer />} />
      <Route path="/freelance" element={<FreelanceBids />} />
      <Route path="/settings" element={<Settings />} />
      <Route path="/profile" element={<Settings />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
