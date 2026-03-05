import { useState } from "react";
import RequestForm from "./components/RequestForm";
import ResultPanel from "./components/ResultPanel";
import { analyzeError } from "./api";
import type { AnalyzeRequest, AnalyzeResponse } from "./api";

export default function App() {
  const [result, setResult] = useState<AnalyzeResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (req: AnalyzeRequest) => {
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const res = await analyzeError(req);
      setResult(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "알 수 없는 오류가 발생했습니다.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      {/* 헤더 */}
      <header className="bg-white border-b border-slate-200 px-6 py-4 flex items-center gap-3 shadow-sm">
        <div className="w-8 h-8 rounded-lg bg-indigo-600 flex items-center justify-center">
          <svg className="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
              d="M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4" />
          </svg>
        </div>
        <div>
          <h1 className="text-base font-bold text-slate-800">LangGraph 코딩 에이전트</h1>
          <p className="text-xs text-slate-500">Python 에러 분석 및 수정 patch 제안</p>
        </div>
        <div className="ml-auto">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 border border-emerald-200 px-2.5 py-1 text-xs text-emerald-700 font-medium">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
            MVP v1.0
          </span>
        </div>
      </header>

      {/* 메인 2-컬럼 레이아웃 */}
      <main className="flex-1 flex overflow-hidden">
        {/* 좌측: 입력 폼 */}
        <aside className="w-full max-w-md border-r border-slate-200 bg-white p-5 overflow-y-auto">
          <h2 className="text-sm font-semibold text-slate-500 uppercase tracking-wide mb-4">입력</h2>
          <RequestForm onSubmit={handleSubmit} loading={loading} />
        </aside>

        {/* 우측: 결과 패널 */}
        <section className="flex-1 p-5 overflow-y-auto bg-slate-50">
          <h2 className="text-sm font-semibold text-slate-500 uppercase tracking-wide mb-4">분석 결과</h2>
          {loading ? (
            <LoadingState />
          ) : (
            <ResultPanel result={result} error={error} />
          )}
        </section>
      </main>

      {/* 푸터 */}
      <footer className="border-t border-slate-200 bg-white px-6 py-2 text-center">
        <p className="text-xs text-slate-400">
          이 에이전트는 수정안만 제안하며, 파일을 자동으로 변경하지 않습니다.
        </p>
      </footer>
    </div>
  );
}

function LoadingState() {
  const steps = [
    "입력 정리 중...",
    "에러 분석 중...",
    "수정 전략 수립 중...",
    "Patch 생성 중...",
    "문법 검증 중...",
  ];
  const [step] = useState(() => Math.floor(Math.random() * steps.length));
  return (
    <div className="flex flex-col items-center justify-center py-24 gap-4 text-slate-500">
      <svg className="w-10 h-10 animate-spin text-indigo-500" fill="none" viewBox="0 0 24 24">
        <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
        <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
      </svg>
      <p className="text-sm font-medium">{steps[step]}</p>
      <p className="text-xs text-slate-400">LangGraph 에이전트가 분석 중입니다...</p>
    </div>
  );
}
