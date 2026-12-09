import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { SidebarLayout } from './components/SidebarLayout'
import { ChapterEditorWindow } from './pages/ChapterEditorWindow'
import { ChaptersPage } from './pages/ChaptersPage'
import { CoverDesignerWindow } from './pages/CoverDesignerWindow'
import { DashboardPage } from './pages/DashboardPage'
import { FinalMergePage } from './pages/FinalMergePage'
import { SampleSpecPage } from './pages/SampleSpecPage'
import { SettingsPage } from './pages/SettingsPage'
import { SpecialSpecEditorWindow } from './pages/SpecialSpecEditorWindow'
import { SpecialSpecsPage } from './pages/SpecialSpecsPage'
import { TocPage } from './pages/TocPage'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        {/* Dedicated Separate Windows (Popups / Standalone Tabs) */}
        <Route path="/editor/chapter/:chapterId" element={<ChapterEditorWindow />} />
        <Route path="/editor/special/:sectionId" element={<SpecialSpecEditorWindow />} />
        <Route path="/cover-designer" element={<CoverDesignerWindow standalone />} />
        <Route path="/sample-spec-window" element={<SampleSpecPage standalone />} />

        {/* Main Workflow Layout */}
        <Route path="/" element={<SidebarLayout />}>
          <Route index element={<DashboardPage />} />
          <Route path="toc" element={<TocPage />} />
          <Route path="chapters" element={<ChaptersPage />} />
          <Route path="special-specs" element={<SpecialSpecsPage />} />
          <Route path="cover" element={<CoverDesignerWindow />} />
          <Route path="merge" element={<FinalMergePage />} />
          <Route path="sample-spec" element={<SampleSpecPage />} />
          <Route path="settings" element={<SettingsPage />} />
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  )
}
