import { useEffect, useState } from 'react'
import { CheckCircle2, Cpu, FolderOpen, HardDrive, KeyRound, Loader2, LogIn, PlugZap, RectangleHorizontal, RectangleVertical, RotateCcw, Save, Terminal } from 'lucide-react'
import { api } from '../api/client'
import { FolderBrowserModal } from '../components/FolderBrowserModal'
import { broadcastSync, useAppStore } from '../stores/appStore'
import type { AiAuthMode, FontFamily, Orientation } from '../types'

export function SettingsPage() {
  const { settings, styleTemplate, refreshSettings, refreshWorkspace, refreshStyleTemplate, notify } = useAppStore()

  const [authMode, setAuthMode] = useState<AiAuthMode>('api_key')
  const [apiKeyInput, setApiKeyInput] = useState('')
  const [modelName, setModelName] = useState('gemini-2.5-flash')
  const [baseYear, setBaseYear] = useState(2026)
  const [defaultFont, setDefaultFont] = useState<FontFamily>('맑은 고딕')
  const [pageOrientation, setPageOrientation] = useState<Orientation>('portrait')
  const [refDir, setRefDir] = useState('')
  const [projDir, setProjDir] = useState('')
  const [styleDir, setStyleDir] = useState('')
  const [includeSub, setIncludeSub] = useState(true)
  const [useCom, setUseCom] = useState(false)
  const [saving, setSaving] = useState(false)
  const [testingKey, setTestingKey] = useState(false)
  const [keyTestResult, setKeyTestResult] = useState<{ ok: boolean; message: string } | null>(null)
  const [caps, setCaps] = useState<any>(null)
  const [browserModal, setBrowserModal] = useState<{ open: boolean; target: 'reference' | 'project' | 'style' }>({
    open: false,
    target: 'reference',
  })

  useEffect(() => {
    refreshSettings().catch(() => {})
    refreshStyleTemplate().catch(() => {})
    api.getCapabilities().then(setCaps).catch(() => {})
  }, [refreshSettings, refreshStyleTemplate])

  useEffect(() => {
    if (styleTemplate) setStyleDir(styleTemplate.folder_path || '')
  }, [styleTemplate])

  useEffect(() => {
    if (settings) {
      setAuthMode(settings.auth_mode || 'api_key')
      setModelName(settings.model_name)
      setBaseYear(settings.base_year)
      setDefaultFont(settings.default_font)
      setPageOrientation(settings.page_orientation)
      setRefDir(settings.reference_dir || settings.effective_reference_dir)
      setProjDir(settings.project_docs_dir || settings.effective_project_docs_dir)
      setIncludeSub(settings.include_subfolders)
      setUseCom(settings.use_com_helper)
    }
  }, [settings])

  const handleSwitchAuthMode = async (nextMode: AiAuthMode) => {
    const nextModel =
      nextMode === 'agy_cli' && (!modelName || modelName.startsWith('gemini-2.'))
        ? 'gemini-4-carbon-medium'
        : nextMode !== 'agy_cli' && (modelName.startsWith('gemini-4-') || modelName.startsWith('claude-'))
        ? 'gemini-2.5-flash'
        : modelName

    setAuthMode(nextMode)
    setModelName(nextModel)
    setKeyTestResult(null)
    try {
      await api.saveSettings({
        auth_mode: nextMode,
        model_name: nextModel || (nextMode === 'agy_cli' ? 'gemini-4-carbon-medium' : 'gemini-2.5-flash'),
      })
      await refreshSettings()
      broadcastSync('settings')
      const modeLabel =
        nextMode === 'agy_cli'
          ? '구글 계정 로그인 (Antigravity CLI)'
          : nextMode === 'gemini_cli'
          ? 'Gemini CLI (Workspace)'
          : 'Gemini API Key'
      notify(`AI 연결 방식이 '${modeLabel}'(으)로 즉시 적용되었습니다.`, 'success')
    } catch (e: any) {
      notify(e?.message || '연결 방식 자동 저장 실패', 'error')
    }
  }

  const handleAgyModelChange = async (nextModel: string) => {
    setModelName(nextModel)
    try {
      await api.saveSettings({ auth_mode: 'agy_cli', model_name: nextModel })
      await refreshSettings()
      broadcastSync('settings')
      notify(`사용 모델이 '${nextModel}'(으)로 적용되었습니다.`, 'info')
    } catch {
      // keep local state; user can still click save
    }
  }

  const handleSave = async () => {
    setSaving(true)
    try {
      await api.saveSettings({
        auth_mode: authMode,
        api_key: apiKeyInput.trim() ? apiKeyInput.trim() : '__KEEP__',
        model_name: modelName.trim() || (authMode === 'agy_cli' ? 'gemini-4-carbon-medium' : 'gemini-2.5-flash'),
        base_year: Number(baseYear) || 2026,
        default_font: defaultFont,
        page_orientation: pageOrientation,
        include_subfolders: includeSub,
        use_com_helper: useCom,
      })
      await api.updateFolders({
        reference_dir: refDir.trim(),
        project_docs_dir: projDir.trim(),
        include_subfolders: includeSub,
      })
      if (styleDir.trim()) {
        await api.linkStyleTemplateFolder(styleDir.trim(), includeSub, styleTemplate?.apply_to_ai ?? true)
      } else if (styleTemplate?.linked) {
        await api.unlinkStyleTemplate()
      }
      setApiKeyInput('')
      await Promise.all([refreshSettings(), refreshWorkspace(), refreshStyleTemplate()])
      broadcastSync('settings')
      broadcastSync('workspace')
      broadcastSync('style')
      notify('설정이 저장되고 폴더 인덱스가 갱신되었습니다.', 'success')
    } catch (e: any) {
      notify(e?.message || '설정 저장 실패', 'error')
    } finally {
      setSaving(false)
    }
  }

  const handleTestGemini = async () => {
    setTestingKey(true)
    setKeyTestResult(null)
    const effectiveModel = modelName.trim() || (authMode === 'agy_cli' ? 'gemini-4-carbon-medium' : 'gemini-2.5-flash')
    try {
      const res = await api.testGemini({
        auth_mode: authMode,
        api_key: apiKeyInput.trim() || '__KEEP__',
        model_name: effectiveModel,
      })
      setKeyTestResult({ ok: res.ok, message: res.message })
      if (res.ok) {
        await api.saveSettings({
          auth_mode: authMode,
          api_key: apiKeyInput.trim() ? apiKeyInput.trim() : '__KEEP__',
          model_name: effectiveModel,
        })
        await refreshSettings()
        broadcastSync('settings')
      }
      notify(res.message, res.ok ? 'success' : 'error')
    } catch (e: any) {
      const msg = e?.message || '연결 테스트 실패'
      setKeyTestResult({ ok: false, message: msg })
      notify(msg, 'error')
    } finally {
      setTestingKey(false)
    }
  }

  const handleCliLogin = async (mode: 'agy_cli' | 'gemini_cli') => {
    try {
      const res = await api.launchCliLogin(mode)
      notify(res.message, res.ok ? 'info' : 'error')
    } catch (e: any) {
      notify(e?.message || '로그인 터미널 실행 실패', 'error')
    }
  }

  const browseNative = async (target: 'reference' | 'project' | 'style') => {
    try {
      if (target === 'style') {
        const res = await api.browseStyleTemplateFolder(styleDir || undefined)
        if (!res.cancelled && res.path) setStyleDir(res.path)
        return
      }
      const res = await api.browseFolderNative(target, target === 'reference' ? refDir : projDir)
      if (!res.cancelled && res.path) {
        if (target === 'reference') setRefDir(res.path)
        else setProjDir(res.path)
      }
    } catch {
      setBrowserModal({ open: true, target })
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <span className="text-xs font-bold uppercase tracking-wider text-emerald-700">시스템 환경 설정</span>
          <h2 className="mt-0.5 text-2xl font-extrabold text-slate-900">AI · 폴더 경로 · 인쇄 서식 설정</h2>
        </div>
        <button
          onClick={handleSave}
          disabled={saving}
          className="inline-flex items-center gap-2 rounded-lg bg-emerald-700 px-5 py-2.5 text-sm font-bold text-white shadow-sm hover:bg-emerald-800 disabled:opacity-50"
        >
          <Save className="h-4 w-4" />
          {saving ? '저장 중...' : '설정 저장'}
        </button>
      </div>

      {/* AI Connection Mode & Config */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
            <KeyRound className="h-4 w-4 text-emerald-700" />
            <span>AI 엔진 연결 방식 (구글 계정 CLI 로그인 / Gemini API Key)</span>
          </h3>
          <button
            onClick={handleTestGemini}
            disabled={testingKey}
            className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-1.5 text-xs font-bold text-emerald-800 hover:bg-emerald-100 disabled:opacity-50"
          >
            {testingKey ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <PlugZap className="h-3.5 w-3.5" />}
            {testingKey ? '연결 확인 중...' : '연결 테스트'}
          </button>
        </div>

        {/* Auth Mode Selector Cards */}
        <div className="mb-4 grid grid-cols-1 gap-3 md:grid-cols-3">
          <button
            type="button"
            onClick={() => handleSwitchAuthMode('agy_cli')}
            className={`rounded-xl border p-3.5 text-left transition ${
              authMode === 'agy_cli'
                ? 'border-emerald-600 bg-emerald-50/70 ring-2 ring-emerald-500/20'
                : 'border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50'
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 text-xs font-extrabold text-slate-900">
                <LogIn className="h-4 w-4 text-emerald-700" />
                구글 계정 로그인 (Antigravity CLI)
              </span>
              <span
                className={`shrink-0 whitespace-nowrap rounded-full px-2 py-0.5 text-[10px] font-bold ${
                  caps?.cli_engines?.agy_cli?.installed
                    ? 'bg-emerald-100 text-emerald-800'
                    : 'bg-slate-200 text-slate-600'
                }`}
              >
                {caps?.cli_engines?.agy_cli?.installed ? '설치됨' : '미설치'}
              </span>
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-slate-600">
              API Key 없이 개인 구글 계정 로그인으로 시방서 AI 작성·수정 (권장)
            </p>
          </button>

          <button
            type="button"
            onClick={() => handleSwitchAuthMode('api_key')}
            className={`rounded-xl border p-3.5 text-left transition ${
              authMode === 'api_key'
                ? 'border-emerald-600 bg-emerald-50/70 ring-2 ring-emerald-500/20'
                : 'border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50'
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 text-xs font-extrabold text-slate-900">
                <KeyRound className="h-4 w-4 text-sky-700" />
                Gemini API Key 직접 연결
              </span>
              <span className="shrink-0 whitespace-nowrap rounded-full bg-sky-100 px-2 py-0.5 text-[10px] font-bold text-sky-800">
                Vision 지원
              </span>
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-slate-600">
              <code className="rounded bg-slate-100 px-1 font-mono text-[10px]">google-genai</code> SDK · 가장 빠름 · 스캔 PDF 도면 판독 지원
            </p>
          </button>

          <button
            type="button"
            onClick={() => handleSwitchAuthMode('gemini_cli')}
            className={`rounded-xl border p-3.5 text-left transition ${
              authMode === 'gemini_cli'
                ? 'border-emerald-600 bg-emerald-50/70 ring-2 ring-emerald-500/20'
                : 'border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50'
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 text-xs font-extrabold text-slate-900">
                <Terminal className="h-4 w-4 text-slate-700" />
                Gemini CLI (Workspace 전용)
              </span>
              <span
                className={`shrink-0 whitespace-nowrap rounded-full px-2 py-0.5 text-[10px] font-bold ${
                  caps?.cli_engines?.gemini_cli?.installed
                    ? 'bg-slate-200 text-slate-800'
                    : 'bg-slate-100 text-slate-500'
                }`}
              >
                {caps?.cli_engines?.gemini_cli?.installed ? '설치됨' : '미설치'}
              </span>
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-slate-600">
              기업/Workspace Code Assist 계정 전용 (개인 계정은 Antigravity CLI 사용)
            </p>
          </button>
        </div>

        {/* Mode-specific configuration fields */}
        {authMode === 'agy_cli' && (
          <div className="space-y-3 rounded-xl border border-emerald-200 bg-emerald-50/40 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-xs text-slate-700">
                <p className="font-bold text-emerald-900">
                  Google Antigravity CLI (<code className="rounded bg-white px-1 py-0.5 font-mono text-[11px]">agy</code>) 연동
                </p>
                <p className="mt-0.5 text-[11px] text-slate-600">
                  {caps?.cli_engines?.agy_cli?.note || '로컬 Antigravity CLI의 구글 계정 인증을 사용해 API Key 없이 시방서를 작성합니다.'}
                </p>
              </div>
              <button
                type="button"
                onClick={() => handleCliLogin('agy_cli')}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
              >
                <LogIn className="h-3.5 w-3.5" />
                구글 로그인 터미널 열기
              </button>
            </div>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-600">사용할 모델 선택</label>
                <select
                  value={modelName}
                  onChange={(e) => handleAgyModelChange(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                >
                  {(caps?.cli_engines?.agy_cli?.models || [
                    { id: 'gemini-4-carbon-medium', label: 'Gemini 4 Carbon (Medium)' },
                    { id: 'gemini-4-neon-high', label: 'Gemini 4 Neon (High)' },
                  ]).map((m: { id: string; label: string }) => (
                    <option key={m.id} value={m.id}>
                      {m.label} ({m.id})
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex items-end">
                <p className="text-[11px] leading-relaxed text-slate-500">
                  ※ 목차 생성, 장별 시방서 작성, 특기시방서, AI 대화, 스캔 PDF 도면 Vision 판독까지 모두 API Key 없이 구글 계정으로 동작합니다.
                </p>
              </div>
            </div>
          </div>
        )}

        {authMode === 'gemini_cli' && (
          <div className="space-y-3 rounded-xl border border-amber-200 bg-amber-50/50 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-xs text-slate-700">
                <p className="font-bold text-amber-900">
                  Gemini CLI (<code className="rounded bg-white px-1 py-0.5 font-mono text-[11px]">gemini</code>) 연동 (기업/Workspace 전용)
                </p>
                <p className="mt-0.5 text-[11px] text-amber-800">
                  ※ Google 정책 변경으로 개인 구글 계정은 구버전 Gemini CLI 지원이 종료되었습니다. 개인 계정은 왼쪽 <strong>Antigravity CLI</strong>를 선택해 주세요.
                </p>
              </div>
              <button
                type="button"
                onClick={() => handleCliLogin('gemini_cli')}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
              >
                <Terminal className="h-3.5 w-3.5" />
                Gemini CLI 로그인 열기
              </button>
            </div>
            <div className="max-w-sm">
              <label className="mb-1 block text-xs font-semibold text-slate-600">모델명</label>
              <input
                list="gemini-models"
                value={modelName}
                onChange={(e) => setModelName(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              />
            </div>
          </div>
        )}

        {authMode === 'api_key' && (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <div className="md:col-span-2">
              <label className="mb-1 block text-xs font-semibold text-slate-600">
                Gemini API Key{' '}
                {settings?.has_api_key && (
                  <span className="ml-1 text-emerald-700">(현재 설정됨: {settings.api_key_masked})</span>
                )}
              </label>
              <input
                type="password"
                value={apiKeyInput}
                onChange={(e) => setApiKeyInput(e.target.value)}
                placeholder={settings?.has_api_key ? '변경 시에만 새 API Key 입력' : 'AIza... 입력 (또는 .env GEMINI_API_KEY)'}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">모델명</label>
              <input
                list="gemini-models"
                value={modelName}
                onChange={(e) => setModelName(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>
        )}

        <datalist id="gemini-models">
          <option value="gemini-2.5-flash" />
          <option value="gemini-2.5-pro" />
          <option value="gemini-2.0-flash" />
        </datalist>

        {keyTestResult && (
          <div
            className={`mt-3 rounded-lg px-3 py-2 text-xs font-semibold ${
              keyTestResult.ok ? 'bg-emerald-50 text-emerald-800' : 'bg-rose-50 text-rose-700'
            }`}
          >
            {keyTestResult.message}
          </div>
        )}
      </section>

      {/* Default Folders */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-slate-900">
          <FolderOpen className="h-4 w-4 text-emerald-700" />
          참고 문서 폴더 및 조경공사 도서 폴더 지정
        </h3>
        <div className="space-y-4">
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">참고 문서 폴더 (KCS/LHCS/SMCS)</label>
            <div className="flex flex-wrap gap-2">
              <input
                value={refDir}
                onChange={(e) => setRefDir(e.target.value)}
                className="min-w-[260px] flex-1 rounded-lg border border-slate-300 px-3 py-2 font-mono text-xs"
              />
              <button onClick={() => browseNative('reference')} className="inline-flex items-center gap-1 rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-800">
                <FolderOpen className="h-3.5 w-3.5" />OS 선택
              </button>
              <button onClick={() => setBrowserModal({ open: true, target: 'reference' })} className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-2 text-xs font-semibold text-slate-700">
                <HardDrive className="h-3.5 w-3.5" />웹 탐색
              </button>
              <button onClick={() => setRefDir('')} className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-2 text-xs text-slate-600 hover:bg-slate-50">
                <RotateCcw className="h-3.5 w-3.5" />비우기
              </button>
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">조경공사 도서 폴더 (도면/내역서/보고서)</label>
            <div className="flex flex-wrap gap-2">
              <input
                value={projDir}
                onChange={(e) => setProjDir(e.target.value)}
                className="min-w-[260px] flex-1 rounded-lg border border-slate-300 px-3 py-2 font-mono text-xs"
              />
              <button onClick={() => browseNative('project')} className="inline-flex items-center gap-1 rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-800">
                <FolderOpen className="h-3.5 w-3.5" />OS 선택
              </button>
              <button onClick={() => setBrowserModal({ open: true, target: 'project' })} className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-2 text-xs font-semibold text-slate-700">
                <HardDrive className="h-3.5 w-3.5" />웹 탐색
              </button>
              <button onClick={() => setProjDir('')} className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-2 text-xs text-slate-600 hover:bg-slate-50">
                <RotateCcw className="h-3.5 w-3.5" />비우기
              </button>
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-indigo-700">
              양식 시방서 폴더 (별도 분리 · 작성 서식/문체 참고 전용, 비워두면 미연결)
            </label>
            <div className="flex flex-wrap gap-2">
              <input
                value={styleDir}
                onChange={(e) => setStyleDir(e.target.value)}
                placeholder="완료된 참고 양식 시방서 폴더 경로"
                className="min-w-[260px] flex-1 rounded-lg border border-indigo-200 px-3 py-2 font-mono text-xs"
              />
              <button onClick={() => browseNative('style')} className="inline-flex items-center gap-1 rounded-lg border border-indigo-300 bg-indigo-50 px-3 py-2 text-xs font-semibold text-indigo-800">
                <FolderOpen className="h-3.5 w-3.5" />OS 선택
              </button>
              <button onClick={() => setBrowserModal({ open: true, target: 'style' })} className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-2 text-xs font-semibold text-slate-700">
                <HardDrive className="h-3.5 w-3.5" />웹 탐색
              </button>
              <button onClick={() => setStyleDir('')} className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-2 text-xs text-slate-600 hover:bg-slate-50">
                <RotateCcw className="h-3.5 w-3.5" />비우기
              </button>
            </div>
          </div>

          <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-slate-700">
            <input type="checkbox" checked={includeSub} onChange={(e) => setIncludeSub(e.target.checked)} className="h-4 w-4 rounded text-emerald-700" />
            하위 폴더 포함 재귀 스캔 활성화
          </label>
        </div>
      </section>

      {/* Spec Standard Year, Font & Orientation */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h3 className="mb-3 text-sm font-bold text-slate-900">시방서 기준년도 및 기본 인쇄 서식</h3>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">기준년도 (구버전 주석 판정 기준)</label>
            <input
              type="number"
              min={2000}
              max={2050}
              value={baseYear}
              onChange={(e) => setBaseYear(Number(e.target.value))}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">기본 한글 서체</label>
            <select
              value={defaultFont}
              onChange={(e) => setDefaultFont(e.target.value as FontFamily)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="맑은 고딕">맑은 고딕</option>
              <option value="함초롬바탕">함초롬바탕</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">기본 인쇄 방향 (세로 / 가로)</label>
            <div className="grid grid-cols-2 gap-2">
              <button
                onClick={() => setPageOrientation('portrait')}
                className={`inline-flex items-center justify-center gap-1.5 rounded-lg border py-2 text-xs font-bold ${
                  pageOrientation === 'portrait' ? 'border-slate-900 bg-slate-900 text-white' : 'border-slate-300 text-slate-700'
                }`}
              >
                <RectangleVertical className="h-4 w-4" />세로 A4
              </button>
              <button
                onClick={() => setPageOrientation('landscape')}
                className={`inline-flex items-center justify-center gap-1.5 rounded-lg border py-2 text-xs font-bold ${
                  pageOrientation === 'landscape' ? 'border-slate-900 bg-slate-900 text-white' : 'border-slate-300 text-slate-700'
                }`}
              >
                <RectangleHorizontal className="h-4 w-4" />가로 A4
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* Engine Status */}
      {caps && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-slate-900">
            <Cpu className="h-4 w-4 text-emerald-700" />
            문서 처리 엔진 상태
          </h3>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 text-xs">
            <div className="rounded-lg bg-emerald-50 p-3 text-emerald-900">
              <div className="flex items-center gap-1.5 font-bold"><CheckCircle2 className="h-4 w-4" />순수 Python OWPML HWPX 엔진</div>
              <p className="mt-1 text-[11px] opacity-80">한컴오피스 없이 .hwpx 읽기·쓰기·무결성 검증 100% 독립 동작</p>
            </div>
            <div className="rounded-lg bg-emerald-50 p-3 text-emerald-900">
              <div className="flex items-center gap-1.5 font-bold"><CheckCircle2 className="h-4 w-4" />DOCX & Playwright A4 PDF/PNG</div>
              <p className="mt-1 text-[11px] opacity-80">세로/가로 A4 인쇄 품질 및 표지 고해상도 PNG 지원</p>
            </div>
            <div className="rounded-lg bg-slate-50 p-3 text-slate-800 ring-1 ring-slate-200">
              <div className="font-bold">
                한컴오피스 COM (<code className="rounded bg-slate-200/70 px-1 py-0.5 font-mono text-[11px]">pyhwpx</code>) 보조
              </div>
              <p className="mt-1 text-[11px] text-slate-600">{caps.hancom_com?.reason}</p>
              {caps.hancom_com?.available && (
                <label className="mt-2 inline-flex cursor-pointer items-center gap-1.5 text-[11px] font-semibold">
                  <input type="checkbox" checked={useCom} onChange={(e) => setUseCom(e.target.checked)} />
                  COM 보조 변환 옵션 표시
                </label>
              )}
            </div>
          </div>
        </section>
      )}

      <FolderBrowserModal
        open={browserModal.open}
        title={
          browserModal.target === 'reference'
            ? '참고 문서 폴더 선택'
            : browserModal.target === 'project'
            ? '조경공사 도서 폴더 선택'
            : '양식 시방서 폴더 선택'
        }
        initialPath={
          browserModal.target === 'reference'
            ? refDir
            : browserModal.target === 'project'
            ? projDir
            : styleDir || styleTemplate?.default_template_dir || ''
        }
        onClose={() => setBrowserModal({ ...browserModal, open: false })}
        onSelect={(selected) => {
          if (browserModal.target === 'reference') setRefDir(selected)
          else if (browserModal.target === 'project') setProjDir(selected)
          else setStyleDir(selected)
        }}
      />
    </div>
  )
}
