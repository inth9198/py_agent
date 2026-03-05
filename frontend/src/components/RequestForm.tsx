import { useState } from "react";
import type { AnalyzeRequest, FileInput } from "../api";

interface Props {
  onSubmit: (req: AnalyzeRequest) => void;
  loading: boolean;
}

const MAX_FILES = 3;

export default function RequestForm({ onSubmit, loading }: Props) {
  const [userRequest, setUserRequest] = useState("");
  const [errorLog, setErrorLog] = useState("");
  const [files, setFiles] = useState<FileInput[]>([{ path: "", content: "" }]);

  const addFile = () => {
    if (files.length < MAX_FILES) {
      setFiles([...files, { path: "", content: "" }]);
    }
  };

  const removeFile = (idx: number) => {
    setFiles(files.filter((_, i) => i !== idx));
  };

  const updateFile = (idx: number, field: keyof FileInput, value: string) => {
    setFiles(files.map((f, i) => (i === idx ? { ...f, [field]: value } : f)));
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const validFiles = files.filter((f) => f.path.trim() && f.content.trim());
    onSubmit({
      user_request: userRequest,
      error_log: errorLog,
      files: validFiles,
      max_retries: 2,
    });
  };

  const isValid = userRequest.trim() && errorLog.trim();

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-5">
      {/* 요청 텍스트 */}
      <div>
        <label className="block text-sm font-semibold text-slate-700 mb-1">
          요청 내용 <span className="text-red-500">*</span>
        </label>
        <textarea
          value={userRequest}
          onChange={(e) => setUserRequest(e.target.value)}
          placeholder="예: process_order 함수 실행 시 NameError가 발생합니다. 원인을 분석하고 수정해 주세요."
          rows={3}
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-400 resize-none"
          required
        />
      </div>

      {/* 에러 로그 */}
      <div>
        <label className="block text-sm font-semibold text-slate-700 mb-1">
          에러 로그 <span className="text-red-500">*</span>
        </label>
        <textarea
          value={errorLog}
          onChange={(e) => setErrorLog(e.target.value)}
          placeholder={"Traceback (most recent call last):\n  File \"app/main.py\", line 12, in process_order\nNameError: name 'calculate_total' is not defined"}
          rows={6}
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-mono text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-400 resize-y"
          required
        />
      </div>

      {/* 파일 입력 */}
      <div>
        <div className="flex items-center justify-between mb-2">
          <label className="text-sm font-semibold text-slate-700">
            관련 파일 <span className="text-slate-400 font-normal">(최대 {MAX_FILES}개)</span>
          </label>
          {files.length < MAX_FILES && (
            <button
              type="button"
              onClick={addFile}
              className="text-xs text-indigo-600 hover:text-indigo-800 font-medium"
            >
              + 파일 추가
            </button>
          )}
        </div>

        <div className="flex flex-col gap-3">
          {files.map((file, idx) => (
            <div key={idx} className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <div className="flex items-center gap-2 mb-2">
                <input
                  type="text"
                  value={file.path}
                  onChange={(e) => updateFile(idx, "path", e.target.value)}
                  placeholder="app/main.py"
                  className="flex-1 rounded border border-slate-300 px-2 py-1 text-xs font-mono text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-400"
                />
                {files.length > 1 && (
                  <button
                    type="button"
                    onClick={() => removeFile(idx)}
                    className="text-slate-400 hover:text-red-500 text-xs"
                  >
                    삭제
                  </button>
                )}
              </div>
              <textarea
                value={file.content}
                onChange={(e) => updateFile(idx, "content", e.target.value)}
                placeholder="# 파일 내용을 붙여넣기 하세요..."
                rows={5}
                className="w-full rounded border border-slate-300 px-2 py-1 text-xs font-mono text-slate-700 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-400 resize-y"
              />
            </div>
          ))}
        </div>
      </div>

      {/* 제출 버튼 */}
      <button
        type="submit"
        disabled={loading || !isValid}
        className="w-full rounded-lg bg-indigo-600 py-2.5 text-sm font-semibold text-white
                   hover:bg-indigo-700 active:bg-indigo-800
                   disabled:opacity-50 disabled:cursor-not-allowed
                   transition-colors flex items-center justify-center gap-2"
      >
        {loading ? (
          <>
            <Spinner />
            분석 중...
          </>
        ) : (
          "에러 분석 시작"
        )}
      </button>
    </form>
  );
}

function Spinner() {
  return (
    <svg
      className="h-4 w-4 animate-spin text-white"
      xmlns="http://www.w3.org/2000/svg"
      fill="none"
      viewBox="0 0 24 24"
    >
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
      <path
        className="opacity-75"
        fill="currentColor"
        d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"
      />
    </svg>
  );
}
