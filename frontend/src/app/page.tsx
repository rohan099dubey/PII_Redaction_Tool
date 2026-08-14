"use client";

import { useState, useRef, useCallback, useEffect } from "react";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

interface EntityPreview {
  original: string;
  replacement: string;
  type: string;
}

interface RedactionResult {
  task_id: string;
  mode: string;
  stats: {
    total_entities: number;
    unique_entities: number;
    by_type: Record<string, number>;
    definitions_extracted: number;
    segments_processed: number;
  };
  downloads: {
    redacted: string;
    entity_map: string;
  };
  preview: EntityPreview[];
}

type AppState = "idle" | "uploading" | "processing" | "done" | "error";

// ---------------------------------------------------------------------------
// API base URL — resolved at runtime to avoid silent build-time failures
// ---------------------------------------------------------------------------

function getApiBase(): string {
  // 1. Build-time env var (set on Vercel before build)
  const envUrl = process.env.NEXT_PUBLIC_API_URL;
  if (envUrl) {
    return envUrl.replace(/\/$/, "");
  }
  // 2. Runtime override via window global (injected via script tag)
  if (typeof window !== "undefined") {
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const win = window as any;
    if (win.__API_URL__) {
      return String(win.__API_URL__).replace(/\/$/, "");
    }
  }
  // 3. Local dev detection
  if (typeof window !== "undefined" && window.location.port === "3000") {
    return "http://localhost:8000";
  }
  // 4. Same-origin fallback (only works when backend is co-located)
  return "";
}

// ---------------------------------------------------------------------------
// Page Component
// ---------------------------------------------------------------------------

export default function Home() {
  const [state, setState] = useState<AppState>("idle");
  const [mode, setMode] = useState<"fake" | "blackout">("fake");
  const [file, setFile] = useState<File | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [result, setResult] = useState<RedactionResult | null>(null);
  const [error, setError] = useState<string>("");
  const [apiUrl, setApiUrl] = useState<string>("");
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [showModal, setShowModal] = useState(false);

  // Resolve API URL on mount (client-side only)
  useEffect(() => {
    const base = getApiBase();
    setApiUrl(base);
    if (!base) {
      console.warn(
        "[PII Tool] No API URL configured. Set NEXT_PUBLIC_API_URL env var on Vercel, " +
          "or inject window.__API_URL__ at runtime."
      );
    } else {
      console.log(`[PII Tool] API URL: ${base}`);
    }
  }, []);

  // ---- File handling ----
  const handleFile = useCallback((f: File) => {
    if (!f.name.toLowerCase().endsWith(".docx")) {
      setError("Please upload a .docx file.");
      return;
    }
    setFile(f);
    setError("");
    setResult(null);
    setState("idle");
  }, []);

  const onDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setDragOver(false);
      if (e.dataTransfer.files.length > 0) {
        handleFile(e.dataTransfer.files[0]);
      }
    },
    [handleFile]
  );

  const onDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(true);
  }, []);

  const onDragLeave = useCallback(() => setDragOver(false), []);

  // ---- Submit ----
  const confirmSubmit = () => {
    if (!file) return;
    setShowModal(true);
  };

  const executeSubmit = async () => {
    setShowModal(false);
    setState("processing");
    setError("");

    try {
      const formData = new FormData();
      formData.append("file", file!);
      formData.append("mode", mode);

      const res = await fetch(`${apiUrl}/api/redact`, {
        method: "POST",
        body: formData,
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(
          (errData as Record<string, string>).detail ||
            `Server error (${res.status})`
        );
      }

      const data: RedactionResult = await res.json();
      setResult(data);
      setState("done");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Something went wrong");
      setState("error");
    }
  };

  // ---- Reset ----
  const handleReset = () => {
    setFile(null);
    setResult(null);
    setState("idle");
    setError("");
  };

  return (
    <main className="flex-1 flex flex-col items-center px-4 py-8 sm:py-14 relative">
      {/* ===== Modal ===== */}
      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm animate-in fade-in duration-200">
          <div className="bg-[#12121a] border border-white/10 rounded-2xl p-6 max-w-md w-full shadow-2xl relative animate-in zoom-in-95 duration-200">
            <button 
              onClick={() => setShowModal(false)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition-colors"
            >
              ✕
            </button>
            <h2 className="text-xl font-bold mb-4 flex items-center gap-2">
              <span className="text-amber-500">⚠️</span> Notice
            </h2>
            <div className="space-y-4 text-slate-300 text-sm">
              <p>Before proceeding, please note the following:</p>
              <ul className="list-disc pl-5 space-y-2">
                <li>
                  <strong className="text-white">Demonstration Purpose:</strong> This application is currently hosted to demonstrate the working of the PII Redaction Tool. It is not intended for general public or production use with highly sensitive, real-world data.
                </li>
                <li>
                  <strong className="text-white">Hosting Limitations:</strong> Due to strict memory constraints on the free hosting tier, we are using a smaller, less resource-intensive language model. As a result, the accuracy of PII detection may be slightly lower than what is achievable with the full-sized model used in local development.
                </li>
              </ul>
            </div>
            <div className="mt-6 flex gap-3 justify-end">
              <button 
                onClick={() => setShowModal(false)}
                className="px-4 py-2 rounded-lg border border-white/10 text-slate-300 hover:bg-white/5 transition-colors text-sm font-medium"
              >
                Cancel
              </button>
              <button 
                onClick={executeSubmit}
                className="btn-primary py-2 px-6 text-sm"
              >
                I Understand, Proceed
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ===== Header ===== */}
      <header className="text-center mb-10 animate-in">
        <div className="flex items-center justify-center gap-3 mb-3">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center text-lg">
            🔒
          </div>
          <h1 className="text-3xl sm:text-4xl font-bold tracking-tight bg-gradient-to-r from-white to-slate-400 bg-clip-text text-transparent">
            PII Redaction Tool
          </h1>
        </div>
        <p className="text-slate-400 max-w-lg mx-auto text-sm sm:text-base">
          Upload a Word document to automatically detect and redact personally
          identifiable information with AI-powered precision.
        </p>
      </header>

      {/* ===== Main Card ===== */}
      <div className="glass-card w-full max-w-2xl p-6 sm:p-8 animate-in" style={{ animationDelay: "0.1s" }}>
        {/* Upload Zone */}
        <div
          className={`upload-zone p-8 sm:p-12 text-center mb-6 ${dragOver ? "drag-over" : ""}`}
          onDrop={onDrop}
          onDragOver={onDragOver}
          onDragLeave={onDragLeave}
          onClick={() => fileInputRef.current?.click()}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".docx"
            className="hidden"
            onChange={(e) => {
              if (e.target.files?.[0]) handleFile(e.target.files[0]);
            }}
          />
          {file ? (
            <div>
              <div className="text-3xl mb-2">📄</div>
              <p className="text-white font-medium">{file.name}</p>
              <p className="text-slate-500 text-sm mt-1">
                {(file.size / 1024 / 1024).toFixed(1)} MB — Click to change
              </p>
            </div>
          ) : (
            <div>
              <div className="text-3xl mb-2">📤</div>
              <p className="text-slate-300 font-medium">
                Drop your .docx file here
              </p>
              <p className="text-slate-500 text-sm mt-1">
                or click to browse
              </p>
            </div>
          )}
        </div>

        {/* Mode Selector */}
        <div className="mb-6">
          <label className="text-xs text-slate-500 uppercase tracking-wider font-semibold mb-2 block">
            Redaction Mode
          </label>
          <div className="flex gap-3">
            <button
              className={`mode-btn flex-1 ${mode === "fake" ? "active" : ""}`}
              onClick={() => setMode("fake")}
              disabled={state === "processing"}
            >
              <span className="text-lg mr-2">🎭</span>
              Fake Replacement
            </button>
            <button
              className={`mode-btn flex-1 ${mode === "blackout" ? "active" : ""}`}
              onClick={() => setMode("blackout")}
              disabled={state === "processing"}
            >
              <span className="text-lg mr-2">█</span>
              Blacked Out
            </button>
          </div>
          <p className="text-slate-600 text-xs mt-2">
            {mode === "fake"
              ? "Replaces PII with realistic fake alternatives — preserves readability."
              : "Replaces PII with solid black bars — traditional redaction style."}
          </p>
        </div>

        {/* Submit Button */}
        <button
          className="btn-primary w-full text-base"
          disabled={!file || state === "processing"}
          onClick={confirmSubmit}
        >
          {state === "processing" ? (
            <span className="flex items-center justify-center gap-2">
              <span className="spinner" />
              Processing document...
            </span>
          ) : (
            "🚀 Redact Document"
          )}
        </button>

        {/* Progress */}
        {state === "processing" && (
          <div className="mt-4 animate-in">
            <div className="progress-bar indeterminate">
              <div className="fill" />
            </div>
            <p className="text-slate-500 text-xs mt-2 text-center">
              Analyzing document with spaCy NER + Presidio... This may take 30-60 seconds.
            </p>
          </div>
        )}

        {/* Error */}
        {error && (
          <div className="mt-4 p-3 rounded-lg bg-red-500/10 border border-red-500/20 text-red-400 text-sm animate-in">
            ⚠️ {error}
          </div>
        )}
      </div>

      {/* ===== Results ===== */}
      {state === "done" && result && (
        <div className="w-full max-w-2xl mt-6 space-y-5 animate-in" style={{ animationDelay: "0.1s" }}>
          {/* Stats Row */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="stat-card">
              <div className="stat-value">{result.stats.total_entities}</div>
              <div className="stat-label">Total Redacted</div>
            </div>
            <div className="stat-card">
              <div className="stat-value">{result.stats.unique_entities}</div>
              <div className="stat-label">Unique Entities</div>
            </div>
            <div className="stat-card">
              <div className="stat-value">{result.stats.segments_processed.toLocaleString()}</div>
              <div className="stat-label">Segments</div>
            </div>
            <div className="stat-card">
              <div className="stat-value">{result.stats.definitions_extracted}</div>
              <div className="stat-label">Definitions Parsed</div>
            </div>
          </div>

          {/* Entity Type Breakdown */}
          <div className="glass-card p-5">
            <h3 className="text-sm font-semibold text-slate-400 uppercase tracking-wider mb-3">
              Entity Types Detected
            </h3>
            <div className="flex flex-wrap gap-2">
              {Object.entries(result.stats.by_type)
                .sort(([, a], [, b]) => b - a)
                .map(([type, count]) => (
                  <span key={type} className={`type-badge ${type}`}>
                    {type.replace("_", " ")}: {count}
                  </span>
                ))}
            </div>
          </div>

          {/* Downloads */}
          <div className="glass-card p-5">
            <h3 className="text-sm font-semibold text-slate-400 uppercase tracking-wider mb-3">
              Downloads
            </h3>
            <div className="flex flex-wrap gap-3">
              <a
                href={`${apiUrl}${result.downloads.redacted}`}
                className="btn-download"
                download
              >
                📥 Redacted Document
              </a>
              <a
                href={`${apiUrl}${result.downloads.entity_map}`}
                className="btn-download"
                download
              >
                📋 Entity Map (JSON)
              </a>
            </div>
          </div>

          {/* Entity Preview Table */}
          {result.preview.length > 0 && (
            <div className="glass-card p-5 overflow-x-auto">
              <h3 className="text-sm font-semibold text-slate-400 uppercase tracking-wider mb-3">
                Entity Map Preview
              </h3>
              <table className="entity-table">
                <thead>
                  <tr>
                    <th>Original</th>
                    <th>Replacement</th>
                    <th>Type</th>
                  </tr>
                </thead>
                <tbody>
                  {result.preview.map((entity, i) => (
                    <tr key={i}>
                      <td className="font-mono text-xs">{entity.original}</td>
                      <td className="font-mono text-xs">
                        {entity.replacement}
                      </td>
                      <td>
                        <span className={`type-badge ${entity.type}`}>
                          {entity.type}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {result.preview.length >= 20 && (
                <p className="text-slate-600 text-xs mt-2 text-center">
                  Showing first 20 entries. Full map available in the JSON download.
                </p>
              )}
            </div>
          )}

          {/* Process Another */}
          <button
            className="w-full py-3 rounded-xl border border-white/5 text-slate-500 hover:text-slate-300 hover:border-white/10 transition-all text-sm cursor-pointer"
            onClick={handleReset}
          >
            ↩ Process another document
          </button>
        </div>
      )}

      {/* ===== Footer ===== */}
      <footer className="mt-auto pt-12 pb-6 text-center text-slate-600 text-xs">
        <p>
          Powered by{" "}
          <span className="text-slate-400">spaCy</span> +{" "}
          <span className="text-slate-400">Microsoft Presidio</span> +{" "}
          <span className="text-slate-400">Faker</span>
        </p>
        <p className="mt-1">PII Redaction Tool — Scalar Assignment</p>
      </footer>
    </main>
  );
}
