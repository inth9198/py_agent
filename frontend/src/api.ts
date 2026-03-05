export interface FileInput {
  path: string;
  content: string;
}

export interface AnalyzeRequest {
  user_request: string;
  error_log: string;
  files: FileInput[];
  max_retries?: number;
}

export interface SyntaxValidation {
  valid: boolean | null;
  errors: string[];
}

export interface AnalyzeResponse {
  root_cause: string;
  patch_text: string;
  syntax_validation: SyntaxValidation;
  retry_count: number;
  risks: string[];
  next_steps: string[];
  final_response: string;
  error_analysis?: Record<string, unknown>;
  fix_plan?: Record<string, unknown>;
}

const API_BASE = import.meta.env.VITE_API_URL ?? "";

export async function analyzeError(req: AnalyzeRequest): Promise<AnalyzeResponse> {
  const res = await fetch(`${API_BASE}/api/analyze`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail ?? "서버 오류가 발생했습니다.");
  }

  return res.json() as Promise<AnalyzeResponse>;
}
