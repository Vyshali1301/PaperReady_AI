import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppLayout } from "./components/layout/AppLayout";
import { AssessmentComparePage } from "./pages/AssessmentComparePage";
import { AssessmentResultsPage } from "./pages/AssessmentResultsPage";
import { AssessmentReviewPage } from "./pages/AssessmentReviewPage";
import { AssessmentsHistoryPage } from "./pages/AssessmentsHistoryPage";
import { ConferenceDetailPage } from "./pages/ConferenceDetailPage";
import { ConferenceReviewWorkflowPage } from "./pages/ConferenceReviewWorkflowPage";
import { ConferencesPage } from "./pages/ConferencesPage";
import { DashboardPage } from "./pages/DashboardPage";
import { NewAssessmentPage } from "./pages/NewAssessmentPage";
import { PaperAnalysisPage } from "./pages/PaperAnalysisPage";
import { PapersPage } from "./pages/PapersPage";
import { ReportPage } from "./pages/ReportPage";

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/workflow" element={<ConferenceReviewWorkflowPage />} />
        <Route path="/papers" element={<PapersPage />} />
        <Route path="/papers/:documentId" element={<PaperAnalysisPage />} />
        <Route path="/conferences" element={<ConferencesPage />} />
        <Route path="/conferences/:conferenceId" element={<ConferenceDetailPage />} />
        <Route path="/assessments" element={<AssessmentsHistoryPage />} />
        <Route path="/assessments/new" element={<NewAssessmentPage />} />
        <Route path="/assessments/compare" element={<AssessmentComparePage />} />
        <Route path="/assessments/:assessmentId" element={<AssessmentResultsPage />} />
        <Route path="/assessments/:assessmentId/report" element={<ReportPage />} />
        <Route path="/assessments/:assessmentId/review" element={<AssessmentReviewPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  );
}

export default App;
