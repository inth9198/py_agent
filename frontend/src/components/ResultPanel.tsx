import type { AnalyzeResponse } from "../api";

interface Props {
  result: AnalyzeResponse | null;
  error: string | null;
}

export default function ResultPanel({ result, error }: Props) {
  if (error) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 p-4">
        <p className="text-sm font-semibold text-red-700 mb-1">오류 발생</p>
        <p className="text-sm text-red-600">{error}</p>
      </div>
    );
  }

  if (!result) {
    return (
      <div className="flex flex-col items-center justify-center h-full text-slate-400 py-20 gap-3">
        <svg className="w-12 h-12 opacity-30" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5}
            d="M9.75 9.75l4.5 4.5m0-4.5l-4.5 4.5M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
        </svg>
        <p className="text-sm">왼쪽에서 에러 정보를 입력하고<br />분석을 시작하세요.</p>
      </div>
    );
  }

  const { root_cause, patch_text, syntax_validation, retry_count, risks, next_steps, error_analysis, fix_plan } = result;

  return (
    <div className="flex flex-col gap-5 text-sm">

      {/* 에러 원인 분석 */}
      <Section title="에러 원인 분석">
        {error_analysis ? (
          <div className="flex flex-col gap-1.5">
            <InfoRow label="에러 타입" value={String(error_analysis.exception_type ?? "-")} />
            <InfoRow label="메시지" value={String(error_analysis.message ?? "-")} mono />
            <InfoRow label="추정 원인" value={String(error_analysis.probable_cause ?? root_cause ?? "-")} />
            <InfoRow label="관련 파일" value={(error_analysis.related_files as string[] ?? []).join(", ") || "-"} />
            <InfoRow label="신뢰도" value={String(error_analysis.confidence ?? "-")} />
          </div>
        ) : (
          <p className="text-slate-500">{root_cause || "-"}</p>
        )}
      </Section>

      {/* 수정 전략 */}
      {fix_plan && (
        <Section title="수정 전략">
          <div className="flex flex-col gap-1.5">
            <InfoRow label="전략" value={String(fix_plan.strategy ?? "-")} />
            <InfoRow label="리스크" value={String(fix_plan.risk_level ?? "-")} />
            <InfoRow label="변경 범위" value={String(fix_plan.scope ?? "-")} />
          </div>
          {Array.isArray(fix_plan.changes) && fix_plan.changes.length > 0 && (
            <ul className="mt-2 flex flex-col gap-1">
              {(fix_plan.changes as Array<Record<string, unknown>>).map((c, i) => (
                <li key={i} className="flex items-start gap-1.5 text-slate-600">
                  <span className="mt-0.5 shrink-0 rounded bg-indigo-100 px-1.5 py-0.5 text-xs font-mono text-indigo-700">
                    {String(c.action ?? "")}
                  </span>
                  <span>{String(c.file ?? "")}: {String(c.description ?? "")}</span>
                </li>
              ))}
            </ul>
          )}
        </Section>
      )}

      {/* Patch */}
      <Section title="수정 Patch (unified diff)">
        <div className="flex items-center gap-2 mb-2">
          <ValidationBadge valid={syntax_validation.valid} />
          {retry_count > 0 && (
            <span className="text-xs text-slate-500">재시도 {retry_count}회</span>
          )}
        </div>
        {patch_text ? (
          <DiffBlock text={patch_text} />
        ) : (
          <p className="text-slate-400 italic">patch를 생성하지 못했습니다.</p>
        )}
        {syntax_validation.errors.length > 0 && (
          <div className="mt-2 rounded bg-red-50 border border-red-200 p-2">
            <p className="text-xs font-semibold text-red-600 mb-1">검증 오류</p>
            {syntax_validation.errors.map((e, i) => (
              <p key={i} className="text-xs font-mono text-red-500">{e}</p>
            ))}
          </div>
        )}
      </Section>

      {/* 리스크 */}
      <Section title="리스크 및 주의사항">
        <ul className="flex flex-col gap-1">
          {risks.map((r, i) => (
            <li key={i} className="flex items-start gap-1.5 text-slate-600">
              <span className="mt-1 shrink-0 w-1.5 h-1.5 rounded-full bg-amber-400" />
              {r}
            </li>
          ))}
        </ul>
      </Section>

      {/* 다음 행동 */}
      <Section title="다음 행동 제안">
        <ol className="flex flex-col gap-1 list-decimal list-inside">
          {next_steps.map((s, i) => (
            <li key={i} className="text-slate-600">{s}</li>
          ))}
        </ol>
      </Section>

      {/* 복사 버튼 */}
      {patch_text && (
        <CopyButton text={patch_text} />
      )}
    </div>
  );
}

// ── 서브 컴포넌트 ──────────────────────────────────────────────────────────

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <h3 className="text-sm font-semibold text-slate-700 mb-3 flex items-center gap-1.5">
        <span className="w-1 h-4 rounded bg-indigo-400 inline-block" />
        {title}
      </h3>
      {children}
    </div>
  );
}

function InfoRow({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex gap-2">
      <span className="shrink-0 w-20 text-slate-400 text-xs">{label}</span>
      <span className={`text-slate-700 text-xs ${mono ? "font-mono" : ""}`}>{value}</span>
    </div>
  );
}

function ValidationBadge({ valid }: { valid: boolean | null }) {
  if (valid === true) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-semibold text-emerald-700">
        <span>✓</span> 문법 검증 성공
      </span>
    );
  }
  if (valid === false) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-red-100 px-2 py-0.5 text-xs font-semibold text-red-700">
        <span>✗</span> 문법 검증 실패
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-500">
      검증 미완료
    </span>
  );
}

function DiffBlock({ text }: { text: string }) {
  return (
    <pre className="overflow-x-auto rounded-lg bg-slate-900 p-4 text-xs leading-relaxed">
      {text.split("\n").map((line, i) => {
        let cls = "text-slate-300";
        if (line.startsWith("+") && !line.startsWith("+++")) cls = "text-emerald-400";
        else if (line.startsWith("-") && !line.startsWith("---")) cls = "text-red-400";
        else if (line.startsWith("@@")) cls = "text-sky-400";
        else if (line.startsWith("---") || line.startsWith("+++")) cls = "text-slate-500";
        return (
          <span key={i} className={`block ${cls}`}>
            {line || " "}
          </span>
        );
      })}
    </pre>
  );
}

function CopyButton({ text }: { text: string }) {
  const copy = () => navigator.clipboard.writeText(text);
  return (
    <button
      onClick={copy}
      className="self-end rounded-lg border border-slate-300 px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-100 transition-colors"
    >
      Patch 복사
    </button>
  );
}
